import curses
import fcntl
import os
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

from selektor.app import copy_to_clipboard, run
from selektor.matching import MatchRule, OpenAction, find_matches
from selektor.terminal import (
    ORANGE_COLOR,
    LineCollection,
    NormalState,
    OpeningState,
    RegexState,
    Result,
    StateManager,
    browse_on_terminal,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_FILE = Path(__file__).with_name("test_input.txt")
HAS_TERMINAL = os.name == "posix" and Path("/dev/tty").exists()
CONFIG_FILE = Path(__file__).with_name("cli_config.py")


def make_rules(*patterns: str) -> dict[str, MatchRule]:
    return {
        str(index): MatchRule(
            regex=re.compile(pattern),
            yank_action=lambda match: match.group(0),
            return_action=lambda match: match.group(0),
            open_actions={},
        )
        for index, pattern in enumerate(patterns)
    }


def test_matches_multiple_regexes_in_input_order() -> None:
    matches = find_matches(make_rules(r"c.t", r"b.."), "bar cat bat")

    assert [match.match.group(0) for match in matches] == ["bar", "cat", "bat"]


def test_ignores_zero_width_matches() -> None:
    matches = find_matches(make_rules(r"(?=a)", "a"), "a")

    assert [match.match.group(0) for match in matches] == ["a"]


def test_enter_uses_selected_match_return_action() -> None:
    rules = {
        "python": MatchRule(
            regex=re.compile("(foo)"),
            yank_action=lambda match: match.group(0),
            return_action=lambda match: f"return:{match.group(1)}",
            open_actions={},
        )
    }
    collection = LineCollection("foo", find_matches(rules, "foo"))

    result = NormalState(line_collection=collection).watch_key(10)

    assert result is not None
    assert result.value == "return:foo"
    assert result.action == "return"


def test_y_uses_selected_match_yank_action() -> None:
    rules = {
        "python": MatchRule(
            regex=re.compile("(foo)"),
            yank_action=lambda match: f"yank:{match.group(1)}",
            return_action=lambda match: f"return:{match.group(1)}",
            open_actions={},
        )
    }
    collection = LineCollection("foo", find_matches(rules, "foo"))

    result = NormalState(line_collection=collection).watch_key(ord("y"))

    assert result == Result("yank:foo", action="yank")


def test_y_without_matches_does_not_exit() -> None:
    collection = LineCollection("no match", [])

    assert NormalState(line_collection=collection).watch_key(ord("y")) is None


def test_line_collection_tracks_matches_and_selection() -> None:
    text = "foo bar\nfoo"
    matches = find_matches(make_rules("foo", "bar"), text)
    collection = LineCollection(text, matches)
    first, second, third = collection.matches

    # every char knows which matches cover it; the newline is not covered.
    assert collection.chars[0].matches == [first]
    assert collection.chars[4].matches == [second]
    assert collection.chars[8].matches == [third]
    assert collection.chars[7].matches == []
    assert third.selected

    collection.select_next()
    assert first.selected
    assert not third.selected

    collection.select_previous()
    assert third.selected
    assert not first.selected

    collection.select_previous()
    assert second.selected
    assert collection.selected_number == 2
    assert collection.selected_text == "bar"


@pytest.mark.parametrize("key", [ord("b"), 27])
def test_opening_state_returns_to_normal_state(key: int) -> None:
    collection = LineCollection("foo", find_matches(make_rules("foo"), "foo"))
    normal_state = NormalState(line_collection=collection)
    opening_state = OpeningState(line_collection=collection)
    regex_state = RegexState(
        line_collection=collection, text="foo", original_matches=collection.matches
    )
    state_manager = StateManager(
        opening_state=opening_state,
        normal_state=normal_state,
        regex_state=regex_state,
    )
    state_manager.set_state(opening_state)

    opening_state.watch_key(key)

    assert state_manager.current_state is normal_state


def test_opening_state_displays_and_runs_configured_actions() -> None:
    rules = {
        "python": MatchRule(
            regex=re.compile("(foo)"),
            yank_action=lambda match: match.group(0),
            return_action=lambda match: match.group(0),
            open_actions={
                "vim": OpenAction(
                    key="v", action=lambda match: f"vim {match.group(1)}"
                ),
                "pycharm": OpenAction(
                    key="p", action=lambda match: f"pycharm {match.group(1)}"
                ),
            },
        )
    }
    collection = LineCollection("foo", find_matches(rules, "foo"))
    opening_state = OpeningState(line_collection=collection)

    assert (
        opening_state.footer()
        == "v: vim  p: pycharm  b: exit open mode  h: toggle footer"
    )
    vim_result = opening_state.watch_key(ord("v"))
    pycharm_result = opening_state.watch_key(ord("p"))

    assert vim_result is not None
    assert vim_result.value == "vim foo"
    assert pycharm_result is not None
    assert pycharm_result.value == "pycharm foo"


def test_opening_state_reports_when_no_actions_are_configured() -> None:
    rules = make_rules("foo")
    collection = LineCollection("foo", find_matches(rules, "foo"))
    opening_state = OpeningState(line_collection=collection)

    assert opening_state.footer() == "No open actions available  b: exit open mode"


def test_initial_terminal_view_selects_last_match_and_shows_bottom(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Screen:
        def __init__(self) -> None:
            self.rendered: list[tuple[int, str]] = []

        def getmaxyx(self) -> tuple[int, int]:
            return 4, 40

        def clear(self) -> None:
            pass

        def addstr(self, row: int, column: int, text: str, attribute: int) -> None:
            self.rendered.append((row, text))

        def addnstr(
            self, row: int, column: int, text: str, width: int, attribute: int
        ) -> None:
            pass

        def refresh(self) -> None:
            pass

        def keypad(self, enabled: bool) -> None:
            pass

        def getch(self) -> int:
            return 10

    text = "line 0\nline 1\nline 2\nline 3\nlast match"
    collection = LineCollection(
        text, find_matches(make_rules("line 0", "last match"), text)
    )
    screen = Screen()
    monkeypatch.setattr("selektor.terminal.curses.wrapper", lambda run: run(screen))
    monkeypatch.setattr("selektor.terminal.ensure_color_terminal", lambda: None)
    monkeypatch.setattr("selektor.terminal.COLORS.set", lambda **kwargs: 0)

    assert browse_on_terminal(collection, text) == Result("last match")
    # content taller than the screen is bottom-anchored: the first drawn row
    # is "line 1" and the last match sits on the bottom row.
    rows: dict[int, str] = {}
    for row, char in screen.rendered:
        rows[row] = rows.get(row, "") + char
    assert rows == {
        0: "line 1",
        1: "line 2",
        2: "line 3",
        3: "last match",
    }


def test_line_render_uses_selected_match_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    text = "foo bar"
    collection = LineCollection(text, find_matches(make_rules("foo", "bar"), text))
    screen = Mock()
    monkeypatch.setattr("selektor.terminal.COLORS.set", lambda *, fg, bg: fg)

    collection.render(screen, screen_height=1, screen_width=len(text))

    rendered = [(call.args[2], call.args[3]) for call in screen.addstr.call_args_list]
    assert rendered == [
        ("f", ORANGE_COLOR),
        ("o", ORANGE_COLOR),
        ("o", ORANGE_COLOR),
        (" ", curses.A_NORMAL),
        ("b", ORANGE_COLOR | curses.A_UNDERLINE),
        ("a", ORANGE_COLOR | curses.A_UNDERLINE),
        ("r", ORANGE_COLOR | curses.A_UNDERLINE),
    ]


def test_dash_argument_reads_stdin_even_when_stdin_is_a_terminal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stdin = Mock()
    stdin.isatty.return_value = True
    stdin.read.return_value = "a match"
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(
        "selektor.app.browse",
        lambda text, rules: Result("match"),
    )

    assert run(["-", str(CONFIG_FILE)]) == 0
    assert capsys.readouterr().out == "match\n"


def test_yank_copies_result_without_writing_stdout(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    copied: list[str] = []
    monkeypatch.setattr(
        "selektor.app.browse",
        lambda text, rules: Result("copied value", action="yank"),
    )
    monkeypatch.setattr("selektor.app.copy_to_clipboard", copied.append)

    assert run([str(INPUT_FILE), str(CONFIG_FILE)]) == 0
    assert copied == ["copied value"]
    assert capsys.readouterr().out == ""


def test_copy_to_clipboard_uses_available_linux_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_command = Mock()
    monkeypatch.setattr("selektor.app.sys.platform", "linux")
    monkeypatch.setattr(
        "selektor.app.shutil.which",
        lambda name: "/usr/bin/xclip" if name == "xclip" else None,
    )
    monkeypatch.setattr("selektor.app.subprocess.run", run_command)

    copy_to_clipboard("copied value")

    run_command.assert_called_once_with(
        ("xclip", "-selection", "clipboard"),
        input="copied value",
        text=True,
        check=True,
    )


def test_copy_to_clipboard_does_not_try_another_command_after_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_command = Mock(
        side_effect=subprocess.CalledProcessError(
            1, ("wl-copy",), stderr="clipboard unavailable"
        )
    )
    which = Mock(side_effect=lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr("selektor.app.sys.platform", "linux")
    monkeypatch.setattr("selektor.app.shutil.which", which)
    monkeypatch.setattr("selektor.app.subprocess.run", run_command)

    with pytest.raises(RuntimeError, match="wl-copy: clipboard unavailable"):
        copy_to_clipboard("copied value")

    run_command.assert_called_once_with(
        ("wl-copy",),
        input="copied value",
        text=True,
        check=True,
    )
    which.assert_called_once_with("wl-copy")


def test_copy_to_clipboard_uses_pbcopy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_command = Mock()
    monkeypatch.setattr("selektor.app.sys.platform", "darwin")
    monkeypatch.setattr("selektor.app.shutil.which", lambda name: "/usr/bin/pbcopy")
    monkeypatch.setattr("selektor.app.subprocess.run", run_command)

    copy_to_clipboard("copied value")

    run_command.assert_called_once_with(
        ("pbcopy",),
        input="copied value",
        text=True,
        check=True,
    )


def test_copy_to_clipboard_reports_missing_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("selektor.app.sys.platform", "darwin")
    monkeypatch.setattr("selektor.app.shutil.which", lambda name: None)

    with pytest.raises(RuntimeError, match="requires pbcopy"):
        copy_to_clipboard("copied value")


def test_yank_reports_clipboard_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_to_copy(value: str) -> None:
        raise RuntimeError("clipboard failed")

    monkeypatch.setattr(
        "selektor.app.browse",
        lambda text, rules: Result("copied value", action="yank"),
    )
    monkeypatch.setattr("selektor.app.copy_to_clipboard", fail_to_copy)

    with pytest.raises(SystemExit) as error:
        run([str(INPUT_FILE), str(CONFIG_FILE)])

    assert error.value.code == "clipboard failed"


@pytest.mark.parametrize("argv", [[], ["-"]])
def test_source_and_config_arguments_are_required(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        run(argv)

    assert error.value.code == 2


@pytest.mark.skipif(not HAS_TERMINAL, reason="requires a Unix terminal")
@pytest.mark.parametrize("input_mode", ["stdin-marker", "file-argument"])
@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        (b"\r", b"another_file.py\n"),
        (b"ov", b"vim another_file.py\n"),
    ],
    ids=["select", "open-in-vim"],
)
def test_selects_match_and_writes_only_to_stdout(
    input_mode: str, keys: bytes, expected: bytes
) -> None:
    source = INPUT_FILE.read_bytes()
    stdout_read, stdout_write = os.pipe()
    pid, terminal_fd = pty.fork()

    if pid == 0:
        os.close(stdout_read)
        os.dup2(stdout_write, 1)
        os.close(stdout_write)
        if input_mode == "stdin-marker":
            input_read, input_write = os.pipe()
            os.write(input_write, source)
            os.close(input_write)
            os.dup2(input_read, 0)
            os.close(input_read)

        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            [str(PROJECT_ROOT / "src"), env.get("PYTHONPATH", "")]
        )
        env["TERM"] = "xterm-256color"
        if input_mode == "stdin-marker":
            arguments = ["-", str(CONFIG_FILE)]
        else:
            arguments = [str(INPUT_FILE), str(CONFIG_FILE)]
        os.execve(sys.executable, [sys.executable, "-m", "selektor", *arguments], env)

    os.close(stdout_write)
    fcntl.ioctl(terminal_fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))
    # The footer (and its "Match 2/2" marker) is shown by default, so the
    # test can wait for the marker below without toggling anything.
    terminal_output = bytearray()
    selected_output = bytearray()
    sent_shortcut = False
    status = None
    deadline = time.monotonic() + 10

    try:
        while time.monotonic() < deadline:
            ready, _, _ = select.select([terminal_fd, stdout_read], [], [], 0.05)
            if terminal_fd in ready:
                try:
                    terminal_output.extend(os.read(terminal_fd, 8192))
                except OSError:
                    pass
            if stdout_read in ready:
                chunk = os.read(stdout_read, 4096)
                if chunk:
                    selected_output.extend(chunk)

            if not sent_shortcut and b"Match 2/2" in terminal_output:
                os.write(terminal_fd, keys)
                sent_shortcut = True

            waited, result = os.waitpid(pid, os.WNOHANG)
            if waited:
                status = os.waitstatus_to_exitcode(result)
                break

        if status is None:
            pytest.fail(
                "selektor did not exit after selecting a match; "
                f"terminal output: {bytes(terminal_output[-500:])!r}; "
                f"stdout: {bytes(selected_output)!r}"
            )

        while True:
            try:
                chunk = os.read(stdout_read, 4096)
            except BlockingIOError:
                break
            if not chunk:
                break
            selected_output.extend(chunk)

        assert status == 0
        assert sent_shortcut
        assert selected_output == expected
    finally:
        if status is None:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(pid, 0)
        os.close(terminal_fd)
        os.close(stdout_read)
