"""
A redraw for a page that is gone.

The work is held on the session so a reconnect finds it, and the elements
to draw it into are held beside it. So a redraw can arrive for a page that
no longer exists -- a second tab since closed, a run ending after the tab
did, the reader loop finishing late -- and NiceGUI answered with "the client
this element belongs to has been deleted" from the first element touched.
"""



from features.ndt import answer, pieces, rail, tomerit
class Live:
    """An element with a page behind it."""

    client = object()

    def __init__(self):
        self.text, self.content, self.shown, self.cleared = '', '', None, 0

    def clear(self):
        self.cleared += 1

    def set_visibility(self, on):
        self.shown = on

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Gone(Live):
    """An element whose page NiceGUI has deleted: as the real one behaves."""

    @property
    def client(self):
        raise RuntimeError('The client this element belongs to has been '
                           'deleted.')

    def clear(self):
        _ = self.client

    def set_visibility(self, on):
        _ = self.client


def test_nothing_is_alive():
    assert pieces.alive(None) is False


def test_an_element_with_a_page_is_alive():
    assert pieces.alive(Live()) is True


def test_an_element_whose_page_is_gone_is_not():
    assert pieces.alive(Gone()) is False


def test_the_rail_survives_a_page_that_is_gone():
    """
    This is the line the traceback pointed at: `done.clear()` on the rail's
    file panel. Everything after it on the page stopped.
    """
    state = {'sites': [], 'filenames': ['a.scn'], 'sizes': {},
             'note_rigs': Gone(), 'step_rigs': Gone(),
             'note_files': Gone(), 'step_files': Gone(),
             'drop_zone': Gone(), 'file_done': Gone(), 'again': 0}
    was = rail.rig_note, rail.files_note
    rail.rig_note = rail.files_note = lambda st: 'said'
    try:
        rail.rail_notes(state)                 # and does not raise
    finally:
        rail.rig_note, rail.files_note = was


def test_the_rail_still_draws_where_the_page_is_there():
    live = Live()
    state = {'sites': [], 'filenames': [], 'sizes': {},
             'note_rigs': Live(), 'step_rigs': Live(),
             'note_files': live, 'step_files': Live(),
             'drop_zone': Live(), 'file_done': Live(), 'again': 0}
    was = rail.rig_note, rail.files_note
    rail.rig_note = rail.files_note = lambda st: 'said'
    try:
        rail.rail_notes(state)
    finally:
        rail.rig_note, rail.files_note = was
    assert live.text == 'said'
    assert state['drop_zone'].shown is True
    assert state['file_done'].cleared == 1


def test_a_whole_draw_for_a_page_that_is_gone_is_skipped(caplog):
    """
    Asked at the top, before anything is touched: the answer column is the
    last thing a build makes, so it is the one to ask.
    """
    import logging
    touched = []
    was = rail.rail_notes
    rail.rail_notes = lambda st: touched.append('rail')
    try:
        with caplog.at_level(logging.INFO, logger='RiserSuite'):
            answer.draw({'answer': Gone(), 'filenames': [], 'sites': []})
    finally:
        rail.rail_notes = was
    assert touched == []
    assert any('Skipped a redraw' in r.getMessage() for r in caplog.records)


def test_the_filing_panel_alone_is_skipped_too():
    state = {'file_body': Gone()}
    tomerit.draw_filing(state)                    # and does not raise
