#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
ENTRYPOINT = SCRIPTS / "paper_analyze.py"
sys.path.insert(0, str(SCRIPTS))

import paper_analyze as app  # noqa: E402
from category_classifier import ClassificationDecision  # noqa: E402
from category_selector import CategorySelectionCancelled  # noqa: E402


CATEGORY = "Robotics/世界模型-WAM/像素-视频空间-World-Action Generation"


def decision(status="ambiguous"):
    return ClassificationDecision(
        recommended_category=CATEGORY,
        status=status,
        score=8,
        margin=1,
        rationale="test rationale",
        candidates=[],
    )


def prepared(name="paper", status="ambiguous"):
    return app.PreparedPaper(
        input_value=name,
        source_input=name,
        work=Path("/tmp") / name,
        source={"source_type": "title", "title": name},
        title=name,
        folder_name=name,
        note_stem=name,
        classification=decision(status),
    )


class SelectionTests(unittest.TestCase):
    def test_noninteractive_ambiguous_result_falls_back_to_other(self):
        item = prepared()
        cfg = {"unknown_category": "其他"}
        with mock.patch.object(app.legacy, "discover_leaf_categories", return_value=[CATEGORY, "其他"]), \
             mock.patch.object(app.sys.stdin, "isatty", return_value=False), \
             mock.patch.object(app.sys.stdout, "isatty", return_value=False):
            app._select_prepared(
                item,
                cfg,
                category_override=None,
                category_reason=None,
                choose_category=False,
                no_category_prompt=False,
            )
        self.assertEqual(item.category, "其他")
        self.assertEqual(item.classification_method, "fallback")

    def test_explicit_reason_is_recorded_as_agent_method(self):
        item = prepared()
        with mock.patch.object(app.legacy, "discover_leaf_categories", return_value=[CATEGORY, "其他"]):
            app._select_prepared(
                item,
                {"unknown_category": "其他"},
                category_override=CATEGORY,
                category_reason="The paper explicitly generates future video states.",
                choose_category=False,
                no_category_prompt=False,
            )
        self.assertEqual(item.category, CATEGORY)
        self.assertEqual(item.classification_method, "agent")

    def test_forced_selector_uses_manual_method(self):
        item = prepared(status="confident")
        with mock.patch.object(app.legacy, "discover_leaf_categories", return_value=[CATEGORY, "其他"]), \
             mock.patch.object(app, "select_category", return_value="其他") as selector:
            app._select_prepared(
                item,
                {"unknown_category": "其他"},
                category_override=None,
                category_reason=None,
                choose_category=True,
                no_category_prompt=False,
            )
        selector.assert_called_once()
        self.assertEqual(item.category, "其他")
        self.assertEqual(item.classification_method, "manual-tui")


class PreflightAtomicityTests(unittest.TestCase):
    def _run_main_with_inbox(self, inbox: Path, prepare_side_effect, select_side_effect=None):
        cfg = {
            "vault_path": str(inbox / "vault"),
            "archive_root": "论文",
            "inbox": str(inbox),
            "processed_dir_name": "归档",
            "unknown_category": "其他",
        }
        argv = [str(ENTRYPOINT), "--inbox", str(inbox)]
        with mock.patch.object(app.sys, "argv", argv), \
             mock.patch.object(app.legacy, "load_config", return_value=cfg), \
             mock.patch.object(app, "prepare_one", side_effect=prepare_side_effect), \
             mock.patch.object(app, "_select_prepared", side_effect=select_side_effect) as select_mock, \
             mock.patch.object(app, "archive_prepared") as archive_mock, \
             mock.patch.object(app.sys, "stdout", new_callable=io.StringIO):
            code = app.main()
        return code, select_mock, archive_mock

    def test_prepare_failure_prevents_all_selection_and_archiving(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp)
            (inbox / "a.pdf").touch()
            (inbox / "b.pdf").touch()
            error = app.AnalyzeRecord("b.pdf", "resolve-failed", warning="broken")
            code, select_mock, archive_mock = self._run_main_with_inbox(
                inbox, [prepared("a"), error]
            )
        self.assertEqual(code, 1)
        select_mock.assert_not_called()
        archive_mock.assert_not_called()

    def test_selector_cancellation_prevents_all_archiving(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp)
            (inbox / "a.pdf").touch()
            (inbox / "b.pdf").touch()
            code, select_mock, archive_mock = self._run_main_with_inbox(
                inbox,
                [prepared("a"), prepared("b")],
                [None, CategorySelectionCancelled("cancelled")],
            )
        self.assertEqual(code, 2)
        self.assertEqual(select_mock.call_count, 2)
        archive_mock.assert_not_called()


