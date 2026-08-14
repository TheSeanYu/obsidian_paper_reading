# Structured Paper Summary Compatibility Prompt

This compatibility workflow uses the canonical analysis contract maintained by `paper-analyze`. Do not maintain a second summary schema here.

1. Read [analysis_prompt.md](../../paper-analyze/references/analysis_prompt.md).
2. Identify one primary contribution type and at most one material secondary type.
3. Load only the matching adapter from `../../paper-analyze/references/type-*.md`.
4. Fill the archived note with the canonical fixed top-level structure and dynamic subsections.
5. Preserve frontmatter, the source callout, parse quality, user-authored content, and `## 我的笔记`.

Use only parsed paper content and verified metadata. Do not fall back to the former fixed model-architecture, training, inference, and experiment template.
