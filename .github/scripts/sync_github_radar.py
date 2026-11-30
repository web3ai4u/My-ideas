#!/usr/bin/env python3
"""GitHub radar: promising practical repos from *all* of GitHub.

Logic aligned with web3ai4u/Github_repo_news (practical topics, anti-awesome
filters, recent activity / rising stars), adapted for the static site:

- writes _data/github_radar.yml (rendered on /radar/)
- writes a dated _news post when the set of top picks changes
- tracks published full_names in _data/github_radar_seen.yml to avoid spam

Env:
  GITHUB_TOKEN / GH_TOKEN — optional but recommended (search rate limits)
  RADAR_TOP — how many to keep (default 12)
  RADAR_MIN_STARS — floor for active repos (default 200)
  RADAR_MIN_STARS_RISER — floor for young rising repos (default 50)
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "_data"
NEWS = ROOT / "_news"
RADAR_YML = DATA / "github_radar.yml"
SEEN_YML = DATA / "github_radar_seen.yml"

TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
TOP = int(os.environ.get("RADAR_TOP", "12"))
MIN_STARS = int(os.environ.get("RADAR_MIN_STARS", "200"))
MIN_STARS_RISER = int(os.environ.get("RADAR_MIN_STARS_RISER", "50"))

PRACTICAL_TOPICS = frozenset({
    "ai", "llm", "llms", "agent", "agents", "automation", "developer-tools",
    "cli", "api", "database", "devops", "security", "productivity", "finance",
    "ecommerce", "no-code", "web", "backend", "frontend", "mcp", "rag",
    "workflow", "framework", "sdk", "self-hosted", "monitoring", "observability",
    "web3", "blockchain", "crypto", "telegram-bot", "bot",
})
BAD_TOPICS = frozenset({
    "tutorial", "awesome-list", "awesome", "interview-questions", "roadmap",
    "cheatsheet", "portfolio", "resume", "learning", "course", "blog", "list",
})
PRACTICAL_KEYWORDS = (
    "agent", "ai", "llm", "automation", "cli", "api", "database", "devops",
    "security", "dashboard", "bot", "workflow", "sdk", "tool", "scanner",
    "monitor", "gateway", "framework", "library", "server", "proxy",
    "backup", "migration", "testing", "compiler", "runtime", "rag", "mcp",
    "self-hosted", "telegram",
)


def github_get(url: str) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "web3ai4u-github-radar",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def search_repositories(query: str, pages: int = 1) -> list[dict]:
    items: list[dict] = []
    for page in range(1, max(pages, 1) + 1):
        qs = urllib.parse.urlencode({
            "q": query,
            "sort": "stars",
            "order": "desc",
            "per_page": "50",
            "page": str(page),
        })
        url = f"https://api.github.com/search/repositories?{qs}"
        try:
            data = github_get(url)
        except urllib.error.HTTPError as e:
            print(f"search HTTP {e.code} for {query!r}: {e}", file=sys.stderr)
            break
        batch = data.get("items", []) if isinstance(data, dict) else []
        if not batch:
            break
        items.extend(batch)
        if len(batch) < 50:
            break
        time.sleep(0.8)  # be kind to search API
    return items


def candidate_queries(today: date) -> list[tuple[str, int]]:
    d14 = (today - timedelta(days=14)).isoformat()
    d90 = (today - timedelta(days=90)).isoformat()
    suffix = " archived:false fork:false"
    return [
        (f"stars:>={MIN_STARS} pushed:>={d14}{suffix}", 1),
        (f"stars:>={MIN_STARS_RISER} created:>={d90}{suffix}", 1),
        (f"topic:ai stars:>={MIN_STARS_RISER} pushed:>={d14}{suffix}", 1),
        (f"topic:llm stars:>={MIN_STARS_RISER} pushed:>={d14}{suffix}", 1),
        (f"topic:agents stars:>={MIN_STARS_RISER} pushed:>={d14}{suffix}", 1),
        (f"topic:mcp stars:>={MIN_STARS_RISER} pushed:>={d14}{suffix}", 1),
    ]


def _keyword_hit(lower_text: str) -> bool:
    for keyword in PRACTICAL_KEYWORDS:
        if len(keyword) <= 2:
            if re.search(rf"\b{re.escape(keyword)}\b", lower_text):
                return True
        elif keyword in lower_text:
            return True
    return False


def is_practical(item: dict) -> bool:
    desc = (item.get("description") or "").strip()
    if not desc:
        return False
    if item.get("archived") or item.get("fork"):
        return False
    topics = {t.lower() for t in (item.get("topics") or [])}
    if topics & BAD_TOPICS:
        return False
    # Prefer license signal but do not hard-require (many good repos omit it)
    hay = f"{item.get('full_name', '')} {desc}".lower()
    if topics & PRACTICAL_TOPICS:
        return True
    return _keyword_hit(hay)


def pain_hint(item: dict) -> str:
    """Lightweight auto-comment: not LLM, but better than empty TODO."""
    desc = (item.get("description") or "").strip()
    topics = item.get("topics") or []
    topic_bit = ", ".join(topics[:5]) if topics else "general tooling"
    return (
        f"Активный практический репозиторий ({topic_bit}). "
        f"Кратко с GitHub: {desc[:220]}"
        + ("…" if len(desc) > 220 else "")
    )


def load_seen() -> set[str]:
    if not SEEN_YML.is_file():
        return set()
    names: set[str] = set()
    for line in SEEN_YML.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s+-\s+(.+?)\s*$", line)
        if m:
            names.add(m.group(1).strip().strip("'\""))
    return names


def save_seen(names: set[str]) -> None:
    ordered = sorted(names)
    lines = ["# full_names already featured in a radar news post", "seen:"]
    for n in ordered:
        lines.append(f"  - {n}")
    lines.append("")
    SEEN_YML.write_text("\n".join(lines), encoding="utf-8")


def yaml_escape(s: str) -> str:
    s = s.replace("\\", "\\\\").replace('"', '\\"')
    return s


def write_radar_yml(picks: list[dict], generated: str) -> None:
    lines = [
        f"# Generated by sync_github_radar.py — do not hand-edit",
        f"generated_at: \"{generated}\"",
        f"source: Github_repo_news-style practical radar",
        "repos:",
    ]
    for p in picks:
        lines.append(f"  - full_name: \"{p['full_name']}\"")
        lines.append(f"    name: \"{yaml_escape(p['name'])}\"")
        lines.append(f"    url: \"{p['html_url']}\"")
        lines.append(f"    description: \"{yaml_escape(p.get('description') or '')}\"")
        lines.append(f"    stars: {int(p.get('stargazers_count') or 0)}")
        lang = p.get("language") or ""
        lines.append(f"    language: \"{yaml_escape(lang)}\"")
        topics = ",".join(p.get("topics") or [])
        lines.append(f"    topics: \"{yaml_escape(topics)}\"")
        lines.append(f"    pain_hint: \"{yaml_escape(p.get('pain_hint') or '')}\"")
        lines.append(f"    pushed_at: \"{(p.get('pushed_at') or '')[:10]}\"")
    lines.append("")
    RADAR_YML.write_text("\n".join(lines), encoding="utf-8")


def write_news_if_new(picks: list[dict], seen: set[str], today: date) -> tuple[bool, set[str]]:
    fresh = [p for p in picks if p["full_name"] not in seen]
    if not fresh:
        return False, seen

    # Cap news body size
    fresh = fresh[:8]
    date_line = f"{today.isoformat()} 12:00:00 +0300"
    blocks = []
    for p in fresh:
        blocks.append(
            f"### [{p['full_name']}]({p['html_url']}) ★ {p.get('stargazers_count', 0)}\n\n"
            f"**Боль / зачем смотреть:** {p.get('pain_hint') or (p.get('description') or '')}\n\n"
            f"Язык: {p.get('language') or '—'} · "
            f"topics: {', '.join(p.get('topics') or []) or '—'}\n"
        )

    body = f"""---
