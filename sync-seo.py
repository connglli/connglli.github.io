#!/usr/bin/env python3
"""Regenerate the SEO mirrors in index.html from the content pages.

The publication and tool lists are authored in content/publications.md and
content/opensource.md. This script builds the JSON-LD ItemLists and the
noscript lists in index.html so the two representations do not drift.

Run it after editing content, or let deploy.sh offer to run it before a deploy.
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INDEX = ROOT / "index.html"
CONFIG = ROOT / "seo.json"
PUBLICATIONS = ROOT / "content" / "publications.md"
OPENSOURCE = ROOT / "content" / "opensource.md"
NON_TOOL_LINKS = {"Preprint", "PDF", "Appendix", "Slides", "Video", "Leaderboard"}


def warn(message):
  print(f"warning: {message}", file=sys.stderr)


def escape(text, quote=False):
  return html.escape(text, quote=quote)


def display_url(url):
  return re.sub(r"^https?://", "", url).rstrip("/")


def parse_publications(text):
  entries = []
  labels = list(re.finditer(r"^`([^`]+)`\s*$", text, re.M))
  for i, match in enumerate(labels):
    label = match.group(1)
    end = labels[i + 1].start() if i + 1 < len(labels) else len(text)
    block = text[match.end():end]

    title = re.search(r"^\*(.+)\*$", block, re.M)
    in_line = re.search(r"^In:.*$", block, re.M)
    if not title or not in_line or "'" not in label:
      warn(f"skipping malformed publication: {label}")
      continue
    venue, short_year = label.split("'", 1)
    if not short_year.isdigit():
      warn(f"skipping publication without a numeric year: {label}")
      continue

    year = 2000 + int(short_year)
    in_text = in_line.group(0)
    is_journal = "Transactions" in in_text or "Journal" in in_text
    before = block[:in_line.start()].rstrip()
    author_line = before.splitlines()[-1].strip() if before.splitlines() else ""
    links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", block)

    entries.append({
      "label": label,
      "year": year,
      "title": title.group(1).strip(),
      "author_line": author_line.removesuffix("<br/>").strip(),
      "links": [(name, url) for name, url in links
                if name not in NON_TOOL_LINKS and url.startswith("http")],
      "is_journal": is_journal,
      "jsonld_venue": None if label.startswith("arXiv'") else
                      (venue if is_journal else f"{venue} {year}"),
      "award": "Best Paper Award" if "Best Paper Award" in block else None,
    })
  return entries


def parse_opensource(text):
  tools = {}
  for line in text.splitlines():
    match = re.match(r"^-\s+\*\*(.+?)\*\*(?:\^[^^]+\^)?\s*(.*)$", line)
    if not match:
      continue
    links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", match.group(2))
    if links:
      tools.setdefault(match.group(1).strip(), {
        "repo": links[0][1],
        "playground": next((url for name, url in links[1:]
                            if name.lower() == "playground"), None),
      })
  return tools


def process_authors(raw, organization_authors):
  cleaned = re.sub(r"\(Alphabetical:.*?\)", "", raw).strip()
  cleaned = re.sub(r"\s+", " ", cleaned.replace("**", ""))
  if cleaned in organization_authors:
    return {"authors": [cleaned], "equal": set(), "corresponding": set(), "is_org": True}

  authors, equal, corresponding = [], set(), set()
  for token in re.sub(r",?\s+and\s+", ", ", cleaned).split(","):
    markers = re.findall(r"\^([^ ^]+)\^", token)
    name = re.sub(r"\^[^ ^]+\^", "", token).strip()
    if not name:
      continue
    authors.append(name)
    if any("✦" in marker for marker in markers):
      equal.add(name)
    if any("✶" in marker for marker in markers):
      corresponding.add(name)
  return {"authors": authors, "equal": equal, "corresponding": corresponding, "is_org": False}


def select_publications(entries, config):
  organization_authors = set(config["publications"].get("organizationAuthors", []))
  excluded = set(config["publications"].get("exclude", []))
  processed = [
    {**entry, **process_authors(entry["author_line"], organization_authors)}
    for entry in entries if entry["label"] not in excluded
  ]

  by_label = {}
  for entry in processed:
    by_label.setdefault(entry["label"], []).append(entry)

  selected = []
  for label in config["publications"].get("order", []):
    if label in excluded:
      continue
    if label in by_label:
      selected.extend(by_label.pop(label))
    else:
      warn(f"publication label not found: {label}")
  for label, items in by_label.items():
    warn(f"publication label not in seo.json order: {label}")
    selected.extend(items)
  return selected


def resolve_tools(opensource_tools, publication_tools, configured_tools):
  tools, seen = [], set()
  for entry in configured_tools:
    name = entry["name"]
    if name in seen:
      continue
    seen.add(name)
    if name in opensource_tools:
      source = opensource_tools[name]
      repo, playground = source["repo"], source["playground"]
    elif name in publication_tools:
      repo, playground = publication_tools[name], None
    else:
      raise SystemExit(f"error: tool not found in content: {name}")
    if not entry.get("description"):
      warn(f"tool has no description in seo.json: {name}")
    tools.append({
      "name": name,
      "repo": repo,
      "playground": playground,
      "description": entry.get("description"),
    })

  for name, source in opensource_tools.items():
    if name not in seen:
      warn(f"tool not in seo.json: {name}")
      tools.append({
        "name": name,
        "repo": source["repo"],
        "playground": source["playground"],
        "description": None,
      })
  return tools


def render_jsonld(name, elements):
  payload = {
    "@context": "https://schema.org",
    "@type": "ItemList",
    "name": name,
    "itemListElement": elements,
  }
  body = "\n".join("  " + line for line in json.dumps(payload, indent=2, ensure_ascii=False).splitlines())
  return f'  <script type="application/ld+json">\n{body}\n  </script>'


def publication_elements(publications):
  elements = []
  for position, publication in enumerate(publications, 1):
    if publication["is_org"]:
      author = {"@type": "Organization", "name": publication["authors"][0]}
    else:
      author = publication["authors"]
    element = {
      "@type": "ScholarlyArticle",
      "position": position,
      "name": publication["title"],
      "author": author,
    }
    if publication["jsonld_venue"]:
      element["isPartOf"] = {
        "@type": "Periodical" if publication["is_journal"] else "Event",
        "name": publication["jsonld_venue"],
      }
    element["datePublished"] = str(publication["year"])
    if publication["award"]:
      element["award"] = publication["award"]
    elements.append(element)
  return elements


def tool_elements(tools):
  elements = []
  for position, tool in enumerate(tools, 1):
    element = {
      "@type": "SoftwareSourceCode",
      "position": position,
      "name": tool["name"],
    }
    if tool["description"]:
      element["description"] = tool["description"]
    element["codeRepository"] = tool["repo"]
    if tool["playground"]:
      element["playground"] = tool["playground"]
    elements.append(element)
  return elements


def render_publications_noscript(publications):
  lines = ["      <ul>"]
  for publication in publications:
    label = publication["label"]
    if publication["award"]:
      label += f", {publication['award']}"
    authors = []
    for author in publication["authors"]:
      suffix = ""
      if author in publication["equal"]:
        suffix += "*"
      if author in publication["corresponding"]:
        suffix += "✶"
      authors.append(escape(author) + suffix)
    lines.append(f'        <li><strong>[{escape(label)}]</strong> {", ".join(authors)}.')
    lines.append(f'          <em>{escape(publication["title"])}.</em></li>')
  lines.append("      </ul>")

  notes = []
  if any(publication["equal"] for publication in publications):
    notes.append("* Equal contribution.")
  if any(publication["corresponding"] for publication in publications):
    notes.append("✶ Corresponding author.")
  if notes:
    lines.append(f'      <p>{" ".join(notes)}</p>')
  return "\n".join(lines)


def render_tools_noscript(tools):
  lines = ["      <ul>"]
  for tool in tools:
    name = f"<strong>{escape(tool['name'])}</strong>"
    if tool["description"]:
      name += f" — {escape(tool['description'])}."
    links = (
      f'<a href="{escape(tool["repo"], quote=True)}">'
      f'{escape(display_url(tool["repo"]))}</a>'
    )
    if tool["playground"]:
      links += (
        f' · <a href="{escape(tool["playground"], quote=True)}">'
        f'{escape(display_url(tool["playground"]))}</a>'
      )
    lines.append(f"        <li>{name} {links}</li>")
  lines.append("      </ul>")
  return "\n".join(lines)


def replace_region(text, name, content):
  begin = f"<!-- BEGIN GENERATED: {name} -->"
  end = f"<!-- END GENERATED: {name} -->"
  pattern = re.compile(rf"(?s)({re.escape(begin)}\n).*?(\n[ \t]*{re.escape(end)})")
  if not pattern.search(text):
    raise SystemExit(f"error: missing generated markers for {name}")
  return pattern.sub(lambda match: match.group(1) + content + match.group(2), text, count=1)


def validate_jsonld(text):
  for block in re.findall(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', text, re.S):
    json.loads(block)


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    "--check",
    action="store_true",
    help="exit non-zero when index.html is out of date instead of writing it",
  )
  args = parser.parse_args()

  config = json.loads(CONFIG.read_text(encoding="utf-8"))
  all_publications = parse_publications(PUBLICATIONS.read_text(encoding="utf-8"))
  opensource_tools = parse_opensource(OPENSOURCE.read_text(encoding="utf-8"))

  publication_tools = {}
  for publication in all_publications:
    for name, url in publication["links"]:
      publication_tools.setdefault(name, url)

  publications = select_publications(all_publications, config)
  tools = resolve_tools(opensource_tools, publication_tools, config["tools"])

  blocks = {
    "publications-jsonld": render_jsonld("Publications by Cong Li", publication_elements(publications)),
    "tools-jsonld": render_jsonld("Open-Source Tools by Cong Li", tool_elements(tools)),
    "publications-noscript": render_publications_noscript(publications),
    "tools-noscript": render_tools_noscript(tools),
  }

  original = INDEX.read_text(encoding="utf-8")
  updated = original
  for name, content in blocks.items():
    updated = replace_region(updated, name, content)
  validate_jsonld(updated)

  if updated == original:
    print(f"SEO blocks are up to date ({len(publications)} publications, {len(tools)} tools).")
    return 0
  if args.check:
    print("SEO blocks are stale; run python3 sync-seo.py.", file=sys.stderr)
    return 1
  INDEX.write_text(updated, encoding="utf-8")
  print(f"Updated SEO blocks ({len(publications)} publications, {len(tools)} tools).")
  return 0


if __name__ == "__main__":
  sys.exit(main())
