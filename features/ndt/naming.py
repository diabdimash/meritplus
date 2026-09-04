"""
What an NDT filename says, and what it means on a riser joint.

An NDT project arrives as hundreds of scan files and their data exports, in
whatever folders the crew happened to make, named by whoever was holding the
laptop. The folders are worthless -- the same joint's files are routinely
spread across three of them -- so nothing here looks at a path. The filename is
the record.

    <CLIENT>-<RIG>-<JOINT>-[WHERE-]<WHAT>[-SCAN][anything].ext

The part worth knowing is that WHAT is not an arbitrary code. The four scan
types are the four tubes of a riser joint, which is why there are four:

    MW   the main tube wall
    BR   the booster line
    CK   the choke line
    KL   the kill line

and GW is a girth weld, taken at one of the three places Merit already divides
a joint into -- BOX, MID and PIN. So a parsed filename is not a label to put in
a spreadsheet column; it is a component of a riser that Merit has a record for,
and the whole point of reading the name is to be able to file the scan against
that component.

Two kinds of file are not results and must never be counted as one. A token
beginning CAL is a calibration run, done to prove the kit was working; and
anything with TEST or ELEM in it is somebody's practice scan. Both are kept and
shown, because they were in the folder and a file nobody can account for is
worse than a file in the wrong list, but neither makes a joint any more
complete.
"""

import re
from dataclasses import dataclass
from typing import Optional, Tuple

#: The four tubes, by the code the scanner writes. The name beside each is
#: Merit's, because that is what the scan is eventually filed against.
LINES = {
    'MW': 'Main Tube',
    'BR': 'Mud Boost',
    'CK': 'Choke Line',
    'KL': 'Kill Line',
}

#: The weld type, which unlike the four above is taken at a place rather than
#: on a tube.
WELD = 'GW'

#: Where a weld was taken, in Merit's own division of a joint.
PLACES = {
    'BOX': 'box',
    'MID': 'mainTube',
    'PIN': 'pin',
}

#: A scan number: S2, SC2, SN2, S10. Files without one are the first scan.
SCAN = re.compile(r'^S[A-Z]*\d+$')
FIRST_SCAN = 'S1'

#: Practice files. Matched as substrings because they arrive glued to other
#: words -- TESTNOB is real. The cost is that a joint genuinely called LATEST
#: would be set aside; NDT joints are not, and being told about a file is
#: recoverable in a way that silently counting a practice scan is not.
PRACTICE = ('TEST', 'ELEM')

#: What a campaign's girth weld report is called. A crew writes it as a
#: workbook or a document rather than a scan, one per campaign, and it is
#: evidence for every weld in that campaign rather than for any one joint.
#: Matched on the words rather than the whole name, because the rest of it is
#: the client, the rig and a revision, and none of those are the same twice.
WELD_REPORT = ('girth weld report', 'girthweld report', 'gw report')


def is_weld_report(filename: str) -> bool:
    """
    Whether this is a campaign's girth weld report.

    By its name, which is all there is to go on: it has no scan type and no
    joint in it, so nothing else about it says what it is. Read loosely --
    spaces, underscores and hyphens all read the same -- because the one
    thing that is constant across the names is the words.
    """
    said = str(filename or '').replace(chr(92), '/').rpartition('/')[2].lower()
    for ch in ('_', '-', '.'):
        said = said.replace(ch, ' ')
    said = ' '.join(said.split())
    return any(word in said for word in WELD_REPORT)


#: What a scanner writes and what its export is.
#:
#: .wld stands beside .scn rather than under it: it is what the weld scanner
#: writes, and a weld recorded in one is exactly as much evidence as a weld
#: recorded in the other. Nothing downstream asks which, only whether there is
#: a scan, so a joint whose welds came off the weld scanner counts the same as
#: one whose welds came off the other.
KINDS = {'.scn': 'scan', '.wld': 'scan', '.csv': 'data'}

#: How few pieces a joint id may have. One.
#:
#: It was three, inherited from a script that had no roster to check against
#: and so had to be strict about what it would believe. That strictness became
#: the bug: a campaign naming its files AMS-008-MW.scn has a two-piece id, and
#: rejecting it made the reader fall back to the folder and produce
#: AMS-008-AMS-008, and refuse to lift SCN2 out of AMS-008-SCN2 because doing
#: so would leave two pieces. Both of those were the minimum defending itself.
#:
#: Merit's roster is the check now. A joint id that means nothing matches
#: nothing and is shown as unplaced, which is a better answer than a file that
#: was never read.
LEAST_JOINT_PARTS = 1