layout: post
title: "GitHub radar: перспективные репозитории"
date: {date_line}
inline: false
related_posts: false
---

Подборка **практичных** репозиториев со всего GitHub (не только мои).
Логика отбора как в [Github_repo_news](https://github.com/web3ai4u/Github_repo_news):
недавняя активность, порог звёзд, темы AI/agents/tools, без awesome-list шума.

Полный текущий срез — на странице [Radar](/radar/).

{''.join(blocks)}
---

_Автопост workflow `sync-repo-journal` / `sync_github_radar.py`._
"""
    NEWS.mkdir(parents=True, exist_ok=True)
    path = NEWS / f"{today.isoformat()}-github-radar.md"
    if path.exists():
        path = NEWS / f"{today.isoformat()}-github-radar-2.md"
    path.write_text(body, encoding="utf-8")
    print(f"Wrote news: {path.relative_to(ROOT)}")

    new_seen = set(seen)
    for p in fresh:
        new_seen.add(p["full_name"])
    return True, new_seen


def write_output(name: str, value: str) -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    if not out:
        print(f"output {name}={value}")
        return
    with open(out, "a", encoding="utf-8") as f:
        if "\n" in value:
            f.write(f"{name}<<EOF\n{value}\nEOF\n")
        else:
            f.write(f"{name}={value}\n")


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    today = date.today()
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    pooled: dict[str, dict] = {}
    for query, pages in candidate_queries(today):
        print(f"search: {query}")
        for item in search_repositories(query, pages=pages):
            full = item.get("full_name")
            if not full or full in pooled:
                continue
            if not is_practical(item):
                continue
            item = dict(item)
            item["pain_hint"] = pain_hint(item)
            pooled[full] = item

    ranked = sorted(
        pooled.values(),
        key=lambda r: int(r.get("stargazers_count") or 0),
        reverse=True,
    )[:TOP]

    if not ranked:
        print("No radar picks.")
        write_output("radar_changed", "false")
        write_output("radar_count", "0")
        return 0

    write_radar_yml(ranked, generated)
    print(f"Wrote {RADAR_YML.relative_to(ROOT)} ({len(ranked)} repos)")

    seen = load_seen()
    news_written, seen2 = write_news_if_new(ranked, seen, today)
    if news_written:
        save_seen(seen2)

    write_output("radar_changed", "true")
    write_output("radar_count", str(len(ranked)))
    write_output("radar_news", "true" if news_written else "false")
    write_output(
        "radar_repos",
        ", ".join(r["full_name"] for r in ranked),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
