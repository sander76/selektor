match = {
    "python": {
        "regex": r"[\w./-]+\.py",
        "yank_action": lambda match: match.group(0),
        "return_action": lambda match: match.group(0),
        "open_actions": {
            "vim": {"key": "v", "action": lambda match: f"vim {match.group(0)}"},
            "pycharm": {
                "key": "p",
                "action": lambda match: f"pycharm {match.group(0)}",
            },
        },
    },
    "python-line": {
        "regex": r"[\w./-]+\.py:\d+",
        "yank_action": lambda match: match.group(0),
        "return_action": lambda match: match.group(0),
        "open_actions": {},
    },
}
