#!/usr/bin/env python3
from __future__ import annotations

"""Small dependency-free curses selector for live paper taxonomy leaves."""

import curses
import sys
import unicodedata
from typing import Any


class CategorySelectionCancelled(RuntimeError):
    pass


def display_width(value: str) -> int:
    return sum(2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1 for char in value)


def truncate_display(value: str, width: int) -> str:
    if width <= 0:
        return ""
    out: list[str] = []
    used = 0
    for char in value:
        char_width = 2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1
        if used + char_width > width:
            break
        out.append(char)
        used += char_width
    if len(out) < len(value) and width >= 2:
        while out and display_width("".join(out)) > width - 1:
            out.pop()
        out.append("…")
    return "".join(out)


def order_categories(categories: list[str], candidates: list[dict[str, Any]]) -> list[str]:
    candidate_order = {
        str(candidate.get("category")): index
        for index, candidate in enumerate(candidates)
        if candidate.get("category")
    }
    return sorted(
        dict.fromkeys(categories),
        key=lambda category: (candidate_order.get(category, 10_000), category.casefold()),
    )


def filter_categories(categories: list[str], query: str) -> list[str]:
    needle = query.strip().casefold()
    if not needle:
        return list(categories)
    terms = [term for term in needle.split() if term]
    return [category for category in categories if all(term in category.casefold() for term in terms)]


def _safe_add(stdscr: Any, row: int, col: int, value: str, width: int, attr: int = 0) -> None:
    if row < 0 or col < 0 or width <= 0:
        return
    try:
        stdscr.addstr(row, col, truncate_display(value, width), attr)
    except curses.error:
        pass


def _set_cursor(visible: bool) -> None:
    try:
        curses.curs_set(1 if visible else 0)
    except curses.error:
        pass


def _selector(
    stdscr: Any,
    title: str,
    categories: list[str],
    candidates: list[dict[str, Any]],
    status: str,
    rationale: str,
) -> str:
    _set_cursor(False)
    stdscr.keypad(True)
    try:
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_BLACK, curses.COLOR_CYAN)
        highlight = curses.color_pair(1)
    except curses.error:
        highlight = curses.A_REVERSE

    ordered = order_categories(categories, candidates)
    candidate_map = {str(item.get("category")): item for item in candidates}
    query = ""
    searching = False
    index = 0
    offset = 0

    while True:
        stdscr.erase()
        height, width = stdscr.getmaxyx()
        if height < 10 or width < 44:
            _safe_add(stdscr, 0, 0, "Terminal too small; resize to at least 44x10.", max(1, width - 1), curses.A_BOLD)
            stdscr.refresh()
            key = stdscr.get_wch()
            if key in ("q", "Q", "\x1b"):
                raise CategorySelectionCancelled("category selection cancelled")
            continue

        filtered = filter_categories(ordered, query)
        if filtered:
            index = min(index, len(filtered) - 1)
        else:
            index = 0
        list_top = 5
        list_height = max(1, height - 9)
        if index < offset:
            offset = index
        elif index >= offset + list_height:
            offset = index - list_height + 1
        offset = max(0, min(offset, max(0, len(filtered) - list_height)))

        _safe_add(stdscr, 0, 0, "Paper category selector", width - 1, curses.A_BOLD)
        _safe_add(stdscr, 1, 0, f"Paper: {title}", width - 1)
        _safe_add(stdscr, 2, 0, f"Automatic result: {status} — {rationale}", width - 1)
        cursor = "_" if searching else ""
        _safe_add(stdscr, 3, 0, f"Search: {query}{cursor}", width - 1, curses.A_BOLD if searching else 0)
        _safe_add(stdscr, 4, 0, f"Categories: {len(filtered)}/{len(ordered)}", width - 1)

        for row_index, category in enumerate(filtered[offset:offset + list_height], start=list_top):
            absolute = offset + row_index - list_top
            candidate = candidate_map.get(category)
            prefix = "★" if candidate else " "
            score = f"{int(candidate.get('score', 0)):>3}" if candidate else "  -"
            line = f"{prefix} {score}  {category}"
            attr = highlight if absolute == index else 0
            _safe_add(stdscr, row_index, 0, line, width - 1, attr)

        selected = filtered[index] if filtered else ""
        selected_candidate = candidate_map.get(selected, {})
        evidence = ", ".join(str(hit) for hit in selected_candidate.get("hits", [])[:4])
        if not evidence:
            evidence = "manual selection / no local evidence"
        _safe_add(stdscr, height - 3, 0, f"Selected: {selected or '--'}", width - 1, curses.A_BOLD)
        _safe_add(stdscr, height - 2, 0, f"Evidence: {evidence}", width - 1)
        help_text = "↑↓/PgUp/PgDn move  / search  Enter select  q/Esc cancel"
        if searching:
            help_text = "Type to filter  Backspace delete  Enter finish search  Esc clear"
        _safe_add(stdscr, height - 1, 0, help_text, width - 1)
        stdscr.refresh()

        key = stdscr.get_wch()
        if searching:
            if key in ("\n", "\r", curses.KEY_ENTER):
                searching = False
                _set_cursor(False)
            elif key == "\x1b":
                query = ""
                searching = False
                index = offset = 0
                _set_cursor(False)
            elif key in (curses.KEY_BACKSPACE, "\b", "\x7f"):
                query = query[:-1]
                index = offset = 0
            elif isinstance(key, str) and key.isprintable():
                query += key
                index = offset = 0
            continue

        if key in ("q", "Q", "\x1b"):
            raise CategorySelectionCancelled("category selection cancelled")
        if key == "/":
            searching = True
            _set_cursor(True)
        elif key == curses.KEY_UP and filtered:
            index = max(0, index - 1)
        elif key == curses.KEY_DOWN and filtered:
            index = min(len(filtered) - 1, index + 1)
        elif key == curses.KEY_PPAGE and filtered:
            index = max(0, index - list_height)
        elif key == curses.KEY_NPAGE and filtered:
            index = min(len(filtered) - 1, index + list_height)
        elif key == curses.KEY_HOME and filtered:
            index = 0
        elif key == curses.KEY_END and filtered:
            index = len(filtered) - 1
        elif key in ("\n", "\r", curses.KEY_ENTER) and filtered:
            return filtered[index]


def select_category(
    *,
    title: str,
    categories: list[str],
    candidates: list[dict[str, Any]],
    status: str,
    rationale: str,
) -> str:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise RuntimeError("category selector requires an interactive TTY")
    return curses.wrapper(_selector, title, categories, candidates, status, rationale)
