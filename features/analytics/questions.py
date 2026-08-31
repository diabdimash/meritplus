"""
What the dashboard asks Merit, and what it works out for itself.

Merit was asked directly, from inside the app, and the riser row turned out to
carry almost everything:

    account          {id, name}
    rig              {id, name}
    status           {id}                  -- damage severity, SLIGHT..SEVERE
    certificateIssueDate / certificateExpirationDate
    assessment       {nextInspectionDate, nextInspectionType, riserState}

So one request per rig answers certificates, when the next inspection falls
due and of what type, where the joint is in its life, and how damaged it is.
The fleet is 52 requests. Merit's own expired/overdue/valid filters are not
used: asked directly, each returned the whole rig, and a dashboard built on
them would have called every joint expired.

Two scales here are easy to confuse and must not be. `condition` is damage --
SLIGHT, MODERATE, SIGNIFICANT, SEVERE. `state` is where the joint is in its
life -- Preserved, In Repair, Active, Scrapped, Not in Program. Merit's own
dashboard excludes Scrapped and Not in Program from every count, and so does
this, because a scrapped joint with a lapsed certificate is not work.

Workflow states -- an inspection or assessment sitting in DRAFT or PENDING --
come from the two searches in core.api_client, not from here.

Nothing in this module draws anything.
"""

from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Callable, Dict, List, Optional, Sequence

from core.api_client import MeritAPIClient
from core.logger import logger
from domain import catalog
from features.analytics import palette

MONTHS_AHEAD = 12

#: Not lapsed yet, but close enough to plan around.
#:
#: The default, not the rule. How far ahead is worth planning is a question
#: about how the fleet is run -- how long a joint waits for a slot, how far
#: out the schedule is written -- and sixty days was one answer to it baked in
#: as though it were Merit's. Everything that reads it takes a `soon` argument
#: and falls back here, so a page can widen the horizon without a second
#: definition of "expiring" existing anywhere.
SOON = timedelta(days=60)


def horizon(soon=None) -> timedelta:
    """How far ahead counts as soon: what was asked for, or the default."""
    if soon is None:
        return SOON
    return soon if isinstance(soon, timedelta) else timedelta(days=int(soon))

#: States Merit leaves out of every count on its own dashboard, and so does
#: this: a scrapped joint with a lapsed certificate is not work anybody has.
NOT_COUNTED = (4, 5)          # Scrapped, Not in Program

#: The two things that fall due, kept apart because they are different work.
CERTIFICATE, INSPECTION = 'certificate', 'inspection'

#: How near an inspection has to be to the date it was due to count as having
#: covered it. Merit's own rule, kept so the two agree: an inspection is not
#: the one that was due if it happened half a year early.
COVERS_WITHIN = timedelta(days=90)

#: Inspection types that satisfy a due date. Merit's rule says so in as many
#: words: "This will ignore ad hoc inspections."
COUNTS_AS_INSPECTION = ('major', 'annual')

#: The two kinds, which are different jobs on different clocks. A joint can be
#: due a major while its annual is years away, and the assessment that sets the
#: dates sets them separately and labels them separately.
MAJOR, ANNUAL = 'major', 'annual'

INSPECTION_WORDS = {MAJOR: 'Major', ANNUAL: 'Annual', '': 'Inspection'}

#: Conditions a joint cannot go back to work on. Merit's scale puts 5 at
#: "Severe damage or deterioration", and a major inspection that ends there has
#: not finished the job: the joint owes another one whatever its next date says,
#: because it cannot return to service without a valid condition.
#:
#: Applied on the condition itself rather than on which inspection found it.
#: The riser row carries the condition and not the inspection that set it, and
#: a joint at 5 cannot work regardless of who noticed -- erring the other way
#: would let a joint back into service on a technicality about provenance.
BLOCKS_RETURN = (5,)

#: Remaining life at or below this means the same thing. It lives on the
#: assessment detail -- one request per riser -- so nothing populates it yet;
#: the rule is written for it so that switching it on is a matter of filling
#: the field rather than finding every place that needed to know.
SPENT_LIFE = 0.0


def inspection_kind(name) -> str:
    """
    Which of the two an inspection or a due date is, or '' for neither.

    Ad hoc lands here as '' along with anything Merit adds later, which is
    right: neither satisfies a due date, and neither is one.
    """
    low = str(name or '').strip().lower()
    return low if low in (MAJOR, ANNUAL) else ''

