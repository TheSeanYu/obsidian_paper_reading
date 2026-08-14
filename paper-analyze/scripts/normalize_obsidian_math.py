#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterable

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None

DEFAULT_CONFIG = Path.home() / ".config" / "paper-analyze.yaml"

FENCE_RE = re.compile(r"(^[ \t]*(```|~~~).*?$.*?^[ \t]*\2[ \t]*$)", re.M | re.S)
DISPLAY_RE = re.compile(r"\\\[\s*(.*?)\s*\\\]", re.S)
INLINE_RE = re.compile(r"\\\(([^\n]*?)\\\)")
DOLLAR_DISPLAY_RE = re.compile(r"(?<!\$)\$\$(?!\$)\s*\n(.*?)\n\s*(?<!\$)\$\$(?!\$)", re.S)


def load_config(path: Path | None = None) -> dict[str, Any]:
    cfg: dict[str, Any] = {"vault_path": "", "archive_root": "论文"}
    config_path = (path or DEFAULT_CONFIG).expanduser()
    if config_path.exists() and yaml is not None:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        if isinstance(data, dict):
            cfg.update(data)
    if not str(cfg.get("vault_path") or "").strip():
        raise RuntimeError(f"vault_path is required in {config_path}")
    return cfg


def normalize_segment(segment: str) -> str:
    def display(match: re.Match[str]) -> str:
        body = match.group(1).strip("\n ")
        return f"\n\n$$\n{body}\n$$\n\n"

    segment = DISPLAY_RE.sub(display, segment)

    def dollar_display(match: re.Match[str]) -> str:
        body = match.group(1).strip("\n ")
        return f"\n\n$$\n{body}\n$$\n\n"

    segment = DOLLAR_DISPLAY_RE.sub(dollar_display, segment)

    def inline(match: re.Match[str]) -> str:
        body = match.group(1).strip()
        return f"${body}$"

    segment = INLINE_RE.sub(inline, segment)
    # Avoid excessive blank lines introduced by conversion.
    segment = re.sub(r"\n{4,}", "\n\n\n", segment)
    return segment


def normalize_obsidian_math(text: str) -> tuple[str, int]:
    parts: list[str] = []
    changed = 0
    pos = 0
    for match in FENCE_RE.finditer(text):
        before = text[pos:match.start()]
        after = normalize_segment(before)
        if after != before:
            changed += 1
        parts.append(after)
        parts.append(match.group(0))
        pos = match.end()
    tail = text[pos:]
    norm_tail = normalize_segment(tail)
    if norm_tail != tail:
        changed += 1
    parts.append(norm_tail)
    return "".join(parts), changed


def iter_markdown_files(paths: Iterable[Path], include_assets: bool = False) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        path = path.expanduser()
        if path.is_file() and path.suffix.lower() == ".md":
            files.append(path)
        elif path.is_dir():
            for child in path.rglob("*.md"):
                parts = {p.lower() for p in child.parts}
                if not include_assets and ("assets" in parts or "images" in parts):
                    continue
                files.append(child)
    return sorted(set(files))


def main() -> int:
    ap = argparse.ArgumentParser(description="Normalize LaTeX delimiters to Obsidian MathJax Markdown.")
    ap.add_argument("paths", nargs="*", type=Path, help="Markdown files or directories. Default: vault/archive_root from config.")
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--include-assets", action="store_true", help="Also process parsed/source markdown under assets/images.")
    args = ap.parse_args()

    cfg = load_config(args.config)
    if args.paths:
        targets = args.paths
    else:
        targets = [Path(str(cfg["vault_path"])).expanduser() / str(cfg.get("archive_root", "论文"))]

    records = []
    for md in iter_markdown_files(targets, include_assets=args.include_assets):
        try:
            old = md.read_text(encoding="utf-8")
            new, changed_segments = normalize_obsidian_math(old)
            if new != old:
                if not args.dry_run:
                    md.write_text(new, encoding="utf-8")
                records.append({"path": str(md), "changed": True, "changed_segments": changed_segments})
        except Exception as exc:
            records.append({"path": str(md), "changed": False, "error": str(exc)})

    print(json.dumps({"ok": True, "dry_run": args.dry_run, "count": len(records), "records": records}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
