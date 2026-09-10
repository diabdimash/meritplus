# Bolts & Inserts — design brief

Send this together with **`bolts-current.html`**, a standalone snapshot of the
page as it stands: real markup, real stylesheet, 128 inspections of realistic
data, with every state the page can be in laid out down one file. It opens in
a browser with no server and can be restyled in place. **`bolts-sample-data.json`**
is the same data as rows, if you want to lay out with it directly.

---

## What the tool is for

Merit (the client's asset system) holds inspections of **bolts and inserts**:
a family of records apart from riser joints, with its own screens. A site can
hold a thousand of them, and when a batch is wrong — created by an import
against the wrong site, dated wrongly, or duplicated — Merit's own screen
deletes them one at a time, with a click and a confirmation each.

The user is an inspection engineer at a desk with a site to clear. They have
one question:

> **Are these exactly the inspections I mean to delete — and nothing else?**

A deletion cannot be undone. A wrong *delete* is a record gone from an asset
system somebody audits; a wrong *keep* costs a second run. Everything about
the page follows from that asymmetry: it is slow to delete on purpose, and it
would rather refuse than guess.

---

## The domain, briefly

| term | meaning |
|---|---|
| **site** | a rig, as Merit knows it; often split into `… - Offshore` and `… - Onshore` entries for the same rig |
| **bolt / insert** | the two kinds of asset. Merit codes them `0` and `1`; both are shown with the word and the code |
| **serial** | the asset's number, e.g. `PE 42-015`; RFID beside it |
| **inspection** | one record against one asset: a kind (Major, Annual), a status (Draft, Pending, Confirmed, Rejected), a date, who created and who confirmed it |
| **whole** | Merit pages its search answers and states a total. A list is *whole* only when the total is reached. This word is load-bearing below. |

The page never shows the inspection's contents (readings, notes, photos).
The row is the unit: date, site, serial, RFID, kind, inspection type, status,
who.

---

## What the page does now, in order

1. **Which inspections** — one panel, three questions: sites (multi-select),
   kind (both / bolts / inserts), inspected-between (two dates, defaulting to
   the last twelve months). A **Find** button.
2. **What was found** — one panel:
   - a **sentence** restating every choice: *"1,038 bolt inspections on
     Diamond BlackRhino - Offshore inspected between 10 Sep 2025 and 10 Sep
     2026."*
   - **counts** by site, kind, inspection type and status
   - **the whole-list gate**: if Merit's total was not reached, a red line says
     the list may be short and **the delete button is not drawn**
   - a **table** of the first 300 rows, with the rest counted
   - **Delete these N…**
3. **Confirmation** — a dialog: the sentence again, *"This cannot be undone.
   Type the number to confirm."* The delete button enables only when the typed
   number matches.
4. **The run** — one request per inspection, in order; a progress line
   (*"37 of 1,038: PE 42-015"*) and a **Stop** button.
5. **The outcome** — *"1,031 deleted, 7 refused, then stopped"* with each
   refusal listed by serial with Merit's own words.

Each deletion is written to the server log with its id, serial and site, so
what was deleted is on record somewhere other than the screen.

---

## Hard constraints — please do not design around these

**The three gates stay.** Whole list, sentence read, number typed. The
*shape* of each is yours (the typed number could become something equally
deliberate), but a design that reaches the delete request with fewer than
three distinct acts will not be built.

**The whole-list gate must be unmissable and must remove the action.** Not
disabled-but-visible, not a tooltip. Deleting a page of the answer and
reporting the site clean is the one outcome this tool must never produce.

**Large lists stay as markup, not components.** The table is one block of
HTML. Per-row buttons are fine; per-row rich components are not (an earlier
tool in this app drew a widget per row and lost a user's afternoon of work to
a 45-second renderer stall).

**The page width is `--page-width` (1320px floor, 92% above that).** Shared
with every page; please work inside it.

**Colour comes from the existing tokens.** `--surface`, `--surface-sunken`,
`--border`, `--text`, `--text-muted`, `--text-faint`, `--accent`,
`--positive`, `--caution`, `--critical`. This tool's own accent is
`#7a6a2c`; the destructive colour is `--critical`. Five sibling pages should
still look like siblings.

**No em dashes in user-facing text** (house style).

**Nothing that needs the server on hover, scroll or expand.**

---

## Real numbers to design against

| | |
|---|---|
| inspections on one site | 0 – 1,100 |
| sites chosen at once | 1 – 4 (an offshore/onshore pair is the common case) |
| rows drawn | up to 300, remainder counted |
| refusals in a run | usually 0, occasionally a handful |
| time per deletion | about 0.3 – 1 s, so a full site is 5 – 15 minutes |
| kinds | almost all bolts; inserts are the minority |

The snapshot has 128 inspections across an offshore/onshore pair. **Please
check any design at 1,038 rows** — that is the real case that prompted the
tool, and the current page becomes one long scroll with the only button at
the bottom of it.

---

## What is working, and should survive

- **The sentence.** It is what somebody reads and then types the number
  against. It restates every choice, because the number alone does not say
  whether the right site was chosen.
- **Counts by site, kind and status** above the table. A wrong site shows up
  here before anyone scrolls.
- **The whole-list gate**, with its reason in Merit's words when there is
  one (*"Merit answered 500"*, *"counts 1,038 and serves 100"*).
- **The kind and its code together** (*Bolt (kind 0)*), so a wrong label
  cannot hide a wrong choice.
- **Undated inspections are counted and excluded**, and the page says so: a
  date range is a decision about dates.
- **Refusals listed with Merit's own words**, not a count.
- **Stop.**

---

## Where it is weakest — what we would most like solved

1. **The delete button is at the bottom of up to 300 rows.** The user reads
   the sentence at the top, scrolls through the evidence, and finds the action
   a screen or two later. Should the action sit with the sentence, with the
   table as the evidence beneath?
2. **"Whole" and "short" do not look different enough at a glance.** One is
   safe to act on and one is not; today the difference is a red paragraph and
   a missing button.
3. **No per-row exclusion.** If 1,037 of 1,038 are wrong and one is right,
   there is no way to leave one out. Is a tick per row (markup, not widgets)
   the right answer, or a second filter?
4. **The table cannot be sorted or searched.** At 300 rows that starts to
   matter.
5. **The run shows one line.** For a 15-minute run, is there a better shape
   than a sentence that changes? (The bar and MB/s used on the NDT page exist
   in this stylesheet.)
6. **The outcome does not say what is left.** After *"1,031 deleted"*, the
   natural next question is whether the site is clear, and the page does not
   re-find.
7. **The date default (last twelve months) is a guess.** It may be exactly
   wrong for a clear-out. What should a deletion tool default to: nothing
   until chosen?
8. **The form gives no count before Find.** A cheap first read could say
   *"about 1,038"* before anyone commits to the search.

---

## What we are not asking for

- A new colour system or typeface. Siblings, not a rebrand.
- Dark mode.
- Mobile. A desk tool on a wide screen; it should not break below 1100px, but
  it need not be good there.
- Showing an inspection's contents. The row is the unit.
- Any softening of the three gates.

---

## What would be most useful back

A revised **`bolts-current.html`** — the same content and the same states,
restyled and re-laid-out — plus a short note on anything that needs new
behaviour rather than new styling (per-row exclusion, a pre-count, re-finding
after a run), so it can be checked against the constraints above before it is
built.

If a structure changes, please say what happens to each item under *What is
working* rather than leaving it to be inferred — the sentence and the gate in
particular.