@dataclass(frozen=True)
class Name:
    """One filename, read."""

    filename: str
    #: The joint as written, before it is matched against Merit's roster.
    #: Deliberately not corrected here -- see `understood` below.
    joint: str
    #: 'MW', 'BR', 'CK', 'KL' or 'GW'.
    what: str
    #: 'BOX', 'MID' or 'PIN' for a weld; None for a line scan.
    where: Optional[str]
    scan: str
    #: A calibration run rather than a result.
    calibration: bool
    #: 'scan' for .scn and .wld, 'data' for .csv. What the file is, not which
    #: machine wrote it: nothing downstream cares which of the two it was.
    kind: str
    #: Empty when the name was understood, otherwise why it was not.
    trouble: str = ''
    #: The folder the joint id was taken from, when the filename had
    #: none. Worth carrying: it is the one place anything but the name
    #: is read, and somebody should be able to see that it happened.
    from_folder: str = ''

    @property
    def shown(self) -> str:
        """The filename alone. `filename` is the path, its identity."""
        return self.filename.replace(chr(92), '/').rpartition('/')[2]

    @property
    def understood(self) -> bool:
        return not self.trouble

    @property
    def counts(self) -> bool:
        """Whether this file makes a joint any more complete."""
        return self.understood and not self.calibration

    @property
    def component(self) -> Optional[str]:
        """Merit's component this belongs to, where the name says."""
        if self.what == WELD:
            return PLACES.get(self.where or '')
        return 'mainTube' if self.what == 'MW' else None

    @property
    def part(self) -> str:
        """What it is, in words, for a person reading a list."""
        if self.what == WELD:
            place = {'BOX': 'box end', 'MID': 'mid joint',
                     'PIN': 'pin end'}.get(self.where or '', 'unplaced')
            return f'Girth weld, {place}'
        return LINES.get(self.what, self.what)


def _tokens(stem: str) -> list:
    """
    The name in pieces, with the ways it is mistyped already gone.

    Doubled dashes and underscores are separators typed twice or typed wrong;
    an empty piece is never meaningful, so both collapse rather than becoming
    a token that matches nothing.
    """
    return [piece for piece in re.split(r'[-_\s]+', stem.upper()) if piece]


#: Zero typed for the letter O. Real, and not rare: B0X and CAL0UT both turn
#: up, because the number pad is where the hand already is.
_AS_LETTER = str.maketrans('0', 'O')

#: A marker with its scan number written against it rather than beside it:
#: MID2, GW3, MW2. The inspector meant two tokens and typed one.
_GLUED = re.compile(r'^(.+?)(\d+)$')


def _readings(token: str):
    """
    The ways one token might be read, likeliest first.

    Four, and each is a mistake seen in a real campaign: as written; with a
    zero read as the letter O; with a scan number typed against it instead of
    beside it; and with both at once, which is how B0X2 happens.
    """
    yield token, None
    letters = token.translate(_AS_LETTER)
    if letters != token:
        yield letters, None
    glued = _GLUED.match(token)
    if glued:
        base, digits = glued.group(1), glued.group(2)
        yield base, 'S' + digits
        as_letters = base.translate(_AS_LETTER)
        if as_letters != base:
            yield as_letters, 'S' + digits


def _mark(token: str):
    """
    What this token says about the file, if anything.

    Returns (kind, scan) where kind is a line, the weld, a place or 'CAL', and
    scan is set only when the number was typed against the marker. (None, None)
    for a token that says nothing, which is most of them.
    """
    for probe, scan in _readings(token):
        if probe.startswith('CAL'):
            return 'CAL', scan
        if probe in LINES or probe == WELD or probe in PLACES:
            return probe, scan
    return None, None


def _is_calibration(token: str) -> bool:
    """CAL, CALOUT, CAL5, CALIN, CAL0UT -- all of them, one rule."""
    return _mark(token)[0] == 'CAL'


def _anchor(marks: list) -> int:
    """
    Where the joint id stops: the first token that says what the file is.

    Leftmost, not rightmost, and that is the whole trick. Read from the right,
    a name like ...-BOX-S2-GW hands the joint everything up to the final GW,
    inventing a joint that does not exist and that no other file shares. Read
    from the left, BOX ends the joint and the rest describes the scan.
    """
    for at, (kind, _scan) in enumerate(marks):
        if kind is not None:
            return at
    return -1


#: A joint label written as a shape rather than a regex: AMS-### matches
#: AMS-008. Two wildcards, because two is what the shapes actually need and a
#: person should be able to type one without looking anything up.
#:
#:   #   a run of digits
#:   *   a run of letters or digits
#:
#: Everything else is literal and case is ignored. Offered instead of a regex
#: because the people who know how a campaign labels its joints are not the
#: people who want to escape a dash.
SHAPE = {'#': r'\d+', '*': r'[A-Z0-9]+'}


