"""
The guided tour of the COS Generator, step by step; see ui/tour.py.

Only the mode in hand is on screen, so a step about the other mode clicks
that mode's card to bring it up and the first card to put the page back.
Switching only shows and hides the two panels (page._show_mode): the joint
list, the dropped certificates and every field keep what is in them.

The codes and templates windows are opened by their own buttons and shut by
their close buttons. Opening either reads only what is on disk -- the codes
file, the templates folder and the cached rig list -- and saves nothing.

What a finished run looks like, and the window that asks what a filing is
recorded as, only exist after a run or a "File in Merit" press. Their steps
carry an example from made-up certificates. The run is drawn in the page, in
the Output panel where a real one appears; the filing window only ever opens
as a window, so its example is shown in the tour's card.
"""

from ui.tour import Step

#: The two mode cards, in the order page.MODES lists them.
SHEET_CARD = '.choice-row > .choice:nth-child(1)'
EXISTING_CARD = '.choice-row > .choice:nth-child(2)'

SHEET_MODE = 'Shown while "From a spreadsheet" is chosen at the top of the ' \
             'page.'
AFTER_RUN = 'Appears, under Output, once certificates have been generated ' \
            'or filed.'


def _sheet(**step) -> Step:
    """A step in the spreadsheet mode, switched to if the page is not in it."""
    return Step(show=SHEET_CARD, hide=EXISTING_CARD, elsewhere=SHEET_MODE,
                **step)


# -- examples ------------------------------------------------------------------
#
# The output panel is drawn in the page, inside the real one, from markup
# that matches what NiceGUI and Quasar render for results._result_row: a
# ui.column is a div.nicegui-column, a ui.row a div.nicegui-row, a ui.label a
# plain div, and the buttons, icons and checkboxes Quasar's own markup. Every
# control in it has tabindex -1: it is looked at, not used.

#: Where the output panel is on the page; its example replaces the empty one.
OUTPUT = '[data-tour="cos-output"]'


def _icon(name: str, colour: str, size: str = '1.1rem') -> str:
    return (f'<i class="q-icon notranslate material-icons" aria-hidden="true" '
            f'style="font-size: {size}; color: {colour};">{name}</i>')


def _q_icon(name: str, classes: str, style: str) -> str:
    """A ui.icon, as Quasar draws it."""
    return (f'<i class="q-icon notranslate material-icons {classes}" '
            f'aria-hidden="true" role="presentation" style="{style}">'
            f'{name}</i>')


def _q_button(label: str, icon: str, design: str, style: str) -> str:
    """
    A dense, no-caps ui.button in the primary colour, as Quasar draws it:
    `design` is the Quasar prop it was given, outline, unelevated or flat.
    """
    design = {'outline': 'q-btn--outline text-primary',
              'flat': 'q-btn--flat text-primary',
              'unelevated': 'q-btn--unelevated bg-primary text-white'}[design]
    inside = (f'<i class="q-icon on-left notranslate material-icons" '
              f'aria-hidden="true" role="img">{icon}</i>'
              f'<span class="block">{label}</span>' if label else
              f'<i class="q-icon notranslate material-icons" '
              f'aria-hidden="true" role="img">{icon}</i>')
    return (f'<button class="q-btn q-btn-item non-selectable no-outline '
            f'{design} q-btn--rectangle q-btn--actionable q-focusable '
            f'q-hoverable q-btn--no-uppercase q-btn--dense" tabindex="-1" '
            f'type="button" style="{style}">'
            '<span class="q-focus-helper"></span>'
            '<span class="q-btn__content text-center col items-center '
            f'q-anchor--skip justify-center row">{inside}</span></button>')


def _q_checkbox(ticked: bool = True) -> str:
    """A dense ui.checkbox with no label, as Quasar draws it."""
    state = 'truthy' if ticked else 'falsy'
    return ('<div class="q-checkbox cursor-pointer no-outline row inline '
            'no-wrap items-center q-checkbox--dense" tabindex="-1" '
            f'role="checkbox" aria-checked="{str(ticked).lower()}">'
            '<div class="q-checkbox__inner relative-position non-selectable '
            f'q-checkbox__inner--{state}" aria-hidden="true">'
            '<div class="q-checkbox__bg absolute">'
            '<svg class="q-checkbox__svg fit absolute-full" '
            'viewBox="0 0 24 24"><path class="q-checkbox__truthy" fill="none" '
            'd="M1.73,12.91 8.1,19.28 22.79,4.59"></path>'
            '<path class="q-checkbox__indet" d="M4,14H20V10H4"></path></svg>'
            '</div></div></div>')


