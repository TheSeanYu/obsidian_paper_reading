#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from unittest import mock
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from category_selector import (  # noqa: E402
    display_width,
    filter_categories,
    order_categories,
    truncate_display,
    _set_cursor,
)


class CategorySelectorTests(unittest.TestCase):
    def test_candidates_are_ordered_before_alphabetical_remainder(self):
        categories = ["z/末尾", "a/开头", "m/中间"]
        candidates = [{"category": "m/中间"}, {"category": "z/末尾"}]
        self.assertEqual(order_categories(categories, candidates), ["m/中间", "z/末尾", "a/开头"])

    def test_search_requires_all_terms(self):
        categories = [
            "Robotics/世界模型-WAM/潜空间-结构化-WAM",
            "Robotics/世界模型-WAM/像素-视频空间-World-Action Generation",
            "Robotics/视觉语言动作-VLA/连续-扩散-流匹配",
        ]
        self.assertEqual(filter_categories(categories, "世界 潜空间"), [categories[0]])

    def test_wide_character_truncation_honors_terminal_width(self):
        self.assertEqual(display_width("A世界"), 5)
        value = truncate_display("A世界模型", 6)
        self.assertLessEqual(display_width(value), 6)
        self.assertTrue(value.endswith("…"))

    def test_unsupported_cursor_visibility_is_nonfatal(self):
        with mock.patch("category_selector.curses.curs_set", side_effect=__import__("curses").error):
            _set_cursor(False)
            _set_cursor(True)


if __name__ == "__main__":
    unittest.main()
