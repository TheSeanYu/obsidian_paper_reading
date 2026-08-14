# paper-analyze configuration

Use `~/.config/paper-analyze.yaml` as the authoritative local configuration. The repository intentionally contains only one sanitized template: its root-level `paper-analyze.config.example.yaml`. Copy that file outside the repository and edit the copy. Do not create a second checked-in example here.

`vault_path` and `inbox` are required. `mineru_config_env` should point to an external environment file; API keys must not appear in this YAML file.

## Paper navigation

- `maintain_paper_index`: rebuild the managed navigation after a successful archive; default `true`.
- `paper_index_filename`: Markdown filename created directly inside `archive_root`; default `论文导航.md`. Paths and non-Markdown filenames are rejected.
- `maintain_paper_index_css`: install and enable the managed `paper-index-hierarchy` CSS snippet; default `true`.

The generator owns files containing `<!-- paper-analyze:paper-index -->` and refuses to overwrite an unmanaged same-name note. It scans only notes with `source_type` plus `document_id` or `arxiv_id`, excludes `assets/` and `images/`, writes atomically, and preserves the file when generated content is unchanged.

The managed page renders only used category branches as nested H2-H6 headings, followed by per-category collapsed callouts. A managed note-specific CSS snippet visually indents H3-H6 while leaving paper callouts full width. Paper titles occupy the full entry width; only unlabeled time and meaningful keyword values are stacked below, and adjacent papers are separated by a horizontal rule. Authors, document IDs, source, and status remain in note frontmatter but are omitted from expanded lists. Document IDs are still used in duplicate-data warnings, and generic display tags are omitted.

## Taxonomy discovery

The classifier scans `vault_path/archive_root` on every run and targets only deepest taxonomy folders. Direct paper folders and `assets/`/`images/` directories are excluded. `unknown_category` must itself be a discovered leaf if it should appear in manual selection.

Use [taxonomy.md](taxonomy.md) for semantic precedence and leaf boundaries. Configuration profiles should refine evidence for a live leaf; they should not bypass contribution-type precedence or the World Action Model gate.

## Scoring and confidence

Built-in semantic profiles provide branch and leaf signals. A title hit scores 6 and an abstract hit scores 2. A profiled branch must have branch evidence, and every selected leaf must have leaf evidence. Generic path words are excluded from derived evidence.

- `classification.min_score`: minimum best-candidate score for confidence; default `6`.
- `classification.min_margin`: minimum score gap over the second eligible candidate; default `3`.
- Strong eligible candidates in different major branches force `ambiguous`, even if the numeric margin passes.

Keep thresholds conservative. Prefer agent/manual review over lowering them to force a category.

## Per-category profiles

Profile keys should be exact live leaf paths:

- `required_any`: at least one phrase must match for eligibility.
- `positive`: adds leaf-specific evidence and score.
- `negative`: subtracts score when matched; it does not make a leaf eligible.
- `category_aliases`: backward-compatible shorthand for `positive`.

Phrase matching is normalized and boundary-aware. Use semantic multiword phrases, not broad words such as `world`, `action`, `video`, `robot`, or `model`.

Do not rely on `OBSIDIAN_VAULT_PATH`; `vault_path` in this file is authoritative.
