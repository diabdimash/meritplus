"""
The browser half of this page is a Python string, and nothing else checks it.

Everything the NDT page does in the browser -- the drop well, the filters, the
whole upload run -- lives in `report.WIRING` as text. A stray bracket there is
a page that loads, draws, and does nothing at all when anybody clicks: no
traceback, no failing test, and the fault looks like the server not answering.

These are cheap and they only say the code parses. What it does is tested by
the handlers it emits to.
"""

import re
import shutil
import subprocess

import pytest

from features.ndt import report

NODE = shutil.which('node')


def as_javascript(text: str) -> str:
    """The wiring without the <script> tags it is served inside."""
    return re.sub(r'</?script[^>]*>', '', text)


@pytest.mark.skipif(NODE is None, reason='node is not installed here')
def test_the_wiring_parses_as_javascript(tmp_path):
    """
    Parsed by a real engine rather than by eye. This is the check that was
    missing when the whole upload runner was rewritten twice.
    """
    where = tmp_path / 'wiring.js'
    where.write_text(as_javascript(report.WIRING), encoding='utf-8')
    done = subprocess.run([NODE, '--check', str(where)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_the_wiring_is_served_inside_one_script_tag():
    assert report.WIRING.count('<script') == 1
    assert report.WIRING.count('</script>') == 1


def test_the_upload_can_say_how_far_a_single_file_has_got():
    """
    fetch cannot report how much of a request body has gone, so a campaign of
    one file had no progress at all: the line read "Starting" for the whole
    upload and then jumped to done, which reads as a tool that has hung.

    Named here because it is the reason for the XHR, and an XHR is otherwise
    the odd choice in a file that uses fetch everywhere else.
    """
    assert 'xhr.upload.onprogress' in report.WIRING
    assert 'new XMLHttpRequest()' in report.WIRING


def test_the_run_line_is_written_in_the_browser_not_sent_to_the_server():
    """
    Progress ticks down the same connection the files are going up is how a
    run reported itself to a standstill once already. The server owns this
    line between files; the browser owns it during one.
    """
    inside = report.WIRING[report.WIRING.index('function saySoFar'):]
    inside = inside[:inside.index('\n  }')]
    assert 'emitEvent' not in inside
    assert "querySelector('.ndt-run')" in inside


def test_the_bar_is_weighed_by_bytes_rather_than_counted_by_files():
    """
    Files counted equally makes a bar that sits still through a 250 MB scan
    and then jumps a third, which is worse than no bar: it says the run is
    stuck at the moment it is working hardest.
    """
    assert 'var heft = 0;' in report.WIRING
    assert 'heft ? far / heft * 100' in report.WIRING


def test_the_line_adds_up_every_file_in_the_air():
    """
    Six files going at once and each reporting only itself made the figure
    flick between them and sit at one file's size after both had left.
    """
    assert 'var flying = {};' in report.WIRING
    assert 'flying[job.path] = up;' in report.WIRING
    assert 'delete flying[job.path];' in report.WIRING


def test_the_merit_leg_has_a_name():
    """
    The browser can see its own leg and nothing of the next one. Without a
    word for it the line froze at "176 MB of 350 MB" for a minute and read
    as stuck, when the file was on its way from this server to Merit.
    """
    assert 'waiting for Merit to take' in report.WIRING
    assert 'var handed = 0;' in report.WIRING