def as_shape(text: str):
    """
    A joint label shape, compiled. None when there is nothing to compile.

    Anchored at a boundary at both ends so AMS-### matches AMS-008 in
    AMS-008-MW but not the 08 inside AMS-0081.
    """
    text = str(text or '').strip().upper()
    if not text:
        return None
    out = []
    for ch in text:
        out.append(SHAPE.get(ch) or re.escape(ch))
    try:
        return re.compile(r'(?<![A-Z0-9])(' + ''.join(out) + r')(?![A-Z0-9])')
    except re.error:
        return None


def find_shape(text: str, shape) -> str:
    """The first thing in this text that looks like a joint label."""
    if shape is None:
        return ''
    found = shape.search(str(text or '').upper())
    return found.group(1) if found else ''


def _joint_folder(folders: str, depth: Optional[int] = None) -> str:
    """
    The nearest folder that looks like it names a joint, or nothing.

    Nearest first, because a campaign nests project / day / joint as often as
    project / joint. A folder is skipped when it says something other than a
    joint: one that is only a marker is a GW or MT folder, and one with no
    digit in it anywhere is a label rather than an identifier.

    This is a guess, and it is the only one in this module. It is allowed
    because it is visible: the joint carries `from_folder`, the page says so,
    and the roster will refuse it anyway if it is wrong. A joint invented from
    a folder called DAY1 comes back as no joint numbered DAY1 on this rig.
    """
    crumbs = [f for f in folders.split('/') if f]
    if depth is not None:
        # Told which level, so no guessing: that folder or nothing. -1 is
        # somebody saying the folders never name a joint here.
        if depth < 0 or depth >= len(crumbs):
            return ''
        return crumbs[depth]

    for folder in reversed(crumbs):
        tokens = _tokens(folder)
        if not tokens:
            continue
        if all(_mark(t)[0] is not None for t in tokens):
            continue                      # a GW or a CAL folder, not a joint
        return folder
    return ''


def _has_number(parts) -> bool:
    """
    Whether these parts amount to a joint id at all.

    A joint has a number in it. Asked of the whole id rather than of the folder
    alone, because a layout of RHI-DODI / 53731-MW.scn has the prefix on the
    folder and the number in the name, and neither half passes on its own.
    """
    return any(ch.isdigit() for part in parts for ch in part)