def _button(label: str, icon: str, solid: bool) -> str:
    from features.cos.state import ACCENT
    look = (f'background: {ACCENT}; color: #fff;' if solid
            else f'color: {ACCENT}; border: 1px solid {ACCENT};')
    return (f'<span style="display: inline-flex; align-items: center; gap: 6px;'
            f' height: 28px; padding: 0 11px; border-radius: 4px; '
            f'font-size: 0.78rem; font-weight: 500; white-space: nowrap; '
            f'{look}">{_icon(icon, "currentColor", "0.95rem")}{label}</span>')


def _documents() -> list:
    """Four made-up certificates from one run: (name, size, already filed)."""
    joints = (('DAQ-007', '1105360-007', True),
              ('DAQ-014', '1105360-014', True),
              ('DAQ-022', '1105360-022', False),
              ('DAQ-031', '1105360-031', False))
    sizes = ('212.4 KB', '211.9 KB', '213.0 KB', '212.2 KB')
    return [(f'COS Letter_1001-DAQ-{joint.replace("-", "")}-'
             f'{serial.replace("-", "")}-26-1.pdf', size, filed)
            for (joint, serial, filed), size in zip(joints, sizes)]


def _run() -> str:
    """
    The output panel after a run of four and a filing of three of them, as
    results._render_results draws it: newest first, so the filing on top.

    The filing sent the first three; Merit took two and refused the third,
    which is why the run below has two in Merit and two still to file.
    """
    from features.cos.state import ACCENT
    documents = _documents()
    filed = sum(1 for _n, _s, done in documents if done)
    to_file = len(documents) - filed
    small = 'height: 30px; padding: 0 12px;'

    def heading(icon, colour, name, said, buttons=''):
        return ('<div class="nicegui-row w-full items-center gap-3 no-wrap">'
                + _q_icon(icon, 'text-lg', f'color: {colour};')
                + '<div class="nicegui-column gap-0 min-w-0" '
                  'style="flex: 1;">'
                f'<div style="font-size: 0.85rem; font-weight: 540;">{name}'
                '</div><div style="font-size: 0.76rem; '
                f'color: var(--text-muted);">{said}</div></div>{buttons}</div>')

    def line(name, size, done):
        mark = (_q_icon('check_circle', 'text-sm',
                        'color: var(--positive);') if done
                else _q_checkbox())
        return ('<div class="nicegui-row w-full items-center gap-2 no-wrap" '
                f'style="padding: 3px 0;">{mark}'
                '<div style="font-size: 0.76rem; flex: 1; min-width: 0; '
                'overflow: hidden;text-overflow: ellipsis; white-space: '
                'nowrap;' + ('color: var(--text-muted);' if done else '')
                + f'">{name}</div>'
                '<div style="font-size: 0.72rem; color: var(--text-faint);">'
                f'{size}</div>'
                # size=xs: Quasar writes it as the button's font size.
                + _q_button('', 'download', 'flat',
                            f'color: {ACCENT}; font-size: 8px;')
                + '</div>')

    summary = ''.join(
        '<div class="nicegui-row items-baseline gap-1.5 no-wrap">'
        '<div style="font-size: 0.95rem; font-weight: 620; '
        f'color: {ACCENT};">{value}</div>'
        f'<div style="font-size: 0.74rem; color: var(--text-muted);">'
        f'{label}</div></div>'
        for label, value in (('Filed', 2), ('Refused', 1)))
    filing = (
        '<div class="nicegui-column w-full gap-0" '
        'style="padding: 12px 18px 14px;">'
        + heading('error_outline', 'var(--caution)',
                  '3 certificates to Merit', documents[2][0])
        + '<div class="nicegui-row items-baseline gap-x-6 flex-wrap" '
          f'style="padding: 10px 0 0 31px;">{summary}</div></div>')

    generated = (
        '<div class="nicegui-column w-full gap-0" '
        'style="padding: 12px 18px 14px;">'
        + heading('check_circle', 'var(--positive)',
                  f'{len(documents)} certificates', documents[-1][0],
                  _q_button(f'File {to_file} in Merit', 'cloud_upload',
                            'outline', f'color: {ACCENT}; {small}')
                  + _q_button(f'Download all ({len(documents)})', 'download',
                              'unelevated', f'background: {ACCENT}; {small}'))
        + '<div class="nicegui-row w-full items-center gap-2 no-wrap" '
          f'style="padding: 8px 0 2px 31px;">{_q_checkbox()}'
          '<div style="font-size: 0.74rem; color: var(--text-muted);">'
          f'{to_file} of {to_file} to file, {filed} already in Merit</div>'
          '</div>'
        + '<div class="nicegui-column w-full gap-0" style="padding: 4px 0 0 '
          '31px; max-height: 210px; overflow-y: auto;">'
        + ''.join(line(*d) for d in documents) + '</div></div>')

    # What the panel holds, header and all: drawn inside the real panel.
    return ('<div class="panel-header">Output</div>'
            '<div class="nicegui-column w-full gap-0">'
            f'{filing}'
            '<div style="width: 100%; border-top: 1px solid var(--border);">'
            f'</div>{generated}</div>')


