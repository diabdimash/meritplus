"""
One palette, defined once.

The pages had each grown their own look: three different header gradients, ten
hand written shades of blue, greens and reds picked per message. This replaces
that with a small set of CSS variables so a colour is chosen in one place and a
page asks for a role rather than a hex value.

The palette is deliberately narrow. Surfaces are near white, text is slate, and
a single navy carries emphasis. Status colours exist but are muted and used only
where a state genuinely needs distinguishing, never as decoration.
"""

from nicegui import ui

#: Quasar's primary, so built in components inherit the accent.
PRIMARY = '#1f3a5f'

#: The mark, drawn once and used everywhere: browser tab, sidebar, sign in.
#: Defined here rather than inline in main.py so the tab icon and the on screen
#: logo cannot drift apart.
LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    f'<rect width="32" height="32" rx="7" fill="{PRIMARY}"/>'
    '<text x="16" y="22" font-family="system-ui, sans-serif" font-size="16"'
    ' font-weight="600" fill="#ffffff" text-anchor="middle">M</text>'
    '</svg>'
)

#: The same mark as a data URI, for use as a favicon.
FAVICON = 'data:image/svg+xml,' + (
    LOGO_SVG.replace('#', '%23').replace('"', '%22').replace('<', '%3C')
            .replace('>', '%3E').replace(' ', '%20')
)


def logo(size: int = 22):
    """Render the mark inline at `size` pixels."""
    ui.html(LOGO_SVG).style(
        f'width: {size}px; height: {size}px; flex-shrink: 0; line-height: 0;')

