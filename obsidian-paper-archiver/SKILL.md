---
name: obsidian-paper-archiver
description: Archive academic paper PDFs from a configured inbox into an Obsidian vault paper archive. Use when the user asks to scan a paper inbox, process PDFs, call MinerU or fallback PDF-to-Markdown parsing, create the current paper archive structure with assets/, classify papers into archive subdirectories, move processed inbox files, and write structured paper summary notes in Obsidian.
---

# Obsidian Paper Archiver

## Configuration

Read the shared local configuration from `~/.config/paper-analyze.yaml`. It is created from the repository's single sanitized template, `paper-analyze.config.example.yaml`, and is never stored in the skill directory.

- `inbox` and `vault_path` are required local values.
- `archive_root` defaults to `论文` when omitted.
- `processed_dir_name` defaults to `归档`.
- CLI flags override the shared configuration for one run.
- API keys belong in environment variables or the external `mineru_config_env`, never in YAML committed to Git.

Resulting paper structure:
- Paper structure:

```text
<archive_root>/<category>/<paper-folder>/
├── assets/
│   ├── paper.pdf
│   └── parsed-paper.md
└── <paper-folder>.md
```

## Main workflow

1. Run a dry scan first:

```bash
paper-archive-inbox --dry-run
```

2. If PDFs are found, archive them:

```bash
paper-archive-inbox
```

3. Review the JSON output:
   - `status=archived`: file structure and note skeleton were created.
   - `status=archived-needs-category-review`: paper was placed under `待分配`; report this to the user.
   - `status=parse-failed`: do not fabricate a summary; report the failing PDF and error.
   - `status=already-archived`: PDF filename already exists in the archive; duplicate creation was skipped.
   - `parse_source` must be preserved in the note. Expected values include `mineru-agent-api`, `mineru-standard-api`, `existing-companion-md`, `pypdf-fallback`, `pypdf2-fallback`, or `pymupdf4llm-fallback`.

4. For each archived paper, use the canonical contract from [paper-analyze/references/analysis_prompt.md](../paper-analyze/references/analysis_prompt.md).
   - Read the parsed Markdown and image index first.
   - Select one primary contribution type and at most one secondary type, then load only the matching sibling adapter under `../paper-analyze/references/`.
   - Preserve frontmatter, the source callout, user content, and `## 我的笔记`; do not use the legacy ML-only section order.

5. The script copies PDF/Markdown into the vault archive, then moves the original inbox PDF and any companion Markdown into `inbox/归档/YYYY-MM-DD/`. Use `--keep-source` only if the user asks not to move inbox originals.

## MinerU parsing behavior

Use `scripts/parse_pdf_to_md.py` directly for one-off parsing:

```bash
paper-parse-pdf paper.pdf --out paper.md
```

The archiver calls this parser automatically. The parser tries:

1. MinerU Agent lightweight API.
2. MinerU standard batch API if `MINERU_API_TOKEN`, `MINERU_API_KEY`, or `~/.config/obsidian-paper-archiver/config.env` is set.
3. Local fallback extraction with `pypdf`; if unavailable, tries `PyPDF2`, then `pymupdf4llm`.
4. Existing companion Markdown only when the agent explicitly passes `--use-existing-md`.

When MinerU fails and fallback succeeds, the parser records the MinerU error in the result and the note records the fallback source.

## Classification rules

The script performs a first-pass keyword classification into existing Robotics/VLA/RL-style directories. The agent must review category quality from the JSON output and the note:

- If confidence is `0`, tell the user the paper was put under the configured archive root's `待分配` directory.
- If the chosen category is clearly wrong, move the whole paper folder to a better archive subdirectory and update `archive_category` in frontmatter.
- If no suitable existing category exists, keep it under `待分配` and mention the proposed new category in the final response.

## Resource map

- `scripts/archive_inbox.py`: scan inbox, parse PDFs, create archive folders and note skeletons, move processed inbox originals.
- `scripts/parse_pdf_to_md.py`: MinerU API + pypdf fallback parser. Use or patch this instead of rewriting MinerU code.
- `references/structured_summary_prompt.md`: load before filling a paper summary note.
- `references/configuration.md`: shared configuration, credential handling, and override commands.
