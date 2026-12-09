"""The console application: discovers commands and dispatches to them.

Commands come from three places, in this order:
1. classes passed to `Application.add()`
2. the `piravel.commands` entry point group of every installed package
3. the `piravel.command_providers` entry point group: callables given this application, so a
   framework can register whatever the current project defines (closure commands, app/Console/Commands)
"""

from __future__ import annotations

import difflib
import sys
from importlib.metadata import entry_points
from typing import Iterable

from piravel_console.command import Command, CommandError
from piravel_console.output import Output

ENTRY_POINT_GROUP = "piravel.commands"
PROVIDER_ENTRY_POINT_GROUP = "piravel.command_providers"


class Application:
    def __init__(this, name: str = "Piravel", version: str = "", output: Output | None = None):
        from piravel_console import __version__

        this.name = name
        this.version = version or __version__
        this.output = output or Output()
        this._commands: dict[str, type[Command]] = {}
        this._discovered = False


    def add(this, *commands: type[Command]) -> "Application":
        for commandClass in commands:
            instance = commandClass(this, this.output)
            this._commands[instance.name] = commandClass
        return this

    def discover(this) -> "Application":
        if this._discovered:
            return this
        this._discovered = True
        for entryPoint in entry_points(group=ENTRY_POINT_GROUP):
            try:
                commandClass = entryPoint.load()
            except Exception as e:  # a broken plugin must not kill the CLI
                this.output.warn(f"Skipping command \"{entryPoint.name}\" from {entryPoint.value}: {e}")
                continue
            if isinstance(commandClass, type) and issubclass(commandClass, Command):
                this.add(commandClass)
        for entryPoint in entry_points(group=PROVIDER_ENTRY_POINT_GROUP):
            try:
                provider = entryPoint.load()
                provider(this)
            except Exception as e:  # a broken provider must not kill the CLI either
                this.output.warn(f"Skipping command provider \"{entryPoint.name}\" from {entryPoint.value}: {e}")
        return this

    def commands(this) -> dict[str, type[Command]]:
        this.discover()
        return dict(sorted(this._commands.items()))

    def has(this, name: str) -> bool:
        return name in this.commands()


    def call(this, name: str, argv: Iterable[str] = (), output: Output | None = None) -> int:
        commandClass = this.commands().get(name)
        if commandClass is None:
            raise CommandError(this._unknown(name))
        return commandClass(this, output or this.output).run(list(argv))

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


    def _help(this, name: str) -> int:
        commandClass = this.commands().get(name)
        if commandClass is None:
            raise CommandError(this._unknown(name))
        this.output.line(commandClass(this, this.output).help())
        return 0

    def _list(this) -> None:
        out = this.output
        out.line(f"{out.style(this.name, 'bold')} {out.style(this.version, 'info')}")
        out.newLine()
        out.line(out.style("Usage:", "comment"))
        out.line("  command [options] [arguments]")
        out.newLine()

        visible = {name: command for name, command in this.commands().items() if not command.hidden}
        if not visible:
            out.line(out.style("No commands are installed.", "comment"))
            out.line("  Install a project (pip install piravel) or run `piravel new <name>`.")
            return

        # Commands group by their namespace, the part before the colon, like Artisan's list.
        grouped: dict[str, list[tuple[str, type[Command]]]] = {}
        for name, command in visible.items():
            namespace = name.split(":")[0] if ":" in name else ""
            grouped.setdefault(namespace, []).append((name, command))

        column = max(len(name) for name in visible) + 2
        colorPadding = len(out.style("", "info"))
        out.line(out.style("Available commands:", "comment"))
        for namespace in sorted(grouped, key=lambda value: (value != "", value)):
            if namespace:
                out.line(out.style(f" {namespace}", "comment"))
            for name, command in grouped[namespace]:
                out.line(f"  {out.style(name, 'info'):<{column + colorPadding}}{command.description}")

    def _unknown(this, name: str) -> str:
        closeMatches = difflib.get_close_matches(name, list(this.commands()), n=3)
        hint = ""
        if closeMatches:
            hint = "\n\nDid you mean one of these?\n    " + "\n    ".join(closeMatches)
        return f"Command \"{name}\" is not defined.{hint}"


def main(argv: list[str] | None = None) -> int:
    return Application().run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
