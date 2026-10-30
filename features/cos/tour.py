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
carry an example drawn with the page's own classes and colours from made-up
certificates.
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

def _icon(name: str, colour: str, size: str = '1.1rem') -> str:
    return (f'<i class="q-icon notranslate material-icons" aria-hidden="true" '
            f'style="font-size: {size}; color: {colour};">{name}</i>')


def _box(ticked: bool = True) -> str:
    """A checkbox as the page's dense ones look."""
    from features.cos.state import ACCENT
    fill = (f'background: {ACCENT}; border-color: {ACCENT};' if ticked
            else 'background: var(--surface);')
    mark = (_icon('check', '#fff', '0.7rem') if ticked else '')
    return ('<span style="display: inline-flex; align-items: center; '
            'justify-content: center; width: 14px; height: 14px; flex: none; '
            f'border: 1.5px solid var(--border-strong); border-radius: 3px; '
            f'{fill}">{mark}</span>')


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
    """The output panel after a generate run and a filing run, as drawn."""
    from features.cos.state import ACCENT
    documents = _documents()
    filed = sum(1 for _n, _s, done in documents if done)
    to_file = len(documents) - filed

    def heading(icon, colour, name, said, buttons=''):
        return ('<div style="display: flex; align-items: center; gap: 12px;">'
                f'{_icon(icon, colour, "1.3rem")}'
                '<div style="flex: 1; min-width: 0;">'
                f'<div style="font-size: 0.85rem; font-weight: 540;">{name}'
                '</div><div style="font-size: 0.76rem; '
                f'color: var(--text-muted);">{said}</div></div>{buttons}</div>')

    lines = ''.join(
        '<div style="display: flex; align-items: center; gap: 8px; '
        'padding: 3px 0;">'
        + (_icon('check_circle', 'var(--positive)', '0.9rem') if done
           else _box())
        + '<span style="font-size: 0.76rem; flex: 1; min-width: 0; '
          'overflow: hidden; text-overflow: ellipsis; white-space: nowrap;'
        + (' color: var(--text-muted);' if done else '') + f'">{name}</span>'
        f'<span style="font-size: 0.72rem; color: var(--text-faint);">'
        f'{size}</span>{_icon("download", ACCENT, "0.9rem")}</div>'
        for name, size, done in documents)

    generated = (
        '<div style="padding: 12px 18px 14px;">'
        + heading('check_circle', 'var(--positive)',
                  f'{len(documents)} certificates', documents[-1][0],
                  _button(f'File {to_file} in Merit', 'cloud_upload', False)
                  + _button(f'Download all ({len(documents)})', 'download',
                            True))
        + '<div style="display: flex; align-items: center; gap: 8px; '
          f'padding: 8px 0 2px 31px;">{_box()}<span style="font-size: '
          f'0.74rem; color: var(--text-muted);">{to_file} of {to_file} to '
          f'file, {filed} already in Merit</span></div>'
        + f'<div style="padding: 4px 0 0 31px;">{lines}</div></div>')

    summary = ''.join(
        '<span style="display: inline-flex; align-items: baseline; gap: 6px;'
        ' margin-right: 22px;"><span style="font-size: 0.95rem; '
        f'font-weight: 620; color: {ACCENT};">{value}</span>'
        '<span style="font-size: 0.74rem; color: var(--text-muted);">'
        f'{label}</span></span>'
        for label, value in (('Filed', 2), ('Refused', 1)))
    filing = (
        '<div style="border-top: 1px solid var(--border); '
        'padding: 12px 18px 14px;">'
        + heading('error_outline', 'var(--caution)',
                  '3 certificates to Merit', '30 Oct 2026 at 09:42')
        + f'<div style="padding: 10px 0 0 31px;">{summary}</div></div>')

    return ('<div class="panel w-full"><div class="panel-header">Output</div>'
            f'{generated}{filing}</div>')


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
