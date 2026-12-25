#!/usr/bin/env python3
"""A tiny todo CLI used as the TableFlow walkthrough example."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DEFAULT_FILE = "todos.json"


def store_path() -> Path:
    return Path(os.environ.get("TODO_FILE", DEFAULT_FILE))


def load_todos() -> list[dict]:
    path = store_path()
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def save_todos(todos: list[dict]) -> None:
    store_path().write_text(
        json.dumps(todos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def usage() -> str:
    return "usage: todo <add TEXT|list|done ID>"


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(usage(), file=sys.stderr)
        return 2
    command, rest = args[0], args[1:]
    todos = load_todos()
    if command == "add" and len(rest) == 1:
        text = rest[0].strip()
        if not text:
            print("error: task text must not be empty", file=sys.stderr)
            return 2
        todos.append({"id": len(todos) + 1, "text": text, "done": False})
        save_todos(todos)
        print(f"added {len(todos)}")
        return 0
    if command == "list":
        if rest == ["--json"]:
            print(json.dumps(todos, ensure_ascii=False))
            return 0
        if rest:
            print(f"error: unsupported arguments: {' '.join(rest)}", file=sys.stderr)
            return 2
        if not todos:
            print("(empty)")
            return 0
        for task in todos:
            mark = "x" if task.get("done") else " "
            print(f"[{mark}] {task['id']} {task['text']}")
        return 0
    if command == "done" and len(rest) == 1:
        try:
            target = int(rest[0])
        except ValueError:
            print(f"error: invalid id: {rest[0]}", file=sys.stderr)
            return 2
        for task in todos:
            if task["id"] == target:
                task["done"] = True
                save_todos(todos)
                print(f"done {target}")
                return 0
        print(f"error: no task {target}", file=sys.stderr)
        return 1
    print(usage(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
