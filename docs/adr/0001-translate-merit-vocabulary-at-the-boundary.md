# Translate Merit's vocabulary at the boundary

Merit's JSON shape is currently known in 48 places across 9 files: every feature
digs into `detail['data']['inspection']['components'][k]['subComponents']`
itself, and a sub-component's grade is read from `generalCondition` or
`condition` depending on which inspection returned it. We will parse Merit's
responses into typed domain objects in one place — `domain/` — and have features
work with those, so a change at Merit's end is a change to one parser.

## Considered options

**Keep passing dicts around.** Free, and it is what the code does today. Rejected
because the cost is already visible. `hmh.py` reads the same object as both
`serialNumber` and `serialnumber`; the lowercase read is simply wrong and
silently yields "Unknown". It survives only because it sits in
`parse_hmh_inspection`, which has no callers. Nothing about spreading this
knowledge across nine files makes that class of mistake findable, and three more
tools are planned against the same website.

**Generate types from an API schema.** Merit publishes none, and the responses
are inconsistent enough (`generalCondition` vs `condition`) that a generated
model would encode the inconsistency rather than resolve it.

## Consequences

Features stop naming things the way Merit does. Merit calls a single riser
section a `riser` and hangs a `jointNumber` off it; our glossary keeps `Riser`
as the type name but the translation is explicit and lives in one file, so the
other inconsistencies — `generalCondition`/`condition`, the serial-number
casing — get resolved there instead of at each call site.

The report internals are not migrated by this decision. They have no tests and
produce documents clients receive, so they keep reading dicts until there is a
verified baseline to compare against. `domain/` is introduced alongside them and
adopted where it is safe first.

## Correction, after the model was first written

The first version of `domain/` was built by reading the code that consumes
Merit, not from captured responses -- none exist in this repo. That produced
three invented fields and one wrong one: `buoyancy` was modelled as a rating
when Merit sends it as a flag (`riser.buoyancy == 1`), and the rating printed on
a COS letter comes from the certificate data instead. `Inspection.date` was
declared and never parsed.

The model now carries only fields the working code is observed to read. Adding a
field to `domain/` requires evidence that Merit sends it -- a guessed field that
silently reads None is worse than an absent one, because callers trust it.
