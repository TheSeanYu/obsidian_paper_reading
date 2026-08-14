import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = [
    "type-learned-model.md",
    "type-algorithm-control.md",
    "type-system-hardware.md",
    "type-dataset.md",
    "type-benchmark.md",
    "type-theory.md",
    "type-empirical-study.md",
    "type-survey.md",
]


class AnalysisResourceTests(unittest.TestCase):
    def test_all_adapters_exist_and_are_routed(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        prompt = (ROOT / "references" / "analysis_prompt.md").read_text(
            encoding="utf-8"
        )
        for name in ADAPTERS:
            self.assertTrue((ROOT / "references" / name).is_file(), name)
            self.assertIn(name, skill)
            self.assertIn(name, prompt)

    def test_prompt_uses_generic_contract(self):
        prompt = (ROOT / "references" / "analysis_prompt.md").read_text(
            encoding="utf-8"
        )
        for heading in [
            "## 核心方案与研究设计",
            "## 关键图表与结构",
            "## 验证方式与证据",
        ]:
            self.assertIn(heading, prompt)
        self.assertIn("If a subsection or dimension does not apply, omit it", prompt)
        self.assertNotIn("3. 方法概述", prompt)
        self.assertNotIn("3-5 张图", prompt)

    def test_survey_adapter_separates_evidence_layers(self):
        survey = (ROOT / "references" / "type-survey.md").read_text(
            encoding="utf-8"
        )
        for requirement in [
            "State early whether the work is a systematic review",
            "Map representative work to the taxonomy",
            "Keep the survey artifact distinct from the field it surveys",
            "do not prefix most paragraphs or bullets with provenance markers",
            "Do not mix evidence for the survey's coverage and taxonomy",
        ]:
            self.assertIn(requirement, survey)


if __name__ == "__main__":
    unittest.main()
