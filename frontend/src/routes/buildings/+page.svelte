<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { Building2, Plus, MapPin, ChevronRight, X, Users, Landmark } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast } from '$lib/notify';
  import { listBuildings, createBuilding, BUILDING_TYPES, buildingTypeLabel, photoUrl, MIN_BUILDING_PHOTOS, MAX_BUILDING_PHOTOS } from '$lib/rentals.js';
  import PhotoPicker from '$lib/components/PhotoPicker.svelte';

  const API = 'http://localhost:5000';
  let currentUser: any = null;
  let buildings: any[] = [];
  let plots: any[] = [];
  let loading = true;
  let error = '';

  let showAdd = false;
  let saving = false;
  let form = { plot_id: '', label: '', structure_type: 'apartment', description: '' };
  let photos: File[] = [];
  let captions: string[] = [];

  const roleText: Record<string, string> = { owner: 'Owner', caretaker: 'Caretaker', admin: 'Government' };
  const occupancy = (c: any) => (c.total ? Math.round(((c.occupied + c.notice) / c.total) * 100) : 0);

  $: usablePlots = plots.filter((p) => ['verified', 'approved'].includes(p.status));

  async function load() {
    loading = true;
    error = '';
    try {
      buildings = await listBuildings();
    } catch (err: any) {
      error = err.message;
    } finally {
      loading = false;
    }
  }

  async function loadPlots() {
    try {
      const r = await fetch(`${API}/api/plots`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } });
      plots = r.ok ? await r.json() : [];
    } catch {
      plots = [];
    }
  }

  function openAdd() {
    form = { plot_id: usablePlots[0]?.id ? String(usablePlots[0].id) : '', label: '', structure_type: 'apartment', description: '' };
    photos = [];
    captions = [];
    showAdd = true;
  }

  async function saveBuilding() {
    if (!form.plot_id || !form.label.trim() || photos.length < MIN_BUILDING_PHOTOS) return;
    saving = true;
    try {
      const b = await createBuilding(form.plot_id, {
        label: form.label.trim(), structure_type: form.structure_type, description: form.description
      }, photos, captions);
      showToast('success', `${b.label} added. Now add its units.`);
      goto(`/buildings/${b.id}`);
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      saving = false;
    }
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape') showAdd = false;
  }

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    const r = await fetch(`${API}/api/user/me`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } }).catch(() => null);
    if (!r || !r.ok) return goto('/login');
    currentUser = await r.json();
    await Promise.all([load(), loadPlots()]);
  });
</script>

<svelte:head><title>Buildings - LandLock</title></svelte:head>
<svelte:window on:keydown={onKey} />

<Navbar userType={currentUser?.role === 'official' ? 'official' : 'citizen'} activeLink="/buildings" userName={currentUser?.full_name || ''} />

