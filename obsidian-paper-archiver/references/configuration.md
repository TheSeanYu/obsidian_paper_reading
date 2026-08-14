# Obsidian Paper Archiver Configuration

The repository has one configuration template: `paper-analyze.config.example.yaml` at its root. Copy it to `~/.config/paper-analyze.yaml`, edit the local copy, and never copy credentials into the repository.

The archiver reads the same configuration as `paper-analyze`. A normal run therefore needs no path flags:

```bash
paper-archive-inbox --dry-run
```

For a one-off override, use `--inbox`, `--vault`, `--archive-root`, or `--config /path/to/local.yaml`.

Useful options:

- `--dry-run`: scan and classify without writing files.
- `--no-mineru`: skip MinerU and use local fallback extraction.
- `--keep-source`: copy into the vault but do not move inbox originals into `归档/YYYY-MM-DD`.
- `--use-existing-md`: use a companion Markdown already in the inbox instead of calling MinerU first.
- `--recursive`: scan nested PDFs under the inbox, excluding the processed folder.
- `--timeout N`: MinerU Agent timeout in seconds.

MinerU token configuration:

- Preferred shell env: `export MINERU_API_TOKEN=...`
- Also supported: `~/.config/obsidian-paper-archiver/config.env` containing `MINERU_API_TOKEN=...`

Python package notes:

- MinerU API calls need `requests`.
- Local fallback prefers `pypdf`; if unavailable, it tries `PyPDF2`, then `pymupdf4llm`.
- Do not install packages automatically unless the user approves or explicitly asks.

Operational policy:

1. Always run `--dry-run` before a real archive run when multiple PDFs are present.
2. Do not delete inbox files. The script moves processed originals into `inbox/归档/YYYY-MM-DD/` for recovery.
3. Do not overwrite existing vault notes; review collisions manually.
