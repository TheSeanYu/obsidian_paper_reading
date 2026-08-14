---
name: paper-analyze
description: Analyze, classify, archive, index, and search papers in an Obsidian vault from arXiv IDs/links, public PDF URLs, local PDFs, project pages, blogs, webpages, or a configured paper inbox. Use when the user asks for paper-analyze, manual category selection, paper navigation/index maintenance, one-click inbox analysis, MinerU/PDF fallback parsing, figure extraction, or paper-search.
---

# Paper Analyze + Obsidian Archive

Use `scripts/paper_analyze.py` for source resolution, semantic classification, parsing, image extraction, and archive creation. Read configuration from `~/.config/paper-analyze.yaml`; treat `vault_path` and `archive_root` there as authoritative.

## Agent classification workflow

For an agent-driven paper analysis, classify semantically before archiving:

1. Run a metadata-only preview:

   ```bash
   paper-analyze "<source>" --classify-only
   ```

2. Read `title`, `abstract`, `available_categories`, and `local_decision`. Apply [references/taxonomy.md](references/taxonomy.md): identify contribution type first, then the major branch, then the leaf from the primary prediction target, training objective, control interface, or system role. Treat local candidates as hints, not authority. Do not infer a leaf from generic ancestor words such as `world`, `action`, `video`, `robot`, or from an incidental component, cited baseline, or deployment setting.

3. If one live leaf is semantically supported, archive with the exact path and a concise reason:

   ```bash
   paper-analyze "<source>" \
     --category "Robotics/视觉语言动作-VLA/连续-扩散-流匹配" \
     --category-reason "VLA deployment method centered on asynchronous continuous action chunks"
   ```

4. If the choice remains genuinely uncertain, use `--choose-category` in an interactive terminal or leave the non-interactive run conservative so it falls back to `其他`. Never invent a taxonomy path.

`--classify-only` does not archive, parse, extract images, or download an arXiv PDF. `--category` validates against the live deepest taxonomy leaves. `--category-reason` records `classification_method: agent` in new notes.

## User-facing category controls

Use a searchable terminal selector:

```bash
paper-analyze "<source>" --choose-category
```

The selector orders local candidates first, supports `/` search, arrow/Page navigation, Enter to select, and `q`/Esc to cancel. It requires stdin and stdout to be a TTY. On cancellation, no archive operation starts; inbox mode completes every category decision before moving or archiving any item.

Use an exact category without the selector:

```bash
paper-analyze "<source>" \
  --category "Robotics/世界模型-WAM/潜空间-结构化-WAM"
```

Use `--no-category-prompt` for deterministic non-interactive automation. A local `ambiguous` or `no-match` result then goes to `其他`.

## Automatic classifier contract

Discover valid categories dynamically by recursively scanning `vault_path/archive_root`. Only deepest taxonomy directories are valid; ignore paper instance folders containing `assets/` or direct paper notes.

The local v2 fallback is intentionally conservative:

- Require branch-specific evidence for profiled branches and leaf-specific evidence for every result.
- Apply the WAM gate in [references/taxonomy.md](references/taxonomy.md): generic future prediction or the presence of a world/video component cannot select the pixel/video WAM leaf.
- Weight title evidence above abstract evidence.
- Return `confident`, `ambiguous`, or `no-match` with score, margin, rationale, and candidates.
- Mark close top candidates or strong candidates from different major branches as `ambiguous`.
- Open the selector automatically for `ambiguous`/`no-match` only when attached to a TTY; otherwise use `其他`.

New notes expose `classification_method`, `classification_status`, `classification_score`, `classification_margin`, `classification_rationale`, and `classification_candidates`. `classification_confidence` remains for compatibility and is numeric only for a local confident decision.

Read [references/taxonomy.md](references/taxonomy.md) before changing semantic profiles. Read [references/configuration.md](references/configuration.md) when tuning thresholds, aliases, required evidence, or negative evidence.

## Analyze one source

For arXiv IDs/links, public PDF URLs, local PDFs, project pages, blogs, or webpages:

```bash
paper-analyze "<source>"
paper-analyze "<source>" --dry-run
```

Normalize `alphaxiv.org/abs/<id>` and `alphaxiv.org/pdf/<id>` as arXiv sources.

## Analyze inbox

```bash
paper-analyze --inbox --dry-run
paper-analyze --inbox
paper-analyze --inbox "/path/to/inbox"
```

