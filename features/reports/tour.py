"""
The guided tour of the Report Builder, step by step; see ui/tour.py.

The page opens on a report -- somebody's own, or the first template -- so
the library, the definition, the spreadsheet and the run bar are there from
the start. The condition dialog and the column chooser are not opened for
their steps: on a template, which is what a first visit opens on, neither
can be, so they are shown as examples drawn with the page's own classes and
its own column groups, in the tour's card: they only ever open as a dialog
and a menu. What a run leaves is an example too, drawn in the page where
the spreadsheet is: the status card over the spreadsheet with its tabs and
rows, as a run leaves them, the rows written by the page's own preview code
from made-up joints. Its two steps share it, each lighting its own card.
"""

from html import escape

from features.reports.preview import PREVIEW, PREVIEW_PER_RIG
from ui.tour import Step

AFTER_RUN = 'Appears once a run has finished and found rows.'
OPEN_REPORT = 'Shown while a report is open: open one from the list.'
FOLDED = ('Shown while a report is open. After a run it folds to one line, '
          'and Edit on that line opens it again.')


def _box(text: str, icon: str = '') -> str:
    """A closed select as the dialog draws it."""
    return (f'<div style="display:flex;align-items:center;justify-content:'
            f'space-between;height:30px;padding:0 8px 0 10px;border:1px solid '
            f'rgba(0,0,0,.24);border-radius:6px;font-size:13px">'
            f'<span>{escape(text)}</span>'
            + (f'<i class="material-icons" style="font-size:16px;color:'
               f'var(--text-muted)">{icon}</i>' if icon else '')
            + '</div>')


def _button(text: str, primary: bool = False) -> str:
    kind = 'q-btn--unelevated rp-small-btn' if primary \
        else 'q-btn--flat rp-quiet-btn'
    return (f'<button type="button" class="q-btn q-btn--dense q-btn--no-uppercase'
            f' {kind}"><span class="q-btn__content">{escape(text)}</span>'
            f'</button>')


def _condition() -> str:
    """The condition dialog, on a linked assessment's status."""
    ticks = ''.join(
        f'<div class="rp-check" style="display:flex;align-items:center;'
        f'gap:8px"><span class="ndt-tick{" on" if on else ""}"></span>'
        f'{escape(value)}</div>'
        for value, on in (('Confirmed', True), ('Pending', False),
                          ('Draft', False), ('Rejected', False)))
    return (
        '<div class="rp-dlg" style="margin:0 auto;background:var(--surface);'
        'border:1px solid var(--border)">'
        '<div class="rp-dlg-title">Only assessments where</div>'
        '<div class="rp-form">'
        '<label class="rp-form-label">Field</label>'
        + _box('Assessment Status', 'unfold_more')
        + '<label class="rp-form-label">Condition</label>'
        + _box('is', 'arrow_drop_down')
        + '<label class="rp-form-label top">Values</label>'
        '<div class="rp-form-value">'
        f'<div class="rp-checks">{ticks}</div>'
        '<div class="rp-quiet">From Merit\'s own list. Tick several for any '
        'of them.</div></div></div>'
        '<div class="rp-dlg-foot">' + _button('Cancel')
        + _button('Apply', primary=True) + '</div></div>')


