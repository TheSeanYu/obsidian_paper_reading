#!/usr/bin/env python3
"""Parse a paper PDF to Markdown using MinerU first, then local fallbacks.

Default order:
1) Existing companion Markdown in inbox (if requested by caller)
2) MinerU Agent lightweight file API (no token, signed upload)
3) MinerU standard batch API (only when MINERU_API_TOKEN is set)
4) pypdf text extraction fallback, then PyPDF2/pymupdf4llm if present

The caller should record the returned source string in the Obsidian note.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import zipfile
from dataclasses import dataclass, asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.request import urlopen

MINERU_AGENT_BASE = "https://mineru.net/api/v1/agent"
MINERU_STANDARD_BASE = "https://mineru.net/api/v4"


@dataclass
class ParseResult:
    ok: bool
    source: str
    markdown_path: str | None = None
    markdown: str | None = None
    error: str | None = None
    mineru_task_id: str | None = None
    mineru_batch_id: str | None = None
    markdown_url: str | None = None



def _read_config_env_token() -> str | None:
    """Read token from env or a private config.env without printing secrets."""
    token = os.environ.get("MINERU_API_TOKEN") or os.environ.get("MINERU_API_KEY")
    if token:
        return token.strip()
    env_path = Path.home() / ".config" / "obsidian-paper-archiver" / "config.env"
    if not env_path.exists():
        return None
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() in {"MINERU_API_TOKEN", "MINERU_API_KEY"}:
            return v.strip().strip('"').strip("'")
    return None

def _need_requests():
    try:
        import requests  # type: ignore
        return requests
    except Exception as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(f"requests is required for MinerU API calls: {exc}")


def _check_response_json(resp: Any) -> dict[str, Any]:
    try:
        data = resp.json()
    except Exception as exc:
        raise RuntimeError(f"HTTP {getattr(resp, 'status_code', '?')} returned non-JSON response: {exc}")
    if getattr(resp, "status_code", 200) >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {data}")
    if data.get("code") not in (0, None):
        raise RuntimeError(f"MinerU error code={data.get('code')} msg={data.get('msg')}")
    return data


def parse_with_mineru_agent(
    pdf_path: Path,
    *,
    language: str = "ch",
    timeout: int = 420,
    interval: int = 5,
    enable_table: bool = True,
    enable_formula: bool = True,
    is_ocr: bool = False,
    page_range: str | None = None,
) -> ParseResult:
    """Use MinerU Agent lightweight signed-upload API."""
    requests = _need_requests()
    payload: dict[str, Any] = {
        "file_name": pdf_path.name,
        "language": language,
        "enable_table": enable_table,
        "enable_formula": enable_formula,
        "is_ocr": is_ocr,
    }
    if page_range:
        payload["page_range"] = page_range

    resp = requests.post(f"{MINERU_AGENT_BASE}/parse/file", json=payload, timeout=60)
    data = _check_response_json(resp)
    task_id = data["data"]["task_id"]
    file_url = data["data"]["file_url"]

    with pdf_path.open("rb") as fh:
        put = requests.put(file_url, data=fh, timeout=180)
    if put.status_code not in (200, 201):
        raise RuntimeError(f"MinerU signed upload failed: HTTP {put.status_code} {put.text[:300]}")

    start = time.time()
    last_state = ""
    while time.time() - start < timeout:
        poll = requests.get(f"{MINERU_AGENT_BASE}/parse/{task_id}", timeout=60)
        result = _check_response_json(poll)
        item = result.get("data", {})
        state = item.get("state")
        last_state = str(state)
        if state == "done":
            md_url = item.get("markdown_url")
            if not md_url:
                raise RuntimeError("MinerU Agent done without markdown_url")
            md_resp = requests.get(md_url, timeout=120)
            md_resp.raise_for_status()
            return ParseResult(True, "mineru-agent-api", markdown=md_resp.text, mineru_task_id=task_id, markdown_url=md_url)
        if state == "failed":
            raise RuntimeError(f"MinerU Agent failed: {item.get('err_code')} {item.get('err_msg')}")
        time.sleep(interval)
    raise TimeoutError(f"MinerU Agent timed out after {timeout}s; task_id={task_id}; last_state={last_state}")


def parse_with_mineru_standard(
    pdf_path: Path,
    *,
    token: str,
    language: str = "ch",
    timeout: int = 900,
    interval: int = 10,
    model_version: str = "vlm",
    enable_table: bool = True,
    enable_formula: bool = True,
    is_ocr: bool = False,
    page_ranges: str | None = None,
) -> ParseResult:
    """Use MinerU standard API: request signed URL, PUT upload, poll batch, download zip."""
    requests = _need_requests()
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
    file_obj: dict[str, Any] = {"name": pdf_path.name, "data_id": re.sub(r"[^A-Za-z0-9_.-]", "_", pdf_path.stem)[:120]}
    if page_ranges:
        file_obj["page_ranges"] = page_ranges
    if is_ocr:
        file_obj["is_ocr"] = is_ocr
    payload = {
        "files": [file_obj],
        "model_version": model_version,
        "language": language,
        "enable_table": enable_table,
        "enable_formula": enable_formula,
    }

    resp = requests.post(f"{MINERU_STANDARD_BASE}/file-urls/batch", headers=headers, json=payload, timeout=60)
    data = _check_response_json(resp)
    batch_id = data["data"]["batch_id"]
    upload_url = data["data"]["file_urls"][0]

    with pdf_path.open("rb") as fh:
        put = requests.put(upload_url, data=fh, timeout=240)
    if put.status_code not in (200, 201):
        raise RuntimeError(f"MinerU standard upload failed: HTTP {put.status_code} {put.text[:300]}")

    start = time.time()
    last_state = ""
    full_zip_url = None
    while time.time() - start < timeout:
        poll = requests.get(f"{MINERU_STANDARD_BASE}/extract-results/batch/{batch_id}", headers=headers, timeout=60)
        result = _check_response_json(poll)
        extracts = result.get("data", {}).get("extract_result") or []
        if extracts:
            item = extracts[0]
            state = item.get("state")
            last_state = str(state)
            if state == "done":
                full_zip_url = item.get("full_zip_url")
                break
            if state == "failed":
                raise RuntimeError(f"MinerU standard failed: {item.get('err_msg')}")
        time.sleep(interval)
    if not full_zip_url:
        raise TimeoutError(f"MinerU standard timed out after {timeout}s; batch_id={batch_id}; last_state={last_state}")

    with TemporaryDirectory() as td:
        zip_path = Path(td) / "mineru_result.zip"
        with urlopen(full_zip_url, timeout=180) as r, zip_path.open("wb") as fh:  # nosec: trusted API URL
            fh.write(r.read())
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            md_name = next((n for n in names if n.endswith("full.md")), None) or next((n for n in names if n.lower().endswith(".md")), None)
            if not md_name:
                raise RuntimeError(f"MinerU zip did not contain markdown: {names[:20]}")
            markdown = zf.read(md_name).decode("utf-8", errors="replace")
    return ParseResult(True, "mineru-standard-api", markdown=markdown, mineru_batch_id=batch_id, markdown_url=full_zip_url)


def parse_with_pypdf(pdf_path: Path) -> ParseResult:
    """Fallback to local text extraction. Prefer pypdf, then PyPDF2, then pymupdf4llm."""
    errors: list[str] = []
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(str(pdf_path))
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append(f"\n\n## Page {i}\n\n{text.strip()}" if text.strip() else f"\n\n## Page {i}\n\n")
        md = f"# {pdf_path.stem}\n" + "".join(pages)
        return ParseResult(True, "pypdf-fallback", markdown=md)
    except Exception as exc:
        errors.append(f"pypdf: {exc}")
    try:
        from PyPDF2 import PdfReader  # type: ignore
        reader = PdfReader(str(pdf_path))
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append(f"\n\n## Page {i}\n\n{text.strip()}" if text.strip() else f"\n\n## Page {i}\n\n")
        md = f"# {pdf_path.stem}\n" + "".join(pages)
        return ParseResult(True, "pypdf2-fallback", markdown=md)
    except Exception as exc:
        errors.append(f"PyPDF2: {exc}")
    try:
        import pymupdf4llm  # type: ignore
        md = pymupdf4llm.to_markdown(str(pdf_path), use_ocr=False, header=False, footer=False, ignore_code=True)
        return ParseResult(True, "pymupdf4llm-fallback", markdown=md)
    except Exception as exc:
        errors.append(f"pymupdf4llm: {exc}")
    return ParseResult(False, "fallback-failed", error="; ".join(errors))


def parse_pdf(
    pdf_path: Path,
    *,
    out_path: Path | None = None,
    prefer_existing_md: Path | None = None,
    use_mineru: bool = True,
    token: str | None = None,
    language: str = "ch",
    timeout: int = 420,
) -> ParseResult:
    pdf_path = pdf_path.expanduser().resolve()
    errors: list[str] = []

    if prefer_existing_md and prefer_existing_md.exists():
        text = prefer_existing_md.read_text(encoding="utf-8", errors="replace")
        result = ParseResult(True, "existing-companion-md", markdown=text, markdown_path=str(prefer_existing_md))
    else:
        result = None

    if result is None and use_mineru:
        try:
            result = parse_with_mineru_agent(pdf_path, language=language, timeout=timeout)
        except Exception as exc:
            errors.append(f"mineru-agent-api: {exc}")
            token = token or _read_config_env_token()
            if token:
                try:
                    result = parse_with_mineru_standard(pdf_path, token=token, language=language, timeout=max(timeout, 900))
                except Exception as exc2:
                    errors.append(f"mineru-standard-api: {exc2}")

    if result is None:
        result = parse_with_pypdf(pdf_path)
        if errors and result.ok:
            result.error = "MinerU failed before local fallback: " + " | ".join(errors)
        elif errors and not result.ok:
            result.error = (result.error or "") + " | MinerU errors: " + " | ".join(errors)

    if out_path and result.ok and result.markdown is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(result.markdown, encoding="utf-8")
        result.markdown_path = str(out_path)
        result.markdown = None
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Parse a PDF to Markdown with MinerU then pypdf fallback.")
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--out", type=Path, help="Markdown output path")
    ap.add_argument("--existing-md", type=Path, help="Use existing companion Markdown instead of API")
    ap.add_argument("--no-mineru", action="store_true", help="Skip MinerU and use local fallback")
    ap.add_argument("--token", default=None, help="MinerU standard API token; otherwise use MINERU_API_TOKEN/MINERU_API_KEY or ~/.config/obsidian-paper-archiver/config.env")
    ap.add_argument("--language", default="ch")
    ap.add_argument("--timeout", type=int, default=420)
    args = ap.parse_args()
    result = parse_pdf(args.pdf, out_path=args.out, prefer_existing_md=args.existing_md, use_mineru=not args.no_mineru, token=args.token, language=args.language, timeout=args.timeout)
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 0 if result.ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
