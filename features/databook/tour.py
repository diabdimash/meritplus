"""
The guided tour of the databook uploader, step by step; see ui/tour.py.

The form, the filing panel and the runs list are all drawn on arrival. The
rows of the data books list only exist once files have been dropped in, so
that step carries an example drawn in the Data books panel itself: made-up
files matched by identify.py's own Match, counted and laid out as the page's
_render_table lays them out once a rig is chosen.
"""

from html import escape

from ui.tour import Step

AFTER_DROP = 'Appears once data books have been dropped in above.'

#: The Data books panel, where the example is drawn in place of its empty
#: state; and the list of files in it, which is what the step lights.
BOOKS = '[data-tour="db-books"]'
SHEET = '[data-tour="db-sheet"]'


def _state() -> dict:
    """The page's state with a file in each state a match can leave it in."""
    from features.databook import identify
    joint = {n: identify.Joint(riser_id=f'tour-{n}',
                               serial=f'1105360-{n:03d}',
                               joint_number=f'DAQ-{n:03d}')
             for n in (3, 7, 14, 21, 22)}
    files = (
        ('DAQ-003 Data Book.pdf', identify.Match(
            joint=joint[3], identifier='DAQ-003', where='the filename'),
         'filed'),
        ('Data Book 1105360-014.pdf', identify.Match(
            joint=joint[14], identifier='1105360-014', where='the filename'),
         'ready'),
        ('Scan_0042.pdf', identify.Match(
            joint=joint[7], identifier='1105360-007', where='page 2'),
         'ready'),
        ('Aquila/Joints 21 and 22.pdf', identify.Match(
            joint=joint[21], identifier='DAQ-021', where='the filename',
            others=[joint[22]]), 'ready'),
        ('Aquila/Cover letter.pdf', identify.Match(), 'ready'),
    )
    rows = [{'name': name, 'match': match, 'status': status, 'outcome': ''}
            for name, match, status in files]
    # Every new file starts ticked.
    return {'rows': rows, 'selected': set(range(len(rows))),
            'joints': list(joint.values())}


# What NiceGUI and Quasar draw for the elements _render_table is built of.
# Nothing in them can be focused: they are looked at, not used.

def _styled(style):
    return f' style="{style}"' if style else ''


def _label(text, style='', classes=''):
    cls = f' class="{classes}"' if classes else ''
    return f'<div{cls}{_styled(style)}>{escape(str(text))}</div>'


def _icon(name, classes='', style='', role='presentation'):
    return (f'<i class="q-icon notranslate material-icons {classes}" '
            f'aria-hidden="true" role="{role}"{_styled(style)}>{name}</i>')


def _checkbox(on: bool) -> str:
    """ui.checkbox(...).props('dense')."""
    state = 'truthy' if on else 'falsy'
    return ('<div class="q-checkbox cursor-pointer no-outline row inline '
            'no-wrap items-center q-checkbox--dense" tabindex="-1" '
            f'role="checkbox" aria-checked="{str(on).lower()}">'
            '<div class="q-checkbox__inner relative-position non-selectable '
            f'q-checkbox__inner--{state}" aria-hidden="true">'
            '<div class="q-checkbox__bg absolute">'
            '<svg class="q-checkbox__svg fit absolute-full" '
            'viewBox="0 0 24 24"><path class="q-checkbox__truthy" fill="none" '
            'd="M1.73,12.91 8.1,19.28 22.79,4.59"></path>'
            '<path class="q-checkbox__indet" d="M4,14H20V10H4"></path>'
            '</svg></div></div></div>')


