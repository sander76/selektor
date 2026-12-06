from __future__ import annotations

import curses
import os
import re
import sys
from abc import ABC, abstractmethod
from collections.abc import Generator
from dataclasses import dataclass, field
from typing import Literal

from .matching import Matched, MatchRule, find_matches

ORANGE_COLOR = 208
WINDOW_BACKGROUND_COLOR = 16

FOOTER_BG = 10
FOOTER_FG = 20


class ColorDefs:
    def __init__(self) -> None:
        curses.initscr()
        if curses.has_colors():
            curses.start_color()

        self._defs: dict[tuple[int, int], int] = {}
        self._last_pair_nr: int = 2

    def set(self, *, fg: int, bg: int) -> int:
        """Setting a foreground and background color will return a
        corresponding colorpair definition.
        """
        if (fg, bg) not in self._defs:
            self._last_pair_nr += 1

            curses.init_pair(self._last_pair_nr, fg, bg)
            self._defs[(fg, bg)] = self._last_pair_nr

        return curses.color_pair(self._defs[(fg, bg)])


COLORS = ColorDefs()


@dataclass
class State(ABC):
    """State object.

    Defines the state of the tui like relevant keybindings and header info.
    """

    line_collection: LineCollection
    _state_manager: StateManager | None = field(default=None, init=False)

    @property
    def state_manager(self) -> StateManager:
        if self._state_manager is not None:
            return self._state_manager
        raise AttributeError("state manager is None")

    @abstractmethod
    def show_footer(self) -> bool: ...
    @abstractmethod
    def footer(self) -> str: ...

    @abstractmethod
    def watch_key(self, key: int) -> Result | None: ...

    def add_parent(self, parent: StateManager) -> None:
        self._state_manager = parent


@dataclass
class StateManager:
    opening_state: State
    normal_state: State
    regex_state: State
    current_state: State = field(init=False)

    def __post_init__(self):
        self.opening_state.add_parent(self)
        self.normal_state.add_parent(self)
        self.regex_state.add_parent(self)
        self.current_state = self.normal_state

    def set_state(self, state: State) -> None:
        self.current_state = state


@dataclass
class Result:
    value: str | None
    action: Literal["return", "yank"] = "return"


@dataclass
class NormalState(State):
    _show_footer: bool = False

    def footer(self) -> str:
        if self.line_collection.selected_text is not None:
            footer = (
                f"Match {self.line_collection.selected_number}/"
                f"{len(self.line_collection.matches)}: {self.line_collection.selected_text}  "
                "n: next  N: previous  o: open...  y: yank  r: regex  h: toggle footer  Enter: select  q: quit"
            )
        else:
            footer = (
                "No matches found. enter custom regex [r] or press Enter or q to quit."
            )
        return footer

    def watch_key(self, key: int) -> Result | None:
        return_obj = None

        if key in (ord("q"), 27):
            return_obj = Result(None)
        if key in (curses.KEY_ENTER, 10, 13):
            selected_match = self.line_collection.selected_match
            if selected_match is None:
                return_obj = Result(None)
            else:
                return_obj = Result(
                    selected_match.rule.return_action(selected_match.match.group(0))
                )
        if key == ord("y"):
            selected_match = self.line_collection.selected_match
            if selected_match is None:
                return_obj = None
            else:
                return_obj = Result(
                    selected_match.rule.yank_action(selected_match.match.group(0)),
                    action="yank",
                )
        if key == ord("n"):
            self.line_collection.select_next()
        elif key == ord("N"):
            self.line_collection.select_previous()
        elif key == ord("o") and self.line_collection.selected_text is not None:
            self.state_manager.set_state(self.state_manager.opening_state)
        elif key == ord("h"):
            self._show_footer = not self._show_footer
        elif key == ord("r"):
            self.state_manager.set_state(self.state_manager.regex_state)

        return return_obj

    def show_footer(self) -> bool:
        return self._show_footer


