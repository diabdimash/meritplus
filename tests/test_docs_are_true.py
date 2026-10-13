"""
The documentation names only paths that exist.

README.md described a `modules/disposition/` directory, a `ui/pages/` and a
`ui/components/` for about as long as none of them existed. So did
ARCHITECTURE.md, PROJECT_OVERVIEW.md and PROJECT_SUMMARY.md, all four frozen
on the same day in August.

The cost was not that they were untidy. It was that anybody orienting
themselves -- a new person, or the same person after three months away --
read them first and formed a wrong model of the app, then went looking for
the structure they had just been promised and concluded the codebase was
disorganised. It is not especially disorganised. It was being described by
documents nobody had run.

Prose cannot be type-checked, but a path can be opened. So every directory
these documents point at has to be there.
"""
import re

import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: The documents that describe the shape of the app, as opposed to the ones
#: that describe the business (CONTEXT.md) or the outside world.
DOCS = sorted(p for p in ROOT.glob('*.md'))

#: A path in prose: `features/cos/page.py`, or modules/ in a tree drawing.
#: Only ones naming a directory this repo owns, so URLs and pip packages and
#: Merit's own endpoints are left alone.
OURS = ('config', 'core', 'domain', 'ui', 'features', 'tests', 'templates',
        'cos_templates', 'docs', 'outputs', 'modules', 'src', 'app')
PATH = re.compile(
    r'(?<![\w./-])(' + '|'.join(OURS) + r')/([\w./-]*)'
)

#: Written about rather than pointed at: a tree drawing's comment column, a
#: path inside the container, a thing the app creates when it runs.
FORGIVEN = (
    '/data', '/app', '/tmp', '/usr',
    'outputs/',          # made at startup, absent in a fresh checkout
    'config/sites.json', 'config/credentials.json', 'config/cos_codes.json',
)


def named_in(text: str):
    """Every repo path a document points at, with the line it is on."""
    for number, line in enumerate(text.splitlines(), start=1):
        # Skip the body of a fenced block only when it is a shell command;
        # a tree drawing is exactly where the stale paths lived.
        for found in PATH.finditer(line):
            whole = found.group(0).rstrip('/.,;:`)*')
            if any(whole.startswith(ok) for ok in FORGIVEN):
                continue
            yield number, whole


@pytest.mark.parametrize('doc', DOCS, ids=lambda p: p.name)
def test_every_path_a_document_names_is_really_there(doc):
    missing = []
    for number, named in named_in(doc.read_text(encoding='utf-8')):
        target = ROOT / named
        if not target.exists():
            # A path with no extension may be a directory described loosely,
            # e.g. "features/" -- still has to exist.
            missing.append(f'{doc.name}:{number} names {named}')
    assert not missing, (
        'documentation pointing at things that are not there:\n  '
        + '\n  '.join(missing))


def test_the_readme_describes_the_layers_that_exist():
    """
    The four it names are the four directories, and no others are claimed.
    """
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    for layer in ('domain/', 'core/', 'ui/', 'features/'):
        assert layer in text, f'README does not mention {layer}'
        assert (ROOT / layer.rstrip('/')).is_dir()
    for gone in ('modules/', 'ui/pages/', 'ui/components/'):
        assert gone not in text, f'README still describes {gone}'


def test_the_readme_sends_people_to_the_glossary():
    """
    The terms in CONTEXT.md are what the code is written in, and reading it
    first saves more time than anything else in the README.
    """
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert 'CONTEXT.md' in text
    assert (ROOT / 'CONTEXT.md').exists()


def test_the_way_in_is_the_one_the_readme_gives():
    """It said `python run.py` for a while after run.py was a thing."""
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    for command in re.findall(r'python (\S+\.py)', text):
        assert (ROOT / command).exists(), f'README runs {command}, which is gone'