def _joint_box(label: str) -> str:
    """The Joint select, sheet-cell w-full, with the matched joint in it."""
    float_ = ' q-field--float' if label else ''
    padding = ' q-field__input--padding' if label else ''
    return ('<label class="q-field row no-wrap items-start q-field--outlined '
            'q-select q-field--auto-height q-select--with-input '
            f'q-select--without-chips q-select--single{float_} q-field--dense '
            'sheet-cell w-full">'
            '<div class="q-field__inner relative-position col self-stretch">'
            '<div class="q-field__control relative-position row no-wrap" '
            'tabindex="-1">'
            '<div class="q-field__control-container col relative-position '
            'row no-wrap q-anchor--skip">'
            '<div class="q-field__native row items-center">'
            f'<span>{escape(label)}</span>'
            f'<input class="q-field__input q-placeholder col{padding}" '
            'tabindex="-1"></div></div>'
            '<div class="q-field__append q-field__marginal row no-wrap '
            'items-center q-anchor--skip">'
            + _icon('arrow_drop_down', 'q-select__dropdown-icon')
            + '</div></div></div></label>')


def _close_button() -> str:
    """ui.button(icon='close'), flat dense size=sm, faint."""
    return ('<button class="q-btn q-btn-item non-selectable no-outline '
            'q-btn--flat q-btn--rectangle q-btn--actionable q-focusable '
            'q-hoverable q-btn--dense" type="button" tabindex="-1" '
            'style="font-size: 10px; color: var(--text-faint);">'
            '<span class="q-focus-helper"></span>'
            '<span class="q-btn__content text-center col items-center '
            'q-anchor--skip justify-center row">'
            + _icon('close', role='img') + '</span></button>')


def _status(entry: dict) -> str:
    """As the page's _status_cell, for the states the example holds."""
    if entry['status'] == 'filed':
        return ('<div class="nicegui-row row items-center gap-1 no-wrap">'
                + _icon('check_circle', 'text-sm', 'color: var(--positive);')
                + _label('Filed', 'font-size: 0.75rem; '
                                  'color: var(--positive);') + '</div>')
    return _label('Ready' if entry['match'].state == 'matched' else '-',
                  'font-size: 0.75rem; color: var(--text-faint);')


def _row(state: dict, index: int, entry: dict, clashes: bool) -> str:
    """One file, as the page's _table_row draws it."""
    from features.databook import page
    match = entry['match']
    clip = 'overflow: hidden; text-overflow: ellipsis; white-space: nowrap;'
    name = ('<div class="nicegui-column gap-0 min-w-0">'
            + _label(entry['name'], clip, 'sheet-text')
            + (_label('another file matched this joint too',
                      'font-size: 0.7rem; color: var(--caution);')
               if clashes else '') + '</div>')
    tone = {'matched': 'var(--text-muted)',
            'ambiguous': 'var(--caution)',
            'unidentified': 'var(--text-faint)'}[match.state]
    why = _label(match.why, f'color: {tone}; font-size: 0.75rem; '
                            'overflow: hidden;text-overflow: ellipsis; '
                            'white-space: nowrap;', 'sheet-text')
    joint = _joint_box(page._joint_label(match.joint) if match.joint else '')
    return ('<div class="sheet-row">'
            + _checkbox(index in state['selected']) + name + joint + why
            + _status(entry) + _close_button() + '</div>')


def _books() -> str:
    """The Data books panel as the page draws it with these files listed."""
    from features.databook import page
    state = _state()
    claimed = {name for names in page._clashing(state).values()
               for name in names}
    head = ('<div class="sheet-head">'
            + _checkbox(len(state['selected']) == len(state['rows']))
            + ''.join(_label(t) for t in
                      ('File', 'Joint', 'How it was matched', 'Status'))
            + '<div></div></div>')
    rows = ''.join(_row(state, index, entry, entry['name'] in claimed)
                   for index, entry in enumerate(state['rows']))
    return ('<div class="nicegui-row row w-full items-center justify-between '
            'no-wrap" style="padding: 11px 18px; border-bottom: 1px solid '
            'var(--border);">'
            + _label('Data books', 'padding: 0; border: none;', 'panel-header')
            + _label(page._counts_text(state),
                     'font-size: 0.76rem; color: var(--text-muted);')
            + '</div>'
            # data-tour=db-sheet is on the real list too, once it has files:
            # it is what the step lights, here and on the page.
            '<div class="nicegui-column w-full gap-0 sheet-body" '
            f'data-tour="db-sheet" style="--sheet-cols: {page.SHEET_COLS};">'
            + head + rows + '</div>')


