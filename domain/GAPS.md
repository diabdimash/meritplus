# What the model does not yet carry

The types in `domain/` were first written to cover what the reports read, and
that was a small part of what Merit sends. Most of the gap has since closed.
This file says what is left, counted against the captured responses in
`tests/fixtures/`, so the gap stays visible rather than being discovered
later. A model that looks finished is more dangerous than one that admits what
it omits.

Last checked against `domain/model.py`, `domain/assessment.py`,
`domain/library.py` and the fixtures on 29 Oct 2026.

| Type | Read | In the response | Not read |
|---|---|---|---|
| `Riser` from getRiser (`get_riser.json`, `get_riser_mr6h.json`) | 29 | 33 | `attachment`, `auxiliaryLines`, `flangeId`, `scrapState` |
| `Riser` embedded in getInspection | 6 | 9 | `riserType`, `riserdatecreated`, `tag1` |
| `Inspection` (`get_inspection_full.json`) | 8 | 8 | -- |
| `SubComponent` | all, see below | 18 keys in the sample | -- |
| attachment (kept as a raw dict) | 1 | 5 | used whole where needed |

## What is carried now

**The riser's physical and service record.** `Riser` reads length, nominal
diameter, wall thickness, flange OD, dry weight, material, manufacturer, model,
coatings, buoyancy modules and their maker, monitoring system, wet and
preservation days, in transit, date assigned, `rfid1`/`rfid2` and both tag
descriptions, as well as its status (severity) and state (where it is in its
life). `length` is what says a joint is a pup.

**Everything recorded on a part.** `SubComponent.recorded` keeps every key
Merit sent for the part apart from the four it names (name, notes,
attachments, condition), so `preRepair`, `preRepairSurfaceFinish`,
`postRepairSurfaceFinish`, `liftingToolProfile`, the seal dimensions,
`throughBoreId`, the readings before and after repair, thread conditions and
whatever a part Merit adds next carries, all survive. `domain/recorded.py`
names them and lays them out flat ("Surface finish, before repair › Pitting ›
A") for the inspection form and the report builder alike.

**Repair.** `SubComponent.repaired`, `post_repair_grade` and `repair_notes`
read `repairPerformed`, `postRepairCondition` and `repairNotes`;
`Inspection.repairs` counts them.

**The manual NDT test.** `manual_ndt` reads `lP` as the LP test, Passed or
Failed. Who inspected the part -- its `inspector` block -- is kept in
`recorded` like any other key; nothing reads it by name yet.

**Inspection review state.** `Inspection` reads `preserved`,
`rejectionReason` and `rejectionNotes`; `Assessment` reads those and
`rejectedBy`.

**The certificate on a riser.** getRiser's `attachment` is the one document
Merit holds against the riser as current. It is not a `Riser` field: it is
read as a `domain.library.LibraryDocument` (number, type, issued by, issue and
expiry dates, filename), the same type a searchLibrary row becomes. Not every
certificate is Merton's -- one sample is documentType 1, "Merton Riser
Certificate", with a `1001-CVD-…` number; the other is documentType 3, "Riser
OEM Certificate", issued by HMH with no number -- and `type_code` keeps them
apart.

**Assessments.** `domain/assessment.py` reads the anomaly and remaining life
of every line at both ends, the welds, the group grades (wall, welds, aux
lines), every next and last inspection date, expiry, and the asset summary.

**Thumbnails.** `generatedThumbnailFilename` is read where a photograph is
shown (`ui/photos.py`) and filed (`features/ndt/filing.py`) rather than on the
model, because only those two need it.

## Still not carried

**Auxiliary lines on the riser.** getRiser's `auxiliaryLines` -- choke, kill,
hydraulic 1 and 2, mud boost, each with pressure, size, wall thickness,
material and inlay -- is not read. An assessment grades the same lines, so
`Riser` and `Assessment` would describe one set of parts from two directions;
today only the assessment's half is modelled.

**`flangeId`** and **`scrapState`** on getRiser, and **`riserdatecreated`** and
the embedded **`tag1`** on the riser inside an inspection (the model reads
`tagDescription1`, which is getRiser's spelling).

## Unnamed codes

Merit publishes a catalogue endpoint naming its codes; `domain/catalogs.json`
holds it and `domain/catalog.py` does the lookup. A riser's status, material,
manufacturer, model and coatings read as names, as do an assessment's status,
riser state, riser status, aux-lines status, next inspection type and zone.
Anomalies read None / Slight / Moderate / Fail. Rejection reason `0` is
literally NOTREJECTED and status `4` is REJECTED, so a `rejectedBy` id alone
means somebody reviewed it.

One code remains unresolved:

- **`riserType`** is `2` on the riser embedded in an inspection or assessment,
  and getRiser never sends it at all -- confirmed against two risers of
  different connector families. Merit's RiserTypes catalogue lists only `0`
  (Flange) and `1` (MR6H-SE), so `2` is undescribed. The "Riser Type" printed
  on a COS letter is the *model* (FT-H, MR6H-SE), not this field.

Refresh `catalogs.json` from Merit when the vocabulary changes; an unrecognised
code resolves to a blank rather than a wrong label, so drift shows up as a
missing name rather than a false one.

## The disposition reports

`features/disposition/` still reads Merit's dicts rather than these types --
the exception docs/adr/0001 made for the report internals. The reason it gave
was that they had no baseline; they have one now
(`tests/test_disposition_golden.py`, every cell of both workbooks), and the
model now carries every sub-component field they read, so moving them onto
`domain/` is a change that can be checked rather than one that has to be
trusted.

## The rule this came from

Adding a field needs evidence from a fixture that Merit sends it. Naming a code
needs someone who knows the domain to say what it means. Neither is a thing to
infer from surrounding code -- that is what produced the defects recorded in
`docs/adr/0001`.
