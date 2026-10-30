"""
The guided tour of the COS Generator, step by step; see ui/tour.py.

The page has two modes and only the one in hand is on screen. The tour
walks the spreadsheet mode first, because that is what the page opens on,
then the output panel, then the existing-certificates mode, whose parts say
what brings them up when the tour is taken in the other mode. Results,
downloads and filing only exist once a run has finished, and say so too.
"""

from ui.tour import Step

EXISTING_MODE = 'Shown when "Existing certificates" is chosen at the top ' \
                'of the page.'
AFTER_RUN = 'Appears once a generate run has finished.'
SHEET_MODE = 'Shown while "From a spreadsheet" is chosen at the top ' \
             'of the page.'

STEPS = (
    Step(
        title='Certificates of service for a rig\'s joints',
        body='This page writes a certificate of service for each joint on a '
             'joint list, from a Word template, and can file the finished '
             'certificates in Merit against the joints they belong to. It '
             'can also file certificates that were made somewhere else.\n\n'
             'Nothing is written to Merit until you press a "File in Merit" '
             'button and confirm in the window that follows. Filing cannot '
             'be undone from here.',
        points=('Choose what you are doing',
                'Say who the certificates are for and which template to use',
                'Bring in the joint list, and fill its gaps from Merit if '
                'you want',
                'Check the joints and generate',
                'Download the certificates, and file them in Merit'),
    ),
    Step(
        section='What are you doing',
        title='Choose what you are doing',
        target='.choice-row',
        body='Two modes. "From a spreadsheet" generates new certificates '
             'from a joint list. "Existing certificates" files documents '
             'that were generated elsewhere. Only the chosen mode\'s fields '
             'and buttons are on screen.',
        points=('The number beside each band fills in once that band has '
                'been answered, so the form shows how far you have got',),
    ),
    Step(
        section='Common to every certificate',
        title='Customer',
        target='[data-tour="cos-customer"]',
        body='Who the certificates are for. The list holds every customer '
             'that has a code and every account Merit holds. A name that '
             'is not on the list can be typed: press Enter to use it.',
        points=('The customer\'s code is the first part of every certificate '
                'number, so a customer without a code cannot be used to '
                'build one',
                'Below the numbering, the page names any customer or rig '
                'that has no code yet'),
    ),
    Step(
        section='Common to every certificate',
        title='Customer and rig codes',
        target='[data-tour="cos-codes"]',
        body='Opens the codes window: one list for customers and one for '
             'rigs, each with the name, what the certificate prints, and the '
             'code that goes into the certificate number.',
        points=('Add an entry in the row at the foot of each list; a rig '
                'has to be one of Merit\'s own rigs',
                '"Prints as" is what the certificate says. Left blank, it '
                'prints the name',
                'A code is letters and digits only, at most 16',
                'A name cannot be edited: remove the entry and add it again',
                '"Add them" offers rigs whose code Merit already shows in '
                'brackets in the rig\'s name',
                'Nothing is kept until "Save codes". The codes are shared, '
                'so saving changes them for everyone using this page'),
    ),
    Step(
        section='Common to every certificate',
        title='Rig',
        target='[data-tour="cos-rig"]',
        body='The rig the joints are on, picked from Merit\'s rigs and the '
             'rigs with codes. It cannot be typed freely: filling from '
             'Merit and filing in Merit both work on that rig\'s joints.',
        points=('The rig\'s code is the second part of the certificate '
                'number',
                'A warning shows under it when a rig has a code but no rig '
                'of that name in Merit, since nothing could be filled or filed '
                'against it',
                'The certificate prints the rig as the codes window says, '
                'not necessarily as Merit names it'),
    ),
    Step(
        section='Common to every certificate',
        title='Riser type and project number',
        target='[data-tour="cos-riser"]',
        body='Printed on every certificate in the run exactly as typed. '
             'Both can be left blank, and then print blank.',
    ),
    Step(
        section='The document',
        title='Template',
        target='[data-tour="cos-template"]',
        elsewhere=SHEET_MODE,
        body='The Word template each certificate is written from. The first '
             'one on the list is chosen to start with. "No template found" '
             'means there is none to generate from yet.',
    ),
    Step(
        section='The document',
        title='Certificate templates',
        target='[data-tour="cos-templates"]',
        elsewhere=SHEET_MODE,
        body='Opens the templates window, to add, download or remove the '
             'Word templates on offer.',
        points=('Drop a .docx to add it. It has to carry the fields, written '
                'like #certNum# and #SerialNum#; one with none is refused',
                'When one is added, the window names any field it lacks; '
                'those stay blank on the certificate',
                'The download arrow gives a copy to edit and upload again',
                'Removing a built-in template only hides it: "Put back" '
                'returns it. Removing an added one deletes it',
                'An added template with a built-in one\'s name takes its '
                'place'),
    ),
    Step(
        section='The document',
        title='Year and revision',
        target='[data-tour="cos-numbering"]',
        elsewhere=SHEET_MODE,
        body='The last two parts of the certificate number: the year it is '
             'issued, written as two digits, and the revision, which starts '
             'at 1 and goes up for a reissue.\n\n'
             'Underneath, once the customer and rig both have codes, is the '
             'shape of the number this run builds: customer, rig, joint, '
             'serial, year, revision.',
        points=('These are used when the certificate number is built by a '
                'fill from Merit. Generate prints the number already in '
                'the table, so after changing them use "Fill everything" or '
                'edit the numbers',
                'Dashes are taken out of the joint and serial in the number'),
    ),
    Step(
        section='The document',
        title='PDF, Word or both',
        target='[data-tour="cos-formats"]',
        elsewhere=SHEET_MODE,
        body='What each certificate is written as. PDF is ticked to start '
             'with; Word is not.',
        points=('A PDF needs Microsoft Word or LibreOffice on the machine '
                'running this app. Without either, Generate says so and '
                'stops; untick PDF to get Word files instead',),
    ),
    Step(
        section='The document',
        title='Bring in the joint list',
        target='[data-tour="cos-joint-list"]',
        elsewhere=SHEET_MODE,
        body='Drop one Excel workbook (.xlsx or .xlsm) here, or browse for '
             'it. What is in the sheet is what goes on the certificates: '
             'nothing is read from Merit when it is uploaded.',
        points=('Headings on row 5, joints from row 6, read by column letter',
                'B certificate number, C serial, D RFID, E customer '
                'reference, F buoyancy, G zones, H last inspection, I next '
                'inspection by',
                'A row needs a serial in C or a reference in E, or it is '
                'not read as a joint',
                'Uploading a sheet replaces the joints in the table, all '
                'ticked'),
    ),
    Step(
        section='Joints',
        title='The joints, editable',
        target='[data-tour="cos-joints"]',
        elsewhere=SHEET_MODE,
        body='Every joint from the sheet, one row each. Every cell can be '
             'edited here instead of going back to Excel. The heading counts '
             'the joints, how many are ticked, and how many cannot be '
             'certified yet.',
        points=('The tick on each row decides what Fill, Generate and the '
                'other buttons act on; the tick in the heading ticks or '
                'unticks them all',
                'Edited cells are marked',
                'Type dates like 10-Aug-26. Text that is not a date is kept '
                'as typed and stops the row being certified',
                'Changing the buoyancy rewrites the zones: Slick is A, B, C, '
                'D, E; a rated joint is B, C, D',
                'The cross at the end removes the joint from this list only'),
    ),
    Step(
        section='Joints',
        title='Joints that need a look',
        target='.sheet-row',
        absent='Appears once there are joints in the table.',
        body='The marks at the end of a row say what is wrong with it. Hover '
             'over a mark for the reason.',
        points=('A red mark: no certificate can be written. It lacks a '
                'certificate number, a serial, or a last or next inspection '
                'date that reads as a date',
                'An amber mark: something a fill could not complete, such as '
                'a joint not on that rig in Merit or no inspection found',
                'An arrow, once a fill has found the joint, opens it in '
                'Merit'),
    ),
    Step(
        section='Footer',
        title='What the page says',
        target='[data-tour="cos-footer"]',
        body='Messages land here: how many joints were read, what a fill '
             'changed, and why a button refused. The buttons for the mode '
             'in hand sit beside them.',
        points=('While something runs, the buttons give way to what is '
                'running. Leave the page open: reloading it loses the joint '
                'list',),
    ),
    Step(
        section='Footer',
        title='Fill the gaps from Merit',
        target='[data-tour="cos-fill"]',
        elsewhere=SHEET_MODE,
        body='Reads the ticked joints on the rig from Merit, and '
             'fills only the cells that are empty. Anything already in the '
             'sheet stays as it is.',
        points=('Needs the customer and rig chosen, both with codes, and '
                'the rig one Merit knows',
                'Fills the certificate number, serial or reference, buoyancy '
                '(Slick, or the water depth in feet), zones, the last '
                'inspection, and the next inspection a year after it',
                'The column that names the joint is never changed, and RFID '
                'is never filled',
                'It only reads from Merit. Your file is unchanged until you '
                'download the sheet'),
    ),
    Step(
        section='Footer',
        title='Fill everything from Merit',
        target='[data-tour="cos-fill-all"]',
        elsewhere=SHEET_MODE,
        body='The same read, but every filled column is worked out again '
             'and, wherever Merit has a value, written over what is there, '
             'including cells somebody has already checked or typed.',
        points=('The serial or reference that names the joint is still left '
                'alone',
                'Use it after changing the year or revision, to rebuild the '
                'certificate numbers'),
    ),
    Step(
        section='Footer',
        title='Add a joint by hand',
        target='[data-tour="cos-add"]',
        elsewhere=SHEET_MODE,
        body='Adds an empty, ticked row to the table to type into, for a '
             'joint that is not on a sheet, or for a list with no sheet at '
             'all.',
    ),
    Step(
        section='Footer',
        title='Start a joint list in Excel',
        target='[data-tour="cos-blank"]',
        elsewhere=SHEET_MODE,
        body='Downloads an empty workbook laid out exactly as this page '
             'reads one, to fill in and upload.',
        points=('Room for 20 joints, from row 6',
                'The serial and reference columns are marked; only one of '
                'them is needed',
                'Buoyancy and zones are dropdowns, and dates are set out as '
                'a certificate writes them'),
    ),
    Step(
        section='Footer',
        title='Download the sheet',
        target='[data-tour="cos-download-sheet"]',
        elsewhere=SHEET_MODE,
        body='Hands back the uploaded workbook with the table written into '
             'it, as a copy ending in "_filled". Its header block, '
             'formatting and other columns are kept, and your original file '
             'is not touched.',
        points=('Each joint goes back to the row it came from. Ticks make '
                'no difference to what is written back',
                'A joint removed from the table is left in the workbook as '
                'it was; a joint added by hand goes below the last row',
                'A cell emptied in the table is not emptied in the workbook',
                'Joints typed in with no sheet come back as a new workbook'),
    ),
    Step(
        section='Footer',
        title='Generate',
        target='[data-tour="cos-generate"]',
        elsewhere=SHEET_MODE,
        body='Writes one certificate per ticked joint, from the table as it '
             'stands. The button counts them. It does not read the joints '
             'from Merit, and nothing goes to Merit.',
        points=('Refused, with the first joint named, if any ticked joint '
                'cannot be certified yet: fill it, type it in, or untick it',
                'The customer and rig print as the codes window says; riser '
                'type and project number as typed',
                'Each file is named "COS Letter_" and its certificate number',
                'The run shows in Output below as it goes'),
    ),
    Step(
        section='Output',
        title='Output',
        target='[data-tour="cos-results"]',
        body='Every run started from this page in this session, newest '
             'first, the last six of them: generating and filing alike. A '
             'run still going shows a progress bar, and a reload picks it '
             'up again.',
        points=('A filing run shows how many were filed and how many Merit '
                'refused',
                'An amber mark on a finished run means Merit refused some; '
                'red means it refused them all, or the run failed'),
    ),
    Step(
        section='Output',
        title='Download the certificates',
        target='[data-tour="cos-download"]',
        absent=AFTER_RUN,
        body='"Download all" gives every certificate in the run as one zip, '
             'or the file itself when there is only one. '
             'Each certificate is also listed under the run with its size '
             'and a download arrow of its own.',
        points=('Finished files are cleared from the server in time; any '
                'that are gone are named rather than left out quietly',),
    ),
    Step(
        section='Filing',
        title='File a generated run in Merit',
        target='[data-tour="cos-file-run"]',
        absent=AFTER_RUN,
        body='Files the ticked certificates of the run against their joints '
             'on the rig in Merit, each matched by its serial number, '
             'with the number and dates it was generated with.',
        points=('Every certificate not yet filed starts ticked; untick any '
                'that should not go',
                'One already in Merit shows a green tick and no box, so it '
                'cannot be filed twice',
                'One Merit refuses does not stop the rest',
                'Filing writes to the customer\'s records and cannot be '
                'undone here'),
    ),
    Step(
        section='Filing',
        title='What they are filed as',
        target='[data-tour="cos-filing"]',
        absent='Opens when a "File in Merit" button is pressed.',
        body='Before anything is sent, a window asks what Merit should '
             'record. Nothing goes until its "File in Merit" button is '
             'pressed; Cancel sends nothing.',
        points=('Issued by: the name Merit records, and required',
                'Document number: the certificate number, the serial, or the '
                'customer reference. It shows what the first one goes in as',
                'A joint with nothing in the chosen column is refused',
                'Current certificate: on, Merit shows it against the joint '
                'and stands the previous one down; off, it is filed as a '
                'copy for the record',
                'All three are remembered for you next time'),
    ),
    Step(
        section='Existing certificates',
        title='Rig to file against',
        target='[data-tour="cos-site"]',
        elsewhere=EXISTING_MODE,
        body='The rig whose joints the certificates belong to. Each '
             'certificate is matched to a joint on this rig by its serial '
             'number.',
    ),
    Step(
        section='Existing certificates',
        title='Drop the certificates',
        target='[data-tour="cos-certificates"]',
        elsewhere=EXISTING_MODE,
        body='Drop PDF or Word certificates here, as many as you like. The '
             'serial comes from the filename and the dates from inside the '
             'document, so each file has to be named by its certificate '
             'number, as this app names them.',
        points=('Each is listed with its serial and dates, or with why it '
                'cannot be filed',
                'Refused: a name that is not a certificate number, dates that '
                'cannot be read, or a document that disagrees with its name',
                'Readable ones arrive ticked; untick any that should not go',
                'After filing, each shows what Merit said about it'),
    ),
    Step(
        section='Existing certificates',
        title='File them in Merit',
        target='[data-tour="cos-file-certificates"]',
        absent=EXISTING_MODE,
        body='Files the ticked certificates against their joints on the '
             'chosen rig, after the same window asking what they are filed '
             'as. The button counts them.',
        points=('One filed here loses its box, so it cannot be sent twice',
                'Filing cannot be undone here'),
    ),
    Step(
        title='That\'s the page',
        body='Choose a customer and rig, drop a joint list, and press '
             'Generate to start. The "Take the tour" button by the page '
             'title brings this back whenever you want it.',
    ),
)
