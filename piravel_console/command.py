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


    def argument(this, key: str | None = None) -> Any:
        return dict(this._arguments) if key is None else this._arguments.get(key)

    def option(this, key: str | None = None) -> Any:
        return dict(this._options) if key is None else this._options.get(key)

    def hasOption(this, key: str) -> bool:
        return key in this._options and this._options[key] not in (None, False, [])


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
            width = max(len(argument.name) for argument in this.parsed.arguments) + 2
            for argument in this.parsed.arguments:
                extra = f" [default: {argument.default}]" if argument.default not in (None, []) else ""
                lines.append(f"  {argument.name:<{width}}{argument.description}{extra}")
            lines.append("")
        if this.parsed.options:
            lines.append("Options:")
            labels = []
            for option in this.parsed.options:
                label = f"--{option.name}"
                if option.shortcut:
                    label = f"-{option.shortcut}, " + label
                if option.acceptsValue:
                    label += f"[={option.name.upper()}]" if option.default is not None else f"={option.name.upper()}"
                labels.append(label)
            width = max(len(label) for label in labels) + 2
            for option, label in zip(this.parsed.options, labels):
                extra = f" [default: {option.default}]" if option.acceptsValue and option.default not in (None, []) else ""
                lines.append(f"  {label:<{width}}{option.description}{extra}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"


def _bind(signature: Signature, argv: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Match raw argv against a signature. Returns (arguments, options) ready for handle()."""
    arguments: dict[str, Any] = {argument.name: argument.default for argument in signature.arguments}
    options: dict[str, Any] = {}
    for option in signature.options:
        options[option.name] = list(option.default) if option.array else option.default

    positional: list[str] = []
    position = 0
    everythingIsPositional = False
    while position < len(argv):
        token = argv[position]
        if everythingIsPositional or not token.startswith("-") or token == "-":
            positional.append(token)
        elif token == "--":
            everythingIsPositional = True
        elif token.startswith("--"):
            name, hasEquals, value = token[2:].partition("=")
            option = signature.option(name)
            if option is None:
                knownNames = [known.name for known in signature.options]
                raise CommandError(f"The \"--{name}\" option does not exist.{_suggest(name, knownNames)}")
            if not option.acceptsValue:
                if hasEquals:
                    raise CommandError(f"The \"--{name}\" option does not accept a value.")
                options[name] = True
            else:
                if not hasEquals:
                    nextToken = argv[position + 1] if position + 1 < len(argv) else None
                    if nextToken is not None and not nextToken.startswith("-"):
                        position += 1
                        value = nextToken
                    elif option.default is not None and not option.array:
                        value = option.default
                    else:
                        raise CommandError(f"The \"--{name}\" option requires a value.")
                if option.array:
                    options[name].append(value)
                else:
                    options[name] = value
        else:
            letters = token[1:]
            for index, letter in enumerate(letters):
                option = next((known for known in signature.options if known.shortcut == letter), None)
                if option is None:
                    raise CommandError(f"The \"-{letter}\" option does not exist.")
                if not option.acceptsValue:
                    options[option.name] = True
                    continue
                remainder = letters[index + 1:]
                if remainder:
                    value = remainder.lstrip("=")
                elif position + 1 < len(argv):
                    position += 1
                    value = argv[position]
                else:
                    raise CommandError(f"The \"-{letter}\" option requires a value.")
                if option.array:
                    options[option.name].append(value)
                else:
                    options[option.name] = value
                break
        position += 1

    for argument in signature.arguments:
        if argument.array:
            if positional:
                arguments[argument.name] = positional
                positional = []
            elif not argument.optional:
                raise CommandError(f"Not enough arguments (missing: \"{argument.name}\").")
            break
        if positional:
            arguments[argument.name] = positional.pop(0)
        elif not argument.optional:
            raise CommandError(f"Not enough arguments (missing: \"{argument.name}\").")
    if positional:
        expected = " ".join(argument.name for argument in signature.arguments) or "none"
        raise CommandError(f"Too many arguments, expected arguments: \"{expected}\".")
    return arguments, options


def _suggest(name: str, candidates: list[str]) -> str:
    closeMatches = difflib.get_close_matches(name, candidates, n=1)
    return f" Did you mean \"--{closeMatches[0]}\"?" if closeMatches else ""
