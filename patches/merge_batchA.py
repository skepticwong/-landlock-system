"""Apply Batch A edits to existing files in place (CRLF-safe)."""
import sys, os
root = sys.argv[1]

def edit(rel, fn):
    p = os.path.join(root, rel)
    raw = open(p, 'rb').read().decode('utf-8')
    crlf = '\r\n' in raw
    s = raw.replace('\r\n', '\n')
    s2 = fn(s)
    if s2 == s:
        print('unchanged', rel); return
    if crlf:
        s2 = s2.replace('\n', '\r\n')
    open(p, 'wb').write(s2.encode('utf-8'))
    print('edited', rel)

def rep(s, a, b):
    if b.strip() and b in s and a not in s:
        return s
    assert s.count(a) == 1, (a[:70], s.count(a))
    return s.replace(a, b)

def app(s):
    if 'marketplace_bp' in s: return s
    a = "app.register_blueprint(payments_bp)\n"
    return rep(s, a, a + "\n# Marketplace: public plot pages and favorites (FR-1, FR-3)\nfrom routes.marketplace import marketplace_bp\napp.register_blueprint(marketplace_bp)\n")

def sqlite(s):
    if 'CREATE TABLE IF NOT EXISTS favorites' in s: return s
    anchor = "        conn.commit()\n        conn.close()\n    except sqlite3.DatabaseError as e:"
    add = '''        # FR-3: favorites. One row per (user, listing). seen_status / seen_price
        # hold what the user last saw, so the Saved plots page can highlight
        # listings that were sold, withdrawn or repriced since then.
        cursor.execute(\'\'\'
        CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            listing_id INTEGER NOT NULL,
            seen_status TEXT,
            seen_price REAL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, listing_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (listing_id) REFERENCES land_listings(id)
        )
        \'\'\')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_favorites_listing ON favorites(listing_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_land_listings_plot ON land_listings(plot_id, status)"
        )

'''
    return rep(s, anchor, add + anchor)

def layout(s):
    if "'/plots'" in s: return s
    return rep(s, "'/public-map'];", "'/public-map', '/plots'];")

def navbar(s):
    if '"/saved"' in s: return s
    s = rep(s, '          { label: "Marketplace", href: "/marketplace", icon: Store },\n',
            '          { label: "Marketplace", href: "/marketplace", icon: Store },\n          { label: "Saved Plots", href: "/saved", icon: Heart },\n')
    head = s.split('} from "lucide-svelte";')[0]
    if not any(l.strip() in ('Heart,', 'Heart') for l in head.splitlines()):
        s = rep(s, '  } from "lucide-svelte";', '    Heart,\n  } from "lucide-svelte";')
    return s

def market(s):
    if 'FavoriteButton' in s: return s
    s = rep(s, "  import { MapPin, Ruler, Calendar, Search, Filter, X } from 'lucide-svelte';\n  import { fetchListings, listingImageUrl, registerListingInterest } from '$lib/api.js';\n  import { showToast } from '$lib/notify';\n  import Navbar from '$lib/components/Navbar.svelte';\n",
            "  import { MapPin, Search, Filter } from 'lucide-svelte';\n  import { fetchListings, listingImageUrl } from '$lib/api.js';\n  import Navbar from '$lib/components/Navbar.svelte';\n  import FavoriteButton from '$lib/components/FavoriteButton.svelte';\n  import { loadFavoriteIds } from '$lib/marketplace.js';\n")
    s = rep(s, "  // Modal\n  let selectedListing: any = null;\n\n", "")
    s = rep(s, "    await loadData();\n  });", "    await Promise.all([loadData(), loadFavoriteIds()]);\n  });")
    i = s.index("  function openModal(listing: any) {"); j = s.index("</script>")
    s = s[:i] + s[j:]
    s = rep(s, '          <button class="listing-card" on:click={() => openModal(listing)}>',
            '          <div class="card-wrap">\n          <a class="listing-card" href={`/plots/${listing.plot_id}`}>')
    s = rep(s, "          </button>\n        {/each}",
            "          </a>\n          <div class=\"card-fav\"><FavoriteButton listingId={listing.id} /></div>\n          </div>\n        {/each}")
    i = s.index("<!-- ── Listing Detail Modal ── -->"); j = s.index("<style>")
    s = s[:i] + s[j:]
    s = rep(s, "  .listing-card:hover {", "  .card-wrap { position: relative; }\n  .card-fav { position: absolute; top: 12px; right: 12px; z-index: 2; }\n  .listing-card { text-decoration: none; color: inherit; height: 100%; }\n\n  .listing-card:hover {")
    i = s.find("  /* ── Modal ── */"); j = s.find("  /* ── Utilities ── */")
    if i != -1 and j > i: s = s[:i] + s[j:]
    s = s.replace("  @media (max-width: 900px) {\n    .modal-layout { grid-template-columns: 1fr; }\n    .modal-gallery { border-right: none; border-bottom: 1px solid #e2e8f0; }\n  }\n\n", "")
    if 'goto(' not in s.split("</script>")[1] and 'goto(' not in s.split("</script>")[0].split("import { goto }")[-1]:
        s = s.replace("  import { goto } from '$app/navigation';\n", "")
    return s

edit('backend/app.py', app)
edit('backend/db/sqlite_db.py', sqlite)
edit('frontend/src/routes/+layout.svelte', layout)
edit('frontend/src/lib/components/Navbar.svelte', navbar)
edit('frontend/src/routes/marketplace/+page.svelte', market)
