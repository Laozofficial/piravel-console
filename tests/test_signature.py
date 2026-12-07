import pytest

from piravel_console import Signature


def test_parses_name_arguments_and_options():
    s = Signature.parse("make:model {name} {--m|migration : Also make a migration} {--table=} {--seed=users}")
    assert s.name == "make:model"
    assert [a.name for a in s.arguments] == ["name"]
    m = s.option("migration")
    assert m.shortcut == "m" and m.acceptsValue is False and m.description == "Also make a migration"
    assert s.option("table").acceptsValue and s.option("table").default is None
    assert s.option("seed").default == "users"


def test_argument_variants():
    s = Signature.parse("cmd {a} {b?} {c=3} {d*}")
    a, b, c, d = s.arguments
    assert not a.optional
    assert b.optional and b.default is None
    assert c.optional and c.default == "3"
    assert d.array and not d.optional


def test_array_option():
    s = Signature.parse("cmd {--tag=*}")
    assert s.option("tag").array and s.option("tag").default == []


def test_usage_line():
    assert Signature.parse("cmd {a} {b?} {--x}").usage() == "cmd [options] <a> [<b>]"


def test_rejects_empty():
    with pytest.raises(ValueError):
        Signature.parse("   ")
