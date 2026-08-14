#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, os, re, shutil, sys, tarfile, tempfile, zipfile
from dataclasses import asdict, dataclass
from datetime import date
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

try:
    import yaml  # type: ignore
except Exception:
    yaml = None
import requests

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from resolve_source import resolve_source  # type: ignore
from parse_pdf_to_md import parse_pdf  # type: ignore

DEFAULT_CONFIG = Path.home() / ".config" / "paper-analyze.yaml"
DEFAULT_CONFIG_DATA = {
    "language": "zh",
    "vault_path": "",
    "inbox": "",
    "archive_root": "论文/归档",
    "processed_dir_name": "归档",
    "extract_images": True,
    "unknown_category": "其他",
    "maintain_paper_index": True,
    "paper_index_filename": "论文导航.md",
}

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
    warning: str | None = None
    moved_to: str | None = None


def load_config(path: Path | None) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG_DATA)
    config_path = (path or DEFAULT_CONFIG).expanduser()
    if config_path.exists():
        if yaml is None:
            raise RuntimeError("PyYAML is required to load config files")
        data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        cfg.update(data)
    if not str(cfg.get("vault_path") or "").strip():
        raise RuntimeError(
            f"vault_path is required; copy paper-analyze.config.example.yaml to {config_path} and edit it"
        )
    return cfg


def clean_filename(value: str, max_len: int = 160) -> str:
    value = re.sub(r"[\\/:*?\"<>|]+", " ", value or "").replace("\n", " ")
    value = re.sub(r"\s+", " ", value).strip(" .")
    return (value[:max_len].rstrip() or "Untitled Paper")


def split_abbrev_title(title: str) -> tuple[str | None, str, str]:
    title = re.sub(r"\s+", " ", title or "").strip()
    # TANGO: ..., ReActor: ..., π0.5: ...
    m = re.match(r"^([A-Za-z][A-Za-z0-9_.+\-*]{1,15}|π[\w.{}^_*\\-]{0,12})\s*[:：]\s*(.+)$", title)
    if m:
        abbr = clean_filename(m.group(1), 40)
        rest = clean_filename(m.group(2))
        note_stem = clean_filename(f"{abbr} {rest}")
        return abbr, rest, note_stem
    # FAST Efficient..., SONIC ...
    m = re.match(r"^([A-Z][A-Z0-9]{2,15})\s+(.+)$", title)
    if m:
        return m.group(1), clean_filename(m.group(2)), clean_filename(title)
    return None, clean_filename(title), clean_filename(title)


def folder_name_for_title(title: str) -> tuple[str, str]:
    abbr, rest, note_stem = split_abbrev_title(title)
    folder = f"({abbr}){rest}" if abbr else note_stem
    return clean_filename(folder), note_stem


def unique_path(path: Path) -> Path:
    if not path.exists(): return path
    for i in range(2, 1000):
        p = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not p.exists(): return p
    raise RuntimeError(f"Could not allocate unique path for {path}")


class ArxivMetadataParser(HTMLParser):
    """Extract citation metadata from an arXiv abstract page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.values: dict[str, list[str]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "meta":
            return
        attributes = {key.lower(): value or "" for key, value in attrs}
        name = (attributes.get("name") or attributes.get("property") or "").lower()
        content = attributes.get("content", "").strip()
        if name and content:
            self.values.setdefault(name, []).append(content)


def normalize_metadata_text(value: str) -> str:
    return re.sub(r"\s+", " ", unescape(value or "")).strip()


def fetch_arxiv_html_metadata(base: str) -> dict[str, str]:
    """Fallback when export.arxiv.org's Atom endpoint is unavailable."""
    url = f"https://arxiv.org/abs/{base}"
    try:
        response = requests.get(
            url,
            timeout=30,
            headers={
                "User-Agent": "paper-analyze-skill/1.0",
                "Accept": "text/html,application/xhtml+xml",
            },
        )
        response.raise_for_status()
        parser = ArxivMetadataParser()
        parser.feed(response.text)
        values = parser.values
        title = normalize_metadata_text((values.get("citation_title") or [""])[0])
        authors = ", ".join(
            normalize_metadata_text(author)
            for author in values.get("citation_author", [])
            if normalize_metadata_text(author)
        )
        abstract = normalize_metadata_text(
            (values.get("citation_abstract") or values.get("description") or [""])[0]
        )
        published = normalize_metadata_text(
            (values.get("citation_date") or values.get("article:published_time") or [""])[0]
        )[:10]
        if not title:
            return {}
        return {
            "title": title,
            "abstract": abstract,
            "published_date": published,
            "authors": authors,
            "source_url": url,
            "pdf_url": f"https://arxiv.org/pdf/{base}",
        }
    except Exception:
        return {}