def read(filename: str, practice: bool = True,
         joint_depth: Optional[int] = None,
         type_depth: Optional[int] = None,
         shape=None) -> Name:
    """
    Read one filename. Never raises: a name it cannot read comes back saying so.

    Nothing is discarded. A file that makes no sense is still a file somebody
    put in the folder, and it is returned with `trouble` set so it can be shown
    rather than dropped -- an NDT project where the tool quietly ignored eleven
    files is worse than one where it lists them.

    `practice` off reads the name as if TEST and ELEM were ordinary words. It
    is how somebody overrules the substring rule for a joint whose real name
    contains one, which is the cost that rule was always going to have.

    `joint_depth` names the folder level that carries the joint id, for when
    somebody has looked at the drop and knows. Without it the nearest folder
    that looks like a joint is used, which is a guess; with it there is no
    guess. -1 means never read a folder at all.
    """
    folders, _, leaf = filename.replace(chr(92), '/').rpartition('/')
    dot = leaf.rfind('.')
    stem, ext = (leaf[:dot], leaf[dot:].lower()) if dot > 0 else (leaf, '')

    def bad(why: str) -> Name:
        return Name(filename=filename, joint='', what='', where=None,
                    scan=FIRST_SCAN, calibration=False,
                    kind=KINDS.get(ext, ''), trouble=why)

    if ext not in KINDS:
        if is_weld_report(filename):
            return bad('girth weld report for the campaign; filed with every '
                       'joint that has a weld')
        return bad(f'not a scan or a data export ({ext or "no extension"}); '
                   f'expected ' + ', '.join(sorted(KINDS)))

    upper = stem.upper()
    if practice:
        for word in PRACTICE:
            if word in upper:
                return bad(f'practice file: the name contains {word}')

    tokens = _tokens(stem)
    marks = [_mark(t) for t in tokens]
    at = _anchor(marks)
    if at < 0 and type_depth is not None:
        # The name says nothing about what kind of scan this is, and somebody
        # has said which folder level does. PROJECT/GW/AMS-001.scn is a girth
        # weld on joint AMS-001, and only the folder can say the first half.
        crumbs = [f for f in folders.split('/') if f]
        if 0 <= type_depth < len(crumbs):
            for token in _tokens(crumbs[type_depth]):
                kind, glued = _mark(token)
                if kind and kind != 'CAL':
                    tokens = tokens + [token]
                    marks = marks + [(kind, glued)]
                    at = len(tokens) - 1
                    break

    if at < 0:
        return bad('no scan type in the name (expected one of '
                   + ', '.join([*LINES, WELD]) + ')')

    joint_parts, rest = tokens[:at], tokens[at:]

    # A scan number is written wherever the inspector got to it, including
    # before the type -- TO-DDS3-005-S2-MW. Left in the joint id it makes a
    # second joint out of the same pipe, so it is lifted out; but only while
    # what remains is still a joint id, so a rig genuinely called S2 keeps its
    # name and the file goes to review rather than losing a part quietly.
    ahead = [t for t in joint_parts if SCAN.match(t)]
    if ahead and len(joint_parts) - len(ahead) >= LEAST_JOINT_PARTS:
        joint_parts = [t for t in joint_parts if not SCAN.match(t)]
    else:
        ahead = []

    from_folder = ''

    # A shape somebody typed beats every rule below it. It is the answer to
    # "how are the joints labelled here", and once that is known the rest of
    # the name is decoration: the whole path is searched, so a joint written
    # on the folder and a joint written in the name are found the same way,
    # and the pieces-and-prefixes reasoning is not consulted at all.
    if shape is not None:
        told = find_shape(filename, shape)
        if not told:
            return bad('nothing in the path looks like the joint label given')
        joint_parts = _tokens(told)
    elif len(joint_parts) < LEAST_JOINT_PARTS and folders:
        # A campaign laid out one folder per joint names its files MW.scn, and
        # writes the joint on the folder instead. The filename is still what
        # says which tube; only the joint id is taken from the path, and only
        # when the filename could not supply one, so a file that landed in the
        # wrong folder is still read by its own name.
        from_folder = _joint_folder(folders, joint_depth)
        if from_folder:
            with_folder = _tokens(from_folder) + joint_parts
            if _has_number(with_folder):
                joint_parts = with_folder
            else:
                from_folder = ''      # a label like SCANS, not a joint

    if len(joint_parts) < (1 if from_folder else LEAST_JOINT_PARTS):
        return bad(f'joint id is only {len(joint_parts)} part(s) before '
                   f'{rest[0]}; expected client, rig and number')

    said = marks[at:]
    kinds = [kind for kind, _ in said]
    what = next((k for k in kinds if k in LINES or k == WELD), '')
    where = next((k for k in kinds if k in PLACES), None)
    # A scan number written against its marker -- MID2 -- counts the same as
    # one written beside it, and is taken first because it is unambiguous.
    glued = next((sc for _, sc in said if sc), None)
    scan = glued or next((t for t in rest if SCAN.match(t)),
                         ahead[0] if ahead else FIRST_SCAN)
    calibration = 'CAL' in kinds

    if not what:
        # Reached by a name anchored on a place or a calibration token with no
        # type after it: CLIENT-RIG-005-BOX-S2. It is a weld by every other
        # sign, and saying so is better than sending it to review for a letter
        # pair the inspector left off.
        what = WELD if (where or calibration) else ''
    if not what:
        return bad('a place but no scan type in the name')

    return Name(filename=filename, joint='-'.join(joint_parts), what=what,
                where=where, scan=scan, calibration=calibration,
                kind=KINDS[ext], from_folder=from_folder)


#: A run of digits with letter O typed for zero. Only fires on a token that is
#: otherwise all digits, so 10FT and 1OMHZ are left alone.
_OH = re.compile(r'^[0-9O]+$')


def tidy(joint: str) -> str:
    """
    The joint id with the unambiguous mistypings put right.

    Only the ones that cannot mean anything else: a letter O inside a run of
    digits is a zero, because there is no joint numbered with a letter. Rig
    name misspellings -- DSS3 for DDS3 -- are deliberately NOT corrected here.
    They were, by a hardcoded rule, and a hardcoded rule cannot tell a typo
    from a rig that really is called DSS. Merit knows every joint on the rig;
    matching against that roster settles it with evidence instead of a guess,
    which is what features/ndt/match.py does.
    """
    out = []
    for token in joint.upper().split('-'):
        if _OH.match(token) and 'O' in token:
            token = token.replace('O', '0')
        out.append(token)
    return '-'.join(out)


def number_of(joint: str) -> Tuple[str, str]:
    """
    A joint id split into what identifies the rig and what identifies the joint.

    The last piece is the joint number and everything before it says whose rig
    it is. Kept apart because matching wants them apart: the number is what
    appears on Merit's joint, the prefix is what tells two rigs apart.
    """
    parts = tidy(joint).split('-')
    return '-'.join(parts[:-1]), parts[-1] if parts else ''
