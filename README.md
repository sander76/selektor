# selektor

Use selection patterns to select text in your visible screen buffer and do things with it,
like yank it or print it to the current prompt.


```sh
selektor path/to/file config.py
some-command | selektor - config.py
```

The config file must define a `match` dictionary. Each named entry defines a
`regex`, a `yank_action`, a `return_action`, and an `open_actions` dictionary.
Open-action `key` values are single-character shortcuts shown with their names
in the open menu. All entries are enabled; matches are browsed in the order they
occur in the input.
If matches overlap or begin at the same position, each is selectable. All
actions receive a `re.Match` object and return a string. Enter prints the
`return_action` result, and `y` copies the `yank_action` result to the
clipboard. Clipboard support uses `pbcopy` on macOS and `wl-copy`, `xclip`, or
`xsel` on Linux; the corresponding utility must be installed and accessible.

```python
match = {
    "python": {
        "regex": r"[\w./-]+\.py",
        "yank_action": lambda match: match.group(0),
        "return_action": lambda match: match.group(0),
        "open_actions": {
            "vim": {"key": "v", "action": lambda match: f"vim {match.group(0)}"},
        },
    },
}
```

Matches are highlighted in bright orange in the file view. The current
selection uses the terminal's normal text color on a bright orange background.
Files and piped input are read as UTF-8. The interactive view uses the terminal,
so a controlling terminal must be available when piping input.
