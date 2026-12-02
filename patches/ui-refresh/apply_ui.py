"""Add skeleton loading to marketplace, saved and plot pages; append style tokens (CRLF-safe)."""
import os, sys
root = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))

def edit(rel, fn):
    p = os.path.join(root, rel)
    raw = open(p, 'rb').read().decode('utf-8')
    crlf = '\r\n' in raw
    s = raw.replace('\r\n', '\n')
    s2 = fn(s)
    if s2 == s:
        print('unchanged', rel); return
    open(p, 'wb').write((s2.replace('\n', '\r\n') if crlf else s2).encode('utf-8'))
    print('edited', rel)

def once(s, a, b):
    assert s.count(a) == 1, (a[:80], s.count(a))
    return s.replace(a, b)

def add_import(s, line, after_contains):
    if line in s: return s
    lines = s.split('\n')
    for i, l in enumerate(lines):
        if after_contains in l:
            lines.insert(i + 1, line); return '\n'.join(lines)
    raise SystemExit('import anchor not found: ' + after_contains)

def css(s):
    if '.skeleton {' in s: return s
    return s.rstrip('\n') + '\n' + open(os.path.join(here, 'global-append.css')).read()

def market(s):
    if '<Skeleton' in s: return s
    s = add_import(s, "  import Skeleton from '$lib/components/Skeleton.svelte';", "import Navbar from '$lib/components/Navbar.svelte';")
    return once(s, '''    {#if isLoading}
      <div class="loading-state">
        <div class="spinner"></div>
        <p>Loading listings...</p>
      </div>''', '''    {#if isLoading}
      <div class="listings-grid" aria-busy="true" aria-label="Loading listings">
        {#each Array(6) as _}
          <div class="listing-card skeleton-card">
            <Skeleton height="200px" radius="0" />
            <div class="listing-body">
              <Skeleton width="80px" height="1.25rem" radius="999px" />
              <Skeleton width="75%" height="1.1rem" style="margin-top: 0.9rem;" />
              <Skeleton width="45%" height="0.9rem" style="margin-top: 0.6rem;" />
              <Skeleton width="55%" height="1.5rem" style="margin-top: 1.2rem;" />
            </div>
          </div>
        {/each}
      </div>''')

def saved(s):
    if '<Skeleton' in s: return s
    s = add_import(s, "  import Skeleton from '$lib/components/Skeleton.svelte';", "import Navbar from '$lib/components/Navbar.svelte';")
    s = once(s, '''    {#if loading}
      <p class="muted">Loading your saved plots…</p>''', '''    {#if loading}
      <div class="grid" aria-busy="true" aria-label="Loading saved plots">
        {#each Array(4) as _}
          <div class="card">
            <Skeleton height="160px" radius="0" />
            <div class="body">
              <Skeleton width="50%" height="1.1rem" />
              <Skeleton width="80%" height="0.95rem" style="margin-top: 0.4rem;" />
              <Skeleton width="60%" height="0.8rem" style="margin-top: 0.4rem;" />
            </div>
          </div>
        {/each}
      </div>''')
    return s

def plot(s):
    if '<Skeleton' in s: return s
    s = add_import(s, "  import Skeleton from '$lib/components/Skeleton.svelte';", "import FavoriteButton from '$lib/components/FavoriteButton.svelte';")
    return once(s, '''              {#if contact.state === 'loading'}
                <p class="muted">Loading…</p>''', '''              {#if contact.state === 'loading'}
                <Skeleton width="85%" height="0.95rem" />
                <Skeleton height="2.75rem" radius="10px" />''')

edit('frontend/src/lib/styles/global.css', css)
edit('frontend/src/routes/marketplace/+page.svelte', market)
edit('frontend/src/routes/saved/+page.svelte', saved)
edit('frontend/src/routes/plots/[id]/+page.svelte', plot)
