from __future__ import annotations

import argparse
import re
import runpy
import sys
from pathlib import Path

from .matching import MatchRule
from .terminal import browse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Browse configured matches in a file or stdin. Provide a file or "
            "'-' followed by a config.py file."
        )
    )
    parser.add_argument(
        "source",
        metavar="FILE",
        help="file to read, or '-' to read from stdin",
    )
    parser.add_argument(
        "config",
        metavar="CONFIG",
        help="Python config file defining a 'match' dictionary",
    )
    return parser


def load_match_rules(
    config_path: Path, parser: argparse.ArgumentParser
) -> dict[str, MatchRule]:
    try:
        config = runpy.run_path(str(config_path))
    except (OSError, SyntaxError) as error:
        parser.error(f"cannot load config {config_path}: {error}")

    match_config = config.get("match")
    if not isinstance(match_config, dict):
        parser.error(f"config {config_path} must define a 'match' dictionary")

    rules = {}
    for name, options in match_config.items():
        if not isinstance(name, str) or not isinstance(options, dict):
            parser.error(
                "each match entry must have a string name and dictionary value"
            )

        regex = options.get("regex")
        yank_action = options.get("yank_action")
        return_action = options.get("return_action")
        if not isinstance(regex, str):
            parser.error(f"match {name!r} must define a string 'regex'")
        if not callable(yank_action) or not callable(return_action):
            parser.error(
                f"match {name!r} must define callable 'yank_action' and 'return_action'"
            )
        try:
            compiled_regex = re.compile(regex)
        except re.error as error:
            parser.error(f"invalid regex for match {name!r}: {error}")

        rules[name] = MatchRule(
            regex=compiled_regex,
            yank_action=yank_action,
            return_action=return_action,
        )

    return rules


def run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.source == "-":
        try:
            text = sys.stdin.read()
        except UnicodeError as error:
            parser.error(f"cannot decode stdin as UTF-8: {error}")
    else:
        file = Path(args.source)
        try:
            text = file.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            parser.error(f"cannot read {file}: {error}")

    rules = load_match_rules(Path(args.config), parser)

    try:
        selected_text = browse(text, rules)
    except RuntimeError as error:
        parser.error(str(error))

    if selected_text is None:
        return 1

    print(selected_text)
    return 0
