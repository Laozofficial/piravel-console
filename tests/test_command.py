import io

import pytest

from piravel_console import Application, Command
from piravel_console.command import CommandError
from piravel_console.output import Output


class Greet(Command):
    signature = "greet {name} {--shout} {--t|times=1} {--tag=*}"
    description = "Say hello"

    def handle(this):
        text = f"Hello, {this.argument('name')}"
        if this.option("shout"):
            text = text.upper()
        for _ in range(int(this.option("times"))):
            this.line(text)
        for tag in this.option("tag"):
            this.line(f"#{tag}")


def app():
    out = io.StringIO()
    err = io.StringIO()
    a = Application("Test", "9.9", Output(out, err, color=False))
    a._discovered = True
    a.add(Greet)
    return a, out, err


def test_runs_with_arguments_and_options():
    a, out, _ = app()
    assert a.run(["greet", "Ada", "--shout", "-t", "2", "--tag=x", "--tag", "y"]) == 0
    assert out.getvalue() == "HELLO, ADA\nHELLO, ADA\n#x\n#y\n"


def test_missing_argument_is_a_friendly_error():
    a, _, err = app()
    assert a.run(["greet"]) == 1
    assert 'missing: "name"' in err.getvalue()


def test_unknown_option_suggests():
    a, _, err = app()
    assert a.run(["greet", "Ada", "--shuot"]) == 1
    assert 'Did you mean "--shout"' in err.getvalue()


def test_unknown_command_suggests():
    a, _, err = app()
    assert a.run(["gret"]) == 1
    assert "greet" in err.getvalue()


def test_list_and_version_and_help():
    a, out, _ = app()
    assert a.run([]) == 0
    assert "greet" in out.getvalue() and "Say hello" in out.getvalue()
    out.truncate(0); out.seek(0)
    assert a.run(["--version"]) == 0
    assert out.getvalue().strip() == "Test 9.9"
    out.truncate(0); out.seek(0)
    assert a.run(["greet", "--help"]) == 0
    assert "-t, --times" in out.getvalue() and "<name>" in out.getvalue()


def test_call_between_commands():
    class Outer(Command):
        signature = "outer"

        def handle(this):
            return this.call("greet", ["Bob"])

    a, out, _ = app()
    a.add(Outer)
    assert a.run(["outer"]) == 0
    assert out.getvalue() == "Hello, Bob\n"


def test_table():
    out = io.StringIO()
    Output(out, color=False).table(["Name", "Age"], [["Ada", 36], ["Bob", 7]])
    assert "| Ada  | 36  |" in out.getvalue()


def test_command_without_signature_is_rejected():
    class Bad(Command):
        pass

    with pytest.raises(ValueError):
        Bad()


def test_fail_raises_command_error():
    class Failing(Command):
        signature = "failing"

        def handle(this):
            this.fail("nope")

    with pytest.raises(CommandError):
        Failing().run([])
