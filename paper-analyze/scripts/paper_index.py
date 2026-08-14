#!/usr/bin/env python3
from __future__ import annotations

"""Generate a managed Obsidian navigation page for archived paper notes."""

import argparse
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except Exception:  # pragma: no cover - the parent skill already requires PyYAML
    yaml = None

import paper_analyze_legacy as legacy


MANAGED_MARKER = "<!-- paper-analyze:paper-index -->"
DEFAULT_FILENAME = "论文导航.md"
CSS_CLASS = "paper-index-hierarchy"
CSS_SNIPPET_NAME = CSS_CLASS
CSS_ASSET_PATH = Path(__file__).resolve().parents[1] / "assets" / f"{CSS_SNIPPET_NAME}.css"


@dataclass
class PaperIndexEntry:
    title: str
    note_path: str
    category: str
    published: str
    authors: str
    document_id: str
    source_type: str
    tags: list[str]
    status: str


@dataclass
class PaperIndexResult:
    status: str
    path: str
    paper_count: int
    note_count: int
    duplicate_note_count: int
    category_count: int
    live_category_count: int
    changed: bool
    dry_run: bool
    skipped_invalid: int = 0
    css_changed: bool = False


def _frontmatter(text: str) -> dict[str, Any] | None:
    if yaml is None or not text.startswith("---"):
        return None
    match = re.match(r"^---\s*\n(.*?)\n---(?:\s*\n|$)", text, flags=re.S)
    if not match:
        return None
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _clean_inline(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _wiki_alias(value: Any) -> str:
    return _clean_inline(value).replace("|", "\\|")


def _code_span(value: Any) -> str:
    clean = _clean_inline(value).replace(chr(96), "’")
    return chr(96) + clean + chr(96)


def _short_tags(value: Any, limit: int = 4) -> list[str]:
    if isinstance(value, str):
        raw = [value]
    elif isinstance(value, (list, tuple)):
        raw = [str(item) for item in value]
    else:
        raw = []
    result: list[str] = []
    generic = {"paper", "robotics", "arxiv"}
    for item in raw:
        clean = re.sub(r"\s+", " ", item).strip()
        if clean and clean.casefold() not in generic and clean not in result:
            result.append(clean)
    return result[:limit]


def _category_from_path(note: Path, archive_root: Path) -> str:
    try:
        relative = note.parent.relative_to(archive_root)
    except ValueError:
        return "其他"
    parts = list(relative.parts)
    return "/".join(parts[:-1]) if len(parts) > 1 else (parts[0] if parts else "其他")


def collect_papers(cfg: dict[str, Any]) -> tuple[list[PaperIndexEntry], int]:
    vault = Path(str(cfg["vault_path"])).expanduser().resolve()
    archive_root = vault / Path(str(cfg.get("archive_root") or "论文/归档"))
    entries: list[PaperIndexEntry] = []
    skipped_invalid = 0
    if not archive_root.exists():
        return entries, skipped_invalid

    for note in sorted(archive_root.rglob("*.md")):
        try:
            relative = note.relative_to(archive_root)
        except ValueError:
            continue
        if any(part.casefold() in {"assets", "images"} for part in relative.parts):
            continue
        try:
            text = note.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            skipped_invalid += 1
            continue
        metadata = _frontmatter(text)
        if metadata is None:
            continue
        # Require the archive's main-paper identity fields. This excludes QA,
        # supplementary notes, parsed Markdown, and this generated index.
        if not metadata.get("source_type") or not (
            metadata.get("document_id") or metadata.get("arxiv_id")
        ):
            continue
        title = str(metadata.get("title") or note.stem).strip() or note.stem
        category = str(metadata.get("domain") or "").strip() or _category_from_path(note, archive_root)
        note_link = note.relative_to(vault).with_suffix("").as_posix()
        entries.append(PaperIndexEntry(
            title=title,
            note_path=note_link,
            category=category,
            published=str(metadata.get("published") or metadata.get("published_date") or "").strip(),
            authors=str(metadata.get("authors") or "").strip(),
            document_id=str(metadata.get("arxiv_id") or metadata.get("document_id") or "").strip(),
            source_type=str(metadata.get("source_type") or "").strip(),
            tags=_short_tags(metadata.get("tags")),
            status=str(metadata.get("status") or "").strip(),
        ))
    return entries, skipped_invalid


def _index_target(cfg: dict[str, Any]) -> tuple[Path, Path]:
    vault = Path(str(cfg["vault_path"])).expanduser().resolve()
    archive_root = vault / Path(str(cfg.get("archive_root") or "论文/归档"))
    filename = str(cfg.get("paper_index_filename") or DEFAULT_FILENAME).strip()
    candidate = Path(filename)
    if candidate.name != filename or candidate.suffix.casefold() != ".md":
        raise ValueError("paper_index_filename must be a Markdown filename in archive_root")
    return archive_root, archive_root / candidate


def _entry_sort_key(entry: PaperIndexEntry) -> tuple[str, str]:
    # ISO dates sort correctly as text. Invert digits to get newest first while
    # preserving a deterministic title tiebreaker without reverse-sorting title.
    published = re.sub(r"\D", "", entry.published)[:8]
    inverted = "".join(str(9 - int(char)) for char in published.ljust(8, "0"))
    return inverted, entry.title.casefold()


def _document_key(entry: PaperIndexEntry) -> str:
    value = entry.document_id.strip().casefold()
    return re.sub(r"v\d+$", "", value) or entry.note_path.casefold()


def _category_tree(
    grouped: dict[str, list[PaperIndexEntry]],
) -> dict[str, Any]:
    root: dict[str, Any] = {"papers": [], "children": {}}
    for category in sorted(grouped):
        parts = [part for part in category.split("/") if part] or ["其他"]
        node = root
        for part in parts:
            node = node["children"].setdefault(
                part, {"papers": [], "children": {}}
            )
        node["papers"].extend(grouped[category])
    return root


def _component_sort_key(value: str) -> tuple[bool, str]:
    return value == "其他", value.casefold()


def _entry_lines(entry: PaperIndexEntry) -> list[str]:
    lines = [
        f"> - **[[{entry.note_path}|{_wiki_alias(entry.title)}]]**  ",
        f">   {_code_span(entry.published or '--')}" + ("  " if entry.tags else ""),
    ]
    if entry.tags:
        lines.append(">   " + " · ".join(_code_span(tag) for tag in entry.tags))
    return lines


def _append_paper_callout(
    lines: list[str],
    papers: list[PaperIndexEntry],
) -> None:
    sorted_papers = sorted(papers, key=_entry_sort_key)
    lines.extend([
        f"> [!abstract]- 展开 {len(sorted_papers)} 篇论文",
        ">",
    ])
    for index, entry in enumerate(sorted_papers):
        lines.extend(_entry_lines(entry))
        if index < len(sorted_papers) - 1:
            lines.extend([">", "> ---", ">"])
        else:
            lines.append(">")
    lines.append("")


def _append_category_sections(
    lines: list[str],
    *,
    grouped: dict[str, list[PaperIndexEntry]],
    live_set: set[str],
) -> None:
    tree = _category_tree(grouped)

    def visit(node: dict[str, Any], prefix: list[str], depth: int) -> None:
        for component in sorted(node["children"], key=_component_sort_key):
            child = node["children"][component]
            path = "/".join(prefix + [component])
            papers = child["papers"]
            stale = bool(papers) and path not in live_set
            heading_level = min(depth + 2, 6)
            heading = _clean_inline(component) + (" ⚠" if stale else "")
            lines.extend([f"{'#' * heading_level} {heading}", ""])
            if stale:
                lines.extend([
                    "> [!warning] 非实时分类",
                    "> 此分类不属于当前实时叶子目录。",
                    "",
                ])
            if papers:
                _append_paper_callout(lines, papers)
            visit(child, prefix + [component], depth + 1)

    visit(tree, [], 0)


def render_paper_index(
    *,
    entries: list[PaperIndexEntry],
    live_categories: list[str],
    generated_date: str | None = None,
) -> str:
    generated = generated_date or datetime.now().astimezone().date().isoformat()
    grouped: dict[str, list[PaperIndexEntry]] = {}
    documents: dict[str, list[PaperIndexEntry]] = {}
    for entry in entries:
        grouped.setdefault(entry.category or "其他", []).append(entry)
        documents.setdefault(_document_key(entry), []).append(entry)
    live_set = set(live_categories)
    unique_paper_count = len(documents)
    duplicate_note_count = len(entries) - unique_paper_count
    stale_categories = [category for category in grouped if category not in live_set]
    duplicate_documents = {
        key: values for key, values in documents.items() if len(values) > 1
    }

    lines = [
        "---",
        "paper_index: true",
        'title: "论文导航"',
        f'generated: "{generated}"',
        f"paper_count: {unique_paper_count}",
        f"paper_note_count: {len(entries)}",
        f"duplicate_note_count: {duplicate_note_count}",
        f"category_count: {len(grouped)}",
        f"live_category_count: {len(live_categories)}",
        'paper_index_layout: "hierarchical-headings"',
        "cssclasses:",
        f"  - {CSS_CLASS}",
        "---",
        MANAGED_MARKER,
        "# 论文导航",
        "",
        "> [!info] 自动维护",
        f"> 共收录 **{unique_paper_count}** 篇唯一论文（**{len(entries)}** 个主笔记），分布于 **{len(grouped)}** 个有论文的分类；实时叶子分类共 **{len(live_categories)}** 个。",
        f"> 最近维护：{generated}。此页由 {chr(96)}paper-analyze{chr(96)} 生成，请在论文主笔记中维护属性。",
        "",
    ]
    _append_category_sections(lines, grouped=grouped, live_set=live_set)

    if stale_categories or duplicate_documents:
        lines.extend(["## 数据质量提示", ""])
        if stale_categories:
            lines.append(
                f"以下 frontmatter {_code_span('domain')} 不属于当前实时叶子目录，分类标题以 ⚠ 标记："
            )
            lines.append("")
            for category in sorted(stale_categories):
                lines.append(f"- {_code_span(category)}：{len(grouped[category])} 篇")
            lines.append("")
        if duplicate_documents:
            lines.append("以下文档 ID 对应多个主笔记：")
            lines.append("")
            for key, values in sorted(duplicate_documents.items()):
                links = "、".join(
                    f"[[{entry.note_path}|{_wiki_alias(entry.title)}]]"
                    for entry in values
                )
                lines.append(f"- {_code_span(key)}：{links}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{path.stem}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp_name, mode)
        Path(temp_name).replace(path)
    except Exception:
        try:
            Path(temp_name).unlink()
        except OSError:
            pass
        raise


def _appearance_with_css_enabled(path: Path) -> tuple[str, bool]:
    old_content = (
        path.read_text(encoding="utf-8", errors="strict")
        if path.exists()
        else ""
    )
    if old_content:
        try:
            data = json.loads(old_content)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"refusing to overwrite malformed Obsidian appearance config: {path}"
            ) from exc
        if not isinstance(data, dict):
            raise RuntimeError(
                f"refusing to overwrite non-object Obsidian appearance config: {path}"
            )
    else:
        data = {}

    enabled = data.get("enabledCssSnippets")
    if enabled is None:
        enabled = []
        data["enabledCssSnippets"] = enabled
    if not isinstance(enabled, list) or not all(
        isinstance(item, str) for item in enabled
    ):
        raise RuntimeError(
            f"enabledCssSnippets must be a list of strings: {path}"
        )
    if CSS_SNIPPET_NAME in enabled:
        return old_content, False

    enabled.append(CSS_SNIPPET_NAME)
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n", True


def _ensure_hierarchy_css(vault: Path, *, dry_run: bool) -> bool:
    if not CSS_ASSET_PATH.is_file():
        raise RuntimeError(f"missing paper index CSS asset: {CSS_ASSET_PATH}")
    css_content = CSS_ASSET_PATH.read_text(encoding="utf-8")
    css_target = vault / ".obsidian" / "snippets" / f"{CSS_SNIPPET_NAME}.css"
    old_css = (
        css_target.read_text(encoding="utf-8", errors="ignore")
        if css_target.exists()
        else ""
    )
    css_changed = old_css != css_content

    appearance_target = vault / ".obsidian" / "appearance.json"
    appearance_content, appearance_changed = _appearance_with_css_enabled(
        appearance_target
    )

    if not dry_run:
        if css_changed:
            _atomic_write(css_target, css_content)
        if appearance_changed:
            _atomic_write(appearance_target, appearance_content)
    return css_changed or appearance_changed


def update_paper_index(
    cfg: dict[str, Any],
    *,
    dry_run: bool = False,
    generated_date: str | None = None,
) -> PaperIndexResult:
    archive_root, target = _index_target(cfg)
    entries, skipped_invalid = collect_papers(cfg)
    live_categories = legacy.discover_leaf_categories(cfg)
    vault = Path(str(cfg["vault_path"])).expanduser().resolve()
    content = render_paper_index(
        entries=entries,
        live_categories=live_categories,
        generated_date=generated_date,
    )
    old_content = (
        target.read_text(encoding="utf-8", errors="ignore")
        if target.exists()
        else ""
    )
    if old_content and MANAGED_MARKER not in old_content:
        raise RuntimeError(f"refusing to overwrite unmanaged index file: {target}")
    index_changed = old_content != content

    css_changed = False
    if bool(cfg.get("maintain_paper_index_css", True)):
        css_changed = _ensure_hierarchy_css(vault, dry_run=dry_run)

    if index_changed and not dry_run:
        _atomic_write(target, content)

    return PaperIndexResult(
        status="index-preview" if dry_run else "index-updated",
        path=str(target),
        paper_count=len({_document_key(entry) for entry in entries}),
        note_count=len(entries),
        duplicate_note_count=len(entries) - len(
            {_document_key(entry) for entry in entries}
        ),
        category_count=len({entry.category for entry in entries}),
        live_category_count=len(live_categories),
        changed=index_changed or css_changed,
        dry_run=dry_run,
        skipped_invalid=skipped_invalid,
        css_changed=css_changed,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the managed Obsidian paper navigation page.")
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        result = update_paper_index(legacy.load_config(args.config), dry_run=args.dry_run)
    except Exception as exc:
        print(json.dumps({"ok": False, "status": "index-failed", "warning": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({"ok": True, **asdict(result)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
