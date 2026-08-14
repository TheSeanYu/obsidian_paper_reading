# Paper Analysis Prompt

Use this after `scripts/paper_analyze.py` creates a note. Read the parsed Markdown asset and image index first.

Fill the note in Chinese unless config language is `en`. Use only the parsed paper/source content and recorded metadata. Unknown values must be `--`.

Required sections:

1. 摘要与核心要点：原文摘要、中文概述、3-5 个核心要点。
2. 研究背景与问题：任务、旧方法不足、问题重要性。
3. 方法概述：输入输出、模型架构、训练目标、推理流程、关键公式。
4. 方法架构与图片：嵌入最有价值的 3-5 张图并解释图意。
5. 实验与证据：数据集/平台、baseline、指标、主结果、消融、定性结果。
6. 深度分析：贡献、创新、优势、局限、适用边界。
7. 相关工作与技术路线：添加 Obsidian wiki-links；优先链接同目录论文和 `学习/Machine Learning` 中的主题笔记。
8. 综合评价：创新性、技术质量、证据充分性、实用性，给出理由。

Obsidian formula rules:

- Use Obsidian/MathJax delimiters only: inline formulas as `$...$`, display formulas as `$$ ... $$`.
- Do not output `\(...\)` or `\[...\]` delimiters in final notes.
- Put display formulas on their own lines with a blank line before and after the `$$` block.
- Do not place display formulas inside Markdown tables, indented code blocks, or nested callouts/lists. If a formula belongs to a list item, write the explanatory list item first, then put the formula as a separate unindented block.
- Keep LaTeX content conservative for Obsidian MathJax: prefer `\mathbb{R}` when braces avoid ambiguity; avoid custom macros unless they are defined in the note.
- After editing a note, run `scripts/normalize_obsidian_math.py <note-path>` to convert accidental LaTeX-style delimiters.

Link metadata rules:

- Preserve `github_url`, `project_url`, and `blog_url` frontmatter fields created by the script.
- If a GitHub repository, project page, or blog/writeup is found while reading the parsed paper/source, add it to the corresponding property; if absent, leave the property as an empty string.
- Do not move these links only into the body; keep the frontmatter property as the canonical machine-readable location.

Evidence rules:

- Do not invent numbers, datasets, baselines, links, or code repos.
- Verify `github_url`, `project_url`, and `blog_url` against the source material. Keep unavailable properties as empty strings and do not promote links from cited papers.
- Distinguish author claims from agent inference.
- If parsing source is `pypdf-fallback` or image extraction failed, add a short parsing-quality note.
