"""The Command base class. Subclass it, set `signature`, implement `handle`."""

from __future__ import annotations

import difflib
from typing import TYPE_CHECKING, Any

from piravel_console.output import Output
from piravel_console.signature import Signature

if TYPE_CHECKING:
    from piravel_console.application import Application


class CommandError(Exception):
    """Raised for a user-facing failure. The message is printed; no traceback."""


class Command:
    signature: str = ""
    description: str = ""
    hidden: bool = False

    def __init__(this, application: "Application | None" = None, output: Output | None = None):
        if not this.signature:
            raise ValueError(f"{type(this).__name__} has no signature.")
        this.app = application
        this.output = output or Output()
        this.parsed = Signature.parse(this.signature)
        this._arguments: dict[str, Any] = {}
        this._options: dict[str, Any] = {}

    @property
    def name(this) -> str:
        return this.parsed.name

    # Input -----------------------------------------------------------------

    def argument(this, key: str | None = None) -> Any:
        return dict(this._arguments) if key is None else this._arguments.get(key)

    def option(this, key: str | None = None) -> Any:
        return dict(this._options) if key is None else this._options.get(key)

    def hasOption(this, key: str) -> bool:
        return key in this._options and this._options[key] not in (None, False, [])

    # Output ----------------------------------------------------------------

    def line(this, text: str = "") -> None:
        this.output.line(text)

    def newLine(this, count: int = 1) -> None:
        this.output.newLine(count)

    def info(this, text: str) -> None:
        this.output.info(text)

    def comment(this, text: str) -> None:
        this.output.comment(text)

    def warn(this, text: str) -> None:
        this.output.warn(text)

    def error(this, text: str) -> None:
        this.output.error(text)

    def table(this, headers, rows) -> None:
        this.output.table(headers, rows)

    def ask(this, question: str, default: str | None = None) -> str:
        return this.output.ask(question, default)

    def confirm(this, question: str, default: bool = False) -> bool:
        return this.output.confirm(question, default)

    def choice(this, question: str, choices, default: int = 0) -> str:
        return this.output.choice(question, choices, default)

    def fail(this, message: str) -> None:
        raise CommandError(message)

    def call(this, command: str, argv: list[str] | None = None) -> int:
        """Run another command by name, sharing this command's output."""
        if this.app is None:
            raise CommandError("This command is not attached to an application, so it cannot call others.")
        return this.app.call(command, argv or [], output=this.output)

    # Lifecycle -------------------------------------------------------------

    def handle(this) -> int | None:
        raise NotImplementedError(f"{type(this).__name__} must implement handle().")

    def run(this, argv: list[str]) -> int:
        this._arguments, this._options = _bind(this.parsed, argv)
        result = this.handle()
        return 0 if result is None else int(result)

    def help(this) -> str:
        lines = []
        if this.description:
            lines += ["Description:", f"  {this.description}", ""]
        lines += ["Usage:", f"  {this.parsed.usage()}", ""]
        if this.parsed.arguments:
            lines.append("Arguments:")
            width = max(len(a.name) for a in this.parsed.arguments) + 2
            for a in this.parsed.arguments:
                extra = f" [default: {a.default}]" if a.default not in (None, []) else ""
                lines.append(f"  {a.name:<{width}}{a.description}{extra}")
            lines.append("")
        if this.parsed.options:
            lines.append("Options:")
            labels = []
            for o in this.parsed.options:
                label = f"--{o.name}"
                if o.shortcut:
                    label = f"-{o.shortcut}, " + label
                if o.acceptsValue:
                    label += f"[={o.name.upper()}]" if o.default is not None else f"={o.name.upper()}"
                labels.append(label)
            width = max(len(l) for l in labels) + 2
            for o, label in zip(this.parsed.options, labels):
                extra = f" [default: {o.default}]" if o.acceptsValue and o.default not in (None, []) else ""
                lines.append(f"  {label:<{width}}{o.description}{extra}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"


def _bind(sig: Signature, argv: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    arguments: dict[str, Any] = {a.name: a.default for a in sig.arguments}
    options: dict[str, Any] = {o.name: (list(o.default) if o.array else o.default) for o in sig.options}
    positional: list[str] = []
    i = 0
    onlyPositional = False
    while i < len(argv):
        token = argv[i]
        if onlyPositional or not token.startswith("-") or token == "-":
            positional.append(token)
        elif token == "--":
            onlyPositional = True
        elif token.startswith("--"):
            name, eq, value = token[2:].partition("=")
            opt = sig.option(name)
            if opt is None:
                suggestion = _suggest(name, [o.name for o in sig.options])
                raise CommandError(f"The \"--{name}\" option does not exist.{suggestion}")
            if not opt.acceptsValue:
                if eq:
                    raise CommandError(f"The \"--{name}\" option does not accept a value.")
                options[name] = True
            else:
                if not eq:
                    if i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                        i += 1
                        value = argv[i]
                    elif opt.default is not None and not opt.array:
                        value = opt.default
                    else:
                        raise CommandError(f"The \"--{name}\" option requires a value.")
                if opt.array:
                    options[name].append(value)
                else:
                    options[name] = value
        else:
            letters = token[1:]
            for pos, letter in enumerate(letters):
                opt = next((o for o in sig.options if o.shortcut == letter), None)
                if opt is None:
                    raise CommandError(f"The \"-{letter}\" option does not exist.")
                if not opt.acceptsValue:
                    options[opt.name] = True
                    continue
                rest = letters[pos + 1:]
                if rest:
                    value = rest.lstrip("=")
                elif i + 1 < len(argv):
                    i += 1
                    value = argv[i]
                else:
                    raise CommandError(f"The \"-{letter}\" option requires a value.")
                if opt.array:
                    options[opt.name].append(value)
                else:
                    options[opt.name] = value
                break
        i += 1

    for a in sig.arguments:
        if a.array:
            if positional:
                arguments[a.name] = positional
                positional = []
            elif not a.optional:
                raise CommandError(f"Not enough arguments (missing: \"{a.name}\").")
            break
        if positional:
            arguments[a.name] = positional.pop(0)
        elif not a.optional:
            raise CommandError(f"Not enough arguments (missing: \"{a.name}\").")
    if positional:
        raise CommandError(f"Too many arguments, expected arguments: \"{' '.join(a.name for a in sig.arguments) or 'none'}\".")
    return arguments, options


def _suggest(name: str, candidates: list[str]) -> str:
    close = difflib.get_close_matches(name, candidates, n=1)
    return f" Did you mean \"--{close[0]}\"?" if close else ""