STEPS = (
    Step(
        title='File data books against their joints',
        body='Takes a rig\'s data books as PDFs, works out which joint each '
             'one is about, shows you what it decided and why, and files the '
             'ones you tick in Merit against those joints.\n\n'
             'Nothing is sent until you press "File in Merit" and say who is '
             'filing. Filing cannot be undone from this page.',
        points=('Choose the rig',
                'Drop in the PDFs, or a zip of them',
                'Check the joint each file was matched to, and correct any',
                'File the ticked ones in Merit'),
    ),
    Step(
        section='Which rig',
        title='Choose the rig',
        target='[data-tour="db-rig"]',
        body='The page reads every joint on the rig from Merit, and those '
             'joints are the only answers a file can be matched to. The line '
             'underneath says how many were found.',
        points=('Until a rig is chosen, files are listed but not matched',
                'Choosing another rig matches every listed file again'),
    ),
    Step(
        section='The data books',
        title='Drop the files in',
        target='.drop-zone',
        body='Drag PDFs onto the box, or click it to browse. They are listed '
             'as soon as they arrive; nothing goes to Merit yet.',
        points=('The names do not have to follow any pattern',
                'A zip is opened and every PDF in it taken, so a whole rig '
                'can be dropped at once',
                'Every new file starts ticked'),
    ),
    Step(
        section='The data books',
        title='Which kind of data book',
        target='[data-tour="db-type"]',
        body='Riser, Re-Manufacture or Bolt / Insert. Merit keeps the kinds '
             'apart and counts them separately, so pick the true one; Riser '
             'Data Book is the ordinary kind. It applies to every file in a '
             'run and is remembered for next time.',
    ),
    Step(
        section='The data books',
        title='Look inside the file',
        target='[data-tour="db-inside"]',
        body='When a file\'s name names no joint on the rig, its first five '
             'pages are read for one, so a file called Scan_0042 can still be '
             'matched from its cover. Slower; off, only names are looked at.',
        points=('Changing it does not touch files already listed until you '
                'press "Match again"',),
    ),
    Step(
        section='Check',
        title='Check each match',
        target=SHEET,
        absent=AFTER_DROP,
        sample=_books,
        sample_at=BOOKS,
        body='Read across each row before filing: the joint, and the serial '
             'or joint number that was found and where. The Joint box changes '
             'any row; a match can be wrong as well as missing.',
        points=('Amber "names more than one joint": nothing is guessed and it '
                'is not filed. Choose its joint yourself',
                '"No joint on this rig is named": choose it, or remove the '
                'file with ×, which never touches Merit',
                '"Another file matched this joint too" stops filing until one '
                'is removed or changed',
                'Only ticked rows with a joint are filed, and a Filed row is '
                'never sent twice'),
    ),
    Step(
        section='Check and file',
        title='Match again and Clear',
        target='[data-tour="db-actions"]',
        body='The line at the top says what just happened: files added, how '
             'many matched, or what went wrong.',
        points=('Match again looks for every file\'s joint afresh, and '
                'replaces joints you chose by hand',
                'Clear empties the list. Nothing in Merit is touched'),
    ),
    Step(
        section='Check and file',
        title='File in Merit',
        target='[data-tour="db-file"]',
        body='Files every ticked row that has a joint and is not yet filed; '
             'the button says how many. A box first asks who is filing, which '
             'is the name Merit records as having issued them, and remembers '
             'it.',
        points=('Each goes on its joint as a library document of the kind '
                'chosen above, numbered with its file name less .pdf, with '
                'no expiry and not marked as the certificate in force',
                'This page cannot take a filed data book back off',
                'A file Merit refuses shows the reason in its row, stays '
                'ticked, and is tried again next time'),
    ),
    Step(
        section='Runs',
        title='What was filed',
        target='[data-tour="db-runs"]',
        body='Each filing run from this browser: how many were sent, then "N '
             'filed", with "M refused" when Merit turned any down, or why the '
             'run failed.',
    ),
    Step(
        title='That\'s the page',
        body='Choose a rig, drop in its data books, check every row, then '
             'press "File in Merit".',
    ),
)