#: Where a date stands, from palette.py. Overdue borrows the top of the
#: condition ramp because it is the same kind of fact -- this needs attention
#: now -- rather than a sixth hue that has to be learned separately.
STATE_COLOURS = {
    'expired': palette.CONDITION[5],
    'expiring': palette.stage('inspecting'),
    'valid': palette.stage('settled'),
    'done': palette.stage('certificate_due'),
    'unknown': palette.stage('out'),
}
STATE_WORDS = {
    'expired': 'Expired', 'expiring': 'Expiring soon',
    'valid': 'In certificate', 'done': 'Done, not assessed',
    'unknown': 'No date',
}
DUE_WORDS = {
    'expired': 'Overdue', 'expiring': 'Due soon',
    'valid': 'Scheduled', 'done': 'Inspected, awaiting assessment',
    'unknown': 'No date',
}

#: Damage severity as an ordered ramp, from palette.py. Condition is a scale,
#: so it reads as one: worse is further along rather than a different hue that
#: has to be looked up.
CONDITION_COLOURS = {grade: palette.condition(grade)
                     for grade in (1, 2, 3, 4, 5)}


def _moment(value) -> Optional[datetime]:
    """Merit sends epoch seconds; some endpoints send milliseconds."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000 if value > 1e10 else value)
    except (ValueError, OSError, OverflowError):
        return None


def condition_words(code: Optional[int]) -> str:
    """
    Damage severity, in words somebody can read.

    Merit calls the best grade NONE, meaning no damage found. Title-cased that
    becomes "None", which on a page of dates and numbers reads as a missing
    value -- so the one grade that is good news looked like absent data. It is
    spelled out instead.
    """
    if code is None:
        return ''
    if code == 1:
        return 'No damage'
    name = catalog.riser_status_name(code)
    return name.title() if name else ''


def _standing(due: Optional[datetime], now: datetime, soon=None) -> str:
    """Where a date stands relative to today. One rule for both kinds of work."""
    if due is None:
        return 'unknown'
    if due < now:
        return 'expired'
    return 'expiring' if due <= now + horizon(soon) else 'valid'


@dataclass(frozen=True)
class Joint:
    """One riser and everything the row said about it."""
    riser_id: str
    joint_number: str
    serial: str
    account: str = ''
    rig: str = ''
    #: Damage severity, 1..5. Not the same scale as `state`.
    condition: Optional[int] = None
    #: Where the joint is in its life, 0..5.
    state: Optional[int] = None
    issued: Optional[datetime] = None
    expires: Optional[datetime] = None
    next_inspection: Optional[datetime] = None
    inspection_type: str = ''
    #: The most recent confirmed Major or Annual inspection on this joint, once
    #: apply_inspections has been over it. None means none was read, which is
    #: not the same as none exists.
    last_inspected: Optional[datetime] = None
    #: The same, kept apart by kind, because they are different jobs on
    #: different clocks and an annual does not discharge a major.
    last_major: Optional[datetime] = None
    last_annual: Optional[datetime] = None
    #: Years left in the worst component, where it has been read. None means
    #: nobody looked, which is not the same as none left -- see SPENT_LIFE.
    remaining_life: Optional[float] = None

    @property
    def counted(self) -> bool:
        """Scrapped and out-of-programme joints are nobody's work."""
        return self.state not in NOT_COUNTED

    def certificate_state(self, now: datetime, soon=None) -> str:
        return _standing(self.expires, now, soon)

    @property
    def due_kind(self) -> str:
        """
        Which kind the next date is for: major, annual, or unstated.

        The riser row carries one next date and the type that goes with it,
        which is the soonest of the two the assessment set. So this says which
        job is next, not which jobs exist.
        """
        return inspection_kind(self.inspection_type)

    @property
    def due_words(self) -> str:
        """'Major', 'Annual', or 'Inspection' where the row does not say."""
        return INSPECTION_WORDS[self.due_kind]

    @property
    def last_of_due_kind(self) -> Optional[datetime]:
        """
        The last confirmed inspection of the kind that is actually due.

        An annual does not discharge a major. Merit's rule pairs them --
        "no major / annual inspection in Confirmed State, that is not earlier
        than 90 days before the next major / annual inspection date" -- and
        this compared against whichever inspection came last, whatever kind it
        was, so an annual closed out a major that nobody had done.

        Where the row does not say which kind is due, the newest of either is
        the best that can be said, and saying nothing would report every such
        joint as never inspected.
        """
        if self.due_kind == MAJOR:
            return self.last_major
        if self.due_kind == ANNUAL:
            return self.last_annual
        return self.last_inspected

    @property
    def fit_to_return(self) -> bool:
        """
        Whether the joint is in a state it can go back to work in.

        A major inspection that ends in condition 5, or with nothing left in
        the worst component, has not finished the job. The joint cannot return
        to service without a valid condition, so it owes another inspection
        whatever its next date says -- an inspection that produced an
        unusable answer is not an inspection that has been done.

        Remaining life is only counted where it was actually read. None means
        nobody looked, and treating that as nothing left would put the whole
        fleet out of service on missing data.
        """
        if self.condition in BLOCKS_RETURN:
            return False
        if self.remaining_life is not None and self.remaining_life <= SPENT_LIFE:
            return False
        return True

    @property
    def why_unfit(self) -> str:
        """Said on the row, because "due" without a reason is not actionable."""
        if self.condition in BLOCKS_RETURN:
            return f'condition {self.condition} - not fit to return to service'
        if self.remaining_life is not None and self.remaining_life <= SPENT_LIFE:
            return 'no remaining life - not fit to return to service'
        return ''

    def inspected_since_due(self) -> bool:
        """
        Whether the inspection that was due has in fact happened.

        Merit's own rule: a joint is not due when an inspection of the kind
        due sits in Confirmed state and is no earlier than ninety days before
        the date it was due. The assessment that would set the next date may
        not have been written yet, so the riser row still carries the old one
        -- which is why a joint inspected last week can read as years overdue.

        An inspection that left the joint unfit to return does not count, however
        recent. It happened; it did not settle anything.
        """
        if not self.fit_to_return:
            return False
        last = self.last_of_due_kind
        if last is None or self.next_inspection is None:
            return False
        return last >= self.next_inspection - COVERS_WITHIN

    def inspection_state(self, now: datetime, soon=None) -> str:
        """
        Where the next inspection stands.

        No next date means due, which is Merit's rule and was not mine. Its
        four clauses say a joint is due when there is no major or annual
        inspection on file and no assessment setting a future date, and again
        when the most recent assessment sets no next date at all. Both arrive
        here as an empty nextInspectionDate, and both were being shown as "no
        date" -- a joint nobody has ever inspected read as a joint with nothing
        to do.

        "done" stays its own answer: the inspection has happened and nothing
        says when the next one is, because that is the assessment's job. Those
        joints need an assessment, not an inspector.
        """
        if not self.fit_to_return:
            # Owed now, whatever the next date says. A joint that cannot go
            # back to work is not "valid until March".
            return 'expired'
        if self.inspected_since_due():
            return 'done'
        if self.next_inspection is None:
            # Merit counts it due and cannot say from when; neither can this,
            # because the riser row carries no assessment date and no date the
            # joint was added.
            return 'expired'
        return _standing(self.next_inspection, now, soon)

    @property
    def inspection_date_known(self) -> bool:
        """Whether anything says when this joint's inspection falls due."""
        return self.next_inspection is not None

    def due(self, kind: str) -> Optional[datetime]:
        return self.expires if kind == CERTIFICATE else self.next_inspection

    def days_left(self, now: datetime, kind: str = CERTIFICATE) -> Optional[int]:
        due = self.due(kind)
        return None if due is None else (due - now).days

    def soonest(self) -> Optional[datetime]:
        """
        Whichever falls first, the certificate or the inspection.

        The planning question is "when does this joint next need something",
        and a joint whose certificate is fine but whose inspection is overdue
        needs something now. Filtering on either one alone hides the other.
        """
        dates = [when for when in (self.expires, self.next_inspection) if when]
        return min(dates) if dates else None

    def standing(self, now: datetime, soon=None) -> str:
        """Where the soonest of the two dates puts this joint."""
        return _standing(self.soonest(), now, soon)

    def within(self, now: datetime, days: Optional[int]) -> bool:
        """Whether anything is due on this joint inside that many days."""
        if days is None:
            return True
        due = self.soonest()
        return due is not None and (due - now).days <= days

    def mentions(self, text: str) -> bool:
        """Whether a search box would find this joint."""
        wanted = (text or '').strip().casefold()
        if not wanted:
            return True
        squashed = wanted.replace('-', '').replace(' ', '')
        for field_value in (self.joint_number, self.serial, self.rig,
                            self.account):
            value = (field_value or '').casefold()
            if wanted in value or (squashed and squashed in
                                   value.replace('-', '').replace(' ', '')):
                return True
        return False

    @property
    def condition_name(self) -> str:
        return condition_words(self.condition)

    @property
    def state_name(self) -> str:
        return catalog.riser_state_name(self.state) if self.state is not None else ''

    @property
    def label(self) -> str:
        return self.joint_number or self.serial or self.riser_id


