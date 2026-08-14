#!/usr/bin/env python3
"""Archive paper PDFs from an inbox into an Obsidian paper archive.

This script performs deterministic work only: scan PDFs, parse Markdown, choose a first-pass
category, create the archive folder/assets/note skeleton, and move inbox originals to a dated
processed folder. The Codex agent should then read the parsed Markdown and fill the structured
summary using references/structured_summary_prompt.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover
    yaml = None

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from parse_pdf_to_md import parse_pdf  # noqa: E402

DEFAULT_CONFIG = Path.home() / ".config" / "paper-analyze.yaml"
DEFAULT_PROCESSED_DIR = "归档"
UNASSIGNED = Path("待分配")


def load_config(path: Path | None) -> dict[str, Any]:
    config_path = (path or DEFAULT_CONFIG).expanduser()
    if not config_path.exists():
        return {}
    if yaml is None:
        raise RuntimeError("PyYAML is required to load the shared paper-analyze configuration")
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise RuntimeError(f"configuration must be a YAML mapping: {config_path}")
    return data

RULES: list[tuple[str, list[str], list[str]]] = [
    ("Robotics/VLA/扩散-流匹配", ["VLA", "Robotics", "Flow-Matching", "Diffusion"], ["flow matching", "diffusion", "diffusion policy", "action flow", "pi_0", "π0", "π_0", "denoising"]),
    ("Robotics/VLA/动作Tokenization", ["VLA", "Robotics", "Action-Tokenization"], ["action token", "tokenization", "fast", "bpe", "discretization", "discrete action"]),
    ("Robotics/VLA/Tactile", ["VLA", "Robotics", "Tactile"], ["tactile", "touch", "contact-rich", "force feedback", "ftp", "manipulation"]),
    ("Robotics/VLA/IL+RL", ["VLA", "Robotics", "IL", "RL"], ["learns from experience", "reinforcement learning", "fine-tuning", "post-training", "experience", "π0.6", "pi_0.6"]),
    ("Robotics/RL/Locomotion/Motion Retargeting", ["Robotics", "RL", "Motion-Retargeting"], ["motion retargeting", "retargeting", "physics-aware", "reactor"]),
    ("Robotics/RL/Locomotion/Motion Tracking", ["Robotics", "Locomotion", "Motion-Tracking"], ["motion tracking", "track any", "humanoid motion", "fall recovery", "locomotion", "disturbances", "robust and generalized"]),
    ("Robotics/VLA/WBC", ["VLA", "Robotics", "WBC", "Humanoid"], ["whole-body", "whole body", "wbc", "humanoid navigation", "teleoperated", "imitation system", "vision-language-action model", "holomotion"]),
    ("Robotics/RL/Locomotion/Motion Generation", ["Robotics", "Locomotion", "Motion-Generation"], ["motion generation", "latent generative", "motionbricks", "sonic", "smart primitives", "real-time motions"]),
    ("Robotics/RL/RL算法", ["Robotics", "RL"], ["ppo", "sac", "policy gradient", "reinforcement learning"]),
    ("Robotics/VLA", ["VLA", "Robotics"], ["vision-language-action", "vla", "robot foundation", "generalist robot", "general robot control"]),
]

@dataclass
class ArchiveRecord:
    pdf: str
    note: str | None
    paper_dir: str | None
    md_asset: str | None
    pdf_asset: str | None
    parse_source: str | None
    category: str | None
    confidence: int
    status: str
    warning: str | None = None
    moved_to: str | None = None


def slug_for_filename(text: str, max_len: int = 120) -> str:
    text = text.strip().replace("\n", " ")
    text = re.sub(r"[\\/:*?\"<>|]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return (text[:max_len].rstrip() or "Untitled Paper")


def extract_metadata_title(pdf: Path) -> str:
    # Fast raw metadata regex first; avoids requiring pypdf just to name folders.
    try:
        data = pdf.read_bytes()[:2_000_000].decode("latin1", errors="ignore")
        m = re.search(r"/Title\s*\((.*?)\)", data, re.S)
        if m:
            title = m.group(1)
            title = title.replace("\\pi", "pi").replace("\\", "")
            title = re.sub(r"\s+", " ", title).strip()
            if title and title.lower() not in {"untitled", "none"}:
                return title
    except Exception:
        pass
    return pdf.stem


def find_existing_companion_md(pdf: Path, inbox: Path) -> Path | None:
    candidates = list(inbox.glob("*.md"))
    if not candidates:
        return None
    def tokens(s: str) -> set[str]:
        s = s.lower().replace("mineru_markdown", "")
        return {t for t in re.findall(r"[a-z0-9π]+", s) if len(t) > 1 and not t.isdigit()}
    pdf_tokens = tokens(pdf.stem)
    if not pdf_tokens:
        return None
    best: tuple[float, Path] | None = None
    for md in candidates:
        md_tokens = tokens(md.stem)
        if not md_tokens:
            continue
        score = len(pdf_tokens & md_tokens) / max(len(pdf_tokens), 1)
        if best is None or score > best[0]:
            best = (score, md)
    if best and best[0] >= 0.45:
        return best[1]
    exact = inbox / f"{pdf.stem}.md"
    return exact if exact.exists() else None


def classify(text: str, existing_dirs: list[Path]) -> tuple[Path, list[str], int, str]:
    # The first line is the title. Title hits are weighted heavily so obvious
    # paper titles like "Less is More for Motion Tracking" are not drowned out
    # by broad terms such as "whole-body" in the abstract/body.
    first, _, rest = text.partition("\n")
    title_hay = first.lower()
    body_hay = rest.lower()
    best_path = UNASSIGNED
    best_tags: list[str] = ["Paper", "待分配"]
    best_score = 0
    matched_terms: list[str] = []
    for rel, tags, keywords in RULES:
        hits: list[str] = []
        score = 0
        for kw in keywords:
            k = kw.lower()
            if k in title_hay:
                score += 5
                hits.append(kw + "[title]")
            elif k in body_hay:
                score += 1
                hits.append(kw)
        if score > best_score:
            best_score = score
            best_path = Path(rel)
            best_tags = tags
            matched_terms = hits
    if best_score == 0:
        return UNASSIGNED, best_tags, 0, "no confident keyword match"
    return best_path, best_tags, best_score, ", ".join(matched_terms[:8])


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    parent = path.parent
    for i in range(2, 1000):
        p = parent / f"{stem}_{i}{suffix}"
        if not p.exists():
            return p
    raise RuntimeError(f"Could not find unique path for {path}")


def rel_wikilink(vault_root: Path, target: Path, alias: str | None = None, embed: bool = False) -> str:
    rel = target.resolve().relative_to(vault_root.resolve()).as_posix()
    inside = rel if alias is None else f"{rel}|{alias}"
    return f"![[{inside}]]" if embed else f"[[{inside}]]"


def yaml_list(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def make_note(
    *,
    title: str,
    note_path: Path,
    pdf_asset: Path,
    md_asset: Path,
    vault_root: Path,
    tags: list[str],
    parse_source: str,
    category: Path,
    confidence: int,
    rationale: str,
) -> str:
    created = date.today().isoformat()
    pdf_link = rel_wikilink(vault_root, pdf_asset, pdf_asset.name, embed=True)
    md_link = rel_wikilink(vault_root, md_asset, md_asset.name)
    return f"""---