def fetch_arxiv_metadata(arxiv_id: str) -> dict[str, str]:
    base = re.sub(r"v\d+$", "", arxiv_id, flags=re.I)
    url = f"https://export.arxiv.org/api/query?id_list={base}"
    try:
        r = requests.get(url, timeout=30, headers={"User-Agent": "paper-analyze-skill/1.0"})
        r.raise_for_status()
        root = ET.fromstring(r.text)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entry = root.find("a:entry", ns)
        if entry is None:
            return fetch_arxiv_html_metadata(base)
        def text(name: str) -> str:
            e = entry.find(f"a:{name}", ns)
            return re.sub(r"\s+", " ", (e.text or "")).strip() if e is not None else ""
        authors = ", ".join(re.sub(r"\s+", " ", (a.find("a:name", ns).text or "")).strip() for a in entry.findall("a:author", ns) if a.find("a:name", ns) is not None)
        title = text("title")
        if not title:
            return fetch_arxiv_html_metadata(base)
        return {"title": title, "abstract": text("summary"), "published_date": text("published")[:10], "authors": authors, "source_url": f"https://arxiv.org/abs/{base}", "pdf_url": f"https://arxiv.org/pdf/{base}"}
    except Exception:
        return fetch_arxiv_html_metadata(base)


def source_title_or_fallback(source: dict[str, Any], input_value: str) -> str:
    if source.get("title"):
        return str(source["title"])
    if source.get("source_type") == "arxiv" and source.get("arxiv_id"):
        base_id = re.sub(r"v\d+$", "", str(source["arxiv_id"]), flags=re.I)
        return f"arXiv {base_id}"
    parsed_stem = Path(urlparse(input_value).path).stem
    return parsed_stem or Path(input_value).stem


def extract_arxiv_tex_markdown(arxiv_id: str, out_path: Path) -> tuple[bool, str | None]:
    base = re.sub(r"v\d+$", "", arxiv_id, flags=re.I)
    url = f"https://arxiv.org/e-print/{base}"
    try:
        r = requests.get(url, timeout=90, headers={"User-Agent": "paper-analyze-skill/1.0"})
        r.raise_for_status()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "source.tar"
            src.write_bytes(r.content)
            extract = Path(td) / "src"
            extract.mkdir()
            try:
                with tarfile.open(src) as tar:
                    members = []
                    for m in tar.getmembers():
                        if m.name.startswith("/") or ".." in m.name or m.issym() or m.islnk():
                            continue
                        members.append(m)
                    tar.extractall(extract, members=members)
            except tarfile.TarError:
                # Some old arXiv sources are a single tex file.
                txt = r.content.decode("utf-8", errors="ignore")
                if "\\begin{document}" not in txt:
                    return False, "arxiv e-print is neither tar nor tex"
                out_path.write_text("# arXiv source TeX\n\n```tex\n" + txt + "\n```\n", encoding="utf-8")
                return True, None
            texs = sorted(extract.rglob("*.tex"), key=lambda p: ("main" not in p.name.lower(), len(str(p))))
            if not texs:
                return False, "no .tex files in arxiv source"
            selected = None
            for p in texs:
                text = p.read_text(encoding="utf-8", errors="ignore")
                if "\\begin{document}" in text:
                    selected = p; break
            selected = selected or texs[0]
            body = selected.read_text(encoding="utf-8", errors="ignore")
            body = re.sub(r"%.*", "", body)
            body = re.sub(r"\\(section|subsection|subsubsection)\*?\{([^{}]+)\}", lambda m: "\n" + "#" * ({"section":2,"subsection":3,"subsubsection":4}[m.group(1)]) + " " + m.group(2) + "\n", body)
            out_path.write_text("# arXiv source TeX extraction\n\n" + body, encoding="utf-8")
            return True, None
    except Exception as exc:
        return False, str(exc)



