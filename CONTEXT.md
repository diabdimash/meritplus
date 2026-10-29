# Merit Plus

Tools built around merit.mertonriser.com: producing inspection reports and
service certificates, and filing documents back to Merit. Merit is the system
of record; this app reads from it, generates documents, and uploads them back.

## Language

### The equipment

**Riser**:
One section of drilling riser — the physical thing that gets inspected and
certified. Identified by a joint number and a serial number.
_Avoid_: Joint, riser joint (accepted synonyms in speech and on documents, but
`Riser` is the type name; Merit uses the same word)

**Joint Number**:
The riser's position identifier within a string, e.g. `AMS-106`. Merit's
`jointNumber`.
_Avoid_: joint no, joint id

**Serial Number**:
The riser's permanent manufacturer identifier, e.g. `20091485-10632`. Unique to
one physical riser for its whole life, unlike a joint number. Merit spells it
`serialNumber` from getRiser and `serialnumber` inside an inspection.
_Avoid_: serialNum, serial no

**Component**:
A named part of a riser that is inspected, e.g. the main tube or a flange.
Contains sub-components.

**Sub-Component**:
A named part of a component, and the level at which conditions are actually
recorded.
_Avoid_: subcomponent, subcomp, sub component

**Buoyancy Rating**:
The depth rating carried by a riser's buoyancy modules, e.g. `8000`. Supplied
with the certificate data, not held by Merit against the riser.

**Buoyancy**:
Whether a riser carries buoyancy modules at all. Merit records this as a flag,
separately from any rating.

### Assessment

**Condition**:
A 0–5 grade recorded against a sub-component, where higher is worse. Merit
records it as `generalCondition` or `condition` depending on the inspection.

**Joint Condition**:
The overall grade for a riser, as distinct from the grades of its individual
sub-components. Filtering by it selects which risers appear in a report.
_Avoid_: min_condition, riser_condition, min_riser_condition, condition_filter

**Sub-Component Condition**:
The grade threshold applied to sub-components. On a Transocean report it
selects which sub-components appear; on an HMH report every riser is listed
regardless, and it only controls which notes are shown.
_Avoid_: sub_component_condition, subcomp_condition, notes filter
(`min_notes_condition` is the one field that holds it, on
`features/disposition/request.py`'s ReportRequest -- a name kept in code, not a
word for the page)

**Inspection**:
One recorded examination of a riser on a date, of a type (ad hoc, annual or
major), with a status. Carries the component and sub-component conditions and
any photographs.

**Attachment**:
A file recorded against a sub-component during an inspection, most often a
photograph. Merit stores a thumbnail alongside each one.

**Assessment**:
The judgement made about a riser from its inspection history: what condition
each part is in, how much life remains, and when it must next be inspected.
Where an inspection records what was found, an assessment records what was
decided.

**Anomaly**:
A condition recorded against one part of a riser at one end -- box or pin --
during an assessment. Distinct from a sub-component Condition, which comes from
an inspection.

**Remaining Life**:
How much service life an assessment judges a part to have left.

**Asset Summary**:
What a riser has been through in service -- days wet, mud weights, wave heights
and angles -- used as evidence for an assessment.

### Where work happens

**Rig**:
Where the risers are, and the word the pages use for it: "Which rigs", "Add a
rig", "No rig chosen". Merit calls the same record a **site**, sometimes split
into onshore and offshore entries for one rig, e.g.
`Deepwater Luanda (DSL) - Onshore`.
_Avoid_: Site on screen. It is Merit's word, and the code keeps it wherever it
talks to Merit or holds Merit's ids -- `site_ids`, `core/sites.py`,
`sitepicker` -- so "site" in code and "rig" on the page are one thing. The
shared picker says rig by default. Some workbook column headings still say
Site (the Bolts & Inserts sheets, the Gap Analysis export); a sheet that comes
back is read by its headings, so those change with their readers, not here.

**Account**:
The customer that owns a rig, e.g. Transocean or Shell Oil.
_Avoid_: Client, customer, company

### What gets produced

**Disposition Report**:
A workbook listing risers with their inspection findings and conditions, used to
decide which risers are fit to run. Produced in two formats.

**Transocean Format**:
A disposition format that filters risers by joint condition and embeds
inspection photographs. Named on the page for the customer whose layout it is.
The code calls it CVD -- `features/disposition/cvd.py`, `DispositionModule` --
after the rig it was first built for, Deepwater Corcovado. That is a rig code
rather than a format name, which is why the page does not use it
(`features/disposition/page.py` says the same beside the format names).
_Avoid_: CVD format, CVD report on screen (CVD is fine as the module's name)

**HMH Format**:
A disposition format that lists every riser regardless of condition, where the
sub-component condition controls only which notes are shown.

**COS**:
Certificate of Service. A one-page letter certifying that a riser has been
inspected and is fit for service, issued per riser and filed back to Merit.

**Inspection Gap Analysis**:
A workbook comparing every riser on a site against its own previous
inspection, sub-component by sub-component. Says which parts are worse,
which could not be reached this time, and which stopped being recorded.
_Avoid_: gap report, delta report, trend report

**Shift**:
What one sub-component's Condition did between two inspections. Seven
outcomes, and only three of them are arithmetic: worse, better, unchanged,
*not reached this time* (graded before, 0 now), *reached for the first time*
(0 before, graded now), *newly recorded* and *no longer recorded*. The four
that are not arithmetic exist because Condition 0 is the absence of a result
and because two inspections do not record the same parts.
_Avoid_: delta, diff, change (used for a bolt or insert edit)

**Databook**:
A compiled document pack for a riser, uploaded to that riser's library in Merit.

### Severity, and its three scales

Three scales run in parallel and mean different things. Confusing them is easy
because they are all small integers.

**Condition** (0–5), recorded against a sub-component during an inspection.
1–5 run from no damage to severe. **0 means "Access Not Permitted"** — nobody
could reach it. It is the absence of a result rather than a good one, so it must
never be ranked as milder than 1.

**Riser Status** (0–5), the severity of a riser's condition overall: UNKNOWN,
then NONE, SLIGHT, MODERATE, SIGNIFICANT, SEVERE.

**Anomaly** (1–4), recorded by an assessment against one part at one end:
None, Slight, Moderate, Fail.

**Riser State** is not a severity at all — Preserved, In Repair, Active,
Scrapped, Not in Program. A riser's *status* says how damaged it is; its *state*
says where it is in its life.

### Still open

`riserType` is `2` on real risers, but Merit's RiserTypes catalogue lists only
`0` (Flange) and `1` (MR6H-SE). Either the catalogue is incomplete or the field
refers to something else, so it is not modelled.

**Library Document**:
Any file filed against a riser in Merit — what a COS or databook becomes once
uploaded.
