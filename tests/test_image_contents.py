"""
What a docker build takes from the directory it is run in.

The Dockerfile copies everything (COPY . .), so .dockerignore is the whole of
what keeps somebody's working state out of an image built on their machine:
the codes and roster in config/, browser storage with email addresses in
.nicegui/, logs, a .env.local. And it must not keep out what the app needs.

The matcher here is Docker's rules as far as this file uses them: patterns
are relative to the context root, `*` stops at a slash, `**/` matches any
number of directories, a pattern that matches a directory excludes what is
inside it, and the last matching line wins, `!` lines re-including.
"""

import re
import subprocess

import pytest

from config.settings import Settings

ROOT = Settings.BASE_DIR


def _regex(pattern: str) -> re.Pattern:
    out, i = '', 0
    while i < len(pattern):
        if pattern.startswith('**/', i):
            out, i = out + '(?:.*/)?', i + 3
        elif pattern.startswith('**', i):
            out, i = out + '.*', i + 2
        elif pattern[i] == '*':
            out, i = out + '[^/]*', i + 1
        elif pattern[i] == '?':
            out, i = out + '[^/]', i + 1
        elif pattern[i] == '[':
            end = pattern.index(']', i)
            out, i = out + pattern[i:end + 1], end + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + '$')


def _rules():
    rules = []
    for line in (ROOT / '.dockerignore').read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        keep = line.startswith('!')
        rules.append((keep, _regex(line.lstrip('!').rstrip('/'))))
    return rules


def excluded(path: str) -> bool:
    parts = path.split('/')
    candidates = ['/'.join(parts[:n]) for n in range(1, len(parts) + 1)]
    verdict = False
    for keep, rule in _rules():
        if any(rule.match(c) for c in candidates):
            verdict = not keep
    return verdict


@pytest.mark.parametrize('path', [
    'config/credentials.json', 'config/sites.json', 'config/cos_codes.json',
    'config/reports.json', 'config/riser_shapes.json',
    'config/hidden_templates.json', 'config/cos_templates/Mine.docx',
    'config/anything_a_new_feature_saves.json',
    '.env', '.env.local', '.env.production',
    '.nicegui/storage-user-0123.json',
    'analytics_probe.log', 'outputs/logs/riser_suite.log', 'core/stray.log',
    'outputs/report.xlsx', 'temp_databooks/book.pdf',
    '.claude/worktrees/agent/main.py', '.claude/settings.json',
    'features/__pycache__/page.cpython-312.pyc',
    'cos_templates/~$COS.docx', 'templates/~$HMHtemplate.xlsx',
    'tests/test_domain.py', '.git/config',
])
def test_kept_out_of_the_image(path):
    assert excluded(path), path


@pytest.mark.parametrize('path', [
    'main.py', 'requirements.txt', 'README.md',
    'config/__init__.py', 'config/settings.py',
    'templates/HMHtemplate.xlsx',
    'templates/CVD Riser Joint Disposition Auto Version DA.xlsx',
    'cos_templates/COS.docx', 'domain/catalogs.json',
])
def test_what_the_app_needs_is_in_the_image(path):
    assert not excluded(path), path


def test_every_tracked_source_file_is_in_the_image():
    tracked = subprocess.run(['git', 'ls-files'], capture_output=True,
                             text=True, cwd=ROOT).stdout.split('\n')
    needed = [p for p in tracked if p and not p.startswith(('tests/', 'docs/'))
              and not p.endswith('.md') and p != 'cos_templates/Test1.xlsx'
              and not p.startswith(('.', 'outputs/'))]
    assert needed, 'git ls-files listed nothing'
    assert [p for p in needed if excluded(p)] == []
    for runtime in (Settings.TEMPLATE_FILE, Settings.HMH_TEMPLATE_FILE):
        assert not excluded(runtime.relative_to(ROOT).as_posix())


# -- what the image installs ----------------------------------------------

def _requirements(name):
    lines = (ROOT / name).read_text(encoding='utf-8').splitlines()
    return [line.split('#')[0].strip() for line in lines
            if line.split('#')[0].strip()]


def test_the_image_installs_no_test_tools():
    installed = ' '.join(_requirements('requirements.txt')).lower()
    for tool in ('pytest', 'reportlab'):
        assert tool not in installed, tool


def test_every_requirement_is_pinned_and_pywin32_only_on_windows():
    for line in _requirements('requirements.txt'):
        assert '==' in line, f'{line} is not pinned'
    pywin32 = [line for line in _requirements('requirements.txt')
               if line.lower().startswith('pywin32')]
    assert pywin32 and 'sys_platform == "win32"' in pywin32[0]


def test_the_test_requirements_carry_the_app_and_the_tools():
    dev = _requirements('requirements-dev.txt')
    assert '-r requirements.txt' in dev
    assert any(line.startswith('pytest==') for line in dev)
    assert any(line.startswith('reportlab==') for line in dev)
    assert 'pip install -r requirements-dev.txt' in (
        ROOT / 'README.md').read_text(encoding='utf-8')