@dataclass
class RigStanding:
    """A rig and its joints."""
    site_id: str
    name: str
    account: str = ''
    joints: List[Joint] = field(default_factory=list)
    error: str = ''

    def counted(self) -> List[Joint]:
        return [joint for joint in self.joints if joint.counted]

    def certificate_counts(self, now: datetime) -> Dict[str, int]:
        return _tally(self.counted(), lambda j: j.certificate_state(now))

    def inspection_counts(self, now: datetime) -> Dict[str, int]:
        return _tally(self.counted(), lambda j: j.inspection_state(now))

    @property
    def total(self) -> int:
        return len(self.joints)


def _tally(joints, of) -> Dict[str, int]:
    counts = {name: 0 for name in STATE_WORDS}
    for joint in joints:
        counts[of(joint)] += 1
    return counts


# -- the one thing that talks to Merit -------------------------------------

def sample_rows(auth, site_id: str, count: int = 3) -> List[Dict]:
    """A few riser rows exactly as Merit sends them, for looking inside."""
    return MeritAPIClient(auth).search_risers([site_id], count=count)


def _joint_from(row: Dict, rig_fallback: str) -> Optional[Joint]:
    identifier = row.get('id')
    if not identifier:
        return None
    assessment = row.get('assessment') or {}
    kind = (assessment.get('nextInspectionType') or {})
    return Joint(
        riser_id=str(identifier),
        joint_number=str(row.get('jointNumber') or '').strip(),
        serial=str(row.get('serialNumber') or '').strip(),
        account=str((row.get('account') or {}).get('name') or '').strip(),
        rig=str((row.get('rig') or {}).get('name') or rig_fallback).strip(),
        condition=(row.get('status') or {}).get('id'),
        state=assessment.get('riserState'),
        issued=_moment(row.get('certificateIssueDate')),
        expires=_moment(row.get('certificateExpirationDate')),
        next_inspection=_moment(assessment.get('nextInspectionDate')),
        inspection_type=str(kind.get('name') or '').strip(),
    )


