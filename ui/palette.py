"""
Every colour the analytics pages use, and the rules for using them -- and,
kept apart under its own name, the one other condition scale in the app
(`DISPOSITION_CONDITION`, below).

There were seventeen hex values across nine dictionaries, and the same hue
meant different things in different places: #c9862f was "inspection under way"
in the pipeline, "draft" in the workflow list, "condition 4" on the heatmap and
"warning" in a hint. Nothing enforced what a colour meant, so nothing did, and
the page read as unowned rather than as rich.

Three rules, and only one of them is "use fewer":

1.  **Condition is ordinal, so it is a ramp.** One through five is an ordered
    scale, and giving an ordered scale five unrelated hues is a category
    error: the reader has to consult a legend to learn that plum is worse than
    teal. Along a ramp, worse simply reads as further.

2.  **Stage is categorical, so it keeps its hues -- muted.** These are seven
    unordered states and hue is the honest encoding for that. But they sit
    around and behind the condition numbers, so they are held at a lower
    saturation: the safety signal is what should shout, and only one thing on
    a screen can.

3.  **Interaction owns a colour that no data uses.** Selection, brushing, the
    thing you just clicked. Previously the selection blue was also
    "certificate due", so "this is a control" and "this is a measurement"
    were the same colour, which is the one confusion a dashboard cannot
    afford.

Everything else -- workflow states, kinds of work, kinds of gap -- derives
from these rather than inventing a tenth palette.
"""

from ui.theme import PRIMARY

# -- 1. Condition: an ordered ramp, green through to red ------------------
#
# Merit's scale is 0..5 where 0 is "access not permitted", which is an absence
# of a reading rather than a good one, so it sits off the ramp in grey.
CONDITION = {
    0: '#8b95a1',   # access not permitted -- no reading, not a good one
    1: '#1f6b4d',   # no damage       -- theme's --positive
    2: '#4f7444',   # slight
    3: '#8a6100',   # moderate        -- theme's --caution
    4: '#9a4a1e',   # significant
    5: '#a32b23',   # severe          -- theme's --critical
}

#: Held deliberately in the register `ui/theme.py` uses for status, which says
#: these colours are "muted and used only where a state genuinely needs
#: distinguishing, never as decoration". The earlier ramp -- #6f9b41, #c2952c,
#: #c4692b -- was a saturated rainbow, and the analytics pages painted it as
#: filled chips behind white text with gradient bands under every heading.
#: Beside COS and Disposition, which colour a flagged row #fdf7ed and a
#: critical figure's *text* #a32b23, that is what made these pages look like a
#: different, less serious product.
#:
#: Three of the six are the theme's own tokens (1, 3 and 5 are --positive,
#: --caution and --critical), and 2 and 4 interpolate between them, so the
#: scale stays ordinal without introducing a hue the app does not already own.
#:
#: Adjacent grades sit about 18 CIELAB units apart, against 27 for the ramp
#: this replaces. That is a real loss of separation and it was worth checking
#: rather than waving through: it is acceptable only because colour is never
#: the sole encoding here. Every joint on the rack prints its condition
#: numeral inside the icon, and the inventory bars are labelled in words. A
#: search for a wider-spaced muted ramp produced colours -- a muddy brown for
#: 4, darker than the 5 beside it -- that scored better and read worse, which
#: is the wrong trade for an ordered scale.
#:
#: The two interpolated grades are the design's own values rather than
#: the ones tuned here, so the app and the approved drawing cannot
#: disagree about what a 2 looks like.

#: Where a condition is not known at all. Lighter than the 0 grey, because
#: "nobody looked" and "the inspector could not get to it" are different facts.
CONDITION_UNKNOWN = '#cfd4da'

#: The Disposition page's condition scale, which is not `CONDITION`.
#:
#: Two condition palettes, on purpose rather than by drift: this one colours
#: the breakdown bars under a Disposition report's results -- the worst grade
#: per joint, every sub component graded, riser status -- and is a brighter
#: ramp than the muted one above, because there it is a filled bar with its
#: count beside it rather than a chip among other signals. Only grade 5, the
#: app's critical red, is shared. Named apart so neither page picks up the
#: other's by accident; features/disposition/statistics.py reads it from here.
DISPOSITION_CONDITION = {
    0: '#98a2b0',   # nobody could look
    1: '#2f7d5d',
    2: '#6a9a4f',
    3: '#b3862a',
    4: '#c2691f',
    5: '#a32b23',   # the critical red, as in CONDITION
}


# -- 2. Stage: categorical, muted -----------------------------------------
#
# Held at a lower saturation than the condition ramp on purpose. A rack of
# joints should read for "where is work owed" at a glance without drowning the
# condition numbers printed inside each one.
STAGE = {
    'inspection_due': '#a8544c',
    'inspecting': '#bf8b48',
    'assessment_due': '#8a5a70',
    'assessing': '#a98ca6',
    'certificate_due': '#4a7398',
    'settled': '#5b8a72',
    'out': '#aab0b5',
}


# -- 3. Interaction: never used for data ----------------------------------
#: The app's own colour, taken from the theme rather than typed again here --
#: the navy in the logo, the sign in button and the sidebar. Imported so the
#: two cannot drift: a control that is not the brand colour reads as somebody
#: else's widget dropped into the page.
#:
#: An earlier version of this took the plum from the Analytics tile in the
#: feature registry, which is that one card's colour, not the product's.
ACCENT = PRIMARY
ACCENT_SOFT = 'rgba(31,58,95,.10)'

#: Structural ink. Text and rules come from the theme; these are for the
#: places an SVG cannot reach a CSS variable.
INK = '#16181d'
MUTED = '#6b7280'
FAINT = '#9aa0a6'
LINE = '#e2e5e8'


# -- derived ---------------------------------------------------------------

#: Buoyancy is a property of the hardware, not a judgement about it, so it is
#: a light structural steel rather than anything from the two scales. It used
#: to be #4a7398 -- which is exactly the "certificate due" stage -- so the
#: collar on every buoyant joint was quietly wearing a stage's colour.
BUOYANT = '#8fa3b8'
BARE = '#b6bcc2'

#: Workflow states. Confirmed is settled, anything unfinished is somebody's
#: open work, rejected is a problem -- so they borrow from the stages rather
#: than adding hues of their own.
WORKFLOW = {
    'NEW': STAGE['inspecting'],
    'DRAFT': STAGE['inspecting'],
    'PENDING': STAGE['assessing'],
    'CONFIRMED': STAGE['settled'],
    'REJECTED': CONDITION[5],
    'UNKNOWN': STAGE['out'],
}

#: How near a date is. Late borrows the top of the condition ramp because it
#: is the same kind of fact: this one needs attention now.
LATE = CONDITION[5]
SOON = STAGE['inspecting']
AHEAD = STAGE['settled']


def condition(grade, unknown: str = CONDITION_UNKNOWN) -> str:
    """The ramp colour for a grade, or the not-known grey."""
    return CONDITION.get(grade, unknown)


def stage(name: str) -> str:
    return STAGE.get(name, STAGE['out'])


def life(years) -> str:
    """
    Remaining life, on the same ramp as condition.

    Years left and damage grade are the same question asked two ways -- how
    close is this to being unusable -- so they share a scale rather than
    teaching the reader a second one.
    """
    if years is None:
        return CONDITION_UNKNOWN
    if years <= 2:
        return CONDITION[5]
    if years <= 5:
        return CONDITION[4]
    if years <= 10:
        return CONDITION[3]
    return CONDITION[1]