<div class="page">
  <div class="wrap">
    <header class="head">
      <div>
        <h1>Buildings</h1>
        <p>Flats, shops and houses you own or look after. Add units, see what is vacant, and choose caretakers.</p>
      </div>
      <button class="pbtn primary" type="button" on:click={openAdd} disabled={loading}><Plus size={16} /> Add building</button>
    </header>

    {#if error}
      <p class="error-text">{error} <button class="link" on:click={load}>Try again</button></p>
    {/if}

    {#if loading}
      <div class="grid">
        {#each Array(3) as _}
          <div class="card">
            <div class="top"><Skeleton width="48px" height="48px" radius="16px" /><div class="grow"><Skeleton width="60%" height="1.1rem" /><Skeleton width="40%" height="0.85rem" style="margin-top: 0.5rem;" /></div></div>
            <Skeleton height="10px" radius="999px" style="margin-top: 1.25rem;" />
            <Skeleton width="70%" height="0.85rem" style="margin-top: 0.875rem;" />
          </div>
        {/each}
      </div>
    {:else if buildings.length === 0}
      <section class="card empty-big">
        <span class="empty-icon"><Building2 size={28} /></span>
        <h3>No buildings yet</h3>
        <p>Add a building on one of your verified plots. Then add its flats, rooms or shops and put vacant ones on the marketplace.</p>
        <button class="pbtn primary" type="button" on:click={openAdd}><Plus size={16} /> Add building</button>
      </section>
    {:else}
      <div class="grid">
        {#each buildings as b (b.id)}
          <a class="card bcard" href={`/buildings/${b.id}`}>
            <div class="top">
              {#if b.photos?.length}
                <img class="bphoto" src={photoUrl(b.photos[0].image_path)} alt="" />
              {:else}
                <span class="bicon">{#if b.government}<Landmark size={22} />{:else}<Building2 size={22} />{/if}</span>
              {/if}
              <div class="grow">
                <strong>{b.label}</strong>
                <span class="meta">{buildingTypeLabel(b.structure_type)}{#if b.location}<span class="sep">·</span><MapPin size={12} /> {b.location}{/if}</span>
              </div>
              <span class="chip {b.role}">{roleText[b.role] || b.role}</span>
            </div>

            {#if (b.photos?.length || 0) < b.min_photos}
              <p class="warn-line">Needs photos before its units can show on the marketplace.</p>
            {/if}
            {#if b.counts.total}
              <div class="bar" aria-label="Unit states">
                {#each ['occupied', 'notice', 'reserved', 'vacant'] as s}
                  {#if b.counts[s]}<span class="seg {s}" style="flex: {b.counts[s]}"></span>{/if}
                {/each}
              </div>
              <div class="stats">
                <span><b>{b.counts.total}</b> units</span>
                <span class="dot vacant"></span><span><b>{b.counts.vacant}</b> vacant</span>
                <span class="dot occupied"></span><span><b>{occupancy(b.counts)}%</b> let</span>
              </div>
            {:else}
              <p class="hint">No units yet. Open it to add flats, rooms or shops.</p>
            {/if}
            <ChevronRight size={18} class="chev" />
          </a>
        {/each}
      </div>
    {/if}
  </div>
</div>

{#if showAdd}
  <div class="overlay" on:click={() => (showAdd = false)} role="presentation">
    <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="add-title">
      <header class="sheet-head">
        <h2 id="add-title">Add a building</h2>
        <button class="close" type="button" on:click={() => (showAdd = false)} aria-label="Close"><X size={20} /></button>
      </header>

      {#if usablePlots.length === 0}
        <p class="note">A building has to sit on a plot that has been verified. You have no verified plots yet.</p>
        <footer class="sheet-foot">
          <a class="pbtn" href="/my-plots">My plots</a>
          <a class="pbtn primary" href="/register-land">Register land</a>
        </footer>
      {:else}
        <form on:submit|preventDefault={saveBuilding}>
          <label>Plot
            <select bind:value={form.plot_id} required>
              {#each usablePlots as p (p.id)}
                <option value={String(p.id)}>{p.plot_name || `Plot ${p.id}`}{p.district ? ` · ${p.district}` : ''}</option>
              {/each}
            </select>
          </label>
          <label>Building name
            <input bind:value={form.label} placeholder="For example: Area 47 Flats" maxlength="80" required />
          </label>
          <span class="lbl">Kind of building</span>
          <div class="pills">
            {#each BUILDING_TYPES as t}
              <button type="button" class="pill" class:on={form.structure_type === t.value} on:click={() => (form.structure_type = t.value)}>{t.label}</button>
            {/each}
          </div>
          <span class="lbl">Photos of the building (at least {MIN_BUILDING_PHOTOS})</span>
          <p class="sub">The outside and the inside. People looking to rent see these first.</p>
          <PhotoPicker bind:files={photos} bind:captions min={MIN_BUILDING_PHOTOS} max={MAX_BUILDING_PHOTOS} />
          <label>Notes (optional)
            <textarea bind:value={form.description} rows="2" placeholder="Anything tenants should know about the building"></textarea>
          </label>
          <footer class="sheet-foot">
            <button class="pbtn" type="button" on:click={() => (showAdd = false)}>Cancel</button>
            <button class="pbtn primary" type="submit" disabled={saving || !form.label.trim() || photos.length < MIN_BUILDING_PHOTOS}>{saving ? 'Uploading…' : 'Add building'}</button>
          </footer>
        </form>
      {/if}
    </div>
  </div>
{/if}

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 1240px; margin: 0 auto; padding: 1.5rem 1.5rem 4rem; }
  .head { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.25rem; }
  .head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .head p { margin: 0.25rem 0 0; color: var(--text-muted); max-width: 560px; }

  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(340px, 100%), 1fr)); gap: 1rem; }
  .bcard { position: relative; display: block; text-decoration: none; color: inherit; transition: transform 0.15s; }
  .bcard:hover { transform: translateY(-2px); }
  .bcard :global(.chev) { position: absolute; right: 1rem; bottom: 1.1rem; color: var(--text-subtle); }
  .top { display: flex; align-items: center; gap: 0.875rem; }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .grow strong { color: var(--text-heading); font-size: 1.0625rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .meta { display: flex; align-items: center; gap: 4px; font-size: 0.8125rem; color: var(--text-muted); overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  .sep { margin: 0 0.2rem; }
  .bphoto { width: 48px; height: 48px; border-radius: 16px; object-fit: cover; flex-shrink: 0; }
  .warn-line { margin: 0.9rem 0 0; padding: 0.5rem 0.75rem; border-radius: 12px; background: var(--color-amber-soft); color: var(--color-amber-text); font-size: 0.8125rem; font-weight: 600; }
  .sub { margin: 0.15rem 0 0; font-size: 0.8125rem; color: var(--text-muted); }
  .bicon { width: 48px; height: 48px; border-radius: 16px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); }
  .chip { font-size: 0.75rem; font-weight: 700; padding: 0.3rem 0.7rem; border-radius: var(--radius-pill); background: var(--surface-sunken); color: var(--text-heading); white-space: nowrap; }
  .chip.owner { background: var(--color-primary-soft); color: var(--color-primary); }
  .chip.caretaker { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .chip.admin { background: var(--color-amber-soft); color: var(--color-amber-text); }

  .bar { display: flex; gap: 3px; height: 10px; margin-top: 1.25rem; border-radius: 999px; overflow: hidden; background: var(--surface-sunken); }
  .seg.vacant, .dot.vacant { background: var(--color-success); }
  .seg.occupied, .dot.occupied { background: var(--color-primary); opacity: 0.55; }
  .seg.reserved { background: var(--color-blue); }
  .seg.notice { background: var(--color-amber); }
  .stats { display: flex; align-items: center; flex-wrap: wrap; gap: 0.35rem 0.5rem; margin-top: 0.875rem; padding-right: 1.5rem; font-size: 0.875rem; color: var(--text-muted); }
  .stats b { color: var(--text-heading); }
  .stats span:first-child { margin-right: 0.5rem; }
  .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
  .hint { margin: 1rem 0 0; color: var(--text-muted); font-size: 0.875rem; padding-right: 1.5rem; }

  .empty-big { text-align: center; padding: 3rem 1rem; display: flex; flex-direction: column; align-items: center; gap: 0.5rem; }
  .empty-icon { width: 60px; height: 60px; border-radius: 20px; background: var(--color-primary-soft); color: var(--color-primary); display: flex; align-items: center; justify-content: center; margin-bottom: 0.25rem; }
  .empty-big h3 { margin: 0; color: var(--text-heading); }
  .empty-big p { margin: 0 0 0.75rem; color: var(--text-muted); max-width: 420px; }
  .error-text { color: var(--color-error-text); }
  .link { background: none; border: none; color: var(--color-primary); font-weight: 600; cursor: pointer; }

  .pbtn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.65rem 1.2rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; text-decoration: none; background: var(--surface-sunken); color: var(--text-heading); }
  .pbtn:hover { background: var(--surface-hover); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .pbtn.primary:hover { background: var(--color-primary-hover); }
  .pbtn:disabled { opacity: 0.5; cursor: not-allowed; }

  .overlay { position: fixed; inset: 0; z-index: 3000; background: rgba(8, 20, 14, 0.55); display: flex; align-items: center; justify-content: center; padding: 1rem; }
  .sheet { width: min(500px, 100%); max-height: 92vh; overflow-y: auto; background: var(--surface-card); color: var(--text-primary); border-radius: 24px; padding: 1.25rem; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.35); }
  .sheet-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 1rem; }
  .sheet-head h2 { margin: 0; font-size: 1.125rem; color: var(--text-heading); }
  .close { width: 38px; height: 38px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .sheet-foot { display: flex; justify-content: flex-end; gap: 0.5rem; margin-top: 1.25rem; }
  .note { margin: 0; padding: 0.875rem 1rem; border-radius: 16px; background: var(--color-amber-soft); color: var(--color-amber-text); font-size: 0.9rem; }
  form label, .lbl { display: flex; flex-direction: column; gap: 0.35rem; margin-top: 0.875rem; font-weight: 600; font-size: 0.875rem; color: var(--text-heading); }
  form input, form select, form textarea { border: 1px solid var(--border); border-radius: 14px; padding: 0.65rem 0.875rem; background: var(--surface-card); color: var(--text-heading); font: inherit; font-weight: 400; font-size: 0.9375rem; }
  form input:focus, form select:focus, form textarea:focus { outline: 2px solid var(--color-primary); outline-offset: 1px; border-color: transparent; }
  .pills { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-top: 0.4rem; }
  .pill { padding: 0.45rem 0.9rem; border-radius: var(--radius-pill); border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); font: inherit; font-size: 0.85rem; font-weight: 600; cursor: pointer; }
  .pill.on { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }

  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 6rem; }
    .head h1 { font-size: 1.5rem; }
    .head .pbtn { width: 100%; }
    .overlay { align-items: flex-end; padding: 0; }
    .sheet { border-radius: 24px 24px 0 0; padding-bottom: 1.5rem; }
  }
</style>
