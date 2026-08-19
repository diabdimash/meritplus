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

/* Content stretches to absurd widths on a large monitor without a cap, and
   pins itself to the left edge without the auto margins. Centring here works
   for both layouts: on a tool page the page container already reserves the
   sidebar's width, so this centres within what is left; on the sign in screen
   there is no sidebar and it centres in the viewport. */
.nicegui-content {
    max-width: 1480px;
    margin-left: auto;
    margin-right: auto;
    padding: 26px 30px;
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

.page-title    { font-size: 1.35rem; font-weight: 620; letter-spacing: -0.01em; }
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
"""


def apply():
    """Install the palette. Call once at startup."""
    ui.colors(primary=PRIMARY,
              positive='#1f6b4d', negative='#a32b23', warning='#8a6100',
              accent=PRIMARY, dark='#1a1d21')
    ui.add_head_html(f'<style>{CSS}</style>')
    ui.add_head_html(
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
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
