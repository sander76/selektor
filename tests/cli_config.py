match = {
    "test-files": {
        "regex": r"(?:some_file|another_file)\.py",
        "yank_action": lambda match: match.group(0),
        "return_action": lambda match: match.group(0),
        "open_actions": {
            "vim": {"key": "v", "action": lambda match: f"vim {match.group(0)}"}
        },
    }
}
