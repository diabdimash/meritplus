"""
Anything started as a task must enter a slot before it touches `ui`.

NiceGUI finds the client through whichever slot is current, and a slot is only
current inside a `with`. The slot stack is a list the page build pushes to and
pops from, so a task that runs after the build finds it empty and every `ui`
call in it raises "the slot stack for this task is empty".

This has now been written wrong four times -- in `_probe`, in `_open_record`,
in `keep_learning`, and in the photograph viewer's `draw`. Each time it passed
every test and the import check and only failed in front of somebody using it,
because nothing that runs at build time can see it. So the rule is checked
here instead of remembered: a coroutine handed to `create_task` must contain a
`with`, which is the only way it can get a slot.
"""

import ast
import pathlib

import pytest

#: The calls that start work in a task of its own.
STARTERS = ('create_task', 'create', 'step_task')

#: riser_facts.py was here while it held `step_task`. That moved to
#: ui/tasks.py, which two features start work through now, and a module
#: holding only the starter has no coroutine of its own to check -- the
#: files that hand it one are the ones worth watching.
WATCHED = ('features/analytics/record_view.py',
           'ui/photos.py',
           'features/analytics/page.py')


def module(path: str) -> ast.Module:
    return ast.parse(pathlib.Path(path).read_text(encoding='utf-8'))


def started_names(tree: ast.Module):
    """The coroutine names handed to a task starter, however it is spelt."""
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        called = node.func
        name = (called.attr if isinstance(called, ast.Attribute)
                else called.id if isinstance(called, ast.Name) else '')
        if name not in STARTERS:
            continue
        for arg in node.args:
            inner = arg.func if isinstance(arg, ast.Call) else arg
            if isinstance(inner, ast.Name):
                names.add(inner.id)
            elif isinstance(inner, ast.Attribute):
                names.add(inner.attr)
    return names


def touches_ui(fn) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == 'ui':
                return True
    return False


def enters_a_slot(fn) -> bool:
    return any(isinstance(node, (ast.With, ast.AsyncWith))
               for node in ast.walk(fn))


@pytest.mark.parametrize('path', WATCHED)
def test_work_started_in_a_task_enters_a_slot(path):
    tree = module(path)
    wanted = started_names(tree)
    assert wanted, f'no tasks started in {path}; has the pattern moved?'

    guilty = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name not in wanted or not touches_ui(node):
            continue
        if not enters_a_slot(node):
            guilty.append(f'{path}:{node.lineno} {node.name}')

    assert not guilty, (
        'started as a task, uses `ui`, and never enters a slot -- this raises '
        '"the slot stack for this task is empty" the moment somebody uses it:\n'
        + '\n'.join(guilty))


def test_the_check_would_catch_the_bug_it_was_written_for():
    """A guard that cannot fail is not a guard."""
    tree = ast.parse(
        'async def draw():\n'
        '    ui.run_javascript("x")\n'
        'background_tasks.create(draw())\n')
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.AsyncFunctionDef))

    assert 'draw' in started_names(tree)
    assert touches_ui(fn)
    assert not enters_a_slot(fn)
