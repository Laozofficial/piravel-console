"""Laravel's command signature syntax, parsed into arguments and options.

    make:model {name} {--m|migration : Also create a migration} {--table=}

Arguments:  {name}  {name?}  {name=default}  {name*}  {name?*}
Options:    {--flag}  {--f|flag}  {--opt=}  {--opt=default}  {--opt=*}
A description follows ` : ` inside the braces.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_TOKEN = re.compile(r"\{\s*([^}]*?)\s*\}")


@dataclass
class Argument:
    name: str
    optional: bool = False
    array: bool = False
    default: object = None
    description: str = ""


@dataclass
class Option:
    name: str
    shortcut: str | None = None
    acceptsValue: bool = False
    array: bool = False
    default: object = None
    description: str = ""


@dataclass
class Signature:
    name: str
    arguments: list[Argument] = field(default_factory=list)
    options: list[Option] = field(default_factory=list)

    @classmethod
    def parse(cls, signature: str) -> "Signature":
        signature = signature.strip()
        if not signature:
            raise ValueError("A command signature cannot be empty.")
        head, _, rest = signature.partition("{")
        name = head.strip()
        if not name:
            raise ValueError(f"Signature '{signature}' has no command name before its first {{.")
        parsed = cls(name=name)
        for token in _TOKEN.findall("{" + rest if rest else ""):
            parsed._addToken(token)
        return parsed

    def _addToken(this, token: str) -> None:
        body, _, description = token.partition(":")
        body = body.strip()
        description = description.strip()
        if body.startswith("--"):
            this.options.append(_parseOption(body[2:], description))
        else:
            this.arguments.append(_parseArgument(body, description))

    def argument(this, name: str) -> Argument | None:
        return next((argument for argument in this.arguments if argument.name == name), None)

    def option(this, name: str) -> Option | None:
        return next((option for option in this.options if option.name == name), None)

    def usage(this) -> str:
        parts = [this.name]
        if this.options:
            parts.append("[options]")
        for argument in this.arguments:
            piece = f"<{argument.name}>" if not argument.optional else f"[<{argument.name}>]"
            if argument.array:
                piece += "..."
            parts.append(piece)
        return " ".join(parts)


def _parseArgument(body: str, description: str) -> Argument:
    array = body.endswith("*")
    body = body.rstrip("*")
    if "=" in body:
        name, default = body.split("=", 1)
        return Argument(name=name, optional=True, array=array, default=default, description=description)
    optional = body.endswith("?")
    name = body.rstrip("?")
    if array and not optional:
        return Argument(name=name, optional=False, array=True, default=[], description=description)
    return Argument(name=name, optional=optional, array=array, default=[] if array else None,
                    description=description)


def _parseOption(body: str, description: str) -> Option:
    shortcut = None
    if "|" in body:
        shortcut, body = body.split("|", 1)
        shortcut = shortcut.strip()
    if "=" not in body:
        return Option(name=body, shortcut=shortcut, acceptsValue=False, default=False,
                      description=description)
    name, default = body.split("=", 1)
    if default == "*":
        return Option(name=name, shortcut=shortcut, acceptsValue=True, array=True, default=[],
                      description=description)
    return Option(name=name, shortcut=shortcut, acceptsValue=True,
                  default=default if default != "" else None, description=description)
