match = {
    "python": {
        "regex": r"[\w./-]+\.py",
        "yank_action": lambda match: match,
        "return_action": lambda match: match,
        "open_actions": {
            "vim": {"key": "v", "action": lambda match: f"vim {match}"},
            "pycharm": {"key": "p", "action": lambda match: f"pycharm {match}"},
        },
    },
    "python-line": {
        "regex": r"[\w./-]+\.py:\d+",
        "yank_action": lambda match: match,
        "return_action": lambda match: match,
        "open_actions": {},
    },
}
