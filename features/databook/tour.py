"""
The guided tour of the databook uploader, step by step; see ui/tour.py.

The form, the filing panel and the runs list are all drawn on arrival. The
rows of the data books list only exist once files have been dropped in, so
that step carries an example: made-up files matched by identify.py's own
Match, laid out in the page's own grid.
"""

from html import escape

from ui.tour import Step

AFTER_DROP = 'Appears once data books have been dropped in above.'


def _rows() -> str:
    """The list with a file in each state a match can leave it in."""
    from features.databook import identify, page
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

    def tick(on=True):
        return (f'<i class="material-icons" style="font-size: 18px; '
                f'justify-self: center; color: '
                f'{"var(--accent)" if on else "var(--text-faint)"};">'
                f'{"check_box" if on else "check_box_outline_blank"}</i>')

    def row(name, match, status):
        tone = {'matched': 'var(--text-muted)', 'ambiguous': 'var(--caution)',
                'unidentified': 'var(--text-faint)'}[match.state]
        cell = (page._joint_label(match.joint) if match.joint else '')
        if status == 'filed':
            said = ('<span style="font-size: .75rem; color: var(--positive);">'
                    'Filed</span>')
        else:
            said = ('<span style="font-size: .75rem; color: var(--text-faint);'
                    f'">{"Ready" if match.state == "matched" else "-"}</span>')
        clip = 'overflow: hidden; text-overflow: ellipsis; white-space: nowrap;'
        return (f'<div class="sheet-row">{tick()}'
                f'<span class="sheet-text" style="{clip}">{escape(name)}</span>'
                f'<span class="sheet-text" style="font-size: .78rem;">'
                f'{escape(cell)}</span>'
                f'<span class="sheet-text" style="color: {tone}; '
                f'font-size: .75rem; {clip}">{escape(match.why)}</span>'
                f'{said}<i class="material-icons" style="font-size: 16px; '
                f'color: var(--text-faint);">close</i></div>')

    head = ('<div class="sheet-head">' + tick()
            + ''.join(f'<span>{t}</span>' for t in
                      ('File', 'Joint', 'How it was matched', 'Status'))
            + '<span></span></div>')
    return ('<div class="panel" style="padding: 0;">'
            '<div style="display: flex; justify-content: space-between; '
            'align-items: center; padding: 10px 18px; border-bottom: 1px solid '
            'var(--border);"><span class="panel-header" style="padding: 0; '
            'border: none;">Data books</span><span style="font-size: .76rem; '
            'color: var(--text-muted);">5 files, 2 without a joint</span></div>'
            f'<div class="sheet-body" style="--sheet-cols: {page.SHEET_COLS};">'
            + head + ''.join(row(*f) for f in files) + '</div></div>')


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
        target='.sheet-row',
        absent=AFTER_DROP,
        sample=_rows,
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
