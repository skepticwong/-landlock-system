"""Roll the card style out across all pages and unify the top bar + sidebar.

Run from the repo root:  python3 patches/ui-refresh/restyle.py .
Idempotent: running it twice changes nothing the second time. CRLF-safe.
"""
import os, re, sys

root = sys.argv[1]
SRC = os.path.join(root, 'frontend', 'src')
changed = []

def load(p):
    raw = open(p, 'rb').read().decode('utf-8')
    return raw.replace('\r\n', '\n'), ('\r\n' in raw)

def save(p, s, crlf, old):
    if s == old: return
    open(p, 'wb').write((s.replace('\n', '\r\n') if crlf else s).encode('utf-8'))
    changed.append(os.path.relpath(p, root))

LIGHT_BORDER = r'1px solid (?:#e2e8f0|#E2E8F0|#e5e7eb|#E5E7EB|#dee2e6|#DEE2E6|#f1f5f9|var\(--color-border\))'
WHITE_BG = r'background(?:-color)?:\s*(?:white|#fff|#ffffff|#FFF|#FFFFFF|var\(--color-card-bg\))\s*;'
CANVAS_BG = r'background(?:-color)?:\s*(?:#f8fafc|#F8FAFC|#f8f9fa|#F8F9FA|#f9fafb|#F9FAFB|#fafafa|var\(--bg-primary\))\s*;'
NOT_CARD = re.compile(r'input|select|textarea|btn|button|chip|badge|pill|tag|search|field|option|tab|dropdown|menu|tooltip|toast|modal-close|thumb|avatar|icon|swatch|legend|leaflet|nav|link', re.I)
PAGE_SEL = re.compile(r'(^|[\s,])(:global\(body\)|\.[a-z0-9-]*(page|wrapper|main-content|layout|dashboard|canvas)\b)[^,{]*$', re.I)
HEADER_SEL = re.compile(r'header-section|page-header|hero\b|top-header', re.I)
RULE = re.compile(r'(^[ \t]*)([^{}\n@][^{}]*?)\{([^{}]*)\}', re.M)

def restyle_rule(m):
    indent, sel, body = m.group(1), m.group(2), m.group(3)
    s = sel.strip()
    new = body
    # 1. Page canvas
    if PAGE_SEL.search(s) and re.search(CANVAS_BG, new):
        new = re.sub(CANVAS_BG, 'background: var(--surface-canvas);', new)
    # 2. Full-width white page headers sit on the canvas instead
    if HEADER_SEL.search(s) and re.search(WHITE_BG, new):
        new = re.sub(WHITE_BG, 'background: transparent;', new)
        new = re.sub(r'\n\s*border-bottom:\s*1px solid[^;]*;', '', new)
        new = re.sub(r'\n\s*box-shadow:[^;]*;', '', new)
    # 3. Cards: borderless, rounder, soft shadow
    if (not NOT_CARD.search(s) and re.search(WHITE_BG, new)
            and re.search(r'border:\s*' + LIGHT_BORDER, new) and 'border-radius' in new):
        new = re.sub(r'border:\s*' + LIGHT_BORDER + r'\s*;', 'border: none;', new)
        new = re.sub(r'border-radius:\s*(?:[0-9.]+(?:px|rem|em))\s*;', 'border-radius: var(--radius-card);', new)
        if 'box-shadow' in new:
            new = re.sub(r'box-shadow:[^;]*;', 'box-shadow: var(--shadow-card);', new, count=1)
        else:
            new = new.rstrip() + '\n' + indent + '  box-shadow: var(--shadow-card);\n' + indent
    # 4. Buttons become pills
    if re.search(r'(^|[\s.,-])(btn|button)', s, re.I) and not re.search(r'icon|close|nav|thumb|fav|tab-btn|filter-btn', s, re.I):
        new = re.sub(r'border-radius:\s*(?:[4-9]|1[0-4])px\s*;', 'border-radius: var(--radius-pill);', new)
        new = re.sub(r'border-radius:\s*0?\.(?:[3-8][0-9]*)rem\s*;', 'border-radius: var(--radius-pill);', new)
    return indent + sel + '{' + new + '}'

def restyle_page(p):
    s, crlf = load(p)
    old = s
    def fix_style(m):
        return m.group(1) + RULE.sub(restyle_rule, m.group(2)) + m.group(3)
    s = re.sub(r'(<style[^>]*>)(.*?)(</style>)', fix_style, s, flags=re.S)
    save(p, s, crlf, old)

for dirpath, _, files in os.walk(os.path.join(SRC, 'routes')):
    for f in files:
        if f.endswith('.svelte') and 'verify' not in dirpath:
            restyle_page(os.path.join(dirpath, f))

# ── Global tokens: the app background becomes the canvas ──
p = os.path.join(SRC, 'lib', 'styles', 'global.css')
s, crlf = load(p); old = s
s = s.replace('--bg-primary: #F8F9FA;', '--bg-primary: #F1F3F2;')
s = s.replace('--sidebar-width: 72px;', '--sidebar-width: 96px; /* 72px rail + 12px gap each side */')
s = s.replace('--color-border: #DEE2E6;', '--color-border: #E3E7E5;')
save(p, s, crlf, old)

