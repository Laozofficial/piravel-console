"""venom-console: the command framework behind Venom.

    from venom_console import Command

    class Greet(Command):
        signature = 'greet {name} {--shout}'
        description = 'Say hello'

        def handle(this):
            this.info(f"Hello, {this.argument('name')}")
"""

from venom_console.application import Application
from venom_console.command import Command
from venom_console.signature import Signature

__version__ = "0.0.4"

__all__ = ["Application", "Command", "Signature", "__version__"]