def _row_site(row: Dict) -> str:
    """Which rig a riser row is about, by whatever it carries."""
    rig = row.get('rig') or row.get('site') or {}
    if not isinstance(rig, dict):
        return ''
    return str(rig.get('id') or rig.get('name') or '').strip()


def read_rigs(auth, sites: Sequence[Dict],
              progress: Optional[Callable[[int, int, str], None]] = None,
              api=None) -> List[RigStanding]:
    """
    Every joint on the given rigs, with everything the row carries.

    One request for all of them where the rows can be told apart, and one per
    rig where they cannot. searchRisers takes a list of site ids -- Merit's
    own dashboard sends one -- so ten rigs need not be ten round trips.

    The catch is attribution. A riser row is put on a rig by the name it
    carries, so two chosen rigs sharing a name would take each other's joints,
    and a row carrying no rig at all could not be placed. Neither can happen
    one rig at a time, because then the request itself says which rig. So the
    batched read is attempted, checked, and abandoned for the loop if the
    rows do not support it -- rather than trusting a payload no captured
    fixture covers.
    """
    api = api or MeritAPIClient(auth)
    together = _read_together(api, sites, progress)
    if together is not None:
        return together
    return _read_one_by_one(api, sites, progress)


def _read_together(api, sites: Sequence[Dict], progress=None
                   ) -> Optional[List[RigStanding]]:
    """
    Every rig in one request, or None if the rows cannot be told apart.

    None rather than a half-right answer: joints on the wrong rig would show
    up as a rig with too many and a rig with too few, and nothing on the page
    would look broken.
    """
    wanted = [site for site in sites if str(site.get('id') or '')]
    if len(wanted) < 2:
        return None                      # nothing to save

    by_id, by_name = {}, {}
    for site in wanted:
        rig = RigStanding(site_id=str(site['id']),
                          name=str(site.get('name') or site['id']),
                          account=str(site.get('account') or ''))
        by_id[rig.site_id] = rig
        if rig.name in by_name:
            # Two rigs called the same thing. A row naming one of them cannot
            # say which, so this read is not one that can be batched.
            return None
        by_name[rig.name] = rig

    if progress:
        progress(1, 1, f'{len(wanted)} rigs')
    try:
        rows = api.search_risers([rig.site_id for rig in by_id.values()])
    except Exception as exc:
        logger.error(f"Could not read {len(wanted)} rigs together: {exc}")
        return None

    placed = []
    for row in rows:
        mark = _row_site(row)
        rig = by_id.get(mark) or by_name.get(mark)
        if rig is None:
            # A row this cannot place. Everything it holds would be lost or,
            # worse, quietly attributed to whichever rig was asked for first.
            logger.warning(
                'searchRisers rows do not say which rig they are on; '
                'reading one rig at a time instead.')
            return None
        joint = _joint_from(row, rig.name)
        if joint:
            placed.append((rig, joint))

    for rig, joint in placed:
        rig.joints.append(joint)
    return list(by_id.values())


