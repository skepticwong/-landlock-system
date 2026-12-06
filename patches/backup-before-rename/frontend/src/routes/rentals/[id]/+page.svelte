<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { ArrowLeft, MapPin, BedDouble, Bath, Ruler, Layers, Building2, Landmark, Send, CheckCircle2, ShieldCheck, ArrowRight } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast } from '$lib/notify';
  import { listingImageUrl } from '$lib/api.js';
  import { getRental, applyForRental, typeLabel, buildingTypeLabel, money } from '$lib/rentals.js';

  const API = 'http://localhost:5000';
  $: id = $page.params.id;

  let currentUser: any = null;
  let r: any = null;
  let loading = true;
  let missing = false;
  let message = '';
  let sending = false;
  let sent = false;
  let shown = 0;

  $: facts = r ? [
    r.bedrooms != null && { icon: BedDouble, text: `${r.bedrooms} bedroom${r.bedrooms === 1 ? '' : 's'}` },
    r.bathrooms != null && { icon: Bath, text: `${r.bathrooms} bathroom${r.bathrooms === 1 ? '' : 's'}` },
    r.size_sqm && { icon: Ruler, text: `${r.size_sqm} m²` },
    r.floor && { icon: Layers, text: `Floor ${r.floor}` }
  ].filter(Boolean) : [];

  async function send() {
    if (!currentUser) {
      showToast('info', 'Log in to apply for this unit.');
      goto('/login');
      return;
    }
    sending = true;
    try {
      await applyForRental(id, message);
      sent = true;
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      sending = false;
    }
  }

  onMount(async () => {
    if (!browser) return;
    const token = localStorage.getItem('token');
    if (token) {
      const res = await fetch(`${API}/api/user/me`, { headers: { Authorization: `Bearer ${token}` } }).catch(() => null);
      if (res && res.ok) currentUser = await res.json();
    }
    try {
      r = await getRental(id);
      message = `Hello, I would like to rent ${r.label}. When can I come to see it?`;
    } catch {
      missing = true;
    } finally {
      loading = false;
    }
  });
</script>

<svelte:head><title>{r ? `${r.label} at ${r.building_label} to rent` : 'To rent'} - LandLock</title></svelte:head>

<Navbar userType="citizen" activeLink="/marketplace" userName={currentUser?.full_name || ''} showNotification={!!currentUser} />

