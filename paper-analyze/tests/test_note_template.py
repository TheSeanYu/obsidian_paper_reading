import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_legacy():
    name = "paper_analyze_legacy_note_template_test"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "scripts" / "paper_analyze_legacy.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


legacy = load_legacy()


class NoteTemplateTests(unittest.TestCase):
    def test_new_note_uses_generic_analysis_skeleton(self):
        with tempfile.TemporaryDirectory() as work:
            work_path = Path(work)
            note = legacy.make_note(
                title="Adapter Test Paper",
                source={
                    "document_id": "test-001",
                    "source_type": "local_pdf",
                    "source_url": "",
                    "canonical_url": "",
                    "github_url": "",
                    "project_url": "",
                    "blog_url": "",
                    "authors": "Test Author",
                    "published_date": "2026-08-14",
                    "abstract": "A test abstract.",
                },
                cfg={"vault_path": work},
                category="其他",
                tags=["Test"],
                confidence=0,
                rationale="template test",
                note_path=work_path / "Adapter Test Paper.md",
                pdf_asset=None,
                md_asset=None,
                image_index=None,
                image_count=0,
                parse_source="test",
            )

        self.assertIn("## 核心方案与研究设计", note)
        self.assertIn("## 关键图表与结构", note)
        self.assertIn("## 验证方式与证据", note)
        self.assertNotIn("## 方法概述", note)
        self.assertNotIn("### 核心方法", note)
        self.assertNotIn("### 关键公式", note)
        self.assertNotIn("### 方法架构与图片", note)
        self.assertNotIn("## 实验与证据", note)
        self.assertNotIn("![[assets/images/", note)


if __name__ == "__main__":
    unittest.main()