class CliContractTests(unittest.TestCase):
    def _config(self, root: Path) -> Path:
        vault = root / "vault"
        (vault / "论文" / CATEGORY).mkdir(parents=True)
        (vault / "论文" / "其他").mkdir(parents=True)
        config = root / "config.yaml"
        config.write_text(
            "\n".join([
                f'vault_path: "{vault}"',
                'archive_root: "论文"',
                f'inbox: "{root / "inbox"}"',
                'unknown_category: "其他"',
            ]) + "\n",
            encoding="utf-8",
        )
        return config

    def test_classify_only_is_offline_for_title_and_does_not_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self._config(root)
            before = sorted(path.relative_to(root) for path in root.rglob("*"))
            result = subprocess.run(
                [sys.executable, str(ENTRYPOINT),
                 "Fast-WAM: Do World Action Models Need Test-time Future Imagination?",
                 "--config", str(config), "--classify-only"],
                text=True,
                capture_output=True,
                check=False,
            )
            after = sorted(path.relative_to(root) for path in root.rglob("*"))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "classification-preview")
        self.assertEqual(payload["local_decision"]["recommended_category"], CATEGORY)
        self.assertEqual(before, after)

    def test_agent_override_writes_parseable_classification_metadata(self):
        import yaml

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self._config(root)
            reason = "Explicit WAM with test-time future imagination."
            result = subprocess.run(
                [sys.executable, str(ENTRYPOINT),
                 "Fast-WAM: Do World Action Models Need Test-time Future Imagination?",
                 "--config", str(config), "--category", CATEGORY,
                 "--category-reason", reason, "--no-images", "--no-mineru"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            note_text = Path(payload["note"]).read_text(encoding="utf-8")
            frontmatter = note_text.split("---", 2)[1]
            metadata = yaml.safe_load(frontmatter)
            index_path = Path(payload["paper_index"]["path"])
            self.assertTrue(index_path.exists())
            self.assertIn(payload["title"], index_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["paper_index"]["paper_count"], 1)
        self.assertEqual(metadata["classification_method"], "agent")
        self.assertEqual(metadata["classification_rationale"], reason)
        self.assertIsNone(metadata["classification_confidence"])
        self.assertEqual(metadata["classification_status"], "confident")
        self.assertIsInstance(metadata["classification_candidates"], list)

    def test_no_index_skips_automatic_navigation_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self._config(root)
            result = subprocess.run(
                [sys.executable, str(ENTRYPOINT), "Fast-WAM: Future Imagination",
                 "--config", str(config), "--category", CATEGORY,
                 "--no-images", "--no-mineru", "--no-index"],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertNotIn("paper_index", payload)
            self.assertFalse((root / "vault" / "论文" / "论文导航.md").exists())

    def test_invalid_explicit_category_fails_fast(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self._config(root)
            result = subprocess.run(
                [sys.executable, str(ENTRYPOINT), "A paper title", "--config", str(config),
                 "--category", "Robotics/does-not-exist"],
                text=True,
                capture_output=True,
                check=False,
            )
        self.assertEqual(result.returncode, 2)
        self.assertIn("existing leaf category", result.stderr)

    def test_choose_category_requires_tty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self._config(root)
            result = subprocess.run(
                [sys.executable, str(ENTRYPOINT), "A paper title", "--config", str(config),
                 "--choose-category"],
                text=True,
                capture_output=True,
                check=False,
            )
        self.assertEqual(result.returncode, 2)
        self.assertIn("interactive TTY", result.stderr)


if __name__ == "__main__":
    unittest.main()