CSS = """
:root {
    --surface:        #ffffff;
    --surface-sunken: #f6f7f9;
    --surface-raised: #ffffff;
    --border:         #e3e6ea;
    --border-strong:  #cfd4da;

    --text:           #1a1d21;
    --text-muted:     #5f6b7a;
    --text-faint:     #8b95a1;

    --accent:         #1f3a5f;
    --accent-soft:    #eef2f7;

    --positive:       #1f6b4d;
    --caution:        #8a6100;
    --critical:       #a32b23;

    --sidebar-width:  248px;
    --radius:         6px;

    /* Every page's body is this wide, and so is the heading above it. One
       number because four were four: 1080 on disposition, 1180 on databook,
       1320 on analytics, 1360 on COS, none of them written down as a reason
       and none of them shared with the heading, so on a wide screen the title
       sat as much as 204px left of the card it named.

       1320 rather than an average. The analytics rack and its 300px rail are
       the only content here that cannot be narrowed, so they set it; the form
       pages take the extra without stretching because a field caps itself at
       400px (see .form-row below). It is the width below which a page will
       not be squeezed -- see .page-width, which grows past it on a screen
       with the room. */
    --page-width:    1320px;
}

/* Room for the scrollbar whether or not there is one.

   The page block is `max-width: max(1320px, 84%)` centred with auto
   margins, so between about 1320 and 1570 of window width it is a fixed
   1320 in whatever room there is -- and taking the scrollbar's fifteen
   pixels out of that room moves it seven and a half to the left. Measured,
   not guessed: 1400 wide put its left edge at 52, and 1385 put it at 44.5.

   That is what made the Bolts & Inserts site picker shift the page
   sideways. Opening its list makes a short page tall enough to scroll, the
   scrollbar arrives, and everything jumps left. It was never about the
   picker -- any page that grows past the window does it -- the picker is
   just the one that grows a page that was short.

   The window is what scrolls here: `document.scrollingElement` is HTML and
   nothing sets an overflow on it or on body. */
html {
    scrollbar-gutter: stable;
}
@supports not (scrollbar-gutter: stable) {
    html { overflow-y: scroll; }
}

body, .q-page, .nicegui-content {
    background: var(--surface-sunken);
    color: var(--text);
    font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
    font-feature-settings: "tnum" 1;
}

/* Layout ---------------------------------------------------------------- */

.app-sidebar {
    background: var(--surface);
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    /* The drawer's own column styling leaves children shrink to fit, which
       made every divider stop partway across the sidebar. */
    align-items: stretch;
}
.app-sidebar > * { width: 100%; flex-shrink: 0; }
.app-sidebar > .app-nav { flex: 1 1 auto; }

/* Generous but not unbounded: wide enough that a large monitor is used rather
   than framed in empty margin, capped so a line of body text never runs the
   full width of an ultrawide. The auto margins centre what is left over; on a
   tool page the page container already reserves the sidebar's width, so this
   centres within the remainder. */
.nicegui-content {
    max-width: 2200px;
    margin-left: auto;
    margin-right: auto;
    padding: 26px 32px;
    width: 100%;
}

/* The padding is a margin on a laptop and a sixth of the screen on a phone. */
@media (max-width: 900px) {
    .nicegui-content { padding: 20px 18px; }
}
@media (max-width: 600px) {
    .nicegui-content { padding: 16px 12px; }
}

/* Applied to a page's body and to the heading above it, so the two are the
   same block and cannot come apart. A page that needs its own width overrides
   --page-width on itself rather than styling a second container.

   --page-width is a floor, not a ceiling. As a flat cap it was the thing
   making the margin on a large monitor rather than the content: 1320px inside
   1608px of room at 1920 is 144px of nothing down each side, and it got worse
   the wider the screen. Above the floor the block takes a share of whatever
   room there is, so a bigger monitor is used instead of framed. The ultrawide
   guard is .nicegui-content's own max-width above, not this. */
.page-width {
    width: 100%;
    max-width: max(var(--page-width), 84%);
    margin-left: auto;
    margin-right: auto;
}

/* Cards keep a readable width and the row grows a column instead. Three fat
   cards on a wide screen left most of the space doing nothing. */
.tool-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
    gap: 16px;
    align-items: stretch;
    width: 100%;
}

.app-brand {
    padding: 20px 18px;
    border-bottom: 1px solid var(--border);
}
.app-brand-name {
    font-size: 0.95rem;
    font-weight: 650;
    letter-spacing: 0.02em;
    color: var(--text);
}
.app-nav          { padding: 12px 12px; flex: 1; overflow-y: auto; }
.app-nav-label {
    font-size: 0.68rem;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-faint);
    padding: 10px 8px 6px;
}
.app-nav-item {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    border-radius: var(--radius);
    color: var(--text-muted);
    font-size: 0.875rem;
    cursor: pointer;
    transition: background 0.12s, color 0.12s;
    user-select: none;
}
.app-nav-item:hover     { background: var(--surface-sunken); color: var(--text); }
.app-nav-item.active    { background: var(--accent-soft); color: var(--accent); font-weight: 560; }
.app-nav-item.disabled  { color: var(--text-faint); cursor: default; }
.app-nav-item.disabled:hover { background: transparent; color: var(--text-faint); }

/* Profile --------------------------------------------------------------- */

.app-profile {
    border-top: 1px solid var(--border);
    padding: 14px 16px;
    margin-top: auto;
}
.app-avatar {
    width: 32px; height: 32px;
    border-radius: 50%;
    background: var(--accent);
    color: #fff;
    display: flex; align-items: center; justify-content: center;
    font-size: 0.75rem; font-weight: 600;
    letter-spacing: 0.02em;
    flex-shrink: 0;
}
.app-profile-name {
    font-size: 0.82rem; font-weight: 550; color: var(--text);
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.app-profile-meta { font-size: 0.72rem; color: var(--text-faint); }

/* Page furniture -------------------------------------------------------- */

.page-title    { font-size: 1.35rem; font-weight: 620; letter-spacing: -0.01em;
                 margin: 0; line-height: 1.25; }
.page-subtitle { font-size: 0.85rem; color: var(--text-muted); margin-top: 2px; }

.panel {
    background: var(--surface-raised);
    border: 1px solid var(--border);
    border-radius: 8px;
}
.panel-header {
    padding: 14px 18px;
    border-bottom: 1px solid var(--border);
    font-size: 0.8rem;
    font-weight: 600;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    color: var(--text-muted);
}
.panel-body { padding: 18px; }

/* Forms ----------------------------------------------------------------- */

/* A settings sheet rather than a stack of full width boxes. The label has its
   own column, so the control needs no floating label of its own and can be
   short: a form of eight settings then reads in one glance instead of
   scrolling. */
.form-row {
    display: grid;
    grid-template-columns: 84px minmax(0, 1fr);
    align-items: start;
    gap: 14px;
    padding: 9px 0;
}
/* A box the height of one control, with the text centred in it, so the label
   sits on the control's midline rather than on the midline of the control plus
   whatever hint is underneath it. Padding cannot do this: the padding counts
   towards the label's own height and moves its centre with it. */
.form-label {
    font-size: 0.78rem;
    color: var(--text-muted);
    line-height: 1.25;
    min-height: 32px;
    display: flex;
    align-items: center;
}
.form-hint {
    font-size: 0.72rem;
    color: var(--text-faint);
    line-height: 1.4;
    margin-top: 5px;
}
/* A setting written as a sentence, with its control inline: "show notes for
   damage graded [3] and worse" needs no separate label to explain it. */
.form-sentence { font-size: 0.84rem; color: var(--text); }
/* Every band is ruled off from what precedes it, and the first one in a card
   is not. Written this way round rather than as `.form-group + .form-group`
   because that needs the bands to be adjacent siblings, and a band wrapped in
   a div that shows or hides it is not one: the rule silently stopped applying
   and the sections ran into each other. */
.form-group {
    margin-top: 22px;
    padding-top: 18px;
    border-top: 1px solid var(--border);
}
.form-card > .form-group:first-child {
    margin-top: 0;
    padding-top: 0;
    border-top: none;
}

/* Quasar's "dense" field is still 40px tall, which only spread these forms
   down the page. Shortening the control is not enough on its own: the box
   holding the value keeps its own 40px and its own padding, so the selected
   text sat four pixels below the middle of every field on the page. */
/* Everything except a field Quasar marks auto-height. That mark means the
   field wraps its own contents onto as many lines as it needs -- a multi select
   with chips puts the chips on one line and its type ahead box on the next --
   and pinning a height either squashes both or forces the whole field taller.
   Neither is worth having for a field that already looked right. */
.form-row .q-field--dense:not(.q-field--auto-height) .q-field__control,
.form-row .q-field--dense:not(.q-field--auto-height) .q-field__marginal {
    height: 32px;
    min-height: 32px;
}
.form-row .q-field--dense:not(.q-field--auto-height) .q-field__control-container {
    padding-top: 0;
}
.form-row .q-field--dense:not(.q-field--auto-height) .q-field__native,
.form-row .q-field--dense:not(.q-field--auto-height) .q-field__input {
    font-size: 0.84rem;
    min-height: 32px;
    height: 32px;
    padding: 0;
}
.form-row .q-field--dense.q-field--auto-height .q-field__native { font-size: 0.84rem; }
.form-row .q-chip { margin: 0; font-size: 0.76rem; }

/* Checkboxes are sized by the font on their inner box, and Quasar's default
   left one standing a head taller than every other control in the form. */
.q-checkbox--dense .q-checkbox__inner { font-size: 28px; }

/* A band of options, one or several of which are on. Both the grades and the
   inspection types use it, so a picker looks like a picker wherever it appears
   rather than like whatever Quasar renders for that particular widget. */
.pick-group {
    display: inline-flex;
    align-items: stretch;
    min-height: 32px;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius);
    overflow: hidden;
    background: var(--surface);
}
.pick {
    display: flex;
    align-items: center;
    padding: 0 12px;
    font-size: 0.78rem;
    line-height: 1.45;
    color: var(--text-muted);
    cursor: pointer;
    user-select: none;
    white-space: nowrap;
    transition: background 0.12s, color 0.12s;
}
.pick + .pick        { border-left: 1px solid var(--border); }
.pick:hover          { background: var(--surface-sunken); color: var(--text); }
.pick.on             { background: var(--accent); color: #ffffff; }
.pick.on:hover       { background: var(--accent); color: #ffffff; }

/* Choice cards: what each option does, before you pick it ---------------- */

.choice-row {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 12px;
    width: 100%;
}
.choice {
    display: flex;
    flex-direction: column;
    gap: 3px;
    padding: 12px 14px;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    background: var(--surface);
    cursor: pointer;
    user-select: none;
    transition: border-color 0.12s, background 0.12s;
}
.choice:hover                 { border-color: var(--border-strong); }
.choice.selected              { border-color: var(--accent); background: var(--accent-soft); }
.choice-name                  { font-size: 0.9rem; font-weight: 620; color: var(--text); }
.choice.selected .choice-name { color: var(--accent); }
.choice-note                  { font-size: 0.75rem; color: var(--text-muted); line-height: 1.45; }

/* A step number, the same circle the NDT rail and Gap Analysis draw.
   Here rather than in ui/blocks.py because COS, Databook and Disposition
   number their sections too and do not load that stylesheet. */
.ndt-step {
  width: 20px; height: 20px; border-radius: 50%; flex: 0 0 auto;
  background: var(--accent); color: #fff; font-size: .7rem; font-weight: 650;
  display: inline-flex; align-items: center; justify-content: center;
}
/* A step number that says whether its step has been done. Grey until then,
   so the rail read top to bottom shows how far somebody has got. */
.ndt-step.todo { background: var(--border); color: var(--text-faint); }

/* A section's number, which is not the same thing at all.

   `.ndt-step` is filled when its step is done and grey until then, so on a
   rail it reads as progress. The bands on COS, Databook and Disposition
   are not steps somebody completes -- they are sections of one form, in
   the order it is meant to be read, and two of them arrive already
   answered because their choice has a default. Drawn with the filled
   circle they all said "done" from the moment the page opened, which is
   the component meaning the opposite of what was happening.

   Same circle, so the pages still read as one family. Quiet, because it
   is numbering a section rather than reporting on one. */
.section-step {
    width: 20px; height: 20px; border-radius: 50%; flex: 0 0 auto;
    background: var(--surface-sunken); color: var(--text-muted);
    border: 1px solid var(--border-strong);
    font-size: .68rem; font-weight: 650;
    display: inline-flex; align-items: center; justify-content: center;
}


/* A band heading inside a panel, with its step number beside it where it
   has one. Written as `1  Which rig` the number was part of the words,
   which is why these pages read as a different generation from the ones
   that draw it as a circle. */
.section-label {
    display: flex;
    align-items: center;
    gap: 9px;
    font-size: 0.68rem;
    font-weight: 650;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-faint);
    margin-bottom: 14px;
}

/* The two short halves of the form sit side by side on a wide screen, so the
   card is wide and shallow rather than narrow and tall. */
.setup-columns {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(330px, 1fr));
    gap: 8px 36px;
    width: 100%;
}
/* A control does not get better by being wider. Without this the site picker
   and the date fields stretched to fill a half of the card, which is what made
   a large screen look empty rather than roomy. */
.form-row > :last-child { max-width: 400px; }

/* Upload ----------------------------------------------------------------- */

/* Quasar's uploader is a card with its own colours, its own shadow and no
   height of its own, so dropping a file into one sitting in a form column made
   its file list grow up over the control above it. Bounded, flattened, and
   given the page's own palette. */
/* Sized like the fields around it. The height cap and the hidden overflow
   are the whole fix: without them the file list has no height of its own and
   grows up over the control above. */
.drop-zone { padding: 0; }
.drop-zone .q-uploader {
    width: 100%;
    max-width: none;
    height: 32px;
    max-height: 32px;
    overflow: hidden;
    box-shadow: none;
    border: 1px dashed var(--border-strong);
    border-radius: var(--radius);
    background: var(--surface-sunken);
}
.drop-zone .q-uploader__header {
    background: transparent;
    color: var(--text-muted);
    min-height: 32px;
    height: 32px;
    padding: 0 4px 0 10px;
}
.drop-zone .q-uploader__header-content { padding: 0; min-height: 34px; }
.drop-zone .q-uploader__header .q-btn { color: var(--text-faint); }
.drop-zone .q-uploader__title {
    font-size: 0.78rem; font-weight: 400; line-height: 1.2;
}
.drop-zone .q-uploader__subtitle { display: none; }
/* The file list is what had no height of its own. There is nothing in it the
   hint underneath does not already say, and better: it says how many joints
   were read, not how many bytes arrived. */
.drop-zone .q-uploader__list { display: none; }
.drop-zone .q-uploader__title + div { display: none; }

/* Number fields carry spinners that add width and invite a click nobody wants
   on a year or a revision. */
.form-row input[type=number]::-webkit-outer-spin-button,
.form-row input[type=number]::-webkit-inner-spin-button {
    -webkit-appearance: none;
    margin: 0;
}
.form-row input[type=number] { -moz-appearance: textfield; }

.number-preview {
    display: inline-flex;
    align-items: baseline;
    gap: 1px;
    padding: 3px 9px;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: var(--surface-sunken);
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    font-size: 0.74rem;
    letter-spacing: 0.01em;
    max-width: 100%;
    overflow: hidden;
}
.number-preview .np-set { color: var(--accent); font-weight: 600; }
.number-preview .np-var { color: var(--text-faint); font-style: italic; }

/* Running ---------------------------------------------------------------- */

/* The whole footer while something runs. A twenty pixel spinner beside a
   sentence is missable, and a missed one gets the page reloaded, which throws
   the sheet away. */
.busy {
    display: flex;
    align-items: center;
    gap: 13px;
    width: 100%;
    padding: 13px 16px;
    border-radius: var(--radius);
    background: var(--accent-soft);
    border: 1px solid #c7d5e5;
    position: relative;
    overflow: hidden;
}
.busy-text  { font-size: 0.88rem; font-weight: 560; color: var(--accent); }
.busy-since { font-size: 0.74rem; color: var(--text-muted); margin-left: auto; }
.busy::after {
    content: '';
    position: absolute;
    left: 0;
    bottom: 0;
    height: 3px;
    width: 30%;
    background: var(--accent);
    border-radius: 2px;
    animation: busy-sweep 1.25s cubic-bezier(0.45, 0, 0.55, 1) infinite;
}
@keyframes busy-sweep {
    0%   { transform: translateX(-110%); }
    100% { transform: translateX(440%); }
}
.busy-dot {
    width: 9px; height: 9px; border-radius: 50%;
    background: var(--accent);
    animation: busy-pulse 1.1s ease-in-out infinite;
    flex-shrink: 0;
}
@keyframes busy-pulse {
    0%, 100% { opacity: 1;   transform: scale(1); }
    50%      { opacity: 0.3; transform: scale(0.65); }
}

/* Codes ------------------------------------------------------------------ */

/* One track list for the heading, the entries and the row that adds to them,
   so all three line up down the dialog. */
.code-head, .code-row, .code-add {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 150px 84px 30px;
    align-items: center;
    gap: 10px;
    width: 100%;
}
.code-head {
    padding: 0 0 5px;
    border-bottom: 1px solid var(--border);
}
.code-head > * {
    font-size: 0.65rem;
    font-weight: 650;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--text-faint);
}
.code-row {
    min-height: 38px;
    border-bottom: 1px solid var(--border);
}
.code-row:hover { background: var(--surface-sunken); }
.code-add       { padding: 10px 0 2px; }

.code-name  { font-size: 0.82rem; overflow: hidden; text-overflow: ellipsis;
              white-space: nowrap; }
.code-empty { font-size: 0.78rem; color: var(--text-faint); padding: 12px 0; }

/* Editable where it sits, and quiet until pointed at, like a sheet cell.

   Thirty pixels with ten either side, not twenty six with six. The text was
   landing against the left edge of the box the moment the box appeared, which
   is what an ordinary field spends twelve pixels of padding avoiding. */
.code-cell .q-field__control {
    height: 30px;
    min-height: 30px;
    border-radius: 4px;
    background: transparent;
    transition: background 0.1s, box-shadow 0.1s;
}
.code-cell .q-field__control:before,
.code-cell .q-field__control:after { display: none; }
.code-cell .q-field__control-container { padding-top: 0; }
/* The line height as well as the height. Quasar lays the text out on a 28px
   line, and shrinking the box without shrinking the line leaves the glyphs
   sitting below the middle of a field that measures as centred. */
/* The inset goes on the input, not on the control around it. Quasar's own
   borderless rule sets the control's padding and beats this one on that
   property alone, so the text landed against the left edge of the box while
   every height set here applied. */
.code-cell .q-field__native {
    font-size: 0.8rem;
    padding: 0 10px;
    height: 30px;
    min-height: 30px;
    line-height: 30px;
}
.code-cell:hover .q-field__control {
    background: var(--surface);
    box-shadow: inset 0 0 0 1px var(--border-strong);
}
.code-cell.q-field--focused .q-field__control {
    background: var(--surface);
    box-shadow: inset 0 0 0 1px var(--accent);
}
.code-strong .q-field__native {
    font-weight: 650;
    color: var(--accent);
    font-family: ui-monospace, Consolas, monospace;
}

/* Sheets ----------------------------------------------------------------- */

/* Every row is its own grid over the same track list, so the columns line up
   across rows while each row keeps a box of its own to tint and to hover. The
   track list is proportional, so the table fills the panel at any width instead
   of ending in a band of nothing. */
.sheet-head, .sheet-row {
    display: grid;
    grid-template-columns: var(--sheet-cols);
    align-items: center;
    gap: 0 12px;
    width: 100%;
    padding: 0 18px;
}
/* Sticky, and it has to sit inside whatever scrolls. Left outside the
   scrolling box it is wider than the rows by exactly the scrollbar, and every
   column lands a few pixels off. */
.sheet-head {
    min-height: 34px;
    border-bottom: 1px solid var(--border);
    background: var(--surface-sunken);
    position: sticky;
    top: 0;
    z-index: 2;
}
/* Both the heading and the value under it are centred in their column, so a
   column reads as a column rather than as text that happens to start in the
   same place. The heading carries the cell's own padding as well, or the two
   would be centred over slightly different widths. */
/* The checkbox column is not text and takes none of the text treatment. The
   heading row centred and padded every cell alike, which left the select all
   box sitting six pixels right of the boxes it selects. */
.sheet-head > .q-checkbox,
.sheet-row > .q-checkbox {
    padding: 0;
    justify-self: center;
}
.sheet-head > *:not(.q-checkbox) {
    padding: 0 6px;
    text-align: center;
    font-size: 0.66rem;
    font-weight: 650;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--text-faint);
}
.sheet-row {
    min-height: 34px;
    border-bottom: 1px solid var(--border);
}
.sheet-row:last-child      { border-bottom: none; }
.sheet-row:hover           { background: var(--surface-sunken); }
.sheet-row.flagged         { background: #fdf7ed; }
.sheet-row.flagged:hover   { background: #fbf1de; }
/* A joint with no number or no dates. No certificate can be written from it,
   which is a harder state than "worth a look". */
.sheet-row.short           { background: #fdefee; }
.sheet-row.short:hover     { background: #fbe4e2; }
.sheet-body                { max-height: 60vh; overflow: auto; width: 100%; }

/* A cell reads as text until it is pointed at. The whole sheet is editable, so
   every cell being a visible input would make a wall of boxes out of a table
   that is usually read rather than typed into. */
.sheet-cell .q-field__control {
    height: 26px;
    min-height: 26px;
    padding: 0 6px;
    border-radius: 4px;
    background: transparent;
    transition: background 0.1s, box-shadow 0.1s;
}
.sheet-cell .q-field__control-container { padding-top: 0; }
.sheet-cell .q-field__control:before,
.sheet-cell .q-field__control:after { display: none; }
/* Same line height as the box, for the same reason as .code-cell. */
.sheet-cell .q-field__native {
    font-size: 0.78rem;
    padding: 0;
    min-height: 26px;
    height: 26px;
    line-height: 26px;
    color: var(--text);
    text-align: center;
}
.sheet-cell:hover .q-field__control {
    background: var(--surface);
    box-shadow: inset 0 0 0 1px var(--border-strong);
}
.sheet-cell.q-field--focused .q-field__control {
    background: var(--surface);
    box-shadow: inset 0 0 0 1px var(--accent);
}
.sheet-cell.edited .q-field__native { font-weight: 600; }

/* Distributions ---------------------------------------------------------- */

/* Two at a time. One column wastes a wide card; four makes a dashboard out of
   what is really four short lists. */
.stat-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 20px 44px;
    width: 100%;
}
@media (min-width: 1100px) {
    .stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

.stat-bar {
    display: flex;
    width: 100%;
    height: 7px;
    border-radius: 4px;
    overflow: hidden;
    background: var(--surface-sunken);
}
.stat-bar > * { height: 100%; flex-shrink: 0; }
.stat-legend { display: flex; flex-wrap: wrap; gap: 3px 14px; }
.stat-dot { width: 7px; height: 7px; border-radius: 50%; flex-shrink: 0; }

/* Status text: a colour and an icon, never a symbol in the string. */
.status          { display: flex; align-items: center; gap: 6px; font-size: 0.82rem; }
.status-neutral  { color: var(--text-muted); }
.status-positive { color: var(--positive); }
.status-caution  { color: var(--caution); }
.status-critical { color: var(--critical); }

/* Quasar overrides so components sit inside the palette ------------------ */

.q-card { box-shadow: none; border: 1px solid var(--border); border-radius: 8px; }
.q-field--outlined .q-field__control { border-radius: var(--radius); }
.q-btn { text-transform: none; font-weight: 500; letter-spacing: 0; }
.q-btn--flat:hover { background: var(--surface-sunken); }
.q-table thead th { font-weight: 600; color: var(--text-muted); }

/* ------------------------------------------------------------- opens
   A figure that can be pressed to see the joints behind it. Underlined on
   hover rather than always: a page of numbers should not read as a page of
   links, but a number that does something has to say so when pointed at. */
.opens {
    cursor: pointer;
    transition: opacity 0.1s;
}
.opens:hover {
    text-decoration: underline;
    text-underline-offset: 3px;
    opacity: 0.8;
}

"""


