<script>
  // Public company page (FR-10.5): a verified business, its team (first
  // names only) and what it has on the marketplace.
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { BadgeCheck, CalendarDays, MapPin, Phone, Mail, Users } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { getOrg } from '$lib/agents.js';
  import { formatPrice, mediaUrl } from '$lib/marketplace.js';

  let org = $state(null);
  let error = $state('');
  let loading = $state(true);

  onMount(async () => {
    try {
      org = await getOrg($page.params.id);
    } catch (err) {
      error = err.status === 404 ? 'This company is not on LandLock, or is still being checked.' : err.message;
    } finally {
      loading = false;
    }
  });

  const since = (iso) => (iso ? new Date(iso).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' }) : '');
</script>

<svelte:head><title>{org ? `${org.name} - LandLock` : 'Company - LandLock'}</title></svelte:head>

<Navbar userType="citizen" activeLink="/marketplace" />

<div class="page">
  <div class="wrap">
    {#if loading}
      <div class="card head"><Skeleton height="72px" width="72px" radius="20px" /><div class="grow"><Skeleton width="40%" height="1.4rem" /><Skeleton width="60%" height="0.9rem" style="margin-top:10px" /></div></div>
    {:else if error}
      <div class="card empty"><p>{error}</p><a class="pbtn" href="/marketplace">Back to the marketplace</a></div>
    {:else}
      <section class="card head">
        <div class="logo">{org.name.charAt(0).toUpperCase()}</div>
        <div class="grow">
          <h1>{org.name}</h1>
          <p class="badges">
            <span class="badge ok"><BadgeCheck size={14} /> Registration checked by LandLock</span>
            <span class="badge">{org.kind_label}</span>
            <span class="badge"><CalendarDays size={14} /> Since {since(org.created_at)}</span>
          </p>
        </div>
      </section>

      <section class="cols">
        <div class="card">
          <h2>About</h2>
          <p class="about">{org.about || `${org.name} is a ${org.kind_label.toLowerCase()} on LandLock.`}</p>
          <ul class="contact">
            {#if org.district}<li><MapPin size={15} /> {org.district}</li>{/if}
            {#if org.phone}<li><Phone size={15} /> <a href={`tel:${org.phone}`}>{org.phone}</a></li>{/if}
            {#if org.email}<li><Mail size={15} /> <a href={`mailto:${org.email}`}>{org.email}</a></li>{/if}
          </ul>
        </div>
        <div class="card">
          <h2><Users size={17} /> Team</h2>
          <ul class="team">
            {#each org.team as t, i (i)}<li><span class="av">{t.name.charAt(0)}</span><span><strong>{t.name}</strong><small>{t.role_label}</small></span></li>{/each}
          </ul>
        </div>
      </section>

      <section>
        <h2>On the marketplace ({org.listings.length})</h2>
        {#if org.listings.length}
          <div class="grid">
            {#each org.listings as l (l.id)}
              <a class="card listing" href={`/plots/${l.plot_id}`}>
                {#if l.cover}<img src={mediaUrl(l.cover)} alt="" />{:else}<span class="ph"><MapPin size={22} /></span>{/if}
                <span class="body">
                  <span class="type">{l.listing_type === 'sale' ? 'For sale' : 'For rent or lease'}</span>
                  <strong>{l.title}</strong>
                  <small>{l.location || ''}</small>
                  <b>{formatPrice(l.asking_price)}</b>
                </span>
              </a>
            {/each}
          </div>
        {:else}
          <p class="muted">Nothing listed right now.</p>
        {/if}
      </section>
    {/if}
  </div>
</div>

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 980px; margin: 0 auto; padding: 1.5rem 1rem 5rem; display: flex; flex-direction: column; gap: 1.25rem; }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; min-width: 0; }
  .head { display: flex; align-items: center; gap: 1rem; }
  .grow { flex: 1; min-width: 0; }
  .logo { width: 72px; height: 72px; border-radius: 20px; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; font-size: 1.8rem; font-weight: 800; flex-shrink: 0; }
  h1 { margin: 0; font-size: 1.6rem; font-weight: 800; color: var(--text-heading); overflow-wrap: anywhere; }
  h2 { display: flex; align-items: center; gap: 6px; margin: 0 0 0.75rem; font-size: 1.1rem; color: var(--text-heading); }
  .badges { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0.5rem 0 0; }
  .badge { display: inline-flex; align-items: center; gap: 5px; padding: 0.25rem 0.65rem; border-radius: 999px; background: var(--surface-sunken); color: var(--text-body); font-size: 0.8rem; font-weight: 600; }
  .badge.ok { background: var(--color-success-soft); color: var(--color-success-text); }
  .cols { display: grid; grid-template-columns: 2fr 1fr; gap: 1rem; }
  .about { margin: 0 0 0.8rem; white-space: pre-line; color: var(--text-body); }
  .contact, .team { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; }
  .contact li { display: flex; align-items: center; gap: 6px; color: var(--text-body); overflow-wrap: anywhere; }
  .contact a { color: var(--color-primary); font-weight: 600; text-decoration: none; }
  .team li { display: flex; align-items: center; gap: 0.6rem; }
  .team span:last-child { display: flex; flex-direction: column; }
  .team strong { color: var(--text-heading); font-size: 0.92rem; }
  .team small { color: var(--text-muted); }
  .av { width: 32px; height: 32px; border-radius: 50%; background: var(--color-primary-soft); color: var(--color-primary); display: flex; align-items: center; justify-content: center; font-weight: 700; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(280px, 100%), 1fr)); gap: 1rem; }
  .listing { display: flex; flex-direction: column; padding: 0; overflow: hidden; text-decoration: none; color: var(--text-body); }
  .listing img, .listing .ph { width: 100%; height: 160px; object-fit: cover; background: var(--surface-sunken); display: flex; align-items: center; justify-content: center; color: var(--text-muted); }
  .listing .body { display: flex; flex-direction: column; gap: 3px; padding: 0.9rem 1rem 1rem; }
  .listing .type { font-size: 0.72rem; font-weight: 700; color: var(--color-success-text); text-transform: uppercase; letter-spacing: 0.04em; }
  .listing strong { color: var(--text-heading); }
  .listing small { color: var(--text-muted); }
  .listing b { color: var(--color-primary); font-size: 1.1rem; margin-top: 4px; }
  .listing:hover { outline: 2px solid var(--color-primary-soft); }
  .muted { color: var(--text-muted); margin: 0; }
  .empty { text-align: center; }
  .pbtn { display: inline-flex; padding: 0.6rem 1.1rem; border-radius: 999px; background: var(--color-primary); color: var(--text-on-primary); text-decoration: none; font-weight: 600; }
  @media (max-width: 720px) { .cols { grid-template-columns: 1fr; } .head { align-items: flex-start; } }
</style>
