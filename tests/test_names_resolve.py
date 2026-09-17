"""
Every global name a function reads is a name its module has.

This exists because of one line. `long_date` moved out of record_view into
the window frame it belongs to, five callers stayed behind, and the suite
could not see it: a NameError inside a click handler is a runtime fault,
and none of the nineteen hundred tests opened that record. It was found by
somebody opening a joint.

Import errors are caught by importing. A missing attribute on a module is
caught the same way. A bare global read inside a function body is caught by
neither, and moving code between modules is exactly what produces them.

The scope analysis is `symtable`'s, from the standard library, and not
mine. A hand-rolled walk over the AST was tried first and reported four
hundred and sixty-six names, of which five were real: it had no idea that
a nested function reads `state` from the function around it. symtable
already knows, because it is what the compiler uses.
"""

import builtins
import pathlib
import symtable

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
WHERE = ('features', 'ui', 'core', 'domain')

#: Names the compiler resolves without the module declaring them.
GIVEN = set(dir(builtins)) | {
    '__file__', '__name__', '__doc__', '__package__', '__spec__',
    '__loader__', '__builtins__', '__debug__', '__path__',
    # Written by the class machinery rather than by the class.
    '__class__', '__qualname__', '__module__',
}


def _scopes(table):
    """This scope and every one inside it."""
    yield table
    for child in table.get_children():
        yield from _scopes(child)


def missing_names(path: pathlib.Path):
    """
    Global names read in this module that the module does not bind.

    `is_global()` is symtable's answer to "this name is not local here and
    not free from an enclosing function either" -- which is exactly a read
    that has to resolve at module level or in builtins.
    """
    source = path.read_text(encoding='utf-8')
    top = symtable.symtable(source, str(path), 'exec')
    held = {name for name in top.get_identifiers()
            if top.lookup(name).is_assigned()
            or top.lookup(name).is_imported()
            or top.lookup(name).is_namespace()}
    out = set()
    for scope in _scopes(top):
        for symbol in scope.get_symbols():
            name = symbol.get_name()
            if name in held or name in GIVEN:
                continue
            if not symbol.is_referenced():
                continue
            if scope is top:
                # A module-level read of something never bound here. Almost
                # always a name the module means to take from elsewhere and
                # would fail on import, so it is left to importing.
                continue
            if symbol.is_global() and not symbol.is_assigned():
                out.add((name, scope.get_name()))
    return sorted(out)


MODULES = sorted(path for where in WHERE
                 for path in (ROOT / where).rglob('*.py')
                 if '__pycache__' not in path.parts)


def test_there_are_modules_to_check():
    """Guard the guard: a glob that matches nothing passes everything."""
    assert len(MODULES) > 40


def test_the_check_would_have_caught_the_line_that_caused_it():
    """
    A function reading a name its module does not have, which is what five
    call sites in record_view were left doing.
    """
    import tempfile
    source = (
        'def head(record):\n'
        '    return long_date(record.started)\n'
    )
    with tempfile.TemporaryDirectory() as where:
        path = pathlib.Path(where) / 'stranded.py'
        path.write_text(source, encoding='utf-8')
        assert missing_names(path) == [('long_date', 'head')]


def test_a_name_read_from_the_function_around_it_is_not_reported():
    """
    The reason the first attempt at this was useless. Every page in this
    app is written as an outer function holding inner ones that read its
    state.
    """
    import tempfile
    source = (
        'def page(state):\n'
        '    def go():\n'
        '        return state["rows"]\n'
        '    return go\n'
    )
    with tempfile.TemporaryDirectory() as where:
        path = pathlib.Path(where) / 'closure.py'
        path.write_text(source, encoding='utf-8')
        assert missing_names(path) == []


@pytest.mark.parametrize('path', MODULES,
                         ids=[str(p.relative_to(ROOT)).replace('\\', '/')
                              for p in MODULES])
def test_every_global_a_function_reads_is_one_its_module_has(path):
    missing = missing_names(path)
    said = ', '.join(f'{name} (in {where})' for name, where in missing)
    assert not missing, (
        f'{path.relative_to(ROOT)} reads names it does not have: {said}. '
        'Something was moved and its callers were left behind.')
