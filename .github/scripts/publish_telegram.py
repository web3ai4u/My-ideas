#!/usr/bin/env python3
"""Publish GitHub radar / journal digest to Telegram channel and group(s).

Env (set as GitHub Actions secrets — never commit):
  TELEGRAM_BOT_TOKEN   — from @BotFather
  TELEGRAM_CHAT_IDS    — comma-separated chat ids or @channelusername
                         e.g. @my_channel,-1001234567890

Optional:
  SITE_URL             — base site URL for links (default https://my-ideas.github.io)
  TELEGRAM_PARSE_MODE  — HTML (default) or none
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RADAR_YML = ROOT / "_data" / "github_radar.yml"
NEWS_DIR = ROOT / "_news"

TOKEN = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
CHAT_IDS_RAW = (os.environ.get("TELEGRAM_CHAT_IDS") or "").strip()
SITE_URL = (os.environ.get("SITE_URL") or "https://my-ideas.github.io").rstrip("/")
PARSE_MODE = (os.environ.get("TELEGRAM_PARSE_MODE") or "HTML").strip()

LIMIT = 4000


def parse_chat_ids(raw: str) -> list[str]:
    ids: list[str] = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part:
            ids.append(part)
    return ids


def html_escape(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def load_radar() -> tuple[str, list[dict]]:
    if not RADAR_YML.is_file():
        return "", []
    generated = ""
    repos: list[dict] = []
    current: dict | None = None
    for line in RADAR_YML.read_text(encoding="utf-8").splitlines():
        if line.startswith("generated_at:"):
            generated = line.split(":", 1)[1].strip().strip('"')
            continue
        m = re.match(r"^\s+-\s+full_name:\s*\"(.+)\"\s*$", line)
        if m:
            if current:
                repos.append(current)
            current = {"full_name": m.group(1)}
            continue
        if current is None:
            continue
        for key in ("name", "url", "description", "language", "topics", "pain_hint", "pushed_at"):
            km = re.match(rf"^\s+{key}:\s*\"(.*)\"\s*$", line)
            if km:
                current[key] = km.group(1).replace('\\"', '"').replace("\\\\", "\\")
        sm = re.match(r"^\s+stars:\s*(\d+)\s*$", line)
        if sm:
            current["stars"] = int(sm.group(1))
    if current:
        repos.append(current)
    return generated, repos


def build_message(generated: str, repos: list[dict]) -> str:
    header = (
        "<b>GitHub radar</b> — перспективные репозитории\n"
        f"<i>срез {html_escape(generated or 'today')}</i>\n"
        f"Сайт: {html_escape(SITE_URL)}/radar/\n"
    )
    if not repos:
        return header + "\nПока нет пунктов радара."

    parts = [header, ""]
    for i, r in enumerate(repos[:12], 1):
        full = html_escape(r.get("full_name") or r.get("name") or "?")
        url = r.get("url") or f"https://github.com/{r.get('full_name', '')}"
        stars = r.get("stars", 0)
        hint = html_escape((r.get("pain_hint") or r.get("description") or "")[:280])
        lang = html_escape(r.get("language") or "—")
        parts.append(
            f"{i}. <a href=\"{html_escape(url)}\">{full}</a> ★ {stars}\n"
            f"{hint}\n"
            f"<i>{lang}</i>\n"
        )
    parts.append(f"\nПолный список: {html_escape(SITE_URL)}/radar/")
    text = "\n".join(parts)
    return text[:LIMIT]


def tg_api(method: str, payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram HTTP {e.code}: {body[:400]}") from e


def send_message(chat_id: str, text: str) -> None:
    payload = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    if PARSE_MODE.upper() == "HTML":
        payload["parse_mode"] = "HTML"
    try:
        data = tg_api("sendMessage", payload)
        if not data.get("ok"):
            raise RuntimeError(str(data))
        return
    except RuntimeError as exc:
        if "parse entities" not in str(exc).lower() and "can't parse" not in str(exc).lower():
            raise
    # fallback plain
    plain = re.sub(r"<[^>]+>", "", text)
    data = tg_api("sendMessage", {
        "chat_id": chat_id,
        "text": plain[:LIMIT],
        "disable_web_page_preview": True,
    })
    if not data.get("ok"):
        raise RuntimeError(str(data))


def main() -> int:
    if not TOKEN:
        print("TELEGRAM_BOT_TOKEN not set — skip publish", file=sys.stderr)
        return 0
    chat_ids = parse_chat_ids(CHAT_IDS_RAW)
    if not chat_ids:
        print("TELEGRAM_CHAT_IDS empty — skip publish", file=sys.stderr)
        return 0

    generated, repos = load_radar()
    if not repos:
        print("No radar repos to publish")
        return 0

    text = build_message(generated, repos)
    print(f"Publishing to {len(chat_ids)} chat(s), {len(repos)} repos…")

    errors = 0
    for chat_id in chat_ids:
        try:
            send_message(chat_id, text)
            print(f"OK → {chat_id}")
            time.sleep(0.7)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            print(f"FAIL → {chat_id}: {exc}", file=sys.stderr)

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
