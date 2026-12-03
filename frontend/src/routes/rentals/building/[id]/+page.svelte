<script lang="ts">
  // Public page of a building with several units to let (flats, offices,
  // shops, warehouse bays...). Shows the building once, how many units are
  // left, and every free unit to pick from.
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { browser } from '$app/environment';
  import { ArrowLeft, MapPin, BedDouble, Ruler, Layers, Building2, Landmark, ShieldCheck, ArrowRight, ListOrdered } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { listingImageUrl } from '$lib/api.js';
  import { getRentalBuilding, typeLabel, buildingTypeLabel, money, unitWord } from '$lib/rentals.js';

  const API = 'http://localhost:5000';
  $: id = $page.params.id;

  let currentUser: any = null;
  let b: any = null;
  let loading = true;
  let missing = false;
  let shown = 0;
  let kind = '';

  $: units = b?.units || [];
  $: kinds = [...new Set(units.map((u: any) => u.unit_type))] as string[];
  $: listed = kind ? units.filter((u: any) => u.unit_type === kind) : units;
  $: rents = units.map((u: any) => Number(u.monthly_rent)).filter((n: number) => n > 0);
  $: rentMin = rents.length ? Math.min(...rents) : null;
  $: rentMax = rents.length ? Math.max(...rents) : null;
  $: word = unitWord(kinds, 2);
  $: leftPct = b?.total_units ? Math.round((b.units_left / b.total_units) * 100) : 0;

  onMount(async () => {
    if (!browser) return;
    const token = localStorage.getItem('token');
    if (token) {
      const res = await fetch(`${API}/api/user/me`, { headers: { Authorization: `Bearer ${token}` } }).catch(() => null);
      if (res && res.ok) currentUser = await res.json();
    }
    try {
      b = await getRentalBuilding(id);
    } catch {
      missing = true;
    } finally {
      loading = false;
    }
  });
</script>

<svelte:head><title>{b ? `${b.label} to rent` : 'To rent'} - LandLock</title></svelte:head>

<Navbar userType="citizen" activeLink="/marketplace" userName={currentUser?.full_name || ''} showNotification={!!currentUser} />