_CATEGORY_ALIAS_RULES: list[tuple[str, list[str]]] = [
    ("robotics", ["robot", "robotics", "embodied", "manipulation", "humanoid"]),
    ("机器人", ["robot", "robotics", "embodied", "manipulation", "humanoid"]),
    ("视觉语言动作", ["vla", "vision-language-action", "vision language action", "vision-language action", "vision-language-action model with open-world generalization", "robot foundation", "generalist robot", "general robot control"]),
    ("vla", ["vla", "vision-language-action", "vision language action", "vision-language-action model with open-world generalization", "robot foundation", "generalist robot"]),
    ("连续", ["continuous", "flow", "flow matching", "diffusion", "action chunking", "flow policy", "flow policies", "π_0", "π_{0.5}", "pi0", "pi0.5"]),
    ("扩散", ["diffusion", "diffusion policy", "denoising", "score-based", "score based"]),
    ("流匹配", ["flow matching", "flow policy", "flow policies", "action flow", "action chunking"]),
    ("全身控制", ["whole-body", "whole body", "wbc", "humanoid", "teleoperation", "teleoperated", "imitation system", "tango", "twist", "holomotion"]),
    ("wbc", ["whole-body", "whole body", "wbc", "humanoid", "teleoperation", "teleoperated", "tango", "twist", "holomotion"]),
    ("强化学习", ["reinforcement learning", "online rl", "rl token", "rl", "ppo", "sac", "policy optimization", "fine-tuning", "post-training"]),
    ("rl", ["reinforcement learning", "online rl", "rl", "ppo", "sac", "policy optimization"]),
    ("离散", ["discrete", "token", "tokenization", "action token", "action tokenizer", "bpe", "discretization"]),
    ("动作token", ["action token", "action-token", "tokenization", "action tokenizer", "bpe", "discrete action"]),
    ("触觉", ["tactile", "touch", "contact-rich", "force feedback", "vision-tactile", "visuo-tactile"]),
    ("vtla", ["vtla", "tactile", "vision-tactile", "visuo-tactile"]),
    ("导航", ["navigation", "vln", "vision-language navigation", "humanoid navigation"]),
    ("vln", ["vln", "vision-language navigation", "navigation"]),
    ("分层", ["hierarchical", "multi-system", "planner", "planning"]),
    ("多系统", ["multi-system", "multi system", "hierarchical", "planner"]),
    ("行走", ["locomotion", "walking", "humanoid", "motion tracking", "motion generation", "motion retargeting"]),
    ("locomotion", ["locomotion", "walking", "humanoid", "motion tracking", "motion generation", "motion retargeting"]),
    ("motion tracking", ["motion tracking", "track any", "humanoid motion", "fall recovery", "locomotion", "disturbance", "disturbances"]),
    ("motion generation", ["motion generation", "latent generative", "motionbricks", "sonic", "smart primitives", "real-time motions"]),
    ("motion retargeting", ["motion retargeting", "retargeting", "physics-aware", "physics aware", "reactor"]),
    ("sim2real", ["sim2real", "sim-to-real", "sim to real", "domain randomization", "real robot"]),
    ("行为基础模型", ["behavior foundation model", "behaviour foundation model", "bfm", "robot foundation model"]),
]


def _is_archive_utility_dir(path: Path) -> bool:
    return path.name.lower() in {"assets", "images", ".obsidian"}


def _is_paper_instance_dir(path: Path) -> bool:
    """A concrete paper folder is not a taxonomy category.

    Current paper folders have an assets/images child.  Some taxonomy folders also
    contain index or legacy .md notes, so a direct Markdown file alone is only
    treated as a paper folder when there are no non-utility child directories.
    """
    if _is_archive_utility_dir(path):
        return True
    try:
        children = list(path.iterdir())
    except OSError:
        return False
    if any(child.is_dir() and child.name.lower() in {"assets", "images"} for child in children):
        return True
    non_utility_dirs = [child for child in children if child.is_dir() and not _is_archive_utility_dir(child)]
    has_direct_md = any(child.is_file() and child.suffix.lower() == ".md" for child in children)
    return has_direct_md and not non_utility_dirs


def _taxonomy_child_dirs(path: Path) -> list[Path]:
    children: list[Path] = []
    try:
        for child in path.iterdir():
            if child.is_dir() and not _is_archive_utility_dir(child) and not _is_paper_instance_dir(child):
                children.append(child)
    except OSError:
        pass
    return children


def discover_leaf_categories(cfg: dict[str, Any]) -> list[str]:
    """Recursively discover deepest archive taxonomy directories in the live vault.

    A directory is considered a category only when it has no child taxonomy directories.
    Paper instance directories (direct .md or assets/images child) are ignored.
    """
    vault = Path(str(cfg.get("vault_path", DEFAULT_CONFIG_DATA["vault_path"]))).expanduser().resolve()
    archive_root_rel = Path(str(cfg.get("archive_root", DEFAULT_CONFIG_DATA["archive_root"])))
    root = vault / archive_root_rel
    unknown = str(cfg.get("unknown_category", DEFAULT_CONFIG_DATA["unknown_category"]) or "其他").strip() or "其他"
    categories: set[str] = set()
    if root.exists():
        stack = [root]
        while stack:
            cur = stack.pop()
            child_taxonomy = _taxonomy_child_dirs(cur)
            if cur != root and not child_taxonomy and not _is_paper_instance_dir(cur):
                try:
                    categories.add(cur.relative_to(root).as_posix())
                except ValueError:
                    pass
            stack.extend(child_taxonomy)
    categories.add(unknown)
    return sorted(categories, key=lambda s: (s == unknown, s.count("/"), s))


