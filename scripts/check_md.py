#!/usr/bin/env python3
"""Validate file names, front matter, Markdown and internal links."""
import datetime
import pathlib
import re
import sys

import yaml

SKIP = {".git", ".github", "indev", "old-posts", "_site", "vendor", "README.md"}
POST_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})-[A-Za-z0-9_-]+\.md")
PAGE_NAME = re.compile(r"[A-Za-z0-9_-]+\.md")

errors = []


def error(path, line, message):
    errors.append(f"::error file={path},line={line}::{message}")


# Naming, per collection folder
for folder, pattern, hint in (
    ("_posts", POST_NAME, "YYYY-MM-DD-title.md"),
    ("_docs", PAGE_NAME, "title.md"),
    ("_projects", PAGE_NAME, "title.md"),
):
    for f in sorted(pathlib.Path(folder).rglob("*")):
        if not f.is_file():
            continue
        match = pattern.fullmatch(f.name)
        if not match:
            error(f, 1, f"Bad file name, expected {hint} (no spaces or brackets)")
        elif folder == "_posts":
            try:
                datetime.date.fromisoformat(match[1])
            except ValueError:
                error(f, 1, f"Invalid date in file name: {match[1]}")

pages = {}  # path -> (lines, front matter)
urls = {}  # URL -> path

for f in sorted(pathlib.Path(".").rglob("*.md")):
    if SKIP.intersection(f.parts):
        continue
    lines = f.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    if not lines or lines[0].strip() != "---":
        error(f, 1, "Front matter must start on line 1 with ---")
        continue
    end = next((i for i, x in enumerate(lines[1:], 1) if x.strip() == "---"), None)
    if end is None:
        error(f, 1, "Front matter is never closed")
        continue
    try:
        meta = yaml.safe_load("\n".join(lines[1:end])) or {}
    except yaml.YAMLError as exc:
        error(f, 2, f"Invalid front matter: {getattr(exc, 'problem', exc)}")
        continue
    pages[f] = (lines, end, meta)

    if not meta.get("title"):
        error(f, 1, "Missing title")
    layout = meta.get("layout")
    if layout and not pathlib.Path("_layouts", f"{layout}.html").exists():
        error(f, 1, f"Layout '{layout}' does not exist in _layouts/")

    url = meta.get("permalink")
    post = POST_NAME.fullmatch(f.name)
    if not url and f.parts[0] == "_posts" and post:
        url = f"/blog/{post[1].replace('-', '/')}/{f.stem[11:]}/"
    elif not url and f.parts[0] in ("_docs", "_projects"):
        url = f"/{f.parts[0][1:]}/{f.stem}/"
    elif not url:
        url = "/" if f.name == "index.md" else f"/{f.stem}.html"
    if url in urls:
        error(f, 1, f"Same URL as {urls[url]}: {url}")
    urls[url] = f

for f, (lines, end, _) in pages.items():
    fence, fence_line, raw = None, 0, False
    for number, line in enumerate(lines[end + 1 :], end + 2):
        marker = re.match(r"\s*(?:>\s*)*(`{3,}|~{3,})(.*)", line)
        toggles = False
        if marker and fence is None:
            fence, fence_line, toggles = marker[1], number, True
        elif marker and marker[1].startswith(fence) and not marker[2].strip():
            fence, toggles = None, True
        in_code = fence is not None and not toggles
        code = line if in_code else " ".join(re.findall(r"`[^`]+`", line))

        # Liquid eats {{ }} and {% %} in code unless wrapped in raw
        for tag in re.finditer(r"\{%-?\s*(raw|endraw)\s*-?%\}|\{\{|\{%", line):
            if tag[1]:
                raw = tag[1] == "raw"
            elif not raw and (tag[0] in code or line[tag.end() :].lstrip().startswith(".")):
                error(f, number, "Liquid will eat this, wrap it in {% raw %}")
                break

        if not in_code:
            text = re.sub(r"`[^`]*`", "", line)
            for link in re.findall(r'(?:\]\(|(?:href|src)=")(/(?!/)[^)"\s#?]*)', text):
                if link in urls or link.rstrip("/") + "/" in urls:
                    continue
                if not pathlib.Path(link.lstrip("/")).is_file():
                    error(f, number, f"Broken internal link: {link}")
    if fence:
        error(f, fence_line, "Code block is never closed")

print("\n".join(errors))
print(f"{len(pages)} pages checked, {len(errors)} errors")
sys.exit(1 if errors else 0)
