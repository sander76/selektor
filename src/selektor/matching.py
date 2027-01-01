from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class OpenAction:
    key: str
    action: Callable[[re.Match[str]], str]


@dataclass(frozen=True)
class MatchRule:
    regex: re.Pattern[str]
    yank_action: Callable[[re.Match[str]], str]
    return_action: Callable[[re.Match[str]], str]
    open_actions: dict[str, OpenAction]


@dataclass
class Matched:
    match: re.Match[str]
    rule: MatchRule

    start: int
    """match start idx."""

    end: int
    """match stop idx."""

    selected: bool = False


def find_matches(rules: dict[str, MatchRule], text: str) -> list[Matched]:
    matches = []

    for rule in rules.values():
        for match in rule.regex.finditer(text):
            start, end = match.span()
            if start == end:
                continue
            matches.append(
                Matched(
                    match=match,
                    rule=rule,
                    start=start,
                    end=end,
                )
            )

    return sorted(matches, key=lambda matched: matched.match.start())
