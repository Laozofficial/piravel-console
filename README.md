# venom-console

The command framework behind [Venom](https://github.com/Laozofficial/venom), and the
`venom` executable. Venom's equivalent of `illuminate/console` plus `laravel/installer`.

It knows nothing about the framework. It provides:

- `Command`, a base class with Laravel's signature syntax: `make:model {name} {--m|migration}`
- an `Application` that discovers commands from any installed package through the
  `venom.commands` entry point group
- coloured output, tables, prompts and confirmations
- `venom new <name>`, which works before any framework is installed. It asks which database
  the app will use (`--database=sqlite|mysql|mariadb|pgsql|sqlsrv` to skip the question), writes the
  `.env` for it, and installs `venom` with the matching driver extra into the project's venv

```python
from venom_console import Command

class Greet(Command):
    signature = 'greet {name} {--shout : Print in capitals}'
    description = 'Say hello to someone'

    def handle(this):
        text = f"Hello, {this.argument('name')}"
        this.info(text.upper() if this.option('shout') else text)
```

Register it from any package's `pyproject.toml`:

```toml
[project.entry-points."venom.commands"]
greet = "mypackage.commands:Greet"
```

## Design rules

This package follows the Venom constitution in the framework repo,
[docs/design.md](https://github.com/Laozofficial/venom/blob/main/docs/design.md):
camelCase public API, `this` not `self`, Laravel names everywhere, no em dashes.

## Development

```
git clone https://github.com/Laozofficial/venom-console
cd venom-console
pip install -e ".[dev]"
pytest
```

MIT licensed, like Laravel.