#: The Material Symbols a feature asks for by name, as Quasar's `sym_o_`
#: prefix. Quasar draws those from the Material Symbols Outlined font, which
#: is a different font from the Material Icons that everything else here
#: uses, so it has to be asked for.
#:
#: Subset by name rather than loaded whole: the full family is megabytes and
#: this is three glyphs. A test holds this list against the icons the
#: registry actually names, so an icon added without its glyph is caught
#: rather than drawn as its own name in words.
SYMBOL_NAMES = ('home_improvement_and_tools', 'infrared')

SYMBOLS = (
    '<link rel="stylesheet" href="https://fonts.googleapis.com/css2'
    '?family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@24,400,0,0'
    '&icon_names=' + ','.join(sorted(SYMBOL_NAMES)) + '&display=block">'
)


def apply():
    """Install the palette. Call once at startup."""
    ui.colors(primary=PRIMARY,
              positive='#1f6b4d', negative='#a32b23', warning='#8a6100',
              accent=PRIMARY, dark='#1a1d21')
    ui.add_head_html(f'<style>{CSS}</style>')
    # The stylesheet has always asked for Inter and the page has always
    # preconnected to Google's font host -- and never asked it for anything,
    # so every page in this app has been drawn in the Segoe UI fallback. The
    # link below is the request that was missing.
    #
    # IBM Plex Mono is here for measured readings. A column of 6.006, 6.009
    # and 6.010 differs in the third decimal, and in a proportional face the
    # digits do not line up to be compared.
    #
    # Both degrade to the fallbacks in the stack if this host cannot be
    # reached, which is the behaviour wanted on a rig with no line out.
    ui.add_head_html(
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2'
        '?family=Inter:wght@400..700'
        '&family=IBM+Plex+Mono:wght@400;500&display=swap">'
        + SYMBOLS
    )


def initials(email: str) -> str:
    """
    Two letters for an avatar, taken from an email address.

    di.abdimash@mertonriser.com becomes DA; a single name gives its first two
    letters rather than one, so the circle never looks half empty.
    """
    local = (email or '').split('@')[0]
    parts = [p for p in local.replace('_', '.').replace('-', '.').split('.') if p]
    if len(parts) >= 2:
        return (parts[0][:1] + parts[1][:1]).upper()
    if parts:
        return parts[0][:2].upper()
    return '?'
