import io

from piravel_console import Application
from piravel_console.commands.new import NewCommand
from piravel_console.output import Output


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
    for rel in ["routes/web.py", "routes/api.py", "app/controllers/__init__.py", ".env", "pyproject.toml",
                "resources/views/welcome.blade.html"]:
        assert (root / rel).exists(), rel
    assert "APP_NAME=blog" in (root / ".env").read_text()
    assert "cd blog" in out.getvalue()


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
