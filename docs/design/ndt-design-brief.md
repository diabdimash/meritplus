# NDT File Loader — design brief

Send this together with **`ndt-current.html`**, which is a standalone snapshot
of the page as it stands: real markup, real stylesheet, 352 files of realistic
data. It opens in a browser with no server and can be restyled in place.

---

## What the tool is for

A non-destructive-testing crew scans a drilling rig's riser joints and comes
back with a folder of several hundred to several thousand files. The folder
has no reliable structure and no two inspectors name anything the same way.

The user is an inspection engineer at a desk, the day after the campaign. They
have one question:

> **Which joints are finished, and what is missing from the ones that are not?**

An unfinished joint means a return trip offshore, so a wrong "complete" is far
more expensive than a wrong "incomplete". Everything about the page follows
from that.

A second job follows the first: file the finished scans against the joint's
record in Merit (the client's asset system). **That half is not built yet** —
the page reads and organises, nothing is sent.

---

## The domain, briefly

A riser joint is a pipe with **four tubes** running along it, and the four scan
types are those tubes:

| code | tube |
|---|---|
| `MW` | main tube wall |
| `BR` | booster line |
| `CK` | choke line |
| `KL` | kill line |

`GW` is a **girth weld**, taken at one of three places along the joint —
`BOX` (one end), `MID`, `PIN` (the other end). These are the same three
components Merit divides a joint into, which is why the scans can be filed
against them.

- A **tube** needs a scan (`.scn` / `.wld`) **and** its data export (`.csv`).
  One without the other proves nothing.
- A **weld** needs only its scan. It has no export and never did.
- How many welds a joint should have is not knowable from a filename, so a
  missing weld is never called a missing file.

---

## What the page does now, in order

1. **Which rigs** — multi-select. The rigs' joint rosters come from Merit and
   are what every filename is matched against.
2. **The files** — a drop target. Nothing is uploaded; the browser reads the
   filenames and sizes and sends those. A 3,600-file campaign costs 3,600
   strings.
3. **How to read them** (folds shut) — the label format, a clickable folder
   tree for excluding parts of the drop, and what each folder level means.
4. **The figures** — joints complete, then one per tube, then welds.
5. **The joints** — the answer. A table, sortable and searchable, with a
   Lines / Girth welds toggle.
6. **Not on this rig** / **Calibration runs** / **Set aside** — three folding
   lists of what did not count, each with the means to correct it.

---

## Hard constraints — please do not design around these

**Large lists must stay as markup, not components.**
An earlier version drew a widget per file. At 78 set-aside files that was ~156
components and ~5,000 option objects in one update: the renderer stalled for
45 seconds, the socket timed out, the framework reloaded the page, and the
campaign the user had just dropped was gone. The tables, the folder tree and
the aside lists are single blocks of HTML with one delegated click handler.
**Per-row buttons are fine; per-row rich components are not.**

**Folding must be `<details>`, not a JS accordion.**
The page rebuilds itself whenever the user makes a correction. `<details>` is
restored from server state on each rebuild, so a section stays as it was left.
Anything holding open/closed state only in the DOM will collapse under the
user.

**The page width is `--page-width` (1320px floor, 92% above that).**
It is shared with every other page in the app. Please work inside it rather
than introducing a new width.

**Colour comes from the existing tokens.** `--surface`, `--surface-sunken`,
`--border`, `--text`, `--text-muted`, `--text-faint`, `--accent`,
`--positive`, `--caution`, `--critical`. The app has four other pages and
they should look like siblings.

**No em dashes in user-facing text** (house style).

---

## Real numbers to design against

| | |
|---|---|
| files in one campaign | 300 – 3,600 |
| joints | 25 – 225 |
| rows in the lines table | joints × 4, so up to ~900 |
| girth welds | up to ~330 |
| set aside + calibration | 0 – 80 |
| folders in the tree | up to ~900 |

The snapshot has 352 files / 41 joints, which is a small-to-middling campaign.
**Please check any design at 225 joints as well** — that is where the current
one starts to feel long.

---

## What is working, and should survive

- The **figures row**: per tube, not just per joint. "One kill line owed"
  sends somebody to do one scan; "two joints unfinished" sends them to find
  out what is unfinished about them.
- **Every tube gets a row, present or not.** A gap in a column is the thing
  being looked for, and a table that lists only what it has cannot show a gap.
- **Merit's joint number is the heading**, with what the files called it
  underneath. Three spellings of one joint merge into one row.
- The **accounting line** — "352 of 352 files accounted for". This is load
  bearing. It has caught two real data-loss bugs. It must stay visible and
  must go red when it does not balance.
- **Folds say what they contain while shut** — "labels like AMS-###, 2 folders
  ignored", "5.4 MB", "3 put right".

---

## Where it is weakest — what we would most like solved

1. **Density at 225 joints.** 900 rows in one scroll box. Is there a better
   shape? A per-joint summary row that expands? A grid rather than a table?
   Whatever it becomes must still show a *missing* file, not just present ones.
2. **The four steps do not read as a sequence.** Panels 1 and 2 are input, 3 is
   configuration, 4 to 6 are output, and nothing on screen says so.
3. **The three "did not count" lists compete for attention** with each other
   and with the answer, despite being reference material.
4. **The girth welds view is a separate toggle**, so you cannot see a joint's
   tubes and its welds at once. Should they be one view?
5. **Nothing shows progress through the work.** A user correcting 40 set-aside
   files has no sense of how far through they are.
6. **The drop target is large and permanent**, even when 3,600 files are
   already read.

---

## What we are not asking for

- A new colour system or typeface. Siblings, not a rebrand.
- Dark mode.
- Mobile. This is a desk tool on a wide screen; it should not break below
  1100px, but it does not need to be good there.
- Anything that requires the server on hover, scroll or expand.

---

## What would be most useful back

A revised **`ndt-current.html`** — the same content, restyled and
re-laid-out — plus a short note on anything that needs new behaviour rather
than new styling, so it can be checked against the constraints above before it
is built.

If a structure changes, please say what happens to the pieces listed under
*What is working* rather than leaving them to be inferred.
