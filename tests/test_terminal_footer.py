from __future__ import annotations

import curses
import re

import pytest

from selektor.matching import MatchRule, find_matches
from selektor.terminal import LineCollection, Result, browse_on_terminal


def make_collection(text: str, pattern: str) -> LineCollection:
    rules = {
        "letter": MatchRule(
            regex=re.compile(pattern),
            yank_action=lambda match: match.group(0),
            return_action=lambda match: match.group(0),
            open_actions={},
        )
    }
    return LineCollection(text, find_matches(rules, text))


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
    collection = make_collection(text, "d")
    screen = Screen()
    monkeypatch.setattr("selektor.terminal.curses.wrapper", lambda run: run(screen))
    monkeypatch.setattr("selektor.terminal.ensure_color_terminal", lambda: None)
    monkeypatch.setattr("selektor.terminal.COLORS.set", lambda **kwargs: 0)

    assert browse_on_terminal(collection, text) == Result("d")
    # Footer is shown by default; each 'h' toggles it, so it is rendered
    # on the first and third iterations and hidden in between.
    assert screen.footers == [
        (
            3,
            (
                "Match 1/1: d  n: next  N: previous  o: open...  y: yank  "
                "r: regex  h: toggle footer  Enter: select  q: quit"
            ),
        ),
        (
            3,
            (
                "Match 1/1: d  n: next  N: previous  o: open...  y: yank  "
                "r: regex  h: toggle footer  Enter: select  q: quit"
            ),
        ),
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
            yank_action=lambda match: f"yanked:{match.group(0)}",
            return_action=lambda match: match.group(0),
            open_actions={},
        )
    }
    collection = LineCollection(text, find_matches(rules, text))
    monkeypatch.setattr("selektor.terminal.curses.wrapper", lambda run: run(Screen()))
    monkeypatch.setattr("selektor.terminal.ensure_color_terminal", lambda: None)
    monkeypatch.setattr("selektor.terminal.COLORS.set", lambda **kwargs: 0)

    assert browse_on_terminal(collection, text) == Result("yanked:d", action="yank")


class KeyScreen:
    """Fake curses screen replaying a fixed list of keys and recording footers."""

    def __init__(self, keys: list[int]) -> None:
        self.keys = iter(keys)
        self.footers: list[str] = []
        self.rendered: list[tuple[str, int]] = []

    def getmaxyx(self) -> tuple[int, int]:
        return 4, 20

    def clear(self) -> None:
        pass

    def addstr(self, row: int, column: int, text: str, attribute: int) -> None:
        self.rendered.append((text, attribute))

    def addnstr(
        self, row: int, column: int, text: str, width: int, attribute: int
    ) -> None:
        self.footers.append(text)

    def refresh(self) -> None:
        pass

    def keypad(self, enabled: bool) -> None:
        pass

    def getch(self) -> int:
        return next(self.keys)


def run_screen(
    monkeypatch: pytest.MonkeyPatch,
    collection: LineCollection,
    text: str,
    keys: list[int],
) -> tuple[Result, KeyScreen]:
    screen = KeyScreen(keys)
    monkeypatch.setattr("selektor.terminal.curses.wrapper", lambda run: run(screen))
    monkeypatch.setattr("selektor.terminal.ensure_color_terminal", lambda: None)
    monkeypatch.setattr("selektor.terminal.COLORS.set", lambda **kwargs: 1)
    return browse_on_terminal(collection, text), screen


def test_regex_entry_applies_custom_regex(monkeypatch: pytest.MonkeyPatch) -> None:
    # 'r' enters regex mode, 'a' is typed and evaluated live, Enter
    # applies, and the final Enter selects the match.
    result, screen = run_screen(
        monkeypatch,
        make_collection("a\n", "x"),
        "a\n",
        [ord("r"), ord("a"), 13, 10],
    )

    assert result == Result("a")
    assert screen.footers == [
        "No matches found. enter custom regex [r] or press Enter or q to quit.",
        "regex:   Enter: apply  Esc: cancel",
        "regex: a  Enter: apply  Esc: cancel",
        (
            "Match 1/1: a  n: next  N: previous  o: open...  y: yank  r: regex  "
            "h: toggle footer  Enter: select  q: quit"
        ),
    ]


def test_regex_entry_invalid_regex_shows_error_and_enter_exits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, screen = run_screen(
        monkeypatch,
        make_collection("d\n", "d"),
        "d\n",
        [ord("r"), ord("("), 13, 27, ord("q")],
    )

    assert result == Result(None)
    assert "invalid:" in screen.footers[2]
    # Enter on an invalid regex exits regex mode; the invalid regex is not
    # applied, so the original matches remain.
    assert screen.footers[3] == (
        "Match 1/1: d  n: next  N: previous  o: open...  y: yank  "
        "r: regex  h: toggle footer  Enter: select  q: quit"
    )


def test_regex_entry_backspace_edits_buffer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result, screen = run_screen(
        monkeypatch,
        make_collection("a\n", "x"),
        "a\n",
        [ord("r"), ord("a"), ord("b"), 127, 13, 10],
    )

    assert result == Result("a")
    assert screen.footers[3] == "regex: ab  Enter: apply  Esc: cancel"
    assert screen.footers[4] == "regex: a  Enter: apply  Esc: cancel"


def test_regex_entry_live_updates_matches_while_typing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Config regex matches nothing; typing 'a' live-highlights the content,
    # then Esc restores the (empty) original matches.
    result, screen = run_screen(
        monkeypatch,
        make_collection("a\n", "x"),
        "a\n",
        [ord("r"), ord("a"), 27, 10],
    )

    assert result == Result(None)
    assert screen.footers[1] == "regex:   Enter: apply  Esc: cancel"
    assert screen.footers[2] == "regex: a  Enter: apply  Esc: cancel"
    # While typing, the live regex highlighted the 'a' on screen.
    assert ("a", curses.A_UNDERLINE | 1) in screen.rendered
    # After Esc the typed regex is discarded, so no matches remain.
    assert screen.footers[3] == (
        "No matches found. enter custom regex [r] or press Enter or q to quit."
    )
