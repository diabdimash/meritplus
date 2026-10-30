"""
The guided tour of the Report Builder, step by step; see ui/tour.py.

The page opens on a report -- somebody's own, or the first template -- so
the builder, the spreadsheet and the run bar are there from the start. The
new-report screen, the condition dialog and everything a run leaves only
exist after something is done, and those steps say what brings them up.
"""

from ui.tour import Step

AFTER_RUN = 'Appears once a run has finished and found rows.'
OPEN_REPORT = ('Shown while a report is open. The new-report screen '
               'takes its place: open a report from the list to see it.')

STEPS = (
    Step(
        title='Build a spreadsheet from Merit',
        body='A report here is a definition you keep and run again: what '
             'each row is, which records hang off it, which rows count and '
             'which columns it carries. Run it on your rigs and it comes '
             'back as an Excel workbook.\n\n'
             'It only reads. A run asks Merit for records and writes '
             'nothing back to it.',
        points=('Open a report from the list on the left, or start a new one',
                'Say what the report is, a line per choice',
                'Choose and arrange the columns of the spreadsheet',
                'Pick the rigs and run it',
                'Look over the rows and download the workbook'),
    ),
    Step(
        section='Your reports',
        title='New report',
        target='.rp-new',
        body='Opens the new-report screen, which starts from one question: '
             'what should each row of the spreadsheet be?',
        points=('Nothing is saved until that is chosen; the bar above says '
                '"Saved once you choose what a row is"',),
    ),
    Step(
        section='Your reports',
        title='Find a report',
        target='.rp-find',
        body='Type to narrow both lists below. A report is found by its '
             'name or by what it does, so "inspection" finds a report that '
             'links inspections whatever it is called.',
        points=('The × in the box clears it and shows everything again',
                '"Nothing here matches." under a list means the search left '
                'none of it'),
    ),
    Step(
        section='Your reports',
        title='Your reports',
        target='[data-tour="rp-own"]',
        body='The reports saved on this deployment, with how many beside the '
             'heading. Click one to open it; hover it to read the whole '
             'definition as a sentence.',
        points=('The coloured dot says what each row of it is: risers, '
                'inspections, wells and so on',
                '⋮ beside a report: Rename, Duplicate, or Delete…',
                'They are kept in one file for everyone using this '
                'deployment: what you save, others see and can change, and '
                'a delete takes it away for everybody',
                'Files already downloaded are not touched by a delete',
                'Past twenty reports the list scrolls, so the templates stay '
                'in reach'),
    ),
    Step(
        section='Your reports',
        title='Templates',
        target='[data-tour="rp-templates"]',
        body='Reports that ship with the app, ready to run. They are '
             'read-only, so one person adjusting a template never changes '
             'it for everybody else.',
        points=('Open one to run it as it is',
                'The copy button beside it makes a copy of your own, named '
                '"… (copy)", saved and opened ready to change',),
    ),
    Step(
        section='New report',
        title='Start a new report',
        target='.rp-start',
        absent='Appears after pressing "New report".',
        body='Choose what one row of the spreadsheet is. Everything else '
             'hangs off that choice: records linked to it, conditions, and '
             'rows split afterwards.',
        points=('"Most asked" is one click: every joint, every line, each '
                'line\'s remaining life from the newest confirmed '
                'assessment that recorded it, with its date',
                'A card per kind of row, each saying what it covers with an '
                'example of what it answers',
                '"Or copy a built-in report" starts from any template',
                'Any of these saves the new report at once under a free name, '
                'such as "Every riser", and opens it'),
    ),
    Step(
        section='The report',
        title='The open report',
        target='.rp-head',
        body='The report in hand: its name, whether it is saved, and the '
             'short line under it saying what it is: kind of row, any '
             'split, the linked records and how many columns.',
        points=('The pencil renames it in place: Enter saves, Esc cancels. '
                'Names must be unique and cannot start or end with a space',
                'Every change is saved as you make it; "Saved" or "Not '
                'saved" beside the name says how the last one went',
                'Duplicate makes a copy of your own under a new name',
                'On a template this reads "Template · read-only" and '
                '"Copy to edit" takes its place',
                '··· holds Rename, Duplicate and Delete…, greyed with the '
                'reason where they do not apply'),
    ),
    Step(
        section='The report',
        title='What the report is',
        target='[data-tour="rp-builder"], .rp-fold',
        elsewhere=OPEN_REPORT,
        body='The definition, read top to bottom as a sentence, a line per '
             'choice: One row per riser, with the latest assessment, where '
             'Status is Confirmed, split into each line. The highlighted '
             'words are the controls: click one to change it.',
        points=('Each choice depends on the ones above it',
                'A choice that does not fit is shown greyed, with the reason '
                'beside it',
                'A change that leaves an earlier choice meaningless marks it '
                'in red instead of deleting it',
                'On a template every control is locked; copy it to change '
                'anything'),
    ),
    Step(
        section='The report',
        title='What each row is',
        target='[data-tour="rp-spine"]',
        elsewhere=OPEN_REPORT,
        body='The one choice everything else depends on. Click the word to '
             'change it.',
        points=('Riser: every joint on the rigs, including ones with nothing '
                'attached',
                'Assessment: every assessment; a joint assessed twice is two '
                'rows',
                'Inspection: every inspection recorded',
                'Well: every well the rigs drilled, latched to unlatched',
                'Library document: every certificate, data book and '
                'disposition in the library',
                'Bolt or insert, and bolt or insert inspection',
                'On risers, a tick takes in scrapped joints and ones not in '
                'the programme as well'),
    ),
    Step(
        section='The report',
        title='Which rows count',
        target='[data-tour="rp-where"]',
        elsewhere=OPEN_REPORT,
        body='Conditions keep only the rows that match, for example Status '
             'is Confirmed, or a date in this year. Without one, every row '
             'of that kind on the rigs is kept.',
        points=('"+ Condition" adds one',
                'Click a condition to change it; its × removes it',
                'Several values ticked show as pills, each with its own × '
                'to take that one value out',
                'A linked record has conditions of its own on the lines '
                'under it, which decide which of those records count'),
    ),
    Step(
        section='The report',
        title='Making a condition',
        target='.rp-dlg',
        absent='Opens from "+ Condition", from a condition clicked to change '
               'it, or from a column\'s "Filter on this column".',
        body='One condition at a time, asked in the terms of its field, then '
             'Apply. Nothing that has a list of values is typed, so a '
             'misspelling cannot quietly match no rows.',
        points=('Field: what the condition is on; greyed fields are grouped '
                'under the reason they cannot be used',
                'A value from a list is ticked, like a spreadsheet filter; '
                'tick several for any of them',
                'A date: this year (moves on by itself each January), in the '
                'last 30 days to 2 years, in a given year, on or before, on '
                'or after, or between',
                'A number: at least, at most or between',
                'Text: contains, is or is not, matched whatever its capitals',
                'Any field can also be "is blank" or "is not blank"'),
    ),
    Step(
        section='The report',
        title='Link a record',
        target='[data-tour="rp-link"]',
        elsewhere=OPEN_REPORT,
        body='Brings another record onto each row: a riser\'s assessment, '
             'inspection, certificate or its rig\'s wells, or a bolt\'s '
             'inspections. The first highlighted word says which of them.',
        points=('The latest or the first: one row each, by date',
                'Every: a row for each, so a riser with three gives three '
                'rows',
                'Whether there is any, or how many: a Yes/No or a count '
                'column, and nothing else from the record',
                'The tick under it leaves out rows that have no such record '
                '(that matches, where it has conditions)',
                'The grey note beside it says how it is read; × removes the '
                'link',
                'Some kinds of row have nothing to link; the button is then '
                'greyed with why'),
    ),
    Step(
        section='The report',
        title='Split rows',
        target='[data-tour="rp-split"]',
        absent='Shown only on reports whose rows are risers, assessments or '
               'inspections: other rows have nothing to split.',
        body='Turns each row into several. Offered for risers, assessments '
             'and inspections, greyed with the reason where the report holds '
             'nothing to split.',
        points=('Each line: six rows a joint, main tube first, blank where '
                'nothing was recorded',
                'Each line with an anomaly: only the lines something was '
                'found on',
                'Each weld: welds A, B and C',
                'Each part: a row for every part an inspection recorded, '
                'with its grade, notes, repair and readings',
                'Where the lines or parts come from a linked record, '
                '"taking" says whether they all come from one record or each '
                'from its own',
                '× stops splitting'),
    ),
    Step(
        section='Spreadsheet',
        title='The spreadsheet',
        target='[data-tour="rp-sheet"]',
        elsewhere=OPEN_REPORT,
        body='The columns as the header row of the file. Before a run it '
             'shows the shape of the file with placeholder cells; after one, '
             'the real rows.',
        points=('The count of columns, and in red how many cannot be filled '
                'as the report stands',
                'The coloured key names the record each colour of column '
                'comes from',
                'Split rows from one record share a block, with the cells '
                'that do not change down it merged, as in the file',
                'The line at the foot names the sheets the file will have: a '
                'Summary, one per rig and All Rigs, or one sheet when there '
                'is no Rig column'),
    ),
    Step(
        section='Spreadsheet',
        title='Each column',
        target='.rp-col',
        elsewhere=OPEN_REPORT,
        body='A header per column, with its name and the record it is read '
             'from. Hover a header for what the column holds.',
        points=('Drag a header to move it, or focus its grip and use the '
                'left and right arrow keys',
                '"slower" means it is read from each record\'s detail: one '
                'more read from Merit per record',
                '⋮ on a header: Filter on this column, or Remove column',
                'A column that cannot be filled turns red with the reason '
                'under its name',
                'On a template the headers are fixed'),
    ),
    Step(
        section='Spreadsheet',
        title='Add a column',
        target='.rp-th-add',
        elsewhere=OPEN_REPORT,
        body='Opens every column the report can carry, grouped by the record '
             'it comes from and then by the headings the record itself has.',
        points=('"Find a column" narrows the list as you type',
                '"Add all" beside a heading adds its columns that can be '
                'filled now; counts are left to pick one by one',
                'A tick marks a column already in; a greyed one says why it '
                'cannot be added yet',
                'Hover an entry for what it holds',
                'Greyed on a template'),
    ),
    Step(
        section='Run',
        title='Choose the rigs',
        target='.rp-runbar .ndt-rigs',
        elsewhere=OPEN_REPORT,
        body='The run bar at the foot of the page, which stays in view on a '
             'tall enough screen. "Add rig" opens the list: find a rig by '
             'name and tick it, then Done.',
        points=('Two rigs show as chips, then "+N more", which opens the '
                'list',
                'The × on a chip takes that rig off',
                'The list counts how many are chosen of all the rigs',
                'The sheets line above follows the rigs chosen'),
    ),
    Step(
        section='Run',
        title='What it will ask Merit for',
        target='.rp-cost',
        elsewhere=OPEN_REPORT,
        body='Before anything runs, how many reads the run will make, counted '
             'in reads rather than minutes because how fast Merit answers '
             'varies. Hover it for the whole line.',
        points=('Plain: so many reads from Merit, a few per rig',
                'With the lightning mark: then one more read per record for '
                'the slower columns or conditions it names',
                '"Add a rig to run this" until a rig is chosen'),
    ),
    Step(
        section='Run',
        title='Run report',
        target='.rp-run',
        elsewhere=OPEN_REPORT,
        body='Runs the report as it stands on the chosen rigs. It is greyed '
             'while a run is going or while something stops it.',
        points=('Greyed until at least one rig is chosen',
                'The builder stays open while it runs',
                'A change made while it runs means its rows answer the old '
                'report, so they are not shown; run it again',),
    ),
    Step(
        section='Run',
        title='What stops a run',
        target='.rp-block',
        absent='Appears under the run bar when something in the report stops '
               'it running, such as a column that cannot be filled.',
        body='Each thing that stops the report running, one per line: no '
             'columns, a link or split that no longer fits, columns that '
             'cannot be filled, or conditions that no longer apply.',
        points=('"Remove what cannot be filled" takes out the columns, '
                'conditions, link or split that no longer fit, in one go, on '
                'your own reports',),
    ),
    Step(
        section='Results',
        title='While it runs',
        target='.rp-status.busy',
        absent='Appears once "Run report" is pressed.',
        body='What the run is doing and how far it has got, with the rigs it '
             'is reading. You can leave or reload the page: in the same '
             'browser it comes back to the run, and the file waits for you.',
        points=('Cancel stops it; nothing is downloaded and the report is '
                'left as it was',
                'If it fails part way, it says the report did not finish and '
                'why, and offers Try again'),
    ),
    Step(
        section='Results',
        title='Download the workbook',
        target='.rp-status.ok',
        absent=AFTER_RUN,
        body='How many rows came back and from where, when it ran, how many '
             'reads it took, and how many rows had no linked record. '
             '"Download .xlsx" saves the workbook.',
        points=('The file opens on a Summary sheet: the report\'s name, when '
                'it was made, rows per rig and the columns',
                'Then a sheet per rig, and All Rigs when there are several',
                'Run again reads Merit afresh',
                'Files are cleared from the server after a while; then it '
                'says so, and Run again makes a new one',
                'No rows says which conditions matched nothing, with Edit '
                'conditions to change them'),
    ),
    Step(
        section='Results',
        title='The rows on screen',
        target='.rp-tabs',
        absent=AFTER_RUN,
        body='The tabs follow the sheets of the file: Summary, each rig, and '
             'All Rigs. The page shows a preview; the download always holds '
             'every row.',
        points=('Up to the first 500 rows of the report, and 100 on each '
                'rig\'s own tab',
                'The line under the table says "Showing the first … of …" '
                'when there is more in the file',
                'A column holding several readings becomes a heading over '
                'the columns it spread into',
                'Above, the definition folds to one line; on your own '
                'reports Edit opens it again'),
    ),
    Step(
        title='That\'s the page',
        body='Open a template and run it on one rig to see the whole of it, '
             'then copy it to make your own. The "Take the tour" button by '
             'the page title brings this back whenever you want it.',
    ),
)