def category_keywords(category: str, cfg: dict[str, Any] | None = None) -> list[str]:
    raw_parts = [p for p in re.split(r"[/\\]+", category) if p]
    tokens: list[str] = []
    for part in raw_parts:
        part_clean = re.sub(r"[()（）]+", " ", part).strip()
        if part_clean:
            tokens.append(part_clean)
        for piece in re.split(r"[\s_\-—–:：/()（）]+", part_clean):
            piece = piece.strip()
            if piece:
                tokens.append(piece)
        lower_part = part_clean.lower()
        for needle, aliases in _CATEGORY_ALIAS_RULES:
            if needle.lower() in lower_part:
                tokens.extend(aliases)
    # Optional user-maintained aliases: category_aliases: {"Robotics/...": ["kw"]}
    if cfg:
        aliases = cfg.get("category_aliases") or {}
        if isinstance(aliases, dict):
            for key, vals in aliases.items():
                if str(key) == category or str(key).lower() in category.lower():
                    if isinstance(vals, (list, tuple)):
                        tokens.extend(str(v) for v in vals)
                    elif vals:
                        tokens.append(str(vals))
    dedup: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        token = re.sub(r"\s+", " ", str(token)).strip()
        key = token.lower()
        if token and len(key) >= 2 and key not in seen:
            dedup.append(token)
            seen.add(key)
    return dedup


def tags_for_category(category: str) -> list[str]:
    tags: list[str] = []
    for part in re.split(r"[/\\\s\-—–:：()（）]+", category):
        part = part.strip()
        if not part or part in {"论文", "归档", "其他"}:
            continue
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9]{1,12}", part):
            tags.append(part.upper() if len(part) <= 4 else part)
        elif part.lower() in {"robotics", "locomotion", "sim2real"}:
            tags.append(part)
    # keep common domain tags if visible in the path
    lower = category.lower()
    if "robotics" in lower and "Robotics" not in tags:
        tags.append("Robotics")
    if "vla" in lower and "VLA" not in tags:
        tags.append("VLA")
    if ("强化学习" in category or re.search(r"(^|[/\-])rl($|[/\-])", lower)) and "RL" not in tags:
        tags.append("RL")
    return list(dict.fromkeys(tags)) or ["Paper"]


def _keyword_in_text(keyword: str, haystack: str) -> bool:
    """Avoid short-label false positives such as ``rl`` inside ``world``."""
    if re.fullmatch(r"[a-z0-9_+.]+", keyword):
        return re.search(
            rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])",
            haystack,
        ) is not None
    return keyword in haystack


def classify(text: str, cfg: dict[str, Any]) -> tuple[str, list[str], int, str]:
    categories = discover_leaf_categories(cfg)
    unknown = str(cfg.get("unknown_category", DEFAULT_CONFIG_DATA["unknown_category"]) or "其他").strip() or "其他"
    first, _, rest = text.partition("\n")
    title_hay, body_hay = first.lower(), rest.lower()
    best_category = unknown
    best_tags = tags_for_category(unknown)
    best_score = 0
    best_hits: list[str] = []
    best_depth = -1

    for category in categories:
        if category == unknown:
            continue
        score, hits = 0, []
        for kw in category_keywords(category, cfg):
            k = kw.lower()
            if not k:
                continue
            if _keyword_in_text(k, title_hay):
                score += 5
                hits.append(f"{kw}[title]")
            elif _keyword_in_text(k, body_hay):
                score += 1
                hits.append(kw)
        depth = category.count("/")
        if score > best_score or (score == best_score and score > 0 and depth > best_depth):
            best_category = category
            best_tags = tags_for_category(category)
            best_score = score
            best_hits = hits
            best_depth = depth

    if best_score <= 0:
        return unknown, tags_for_category(unknown), 0, f"no confident keyword match among {len(categories)} live leaf categories"
    return best_category, best_tags, best_score, ", ".join(best_hits[:10])

def wikilink(vault: Path, target: Path, alias: str | None = None, embed: bool = False) -> str:
    rel = target.resolve().relative_to(vault.resolve()).as_posix()
    inside = rel if alias is None else f"{rel}|{alias}"
    return f"![[{inside}]]" if embed else f"[[{inside}]]"


def count_images(index: Path) -> int:
    if not index.exists(): return 0
    text = index.read_text(encoding="utf-8", errors="ignore")
    return len(re.findall(r"^- 文件名：", text, flags=re.M))


def run_image_extract(source: str, images_dir: Path, index_path: Path) -> tuple[int, str | None]:
    try:
        import subprocess
        cmd = [sys.executable, str(SCRIPT_DIR / "extract_images.py"), source, str(images_dir), str(index_path)]
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=240)
        if proc.returncode != 0:
            return 0, (proc.stderr or proc.stdout)[-1000:]
        return count_images(index_path), None
    except Exception as exc:
        return 0, str(exc)


