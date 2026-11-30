#!/usr/bin/env python3
"""Sync public GitHub repos into the site journal.

- Lists public repos for GH_USER (skips forks unless INCLUDE_FORKS=true)
- Compares with _data/repositories.yml
- For missing repos: appends to github_repos, writes draft _news entry,
  and a minimal _projects card if none exists
- Sets Actions outputs: has_changes, new_repos
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPOS_YML = ROOT / "_data" / "repositories.yml"
NEWS_DIR = ROOT / "_news"
PROJECTS_DIR = ROOT / "_projects"

GH_USER = os.environ.get("GH_USER", "web3ai4u")
INCLUDE_FORKS = os.environ.get("INCLUDE_FORKS", "false").lower() == "true"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


def github_get(url: str) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": f"{GH_USER}-repo-journal",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_user_repos(user: str) -> list[dict]:
    repos: list[dict] = []
    page = 1
    while True:
        url = (
            f"https://api.github.com/users/{user}/repos"
            f"?per_page=100&page={page}&type=owner&sort=created&direction=desc"
        )
        batch = github_get(url)
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def parse_github_repos_yml(text: str) -> tuple[list[str], list[str], str]:
    """Return (github_users, github_repos, full_text)."""
    users: list[str] = []
    repos: list[str] = []
    section = None
    for line in text.splitlines():
        if re.match(r"^github_users:\s*$", line):
            section = "users"
            continue
        if re.match(r"^github_repos:\s*$", line):
            section = "repos"
            continue
        if re.match(r"^[A-Za-z0-9_]+:", line) and not line.startswith(" "):
            section = None
        m = re.match(r"^\s+-\s+(.+?)\s*$", line)
        if m and section == "users":
            users.append(m.group(1).strip().strip("'\""))
        elif m and section == "repos":
            repos.append(m.group(1).strip().strip("'\""))
    return users, repos, text


def render_repos_yml(users: list[str], repos: list[str], lines_max: int = 3) -> str:
    lines = [
        "github_users:",
    ]
    for u in users:
        lines.append(f"  - {u}")
    if not users:
        lines.append(f"  - {GH_USER}")
    lines.append("")
    lines.append(f"repo_description_lines_max: {lines_max}")
    lines.append("")
    lines.append("# Own repositories shown on /repositories/")
    lines.append("# Updated by .github/workflows/sync-repo-journal.yml")
    lines.append("github_repos:")
    for r in repos:
        lines.append(f"  - {r}")
    lines.append("")
    return "\n".join(lines)


def slugify(name: str) -> str:
    s = name.lower().replace("_", "-")
    s = re.sub(r"[^a-z0-9-]+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "repo"


def news_exists_for(repo_full: str, repo_name: str) -> bool:
    if not NEWS_DIR.is_dir():
        return False
    needle = repo_name.lower()
    full = repo_full.lower()
    for path in NEWS_DIR.glob("*.md"):
        try:
            body = path.read_text(encoding="utf-8").lower()
        except OSError:
            continue
        if needle in body or full in body:
            return True
    return False


def project_exists_for(repo_name: str) -> bool:
    if not PROJECTS_DIR.is_dir():
        return False
    slug = slugify(repo_name)
    for path in PROJECTS_DIR.glob("*.md"):
        if slug in path.stem.lower() or repo_name.lower() in path.stem.lower():
            return True
        try:
            if repo_name.lower() in path.read_text(encoding="utf-8").lower():
                return True
        except OSError:
            pass
    return False


def draft_news(repo: dict) -> str:
    name = repo["name"]
    full = repo["full_name"]
    html_url = repo["html_url"]
    desc = (repo.get("description") or "").strip()
    created = (repo.get("created_at") or "")[:10] or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # noon MSK-ish for consistent ordering
    date_line = f"{created} 12:00:00 +0300"
    desc_line = f"\n> GitHub description: {desc}\n" if desc else "\n"
    return f"""---
layout: post
title: "New repo: {name}"
date: {date_line}
inline: false
related_posts: false
---

Opened **[{name}]({html_url})**.
{desc_line}
**Боль:** <!-- TODO: какую боль закрывает этот репозиторий? -->

**Что делает репо:** <!-- TODO: 1–3 предложения о решении -->

_Draft created by `sync-repo-journal` Action. Edit and merge the PR._
"""


def draft_project(repo: dict) -> str:
    name = repo["name"]
    html_url = repo["html_url"]
    desc = (repo.get("description") or "Draft project card — fill pain and summary.").strip()
    return f"""---
layout: page
title: {name}
description: "{desc.replace('"', "'")}"
importance: 50
category: tools
github: {html_url}
---

## Pain

<!-- TODO: pain statement -->

## What it does

<!-- TODO: short summary -->

**Repo:** [{repo['full_name']}]({html_url})
"""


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
    NEWS_DIR.mkdir(parents=True, exist_ok=True)
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

    if not REPOS_YML.is_file():
        print(f"Missing {REPOS_YML}", file=sys.stderr)
        return 1

    yml_text = REPOS_YML.read_text(encoding="utf-8")
    users, tracked, _ = parse_github_repos_yml(yml_text)
    tracked_set = set(tracked)

    try:
        remote = list_user_repos(GH_USER)
    except urllib.error.HTTPError as e:
        print(f"GitHub API error: {e}", file=sys.stderr)
        return 1

    candidates: list[dict] = []
    for r in remote:
        if r.get("private"):
            continue
        if r.get("fork") and not INCLUDE_FORKS:
            continue
        # skip this site repo noise optionally — still track My-ideas if desired
        full = r["full_name"]
        if full not in tracked_set:
            candidates.append(r)

    if not candidates:
        print("No new public repos to journal.")
        write_output("has_changes", "false")
        write_output("new_repos", "")
        return 0

    new_names: list[str] = []
    changed = False

    # Keep existing order, append new
    updated_repos = list(tracked)
    for r in sorted(candidates, key=lambda x: x.get("created_at") or ""):
        full = r["full_name"]
        name = r["name"]
        new_names.append(full)
        if full not in tracked_set:
            updated_repos.append(full)
            tracked_set.add(full)
            changed = True

        if not news_exists_for(full, name):
            created = (r.get("created_at") or "")[:10] or datetime.now(timezone.utc).strftime("%Y-%m-%d")
            path = NEWS_DIR / f"{created}-{slugify(name)}.md"
            if path.exists():
                path = NEWS_DIR / f"{created}-{slugify(name)}-auto.md"
            path.write_text(draft_news(r), encoding="utf-8")
            print(f"Wrote news draft: {path.relative_to(ROOT)}")
            changed = True

        if not project_exists_for(name):
            path = PROJECTS_DIR / f"{slugify(name)}.md"
            path.write_text(draft_project(r), encoding="utf-8")
            print(f"Wrote project draft: {path.relative_to(ROOT)}")
            changed = True

    if users != [GH_USER] and GH_USER not in users:
        users = [GH_USER] + [u for u in users if u != GH_USER]
        changed = True

    if changed:
        REPOS_YML.write_text(render_repos_yml(users or [GH_USER], updated_repos), encoding="utf-8")
        print(f"Updated {REPOS_YML.relative_to(ROOT)}")

    write_output("has_changes", "true" if changed else "false")
    write_output("new_repos", ", ".join(new_names))
    print("New repos:", ", ".join(new_names))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