def _columns() -> str:
    """The column chooser of a riser report with its assessment linked."""
    from domain.report_fields import FIELDS
    from features.reports import edits, look, rules
    report = edits.linked(edits.starting('risers', 'Every riser'),
                          'assessments')

    def item(option) -> str:
        taken = option.value in report.columns
        end = ('<i class="material-icons rp-tick">check</i>' if taken else
               '<span class="rp-slow">slower</span>'
               if FIELDS[option.value].costly else '')
        return (f'<div class="rp-pick-item{" disabled" if taken else ""}" '
                f'style="display:flex;align-items:center">'
                f'<div class="rp-opt-row"><span>{escape(option.label)}</span>'
                f'{end}</div></div>')

    # A few of each group: some already in, one not yet, one slower.
    shown = {'risers': ('risers.joint_number', 'risers.serial_number',
                        'risers.account'),
             'assessments': ('assessments.assessor',
                             'assessments.present_riser_status_name')}
    out = []
    for group in rules.column_groups(report)[:3]:
        colour = look.SOURCE_COLOURS.get(group.source, '#5f6b7a')
        addable = [o for o in group.fields if o.enabled
                   and o.value not in report.columns
                   and not FIELDS[o.value].counts
                   and FIELDS[o.value].group != 'Everything recorded']
        out.append(
            f'<div class="rp-pick-group"><span class="rp-dot" style='
            f'"background:{colour}"></span><span>{escape(group.title)}</span>'
            + (f'<span class="rp-pick-all">Add all {len(addable)}</span>'
               if group.enabled and len(addable) > 1 else '')
            + '</div>')
        if not group.enabled:
            out.append(f'<div class="rp-menu-note">{escape(group.why)}</div>')
            continue
        out.extend(item(o) for o in group.fields
                   if o.value in shown.get(group.source, ()))
    return ('<div class="rp-menu rp-pick" style="background:var(--surface);'
            'margin:0 auto">'
            '<div class="rp-pick-find"><div class="ndt-rig-in" style="margin:'
            '0;display:flex;align-items:center;color:var(--text-faint)">'
            'Find a column</div></div>' + ''.join(out) + '</div>')


#: Where the spreadsheet is on the page: what a run leaves is drawn there,
#: in place of the shape of the file the page shows before one.
RESULTS = '[data-tour="rp-results"]'


def _q_button(text: str, icon: str, props: str, classes: str,
              more: str = '') -> str:
    """
    A ui.button as Quasar draws it, from the props the page gives it:
    flat or unelevated, round, dense, size=xs. Never reached from the
    keyboard: it is looked at, not used.
    """
    said = props.split()
    design = 'unelevated' if 'unelevated' in said else 'flat'
    colour = 'bg-primary text-white' if design == 'unelevated' \
        else 'text-primary'
    kinds = (f'q-btn--{design} '
             + ('q-btn--round' if 'round' in said else 'q-btn--rectangle')
             + f' {colour} q-btn--actionable q-focusable q-hoverable'
             + (' q-btn--no-uppercase' if 'no-caps' in said else '')
             + (' q-btn--dense' if 'dense' in said else ''))
    size = ' style="font-size: 8px;"' if 'size=xs' in said else ''
    inside = (f'<i class="q-icon{" on-left" if text else ""} notranslate '
              f'material-icons" aria-hidden="true" role="img">{icon}</i>'
              + (f'<span class="block">{escape(text)}</span>' if text
                 else ''))
    return (f'<button class="q-btn q-btn-item non-selectable no-outline '
            f'{kinds} {classes}" tabindex="-1" type="button"{more}{size}>'
            '<span class="q-focus-helper"></span><span class="q-btn__content '
            'text-center col items-center q-anchor--skip justify-center row">'
            f'{inside}</span></button>')


