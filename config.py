match = {
    "python": {
        "regex": r"[\w./-]+\.py",
        "yank_action": lambda match: match,
        "return_action": lambda match: match,
    },
    "python-line": {
        "regex": r"[\w./-]+\.py:\d+",
        "yank_action": lambda match: match,
        "return_action": lambda match: match,
    },
}
