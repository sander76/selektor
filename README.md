# selektor

`selektor` lets you browse configured matches in a file or piped text from your
terminal. Pass the input source and a Python config file. The first match is
selected; press `n` to move to the next match (cycling back to the first), then
press Enter to print the selected match's `return_action` result to stdout.
Press `q` or Escape to quit without selecting.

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
actions receive the matched text and return a string. Enter prints the
`return_action` result; `yank_action` is reserved for yank support.

```python
match = {
    "python": {
        "regex": r"[\w./-]+\.py",
        "yank_action": lambda match: match,
        "return_action": lambda match: match,
        "open_actions": {
            "vim": {"key": "v", "action": lambda match: f"vim {match}"},
        },
    },
}
```

Matches are highlighted in bright orange in the file view. The current
selection uses the terminal's normal text color on a bright orange background.
Files and piped input are read as UTF-8. The interactive view uses the terminal,
so a controlling terminal must be available when piping input.
