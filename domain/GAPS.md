# What the model does not yet carry

The types in `domain/` cover what today's reports read, plus a little. They are
nowhere near everything Merit sends. Counted against the captured responses in
`tests/fixtures/`:

| Type | Fields read | Fields in the response |
|---|---|---|
| `Riser` (from getRiser) | 8 | 35 |
| `SubComponent` | 4 | 38 |
| `Inspection` | 7 | 11 |
| attachment (kept as a raw dict) | 1 | 5 |

This file exists so that gap is visible rather than discovered later. A model
that looks finished is more dangerous than one that admits what it omits.

## Blocking: migrating a report would lose data

`features/disposition/hmh.py` already reads four sub-component fields the model
drops — `preRepair`, `preRepairSurfaceFinish`, `postRepairSurfaceFinish`,
`liftingToolProfile`. These carry per-zone pitting and scoring grades (zones A,
B, B1, B2, C, C1, C2) and are the "detailed conditions" that appear in reports.

**Do not migrate the report internals onto `SubComponent` until it carries
these.** The tests would pass and the workbooks would quietly lose columns.

## Whole concepts absent

**The certificate on a riser.** getRiser returns an `attachment` holding
`certificateNumber`, `certificateIssueDate`, `certificateExpirationDate`,
`certificateIssuedBy`, a `documentType` and the letter's filename. This is what
the COS feature produces, and `searchRisers` filters on `certBefore`, `valid`
and `expired` — so certificate validity is a first-class idea in Merit and is
missing here entirely.

Not every certificate is Merton's. One sampled riser carries documentType 1
("Merton Riser Certificate") with a `1001-CVD-…` number; the other carries
documentType 3 ("Riser OEM Certificate"), issued by HMH, with no certificate
number at all. Anything that reasons about coverage or expiry has to tell them
apart, and a COS generator must not overwrite an OEM certificate believing it to
be one of ours.

**RFID.** `rfid1` and `rfid2` on the riser, populated on the HMH sample as
`…A2305` and `…B2305` — the A/B suffixes line up with inspection notes recording
"RFID present" on one end and "RFID not present" on the other, so the two fields
are probably box and pin. COS letters print an RFID number.

**Auxiliary lines.** getRiser returns `auxiliaryLines` — choke, kill, hydraulic
1 and 2, mud boost — each with pressure, size, wall thickness, material and
inlay. These are the same parts an Assessment records anomalies against, so
`Riser` and `Assessment` describe one set of parts from two directions.

**Repair.** Sub-components carry `repairPerformed`, `repairNotes` and
`postRepairCondition`. Whether a repair was done bears directly on a disposition
decision and is not modelled.

**Measurements.** Seal dimensions (`innerSealDepth`, `outerSealWidth`,
`innerThirdSeal1/2` …), `throughBoreId`, `liftingToolId`, `preRepairReading`,
`postRemovedReading`. Recorded to two decimal places, so somebody uses them.

**Physical specification.** `length`, `nominalDiameter`, `wallThickness`,
`dryWeight`, `flangeOd`, `flangeId`.

**Service history on the riser.** `wetDaysTotal`, `preservationDaysTotal`,
`dateAssigned`, `inTransit`, `scrapState`.

**Inspection review state.** `preserved`, `rejectedBy`, `rejectionNotes`,
`rejectionReason`.

**Thumbnails.** Every attachment carries `generatedThumbnailFilename`. Merit
already holds a thumbnail for each photograph, which bears on reports reaching
gigabytes.

## Unnamed codes — resolved

Merit publishes a catalogue endpoint naming its codes; `domain/catalogs.json`
holds it and `domain/catalog.py` does the lookup. A riser's status, material,
manufacturer, model and coatings now read as names, as do an assessment's
status, riser state, riser status, aux-lines status, next inspection type and
zone. Anomalies read None / Slight / Moderate / Fail.

Rejection is settled too: reason `0` is literally named NOTREJECTED, and status
`4` is REJECTED — so a `rejectedBy` id alone means somebody reviewed it.

Two codes remain unresolved:

- **`riserType`** is `2` on the riser embedded in an inspection or assessment,
  and getRiser never sends it at all — confirmed against two risers of different
  connector families, which return the same 33 fields. Merit's RiserTypes
  catalogue lists only `0` (Flange) and `1` (MR6H-SE), so `2` is undescribed.
  Note that the "Riser Type" printed on a COS letter is the *model* (FT-H,
  MR6H-SE) and not this field.
- **`lP`** on a sub-component (a boolean) has no catalogue and no obvious
  meaning.

Refresh `catalogs.json` from Merit when the vocabulary changes; an unrecognised
code resolves to a blank rather than a wrong label, so drift shows up as a
missing name rather than a false one.

## The rule this came from

Adding a field needs evidence from a fixture that Merit sends it. Naming a code
needs someone who knows the domain to say what it means. Neither is a thing to
infer from surrounding code — that is what produced the defects recorded in
`docs/adr/0001`.
