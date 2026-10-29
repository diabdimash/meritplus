# Fixtures

Trimmed from real Merit responses captured from the browser network tab.
Structure is preserved exactly; repeated attachments and sub-components were
reduced so the files stay readable.

These exist because the domain model was originally written from the code that
consumes Merit rather than from Merit itself, and that guessing produced
mistakes in both directions -- see docs/adr/0001.

Facts these pin, which nothing else in the repo records:

- getInspection wraps its body in `inspection`; the riser embedded there uses
  `serialnumber` (lowercase), carries `site`, and has no `jointNumber`.
- getRiser wraps its body in `riser`; it uses `serialNumber` (camelCase) and
  `jointNumber`, carries `rig` instead of `site`, and its `status` is an
  integer rather than an object.
- Sub-component grades arrive as strings (`{"id": "3"}`), and both components
  and sub-components carry a human-readable `name` beside their key.
- save_inspection_ndt.json is a *request*, not a response: what Merit's own
  screen POSTs to saveInspection when somebody adds one NDT scan through
  Merit itself. It is the only ground truth this repo has for a write, and
  test_ndt_like_merit compares whole payloads against it. What it pins:
  a new file goes in both `attachments` and `filesToSave` and carries no `id`
  of its own (Merit assigns one); files already on the record keep theirs and
  appear in neither `filesToSave` nor `attachmentsToDelete`; the record goes
  back with its `status` and `action: update` as read; and no
  `attachmentsToDelete` key is sent when nothing is being deleted. A removal
  adds that key at the top of the inspection, flat across the whole record,
  holding attachment `id`s -- dropping an entry from `attachments` alone does
  not delete anything.
- inspectionFiles answers with capitalised keys inside `data`:
  `Success`, `ErrorMessage`, `GeneratedFilename`, `GeneratedThumbnailFilename`,
  `OriginalFileName` -- and `OriginalFileName` comes back null, so the name a
  file was uploaded under is only known to the caller.

- Attachments include `generatedThumbnailFilename` -- Merit already holds a
  thumbnail for each photograph.

- search_risers.json is the one shape here that is *not* a browser
  capture, and says so in its own `_note`: it is the searchRisers row the
  dashboard was built against when Merit was asked from inside the app,
  moved out of test_analytics_questions so domain.Riser is pinned to it.
  What it pins: camelCase `jointNumber`/`serialNumber` and `rig` like
  getRiser, but `status` as `{"id": n}` with no name, the certificate's
  issue and expiry dates on the row itself rather than on an `attachment`,
  and the next inspection's date and kind, with the riser's state, inside
  `assessment`. The envelope is not recorded and none is invented. Replace
  it with a capture when one is taken.

- search_bolts_inspections.json and get_bolts_inspection.json are the bolt
  and insert family, captured from Merit's own screen. The search wraps its
  request in `data` like every other search (sent bare, Merit answers 500
  with {"error":"'data'"}; the browser's "Request Payload" view shows only
  the inner object) and answers with `inspections` beside `total` at the
  top, unwrapped. The
  row's asset spells it `assetType` and `serialNumber`; the full record
  spells the same things `assettype` and `serialnumber`. Only asset type 0
  has been seen; its serials read like bolts. deleteBoltsAndInsertsInspection
  takes `{"data": {"inspection": {"id": ...}}}` (the browser's view showed
  the inner object; sent bare, Merit answers 500 with "'data'") and answers
  `{"message": "", "success": true}`.

- search_bolts_inserts.json, get_bolt_insert.json and
  save_bolt_insert_request.json are the bolt and insert *assets* (the things
  the inspections are of), captured from Merit's own screen, for a tool not
  yet built. Three spellings of one record: the search row is camelCase with
  `tagtwo` lowercase and `status` as `{"id": n}`; getBoltInsert is camelCase
  with `tagTwo` and `status` as a bare number; saveBoltInsert is all
  lowercase (`risermodel`, `markinginformation`, `assettype`). The search
  takes the searchRisers filter set (state, certBefore, inspectionBefore,
  overdue, valid, expired, now) and, like searchRisers, is a `data`-wrapped
  request whose capture shows the inner object. The save capture is partial
  -- nine of the record's twenty-odd fields -- and whether Merit treats it
  as a patch or as the whole record, erasing what is missing, is NOT known
  and must be established live before anything is built on it.