def _filing_window() -> str:
    """The window "File in Merit" opens, with what it would say."""
    from features.cos.filing_details import NUMBER_SOURCES, _document_number
    from features.cos.state import ACCENT
    first = _documents()[2][0]
    number = first[len('COS Letter_'):-len('.pdf')]
    preview = _document_number({}, certificate_number=number)

    def field(text, faint=False, arrow=False):
        return ('<div style="display: flex; align-items: center; '
                'height: 32px; padding: 0 10px; border-radius: 4px; '
                'border: 1px solid var(--border-strong); font-size: 0.82rem;'
                + (' color: var(--text-faint);' if faint else '') + '">'
                f'<span style="flex: 1;">{text}</span>'
                + (_icon('arrow_drop_down', 'var(--text-faint)') if arrow
                   else '') + '</div>')

    def setting(label, inside):
        return (f'<div class="form-row"><div class="form-label">{label}</div>'
                f'<div>{inside}</div></div>')

    switch = ('<div style="display: flex; align-items: center; gap: 8px; '
              'min-height: 32px;"><span style="width: 30px; height: 16px; '
              f'border-radius: 8px; background: {ACCENT}; position: relative;'
              '"><span style="position: absolute; right: 2px; top: 2px; '
              'width: 12px; height: 12px; border-radius: 50%; '
              'background: #fff;"></span></span><span style="font-size: '
              '0.82rem;">This is the certificate in force</span></div>')

    return (
        '<div class="panel w-full" style="background: var(--surface);">'
        '<div style="padding: 14px 20px; border-bottom: 1px solid '
        'var(--border); font-size: 0.98rem; font-weight: 620;">'
        'Filing 2 certificates in Merit</div>'
        '<div style="padding: 4px 20px 8px;">'
        + setting('Issued by',
                  field('The name Merit records against these', faint=True))
        + setting('Document number',
                  field(NUMBER_SOURCES[0][1], arrow=True)
                  + f'<div class="form-hint">The first of these goes in as '
                    f'{preview}</div>')
        + setting('Current certificate', switch)
        + '</div><div style="display: flex; justify-content: flex-end; '
          'align-items: center; gap: 14px; padding: 12px 20px 14px; '
          'border-top: 1px solid var(--border);"><span style="font-size: '
          '0.82rem; color: var(--text-muted);">Cancel</span>'
        + _button('File 2 in Merit', 'cloud_upload', True)
        + '</div></div>')