def _read_one_by_one(api, sites: Sequence[Dict], progress=None
                     ) -> List[RigStanding]:
    """
    One request per rig. The request says which rig, so nothing can be
    misplaced, and one rig failing leaves the others readable.
    """
    found = []
    for index, site in enumerate(sites, start=1):
        site_id = str(site.get('id') or '')
        name = str(site.get('name') or site_id)
        if progress:
            progress(index, len(sites), name)
        if not site_id:
            continue

        rig = RigStanding(site_id=site_id, name=name,
                          account=str(site.get('account') or ''))
        try:
            for row in api.search_risers([site_id]):
                joint = _joint_from(row, name)
                if joint:
                    rig.joints.append(joint)
        except Exception as exc:
            logger.error(f"Could not read {name}: {exc}")
            rig.error = str(exc)
        found.append(rig)

    return found


def apply_inspections(rigs: Sequence[RigStanding], records: Sequence
                      ) -> List[RigStanding]:
    """
    Tell each joint about the inspection it has actually had.

    Without this the dashboard reports a joint inspected last week as overdue,
    because the riser row carries the date the *last* assessment set and a new
    assessment has not been written. Merit's own dashboard handles this and
    mine did not, which is the difference between a work list somebody trusts
    and one they learn to ignore.

    Only Confirmed Major and Annual inspections count. Merit's rule says so in
    as many words -- "this will ignore ad hoc inspections" -- and a draft
    inspection has not happened yet whatever it is about.

    The two kinds are kept apart. They are different jobs on different clocks:
    a joint can owe a major while its annual is years off, and the assessment
    that sets the dates sets and labels them separately. Collapsed into one
    date, a confirmed annual closed out a major nobody had done -- a joint
    reported as inspected when the inspection it owed had not happened.
    """
    latest: Dict[str, datetime] = {}
    by_kind: Dict[str, Dict[str, datetime]] = {MAJOR: {}, ANNUAL: {}}

    for record in records or ():
        if getattr(record, 'kind', '') != 'inspections':
            continue
        if str(record.state).upper() != 'CONFIRMED':
            continue
        kind = inspection_kind(record.type_name)
        if not kind:
            continue
        when, riser_id = record.started, record.riser_id
        if not riser_id or when is None:
            continue
        if riser_id not in latest or when > latest[riser_id]:
            latest[riser_id] = when
        held = by_kind[kind]
        if riser_id not in held or when > held[riser_id]:
            held[riser_id] = when

    if not latest:
        return list(rigs)

    return [
        RigStanding(
            site_id=rig.site_id, name=rig.name, account=rig.account,
            error=rig.error,
            joints=[replace(joint,
                            last_inspected=latest.get(joint.riser_id),
                            last_major=by_kind[MAJOR].get(joint.riser_id),
                            last_annual=by_kind[ANNUAL].get(joint.riser_id))
                    for joint in rig.joints],
        )
        for rig in rigs
    ]