@dataclass
class OpeningState(State):
    _show_footer: bool = True

    def footer(self) -> str:
        selected_match = self.line_collection.selected_match
        if selected_match is None or not selected_match.rule.open_actions:
            return "No open actions available  b: exit open mode"

        shortcuts = "  ".join(
            f"{action.key}: {name}"
            for name, action in selected_match.rule.open_actions.items()
        )
        return f"{shortcuts}  b: exit open mode  h: toggle footer"

    def watch_key(self, key: int) -> Result | None:
        return_obj = None
        if key in (ord("b"), 27):
            self.state_manager.set_state(self.state_manager.normal_state)

        selected_match = self.line_collection.selected_match
        if selected_match is None:
            return_obj = None
        else:
            match_text = selected_match.match.group(0)
            for open_action in selected_match.rule.open_actions.values():
                if key == ord(open_action.key):
                    return_obj = Result(open_action.action(match_text))

        if key == ord("h"):
            self._show_footer = not self._show_footer
        return return_obj

    def show_footer(self) -> bool:
        return self._show_footer


@dataclass
class RegexState(State):
    """State for entering a custom regex in the footer.

    The regex is evaluated while typing; on Enter the custom regex
    replaces the configured matches. Esc restores the original matches.
    """

    text: str
    original_matches: list[Matched]
    buffer: str = ""
    _error: str | None = field(default=None, init=False)

    def _compile(self, pattern: str) -> re.Pattern[str] | None:
        regex_result: re.Pattern[str] | None = None
        try:
            regex_result = re.compile(pattern)
            self._error = None
        except re.error as error:
            self._error = str(error)

        return regex_result

    def _rule(self, compiled: re.Pattern[str]) -> MatchRule:
        return MatchRule(
            regex=compiled,
            yank_action=lambda match: match,
            return_action=lambda match: match,
            open_actions={},
        )

    def _apply(self, regex_str: str) -> None:
        regex_result = self._compile(regex_str)
        if regex_result is not None:
            self.line_collection.update_matches(
                find_matches({"custom regex": self._rule(regex_result)}, self.text)
            )

    def footer(self) -> str:
        footer = f"regex: {self.buffer}  Enter: apply  Esc: cancel"
        if self._error is not None:
            footer = f"regex: {self.buffer}  invalid: {self._error}"
        return footer

    def watch_key(self, key: int) -> Result | None:
        if key == 27:  # esc key
            self._cancel()
            return None

        if key in (curses.KEY_ENTER, 10, 13):
            if not self.buffer:
                return self._cancel()
            self._apply(self.buffer)
            self.buffer = ""
            self.state_manager.set_state(self.state_manager.normal_state)
            return None
        if key in (curses.KEY_BACKSPACE, 127, 8):
            self.buffer = self.buffer[:-1]
            if self.buffer:
                self._apply(self.buffer)
            else:
                self.line_collection.update_matches(self.original_matches)
            return None

        if 32 <= key <= 126:
            self.buffer += chr(key)
            self._apply(self.buffer)
            return None

        return None

    def show_footer(self) -> bool:
        return True

    def _cancel(self) -> None:
        self.buffer = ""
        self.line_collection.update_matches(self.original_matches)
        self.state_manager.set_state(self.state_manager.normal_state)


def ensure_color_terminal() -> None:
    term = os.environ.get("TERM", "").lower()
    if not term or term == "dumb":
        os.environ["TERM"] = "xterm-256color"


@dataclass
class CharRenderer:
    """Renders a single character."""

    char: str
    matches: list[Matched] = field(default_factory=list, init=False)

    def render(self) -> int:
        color_pair = curses.A_NORMAL
        if self.matches:
            color_pair = COLORS.set(fg=ORANGE_COLOR, bg=WINDOW_BACKGROUND_COLOR)
        if any(match.selected for match in self.matches):
            color_pair = (
                COLORS.set(fg=ORANGE_COLOR, bg=WINDOW_BACKGROUND_COLOR)
                | curses.A_UNDERLINE
            )

        return color_pair