STEPS = (
    Step(
        title='Certificates of service for a rig\'s joints',
        body='Writes a certificate of service for each joint on a joint list, '
             'from a Word template, and files the finished certificates in '
             'Merit against their joints. It can also file certificates made '
             'somewhere else.\n\n'
             'Nothing is written to Merit until you press "File in Merit" and '
             'confirm in the window that follows. Filing cannot be undone '
             'from here.',
        points=('Say who the certificates are for, and check the codes',
                'Choose the template and the numbering',
                'Bring in the joint list, and fill its gaps from Merit if '
                'you want',
                'Check the joints and generate',
                'Download the certificates, and file them in Merit'),
    ),
    Step(
        section='What are you doing',
        title='New certificates, or ones you already have',
        target='.choice-row',
        body='"From a spreadsheet" generates new certificates from a joint '
             'list. "Existing certificates" files documents generated '
             'elsewhere. Only the chosen mode is on screen; switching keeps '
             'what you have entered in each.',
    ),
    _sheet(
        section='Common to every certificate',
        title='Who the certificates are for',
        target='[data-tour="cos-common"]',
        body='The certificate number starts with the customer\'s code, then '
             'the rig\'s, so both need a code before anything can be '
             'numbered. Below the numbering, the page names whichever has '
             'none.',
        points=('Customer: pick one, or type a name that is not listed and '
                'press Enter to use it',
                'Rig: one of Merit\'s rigs, because filling and filing both '
                'work on that rig\'s joints. A warning under it means no rig '
                'in Merit has that name, so nothing can be filled or filed',
                'Riser type and project number print exactly as typed, '
                'blank if left blank'),
    ),
    Step(
        section='Common to every certificate',
        title='Customer and rig codes',
        target='[data-tour="cos-codes-window"]',
        show='[data-tour="cos-codes"]',
        hide='[data-tour="cos-codes-close"]',
        body='Opened by the button beside Customer. One list for customers '
             'and one for rigs: the name, what the certificate prints, and '
             'the code that goes into the number.',
        points=('Add an entry in the row at the foot of each list. A rig has '
                'to be one of Merit\'s own rigs',
                '"Prints as" is what the certificate says; left blank, it '
                'prints the name',
                'A code is letters and digits only, at most 16. A name cannot '
                'be edited: remove the entry and add it again',
                '"Add them" offers rigs whose code Merit already shows in '
                'brackets in the rig\'s name',
                'Nothing is kept until "Save codes", and the codes are shared: '
                'saving changes them for everyone using this page'),
    ),
    Step(
        section='The document',
        title='Certificate templates',
        target='[data-tour="cos-templates-window"]',
        show='[data-tour="cos-templates"]',
        hide='[data-tour="cos-templates-close"]',
        body='Opened by the folder button beside Template, which picks the '
             'Word template the run is written from. Here templates are '
             'added, downloaded or removed.',
        points=('Drop a .docx to add it. It has to carry fields written like '
                '#certNum# and #SerialNum#; one with none is refused, and any '
                'field it lacks is named and stays blank on the certificate',
                'The download arrow gives a copy to edit and upload again. An '
                'added template with a built-in one\'s name takes its place',
                'Removing a built-in template only hides it ("Put back" '
                'returns it). Removing an added one deletes it'),
    ),
    _sheet(
        section='The document',
        title='Year, revision and output',
        target='[data-tour="cos-numbering"]',
        body='The last two parts of the certificate number: the two-digit '
             'year of issue, and the revision, 1 unless it is a reissue. '
             'Underneath is the shape of the number this run builds.',
        points=('Generate prints the number already in the table. These two '
                'only reach it through a fill from Merit, so after changing '
                'them use "Fill everything" or edit the numbers',
                'Output: PDF needs Microsoft Word or LibreOffice on the '
                'machine running this app. Without either, Generate stops; '
                'untick PDF and tick Word instead'),
    ),
    _sheet(
        section='The document',
        title='Bring in the joint list',
        target='[data-tour="cos-joint-list"]',
        body='Drop one Excel workbook (.xlsx or .xlsm). What is in the sheet '
             'is what goes on the certificates: nothing is read from Merit on '
             'upload, and it replaces the joints in the table.',
        points=('Headings on row 5, joints from row 6, read by column: B '
                'certificate number, C serial, D RFID, E customer reference, '
                'F buoyancy, G zones, H last inspection, I next inspection by',
                'A row needs a serial in C or a reference in E to count as a '
                'joint',
                'No sheet? "Blank sheet" below downloads an empty one laid '
                'out as this page reads it, and "Add joint" adds a row to '
                'type into'),
    ),
    _sheet(
        section='Joints',
        title='Check the joints',
        target='[data-tour="cos-joints"]',
        body='Every joint, one row each, every cell editable. The tick on a '
             'row decides what Fill, Generate and Download act on.',
        points=('A red mark: no certificate can be written. The row lacks a '
                'certificate number, a serial, or an inspection date that '
                'reads as a date. Hover over a mark for the reason',
                'An amber mark: something a fill could not complete, such as '
                'a joint not on that rig in Merit',
                'Type dates like 10-Aug-26; anything else is kept as typed '
                'and stops the row being certified',
                'Changing the buoyancy rewrites the zones: Slick is A to E, a '
                'rated joint B, C, D',
                'The cross removes a joint from this list only'),
    ),
    _sheet(
        section='Footer',
        title='Fill from Merit',
        target='[data-tour="cos-fill"]',
        body='Reads the ticked joints on the rig from Merit. "Fill the gaps" '
             'fills only empty cells. "Fill everything" works every filled '
             'column out again and writes over what is there wherever Merit '
             'has a value, including cells somebody has checked or typed.',
        points=('Needs the customer and rig chosen, both with codes, and the '
                'rig one Merit knows',
                'Fills the certificate number, serial or reference, buoyancy, '
                'zones, the last inspection, and the next a year after it. '
                'RFID and the column naming the joint are never changed',
                'It only reads Merit. Your file is unchanged until you '
                'download the sheet'),
    ),
    _sheet(
        section='Footer',
        title='Download the sheet',
        target='[data-tour="cos-download-sheet"]',
        body='Your workbook with the table written into it, as a copy ending '
             'in "_filled"; the original is not touched. Header, formatting '
             'and other columns are kept.',
        points=('Each joint goes back to the row it came from, ticked or not',
                'A joint removed from the table is left in the workbook as it '
                'was; one added by hand goes below the last row',
                'A cell emptied in the table is not emptied in the workbook',
                'Joints typed in with no sheet come back as a new workbook'),
    ),
    _sheet(
        section='Footer',
        title='Generate',
        target='[data-tour="cos-generate"]',
        body='One certificate per ticked joint, from the table as it stands, '
             'named "COS Letter_" and its certificate number. Nothing is read '
             'from or sent to Merit.',
        points=('Refused, naming the first joint, if any ticked joint cannot '
                'be certified yet: fill it, type it in, or untick it',
                'Messages and refusals appear beside the buttons. While a run '
                'goes, leave the page open: reloading loses the joint list'),
    ),
    Step(
        section='Output',
        title='The certificates, and filing them',
        target='[data-tour="cos-run"]',
        absent=AFTER_RUN,
        sample=_run,
        sample_at=OUTPUT,
        body='Every run from this page in this session, newest first, '
             'generating and filing alike. "Download all" gives a run as one '
             'zip; each certificate has its own arrow too.',
        points=('"File in Merit" files the ticked certificates against their '
                'joints on the rig, matched by serial, with the number and '
                'dates they were generated with',
                'A green tick means already in Merit, so it cannot be filed '
                'twice. One Merit refuses does not stop the rest',
                'An amber run: Merit refused some. Red: it refused them all, '
                'or the run failed',
                'Finished files are cleared from the server in time; any gone '
                'are named, not left out quietly'),
    ),
    Step(
        section='Filing',
        title='What they are filed as',
        target='[data-tour="cos-filing"]',
        absent='Opens when a "File in Merit" button is pressed.',
        sample=_filing_window,
        body='Before anything is sent, this window asks what Merit should '
             'record. Nothing goes until its "File in Merit" is pressed; '
             'Cancel sends nothing and the certificates stay fileable.',
        points=('Issued by: the name Merit records, required',
                'Document number: the certificate number, serial or customer '
                'reference. A joint with nothing in that column is refused',
                'Current certificate: on, Merit shows it against the joint and '
                'stands the previous one down; off, it is filed as a copy for '
                'the record',
                'All three are remembered for next time'),
    ),
    Step(
        section='Existing certificates',
        title='File certificates made elsewhere',
        target='[data-tour="cos-existing"]',
        show=EXISTING_CARD,
        hide=SHEET_CARD,
        elsewhere='Shown when "Existing certificates" is chosen at the top '
                  'of the page.',
        body='Choose the rig, then drop PDF or Word certificates. Each file '
             'must be named by its certificate number, as this app names '
             'them: the serial comes from the name and the dates from inside '
             'the document.',
        points=('Each is listed with its serial and dates, or why it cannot '
                'be filed: a name that is not a certificate number, unreadable '
                'dates, or a document that disagrees with its name',
                'Readable ones arrive ticked. "File in Merit" below opens the '
                'same window, then files them against the rig\'s joints',
                'Once filed, each shows what Merit said and loses its box'),
    ),
    Step(
        title='That\'s the page',
        body='Choose a customer and rig, drop a joint list, and press '
             'Generate to start.',
    ),
)