URL_RE = re.compile(r"https?://[^\s<>\[\]{}|^`\"']+", re.I)
TEX_URL_RE = re.compile(r"\\(?:url|href)\{(https?://[^{}\s]+)\}", re.I)
LINK_FIELDS = ("github_url", "project_url", "blog_url")
REFERENCE_HEADING_RE = re.compile(
    r"(?im)^\s*(?:#{1,6}\s*)?(?:references|bibliography)\s*$"
    r"|\\bibliography\s*\{|\\begin\s*\{thebibliography\}"
)


def _before_references(text: str) -> str:
    boundary = REFERENCE_HEADING_RE.search(text or "")
    return text[:boundary.start()] if boundary else text


def _clean_url(url: str) -> str:
    url = unescape(url).replace(r"\_", "_").replace(r"\%", "%").replace(r"\/", "/")
    url = url.strip().strip("<>")
    # Strip common trailing prose/Markdown punctuation without damaging URL paths.
    while url and url[-1] in ".,;!?]}\"'，。；！？、":
        url = url[:-1]
    while url.endswith(")") and url.count("(") < url.count(")"):
        url = url[:-1]
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return url


def _dedup_urls(urls: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for url in urls:
        clean = _clean_url(url)
        if not clean:
            continue
        key = clean.rstrip("/")
        if key not in seen:
            out.append(clean)
            seen.add(key)
    return out


def extract_urls_from_text(text: str) -> list[str]:
    text = unescape(text or "").replace(r"\_", "_").replace(r"\%", "%").replace(r"\/", "/")
    urls = TEX_URL_RE.findall(text)
    urls.extend(URL_RE.findall(text))
    return _dedup_urls(urls)


def normalize_github_repo_url(url: str) -> str | None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host != "github.com":
        return None
    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        return None
    if parts[0].lower() in {"topics", "collections", "features", "marketplace", "events", "sponsors", "login", "search"}:
        return None
    return f"https://github.com/{parts[0]}/{parts[1]}"


def _host(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def is_blog_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()
    return (
        any(token in path for token in ("/blog/", "/blogs/", "/post/", "/posts/", "/article/", "/articles/"))
        or host.endswith("medium.com")
        or host.endswith("substack.com")
        or host in {"towardsdatascience.com", "bair.berkeley.edu", "deepmind.google", "openai.com"} and "/blog" in path
    )


def is_project_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()
    if not host or normalize_github_repo_url(url) or is_blog_url(url):
        return False
    if any(blocked in host for blocked in ("arxiv.org", "alphaxiv.org", "openreview.net", "doi.org", "semanticscholar.org")):
        return False
    if path.endswith(".pdf"):
        return False
    return (
        host.endswith("github.io")
        or host.endswith("pages.dev")
        or host.endswith("vercel.app")
        or host.endswith("netlify.app")
        or host == "sites.google.com"
        or "project" in path
        or "research" in path
        or "paper" in path
    )


def extract_pdf_link_text(pdf_path: Path | None) -> str:
    """Read visible text and URI annotations before the bibliography.

    URI annotations catch icon/footnote links that PDF text extraction omits.
    PyMuPDF is optional here; normal parsed Markdown remains the fallback.
    """
    if not pdf_path or not pdf_path.exists():
        return ""
    try:
        import fitz  # type: ignore

        chunks: list[str] = []
        with fitz.open(pdf_path) as doc:
            for page in doc:
                page_text = page.get_text() or ""
                boundary = REFERENCE_HEADING_RE.search(page_text)
                visible_text = page_text[:boundary.start()] if boundary else page_text
                chunks.append(visible_text)
                for link in page.get_links():
                    uri = _clean_url(str(link.get("uri") or ""))
                    if uri and uri not in visible_text:
                        chunks.append(uri)
                if boundary:
                    break
        return "\n".join(chunks)
    except Exception:
        return ""


def detect_external_links(
    source: dict[str, Any],
    md_asset: Path | None = None,
    pdf_asset: Path | None = None,
) -> dict[str, str]:
    """Detect code/project/blog links and return stable Obsidian property strings.

    Fields are always present; missing values are empty strings.
    """
    text_chunks: list[str] = []
    for key in ["source_url", "canonical_url", "landing_page_url", "pdf_url", "selected_pdf_url"]:
        if source.get(key):
            text_chunks.append(str(source.get(key)))
    for key in ["local_text", "local_landing_text"]:
        if source.get(key):
            try:
                text_chunks.append(
                    _before_references(
                        Path(str(source[key])).read_text(encoding="utf-8", errors="ignore")
                    )
                )
            except Exception:
                pass
    if md_asset and md_asset.exists():
        try:
            text_chunks.append(
                _before_references(md_asset.read_text(encoding="utf-8", errors="ignore"))
            )
        except Exception:
            pass
    pdf_text = extract_pdf_link_text(pdf_asset)
    if pdf_text:
        text_chunks.append(pdf_text)

    urls = extract_urls_from_text("\n".join(text_chunks))
    github_url = ""
    project_url = ""
    blog_url = ""

    if source.get("source_type") == "project_page":
        project_url = str(source.get("canonical_url") or source.get("source_url") or "")
    if source.get("source_type") == "blog":
        blog_url = str(source.get("canonical_url") or source.get("source_url") or "")

    for url in urls:
        repo = normalize_github_repo_url(url)
        if repo and not github_url:
            github_url = repo
        elif is_blog_url(url) and not blog_url:
            blog_url = _clean_url(url)
        elif is_project_url(url) and not project_url:
            project_url = _clean_url(url)

    return {"github_url": github_url, "project_url": project_url, "blog_url": blog_url}


def _frontmatter_value_is_empty(raw: str) -> bool:
    return raw.strip().lower() in {"", '""', "''", "null", "~"}


def upsert_link_frontmatter(note_path: Path, links: dict[str, Any]) -> bool:
    """Add stable link properties and fill only values that are currently empty."""
    if not note_path.exists():
        return False
    text = note_path.read_text(encoding="utf-8", errors="ignore")
    match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", text, flags=re.S)
    if not match:
        return False
    lines = match.group(1).splitlines()
    changed = False
    insertion_index = next(
        (i + 1 for i, line in enumerate(lines) if re.match(r"^canonical_url\s*:", line)),
        next((i for i, line in enumerate(lines) if re.match(r"^title\s*:", line)), len(lines)),
    )

    for field in LINK_FIELDS:
        detected = str(links.get(field) or "")
        field_index = next(
            (i for i, line in enumerate(lines) if re.match(rf"^{re.escape(field)}\s*:", line)),
            None,
        )
        if field_index is None:
            lines.insert(insertion_index, f"{field}: {json.dumps(detected, ensure_ascii=False)}")
            insertion_index += 1
            changed = True
            continue
        current = lines[field_index].split(":", 1)[1]
        if detected and _frontmatter_value_is_empty(current):
            lines[field_index] = f"{field}: {json.dumps(detected, ensure_ascii=False)}"
            changed = True

    if changed:
        replacement = "---\n" + "\n".join(lines) + "\n---\n"
        note_path.write_text(replacement + text[match.end():], encoding="utf-8")
    return changed


def make_note(*, title: str, source: dict[str, Any], cfg: dict[str, Any], category: str, tags: list[str], confidence: int, rationale: str, note_path: Path, pdf_asset: Path | None, md_asset: Path | None, image_index: Path | None, image_count: int, parse_source: str | None) -> str:
    created = date.today().isoformat()
    lines = ["---", f"document_id: {json.dumps(source.get('document_id',''), ensure_ascii=False)}"]
    if source.get("source_type") == "arxiv" and source.get("arxiv_id"):
        lines.append(f"arxiv_id: {json.dumps(source.get('arxiv_id'), ensure_ascii=False)}")
    for k in ["source_type", "source_url", "canonical_url", "github_url", "project_url", "blog_url"]:
        lines.append(f"{k}: {json.dumps(source.get(k,''), ensure_ascii=False)}")
    lines += [f"title: {json.dumps(title, ensure_ascii=False)}", f"authors: {json.dumps(source.get('authors',''), ensure_ascii=False)}", f"published: {json.dumps(source.get('published_date',''), ensure_ascii=False)}", f"domain: {json.dumps(category, ensure_ascii=False)}", f"parse_source: {json.dumps(parse_source or '', ensure_ascii=False)}", f"classification_confidence: {confidence}", "tags:"]
    for t in ["Paper", *tags, str(source.get("source_type") or "source")]:
        lines.append(f"  - {json.dumps(t, ensure_ascii=False)}")
    lines += [f"created: {created}", f"updated: {created}", 'status: "analyzed"', "---", ""]
    pdf_link = wikilink(Path(cfg["vault_path"]), pdf_asset, pdf_asset.name, True) if pdf_asset else "--"
    md_link = wikilink(Path(cfg["vault_path"]), md_asset, md_asset.name) if md_asset else "--"
    img_link = wikilink(Path(cfg["vault_path"]), image_index, image_index.name) if image_index and image_index.exists() else "--"
    abstract = source.get("abstract") or "--"
    body = f"""# {title}

> [!info] 原文资料
> - PDF：{pdf_link}
> - 解析 Markdown：{md_link}
> - 图片索引：{img_link}
> - Markdown 解析来源：`{parse_source or '--'}`
> - 初始分类：`{category}`
> - 分类依据：{rationale}
> - 提取图片数：{image_count}

## 核心信息
- **文档 ID**：{source.get('document_id') or '--'}
- **来源类型**：{source.get('source_type') or '--'}
- **作者**：{source.get('authors') or '--'}
- **发布时间**：{source.get('published_date') or '--'}
- **链接**：{source.get('source_url') or source.get('pdf_url') or '--'}
- **GitHub**：{source.get('github_url') or '--'}
- **项目页**：{source.get('project_url') or '--'}
- **Blog**：{source.get('blog_url') or '--'}

## 摘要与核心要点

### 原文摘要
{abstract}

### 中文概述
[基于解析 Markdown 完成，不要编造。]

### 核心要点
- 

## 研究背景与问题

## 方法概述

### 核心方法

### 关键公式

### 方法架构与图片
"""
    if image_index and image_index.exists():
        imgs = re.findall(r"^- 文件名：(.+)$", image_index.read_text(encoding="utf-8", errors="ignore"), flags=re.M)[:5]
        for img in imgs:
            body += f"- ![[assets/images/{img}|800]]\n"
    body += """
## 实验与证据
- **数据集/任务**：--
- **基线**：--
- **指标**：--
- **主要结果**：--
- **消融与稳健性**：--

## 深度分析

### 核心贡献与创新

### 优势
- 

### 局限与风险
- 

### 适用场景

## 相关工作与技术路线
- 

## 综合评价

| 维度 | 分数 | 理由 |
|---|---:|---|
| 创新性 | --/10 | -- |
| 技术质量 | --/10 | -- |
| 证据充分性 | --/10 | -- |
| 实用性 | --/10 | -- |

## 我的笔记

%% 在这里添加个人笔记 %%
"""
    return "\n".join(lines) + body


def analyze_one(input_value: str, cfg: dict[str, Any], *, work_root: Path, dry_run: bool, keep_source: bool, no_images: bool, no_mineru: bool, use_existing_md: bool, from_inbox: bool) -> AnalyzeRecord:
    vault = Path(cfg["vault_path"]).expanduser().resolve()
    archive_root = Path(str(cfg.get("archive_root", "论文/归档")))
    source_input = str(Path(input_value).expanduser()) if not re.match(r"https?://|arxiv:", input_value, re.I) else input_value
    work = work_root / re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(input_value).stem)[:80]
    work.mkdir(parents=True, exist_ok=True)
    try:
        src = resolve_source(source_input, str(work))
    except Exception as exc:
        return AnalyzeRecord(input_value, "resolve-failed", warning=str(exc))

    if src.get("source_type") == "arxiv" and src.get("arxiv_id"):
        meta = fetch_arxiv_metadata(src["arxiv_id"])
        for k, v in meta.items():
            if v and not src.get(k): src[k] = v
    title = clean_filename(source_title_or_fallback(src, input_value))
    folder_name, note_stem = folder_name_for_title(title)

    classification_text = "\n".join([title, src.get("abstract", ""), src.get("authors", ""), src.get("source_url", "")])
    category, tags, conf, rationale = classify(classification_text, cfg)
    paper_dir = vault / archive_root / category / folder_name
    assets = paper_dir / "assets"
    images_dir = assets / "images"
    note_path = paper_dir / f"{note_stem}.md"
    local_pdf = Path(src.get("local_pdf", "")).expanduser() if src.get("local_pdf") else (Path(input_value).expanduser() if Path(input_value).expanduser().suffix.lower()=='.pdf' and Path(input_value).expanduser().exists() else None)
    pdf_asset = assets / (local_pdf.name if local_pdf else f"{note_stem}.pdf") if local_pdf else None
    md_asset = assets / f"{note_stem}.md"
    image_index = images_dir / "index.md"

    if dry_run:
        return AnalyzeRecord(input_value, "dry-run", src.get("source_type"), title, str(paper_dir), str(note_path), str(pdf_asset) if pdf_asset else None, str(md_asset), None, str(images_dir), 0, category, None if conf else "would place under unknown/low-confidence category")

    assets.mkdir(parents=True, exist_ok=True)
    parse_source, parse_warning = None, None
    if local_pdf and local_pdf.exists():
        if not pdf_asset.exists(): shutil.copy2(local_pdf, pdf_asset)
        existing_md = None
        if use_existing_md:
            maybe = local_pdf.with_suffix('.md')
            existing_md = maybe if maybe.exists() else None
        if src.get("source_type") == "arxiv" and src.get("arxiv_id"):
            ok, err = extract_arxiv_tex_markdown(src["arxiv_id"], md_asset)
            if ok:
                parse_source = "arxiv-source-tex"
            else:
                parse_warning = "arxiv source unavailable: " + (err or "unknown")
        if parse_source is None:
            parsed = parse_pdf(local_pdf, out_path=md_asset, prefer_existing_md=existing_md, use_mineru=not no_mineru)
            if parsed.ok:
                parse_source = parsed.source
                if parsed.error: parse_warning = parsed.error
            else:
                return AnalyzeRecord(input_value, "parse-failed", src.get("source_type"), title, str(paper_dir), None, str(pdf_asset) if pdf_asset else None, None, parsed.source, warning=parsed.error)
    else:
        md_asset.write_text(src.get("text", "") or src.get("abstract", "") or json.dumps(src, ensure_ascii=False, indent=2), encoding="utf-8")
        parse_source = src.get("source_type") or "metadata-only"

    image_count, image_warning = 0, None
    if not no_images and cfg.get("extract_images", True) and local_pdf and local_pdf.exists():
        images_dir.mkdir(parents=True, exist_ok=True)
        img_src = src.get("arxiv_id") or src.get("selected_pdf_url") or str(local_pdf)
        image_count, image_warning = run_image_extract(str(img_src), images_dir, image_index)

    src.update(
        detect_external_links(
            src,
            md_asset if md_asset.exists() else None,
            pdf_asset if pdf_asset and pdf_asset.exists() else local_pdf,
        )
    )

    if not note_path.exists():
        note_path.write_text(make_note(title=title, source=src, cfg=cfg, category=category, tags=tags, confidence=conf, rationale=rationale, note_path=note_path, pdf_asset=pdf_asset, md_asset=md_asset, image_index=image_index, image_count=image_count, parse_source=parse_source), encoding="utf-8")
    upsert_link_frontmatter(note_path, src)

    moved_to = None
    if from_inbox and local_pdf and local_pdf.exists() and not keep_source:
        inbox = Path(cfg.get("inbox", "")).expanduser().resolve()
        processed = inbox / str(cfg.get("processed_dir_name", "归档")) / date.today().isoformat()
        processed.mkdir(parents=True, exist_ok=True)
        dest = unique_path(processed / local_pdf.name)
        try:
            shutil.move(str(local_pdf), str(dest)); moved_to = str(dest)
            md_sidecar = local_pdf.with_suffix('.md')
            if md_sidecar.exists(): shutil.move(str(md_sidecar), str(unique_path(processed / md_sidecar.name)))
        except Exception as exc:
            parse_warning = (parse_warning or "") + f"; move failed: {exc}"
    warn = "; ".join(w for w in [parse_warning, image_warning, (None if conf else "low-confidence category")] if w)
    return AnalyzeRecord(input_value, "analyzed", src.get("source_type"), title, str(paper_dir), str(note_path), str(pdf_asset) if pdf_asset else None, str(md_asset), parse_source, str(images_dir) if images_dir.exists() else None, image_count, category, warn or None, moved_to)


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyze papers into Obsidian archive; supports single source or --inbox batch.")
    ap.add_argument("source", nargs="?", help="arXiv ID/link, PDF URL, local PDF, project page, blog, or webpage")
    ap.add_argument("--inbox", nargs="?", const="__CONFIG__", help="Scan inbox PDFs. Omit value to use config inbox; pass a path to override.")
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep-source", action="store_true")
    ap.add_argument("--no-images", action="store_true")
    ap.add_argument("--no-mineru", action="store_true")
    ap.add_argument("--use-existing-md", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    if args.inbox:
        inbox = Path(cfg.get("inbox") if args.inbox == "__CONFIG__" else args.inbox).expanduser().resolve()
        processed_base = inbox / str(cfg.get("processed_dir_name", "归档"))
        pdfs = []
        for p in sorted(inbox.glob("*.pdf")):
            try:
                p.resolve().relative_to(processed_base.resolve()); continue
            except ValueError:
                pdfs.append(p)
        with tempfile.TemporaryDirectory() as td:
            records = [analyze_one(str(p), cfg, work_root=Path(td), dry_run=args.dry_run, keep_source=args.keep_source, no_images=args.no_images, no_mineru=args.no_mineru, use_existing_md=args.use_existing_md, from_inbox=True) for p in pdfs]
        print(json.dumps({"ok": True, "mode": "inbox", "inbox": str(inbox), "count": len(records), "records": [asdict(r) for r in records]}, ensure_ascii=False, indent=2))
        return 0 if all(r.status not in {"resolve-failed", "parse-failed"} for r in records) else 1
    if not args.source:
        ap.error("provide a source or --inbox")
    with tempfile.TemporaryDirectory() as td:
        rec = analyze_one(args.source, cfg, work_root=Path(td), dry_run=args.dry_run, keep_source=True, no_images=args.no_images, no_mineru=args.no_mineru, use_existing_md=args.use_existing_md, from_inbox=False)
    print(json.dumps(asdict(rec), ensure_ascii=False, indent=2))
    return 0 if rec.status not in {"resolve-failed", "parse-failed"} else 1

if __name__ == "__main__":
    raise SystemExit(main())