# ── Navbar: floating rounded rail + transparent top bar on the same canvas ──
p = os.path.join(SRC, 'lib', 'components', 'Navbar.svelte')
s, crlf = load(p); old = s

def set_props(css, selector, props):
    """Set (add or replace) declarations in the first '  selector {' rule."""
    start = css.find('\n  ' + selector + ' {\n')
    if start == -1:
        raise SystemExit('Navbar rule not found: ' + selector)
    end = css.find('\n  }', start + 1)
    body = css[start:end]
    for prop, val in props.items():
        pat = re.compile(r'(\n\s+)' + re.escape(prop) + r':[^;]*;')
        if val is None:
            body = pat.sub('', body)
        elif pat.search(body):
            body = pat.sub(lambda m: m.group(1) + prop + ': ' + val + ';', body, count=1)
        else:
            body += '\n    ' + prop + ': ' + val + ';'
    return css[:start] + body + css[end:]

if 'LANDLOCK-UNIFIED-CHROME' not in s:
    s = set_props(s, '.sidebar', {
        'top': '12px', 'left': '12px', 'bottom': '12px',
        'border-right': None, 'border-radius': '24px',
        'box-shadow': '0 1px 2px rgba(16, 24, 40, 0.05)',
    })
    s = set_props(s, '.side-brand', {'border-bottom': None, 'justify-content': 'flex-start'})
    s = set_props(s, '.side-footer', {'border-top': None})
    s = set_props(s, '.side-link', {'border-radius': '14px'})
    s = set_props(s, '.side-link:hover', {'background': 'var(--color-primary-soft, #E6F2EC)', 'color': '#0f3d26'})
    s = set_props(s, '.topbar', {
        'background': 'color-mix(in srgb, var(--surface-canvas, #F1F3F2) 88%, transparent)',
        'backdrop-filter': 'blur(10px)', '-webkit-backdrop-filter': 'blur(10px)',
        'border-bottom': None, 'box-shadow': None,
    })
    s = set_props(s, '.topbar-inner', {'height': '72px', 'padding': '0 1.5rem'})
    s = set_props(s, '.search-box', {
        'background': 'white', 'border': '1px solid transparent',
        'border-radius': '999px', 'height': '44px', 'padding': '0 1rem',
    })
    s = set_props(s, '.icon-btn', {'background': 'white', 'border-radius': '50%', 'width': '44px', 'height': '44px'})
    s = set_props(s, '.user-chip', {'background': 'white', 'border-radius': '999px', 'padding': '0.3rem 0.9rem 0.3rem 0.3rem'})
    s = s.replace('<style>', '<style>\n  /* LANDLOCK-UNIFIED-CHROME: rail and top bar share the page canvas */', 1)
save(p, s, crlf, old)


# ── Page-specific touch-ups ──
def touch(rel, pairs):
    p = os.path.join(SRC, rel)
    if not os.path.exists(p): return
    s, crlf = load(p); old = s
    for a, b in pairs:
        if b in s: continue
        if a in s: s = s.replace(a, b, 1)
    save(p, s, crlf, old)

touch('routes/my-plots/+page.svelte', [
    ('style="flex: 1.5; background: #3b82f6;"', 'style="flex: 1.5;"'),
])
touch('routes/marketplace/+page.svelte', [
    ('  :global(.search-icon) {', '  .search-box :global(.search-icon) {'),
])
touch('routes/transactions/+page.svelte', [
    ("""  .transaction-tabs {
    display: flex;
    gap: 0.5rem;
    margin-bottom: 2rem;
    background: white;
    padding: 0.5rem;
    border-radius: 12px;
    border: 1px solid #e2e8f0;
  }""", """  .transaction-tabs {
    display: flex;
    gap: 0.5rem;
    margin-bottom: 2rem;
    background: transparent;
    padding: 0;
    overflow-x: auto;
  }"""),
    ("""    padding: 0.75rem 1.25rem;
    border-radius: 8px;
    border: none;
    background: transparent;
    color: #64748b;""", """    padding: 0.65rem 1.15rem;
    border-radius: var(--radius-pill);
    border: none;
    background: white;
    color: #334155;"""),
    ("""  .tab-btn:hover {
    background: #f8fafc;
    color: #334155;
  }""", """  .tab-btn:hover {
    background: var(--color-primary-soft);
    color: #0f3d26;
  }"""),
    ("""  .tab-btn.active {
    background: #f8fafc;
    color: #0f172a;
    box-shadow: 0 0 0 2px var(--color-primary);
  }""", """  .tab-btn.active {
    background: var(--color-primary);
    color: white;
  }"""),
    ("""  .tab-btn.active .tab-count {
    background: var(--color-primary);
    color: white;
  }""", """  .tab-btn.active .tab-count {
    background: white;
    color: var(--color-primary);
  }"""),
])

print('\n'.join(changed) or 'nothing changed')
