"""Console output: colours, tables, prompts. Plain text when not a terminal."""

from __future__ import annotations

import os
import sys
from typing import Iterable, Sequence

_STYLES = {
    "info": "\033[32m",
    "comment": "\033[33m",
    "question": "\033[36m",
    "error": "\033[41;37m",
    "warn": "\033[33m",
    "bold": "\033[1m",
    "dim": "\033[2m",
}
_RESET = "\033[0m"


class Output:
    def __init__(this, stream=None, errorStream=None, color: bool | None = None) -> None:
        this.stream = stream or sys.stdout
        this.errorStream = errorStream or sys.stderr
        this.color = _wantsColor(this.stream) if color is None else color

    def style(this, text: str, name: str) -> str:
        if not this.color or name not in _STYLES:
            return text
        return f"{_STYLES[name]}{text}{_RESET}"

    def line(this, text: str = "", style: str | None = None) -> None:
        this.stream.write((this.style(text, style) if style else text) + "\n")

    def newLine(this, count: int = 1) -> None:
        this.stream.write("\n" * count)

    def info(this, text: str) -> None:
        this.line(text, "info")

    def comment(this, text: str) -> None:
        this.line(text, "comment")

    def question(this, text: str) -> None:
        this.line(text, "question")

    def warn(this, text: str) -> None:
        this.line(text, "warn")

    def error(this, text: str) -> None:
        this.errorStream.write(this.style(f" {text} ", "error") + "\n")

    def table(this, headers: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
        rows = [[str(c) for c in r] for r in rows]
        widths = [len(h) for h in headers]
        for r in rows:
            for i, c in enumerate(r):
                widths[i] = max(widths[i], len(c))
        sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
        fmt = "|" + "|".join(f" {{:<{w}}} " for w in widths) + "|"
        this.line(sep)
        this.line(fmt.format(*headers))
        this.line(sep)
        for r in rows:
            this.line(fmt.format(*r))
        this.line(sep)

    def ask(this, question: str, default: str | None = None) -> str:
        suffix = f" [{default}]" if default is not None else ""
        this.stream.write(this.style(f"{question}{suffix}: ", "question"))
        this.stream.flush()
        answer = sys.stdin.readline().strip()
        return answer or (default or "")

    def confirm(this, question: str, default: bool = False) -> bool:
        hint = "Y/n" if default else "y/N"
        answer = this.ask(f"{question} ({hint})").lower()
        if not answer:
            return default
        return answer in {"y", "yes"}

    def choice(this, question: str, choices: Sequence[str], default: int = 0) -> str:
        this.question(question)
        for i, c in enumerate(choices):
            this.line(f"  [{i}] {c}")
        answer = this.ask("Choose", str(default))
        try:
            return choices[int(answer)]
        except (ValueError, IndexError):
            return choices[default]


def _wantsColor(stream) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty()
