---
name: paper-search
description: Search existing Obsidian paper notes by title, author, keyword, tag, domain, or arXiv/document ID using the shared paper-analyze archive configuration. Use when the user asks for paper-search, finding papers already in the local vault, filtering archived paper notes, or revisiting related paper notes; do not use for downloading new papers.
---

# Paper Search

Use the shared Paper Analyze search script:

```bash
paper-search "query" [more terms]
```

Examples:

```bash
paper-search VLA flow matching
paper-search TANGO --limit 10
paper-search "motion tracking" --json
```

The script reads `~/.config/paper-analyze.yaml`; its `vault_path` and `archive_root` are authoritative. Return Obsidian wiki-links grouped by archive category and sorted by relevance.
