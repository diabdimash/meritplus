# Translate Merit's vocabulary at the boundary

Merit's JSON shape is currently known in 48 places across 9 files: every feature
digs into `detail['data']['inspection']['components'][k]['subComponents']`
itself, and a sub-component's grade is read from `generalCondition` or
`condition` depending on which inspection returned it. We will parse Merit's
responses into typed domain objects in one place — `domain/` — and have features
work with those, so a change at Merit's end is a change to one parser.

## Considered options

**Keep passing dicts around.** Free, and it is what the code does today.
Rejected because Merit returns the same entity differently per endpoint: a riser
embedded in getInspection spells its serial `serialnumber` and carries a `site`,
while getRiser spells it `serialNumber`, carries a `rig`, and gives `status` as
a bare integer. Nine files each holding that knowledge separately is how a
report ends up printing "Unknown", and three more tools are planned against the
same website.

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

> **29 Oct 2026.** The baseline exists: `tests/test_disposition_golden.py`
> builds both disposition workbooks (Transocean and HMH) from the captured
> fixtures and compares every cell against `tests/golden/`. The exception
> above still stands -- the reports still read dicts -- but its reason no
> longer does: migrating them is now a change that can be checked cell for
> cell. `domain/GAPS.md` says what the model carries for them.

## Corrections, and why fixtures now exist

The first version of `domain/` was written from the code that consumes Merit
rather than from Merit. That guessed wrong in both directions.

It invented fields Merit does not send, and modelled `buoyancy` as a rating when
Merit sends it as a flag (`riser.buoyancy == 1`) -- the "8000" on a COS letter
comes from the certificate data instead. `Inspection.date` was declared and
never parsed.

Then, correcting that from log evidence, it went wrong the other way: the
lowercase `serialnumber` was judged a bug and nearly dropped. It is not. The
logs had only ever captured the getRiser path; real responses show Merit using
both spellings, on the same entity, depending on the endpoint. The model would
also have crashed outright on a real getRiser response, because it reached for
`.name` on a status that is an integer.

Reading code tells you what someone believed the API returns. Only a response
tells you what it returns. `tests/fixtures/` now holds captures of getInspection
and getRiser, and the translations are asserted against them. Adding a field
requires evidence from a fixture; removing a tolerance requires evidence that
the shape it handles does not occur.
