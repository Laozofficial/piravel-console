"""`piravel new <name>`: create a project before any framework is installed.

Laravel's `laravel new`. It makes the folder, writes a starter skeleton, creates a
virtual environment, installs the framework into it and initialises git. The user
never types `python -m venv` or `pip install`.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from piravel_console.command import Command

_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


class NewCommand(Command):
    signature = (
        "new {name : The name of the project folder}"
        " {--path= : Create the project inside this folder instead of the current one}"
        " {--no-install : Skip creating the virtual environment and installing piravel}"
        " {--no-git : Skip git init}"
        " {--force : Create even if the folder already exists and is not empty}"
    )
    description = "Create a new Piravel project"

    def handle(this) -> int:
        name = this.argument("name")
        if not _NAME.match(name):
            this.fail(f"\"{name}\" is not a valid project name. Use letters, numbers, - and _, starting with a letter.")
        base = Path(this.option("path") or os.getcwd()).resolve()
        target = base / name
        if target.exists() and any(target.iterdir()) and not this.option("force"):
            this.fail(f"The folder {target} already exists and is not empty. Pick another name or pass --force.")

        this.info(f"Creating a new Piravel project in {target}")
        this.newLine()
        _writeSkeleton(target, name)
        this.line("  Skeleton written")

        if not this.option("no-install"):
            this._createEnvironment(target)
        if not this.option("no-git"):
            this._initGit(target)

        this.newLine()
        this.info("Done. Next steps:")
        this.line(f"  cd {name}")
        this.line("  piravel serve")
        return 0

    def _createEnvironment(this, target: Path) -> None:
        venv = target / ".venv"
        this.line("  Creating virtual environment")
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        python = _venvPython(venv)
        this.line("  Installing piravel")
        result = subprocess.run(
            [str(python), "-m", "pip", "install", "--quiet", "piravel"],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            this.warn("  Could not install piravel into the new environment yet.")
            this.line("  Run this inside the project when you are ready:")
            this.line(f"    {python} -m pip install piravel")

    def _initGit(this, target: Path) -> None:
        if shutil.which("git") is None:
            return
        if (target / ".git").exists():
            return
        this.line("  Initialising git")
        subprocess.run(["git", "init", "-q", "-b", "main", str(target)], check=False)


def _venvPython(venv: Path) -> Path:
    if os.name == "nt":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def _writeSkeleton(target: Path, name: str) -> None:
    files = {
        "README.md": f"# {name}\n\nA Piravel application.\n\n```\npiravel serve\n```\n",
        ".gitignore": ".venv/\n__pycache__/\n*.py[cod]\n.env\n*.sqlite\nstorage/logs/\n",
        ".env.example": (
            f"APP_NAME={name}\nAPP_ENV=local\nAPP_DEBUG=true\nAPP_URL=http://localhost:8000\n\n"
            "DB_CONNECTION=sqlite\n"
        ),
        ".env": (
            f"APP_NAME={name}\nAPP_ENV=local\nAPP_DEBUG=true\nAPP_URL=http://localhost:8000\n\n"
            "DB_CONNECTION=sqlite\n"
        ),
        "pyproject.toml": (
            "[project]\n"
            f"name = \"{name.lower().replace('_', '-')}\"\n"
            "version = \"0.1.0\"\n"
            "requires-python = \">=3.11\"\n"
            "dependencies = [\"piravel\"]\n"
        ),
        "app/__init__.py": "",
        "app/controllers/__init__.py": "",
        "app/models/__init__.py": "",
        "routes/__init__.py": "",
        "routes/web.py": (
            "from piravel import Route, view\n\n"
            "Route.get('/', lambda: view('welcome'))\n"
        ),
        "routes/api.py": (
            "from piravel import Route\n\n"
            "# Every route here is prefixed with /api.\n"
            "Route.get('/ping', lambda: {'pong': True})\n"
        ),
        "resources/views/welcome.blade.html": (
            "<!doctype html>\n<html>\n<head><title>{{ $appName }}</title></head>\n"
            "<body>\n  <h1>{{ $appName }}</h1>\n  <p>Your Piravel app is running.</p>\n</body>\n</html>\n"
        ),
        "database/migrations/.gitkeep": "",
        "storage/logs/.gitkeep": "",
        "tests/__init__.py": "",
    }
    for relativePath, content in files.items():
        path = target / relativePath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