def _result() -> str:
    """
    What a run on two rigs leaves, one rig's tab open: the status card
    (status._status_done) over the spreadsheet card (sheet_view.draw), as
    the page draws them, with the rows written by the page's own
    preview.rows_html from made-up joints.

    Drawn where the spreadsheet is, in the place of the shape of the file:
    the status card has a slot of its own just above, empty until a run,
    so the two are spaced as the page spaces its slots. The drag hooks are
    left off the headers (data-rp-col, data-rp-grip): the page's script
    looks for them by key, and would take these for the real columns.
    """
    from datetime import datetime
    from domain.report_fields import FIELDS, SOURCE_TITLES
    from features.reports import look, preview, wording
    keys = ('risers.site_name', 'risers.joint_number', 'risers.serial_number',
            'assessments.assessed_date', 'assessments.status_name')
    heads = [FIELDS[k].title for k in keys]

    def row(joint, serial, when=None, status=None):
        return dict(zip(heads, ('Deepwater Aquila', joint, serial, when,
                                status)))

    rows = [row('DAQ-007', '1105360-007', datetime(2026, 2, 3), 'Confirmed'),
            row('DAQ-014', '1105360-014', datetime(2025, 9, 18), 'Confirmed'),
            row('DAQ-022', '1105360-022'),
            row('DAQ-031', '1105360-031', datetime(2026, 1, 12), 'Confirmed'),
            row('DAQ-038', '1105360-038', datetime(2025, 11, 4), 'Pending')]
    body = preview.rows_html({'heads': heads, 'merge': []},
                             [{'block': n, 'cells': c}
                              for n, c in enumerate(rows)])

    # The status card, as status._status_card draws a finished run.
    said = ' · '.join((
        'Run today at 09:42', '61 reads from Merit',
        f'{wording.counted(37, wording.ONE_ROW["risers"])} with no '
        f'{wording.ATTACHED["assessments"]}'))
    status = (
        '<section class="rp-card rp-status ok">'
        '<div class="rp-status-icon"><i class="q-icon notranslate '
        'material-icons" aria-hidden="true" role="presentation">'
        'check_circle</i></div>'
        '<div class="rp-status-text"><div><div class="rp-status-big">'
        f'1,284 rows from 2 rigs</div><div class="rp-status-small">'
        f'{escape(said)}</div></div></div>'
        + _q_button('Run again', 'refresh', 'flat no-caps dense',
                    'rp-quiet-btn')
        + _q_button('Download .xlsx', 'download', 'unelevated no-caps dense',
                    'rp-small-btn')
        + '</section>')

    # The spreadsheet card, as sheet_view.draw draws it after a run on a
    # report of somebody's own.
    sources = []
    for key in keys:
        if FIELDS[key].source not in sources:
            sources.append(FIELDS[key].source)
    legend = ''.join(
        f'<li><span class="rp-dot" style="background:'
        f'{look.SOURCE_COLOURS.get(s, "#5f6b7a")}"></span>'
        f'{escape(SOURCE_TITLES.get(s, s))}</li>' for s in sources)

    def header(key) -> str:
        found = FIELDS[key]
        colour = look.SOURCE_COLOURS.get(found.source, '#5f6b7a')
        return (
            f'<th class="rp-col" scope="col" title="{escape(found.about)}">'
            '<div class="rp-th"><span><span class="rp-grip" tabindex="-1" '
            f'role="button" title="Drag to move"><span class="material-icons">'
            'drag_indicator</span></span></span>'
            f'<span class="rp-th-text"><span class="rp-th-title">'
            f'{escape(found.title)}</span><span class="rp-th-from"><span '
            f'class="rp-dot" style="background:{colour}"></span>'
            f'{escape(SOURCE_TITLES.get(found.source, "Unknown"))}</span>'
            '</span>'
            + _q_button('', 'more_vert', 'flat round dense size=xs',
                        'rp-th-menu',
                        f' aria-label="Column options: {escape(found.title)}"')
            + '</div></th>')

    rigs = ['Deepwater Aquila', 'Tidal Action']
    tabs = ''.join(
        f'<button class="rp-tab{" on" if tab == rigs[0] else ""}" '
        f'type="button" role="tab" aria-selected='
        f'"{str(tab == rigs[0]).lower()}" tabindex="-1">'
        f'<span>{escape(tab)}</span></button>'
        for tab in preview.workbook_sheets(rigs))
    sheet = (
        '<section class="rp-card" data-tour="rp-sheet">'
        '<div class="rp-card-head"><div><div class="flex items-baseline '
        'gap-2"><h2 class="rp-h">Spreadsheet</h2><span class="rp-note">'
        f'{len(keys)} columns · drag a header to move it</span></div></div>'
        '<div><ul class="rp-legend" aria-label="Where each column comes '
        f'from">{legend}</ul></div></div>'
        f'<div class="rp-tabs" role="tablist">{tabs}</div>'
        '<div class="rp-sheet-wrap"><table class="rp-sheet"><thead><tr>'
        + ''.join(header(k) for k in keys)
        + '<th class="rp-th-add" scope="col">'
        + _q_button('Add column', 'add', 'flat no-caps dense', 'rp-add',
                    ' aria-haspopup="menu"')
        + f'</th></tr></thead><tbody>{body}</tbody></table></div>'
        '<div class="rp-sheet-foot"><div><span>Showing the first '
        f'{PREVIEW_PER_RIG} of 702 rows — the download has them all.</span>'
        '</div><div><span>Sheets: '
        f'{escape(", ".join(preview.workbook_sheets(rigs)))}</span></div>'
        '</div></section>')

    # The two slots, the status's and the spreadsheet's, spaced as the
    # page spaces them (.rp-main and its slots in look.py).
    return ('<div style="display:flex;flex-direction:column;gap:16px;'
            f'min-width:0">{status}{sheet}</div>')