<div class="page">
  <div class="wrap">
    <a class="back" href="/marketplace?listing_type=rent"><ArrowLeft size={16} /> Places to rent</a>

    {#if loading}
      <div class="layout">
        <div class="card"><Skeleton height="260px" radius="18px" /><Skeleton width="60%" height="1.75rem" style="margin-top: 1rem;" /></div>
        <div class="card"><Skeleton width="50%" height="2rem" /><Skeleton height="80px" radius="14px" style="margin-top: 1rem;" /></div>
      </div>
    {:else if missing}
      <section class="card gone">
        <span class="gone-icon"><Building2 size={28} /></span>
        <h1>This building is not listed right now</h1>
        <p>Have a look at other places to rent.</p>
        <a class="pbtn primary" href="/marketplace?listing_type=rent">See places to rent</a>
      </section>
    {:else if b}
      <div class="layout">
        <section class="card main">
          {#if b.photos?.length}
            {@const cur = b.photos[shown] || b.photos[0]}
            <figure class="shot">
              <img class="cover" src={listingImageUrl(cur.url)} alt={cur.caption || `${b.label} photo ${shown + 1}`} />
              {#if cur.caption}<figcaption>{cur.caption}</figcaption>{/if}
            </figure>
            {#if b.photos.length > 1}
              <div class="thumbs">
                {#each b.photos as p, i}
                  <button type="button" class:on={i === shown} on:click={() => (shown = i)} aria-label={p.caption || `Photo ${i + 1}`} title={p.caption || ''}><img src={listingImageUrl(p.url)} alt="" loading="lazy" /></button>
                {/each}
              </div>
            {/if}
          {:else}
            <div class="cover none">{#if b.government}<Landmark size={48} />{:else}<Building2 size={48} />{/if}</div>
          {/if}

          <span class="badge">To rent · {buildingTypeLabel(b.structure_type)}</span>
          <h1>{b.label}</h1>
          {#if b.location}<p class="loc"><MapPin size={15} /> {b.location}</p>{/if}
          {#if b.description}<p class="desc">{b.description}</p>{/if}
          {#if b.amenities?.length}
            <h2>In the building</h2>
            <div class="tags">{#each b.amenities as a}<span>{a}</span>{/each}</div>
          {/if}
          <p class="trust"><ShieldCheck size={16} /> The land under this building is registered and verified on LandLock.{#if b.government} This is a government building.{/if}</p>

          <div class="units-head">
            <h2>{b.units_left === 1 ? `The ${unitWord(kinds, 1)} left` : `Free ${word}`}</h2>
            {#if kinds.length > 1}
              <div class="chips">
                <button class:on={!kind} on:click={() => (kind = '')}>All {units.length}</button>
                {#each kinds as k}
                  <button class:on={kind === k} on:click={() => (kind = k)}>{typeLabel(k)} {units.filter((u) => u.unit_type === k).length}</button>
                {/each}
              </div>
            {/if}
          </div>
          {#if units.length === 0}
            <p class="muted">Every unit here is taken right now.{#if b.waitlist_enabled} You can join the waiting list from the <a href="/marketplace?listing_type=rent">marketplace</a>.{/if}</p>
          {:else}
            <div class="units">
              {#each listed as u (u.id)}
                <a class="unit" href={`/rentals/${u.id}`}>
                  {#if u.unit_photo}<span class="uphoto"><img src={listingImageUrl(u.unit_photo)} alt="" loading="lazy" /><b>{u.label}</b></span>{:else}<span class="ulabel">{u.label}</span>{/if}
                  <span class="uinfo">
                    <strong>{typeLabel(u.unit_type)}</strong>
                    <span class="umeta">
                      {#if u.floor}<span><Layers size={13} /> Floor {u.floor}</span>{/if}
                      {#if u.bedrooms}<span><BedDouble size={13} /> {u.bedrooms} bed{u.bathrooms ? ` · ${u.bathrooms} bath` : ''}</span>{/if}
                      {#if u.size_sqm}<span><Ruler size={13} /> {u.size_sqm} m²</span>{/if}
                    </span>
                  </span>
                  <span class="urent">{money(u.monthly_rent)}<small>/mo</small></span>
                  <span class="ugo"><ArrowRight size={16} /></span>
                </a>
              {/each}
            </div>
          {/if}
        </section>

        <aside class="card side">
          <div class="left-big"><strong>{b.units_left}</strong> of {b.total_units} {unitWord(kinds, b.total_units)} left</div>
          <div class="meter" role="img" aria-label="{b.units_left} of {b.total_units} free"><span style="width: {leftPct}%"></span></div>
          {#if rentMin !== null}
            <div class="price">{rentMin === rentMax ? money(rentMin) : `${money(rentMin)} – ${money(rentMax)}`} <span>/ month</span></div>
          {/if}
          <p class="small">Pick a {unitWord(kinds, 1)} from the list to see it and apply. If the landlord accepts, it is held for you while you confirm the lease.</p>
          {#if b.waitlist_enabled}
            <p class="wl"><ListOrdered size={16} /> This building keeps a waiting list for when units free up.</p>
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
  .cover.none { display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); }
  .shot { margin: 0; }
  .shot figcaption { margin: 0.5rem 0.25rem 0; font-size: 0.9rem; color: var(--text-body); overflow-wrap: anywhere; }
  .thumbs { display: flex; gap: 0.5rem; margin-top: 0.6rem; overflow-x: auto; }
  .thumbs button { flex: 0 0 auto; width: 76px; height: 56px; padding: 0; border-radius: 10px; overflow: hidden; border: 2px solid transparent; cursor: pointer; background: none; opacity: 0.75; }
  .thumbs button.on { border-color: var(--color-primary); opacity: 1; }
  .thumbs img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .badge { display: inline-block; margin-top: 1rem; padding: 0.3rem 0.75rem; border-radius: var(--radius-pill); background: var(--color-blue-soft); color: var(--color-blue-text); font-size: 0.8rem; font-weight: 700; }
  h1 { margin: 0.6rem 0 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); overflow-wrap: anywhere; }
  .loc { display: flex; align-items: center; gap: 4px; margin: 0.3rem 0 0; color: var(--text-muted); }
  .desc { margin: 1rem 0 0; color: var(--text-body); line-height: 1.6; white-space: pre-line; }
  h2 { margin: 1.5rem 0 0.5rem; font-size: 1.0625rem; color: var(--text-heading); }
  .tags { display: flex; flex-wrap: wrap; gap: 0.4rem; }
  .tags span { padding: 0.35rem 0.75rem; border-radius: var(--radius-pill); background: var(--surface-sunken); font-size: 0.8125rem; color: var(--text-heading); text-transform: capitalize; }
  .trust { display: flex; align-items: center; gap: 6px; margin: 1rem 0 0; padding: 0.7rem 0.9rem; border-radius: 14px; background: var(--color-success-soft); color: var(--color-success-text); font-size: 0.875rem; font-weight: 600; }
  .muted { margin: 0; color: var(--text-muted); }
  .muted a { color: var(--color-primary); font-weight: 600; }

  .units-head { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; flex-wrap: wrap; margin-top: 1.5rem; }
  .units-head h2 { margin: 0; }
  .chips { display: flex; gap: 0.35rem; flex-wrap: wrap; }
  .chips button { border: none; border-radius: 999px; padding: 0.35rem 0.8rem; font: inherit; font-size: 0.8rem; font-weight: 600; background: var(--surface-sunken); color: var(--text-heading); cursor: pointer; }
  .chips button.on { background: var(--color-primary); color: var(--text-on-primary); }
  .units { display: flex; flex-direction: column; margin-top: 0.6rem; border: 1px solid var(--border-subtle); border-radius: 16px; overflow: hidden; }
  .unit { display: flex; align-items: center; gap: 0.8rem; padding: 0.75rem 0.9rem; text-decoration: none; color: inherit; border-top: 1px solid var(--border-subtle); }
  .unit:first-child { border-top: none; }
  .unit:hover { background: var(--surface-muted); }
  .ulabel { width: 64px; height: 48px; box-sizing: border-box; padding: 0 0.5rem; border-radius: 12px; background: var(--color-primary-soft); color: var(--color-primary); font-weight: 800; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
  .uphoto { position: relative; width: 64px; height: 48px; border-radius: 12px; overflow: hidden; flex-shrink: 0; }
  .uphoto img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .uphoto b { position: absolute; left: 4px; bottom: 4px; background: rgba(0, 0, 0, 0.65); color: #fff; font-size: 0.7rem; padding: 0 0.35rem; border-radius: 6px; }
  .uinfo { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .uinfo strong { color: var(--text-heading); font-size: 0.925rem; }
  .umeta { display: flex; flex-wrap: wrap; gap: 0.75rem; font-size: 0.8rem; color: var(--text-muted); }
  .umeta span { display: inline-flex; align-items: center; gap: 4px; }
  .urent { font-weight: 800; color: var(--text-heading); white-space: nowrap; }
  .urent small { font-weight: 500; color: var(--text-muted); }
  .ugo { color: var(--text-muted); display: flex; }

  .side { position: sticky; top: 1rem; }
  .left-big { color: var(--text-muted); font-weight: 600; }
  .left-big strong { font-size: 2.25rem; font-weight: 800; color: var(--color-primary); margin-right: 4px; }
  .meter { height: 8px; border-radius: 999px; background: var(--surface-sunken); overflow: hidden; margin: 0.6rem 0 1rem; }
  .meter span { display: block; height: 100%; background: var(--color-primary); border-radius: 999px; }
  .price { font-size: 1.35rem; font-weight: 800; color: var(--text-heading); }
  .price span { font-size: 0.95rem; font-weight: 600; color: var(--text-muted); }
  .small { margin: 0.6rem 0 0; font-size: 0.8125rem; color: var(--text-muted); line-height: 1.45; }
  .wl { display: flex; align-items: center; gap: 6px; margin: 0.9rem 0 0; padding: 0.6rem 0.8rem; border-radius: 12px; background: var(--color-blue-soft); color: var(--color-blue-text); font-size: 0.85rem; font-weight: 600; }

  .pbtn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.7rem 1.2rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; text-decoration: none; background: var(--surface-sunken); color: var(--text-heading); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .gone { text-align: center; padding: 3rem 1rem; display: flex; flex-direction: column; align-items: center; gap: 0.5rem; }
  .gone-icon { width: 60px; height: 60px; border-radius: 20px; background: var(--color-primary-soft); color: var(--color-primary); display: flex; align-items: center; justify-content: center; }
  .gone h1 { font-size: 1.25rem; }
  .gone p { margin: 0 0 0.75rem; color: var(--text-muted); }

  @media (max-width: 860px) {
    .layout { grid-template-columns: 1fr; }
    .side { position: static; order: -1; }
  }
  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 6rem; }
    .cover { height: 200px; }
    h1 { font-size: 1.4rem; }
    .unit { flex-wrap: wrap; }
    .uinfo { flex-basis: calc(100% - 70px); }
    .urent { margin-left: 60px; }
    .ugo { margin-left: auto; }
  }
</style>
