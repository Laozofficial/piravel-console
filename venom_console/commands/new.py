"""`venom new <name>`: create a project before any framework is installed.

Laravel's `laravel new`. It makes the folder, writes a starter skeleton, creates a
virtual environment, installs the framework into it and initialises git. The user
never types `python -m venv` or `pip install`.
"""

from __future__ import annotations

import base64
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

from venom_console.command import Command

_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


class NewCommand(Command):
    signature = (
        "new {name : The name of the project folder}"
        " {--path= : Create the project inside this folder instead of the current one}"
        " {--database= : The database the app will use: sqlite, mysql, mariadb, pgsql or sqlsrv}"
        " {--no-interaction : Never ask questions; take the defaults}"
        " {--no-install : Skip creating the virtual environment and installing venom}"
        " {--no-git : Skip git init}"
        " {--force : Create even if the folder already exists and is not empty}"
    )
    description = "Create a new Venom project"

    def handle(this) -> int:
        name = this.argument("name")
        if not _NAME.match(name):
            this.fail(f"\"{name}\" is not a valid project name. Use letters, numbers, - and _, starting with a letter.")
        base = Path(this.option("path") or os.getcwd()).resolve()
        target = base / name
        if target.exists() and any(target.iterdir()) and not this.option("force"):
            this.fail(f"The folder {target} already exists and is not empty. Pick another name or pass --force.")

        database = this._chooseDatabase()

        this.info(f"Creating a new Venom project in {target}")
        this.newLine()
        _writeSkeleton(target, name, database)
        this.line("  Skeleton written")
        this.line(f"  Database: {DATABASES[database]['label']}")

        if not this.option("no-install"):
            this._createEnvironment(target, database)
        if not this.option("no-git"):
            this._initGit(target)

        this.newLine()
        this.info("Done. Next steps:")
        this.line(f"  cd {name}")
        this.line("  venom serve")
        return 0

    def _chooseDatabase(this) -> str:
        """`laravel new` asks which database the app will use. So do we. SQLite needs no server
        and no driver, so it is the default and the answer when nobody can be asked."""
        asked = (this.option("database") or "").strip().lower()
        if asked:
            if asked not in DATABASES:
                this.fail(f"\"{asked}\" is not a database Venom knows. Choose one of: {', '.join(DATABASES)}.")
            return asked
        if this.option("no-interaction") or not sys.stdin.isatty():
            return "sqlite"
        labels = [DATABASES[key]["label"] for key in DATABASES]
        chosen = this.choice("Which database will your application use?", labels, 0)
        return next(key for key in DATABASES if DATABASES[key]["label"] == chosen)

    def _createEnvironment(this, target: Path, database: str) -> None:
        venv = target / ".venv"
        this.line("  Creating virtual environment")
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        python = _venvPython(venv)
        requirements = _requirements(database)
        this.line(f"  Installing {' and '.join(requirements)}")
        result = subprocess.run(
            [str(python), "-m", "pip", "install", "--quiet", *requirements],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            # Not on PyPI (yet, or from this network): install the same packages straight from GitHub
            this.line("  Not on PyPI, installing from GitHub instead")
            fromGithub = _githubRequirements(database)
            result = subprocess.run([str(python), "-m", "pip", "install", "--quiet", *fromGithub],
                                    capture_output=True, text=True)
        if result.returncode != 0:
            this.warn("  Could not install venom into the new environment yet.")
            this.line("  Run this inside the project when you are ready:")
            this.line(f"    {python} -m pip install {' '.join(requirements)}")

    def _initGit(this, target: Path) -> None:
        if shutil.which("git") is None:
            return
        if (target / ".git").exists():
            return
        this.line("  Initialising git")
        subprocess.run(["git", "init", "-q", "-b", "main", str(target)], check=False)


# The databases `venom new` offers. `extra` is the venom extra that brings the driver;
# SQLite ships with Python, so it has none.
DATABASES = {
    "sqlite": {"label": "SQLite", "extra": None, "port": None},
    "mysql": {"label": "MySQL", "extra": "mysql", "port": "3306"},
    "mariadb": {"label": "MariaDB", "extra": "mariadb", "port": "3306"},
    "pgsql": {"label": "PostgreSQL", "extra": "pgsql", "port": "5432"},
    "sqlsrv": {"label": "SQL Server", "extra": "sqlsrv", "port": "1433"},
}


# Config files that mirror Laravel's, so every option is visible from day one.
CACHE_CONFIG = '''from venom import env

config = {
    # The store Cache.get / Cache.put use when none is named: array, database, file, redis or null.
    'default': env('CACHE_STORE', 'file'),
    'stores': {
        'array': {'driver': 'array', 'serialize': False},
        'database': {'driver': 'database', 'connection': env('DB_CACHE_CONNECTION'), 'table': 'cache',
                     'lock_table': 'cache_locks'},
        'file': {'driver': 'file', 'path': 'storage/framework/cache/data'},
        'redis': {'driver': 'redis', 'connection': 'cache', 'lock_connection': 'default'},
        'null': {'driver': 'null'},
    },
    # Prepended to every key, so two apps can share one Redis or cache table.
    'prefix': env('CACHE_PREFIX', ''),
}
'''

QUEUE_CONFIG = '''from venom import env

config = {
    # sync runs jobs right away; database and redis need `venom queue:work` running.
    'default': env('QUEUE_CONNECTION', 'sync'),
    'connections': {
        'sync': {'driver': 'sync'},
        'database': {'driver': 'database', 'connection': env('DB_QUEUE_CONNECTION'), 'table': 'jobs',
                     'queue': 'default', 'retry_after': 90, 'after_commit': False},
        'redis': {'driver': 'redis', 'connection': 'default', 'queue': 'default', 'retry_after': 90,
                  'block_for': None, 'after_commit': False},
        'null': {'driver': 'null'},
    },
    # Where jobs that ran out of tries are kept. `venom queue:failed` lists them.
    'failed': {'driver': 'database', 'database': env('DB_CONNECTION'), 'table': 'failed_jobs'},
}
'''

FILESYSTEMS_CONFIG = '''from venom import env

config = {
    # The disk Storage.put / Storage.get use when none is named.
    'default': env('FILESYSTEM_DISK', 'local'),
    'disks': {
        'local': {'driver': 'local', 'root': 'storage/app/private', 'serve': True, 'throw': False},
        'public': {'driver': 'local', 'root': 'storage/app/public', 'url': env('APP_URL', 'http://localhost:8000') + '/storage',
                   'visibility': 'public', 'serve': True, 'throw': False},
        's3': {'driver': 's3', 'key': env('AWS_ACCESS_KEY_ID'), 'secret': env('AWS_SECRET_ACCESS_KEY'),
               'region': env('AWS_DEFAULT_REGION', 'us-east-1'), 'bucket': env('AWS_BUCKET'), 'url': env('AWS_URL'),
               'endpoint': env('AWS_ENDPOINT'), 'use_path_style_endpoint': False, 'throw': False},
    },
    # `venom storage:link` creates these links, so files on the public disk are reachable from the web.
    'links': {'public/storage': 'storage/app/public'},
}
'''

LANG_MESSAGES = '''# Translations for the `messages` group: __('messages.welcome', {'name': 'Ada'})
translations = {
    'welcome': 'Welcome, :name!',
    'posts': '{0} No posts yet|{1} One post|[2,*] :count posts',
}
'''


USER_MODEL = '''from venom import Authenticatable, HasApiTokens, MustVerifyEmail
from venomorm import HasFactory, Model


class User(HasFactory, Model, Authenticatable, HasApiTokens, MustVerifyEmail):
    fillable = ['name', 'email', 'password']
    hidden = ['password', 'remember_token']
    casts = {'email_verified_at': 'datetime'}

    # Relationships are methods, as in Laravel:
    #
    # def posts(this):
    #     return this.hasMany('Post')                     # posts.user_id
    #
    # def profile(this):
    #     return this.hasOne('Profile')                   # profiles.user_id
    #
    # def latestPost(this):
    #     return this.hasOne('Post').latestOfMany()       # the newest of the user's posts
    #
    # def team(this):
    #     return this.belongsTo('Team')                   # users.team_id
    #
    # def roles(this):
    #     return this.belongsToMany('Role')               # pivot table role_user
    #
    # def comments(this):
    #     return this.hasManyThrough('Comment', 'Post')   # comments on the user's posts
    #
    # user.posts is the loaded collection; user.posts() is the relationship, for
    # user.posts().create({...}) or user.posts().where('published', True).get().
'''

USER_FACTORY = '''from venom import Hash, Str, now
from venomorm import Factory, fake


class UserFactory(Factory):
    """User.factory().create() makes a user whose password is 'password'."""

    password = None

    def definition(this) -> dict:
        # Hashing is slow on purpose, so every fake user shares one hash
        if UserFactory.password is None:
            UserFactory.password = Hash.make('password')
        return {
            'name': fake().name(),
            'email': fake().unique().safeEmail(),
            'email_verified_at': now(),
            'password': UserFactory.password,
            'remember_token': Str.random(10),
        }

    def unverified(this) -> 'UserFactory':
        """User.factory().unverified().create() makes a user who has not confirmed their email."""
        return this.state({'email_verified_at': None})
'''

DATABASE_SEEDER = '''from venom import public
from venomorm import Seeder
from app.Models import User


class DatabaseSeeder(Seeder):
    @public
    def run(this):
        """Seed the application's database: venom db:seed"""
        # User.factory().count(10).create()

        User.factory().create({
            'name': 'Test User',
            'email': 'test@example.com',
        })
'''


VITE_CONFIG = """import fs from 'node:fs'
import path from 'node:path'
import { defineConfig } from 'vite'

// Connects Vite to Venom. While `npm run dev` runs, it writes the dev server's address to
// public/hot, which is how @vite knows to load from it, and it reloads the browser when a
// view, a route or a translation changes. `npm run build` writes the finished files and
// their manifest to public/build.
function venom({ input, refresh = ['resources/views', 'routes', 'lang'] }) {
    const hotFile = path.resolve('public/hot')
    return {
        name: 'venom',
        config: (userConfig, { command }) => ({
            base: command === 'build' ? '/build/' : '',
            publicDir: false,
            build: {
                manifest: 'manifest.json',
                outDir: 'public/build',
                emptyOutDir: true,
                rollupOptions: { input },
            },
            server: {
                strictPort: true,
                origin: userConfig.server?.origin ?? `http://localhost:${userConfig.server?.port ?? 5173}`,
            },
        }),
        configureServer(server) {
            server.httpServer?.once('listening', () => fs.writeFileSync(hotFile, server.config.server.origin))
            process.on('exit', () => fs.rmSync(hotFile, { force: true }))
            for (const signal of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
                process.on(signal, () => process.exit())
            }
            const watched = refresh.map((folder) => path.resolve(folder))
            server.watcher.add(watched)
            server.watcher.on('change', (file) => {
                if (watched.some((folder) => path.resolve(file).startsWith(folder))) {
                    server.ws.send({ type: 'full-reload', path: '*' })
                }
            })
        },
    }
}

export default defineConfig({
    plugins: [
        venom({ input: ['resources/css/app.css', 'resources/js/app.js'] }),
    ],
})
"""

PACKAGE_JSON = """{
    "private": true,
    "type": "module",
    "scripts": {
        "dev": "vite",
        "build": "vite build"
    },
    "devDependencies": {
        "vite": "^8.0.0"
    }
}
"""

APP_CSS = """/* Your styles. Load them in a view with @vite(['resources/css/app.css', 'resources/js/app.js']). */
"""

APP_JS = """// Your JavaScript. `npm run dev` serves it while you work; `npm run build` writes it to public/build.
"""


def _requirements(database: str) -> list[str]:
    """Venom, and VenomORM with the driver for the database picked. The framework already brings
    VenomORM; the app lists it too so the driver extra and its version floor are explicit."""
    extra = DATABASES[database]["extra"]
    # VenomORM installs as venom-orm and is imported as venomorm.
    orm = f"venom-orm[{extra}]" if extra else "venom-orm"
    return [f"venom-framework{FRAMEWORK_RELEASE}", f"{orm}{ORM_RELEASES.get(database, ORM_RELEASE)}"]


def _dependencyList(database: str) -> str:
    """The requirements as pyproject.toml writes them: "venom-framework>=0.0.15,<0.1", "venom-orm[mysql]>=0.0.7,<0.1"."""
    return ", ".join(f'"{requirement}"' for requirement in _requirements(database))


GITHUB = "https://github.com/Laozofficial"
# New apps stay on the release line they were made with, as Laravel's composer.json asks for
# "^11.0": upgrades within the line never break, and the next line is a deliberate upgrade.
# The floors are the oldest releases known to work together, so a new app never resolves to an
# older pair that does not.
FRAMEWORK_RELEASE = ">=0.0.15,<0.1"
ORM_RELEASE = ">=0.0.7,<0.1"
# A database whose driver extra arrived in a later VenomORM release asks for that release.
ORM_RELEASES = {"sqlsrv": ">=0.0.8,<0.1"}
# The user a local server of each kind is installed with.
DATABASE_USERS = {"pgsql": "postgres", "sqlsrv": "sa"}
# A GitHub install takes the maintained branch of that line, not main.
RELEASE_BRANCH = "0.x"
# Repositories whose PyPI name differs from the repository name.
DISTRIBUTIONS = {"venom": "venom-framework"}
# Order matters to nobody but the reader: the framework last, after what it depends on.
_PACKAGES = ["venom-console", "venom-orm", "venom-fang", "venom-auth", "venom-validator", "venom"]


def _githubRequirements(database: str) -> list[str]:
    """The framework and its packages as pip direct references, with the database extra kept."""
    extra = DATABASES[database]["extra"]
    requirements = []
    for package in _PACKAGES:
        distribution = DISTRIBUTIONS.get(package, package)
        withExtra = f"{distribution}[{extra}]" if extra and package == "venom-orm" else distribution
        requirements.append(f"{withExtra} @ git+{GITHUB}/{package}.git@{RELEASE_BRANCH}")
    return requirements


def _databaseEnv(database: str, name: str) -> str:
    if database == "sqlite":
        return "DB_CONNECTION=sqlite\n# DB_DATABASE=database/database.sqlite\n"
    port = DATABASES[database]["port"]
    user = DATABASE_USERS.get(database, "root")
    return (
        f"DB_CONNECTION={database}\n"
        "DB_HOST=127.0.0.1\n"
        f"DB_PORT={port}\n"
        f"DB_DATABASE={name.lower()}\n"
        f"DB_USERNAME={user}\n"
        "DB_PASSWORD=\n"
    )


def _venvInterpreter() -> str:
    """The virtual environment's Python, relative to the project, for the editor to pick up."""
    return ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"


def _venvPython(venv: Path) -> Path:
    if os.name == "nt":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def _generateKey() -> str:
    """A fresh base64 key, the same shape Laravel's key:generate writes."""
    return "base64:" + base64.b64encode(secrets.token_bytes(32)).decode("ascii")


def _writeSkeleton(target: Path, name: str, database: str = "sqlite") -> None:
    """Laravel's folder layout, file for file, with .py where Laravel has .php."""
    envFile = (
        f"APP_NAME={name}\n"
        "APP_ENV=local\n"
        f"APP_KEY={_generateKey()}\n"
        "APP_DEBUG=true\n"
        "APP_URL=http://localhost:8000\n"
        "\n"
        "LOG_CHANNEL=stack\n"
        "\n"
        + _databaseEnv(database, name) +
        "\n"
        "SESSION_DRIVER=file\n"
        "CACHE_STORE=file\n"
        "QUEUE_CONNECTION=sync\n"
        "\n"
        "MAIL_MAILER=log\n"
        "MAIL_HOST=127.0.0.1\n"
        "MAIL_PORT=2525\n"
        "MAIL_USERNAME=null\n"
        "MAIL_PASSWORD=null\n"
        "MAIL_ENCRYPTION=null\n"
        "MAIL_FROM_ADDRESS=hello@example.com\n"
        f"MAIL_FROM_NAME={name}\n"
    )
    packageName = name.lower().replace("_", "-")
    files = {
        "README.md": f"# {name}\n\nA Venom application.\n\n```\nvenom serve\n```\n",
        ".gitignore": (
            ".venv/\n__pycache__/\n*.py[cod]\n.env\n.env.backup\n*.sqlite\n"
            "storage/app/*\n!storage/app/public/\nstorage/framework/cache/*\nstorage/framework/sessions/*\n"
            "storage/framework/views/*\nstorage/logs/*\n!**/.gitkeep\n"
            "node_modules/\npublic/build/\npublic/hot\n"
        ),
        ".env.example": envFile,
        ".env": envFile,
        "pyproject.toml": (
            "[project]\n"
            f"name = \"{packageName}\"\n"
            "version = \"0.1.0\"\n"
            "requires-python = \">=3.11\"\n"
            f"dependencies = [{_dependencyList(database)}]\n"
            "\n"
            "[project.optional-dependencies]\n"
            "dev = [\"pytest>=8\"]\n"
            "\n"
            "[tool.pytest.ini_options]\n"
            "testpaths = [\"tests\"]\n"
            "python_files = [\"*Test.py\", \"test_*.py\"]\n"
            "\n"
            "# Where `venom make:*` writes each kind of class, and where Venom finds it again.\n"
            "# Every folder below is the default; uncomment a line and change it to move that kind.\n"
            "[tool.venom.paths]\n"
            "# models = \"app/Models\"\n"
            "# controllers = \"app/Http/Controllers\"\n"
            "# policies = \"app/Policies\"\n"
            "# migrations = \"database/migrations\"\n"
            "# seeders = \"database/seeders\"\n"
            "# factories = \"database/factories\"\n"
            "# views = \"resources/views\"\n"
            "# Every kind: https://venom.twelveai.app/docs/0.x/structure#moving-folders\n"
        ),
        "app/__init__.py": "\"\"\"Your application's code. Every folder below is a Python package, so `from app.Models import User` works.\"\"\"\n",
        "app/Console/__init__.py": "\"\"\"Console code: commands live in Commands/.\"\"\"\n",
        "app/Console/Commands/__init__.py": "\"\"\"Class-based console commands, found automatically. Create one with `venom make:command SendEmails`.\"\"\"\n",
        "app/Http/__init__.py": "\"\"\"Everything that handles a web request: controllers, middleware, form requests, API resources.\"\"\"\n",
        "app/Http/Controllers/__init__.py": "\"\"\"Controllers group the actions of one resource. Create one with `venom make:controller PostController`.\"\"\"\n",
        "app/Http/Controllers/Controller.py": (
            "from venom import Controller as BaseController\n\n\n"
            "class Controller(BaseController):\n"
            "    \"\"\"Every controller in this app extends this one. Shared helpers go here.\"\"\"\n"
        ),
        "app/Http/Middleware/__init__.py": "\"\"\"Middleware runs before and after an action. Create one with `venom make:middleware EnsureTokenIsValid`.\"\"\"\n",
        "app/Http/Requests/__init__.py": "\"\"\"Form requests validate input before the action runs. Create one with `venom make:request StorePostRequest`.\"\"\"\n",
        "app/Http/Resources/__init__.py": "\"\"\"API resources shape a model into JSON. Create one with `venom make:resource PostResource`.\"\"\"\n",
        "app/Models/__init__.py": (
            "\"\"\"Eloquent-style models. Create one with `venom make:model Post -mf` (with a migration and factory).\n\n"
            "Each model is imported here, so `from app.Models import User` works.\n\"\"\"\n\n"
            "from .User import User\n"
        ),
        "app/Models/User.py": USER_MODEL,
        "app/Policies/__init__.py": "\"\"\"Policies decide who may do what to a model. Create one with `venom make:policy PostPolicy --model=Post`.\"\"\"\n",
        "app/Providers/__init__.py": (
            "\"\"\"Service providers register and boot the application's services.\"\"\"\n\n"
            "from .AppServiceProvider import AppServiceProvider\n"
        ),
        "app/Providers/AppServiceProvider.py": (
            "from venom import ServiceProvider, public\n\n\n"
            "class AppServiceProvider(ServiceProvider):\n"
            "    @public\n"
            "    def register(this):\n"
            "        \"\"\"Bind things into the container. Runs before every provider has booted.\"\"\"\n"
            "        pass\n\n"
            "    @public\n"
            "    def boot(this):\n"
            "        \"\"\"Runs once every provider is registered. Gates, observers and macros go here.\"\"\"\n"
            "        pass\n"
        ),
        "bootstrap/__init__.py": "\"\"\"Starts the application. app.py builds it; providers.py lists the service providers.\"\"\"\n",
        "bootstrap/app.py": (
            "\"\"\"Build the application. `venom serve` and public/index.py both start here.\"\"\"\n\n"
            "from pathlib import Path\n\n"
            "from venom import Application\n\n"
            "app = Application(Path(__file__).resolve().parent.parent)\n"
        ),
        "bootstrap/providers.py": (
            "\"\"\"Service providers to load, in order.\n\n"
            "Installed packages add their own first, as Laravel's package discovery does: venomorm brings\n"
            "venomorm.venom.DatabaseServiceProvider, which connects config/database.py. To use another ORM,\n"
            "turn it off and list that ORM's provider here: dontDiscover = ['venomorm']\n"
            "(make:model, make:migration and the other ORM generators write VenomORM code, so they stop working)\n"
            "\"\"\"\n\n"
            "providers = [\n"
            "    'app.Providers.AppServiceProvider',\n"
            "]\n"
        ),
        "bootstrap/cache/.gitignore": "*\n!.gitignore\n",
        "config/__init__.py": "\"\"\"Configuration. Each file holds a dict named `config`; read a value with config('app.name').\"\"\"\n",
        "config/app.py": (
            "from venom import env\n\n"
            "config = {\n"
            "    'name': env('APP_NAME', 'Venom'),\n"
            "    'env': env('APP_ENV', 'production'),\n"
            "    'debug': env('APP_DEBUG', False),\n"
            "    'url': env('APP_URL', 'http://localhost'),\n"
            "    'timezone': 'UTC',\n"
            "    'locale': 'en',\n"
            "    'key': env('APP_KEY'),\n"
            "}\n"
        ),
        "config/auth.py": (
            "from venom import env\n\n"
            "config = {\n"
            "    'defaults': {'guard': env('AUTH_GUARD', 'web'), 'passwords': 'users'},\n"
            "    # Guard drivers: session, token, sanctum, jwt, passport, jwks, oidc, workos, auth0, clerk,\n"
            "    # firebase, supabase, okta, keycloak, cognito.\n"
            "    'guards': {\n"
            "        'web': {'driver': 'session', 'provider': 'users'},\n"
            "        'api': {'driver': 'sanctum', 'provider': 'users'},\n"
            "    },\n"
            "    'providers': {\n"
            "        'users': {'driver': 'model', 'model': env('AUTH_MODEL', 'app.Models.User')},\n"
            "    },\n"
            "    'passwords': {\n"
            "        'users': {'provider': 'users', 'table': 'password_reset_tokens', 'expire': 60, 'throttle': 60},\n"
            "    },\n"
            "    'password_timeout': 10800,\n"
            "}\n"
        ),
        "config/hashing.py": (
            "from venom import env\n\n"
            "# pbkdf2 needs nothing installed; bcrypt and argon2 come from venom-auth[bcrypt] / [argon2].\n"
            "config = {\n"
            "    'driver': env('HASH_DRIVER', 'pbkdf2'),\n"
            "    'pbkdf2': {'iterations': env('PBKDF2_ITERATIONS', 600000)},\n"
            "    'bcrypt': {'rounds': env('BCRYPT_ROUNDS', 12)},\n"
            "    'argon2': {'memory': 65536, 'threads': 1, 'time': 4},\n"
            "}\n"
        ),
        "config/session.py": (
            "from venom import env\n\n"
            "config = {\n"
            "    'driver': env('SESSION_DRIVER', 'file'),  # file, cookie, database or array\n"
            "    'lifetime': env('SESSION_LIFETIME', 120),\n"
            "    'expire_on_close': False,\n"
            "    'files': 'storage/framework/sessions',\n"
            "    'connection': env('SESSION_CONNECTION'),\n"
            "    'table': env('SESSION_TABLE', 'sessions'),\n"
            "    'lottery': [2, 100],\n"
            "    'cookie': env('SESSION_COOKIE'),\n"
            "    'path': '/',\n"
            "    'domain': env('SESSION_DOMAIN'),\n"
            "    'secure': env('SESSION_SECURE_COOKIE', False),\n"
            "    'http_only': True,\n"
            "    'same_site': 'lax',\n"
            "}\n"
        ),
        "config/services.py": (
            "from venom import env\n\n"
            "# Third-party credentials. Socialite reads its providers from here: Socialite.driver('github').\n"
            "config = {\n"
            "    'github': {\n"
            "        'client_id': env('GITHUB_CLIENT_ID'),\n"
            "        'client_secret': env('GITHUB_CLIENT_SECRET'),\n"
            "        'redirect': env('GITHUB_REDIRECT_URI', '/auth/github/callback'),\n"
            "    },\n"
            "    'google': {\n"
            "        'client_id': env('GOOGLE_CLIENT_ID'),\n"
            "        'client_secret': env('GOOGLE_CLIENT_SECRET'),\n"
            "        'redirect': env('GOOGLE_REDIRECT_URI', '/auth/google/callback'),\n"
            "    },\n"
            "}\n"
        ),
        "config/mail.py": (
            "from venom import env\n"
            "\n"
            "# Laravel's config/mail.php. MAIL_MAILER picks the mailer; log keeps every message in storage/logs.\n"
            "config = {\n"
            "    'default': env('MAIL_MAILER', 'log'),\n"
            "    'mailers': {\n"
            "        'smtp': {\n"
            "            'transport': 'smtp',\n"
            "            'host': env('MAIL_HOST', '127.0.0.1'),\n"
            "            'port': env('MAIL_PORT', 2525),\n"
            "            'encryption': env('MAIL_ENCRYPTION', 'tls'),\n"
            "            'username': env('MAIL_USERNAME'),\n"
            "            'password': env('MAIL_PASSWORD'),\n"
            "        },\n"
            "        'ses': {'transport': 'ses'},\n"
            "        'postmark': {'transport': 'postmark'},\n"
            "        'resend': {'transport': 'resend'},\n"
            "        'mailgun': {'transport': 'mailgun'},\n"
            "        'sendmail': {'transport': 'sendmail', 'path': env('MAIL_SENDMAIL_PATH', '/usr/sbin/sendmail -bs -i')},\n"
            "        'log': {'transport': 'log', 'channel': env('MAIL_LOG_CHANNEL')},\n"
            "        'array': {'transport': 'array'},\n"
            "        'failover': {'transport': 'failover', 'mailers': ['smtp', 'log']},\n"
            "        'roundrobin': {'transport': 'roundrobin', 'mailers': ['ses', 'postmark']},\n"
            "    },\n"
            "    'from': {\n"
            "        'address': env('MAIL_FROM_ADDRESS', 'hello@example.com'),\n"
            "        'name': env('MAIL_FROM_NAME', 'Example'),\n"
            "    },\n"
            "    # Markdown mail: the theme and where published components live (venom mail:publish)\n"
            "    'markdown': {'theme': 'default', 'paths': []},\n"
            "}\n"
        ),
        "config/database.py": (
            "from venom import env\n\n"
            "config = {\n"
            "    'default': env('DB_CONNECTION', 'sqlite'),\n"
            "    'connections': {\n"
            "        'sqlite': {\n"
            "            'driver': 'sqlite',\n"
            "            'database': env('DB_DATABASE', 'database/database.sqlite'),\n"
            "        },\n"
            "        'mysql': {\n"
            "            'driver': 'mysql',\n"
            "            'host': env('DB_HOST', '127.0.0.1'),\n"
            "            'port': env('DB_PORT', '3306'),\n"
            "            'database': env('DB_DATABASE', 'venom'),\n"
            "            'username': env('DB_USERNAME', 'root'),\n"
            "            'password': env('DB_PASSWORD', ''),\n"
            "        },\n"
            "        'mariadb': {\n"
            "            'driver': 'mariadb',\n"
            "            'host': env('DB_HOST', '127.0.0.1'),\n"
            "            'port': env('DB_PORT', '3306'),\n"
            "            'database': env('DB_DATABASE', 'venom'),\n"
            "            'username': env('DB_USERNAME', 'root'),\n"
            "            'password': env('DB_PASSWORD', ''),\n"
            "        },\n"
            "        'pgsql': {\n"
            "            'driver': 'pgsql',\n"
            "            'host': env('DB_HOST', '127.0.0.1'),\n"
            "            'port': env('DB_PORT', '5432'),\n"
            "            'database': env('DB_DATABASE', 'venom'),\n"
            "            'username': env('DB_USERNAME', 'postgres'),\n"
            "            'password': env('DB_PASSWORD', ''),\n"
            "        },\n"
            "        'sqlsrv': {\n"
            "            'driver': 'sqlsrv',\n"
            "            'host': env('DB_HOST', '127.0.0.1'),\n"
            "            'port': env('DB_PORT', '1433'),\n"
            "            'database': env('DB_DATABASE', 'venom'),\n"
            "            'username': env('DB_USERNAME', 'sa'),\n"
            "            'password': env('DB_PASSWORD', ''),\n"
            "        },\n"
            "    },\n"
            "}\n"
        ),
        "config/logging.py": (
            "from venom import env\n\n"
            "config = {\n"
            "    'default': env('LOG_CHANNEL', 'stack'),\n"
            "    'channels': {\n"
            "        'stack': {'driver': 'stack', 'channels': ['single']},\n"
            "        'single': {'driver': 'single', 'path': 'storage/logs/venom.log', 'level': env('LOG_LEVEL', 'debug')},\n"
            "    },\n"
            "}\n"
        ),
        "database/__init__.py": "\"\"\"Migrations, factories and seeders.\"\"\"\n",
        "database/factories/__init__.py": (
            "\"\"\"Model factories: fake records for seeders and tests. User.factory() finds UserFactory here.\n\n"
            "Create one with `venom make:factory PostFactory`.\n\"\"\"\n"
        ),
        "database/factories/UserFactory.py": USER_FACTORY,
        "database/migrations/.gitkeep": "",
        "database/migrations/0001_01_01_000000_create_users_table.py": (
            "from venomorm import Migration, Schema\n\n\n"
            "class CreateUsersTable(Migration):\n"
            "    def up(this):\n"
            "        with Schema.create('users') as table:\n"
            "            table.id()\n"
            "            table.string('name')\n"
            "            table.string('email').unique()\n"
            "            table.timestamp('email_verified_at').nullable()\n"
            "            table.string('password')\n"
            "            table.rememberToken()\n"
            "            table.timestamps()\n\n"
            "        with Schema.create('password_reset_tokens') as table:\n"
            "            table.string('email').primary()\n"
            "            table.string('token')\n"
            "            table.timestamp('created_at').nullable()\n\n"
            "        with Schema.create('sessions') as table:\n"
            "            table.string('id').primary()\n"
            "            table.unsignedBigInteger('user_id').nullable().index()\n"
            "            table.string('ip_address', 45).nullable()\n"
            "            table.text('user_agent').nullable()\n"
            "            table.longText('payload')\n"
            "            table.integer('last_activity').index()\n\n"
            "    def down(this):\n"
            "        Schema.dropIfExists('sessions')\n"
            "        Schema.dropIfExists('password_reset_tokens')\n"
            "        Schema.dropIfExists('users')\n"
        ),
        "database/seeders/__init__.py": "\"\"\"Seeders fill the database with data. Run them with `venom db:seed`.\"\"\"\n",
        "database/seeders/DatabaseSeeder.py": DATABASE_SEEDER,
        "config/cache.py": CACHE_CONFIG,
        "config/queue.py": QUEUE_CONFIG,
        "config/filesystems.py": FILESYSTEMS_CONFIG,
        "lang/en/messages.py": LANG_MESSAGES,
        "database/.gitignore": "*.sqlite\n*.sqlite-journal\n",
        "public/__init__.py": "\"\"\"The web root. index.py is the entry point; every other file here is served as it is.\"\"\"\n",
        "public/index.py": (
            "\"\"\"The HTTP entry point, like Laravel's public/index.php.\n\n"
            "    app          ASGI, for uvicorn: uvicorn public.index:app\n"
            "    application  WSGI, for Apache mod_wsgi, Passenger and gunicorn\n"
            "\"\"\"\n\n"
            "from bootstrap.app import app as venomApp\n\n"
            "app = venomApp.asgi()\n"
            "application = venomApp.wsgi()\n"
        ),
        "public/favicon.ico": "",
        "passenger_wsgi.py": (
            "\"\"\"Entry point for Passenger: cPanel's \"Setup Python App\", Plesk and Apache with Passenger.\n\n"
            "Point the hosting panel's Python app at this folder; Passenger imports `application` from here.\n"
            "Plain Apache without Passenger: run `venom install:apache` on the server instead.\n"
            "\"\"\"\n\n"
            "import sys\n"
            "from pathlib import Path\n\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent))\n\n"
            "from public.index import application  # noqa: E402\n"
        ),
        ".vscode/settings.json": (
            "{\n"
            f"    \"python.defaultInterpreterPath\": \"${{workspaceFolder}}/{_venvInterpreter()}\"\n"
            "}\n"
        ),
        "public/robots.txt": "User-agent: *\nDisallow:\n",
        "resources/css/app.css": APP_CSS,
        "resources/js/app.js": APP_JS,
        "package.json": PACKAGE_JSON,
        "vite.config.js": VITE_CONFIG,
        "resources/views/welcome.fang.html": (
            "<!doctype html>\n<html lang=\"en\">\n<head>\n  <meta charset=\"utf-8\">\n"
            "  <title>{{ $appName }}</title>\n</head>\n<body>\n"
            "  <h1>{{ $appName }}</h1>\n  <p>Your Venom app is running.</p>\n</body>\n</html>\n"
        ),
        "routes/__init__.py": "\"\"\"Routes: web.py for pages, api.py for /api, console.py for closure commands and the schedule.\"\"\"\n",
        "routes/web.py": (
            "from venom import Route, view\n\n\n"
            "@Route.get('/')\n"
            "def welcome():\n"
            "    return view('welcome')\n"
        ),
        "routes/api.py": (
            "from venom import Route\n\n"
            "# Every route in this file is prefixed with /api and uses the api middleware group.\n\n\n"
            "@Route.get('/ping')\n"
            "def ping():\n"
            "    return {'pong': True}\n"
        ),
        "routes/console.py": (
            "from venom import Artisan\n\n\n"
            "# Closure commands. Class-based ones live in app/Console/Commands (venom make:command).\n"
            "@Artisan.command('inspire')\n"
            "def inspire(command):\n"
            "    command.comment('Simplicity is the ultimate sophistication.')\n\n\n"
            "# Scheduled tasks run when cron calls `venom schedule:run` once a minute\n"
            "# (or while `venom schedule:work` is running in development). Uncomment to try:\n"
            "#\n"
            "# from venom import Schedule\n"
            "#\n"
            "# Schedule.command('inspire').hourly()\n"
        ),
        "storage/app/.gitignore": "*\n!public/\n!.gitignore\n",
        "storage/app/public/.gitignore": "*\n!.gitignore\n",
        "storage/framework/cache/.gitignore": "*\n!.gitignore\n",
        "storage/framework/sessions/.gitignore": "*\n!.gitignore\n",
        "storage/framework/views/.gitignore": "*\n!.gitignore\n",
        "storage/logs/.gitignore": "*\n!.gitignore\n",
        "tests/__init__.py": "\"\"\"Tests, run with `pytest`. Feature/ tests make requests to the app; Unit/ tests check one piece alone.\"\"\"\n",
        "tests/Feature/__init__.py": "\"\"\"Feature tests: requests to the application and the responses it gives.\"\"\"\n",
        "tests/Feature/ExampleTest.py": (
            "from venom.testing import TestCase\n\n\n"
            "class ExampleTest(TestCase):\n"
            "    def test_the_application_returns_a_successful_response(this):\n"
            "        response = this.get('/')\n"
            "        response.assertStatus(200)\n"
        ),
        "tests/Unit/__init__.py": "\"\"\"Unit tests: one class or function at a time.\"\"\"\n",
        "tests/Unit/ExampleTest.py": (
            "from venom.testing import TestCase\n\n\n"
            "class ExampleTest(TestCase):\n"
            "    def test_that_true_is_true(this):\n"
            "        this.assertTrue(True)\n"
        ),
    }
    for relativePath, content in files.items():
        path = target / relativePath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
