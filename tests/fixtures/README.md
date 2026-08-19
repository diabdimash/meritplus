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
- Attachments include `generatedThumbnailFilename` -- Merit already holds a
  thumbnail for each photograph.
