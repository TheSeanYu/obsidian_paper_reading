#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
INDEX_SCRIPT = SCRIPTS / "paper_index.py"
ENTRYPOINT = SCRIPTS / "paper_analyze.py"
sys.path.insert(0, str(SCRIPTS))

from paper_index import (  # noqa: E402
    CSS_CLASS,
    CSS_SNIPPET_NAME,
    MANAGED_MARKER,
    collect_papers,
    update_paper_index,
)


CATEGORY_A = "Robotics/视觉语言动作-VLA/连续-扩散-流匹配"
CATEGORY_B = "Robotics/世界模型-WAM/潜空间-结构化-WAM"
CATEGORY_C = "Robotics/强化学习-RL/行走-Locomotion/Motion Tracking"


def write_note(
    path: Path,
    *,
    title: str,
    category: str,
    published: str,
    document_id: str,
    source_type: str = "arxiv",
    status: str = "analyzed",
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join([
            "---",
            f'document_id: "{document_id}"',
            f'arxiv_id: "{document_id}v2"',
            f'source_type: "{source_type}"',
            f'title: "{title}"',
            'authors: "Alice Example, Bob Example, Carol Example, Dave Example"',
            f'published: "{published}"',
            f'domain: "{category}"',
            'tags: ["Paper", "VLA", "Flow|Matching"]',
            f'status: "{status}"',
            "---",
            f"# {title}",
        ]) + "\n",
        encoding="utf-8",
    )


class PaperIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.vault = self.root / "vault"
        self.archive = self.vault / "论文"
        (self.archive / CATEGORY_A).mkdir(parents=True)
        (self.archive / CATEGORY_B).mkdir(parents=True)
        (self.archive / "其他").mkdir(parents=True)
        self.obsidian = self.vault / ".obsidian"
        self.obsidian.mkdir(parents=True)
        (self.obsidian / "appearance.json").write_text(
            json.dumps({"enabledCssSnippets": ["justify-text"]}, indent=2) + "\n",
            encoding="utf-8",
        )
        self.cfg = {
            "vault_path": str(self.vault),
            "archive_root": "论文",
            "unknown_category": "其他",
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_collects_only_main_paper_notes(self):
        write_note(
            self.archive / CATEGORY_A / "New Paper" / "New Paper.md",
            title="New | Paper",
            category=CATEGORY_A,
            published="2026-01-02",
            document_id="2601.00002",
        )
        write_note(
            self.archive / CATEGORY_A / "Old Paper" / "Old Paper.md",
            title="Old Paper",
            category=CATEGORY_A,
            published="2025-01-02",
            document_id="2501.00002",
        )
        assets = self.archive / CATEGORY_A / "New Paper" / "assets"
        write_note(
            assets / "parsed.md",
            title="Parsed artifact",
            category=CATEGORY_A,
            published="2026-01-02",
            document_id="artifact",
        )
        (self.archive / CATEGORY_A / "New Paper" / "QA.md").write_text("# QA\n", encoding="utf-8")

        entries, skipped = collect_papers(self.cfg)
        self.assertEqual(skipped, 0)
        self.assertEqual({entry.title for entry in entries}, {"New | Paper", "Old Paper"})

        result = update_paper_index(self.cfg, generated_date="2026-08-13")
        text = Path(result.path).read_text(encoding="utf-8")
        self.assertEqual(result.paper_count, 2)
        self.assertTrue(result.css_changed)
        self.assertIn(MANAGED_MARKER, text)
        self.assertIn('paper_index_layout: "hierarchical-headings"', text)
        self.assertIn("cssclasses:\n  - " + CSS_CLASS, text)
        self.assertIn("## Robotics", text)
        self.assertIn("### 视觉语言动作-VLA", text)
        self.assertIn("#### 连续-扩散-流匹配", text)
        self.assertNotIn("## 分类概览", text)
        self.assertNotIn("Robotics ›", text)
        self.assertNotIn("潜空间-结构化-WAM", text)
        self.assertIn(
            "> - **[[论文/Robotics/视觉语言动作-VLA/连续-扩散-流匹配/New Paper/New Paper|New \\| Paper]]**  ",
            text,
        )
        tick = chr(96)
        self.assertIn(f">   {tick}2026-01-02{tick}", text)
        self.assertNotIn("时间：", text)
        self.assertNotIn("关键词：", text)
        self.assertIn(f"{tick}Flow|Matching{tick}", text)
        self.assertNotIn(tick + "Paper" + tick, text)
        self.assertNotIn("Alice Example", text)
        self.assertNotIn("2601.00002", text)
        self.assertNotIn("2501.00002", text)
        self.assertEqual(text.count("> ---"), 1)
        self.assertIn("> [!abstract]- 展开 2 篇论文", text)
        self.assertNotIn("| 论文 | 日期 |", text)
        self.assertNotIn("来源：", text)
        self.assertNotIn("状态：", text)
        self.assertLess(text.index("New \\| Paper"), text.index("Old Paper"))

        css_target = (
            self.obsidian / "snippets" / f"{CSS_SNIPPET_NAME}.css"
        )
        self.assertTrue(css_target.exists())
        css = css_target.read_text(encoding="utf-8")
        self.assertIn(
            ".markdown-preview-view.paper-index-hierarchy h3", css
        )
        self.assertNotIn("callout", css.casefold())
        appearance = json.loads(
            (self.obsidian / "appearance.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            appearance["enabledCssSnippets"],
            ["justify-text", CSS_SNIPPET_NAME],
        )

        second = update_paper_index(self.cfg, generated_date="2026-08-13")
        self.assertFalse(second.changed)
        self.assertFalse(second.css_changed)

    def test_renders_deep_category_as_h5(self):
        write_note(
            self.archive / CATEGORY_C / "Tracking" / "Tracking.md",
            title="Tracking",
            category=CATEGORY_C,
            published="2026-03-04",
            document_id="2603.00004",
        )
        result = update_paper_index(self.cfg, generated_date="2026-08-13")
        text = Path(result.path).read_text(encoding="utf-8")
        self.assertIn("## Robotics", text)
        self.assertIn("### 强化学习-RL", text)
        self.assertIn("#### 行走-Locomotion", text)
        self.assertIn("##### Motion Tracking", text)

    def test_reports_duplicate_ids_and_stale_domains(self):
        write_note(
            self.archive / CATEGORY_A / "Copy One" / "Copy One.md",
            title="Copy One", category="Legacy/Category",
            published="2026-01-01", document_id="2601.12345",
        )
        write_note(
            self.archive / CATEGORY_B / "Copy Two" / "Copy Two.md",
            title="Copy Two", category=CATEGORY_B,
            published="2026-01-01", document_id="2601.12345",
        )
        result = update_paper_index(self.cfg, generated_date="2026-08-13")
        text = Path(result.path).read_text(encoding="utf-8")
        self.assertEqual(result.paper_count, 1)
        self.assertEqual(result.note_count, 2)
        self.assertEqual(result.duplicate_note_count, 1)
        self.assertIn("### Category ⚠", text)
        self.assertIn("> [!warning] 非实时分类", text)
        self.assertIn("此分类不属于当前实时叶子目录", text)
        self.assertIn("以下文档 ID 对应多个主笔记", text)
        self.assertIn("`2601.12345`", text)

    def test_nondefault_hidden_properties_remain_omitted(self):
        write_note(
            self.archive / CATEGORY_A / "Web Paper" / "Web Paper.md",
            title="Web Paper",
            category=CATEGORY_A,
            published="2026-02-03",
            document_id="web-paper",
            source_type="web",
            status="pending",
        )
        result = update_paper_index(self.cfg, generated_date="2026-08-13")
        text = Path(result.path).read_text(encoding="utf-8")
        tick = chr(96)
        self.assertIn(f">   {tick}2026-02-03{tick}", text)
        self.assertNotIn("时间：", text)
        self.assertNotIn("关键词：", text)
        self.assertNotIn("Alice Example", text)
        self.assertNotIn("web-paper", text)
        self.assertNotIn("来源：", text)
        self.assertNotIn("状态：", text)

    def test_refuses_to_overwrite_unmanaged_file(self):
        target = self.archive / "论文导航.md"
        target.write_text("# My manual note\n", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "unmanaged"):
            update_paper_index(self.cfg, generated_date="2026-08-13")
        self.assertEqual(target.read_text(encoding="utf-8"), "# My manual note\n")
        self.assertFalse(
            (self.obsidian / "snippets" / f"{CSS_SNIPPET_NAME}.css").exists()
        )
        appearance = json.loads(
            (self.obsidian / "appearance.json").read_text(encoding="utf-8")
        )
        self.assertEqual(appearance["enabledCssSnippets"], ["justify-text"])

    def test_standalone_cli_dry_run_does_not_write(self):
        config = self.root / "config.yaml"
        config.write_text(
            f'vault_path: "{self.vault}"\narchive_root: "论文"\nunknown_category: "其他"\n',
            encoding="utf-8",
        )
        result = subprocess.run(
            [sys.executable, str(INDEX_SCRIPT), "--config", str(config), "--dry-run"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "index-preview")
        self.assertTrue(payload["css_changed"])
        self.assertFalse((self.archive / "论文导航.md").exists())
        self.assertFalse(
            (self.obsidian / "snippets" / f"{CSS_SNIPPET_NAME}.css").exists()
        )
        appearance = json.loads(
            (self.obsidian / "appearance.json").read_text(encoding="utf-8")
        )
        self.assertEqual(appearance["enabledCssSnippets"], ["justify-text"])

    def test_paper_analyze_manual_update_index_cli(self):
        config = self.root / "config.yaml"
        config.write_text(
            f'vault_path: "{self.vault}"\narchive_root: "论文"\nunknown_category: "其他"\n',
            encoding="utf-8",
        )
        result = subprocess.run(
            [sys.executable, str(ENTRYPOINT), "--config", str(config), "--update-index"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "index-updated")
        self.assertTrue(payload["css_changed"])
        self.assertTrue((self.archive / "论文导航.md").exists())
        self.assertTrue(
            (self.obsidian / "snippets" / f"{CSS_SNIPPET_NAME}.css").exists()
        )
        appearance = json.loads(
            (self.obsidian / "appearance.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            appearance["enabledCssSnippets"],
            ["justify-text", CSS_SNIPPET_NAME],
        )

    def test_can_disable_managed_index_css(self):
        self.cfg["maintain_paper_index_css"] = False
        result = update_paper_index(self.cfg, generated_date="2026-08-13")
        self.assertFalse(result.css_changed)
        self.assertFalse(
            (self.obsidian / "snippets" / f"{CSS_SNIPPET_NAME}.css").exists()
        )
        appearance = json.loads(
            (self.obsidian / "appearance.json").read_text(encoding="utf-8")
        )
        self.assertEqual(appearance["enabledCssSnippets"], ["justify-text"])


if __name__ == "__main__":
    unittest.main()
