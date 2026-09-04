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