tags:
{yaml_list(tags)}
title: {title}
created: {created}
status: inbox
parse_source: {parse_source}
archive_category: {category.as_posix()}
classification_confidence: {confidence}
---

> [!info] 原文资料
> - PDF：{pdf_link}
> - 解析 Markdown：{md_link}
> - Markdown 解析来源：`{parse_source}`
> - 初始分类：`{category.as_posix()}`
> - 分类依据：{rationale}

> [!todo] 结构化总结
> 使用 `$obsidian-paper-archiver` 的 `references/structured_summary_prompt.md`，基于 assets 中的解析 Markdown 完成下方总结。不要只依据摘要；优先使用 Method、Experiments、Limitations、Conclusion 等章节。

## 0. 一句话总结

- 

## 1. 论文信息

| 字段 | 内容 |
| --- | --- |
| 标题 | {title} |
| 归档目录 | `{note_path.parent.relative_to(vault_root).as_posix()}` |
| 解析来源 | `{parse_source}` |

## 2. 背景与问题

- 

## 3. 核心方法

- 

## 4. 关键贡献

- 

## 5. 实验设置与结果

- 

## 6. 局限性与失败案例

- 

## 7. 与已有笔记/论文的关系

- 

## 8. 可复用想法

- 
"""



def find_existing_archived_pdf(vault_root: Path, archive_root: Path, pdf_name: str) -> Path | None:
    root = vault_root / archive_root
    if not root.exists():
        return None
    # Match the current archive convention: <paper-folder>/assets/<pdf>.
    for candidate in root.glob(f"**/assets/{pdf_name}"):
        return candidate
    return None

def archive_one(pdf: Path, *, inbox: Path, vault_root: Path, archive_root: Path, processed_root: Path, dry_run: bool, no_mineru: bool, keep_source: bool, timeout: int, use_existing_md: bool) -> ArchiveRecord:
    existing_md = find_existing_companion_md(pdf, inbox)
    already_asset = find_existing_archived_pdf(vault_root, archive_root, pdf.name)
    resume_dir: Path | None = None
    if already_asset is not None:
        paper_folder = already_asset.parent.parent
        note_guess = next(paper_folder.glob("*.md"), None)
        asset_md_guess = next((p for p in already_asset.parent.glob("*.md") if p.name != (note_guess.name if note_guess else "")), None)
        if note_guess is not None and asset_md_guess is not None:
            moved_to = None
            if not dry_run and not keep_source:
                processed_root.mkdir(parents=True, exist_ok=True)
                dest_pdf = unique_path(processed_root / pdf.name)
                shutil.move(str(pdf), str(dest_pdf))
                moved_to = str(dest_pdf)
                if existing_md and existing_md.exists():
                    dest_md = unique_path(processed_root / existing_md.name)
                    shutil.move(str(existing_md), str(dest_md))
            return ArchiveRecord(str(pdf), str(note_guess), str(paper_folder), str(asset_md_guess), str(already_asset), None, None, 0, "already-archived" if not dry_run else "already-archived-dry-run", warning="PDF with same filename and note/assets markdown already exist in archive; skipped duplicate creation", moved_to=moved_to)
        # Resume an incomplete folder (e.g. PDF asset was copied but parsing/note creation failed).
        resume_dir = paper_folder

    title = slug_for_filename(resume_dir.name if resume_dir else extract_metadata_title(pdf))
    parse_preview = (existing_md.read_text(encoding="utf-8", errors="replace")[:60000] if existing_md else pdf.stem)
    category, tags, confidence, rationale = classify(title + "\n" + parse_preview, list((vault_root / archive_root).glob("**/")) if (vault_root / archive_root).exists() else [])
    if resume_dir:
        try:
            category = resume_dir.parent.relative_to(vault_root / archive_root)
        except ValueError:
            pass
    if category == UNASSIGNED:
        tags = ["Paper", "待分配"]
    paper_dir = resume_dir or (vault_root / archive_root / category / title)
    note_path = paper_dir / f"{title}.md"
    assets_dir = paper_dir / "assets"
    pdf_asset = already_asset if already_asset is not None else assets_dir / pdf.name
    md_asset = assets_dir / f"{slug_for_filename(pdf.stem, 90)}.md"

    if dry_run:
        status = "resume-dry-run" if resume_dir else "dry-run"
        warning = "incomplete archive folder exists; will resume parsing and note creation" if resume_dir else (None if confidence else "needs manual category assignment")
        return ArchiveRecord(str(pdf), str(note_path), str(paper_dir), str(md_asset), str(pdf_asset), None, category.as_posix(), confidence, status, warning=warning)

    assets_dir.mkdir(parents=True, exist_ok=True)
    if already_asset is None:
        if pdf_asset.exists():
            pdf_asset = unique_path(pdf_asset)
        shutil.copy2(pdf, pdf_asset)

    parsed = parse_pdf(pdf, out_path=md_asset, prefer_existing_md=(existing_md if use_existing_md else None), use_mineru=not no_mineru, timeout=timeout)
    if not parsed.ok:
        return ArchiveRecord(str(pdf), None, str(paper_dir), None, str(pdf_asset), parsed.source, category.as_posix(), confidence, "parse-failed", warning=parsed.error)

    if not note_path.exists():
        note = make_note(
            title=title,
            note_path=note_path,
            pdf_asset=pdf_asset,
            md_asset=Path(parsed.markdown_path or md_asset),
            vault_root=vault_root,
            tags=tags,
            parse_source=parsed.source,
            category=category,
            confidence=confidence,
            rationale=rationale,
        )
        note_path.write_text(note, encoding="utf-8")

    moved_to = None
    if not keep_source:
        processed_root.mkdir(parents=True, exist_ok=True)
        dest_pdf = unique_path(processed_root / pdf.name)
        shutil.move(str(pdf), str(dest_pdf))
        moved_to = str(dest_pdf)
        if existing_md and existing_md.exists():
            dest_md = unique_path(processed_root / existing_md.name)
            shutil.move(str(existing_md), str(dest_md))

    status = "archived" if confidence else "archived-needs-category-review"
    return ArchiveRecord(str(pdf), str(note_path), str(paper_dir), str(parsed.markdown_path or md_asset), str(pdf_asset), parsed.source, category.as_posix(), confidence, status, warning=(None if confidence else "placed under 待分配; please review category"), moved_to=moved_to)


def main() -> int:
    ap = argparse.ArgumentParser(description="Scan a paper inbox and create Obsidian archive folders.")
    ap.add_argument("--config", type=Path, default=None, help="Shared config; default: ~/.config/paper-analyze.yaml")
    ap.add_argument("--inbox", type=Path, default=None)
    ap.add_argument("--vault", type=Path, default=None)
    ap.add_argument("--archive-root", type=Path, default=None, help="Relative to vault root")
    ap.add_argument("--processed-dir-name", default=None)
    ap.add_argument("--recursive", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-mineru", action="store_true", help="Skip MinerU API and go straight to local fallback")
    ap.add_argument("--keep-source", action="store_true", help="Do not move processed inbox files into inbox/归档/YYYY-MM-DD")
    ap.add_argument("--use-existing-md", action="store_true", help="Use an existing companion Markdown from the inbox instead of calling MinerU")
    ap.add_argument("--timeout", type=int, default=420)
    args = ap.parse_args()

    cfg = load_config(args.config)
    inbox_value = args.inbox or cfg.get("inbox")
    vault_value = args.vault or cfg.get("vault_path")
    if not inbox_value or not vault_value:
        ap.error("inbox and vault_path are required via --inbox/--vault or ~/.config/paper-analyze.yaml")
    archive_root = args.archive_root or Path(str(cfg.get("archive_root") or "论文"))
    processed_dir_name = args.processed_dir_name or str(cfg.get("processed_dir_name") or DEFAULT_PROCESSED_DIR)

    inbox = Path(str(inbox_value)).expanduser().resolve()
    vault = Path(str(vault_value)).expanduser().resolve()
    processed_root = inbox / processed_dir_name / date.today().isoformat()

    if not inbox.exists():
        print(json.dumps({"ok": False, "error": f"inbox does not exist: {inbox}"}, ensure_ascii=False))
        return 2
    pattern = "**/*.pdf" if args.recursive else "*.pdf"
    processed_base = inbox / processed_dir_name
    def under_processed_base(path: Path) -> bool:
        try:
            path.resolve().relative_to(processed_base.resolve())
            return True
        except ValueError:
            return False
    pdfs = [p for p in sorted(inbox.glob(pattern)) if not under_processed_base(p)]
    records: list[ArchiveRecord] = []
    for pdf in pdfs:
        records.append(archive_one(pdf, inbox=inbox, vault_root=vault, archive_root=archive_root, processed_root=processed_root, dry_run=args.dry_run, no_mineru=args.no_mineru, keep_source=args.keep_source, timeout=args.timeout, use_existing_md=args.use_existing_md))
    out = {"ok": True, "inbox": str(inbox), "vault": str(vault), "archive_root": str(archive_root), "processed_root": str(processed_root), "count": len(records), "records": [asdict(r) for r in records]}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if all(r.status not in {"parse-failed"} for r in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