def awaiting_assessment(rigs: Sequence[RigStanding],
                        now: Optional[datetime] = None) -> List[tuple]:
    """
    Joints inspected but not yet assessed, as (rig, joint) pairs.

    Real work: somebody has to write the assessment that sets the next date.

    This is **not** Merit's Assessments Due, which this once said it was and
    which cost the page its agreement with Merit. Merit's rule is "no
    assessment on file, or the most recent one over a year old" -- about the
    assessment's age, with no mention of an inspection. That rule lives in
    `rules.assessment_due` and is the one the counts are built on. This
    question is narrower and is kept because it is worth asking; anything
    comparing itself to Merit should not ask it.
    """
    now = now or datetime.now()
    found = [(rig, joint) for rig in rigs for joint in rig.counted()
             if joint.inspection_state(now) == 'done']
    found.sort(key=lambda pair: pair[1].last_inspected or datetime.max)
    return found


def requests_for(sites: Sequence[Dict]) -> int:
    """
    One for the lot where the rows can be told apart, one each where not.

    A floor, not a promise: paging asks again for every page past the first,
    so a fleet with more joints than fit in a page costs more than this says.
    The number is what the read starts at, which is what it is shown for.
    """
    wanted = [site for site in sites if str(site.get('id') or '')]
    if len(wanted) < 2:
        return len(wanted)
    names = [str(site.get('name') or site['id']) for site in wanted]
    # Two rigs sharing a name cannot be read together; see `_read_together`.
    return 1 if len(set(names)) == len(names) else len(wanted)


# -- what falls due, and when ----------------------------------------------

@dataclass
class DueWall:
    """
    What lands each month, kept apart by what kind of work it is.

    Merit shows certificates expiring and inspections due as two charts. They
    are the same planning question -- when does work arrive -- so they are one
    chart here, with the kinds stacked rather than separated.
    """
    months: List[str] = field(default_factory=list)
    #: kind -> a count per month
    rows: Dict[str, List[int]] = field(default_factory=dict)
    #: kind -> how many are already past, which belongs to no future month
    overdue: Dict[str, int] = field(default_factory=dict)

    def total_in(self, month: str) -> int:
        if month not in self.months:
            return 0
        index = self.months.index(month)
        return sum(row[index] for row in self.rows.values())

    @property
    def busiest(self) -> Optional[str]:
        totals = [self.total_in(month) for month in self.months]
        return self.months[totals.index(max(totals))] if any(totals) else None

    @property
    def overdue_total(self) -> int:
        return sum(self.overdue.values())


def _month_starts(now: datetime, count: int) -> List[datetime]:
    starts, year, month = [], now.year, now.month
    for _ in range(count):
        starts.append(datetime(year, month, 1))
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return starts


def due_wall(rigs: Sequence[RigStanding], months: int = MONTHS_AHEAD,
             now: Optional[datetime] = None,
             kinds: Sequence[str] = (CERTIFICATE, INSPECTION)) -> DueWall:
    """
    Certificates expiring and inspections falling due, month by month.

    A rig is normally certified in one campaign, so its whole string comes due
    together and this has spikes in it rather than a slope. The spike is the
    month somebody has to plan around.
    """
    now = now or datetime.now()
    starts = _month_starts(now, months)
    wall = DueWall(months=[start.strftime('%b %y') for start in starts])

    for kind in kinds:
        row = [0] * months
        past = 0
        for rig in rigs:
            for joint in rig.counted():
                due = joint.due(kind)
                if due is None:
                    continue
                if due < starts[0]:
                    past += 1
                    continue
                for index, start in enumerate(starts):
                    end = (starts[index + 1] if index + 1 < months
                           else datetime(start.year + (start.month == 12),
                                         start.month % 12 + 1, 1))
                    if start <= due < end:
                        row[index] += 1
                        break
        wall.rows[kind] = row
        wall.overdue[kind] = past

    return wall


