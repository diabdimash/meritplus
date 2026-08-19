# Translate Merit's vocabulary at the boundary

Merit's JSON shape is currently known in 48 places across 9 files: every feature
digs into `detail['data']['inspection']['components'][k]['subComponents']`
itself, and a sub-component's grade is read from `generalCondition` or
`condition` depending on which inspection returned it. We will parse Merit's
responses into typed domain objects in one place — `domain/` — and have features
work with those, so a change at Merit's end is a change to one parser.

## Considered options

**Keep passing dicts around.** Free, and it is what the code does today. Rejected
because the cost is already being paid: `hmh.py` reads both `serialNumber` and
`serialnumber` because nobody could be sure which Merit sends, and that guess is
duplicated rather than settled. With three more tools planned against the same
website, the number of places holding this knowledge only grows.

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
