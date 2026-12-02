match = {
    "test-files": {
        "regex": r"(?:some_file|another_file)\.py",
        "yank_action": lambda match: match,
        "return_action": lambda match: match,
        "open_actions": {"vim": {"key": "v", "action": lambda match: f"vim {match}"}},
    }
}