Use `--keep-source` to retain source PDFs. Otherwise, after successful processing, move them under `<inbox>/<processed_dir_name>/YYYY-MM-DD/`. Prepare all inbox sources and finish all category choices before creating archive records or moving source files.

## Paper navigation index

Maintain `<archive_root>/<paper_index_filename>` as a generated Obsidian navigation page. Render only category branches containing papers as nested headings: map the first path component to H2, then increase one heading level per component up to H6. Do not repeat parent breadcrumbs. Put a collapsed, full-width paper callout directly below each category containing papers. Place the title on the first line, the unlabeled time value on the second, and unlabeled meaningful keywords on the third; separate adjacent papers with a horizontal rule. Omit authors, document IDs, source, and status from expanded lists while retaining them in note properties and using IDs for duplicate-data warnings. Hide generic display tags (`Paper`, `Robotics`, `arxiv`), flag domains outside the live taxonomy, and report unique-paper and main-note counts separately when document IDs are duplicated. Ignore parsed assets, image indexes, QA, and supplementary notes.

Use the generated note class `paper-index-hierarchy`. Unless `maintain_paper_index_css: false`, install the bundled `assets/paper-index-hierarchy.css` as the Obsidian snippet `.obsidian/snippets/paper-index-hierarchy.css` and preserve existing `enabledCssSnippets` entries while enabling it.

Successful non-dry-run single and inbox archives rebuild the index automatically once. Disable automatic maintenance in configuration with `maintain_paper_index: false`, or skip it for one archive run with `--no-index`. Never overwrite an existing same-name file unless it contains the managed marker.

Rebuild manually with either command:

```bash
paper-analyze --update-index
paper-index
```

Use `--dry-run` with either command to validate counts and destination without writing. After an agent refines a paper note's tags or frontmatter, run `--update-index` again so the navigation reflects the final properties.

## Parsing and images

For arXiv inputs, try arXiv source TeX first, then MinerU, then local PDF fallbacks (`pypdf`, `PyPDF2`, `pymupdf4llm`). For other PDFs, try MinerU before local fallbacks. Read MinerU credentials from `MINERU_API_TOKEN`, `MINERU_API_KEY`, or the configured `mineru_config_env`.

Extract images by default to `assets/images/`: arXiv source package first, PDF fallback. Use `--no-images` only when requested. Missing PyMuPDF should produce a warning without blocking note creation.

## Notes, folders, and links

Create `<archive_root>/<live-leaf-category>/<paper-folder>/`, with PDF/Markdown in `assets/` and images in `assets/images/`. Use `(ABBR)Paper Title` for the folder when an acronym is detected; use a sanitized title otherwise.

Detect first-party implementation/project/writeup links from source metadata, landing pages, parsed text, and PDF annotations before references. Always write string properties `github_url`, `project_url`, and `blog_url`; use `""` when unavailable and never guess. Preserve non-empty user-maintained values on reruns.

Backfill links with:

```bash
paper-backfill-links
paper-backfill-links "论文/Robotics/.../paper.md" --dry-run
```

## Agent follow-up

After archiving, read the created note, parsed Markdown, image index, and [references/analysis_prompt.md](references/analysis_prompt.md). Identify one primary contribution type and at most one useful secondary type, then read only the matching adapters:

- [learned model](references/type-learned-model.md)
- [algorithm, optimization, planning, or control](references/type-algorithm-control.md)
- [system or hardware](references/type-system-hardware.md)
- [dataset or data resource](references/type-dataset.md)
- [benchmark or evaluation protocol](references/type-benchmark.md)
- [theory or formal result](references/type-theory.md)
- [experimental or empirical study](references/type-empirical-study.md)
- [survey, taxonomy, or position paper](references/type-survey.md)

Use the primary adapter to organize dynamic subsections under the fixed top-level note structure. Merge only material dimensions from the secondary adapter and do not print the type labels in a normal note. Do not overwrite user content or `## 我的笔记`. Keep normal archive images as `![[assets/images/name.png|800]]` and formulas in Obsidian MathJax delimiters (`$...$`, `$$...$$`). Normalize accidental delimiters with:

```bash
paper-normalize-math "<note-or-archive-path>"
```

## Search existing notes

```bash
paper-search "VLA" "flow matching"
```

Return grouped Obsidian wiki-links ranked by title, author, domain, tag, and content relevance.