def inspection_types(rigs: Sequence[RigStanding],
                     now: Optional[datetime] = None) -> Dict[str, int]:
    """
    What kind of inspections are coming: Major, Annual, or unstated.

    Merit charts these separately and warns that Major due plus Annual due can
    exceed the total. Counting the joints rather than the obligations makes
    that footnote unnecessary.
    """
    now = now or datetime.now()
    counts: Counter = Counter()
    for rig in rigs:
        for joint in rig.counted():
            if joint.inspection_state(now) in ('expired', 'expiring'):
                counts[joint.inspection_type or 'Unstated'] += 1
    return dict(counts)


# -- the fleet, by state and condition -------------------------------------

def condition_matrix(rigs: Sequence[RigStanding]) -> Dict:
    """
    Every counted joint placed by state and condition.

    Merit shows this as a table of numbers. The pair is what matters: an Active
    joint in SEVERE condition is a different problem from a Preserved one, and
    a single count of "severe" hides which.
    """
    cells: Counter = Counter()
    states, conditions = set(), set()
    for rig in rigs:
        for joint in rig.counted():
            if joint.state is None or joint.condition is None:
                continue
            cells[(joint.state, joint.condition)] += 1
            states.add(joint.state)
            conditions.add(joint.condition)
    return {
        'cells': dict(cells),
        'states': sorted(states),
        'conditions': sorted(conditions),
    }


def fleet_counts(rigs: Sequence[RigStanding], now: Optional[datetime] = None,
                 kind: str = CERTIFICATE) -> Dict[str, int]:
    """One tally across every rig read, for whichever kind of work."""
    now = now or datetime.now()
    counts = {name: 0 for name in STATE_WORDS}
    for rig in rigs:
        source = (rig.certificate_counts(now) if kind == CERTIFICATE
                  else rig.inspection_counts(now))
        for name, count in source.items():
            counts[name] += count
    return counts


def excluded(rigs: Sequence[RigStanding]) -> Dict[str, int]:
    """
    What was left out, and why. Said rather than silently dropped.

    A joint missing from a dashboard with no explanation is a joint somebody
    will eventually go looking for.
    """
    counts: Counter = Counter()
    for rig in rigs:
        for joint in rig.joints:
            if not joint.counted:
                counts[joint.state_name or 'Unknown'] += 1
    return dict(counts)


def attention_list(rigs: Sequence[RigStanding], now: Optional[datetime] = None,
                   kind: str = CERTIFICATE,
                   limit: Optional[int] = None) -> List[tuple]:
    """Every joint needing something, soonest first, as (rig, joint) pairs."""
    now = now or datetime.now()
    found = []
    for rig in rigs:
        for joint in rig.counted():
            standing = (joint.certificate_state(now) if kind == CERTIFICATE
                        else joint.inspection_state(now))
            if standing in ('expired', 'expiring'):
                found.append((rig, joint))
    found.sort(key=lambda pair: (pair[1].due(kind) or datetime.max))
    return found[:limit] if limit else found


def certificate_life(rigs: Sequence[RigStanding]) -> Optional[int]:
    """
    The usual gap between a certificate being issued and expiring, in days.

    Reported rather than assumed: the COS generator writes exactly a year, and
    real joints have carried both 365 and 422.
    """
    spans = sorted(
        (joint.expires - joint.issued).days
        for rig in rigs for joint in rig.joints
        if joint.issued and joint.expires and joint.expires > joint.issued)
    return spans[len(spans) // 2] if spans else None


def certificate_tracks_inspection(rigs: Sequence[RigStanding]) -> Optional[float]:
    """
    How often a certificate expires on the day the next inspection falls due.

    On the first real joint read they were the same date to the second. Where
    that holds, Merit's two charts are one chart and saying so is more honest
    than drawing both; where it does not, both are worth showing.
    """
    both = [joint for rig in rigs for joint in rig.counted()
            if joint.expires and joint.next_inspection]
    if not both:
        return None
    same = sum(1 for joint in both
               if abs((joint.expires - joint.next_inspection).days) <= 1)
    return same / len(both)


def falls_in(due: Optional[datetime], month_label: str) -> bool:
    """
    Whether a date lands in a month written as "Nov 26".

    Used to open a bar: the chart knows which month was clicked by its label,
    and the joints behind it are the ones falling due in it.
    """
    if due is None or not month_label:
        return False
    try:
        return due.strftime('%b %y') == month_label
    except ValueError:
        return False
