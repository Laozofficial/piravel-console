import io
import json
import re

from venom_console import Application
from venom_console.commands.new import NewCommand
from venom_console.output import Output


def make():
    out, err = io.StringIO(), io.StringIO()
    a = Application("Test", "0", Output(out, err, color=False))
    a._discovered = True
    a.add(NewCommand)
    return a, out, err


def test_new_writes_the_skeleton(tmp_path):
    a, out, _ = make()
    code = a.run(["new", "blog", "--path", str(tmp_path), "--no-install", "--no-git"])
    assert code == 0
    root = tmp_path / "blog"
    expected = [
        "app/Http/Controllers/Controller.py", "app/Http/Middleware/__init__.py", "app/Models/__init__.py",
        "app/Providers/AppServiceProvider.py", "bootstrap/app.py", "bootstrap/providers.py",
        "config/app.py", "config/database.py", "config/auth.py", "config/session.py", "config/hashing.py",
        "config/services.py", "app/Models/User.py", "database/migrations/.gitkeep",
        "database/migrations/0001_01_01_000000_create_users_table.py",
        "database/seeders/DatabaseSeeder.py", "public/index.py", "resources/views/welcome.fang.html",
        "routes/web.py", "routes/api.py", "routes/console.py", "storage/logs/.gitignore",
        "tests/Feature/ExampleTest.py", "tests/Unit/ExampleTest.py", ".env", ".env.example", "pyproject.toml",
        "package.json", "vite.config.js", "resources/css/app.css", "resources/js/app.js",
    ]
    for relativePath in expected:
        assert (root / relativePath).exists(), relativePath
    assert "APP_NAME=blog" in (root / ".env").read_text()
    assert re.search(r"^APP_KEY=base64:[A-Za-z0-9+/=]{40,}$", (root / ".env").read_text(), re.MULTILINE)
    assert "class User(HasFactory, Model, Authenticatable" in (root / "app/Models/User.py").read_text()
    assert "cd blog" in out.getvalue()
    # Vite is ready to use: the build goes where @vite looks for it, and neither it nor node_modules is committed
    viteConfig = (root / "vite.config.js").read_text()
    assert "outDir: 'public/build'" in viteConfig and "manifest: 'manifest.json'" in viteConfig
    assert "path.resolve('public/hot')" in viteConfig
    assert json.loads((root / "package.json").read_text())["scripts"] == {"dev": "vite", "build": "vite build"}
    ignored = (root / ".gitignore").read_text().splitlines()
    assert {"node_modules/", "public/build/", "public/hot"} <= set(ignored)


def test_new_refuses_a_non_empty_folder(tmp_path):
    (tmp_path / "blog").mkdir()
    (tmp_path / "blog" / "x").write_text("x")
    a, _, err = make()
    assert a.run(["new", "blog", "--path", str(tmp_path), "--no-install", "--no-git"]) == 1
    assert "--force" in err.getvalue()


def test_new_rejects_bad_names(tmp_path):
    a, _, err = make()
    assert a.run(["new", "9lives", "--path", str(tmp_path), "--no-install", "--no-git"]) == 1
    assert "not a valid project name" in err.getvalue()


def test_new_database_option_writes_env_and_dependency(tmp_path):
    a, out, err = make()
    code = a.run(["new", "shop", "--path", str(tmp_path), "--database", "mysql", "--no-install", "--no-git"])
    assert code == 0
    env = (tmp_path / "shop" / ".env").read_text()
    assert "DB_CONNECTION=mysql" in env and "DB_PORT=3306" in env and "DB_DATABASE=shop" in env
    assert 'dependencies = ["venom-framework>=0.0.15,<0.1", "venom-orm[mysql]>=0.0.7,<0.1"]' in (tmp_path / "shop" / "pyproject.toml").read_text()
    assert "'mariadb': {" in (tmp_path / "shop" / "config" / "database.py").read_text()


def test_new_database_option_accepts_sql_server(tmp_path):
    a, out, err = make()
    code = a.run(["new", "shop", "--path", str(tmp_path), "--database", "sqlsrv", "--no-install", "--no-git"])
    assert code == 0
    assert "Database: SQL Server" in out.getvalue()
    env = (tmp_path / "shop" / ".env").read_text()
    assert "DB_CONNECTION=sqlsrv" in env and "DB_PORT=1433" in env and "DB_USERNAME=sa" in env
    assert "DB_PORT=1433" in (tmp_path / "shop" / ".env.example").read_text()
    # The sqlsrv extra arrived in VenomORM 0.0.8, so the app asks for at least that
    assert 'dependencies = ["venom-framework>=0.0.15,<0.1", "venom-orm[sqlsrv]>=0.0.8,<0.1"]' in (tmp_path / "shop" / "pyproject.toml").read_text()
    database = (tmp_path / "shop" / "config" / "database.py").read_text()
    assert "'driver': 'sqlsrv'," in database and "env('DB_PORT', '1433')" in database