STEPS = (
    Step(
        title='Build a spreadsheet from Merit',
        body='A report is a definition you keep and run again: what each row '
             'is, which records are linked to it, which rows count and which '
             'columns it carries. Run it on your rigs and it comes back as an '
             'Excel workbook.\n\n'
             'It only reads Merit. Nothing is written back.',
        points=('Open a report, or start a new one',
                'Say what each row is and what is linked to it',
                'Choose the columns',
                'Pick the rigs and run it',
                'Check the rows and download the workbook'),
    ),
    Step(
        section='Reports',
        title='Your reports and templates',
        target='.rp-lib-card',
        body='Click a report to open it; hover it to read the whole '
             'definition as a sentence. "Find a report" matches names and '
             'what a report does, so "inspection" finds every report that '
             'links inspections.',
        points=('Your reports are shared by everyone on this deployment: what '
                'you save, others see and can change, and a delete removes it '
                'for everybody. Files already downloaded are not touched',
                'Templates ship with the app and are read-only. The copy '
                'button beside one makes a copy of your own, saved and opened',
                'New report asks one thing first: what each row of the '
                'spreadsheet should be. Choosing it saves the report under a '
                'free name, such as "Every riser"'),
    ),
    Step(
        section='The report',
        title='Every change saves itself',
        target='.rp-head',
        body='There is no Save button. Each change to a report of your own is '
             'saved as you make it, for everyone who uses it, and "Saved" or '
             '"Not saved" beside the name says how the last one went.',
        points=('To try something out on a report others rely on, Duplicate '
                'it and change the copy',
                'On a template this reads "Template · read-only", with Copy '
                'to edit beside it',
                'The pencil renames it; ··· holds Rename, Duplicate and '
                'Delete…'),
    ),
    Step(
        section='The report',
        title='What each row is',
        target='[data-tour="rp-spine"]',
        elsewhere=FOLDED,
        body='The definition reads top to bottom as a sentence, and the '
             'highlighted words are its controls. The first matters most: '
             'everything under it depends on what one row is.',
        points=('Riser: every joint on the rigs, including ones with nothing '
                'linked. Tick "include scrapped and not-in-programme" for the '
                'whole fleet',
                'Assessment or inspection: a row per record, so a joint '
                'assessed twice is two rows',
                'Well, library document, bolt or insert, bolt inspection: a '
                'row each',
                'A choice that does not fit is greyed with the reason. One '
                'that a later change leaves meaningless turns red instead of '
                'being deleted'),
    ),
    Step(
        section='The report',
        title='Which rows count',
        target='[data-tour="rp-where"]',
        elsewhere=FOLDED,
        body='Conditions keep only the rows that match, such as Status is '
             'Confirmed or a date this year. With none, every row of that '
             'kind on the rigs is kept.',
        points=('"+ Condition" adds one; click one to change it',
                '× removes a condition; the × on a value pill takes out just '
                'that value'),
    ),
    Step(
        section='The report',
        title='Making a condition',
        target='.rp-dlg',
        absent='Opens from "+ Condition", from a condition clicked to change '
               'it, or from a column\'s "Filter on this column".',
        sample=_condition,
        body='One condition at a time, then Apply. A value from Merit\'s lists '
             'is ticked rather than typed, so a misspelling cannot quietly '
             'match nothing.',
        points=('Tick several values for any of them',
                'A date: this year (moves on by itself each January), the '
                'last 30 days to 2 years, a given year, before, after or '
                'between',
                'A number: at least, at most or between. Text: contains, is '
                'or is not, whatever its capitals',
                'Any field can also be "is blank" or "is not blank"'),
    ),
    Step(
        section='The report',
        title='Link a record',
        target='[data-tour="rp-link"]',
        elsewhere=FOLDED,
        body='Brings another record onto each row: a riser\'s assessment, '
             'inspection, certificate or its rig\'s wells, or a bolt\'s '
             'inspections. The first word says which of them, and decides '
             'how many rows you get.',
        points=('The latest or the first, by date: one per row',
                'Every one: a row each, so a riser with three inspections is '
                'three rows',
                'Whether there is any, or how many: a Yes/No or a count '
                'column, and nothing else from the record',
                'Conditions under a link choose which records count first: '
                '"the latest assessment where Status is Confirmed" is the '
                'latest confirmed one, not the latest if it happens to be '
                'confirmed',
                'A row with no such record stays, with blank cells, unless '
                '"leave out … with no …" is ticked'),
    ),
    Step(
        section='The report',
        title='Split rows',
        target='[data-tour="rp-split"]',
        absent='Shown only on reports whose rows are risers, assessments or '
               'inspections: other rows have nothing to split.',
        body='Turns each row into several.',
        points=('Each line: six rows a joint, main tube first, blank where '
                'nothing was recorded',
                'Each line with an anomaly: only the lines something was '
                'found on',
                'Each weld: welds A, B and C',
                'Each part: a row for every part an inspection recorded, with '
                'its grade, notes and readings',
                'Where the lines come from a linked assessment, "taking" '
                'decides whether all of a joint\'s lines come from one '
                'assessment, with one date, or each line from its own'),
    ),
    Step(
        section='Spreadsheet',
        title='The columns',
        target='[data-tour="rp-sheet"]',
        elsewhere=OPEN_REPORT,
        body='The header row of the file, each column coloured by the record '
             'it comes from. Before a run the cells are placeholders showing '
             'the file\'s shape, split rows and rows with nothing linked '
             'included.',
        points=('Drag a header to move it, or focus its grip and use the '
                'arrow keys. ⋮ on it filters on that column or removes it',
                'A red column cannot be filled as the report stands; the '
                'reason is under its name',
                '"slower" columns come from each record\'s detail: one more '
                'read from Merit per record',
                'The foot names the sheets the file will have: a Summary, one '
                'per rig and All Rigs'),
    ),
    Step(
        section='Spreadsheet',
        title='Add a column',
        target='.rp-pick',
        absent='Opens from "Add column" at the end of the header row. Greyed '
               'on a template.',
        sample=_columns,
        body='Every column the report can carry, grouped by the record it '
             'comes from. A record that is not linked yet is greyed, saying '
             'what to do first.',
        points=('"Find a column" narrows the list as you type',
                '"Add all" adds a group\'s columns that can be filled now',
                'A tick marks a column already in'),
    ),
    Step(
        section='Run',
        title='Choose the rigs and run',
        target='.rp-runbar',
        elsewhere=OPEN_REPORT,
        body='"Add rig" opens the list: find a rig by name, tick it, then '
             'Done. Beside Run report it says how many reads the run will '
             'make from Merit; the lightning mark means slower columns or '
             'conditions add a read per record.',
        points=('Run report is greyed until a rig is chosen and while '
                'something stops it. What stops it is listed under the bar, '
                'with "Remove what cannot be filled" to clear it in one go',
                'You can leave or reload the page while it runs and come back '
                'to it. Cancel stops it and nothing is downloaded',
                'A change made while it runs means its rows answer the old '
                'report, so they are not shown: run it again'),
    ),
    Step(
        section='Results',
        title='How the run went, and the file',
        target='.rp-status.ok',
        absent=AFTER_RUN,
        sample=_result,
        sample_at=RESULTS,
        body='How many rows came back, how many reads it took, and how many '
             'rows had no linked record. "Download .xlsx" is the workbook, '
             'with every row.',
        points=('No rows says which conditions matched nothing',
                'Run again reads Merit afresh. Files are cleared from the '
                'server after a while, and then Run again makes a new one'),
    ),
    Step(
        section='Results',
        title='Check the rows',
        target='[data-tour="rp-sheet"]:has(.rp-tabs)',
        absent=AFTER_RUN,
        sample=_result,
        sample_at=RESULTS,
        body=f'The spreadsheet fills with the rows that came back. It is '
             f'only a preview: the first {PREVIEW} rows, and '
             f'{PREVIEW_PER_RIG} on each rig\'s tab. The download has them '
             f'all.',
        points=('The tabs follow the workbook: Summary, a sheet per rig, and '
                'All Rigs',
                'Summary counts the rows on each rig'),
    ),
    Step(
        title='That\'s the page',
        body='Open a template and run it on one rig to see the whole of it, '
             'then copy it to make your own.',
    ),
)
