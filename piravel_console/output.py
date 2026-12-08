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
        rows = [[str(cell) for cell in row] for row in rows]
        widths = [len(header) for header in headers]
        for row in rows:
            for index, cell in enumerate(row):
                widths[index] = max(widths[index], len(cell))
        divider = "+" + "+".join("-" * (width + 2) for width in widths) + "+"
        rowFormat = "|" + "|".join(f" {{:<{width}}} " for width in widths) + "|"
        this.line(divider)
        this.line(rowFormat.format(*headers))
        this.line(divider)
        for row in rows:
            this.line(rowFormat.format(*row))
        this.line(divider)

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
        for index, label in enumerate(choices):
            this.line(f"  [{index}] {label}")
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