def test_new_offers_sql_server_when_it_asks(tmp_path, monkeypatch):
    import sys

    a, out, err = make()
    monkeypatch.setattr(sys, "stdin", io.StringIO("4\n"))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    assert a.run(["new", "shop", "--path", str(tmp_path), "--no-install", "--no-git"]) == 0
    assert "[4] SQL Server" in out.getvalue()
    assert "DB_CONNECTION=sqlsrv" in (tmp_path / "shop" / ".env").read_text()


def test_new_defaults_to_sqlite_without_a_terminal(tmp_path):
    a, out, err = make()
    assert a.run(["new", "notes", "--path", str(tmp_path), "--no-install", "--no-git"]) == 0
    env = (tmp_path / "notes" / ".env").read_text()
    assert "DB_CONNECTION=sqlite" in env and "DB_HOST" not in env
    assert 'dependencies = ["venom-framework>=0.0.15,<0.1", "venom-orm>=0.0.7,<0.1"]' in (tmp_path / "notes" / "pyproject.toml").read_text()


def test_new_rejects_an_unknown_database(tmp_path):
    a, out, err = make()
    assert a.run(["new", "shop", "--path", str(tmp_path), "--database", "oracle", "--no-install", "--no-git"]) == 1
    assert "sqlite, mysql, mariadb, pgsql, sqlsrv" in err.getvalue()


def test_new_skeleton_reads_like_a_laravel_app(tmp_path):
    a, _out, _err = make()
    assert a.run(["new", "shop", "--path", str(tmp_path), "--no-install", "--no-git"]) == 0
    root = tmp_path / "shop"
    web = (root / "routes/web.py").read_text()
    assert "@Route.get('/')\ndef welcome():\n    return view('welcome')" in web
    assert "lambda" not in web
    console = (root / "routes/console.py").read_text()
    # Nothing is imported that the file does not use
    assert console.startswith("from venom import Artisan\n") and "@Artisan.command('inspire')" in console
    # No package file is left blank: each one says what its folder is for
    for packageFile in root.rglob("__init__.py"):
        assert packageFile.read_text().strip(), packageFile
    for relativePath in ["config/cache.py", "config/queue.py", "config/filesystems.py", "lang/en/messages.py",
                         "passenger_wsgi.py", ".vscode/settings.json"]:
        assert (root / relativePath).exists(), relativePath
    # Laravel ships a UserFactory and a seeder that uses it
    assert "class UserFactory(Factory):" in (root / "database/factories/UserFactory.py").read_text()
    assert "User.factory().create({" in (root / "database/seeders/DatabaseSeeder.py").read_text()
    user = (root / "app/Models/User.py").read_text()
    assert "class User(HasFactory, Model" in user and "#     return this.hasMany('Post')" in user
    index = (root / "public/index.py").read_text()
    assert "app = venomApp.asgi()" in index and "application = venomApp.wsgi()" in index


def test_github_requirements_keep_the_database_extra():
    from venom_console.commands.new import _githubRequirements

    sqlite = _githubRequirements("sqlite")
    assert sqlite[-1] == "venom-framework @ git+https://github.com/Laozofficial/venom.git@0.x"
    mysql = _githubRequirements("mysql")
    assert "venom-framework @ git+https://github.com/Laozofficial/venom.git@0.x" in mysql
    assert "venom-orm[mysql] @ git+https://github.com/Laozofficial/venom-orm.git@0.x" in mysql
    assert "venom-orm[sqlsrv] @ git+https://github.com/Laozofficial/venom-orm.git@0.x" in _githubRequirements("sqlsrv")


def test_new_documents_the_paths_table_with_every_folder_left_at_its_default(tmp_path):
    import tomllib

    a, out, err = make()
    assert a.run(["new", "blog", "--path", str(tmp_path), "--no-install", "--no-git"]) == 0
    source = (tmp_path / "blog" / "pyproject.toml").read_text()
    assert '# models = "app/Models"' in source and '# migrations = "database/migrations"' in source
    assert tomllib.loads(source)["tool"]["venom"]["paths"] == {}
