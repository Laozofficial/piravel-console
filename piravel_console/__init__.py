"""piravel-console: the command framework behind Piravel.

    from piravel_console import Command

    class Greet(Command):
        signature = 'greet {name} {--shout}'
        description = 'Say hello'

        def handle(this):
            this.info(f"Hello, {this.argument('name')}")
"""

from piravel_console.application import Application
from piravel_console.command import Command
from piravel_console.signature import Signature

__version__ = "0.0.1"

__all__ = ["Application", "Command", "Signature", "__version__"]