<div class="page">
  <div class="wrap">
    <a class="back" href="/marketplace?listing_type=rent"><ArrowLeft size={16} /> Units to rent</a>

    {#if loading}
      <div class="layout">
        <div class="card"><Skeleton height="260px" radius="18px" /><Skeleton width="60%" height="1.75rem" style="margin-top: 1rem;" /><Skeleton width="40%" height="1rem" style="margin-top: 0.5rem;" /></div>
        <div class="card"><Skeleton width="50%" height="2rem" /><Skeleton height="120px" radius="14px" style="margin-top: 1rem;" /></div>
      </div>
    {:else if missing}
      <section class="card gone">
        <span class="gone-icon"><Building2 size={28} /></span>
        <h1>This unit is no longer available</h1>
        <p>It may have been taken. Have a look at other places to rent.</p>
        <a class="pbtn primary" href="/marketplace?listing_type=rent">See units to rent</a>
      </section>
    {:else if r}
      <div class="layout">
        <section class="card main">
          {#if r.photos?.length}
            {@const cur = r.photos[shown] || r.photos[0]}
            <figure class="shot">
              <img class="cover" src={listingImageUrl(cur.url ?? cur)} alt={cur.caption || `${r.building_label} photo ${shown + 1}`} />
              {#if cur.own !== undefined}<span class="whose">{cur.own ? `This ${typeLabel(r.unit_type).toLowerCase()}` : 'The building'}</span>{/if}
              {#if cur.caption}<figcaption>{cur.caption}</figcaption>{/if}
            </figure>
            {#if r.photos.length > 1}
              <div class="thumbs">
                {#each r.photos as p, i}
                  <button type="button" class:on={i === shown} on:click={() => (shown = i)} aria-label={p.caption || `Photo ${i + 1}`} title={p.caption || ''}><img src={listingImageUrl(p.url ?? p)} alt="" loading="lazy" /></button>
                {/each}
              </div>
            {/if}
          {:else if r.cover_image}
            <img class="cover" src={listingImageUrl(r.cover_image)} alt={r.building_label} />
          {:else}
            <div class="cover none">{#if r.government}<Landmark size={48} />{:else}<Building2 size={48} />{/if}</div>
          {/if}
          <span class="badge">To rent · {typeLabel(r.unit_type)}</span>
          <h1>{r.label} <span>at {r.building_label}</span></h1>
          {#if r.location}<p class="loc"><MapPin size={15} /> {r.location}</p>{/if}

          {#if facts.length}
            <div class="facts">
              {#each facts as f}<span><svelte:component this={f.icon} size={16} /> {f.text}</span>{/each}
            </div>
          {/if}

          {#if r.description}<p class="desc">{r.description}</p>{/if}

          {#if r.amenities?.length}
            <h2>In the building</h2>
            <div class="tags">{#each r.amenities as a}<span>{a}</span>{/each}</div>
          {/if}

          <h2>About the building</h2>
          <p class="muted">{buildingTypeLabel(r.structure_type)}{#if r.vacant_in_building > 1}, with {r.vacant_in_building} units free right now{/if}. {#if r.government}This is a government building.{/if}</p>
          {#if r.vacant_in_building > 1}
            <a class="more" href={`/rentals/building/${r.building_id}`}>See all {r.vacant_in_building} free units in {r.building_label} <ArrowRight size={15} /></a>
          {/if}
          <p class="trust"><ShieldCheck size={16} /> The land under this building is registered and verified on LandLock.</p>
        </section>

        <aside class="card side">
          <div class="price">{money(r.monthly_rent)} <span>/ month</span></div>
          {#if sent}
            <div class="done">
              <CheckCircle2 size={22} />
              <div><strong>Application sent</strong><span>The landlord or caretaker has your name and phone number. You can follow it on <a href="/my-rentals">My rentals</a>.</span></div>
            </div>
          {:else}
            <label for="msg">Apply for this unit</label>
            <textarea id="msg" rows="4" bind:value={message} maxlength="500"></textarea>
            <button class="pbtn primary wide" type="button" on:click={send} disabled={sending}>
              <Send size={16} /> {sending ? 'Sending…' : currentUser ? 'Apply' : 'Log in to apply'}
            </button>
            <p class="small">We share your name and phone number with the landlord. If they accept, the unit is held for you while you confirm the lease.</p>
          {/if}
        </aside>
      </div>
    {/if}
  </div>
</div>

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 1100px; margin: 0 auto; padding: 1.25rem 1.5rem 4rem; }
  .back { display: inline-flex; align-items: center; gap: 4px; font-size: 0.875rem; font-weight: 600; color: var(--color-primary); text-decoration: none; margin-bottom: 1rem; }
  .layout { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 1rem; align-items: start; }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; min-width: 0; }
  .cover { width: 100%; height: 300px; object-fit: cover; border-radius: 18px; display: block; }
  .shot { margin: 0; position: relative; }
  .whose { position: absolute; top: 10px; left: 10px; background: rgba(0, 0, 0, 0.6); color: #fff; font-size: 0.75rem; font-weight: 700; padding: 0.25rem 0.65rem; border-radius: 999px; }
  .shot figcaption { margin: 0.5rem 0.25rem 0; font-size: 0.9rem; color: var(--text-body); overflow-wrap: anywhere; }
  .thumbs { display: flex; gap: 0.5rem; margin-top: 0.6rem; overflow-x: auto; }
  .thumbs button { flex: 0 0 auto; width: 76px; height: 56px; padding: 0; border-radius: 10px; overflow: hidden; border: 2px solid transparent; cursor: pointer; background: none; opacity: 0.75; }
  .thumbs button.on { border-color: var(--color-primary); opacity: 1; }
  .thumbs img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .cover.none { display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); }
  .badge { display: inline-block; margin-top: 1rem; padding: 0.3rem 0.75rem; border-radius: var(--radius-pill); background: var(--color-blue-soft); color: var(--color-blue-text); font-size: 0.8rem; font-weight: 700; }
  h1 { margin: 0.6rem 0 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); overflow-wrap: anywhere; }
  h1 span { font-weight: 600; color: var(--text-muted); font-size: 1.25rem; }
  .loc { display: flex; align-items: center; gap: 4px; margin: 0.3rem 0 0; color: var(--text-muted); }
  .facts { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 1rem; }
  .facts span { display: inline-flex; align-items: center; gap: 6px; padding: 0.5rem 0.85rem; border-radius: 14px; background: var(--surface-muted); color: var(--text-heading); font-weight: 600; font-size: 0.875rem; }
  .desc { margin: 1rem 0 0; color: var(--text-body); line-height: 1.6; white-space: pre-line; }
  h2 { margin: 1.5rem 0 0.5rem; font-size: 1.0625rem; color: var(--text-heading); }
  .tags { display: flex; flex-wrap: wrap; gap: 0.4rem; }
  .tags span { padding: 0.35rem 0.75rem; border-radius: var(--radius-pill); background: var(--surface-sunken); font-size: 0.8125rem; color: var(--text-heading); text-transform: capitalize; }
  .muted { margin: 0; color: var(--text-muted); }
  .more { display: inline-flex; align-items: center; gap: 4px; margin-top: 0.6rem; color: var(--color-primary); font-weight: 700; font-size: 0.9rem; text-decoration: none; }
  .trust { display: flex; align-items: center; gap: 6px; margin: 0.75rem 0 0; padding: 0.7rem 0.9rem; border-radius: 14px; background: var(--color-success-soft); color: var(--color-success-text); font-size: 0.875rem; font-weight: 600; }

  .side { position: sticky; top: 1rem; }
  .price { font-size: 1.75rem; font-weight: 800; color: var(--text-heading); }
  .price span { font-size: 1rem; font-weight: 600; color: var(--text-muted); }
  label { display: block; margin: 1rem 0 0.4rem; font-weight: 600; font-size: 0.875rem; color: var(--text-heading); }
  textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 16px; padding: 0.75rem 0.9rem; background: var(--surface-card); color: var(--text-heading); font: inherit; font-size: 0.9rem; resize: vertical; }
  textarea:focus { outline: 2px solid var(--color-primary); outline-offset: 1px; border-color: transparent; }
  .small { margin: 0.6rem 0 0; font-size: 0.8125rem; color: var(--text-muted); }
  .done { display: flex; gap: 0.75rem; margin-top: 1rem; padding: 0.9rem; border-radius: 16px; background: var(--color-success-soft); color: var(--color-success-text); }
  .done div { display: flex; flex-direction: column; gap: 2px; font-size: 0.875rem; }
  .done strong { font-size: 0.95rem; }
  .done a { color: inherit; font-weight: 700; }

  .pbtn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.7rem 1.2rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; text-decoration: none; background: var(--surface-sunken); color: var(--text-heading); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .pbtn.primary:hover { background: var(--color-primary-hover); }
  .pbtn:disabled { opacity: 0.5; cursor: not-allowed; }
  .wide { width: 100%; margin-top: 0.75rem; }

  .gone { text-align: center; padding: 3rem 1rem; display: flex; flex-direction: column; align-items: center; gap: 0.5rem; }
  .gone-icon { width: 60px; height: 60px; border-radius: 20px; background: var(--color-primary-soft); color: var(--color-primary); display: flex; align-items: center; justify-content: center; }
  .gone h1 { font-size: 1.25rem; }
  .gone p { margin: 0 0 0.75rem; color: var(--text-muted); }

  @media (max-width: 860px) {
    .layout { grid-template-columns: 1fr; }
    .side { position: static; }
  }
  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 6rem; }
    .cover { height: 200px; }
    h1 { font-size: 1.4rem; }
  }
</style>
