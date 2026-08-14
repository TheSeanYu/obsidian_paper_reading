#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except Exception:
    yaml = None

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from paper_analyze import (  # type: ignore
    DEFAULT_CONFIG,
    extract_urls_from_text,
    is_blog_url,
    is_project_url,
    load_config,
    normalize_github_repo_url,
)

FIELDS = ["github_url", "project_url", "blog_url"]


def split_frontmatter(text: str) -> tuple[str | None, str, str]:
    if not text.startswith("---\n"):
        return None, "", text
    end = text.find("\n---", 4)
    if end < 0:
        return None, "", text
    return text[4:end], text[: end + len("\n---")], text[end + len("\n---"):]


def parse_frontmatter(fm: str | None) -> dict[str, Any]:
    if not fm:
        return {}
    if yaml is not None:
        try:
            data = yaml.safe_load(fm) or {}
            return data if isinstance(data, dict) else {}
        except Exception:
            pass
    out: dict[str, Any] = {}
    for line in fm.splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def is_main_paper_note(path: Path, fm: dict[str, Any]) -> bool:
    if not fm:
        return False
    if any(part.lower() in {"assets", "images"} for part in path.parts):
        return False
    return bool(fm.get("source_type") or fm.get("document_id") or fm.get("arxiv_id"))


def detect_from_texts(source: dict[str, Any], texts: list[str]) -> dict[str, str]:
    urls: list[str] = []
    for key in ["source_url", "canonical_url", "landing_page_url", "pdf_url", "selected_pdf_url"]:
        if source.get(key):
            urls.append(str(source[key]))
    for text in texts:
        urls.extend(extract_urls_from_text(text))

    seen = set()
    ordered = []
    for url in urls:
        key = url.rstrip("/")
        if key not in seen:
            ordered.append(url)
            seen.add(key)

    github_url = str(source.get("github_url") or "")
    project_url = str(source.get("project_url") or "")
    blog_url = str(source.get("blog_url") or "")
    if source.get("source_type") == "project_page" and not project_url:
        project_url = str(source.get("canonical_url") or source.get("source_url") or "")
    if source.get("source_type") == "blog" and not blog_url:
        blog_url = str(source.get("canonical_url") or source.get("source_url") or "")

    for url in ordered:
        repo = normalize_github_repo_url(url)
        if repo and not github_url:
            github_url = repo
        elif is_blog_url(url) and not blog_url:
            blog_url = url
        elif is_project_url(url) and not project_url:
            project_url = url
    return {"github_url": github_url, "project_url": project_url, "blog_url": blog_url}


def yaml_value(value: str) -> str:
    return json.dumps(value or "", ensure_ascii=False)


def set_frontmatter_fields(text: str, values: dict[str, str]) -> tuple[str, bool]:
    fm, header, body = split_frontmatter(text)
    if fm is None:
        return text, False
    old_lines = fm.splitlines()
    # Remove managed fields first, then insert them as a stable ordered block.
    lines = [line for line in old_lines if not any(re.match(rf"^{re.escape(field)}\s*:", line) for field in FIELDS)]
    existing = {line.split(":", 1)[0].strip(): i for i, line in enumerate(lines) if ":" in line and not line.startswith(" ")}
    block = [f"{field}: {yaml_value(values.get(field, ''))}" for field in FIELDS]
    insert_after = None
    for anchor in ["canonical_url", "source_url", "source_type"]:
        if anchor in existing:
            insert_after = existing[anchor]
            break
    if insert_after is None:
        new_lines = block + lines
    else:
        new_lines = lines[: insert_after + 1] + block + lines[insert_after + 1 :]
    new_text = "---\n" + "\n".join(new_lines) + "\n---" + body
    return new_text, new_text != text


def collect_context(note: Path) -> list[str]:
    texts = [note.read_text(encoding="utf-8", errors="ignore")]
    assets = note.parent / "assets"
    if assets.exists():
        for md in sorted(assets.rglob("*.md")):
            try:
                texts.append(md.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                pass
    return texts


def main() -> int:
    ap = argparse.ArgumentParser(description="Backfill github_url/project_url/blog_url frontmatter for paper notes.")
    ap.add_argument("paths", nargs="*", type=Path, help="Notes/directories. Default: config vault/archive_root")
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    targets = args.paths or [Path(str(cfg["vault_path"])) / str(cfg.get("archive_root", "论文"))]
    candidates: list[Path] = []
    for t in targets:
        t = t.expanduser()
        if t.is_file() and t.suffix.lower() == ".md":
            candidates.append(t)
        elif t.is_dir():
            candidates.extend(t.rglob("*.md"))
    records = []
    for note in sorted(set(candidates)):
        try:
            text = note.read_text(encoding="utf-8", errors="ignore")
            fm_text, _, _ = split_frontmatter(text)
            fm = parse_frontmatter(fm_text)
            if not is_main_paper_note(note, fm):
                continue
            values = detect_from_texts(fm, collect_context(note))
            new_text, changed = set_frontmatter_fields(text, values)
            if changed:
                if not args.dry_run:
                    note.write_text(new_text, encoding="utf-8")
                records.append({"path": str(note), **values})
        except Exception as exc:
            records.append({"path": str(note), "error": str(exc)})
    print(json.dumps({"ok": True, "dry_run": args.dry_run, "count": len(records), "records": records}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
