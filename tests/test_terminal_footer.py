from __future__ import annotations

import re

import pytest

from selektor.matching import MatchRule, find_matches
from selektor.terminal import LineCollection, Result, browse_on_terminal


def test_footer_toggles_as_overlay_without_reserving_content_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Screen:
        def __init__(self) -> None:
            self.rendered: list[tuple[int, str]] = []
            self.footers: list[tuple[int, str]] = []
            self.keys = iter([ord("h"), ord("h"), 10])

        def getmaxyx(self) -> tuple[int, int]:
            return 4, 20

        def clear(self) -> None:
            pass

        def addstr(self, row: int, column: int, text: str, attribute: int) -> None:
            self.rendered.append((row, text))

        def addnstr(
            self, row: int, column: int, text: str, width: int, attribute: int
        ) -> None:
            self.footers.append((row, text))

        def refresh(self) -> None:
            pass

        def keypad(self, enabled: bool) -> None:
            pass

        def getch(self) -> int:
            return next(self.keys)

    text = "d\n"
    rules = {
        "letter": MatchRule(
            regex=re.compile("d"),
            yank_action=lambda match: match,
            return_action=lambda match: match,
            open_actions={},
        )
    }
    collection = LineCollection(text, find_matches(rules, text))
    screen = Screen()
    monkeypatch.setattr("selektor.terminal.curses.wrapper", lambda run: run(screen))
    monkeypatch.setattr("selektor.terminal.ensure_color_terminal", lambda: None)
    monkeypatch.setattr("selektor.terminal.COLORS.set", lambda **kwargs: 0)

    assert browse_on_terminal(collection) == Result("d")
    assert screen.footers == [
        (
            3,
            (
                "Match 1/1: d  n: next  N: previous  o: open...  "
                "y: yank  Enter: select  q: quit"
            ),
        )
    ]
    assert (3, "d") in screen.rendered


def test_y_shortcut_returns_yank_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Screen:
        def getmaxyx(self) -> tuple[int, int]:
            return 4, 20

        def clear(self) -> None:
            pass

        def addstr(self, row: int, column: int, text: str, attribute: int) -> None:
            pass

        def addnstr(
            self, row: int, column: int, text: str, width: int, attribute: int
        ) -> None:
            pass

        def refresh(self) -> None:
            pass

        def keypad(self, enabled: bool) -> None:
            pass

        def getch(self) -> int:
            return ord("y")

    text = "d\n"
    rules = {
        "letter": MatchRule(
            regex=re.compile("d"),
            yank_action=lambda match: f"yanked:{match}",
            return_action=lambda match: match,
            open_actions={},
        )
    }
    collection = LineCollection(text, find_matches(rules, text))
    monkeypatch.setattr("selektor.terminal.curses.wrapper", lambda run: run(Screen()))
    monkeypatch.setattr("selektor.terminal.ensure_color_terminal", lambda: None)
    monkeypatch.setattr("selektor.terminal.COLORS.set", lambda **kwargs: 0)

    assert browse_on_terminal(collection) == Result("yanked:d", action="yank")