class LineCollection:
    _selected_index: int | None

    def __init__(self, text: str, matches: list[Matched]) -> None:
        self.chars = {idx: CharRenderer(char=char) for idx, char in enumerate(text)}
        for match in matches:
            for idx in range(match.start, match.end):
                self.chars[idx].matches.append(match)

        self.matches = matches
        if self.matches:
            # select the last item by default at startup.
            self._selected_index = len(self.matches) - 1
            self.matches[self._selected_index].selected = True
        else:
            self._selected_index = None

    def update_matches(self, matches: list[Matched]) -> None:
        """Replace the current matches and re-select the last one."""
        for char in self.chars.values():
            char.matches.clear()
        for match in matches:
            for idx in range(match.start, match.end):
                self.chars[idx].matches.append(match)

        if self._selected_index is not None and self.matches:
            self.matches[self._selected_index].selected = False
        self.matches = matches
        if self.matches:
            self._selected_index = len(self.matches) - 1
            self.matches[self._selected_index].selected = True
        else:
            self._selected_index = None

    def _get_xy(self, screen_width) -> Generator[tuple[int, int, CharRenderer]]:
        row: int = 0
        col: int = 0
        for char in self.chars.values():
            if char.char == "\n":
                row += 1
                col = 0
                continue
            if col == screen_width:
                row += 1
                col = 0
            yield row, col, char
            col += 1

    def render(self, screen: curses.window, screen_height: int, screen_width: int):
        screen.clear()
        all_chars = (*self._get_xy(screen_width),)
        if not all_chars:
            return
        # Row indices start at zero, so the final index is one less than the row count.
        content_height = all_chars[-1][0] + 1

        # we always draw the content from the bottom to the top.
        # if the content height  < screen_height, the top rows are empty
        # if content height > screen_height, the first rows are cut off.
        screen_y = 0
        content_y = 0
        if content_height > screen_height:
            content_y = content_height - screen_height
        if content_height < screen_height:
            screen_y = screen_height - content_height

        for xychar in all_chars:
            y, x, char_renderer = xychar
            if y < content_y:
                continue
            screen.addstr(
                y - content_y + screen_y,
                x,
                char_renderer.char,
                char_renderer.render(),
            )

    @property
    def selected_number(self) -> int:
        if self._selected_index is None:
            return 0
        return self._selected_index + 1

    @property
    def selected_text(self) -> str | None:
        selected_match = self.selected_match
        if selected_match is None:
            return None
        return selected_match.match.group(0)

    @property
    def selected_match(self) -> Matched | None:
        if self._selected_index is None:
            return None
        return self.matches[self._selected_index]

    def select_next(self) -> None:
        self._select_by(1)

    def select_previous(self) -> None:
        self._select_by(-1)

    def _select_by(self, offset: int) -> None:
        if self._selected_index is None:
            return
        self.matches[self._selected_index].selected = False

        # round trip selection. once outer limit index is selected, it all starts over.
        self._selected_index = (self._selected_index + offset) % len(self.matches)
        self.matches[self._selected_index].selected = True


def browse_on_terminal(line_collection: LineCollection, text: str) -> Result:
    ensure_color_terminal()
    state_manager = StateManager(
        opening_state=OpeningState(line_collection=line_collection),
        normal_state=NormalState(line_collection=line_collection),
        regex_state=RegexState(
            line_collection=line_collection,
            text=text,
            original_matches=list(line_collection.matches),
        ),
    )

    def draw(screen: curses.window) -> None:
        rows, columns = screen.getmaxyx()
        usable_columns = max(columns - 1, 0)

        line_collection.render(screen, screen_width=usable_columns, screen_height=rows)

        if state_manager.current_state.show_footer():
            footer = state_manager.current_state.footer()
            # Write the footer over the bottom line in the screen.
            screen.addnstr(
                rows - 1,
                0,
                footer,
                usable_columns,
                COLORS.set(fg=FOOTER_FG, bg=FOOTER_BG),
            )
        screen.refresh()

    def run(screen: curses.window) -> Result:
        screen.keypad(True)

        while True:
            draw(screen)
            key = screen.getch()

            result = state_manager.current_state.watch_key(key)
            if isinstance(result, Result):
                return result

    return curses.wrapper(run)


def browse(text: str, rules: dict[str, MatchRule]) -> Result:
    matches = find_matches(rules, text)
    line_collection = LineCollection(text, matches)

    if sys.stdin.isatty() and sys.stdout.isatty():
        return browse_on_terminal(line_collection, text)

    try:
        terminal_fd = os.open("/dev/tty", os.O_RDWR)
    except OSError as error:
        raise RuntimeError("interactive selection requires a terminal") from error

    saved_stdin = os.dup(0)
    saved_stdout = os.dup(1)
    try:
        os.dup2(terminal_fd, 0)
        os.dup2(terminal_fd, 1)
        return browse_on_terminal(line_collection, text)
    finally:
        os.dup2(saved_stdin, 0)
        os.dup2(saved_stdout, 1)
        os.close(saved_stdin)
        os.close(saved_stdout)
        os.close(terminal_fd)
