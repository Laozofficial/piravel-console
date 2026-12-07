"""The console application: discovers commands and dispatches to them.

Commands come from three places, in this order:
1. classes passed to `Application.add()`
2. the `piravel.commands` entry point group of every installed package
3. nothing else; the console does not know about the framework
"""

from __future__ import annotations

import difflib
import sys
from importlib.metadata import entry_points
from typing import Iterable

from piravel_console.command import Command, CommandError
from piravel_console.output import Output

ENTRY_POINT_GROUP = "piravel.commands"


class Application:
    def __init__(this, name: str = "Piravel", version: str = "", output: Output | None = None):
        from piravel_console import __version__

        this.name = name
        this.version = version or __version__
        this.output = output or Output()
        this._commands: dict[str, type[Command]] = {}
        this._discovered = False

    # Registration ----------------------------------------------------------

    def add(this, *commands: type[Command]) -> "Application":
        for cls in commands:
            instance = cls(this, this.output)
            this._commands[instance.name] = cls
        return this

    def discover(this) -> "Application":
        if this._discovered:
            return this
        this._discovered = True
        for ep in entry_points(group=ENTRY_POINT_GROUP):
            try:
                cls = ep.load()
            except Exception as e:  # a broken plugin must not kill the CLI
                this.output.warn(f"Skipping command \"{ep.name}\" from {ep.value}: {e}")
                continue
            if isinstance(cls, type) and issubclass(cls, Command):
                this.add(cls)
        return this

    def commands(this) -> dict[str, type[Command]]:
        this.discover()
        return dict(sorted(this._commands.items()))

    def has(this, name: str) -> bool:
        return name in this.commands()

    # Running ---------------------------------------------------------------

    def call(this, name: str, argv: Iterable[str] = (), output: Output | None = None) -> int:
        cls = this.commands().get(name)
        if cls is None:
            raise CommandError(this._unknown(name))
        return cls(this, output or this.output).run(list(argv))

    def run(this, argv: list[str] | None = None) -> int:
        argv = list(sys.argv[1:] if argv is None else argv)
        try:
            if not argv or argv[0] in {"list", "help", "-h", "--help"}:
                if argv and argv[0] == "help" and len(argv) > 1:
                    return this._help(argv[1])
                this._list()
                return 0
            if argv[0] in {"-V", "--version", "version"}:
                this.output.line(f"{this.name} {this.version}")
                return 0
            name, rest = argv[0], argv[1:]
            if "-h" in rest or "--help" in rest:
                return this._help(name)
            return this.call(name, rest)
        except CommandError as e:
            this.output.error(str(e))
            return 1
        except KeyboardInterrupt:
            this.output.newLine()
            return 130

    # Help ------------------------------------------------------------------

    def _help(this, name: str) -> int:
        cls = this.commands().get(name)
        if cls is None:
            raise CommandError(this._unknown(name))
        this.output.line(cls(this, this.output).help())
        return 0

    def _list(this) -> None:
        o = this.output
        o.line(f"{o.style(this.name, 'bold')} {o.style(this.version, 'info')}")
        o.newLine()
        o.line(o.style("Usage:", "comment"))
        o.line("  command [options] [arguments]")
        o.newLine()
        visible = {n: c for n, c in this.commands().items() if not c.hidden}
        if not visible:
            o.line(o.style("No commands are installed.", "comment"))
            o.line("  Install a project (pip install piravel) or run `piravel new <name>`.")
            return
        width = max(len(n) for n in visible) + 2
        groups: dict[str, list[tuple[str, type[Command]]]] = {}
        for n, c in visible.items():
            groups.setdefault(n.split(":")[0] if ":" in n else "", []).append((n, c))
        o.line(o.style("Available commands:", "comment"))
        for group in sorted(groups, key=lambda g: (g != "", g)):
            if group:
                o.line(o.style(f" {group}", "comment"))
            for n, c in groups[group]:
                o.line(f"  {o.style(n, 'info'):<{width + (len(o.style('', 'info')))}}{c.description}")

    def _unknown(this, name: str) -> str:
        close = difflib.get_close_matches(name, list(this.commands()), n=3)
        hint = ""
        if close:
            hint = "\n\nDid you mean one of these?\n    " + "\n    ".join(close)
        return f"Command \"{name}\" is not defined.{hint}"


def main(argv: list[str] | None = None) -> int:
    return Application().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
