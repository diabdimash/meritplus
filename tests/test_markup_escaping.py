"""
Merit's text, where the page builds markup out of it.

A joint number, a riser id, a grade handed through from a record: each is
whatever Merit holds, and a joint number is whatever somebody typed into
Merit. Where the page writes one into HTML it is escaped for the place it
lands -- text, an attribute, or a JavaScript string inside an attribute.
"""

from html.parser import HTMLParser
from types import SimpleNamespace

from features.analytics import joint_icon, stages
from ui import inspection_form

HOSTILE = '"><img src=x onerror=alert(1)>'


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.attrs, self.text = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.append(dict(attrs))

    def handle_data(self, data):
        self.text.append(data)


def parsed(markup):
    tags = _Tags()
    tags.feed(markup)
    return tags


def test_a_grade_chip_escapes_its_class_and_its_text():
    drawn = parsed(inspection_form.grade_chip_html(HOSTILE))
    assert drawn.tags == ['span']
    assert 'img' not in drawn.tags
    assert drawn.text == [HOSTILE]


def test_an_ordinary_grade_chip_is_unchanged():
    assert inspection_form.grade_chip_html(3) == '<span class="gr g3">3</span>'


def _tile(label, riser_id, condition=2):
    joint = SimpleNamespace(condition=condition, fit_to_return=True,
                            riser_id=riser_id, label=label)
    return SimpleNamespace(joint=joint, label=label,
                           stage=stages.INSPECTION_DUE)


def test_a_joint_tile_escapes_the_joint_number():
    drawn = parsed(joint_icon.flange(_tile(f'AMS-{HOSTILE}', 'r-1'), False))
    assert 'img' not in drawn.tags
    title = drawn.attrs[0]['title']
    assert title.startswith(f'AMS-{HOSTILE} - ')


def test_a_riser_id_cannot_end_the_handler_it_is_written_into():
    """
    The browser decodes the attribute before it runs it, so an id holding a
    quote is handed to the script as a quote. Written as a JSON string, what
    the script receives is the id and nothing after it.
    """
    nasty = "x');alert(1);//"
    drawn = parsed(joint_icon.flange(_tile('AMS-001', nasty), False))
    handler = drawn.attrs[0]['onclick']
    assert handler == 'emitEvent(\'proto_pick\',"x\');alert(1);//")'


def test_an_ordinary_tile_still_picks_its_joint():
    drawn = parsed(joint_icon.flange(_tile('AMS-001', 'abc-123'), False))
    assert drawn.attrs[0]['onclick'] == 'emitEvent(\'proto_pick\',"abc-123")'
    assert '001' in drawn.text
