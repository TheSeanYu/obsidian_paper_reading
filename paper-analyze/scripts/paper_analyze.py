#!/usr/bin/env python3
from __future__ import annotations

"""Paper archive entrypoint with semantic preflight and safe category selection.

The mature parsing/archive implementation remains in ``paper_analyze_legacy``.
This module adds classification v2, metadata-only arXiv preview, explicit/agent
overrides, and an optional curses selector while preserving public helpers used
by companion scripts.
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

import requests

import paper_analyze_legacy as legacy
from paper_analyze_legacy import *  # noqa: F401,F403 - compatibility re-export
from category_classifier import ClassificationDecision, classify_categories
from category_selector import CategorySelectionCancelled, select_category
from paper_index import update_paper_index
from resolve_source import extract_source_reference, normalize_arxiv_id, resolve_source


@dataclass
class AnalyzeRecord:
    input: str
    status: str
    source_type: str | None = None
    title: str | None = None
    folder: str | None = None
    note: str | None = None
    pdf_asset: str | None = None
    md_asset: str | None = None
    parse_source: str | None = None
    images_dir: str | None = None
    image_count: int = 0
    category: str | None = None
    classification_method: str | None = None
    classification_status: str | None = None
    classification_score: int | None = None
    classification_margin: int | None = None
    classification_rationale: str | None = None
    classification_candidates: list[dict[str, Any]] | None = None
    warning: str | None = None
    moved_to: str | None = None


@dataclass
class PreparedPaper:
    input_value: str
    source_input: str
    work: Path
    source: dict[str, Any]
    title: str
    folder_name: str
    note_stem: str
    classification: ClassificationDecision
    category: str | None = None
    classification_method: str | None = None
    classification_rationale: str | None = None


def fetch_arxiv_metadata(arxiv_id: str) -> dict[str, Any]:
    """Fetch metadata plus arXiv subject categories without downloading the PDF."""
    base = re.sub(r"v\d+$", "", arxiv_id, flags=re.I)
    url = f"https://export.arxiv.org/api/query?id_list={base}"
    try:
        response = requests.get(url, timeout=30, headers={"User-Agent": "paper-analyze-skill/2.0"})
        response.raise_for_status()
        root = ET.fromstring(response.text)
        ns = {
            "a": "http://www.w3.org/2005/Atom",
            "arxiv": "http://arxiv.org/schemas/atom",
        }
        entry = root.find("a:entry", ns)
        if entry is None:
            return legacy.fetch_arxiv_html_metadata(base)

        def text(name: str) -> str:
            element = entry.find(f"a:{name}", ns)
            return re.sub(r"\s+", " ", (element.text or "")).strip() if element is not None else ""

        authors = ", ".join(
            re.sub(r"\s+", " ", (author.find("a:name", ns).text or "")).strip()
            for author in entry.findall("a:author", ns)
            if author.find("a:name", ns) is not None
        )
        title = text("title")
        if not title:
            return legacy.fetch_arxiv_html_metadata(base)
        categories = [
            str(element.attrib.get("term") or "").strip()
            for element in entry.findall("a:category", ns)
            if str(element.attrib.get("term") or "").strip()
        ]
        primary = entry.find("arxiv:primary_category", ns)
        primary_category = str(primary.attrib.get("term") or "").strip() if primary is not None else ""
        return {
            "title": title,
            "abstract": text("summary"),
            "published_date": text("published")[:10],
            "authors": authors,
            "source_url": f"https://arxiv.org/abs/{base}",
            "pdf_url": f"https://arxiv.org/pdf/{base}",
            "primary_category": primary_category,
            "arxiv_categories": categories,
        }
    except Exception:
        return legacy.fetch_arxiv_html_metadata(base)


def _arxiv_metadata_stub(source_input: str) -> dict[str, Any] | None:
    raw = extract_source_reference(source_input)
    arxiv_id = normalize_arxiv_id(raw)
    if not arxiv_id:
        return None
    base = re.sub(r"v\d+$", "", arxiv_id, flags=re.I)
    source = {
        "source_type": "arxiv",
        "original_input": source_input,
        "source_url": f"https://arxiv.org/abs/{arxiv_id}",
        "canonical_url": f"https://arxiv.org/abs/{arxiv_id}",
        "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}",
        "selected_pdf_url": f"https://arxiv.org/pdf/{arxiv_id}",
        "document_id": base,
        "arxiv_id": arxiv_id,
        "title": "",
        "authors": "",
        "published_date": "",
        "site_name": "arXiv",
        "content_type": "application/pdf",
    }
    metadata = fetch_arxiv_metadata(arxiv_id)
    for key, value in metadata.items():
        if value and not source.get(key):
            source[key] = value
    return source


def _classification_abstract(source: dict[str, Any]) -> str:
    abstract = str(source.get("abstract") or "").strip()
    if abstract:
        return abstract
    if source.get("text"):
        return str(source.get("text"))[:10_000]
    for key in ("local_text", "local_landing_text"):
        value = source.get(key)
        if value:
            try:
                return legacy._before_references(
                    Path(str(value)).read_text(encoding="utf-8", errors="ignore")
                )[:10_000]
            except Exception:
                pass
    pdf_value = source.get("local_pdf")
    if pdf_value:
        try:
            import fitz

            chunks: list[str] = []
            with fitz.open(str(pdf_value)) as document:
                for page in list(document)[:2]:
                    chunks.append(page.get_text() or "")
            return "\n".join(chunks)[:10_000]
        except Exception:
            pass
    return ""


def prepare_one(input_value: str, cfg: dict[str, Any], *, work_root: Path) -> PreparedPaper | AnalyzeRecord:
    source_input = (
        str(Path(input_value).expanduser())
        if not re.match(r"https?://|arxiv:", input_value, re.I)
        else input_value
    )
    work = work_root / re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(input_value).stem)[:80]
    work.mkdir(parents=True, exist_ok=True)
    try:
        source = _arxiv_metadata_stub(source_input) or resolve_source(source_input, str(work))
    except Exception as exc:
        return AnalyzeRecord(input_value, "resolve-failed", warning=str(exc))

    if source.get("source_type") == "arxiv" and source.get("arxiv_id") and not source.get("abstract"):
        metadata = fetch_arxiv_metadata(str(source["arxiv_id"]))
        for key, value in metadata.items():
            if value and not source.get(key):
                source[key] = value
    title = legacy.clean_filename(legacy.source_title_or_fallback(source, input_value))
    folder_name, note_stem = legacy.folder_name_for_title(title)
    decision = classify_categories(
        title=title,
        abstract=_classification_abstract(source),
        categories=legacy.discover_leaf_categories(cfg),
        cfg=cfg,
    )
    return PreparedPaper(
        input_value,
        source_input,
        work,
        source,
        title,
        folder_name,
        note_stem,
        decision,
    )


def classify(text: str, cfg: dict[str, Any]) -> tuple[str, list[str], int, str]:
    """Compatibility wrapper for callers of the original tuple API."""
    title, _, abstract = text.partition("\n")
    decision = classify_categories(
        title=title,
        abstract=abstract,
        categories=legacy.discover_leaf_categories(cfg),
        cfg=cfg,
    )
    category = decision.recommended_category if decision.status == "confident" else str(cfg.get("unknown_category") or "其他")
    return category, legacy.tags_for_category(category), decision.score, decision.rationale


def _candidate_dicts(decision: ClassificationDecision) -> list[dict[str, Any]]:
    return [candidate.to_dict() for candidate in decision.candidates]


def _select_prepared(
    prepared: PreparedPaper,
    cfg: dict[str, Any],
    *,
    category_override: str | None,
    category_reason: str | None,
    choose_category: bool,
    no_category_prompt: bool,
) -> None:
    categories = legacy.discover_leaf_categories(cfg)
    unknown = str(cfg.get("unknown_category") or "其他")
    decision = prepared.classification
    if category_override:
        prepared.category = category_override
        prepared.classification_method = "agent" if category_reason else "explicit"
        prepared.classification_rationale = category_reason or "explicit CLI category override"
        return

    should_prompt = choose_category or (
        decision.status != "confident"
        and not no_category_prompt
        and sys.stdin.isatty()
        and sys.stdout.isatty()
    )
    if should_prompt:
        prepared.category = select_category(
            title=prepared.title,
            categories=categories,
            candidates=_candidate_dicts(decision),
            status=decision.status,
            rationale=decision.rationale,
        )
        prepared.classification_method = "manual-tui"
        prepared.classification_rationale = (
            f"manual terminal selection; local result was {decision.status}: {decision.rationale}"
        )
    elif decision.status == "confident":
        prepared.category = decision.recommended_category
        prepared.classification_method = "local-v2"
        prepared.classification_rationale = decision.rationale
    else:
        prepared.category = unknown
        prepared.classification_method = "fallback"
        prepared.classification_rationale = (
            f"{decision.status}; non-interactive conservative fallback to {unknown}: {decision.rationale}"
        )


def _materialize_source(prepared: PreparedPaper) -> None:
    source = prepared.source
    if source.get("source_type") != "arxiv" or source.get("local_pdf"):
        return
    fetched = resolve_source(prepared.source_input, str(prepared.work))
    for key, value in fetched.items():
        if value:
            source[key] = value


def _classification_frontmatter(
    *,
    method: str,
    decision: ClassificationDecision,
    rationale: str,
) -> str:
    confidence = str(decision.score) if method == "local-v2" else "null"
    candidates = json.dumps(_candidate_dicts(decision)[:3], ensure_ascii=False)
    return "\n".join([
        f"classification_confidence: {confidence}",
        f"classification_method: {json.dumps(method, ensure_ascii=False)}",
        f"classification_status: {json.dumps(decision.status, ensure_ascii=False)}",
        f"classification_score: {decision.score}",
        f"classification_margin: {decision.margin}",
        f"classification_rationale: {json.dumps(rationale, ensure_ascii=False)}",
        f"classification_candidates: {candidates}",
    ])


def _make_note(
    *,
    prepared: PreparedPaper,
    cfg: dict[str, Any],
    category: str,
    tags: list[str],
    note_path: Path,
    pdf_asset: Path | None,
    md_asset: Path | None,
    image_index: Path | None,
    image_count: int,
    parse_source: str | None,
) -> str:
    decision = prepared.classification
    method = prepared.classification_method or "fallback"
    rationale = prepared.classification_rationale or decision.rationale
    text = legacy.make_note(
        title=prepared.title,
        source=prepared.source,
        cfg=cfg,
        category=category,
        tags=tags,
        confidence=decision.score,
        rationale=rationale,
        note_path=note_path,
        pdf_asset=pdf_asset,
        md_asset=md_asset,
        image_index=image_index,
        image_count=image_count,
        parse_source=parse_source,
    )
    return re.sub(
        r"^classification_confidence:.*$",
        lambda _match: _classification_frontmatter(
            method=method, decision=decision, rationale=rationale
        ),
        text,
        count=1,
        flags=re.M,
    )


def _record(
    prepared: PreparedPaper,
    status: str,
    *,
    folder: str | None = None,
    note: str | None = None,
    pdf_asset: str | None = None,
    md_asset: str | None = None,
    parse_source: str | None = None,
    images_dir: str | None = None,
    image_count: int = 0,
    warning: str | None = None,
    moved_to: str | None = None,
) -> AnalyzeRecord:
    decision = prepared.classification
    return AnalyzeRecord(
        input=prepared.input_value,
        status=status,
        source_type=str(prepared.source.get("source_type") or "") or None,
        title=prepared.title,
        folder=folder,
        note=note,
        pdf_asset=pdf_asset,
        md_asset=md_asset,
        parse_source=parse_source,
        images_dir=images_dir,
        image_count=image_count,
        category=prepared.category,
        classification_method=prepared.classification_method,
        classification_status=decision.status,
        classification_score=decision.score,
        classification_margin=decision.margin,
        classification_rationale=prepared.classification_rationale or decision.rationale,
        classification_candidates=_candidate_dicts(decision)[:3],
        warning=warning,
        moved_to=moved_to,
    )


def archive_prepared(
    prepared: PreparedPaper,
    cfg: dict[str, Any],
    *,
    dry_run: bool,
    keep_source: bool,
    no_images: bool,
    no_mineru: bool,
    use_existing_md: bool,
    from_inbox: bool,
) -> AnalyzeRecord:
    category = prepared.category or str(cfg.get("unknown_category") or "其他")
    vault = Path(cfg["vault_path"]).expanduser().resolve()
    archive_root = Path(str(cfg.get("archive_root", "论文/归档")))
    paper_dir = vault / archive_root / category / prepared.folder_name
    assets = paper_dir / "assets"
    images_dir = assets / "images"
    note_path = paper_dir / f"{prepared.note_stem}.md"

    if dry_run:
        return _record(
            prepared,
            "dry-run",
            folder=str(paper_dir),
            note=str(note_path),
            md_asset=str(assets / f"{prepared.note_stem}.md"),
            images_dir=str(images_dir),
        )

    try:
        _materialize_source(prepared)
    except Exception as exc:
        return _record(prepared, "resolve-failed", folder=str(paper_dir), warning=str(exc))

    source = prepared.source
    local_pdf = (
        Path(str(source.get("local_pdf"))).expanduser()
        if source.get("local_pdf")
        else None
    )
    pdf_asset = assets / (local_pdf.name if local_pdf else f"{prepared.note_stem}.pdf") if local_pdf else None
    md_asset = assets / f"{prepared.note_stem}.md"
    image_index = images_dir / "index.md"
    assets.mkdir(parents=True, exist_ok=True)

    parse_source: str | None = None
    parse_warning: str | None = None
    if local_pdf and local_pdf.exists():
        if pdf_asset and not pdf_asset.exists():
            shutil.copy2(local_pdf, pdf_asset)
        existing_md = None
        if use_existing_md:
            companion = local_pdf.with_suffix(".md")
            existing_md = companion if companion.exists() else None
        if source.get("source_type") == "arxiv" and source.get("arxiv_id"):
            ok, error = legacy.extract_arxiv_tex_markdown(str(source["arxiv_id"]), md_asset)
            if ok:
                parse_source = "arxiv-source-tex"
            else:
                parse_warning = "arxiv source unavailable: " + (error or "unknown")
        if parse_source is None:
            parsed = legacy.parse_pdf(
                local_pdf,
                out_path=md_asset,
                prefer_existing_md=existing_md,
                use_mineru=not no_mineru,
            )
            if parsed.ok:
                parse_source = parsed.source
                if parsed.error:
                    parse_warning = parsed.error
            else:
                return _record(
                    prepared,
                    "parse-failed",
                    folder=str(paper_dir),
                    pdf_asset=str(pdf_asset) if pdf_asset else None,
                    parse_source=parsed.source,
                    warning=parsed.error,
                )
    else:
        md_asset.write_text(
            source.get("text") or source.get("abstract") or json.dumps(source, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        parse_source = str(source.get("source_type") or "metadata-only")

    image_count = 0
    image_warning = None
    if (
        not no_images
        and cfg.get("extract_images", True)
        and local_pdf
        and local_pdf.exists()
    ):
        images_dir.mkdir(parents=True, exist_ok=True)
        image_source = source.get("arxiv_id") or source.get("selected_pdf_url") or str(local_pdf)
        image_count, image_warning = legacy.run_image_extract(str(image_source), images_dir, image_index)

    source.update(
        legacy.detect_external_links(
            source,
            md_asset if md_asset.exists() else None,
            pdf_asset if pdf_asset and pdf_asset.exists() else local_pdf,
        )
    )
    tags = legacy.tags_for_category(category)
    if not note_path.exists():
        note_path.write_text(
            _make_note(
                prepared=prepared,
                cfg=cfg,
                category=category,
                tags=tags,
                note_path=note_path,
                pdf_asset=pdf_asset,
                md_asset=md_asset,
                image_index=image_index,
                image_count=image_count,
                parse_source=parse_source,
            ),
            encoding="utf-8",
        )
    legacy.upsert_link_frontmatter(note_path, source)

    moved_to = None
    if from_inbox and local_pdf and local_pdf.exists() and not keep_source:
        inbox = Path(cfg.get("inbox", "")).expanduser().resolve()
        processed = inbox / str(cfg.get("processed_dir_name", "归档")) / date.today().isoformat()
        processed.mkdir(parents=True, exist_ok=True)
        destination = legacy.unique_path(processed / local_pdf.name)
        try:
            shutil.move(str(local_pdf), str(destination))
            moved_to = str(destination)
            sidecar = local_pdf.with_suffix(".md")
            if sidecar.exists():
                shutil.move(str(sidecar), str(legacy.unique_path(processed / sidecar.name)))
        except Exception as exc:
            parse_warning = "; ".join(filter(None, [parse_warning, f"move failed: {exc}"]))

    warnings = [parse_warning, image_warning]
    if prepared.classification_method == "fallback":
        warnings.append(f"category fallback: {prepared.classification.status}")
    warning = "; ".join(str(item) for item in warnings if item)
    return _record(
        prepared,
        "analyzed",
        folder=str(paper_dir),
        note=str(note_path),
        pdf_asset=str(pdf_asset) if pdf_asset else None,
        md_asset=str(md_asset),
        parse_source=parse_source,
        images_dir=str(images_dir) if images_dir.exists() else None,
        image_count=image_count,
        warning=warning or None,
        moved_to=moved_to,
    )


def analyze_one(
    input_value: str,
    cfg: dict[str, Any],
    *,
    work_root: Path,
    dry_run: bool,
    keep_source: bool,
    no_images: bool,
    no_mineru: bool,
    use_existing_md: bool,
    from_inbox: bool,
    category_override: str | None = None,
    category_reason: str | None = None,
    choose_category: bool = False,
    no_category_prompt: bool = False,
) -> AnalyzeRecord:
    prepared = prepare_one(input_value, cfg, work_root=work_root)
    if isinstance(prepared, AnalyzeRecord):
        return prepared
    _select_prepared(
        prepared,
        cfg,
        category_override=category_override,
        category_reason=category_reason,
        choose_category=choose_category,
        no_category_prompt=no_category_prompt,
    )
    record = archive_prepared(
        prepared,
        cfg,
        dry_run=dry_run,
        keep_source=keep_source,
        no_images=no_images,
        no_mineru=no_mineru,
        use_existing_md=use_existing_md,
        from_inbox=from_inbox,
    )
    if record.status == "analyzed" and not dry_run and cfg.get("maintain_paper_index", True):
        try:
            update_paper_index(cfg)
        except Exception as exc:
            record.warning = "; ".join(
                item for item in [record.warning, f"paper index update failed: {exc}"] if item
            )
    return record


def classification_preview(prepared: PreparedPaper, cfg: dict[str, Any]) -> dict[str, Any]:
    source = prepared.source
    return {
        "input": prepared.input_value,
        "status": "classification-preview",
        "source_type": source.get("source_type"),
        "document_id": source.get("document_id"),
        "arxiv_id": source.get("arxiv_id"),
        "title": prepared.title,
        "abstract": _classification_abstract(source),
        "authors": source.get("authors", ""),
        "primary_category": source.get("primary_category", ""),
        "arxiv_categories": source.get("arxiv_categories", []),
        "available_categories": legacy.discover_leaf_categories(cfg),
        "local_decision": prepared.classification.to_dict(),
    }


def _validate_category(category: str | None, cfg: dict[str, Any], parser: argparse.ArgumentParser) -> None:
    if not category:
        return
    categories = legacy.discover_leaf_categories(cfg)
    if category in categories:
        return
    terms = [term for term in category.casefold().split("/") if term]
    similar = [item for item in categories if any(term in item.casefold() for term in terms[-2:])][:8]
    suffix = "\nSimilar categories:\n  " + "\n  ".join(similar) if similar else ""
    parser.error(f"--category must be an existing leaf category: {category}{suffix}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze papers into Obsidian with semantic category preflight and optional manual selection."
    )
    parser.add_argument("source", nargs="?", help="arXiv ID/link, PDF URL, local PDF, project page, blog, or webpage")
    parser.add_argument("--inbox", nargs="?", const="__CONFIG__", help="Scan inbox PDFs; optionally pass a path")
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--classify-only", action="store_true", help="Return metadata, live leaves, and local candidates without archiving")
    parser.add_argument("--update-index", action="store_true", help="Rebuild the managed paper navigation page and exit")
    parser.add_argument("--no-index", action="store_true", help="Skip automatic paper navigation maintenance for this archive run")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--choose-category", action="store_true", help="Always open the searchable terminal category selector")
    selection.add_argument("--category", help="Use an exact existing leaf category")
    parser.add_argument("--category-reason", help="Record the semantic reason for an explicit category (marks method as agent)")
    parser.add_argument("--no-category-prompt", action="store_true", help="Never prompt; ambiguous/no-match classifications use 其他")
    parser.add_argument("--keep-source", action="store_true")
    parser.add_argument("--no-images", action="store_true")
    parser.add_argument("--no-mineru", action="store_true")
    parser.add_argument("--use-existing-md", action="store_true")
    args = parser.parse_args()

    if args.category_reason and not args.category:
        parser.error("--category-reason requires --category")
    if args.classify_only and (args.choose_category or args.category or args.category_reason):
        parser.error("--classify-only cannot be combined with category selection options")
    if args.update_index and any([
        args.source, args.inbox, args.classify_only, args.choose_category,
        args.category, args.category_reason, args.no_category_prompt, args.no_index,
        args.keep_source, args.no_images, args.no_mineru, args.use_existing_md,
    ]):
        parser.error("--update-index is a standalone operation; only --config and --dry-run may accompany it")
    if args.choose_category and (not sys.stdin.isatty() or not sys.stdout.isatty()):
        parser.error("--choose-category requires an interactive TTY")
    if not args.source and not args.inbox and not args.update_index:
        parser.error("provide a source, --inbox, or --update-index")

    cfg = legacy.load_config(args.config)
    if args.update_index:
        try:
            result = update_paper_index(cfg, dry_run=args.dry_run)
        except Exception as exc:
            print(json.dumps({"ok": False, "status": "index-failed", "warning": str(exc)}, ensure_ascii=False, indent=2))
            return 1
        print(json.dumps({"ok": True, **asdict(result)}, ensure_ascii=False, indent=2))
        return 0

    _validate_category(args.category, cfg, parser)
    if args.inbox:
        inbox = Path(cfg.get("inbox") if args.inbox == "__CONFIG__" else args.inbox).expanduser().resolve()
        processed_base = inbox / str(cfg.get("processed_dir_name", "归档"))
        inputs: list[str] = []
        for path in sorted(inbox.glob("*.pdf")):
            try:
                path.resolve().relative_to(processed_base.resolve())
                continue
            except ValueError:
                inputs.append(str(path))
    else:
        inbox = None
        inputs = [args.source]

    with tempfile.TemporaryDirectory() as temp_dir:
        prepared_items: list[PreparedPaper] = []
        errors: list[AnalyzeRecord] = []
        for input_value in inputs:
            prepared = prepare_one(str(input_value), cfg, work_root=Path(temp_dir))
            if isinstance(prepared, AnalyzeRecord):
                errors.append(prepared)
            else:
                prepared_items.append(prepared)

        if errors:
            payload = {
                "ok": False,
                "mode": "inbox" if args.inbox else "single",
                "records": [asdict(record) for record in errors],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 1

        if args.classify_only:
            previews = [classification_preview(prepared, cfg) for prepared in prepared_items]
            payload: Any = previews[0] if not args.inbox and previews else {
                "ok": True,
                "mode": "classification-preview",
                "count": len(previews),
                "records": previews,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0

        try:
            # Complete all category decisions before any vault/inbox mutation.
            for prepared in prepared_items:
                _select_prepared(
                    prepared,
                    cfg,
                    category_override=args.category,
                    category_reason=args.category_reason,
                    choose_category=args.choose_category,
                    no_category_prompt=args.no_category_prompt,
                )
        except CategorySelectionCancelled as exc:
            print(json.dumps({"ok": False, "status": "cancelled", "warning": str(exc)}, ensure_ascii=False, indent=2))
            return 2

        records = [
            archive_prepared(
                prepared,
                cfg,
                dry_run=args.dry_run,
                keep_source=args.keep_source if args.inbox else True,
                no_images=args.no_images,
                no_mineru=args.no_mineru,
                use_existing_md=args.use_existing_md,
                from_inbox=bool(args.inbox),
            )
            for prepared in prepared_items
        ]

    operation_ok = all(record.status not in {"resolve-failed", "parse-failed"} for record in records)
    index_payload: dict[str, Any] | None = None
    index_ok = True
    should_update_index = (
        operation_ok
        and any(record.status == "analyzed" for record in records)
        and not args.dry_run
        and not args.no_index
        and bool(cfg.get("maintain_paper_index", True))
    )
    if should_update_index:
        try:
            index_payload = asdict(update_paper_index(cfg))
        except Exception as exc:
            index_ok = False
            index_payload = {"status": "index-failed", "warning": str(exc)}

    if args.inbox:
        payload = {
            "ok": operation_ok and index_ok,
            "mode": "inbox",
            "inbox": str(inbox),
            "count": len(records),
            "records": [asdict(record) for record in records],
        }
        if index_payload is not None:
            payload["paper_index"] = index_payload
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        payload = asdict(records[0])
        if index_payload is not None:
            payload["paper_index"] = index_payload
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if operation_ok and index_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
