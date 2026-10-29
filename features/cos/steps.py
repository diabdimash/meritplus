"""
The number beside each band, filled in once that band has been answered.
"""

from features.cos import codes
from ui.controls import step_html


def _codes_known(state: dict) -> bool:
    """
    Both names chosen, and both known to the codes dictionary.

    Presence alone is not the question. A customer or a rig this app has no
    code for builds no certificate number, so the band is not answered
    until the two it is answered with are ones the run can actually use.
    Riser type and project number are not asked for here: both reach the
    document as whatever was typed, blank included, so holding the band
    open for them would be the page inventing a requirement.
    """
    customer = (state['customer'].value or '') if 'customer' in state else ''
    rig = (state['rig'].value or '') if 'rig' in state else ''
    if not customer or not rig:
        return False
    try:
        codes.customer_code(customer)
        codes.rig_code(rig)
    except codes.UnknownCode:
        return False
    return True


def _document_ready(state: dict) -> bool:
    """A template to write from, something to write, and a list to write about."""
    template = state.get('template')
    chosen = bool(template is not None and template.value
                  and template.value != 'No template found')
    wants = bool((state['pdf'].value if 'pdf' in state else False)
                 or (state['word'].value if 'word' in state else False))
    return chosen and wants and bool(state['rows'])


#: Each numbered band, with its number and what counts as having answered
#: it. The mode is answered from the start and says so: a choice card is
#: always on, so there is never a moment when that band is outstanding.
STEPS = (
    ('mode', 1, lambda state: True),
    ('common', 2, _codes_known),
    ('document', 3, _document_ready),
    ('certificates', 2,
     lambda state: any(item.ready for item in state['files'])),
)


def _draw_steps(state: dict):
    """Fill in each band's number once that band has been answered."""
    for key, number, answered in STEPS:
        spot = state.get('steps', {}).get(key)
        if spot is not None:
            spot.content = step_html(number, answered(state))
