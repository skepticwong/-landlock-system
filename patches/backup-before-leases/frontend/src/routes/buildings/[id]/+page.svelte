<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { ArrowLeft, Plus, X, MapPin, UserPlus, Trash2, Megaphone, BedDouble, Users, Building2, Landmark, Search } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import {
    getBuilding, addUnits, updateUnit, deleteUnit, addCaretaker, removeCaretaker,
    UNIT_TYPES, UNIT_STATUSES, typeLabel, statusLabel, buildingTypeLabel, money, rangeLabels
  } from '$lib/rentals.js';

  const API = 'http://localhost:5000';
  $: id = $page.params.id;

  let currentUser: any = null;
  let b: any = null;
  let loading = true;
  let error = '';
  let filter = 'all';
  let q = '';

  // Add units sheet
  let showAdd = false;
  let adding = false;
  let mode: 'range' | 'one' = 'range';
  let add = blankAdd();
  function blankAdd() {
    return { label: '', prefix: '', range_from: '1', range_to: '10', pad: false, unit_type: 'flat', floor: '',
      bedrooms: '', bathrooms: '', size_sqm: '', monthly_rent: '', advertised: true };
  }
  $: preview = mode === 'range' ? rangeLabels(add.prefix, add.range_from, add.range_to, add.pad) : (add.label.trim() ? [add.label.trim()] : []);

  // Edit unit sheet
  let editing: any = null;
  let savingUnit = false;

  // Caretakers
  let caretakerPhone = '';
  let grantingCaretaker = false;

  const roleText: Record<string, string> = { owner: 'You own this building', caretaker: 'You are a caretaker here', admin: 'Government building' };
  const roomy = (t: string) => ['flat', 'room', 'house'].includes(t);

  $: units = b?.units || [];
  $: counts = b?.counts || { total: 0, vacant: 0, reserved: 0, occupied: 0, notice: 0 };
  $: shown = units.filter((u: any) =>
    (filter === 'all' || u.status === filter) && (!q || u.label.toLowerCase().includes(q.toLowerCase())));
  $: floors = groupByFloor(shown);
  $: rentRoll = units.filter((u: any) => ['occupied', 'notice'].includes(u.status)).reduce((s: number, u: any) => s + (u.monthly_rent || 0), 0);
  $: canManageCaretakers = b && ['owner', 'admin'].includes(b.role);

  function groupByFloor(list: any[]) {
    const groups = new Map<string, any[]>();
    for (const u of list) {
      const key = u.floor || '';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(u);
    }
    // Ground floor first, then 1, 2, 3 ...; units without a floor last
    const rank = (f: string) => (!f ? 1e9 : /^(g|gf|ground)$/i.test(f) ? -1 : Number.isFinite(Number(f)) ? Number(f) : 1e8);
    return [...groups.entries()]
      .sort((a, b) => rank(a[0]) - rank(b[0]) || a[0].localeCompare(b[0]))
      .map(([floor, items]) => ({ floor, items: items.sort((x, y) => x.label.localeCompare(y.label, undefined, { numeric: true })) }));
  }

  async function load() {
    try {
      b = await getBuilding(id);
      error = '';
    } catch (err: any) {
      error = err.status === 403 ? 'You do not manage this building.' : err.status === 404 ? 'This building does not exist.' : err.message;
    } finally {
      loading = false;
    }
  }

  function openAdd() {
    add = blankAdd();
    if (units.length) {
      const last = units[units.length - 1];
      add.unit_type = last.unit_type;
    }
    if (b?.structure_type === 'shop') add.unit_type = 'shop';
    if (b?.structure_type === 'office') add.unit_type = 'office';
    mode = 'range';
    showAdd = true;
  }

  async function saveUnits() {
    if (!preview.length) return;
    adding = true;
    const body: any = { unit_type: add.unit_type, floor: add.floor, monthly_rent: add.monthly_rent, size_sqm: add.size_sqm, advertised: add.advertised };
    if (roomy(add.unit_type)) { body.bedrooms = add.bedrooms; body.bathrooms = add.bathrooms; }
    if (mode === 'range') Object.assign(body, { prefix: add.prefix, range_from: add.range_from, range_to: add.range_to, pad: add.pad });
    else body.label = add.label;
    try {
      const res = await addUnits(id, body);
      const made = res.created.length;
      showToast('success', `Added ${made} unit${made === 1 ? '' : 's'}` + (res.skipped.length ? `. Skipped ${res.skipped.length} that already exist.` : '.'));
      showAdd = false;
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      adding = false;
    }
  }

  function openUnit(u: any) {
    editing = { ...u, bedrooms: u.bedrooms ?? '', bathrooms: u.bathrooms ?? '', size_sqm: u.size_sqm ?? '', monthly_rent: u.monthly_rent ?? '', floor: u.floor ?? '', description: u.description ?? '' };
  }

  async function saveUnit() {
    savingUnit = true;
    const { id: unitId, label, unit_type, floor, bedrooms, bathrooms, size_sqm, monthly_rent, status, advertised, description } = editing;
    try {
      await updateUnit(unitId, { label, unit_type, floor, bedrooms, bathrooms, size_sqm, monthly_rent, status, advertised, description });
      showToast('success', `${label} saved`);
      editing = null;
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      savingUnit = false;
    }
  }

  async function removeUnit() {
    const ok = await confirmDialog(`Remove ${editing.label} from ${b.label}? This cannot be undone.`, { title: 'Remove unit', confirmText: 'Remove', danger: true });
    if (!ok) return;
    try {
      await deleteUnit(editing.id);
      showToast('success', `${editing.label} removed`);
      editing = null;
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  async function grantCaretaker() {
    if (!caretakerPhone.trim()) return;
    grantingCaretaker = true;
    try {
      const m = await addCaretaker(id, caretakerPhone.trim());
      showToast('success', `${m.full_name} can now manage this building`);
      caretakerPhone = '';
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      grantingCaretaker = false;
    }
  }

  async function revokeCaretaker(m: any) {
    const ok = await confirmDialog(`${m.full_name} will no longer be able to manage ${b.label}.`, { title: 'Remove caretaker', confirmText: 'Remove', danger: true });
    if (!ok) return;
    try {
      await removeCaretaker(id, m.id);
      showToast('success', `${m.full_name} removed`);
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape') { showAdd = false; editing = null; }
  }

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    const r = await fetch(`${API}/api/user/me`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } }).catch(() => null);
    if (!r || !r.ok) return goto('/login');
    currentUser = await r.json();
    await load();
  });
</script>

<svelte:head><title>{b ? `${b.label} - ` : ''}Buildings - LandLock</title></svelte:head>
<svelte:window on:keydown={onKey} />

<Navbar userType={currentUser?.role === 'official' ? 'official' : 'citizen'} activeLink="/buildings" userName={currentUser?.full_name || ''} />

<div class="page">
  <div class="wrap">
    <a class="back" href="/buildings"><ArrowLeft size={16} /> Buildings</a>

    {#if loading}
      <div class="head"><div class="grow"><Skeleton width="260px" height="2rem" /><Skeleton width="200px" height="1rem" style="margin-top: 0.5rem;" /></div></div>
      <div class="kpis">{#each Array(4) as _}<div class="card kpi"><Skeleton width="60px" height="1.75rem" /><Skeleton width="90px" height="0.875rem" style="margin-top: 0.5rem;" /></div>{/each}</div>
      <div class="card"><div class="tiles">{#each Array(12) as _}<Skeleton height="84px" radius="16px" />{/each}</div></div>
    {:else if error}
      <section class="card empty-big">
        <span class="empty-icon"><Building2 size={28} /></span>
        <h3>{error}</h3>
        <a class="pbtn" href="/buildings">Back to buildings</a>
      </section>
    {:else if b}
      <header class="head">
        <span class="bicon">{#if b.government}<Landmark size={24} />{:else}<Building2 size={24} />{/if}</span>
        <div class="grow">
          <h1>{b.label}</h1>
          <p>{buildingTypeLabel(b.structure_type)}{#if b.location}<span class="sep">·</span><MapPin size={14} /> {b.location}{/if}</p>
          <span class="chip {b.role}">{roleText[b.role]}{#if b.role === 'caretaker' && b.owner_name} · owner {b.owner_name}{/if}</span>
        </div>
        <button class="pbtn primary" type="button" on:click={openAdd}><Plus size={16} /> Add units</button>
      </header>

      <section class="kpis" aria-label="Summary">
        <div class="card kpi"><strong>{counts.total}</strong><span>Units</span></div>
        <div class="card kpi"><strong class="ok">{counts.vacant}</strong><span>Vacant</span></div>
        <div class="card kpi"><strong>{counts.occupied + counts.notice}</strong><span>{counts.notice ? `Let (${counts.notice} on notice)` : 'Let'}</span></div>
        <div class="card kpi"><strong>{money(rentRoll) || 'MK 0'}</strong><span>Rent from let units / month</span></div>
      </section>

      <div class="layout">
        <section class="card units-card">
          <div class="toolbar">
            <div class="filters" role="tablist" aria-label="Filter units">
              <button class="pill" class:on={filter === 'all'} on:click={() => (filter = 'all')}>All <em>{counts.total}</em></button>
              {#each UNIT_STATUSES as s}
                <button class="pill" class:on={filter === s.value} on:click={() => (filter = s.value)}><i class="sw {s.value}"></i>{s.label} <em>{counts[s.value]}</em></button>
              {/each}
            </div>
            {#if units.length > 12}
              <label class="search"><Search size={16} /><input bind:value={q} placeholder="Find a unit" aria-label="Find a unit" /></label>
            {/if}
          </div>

          {#if units.length === 0}
            <div class="empty-big">
              <span class="empty-icon"><Plus size={28} /></span>
              <h3>No units yet</h3>
              <p>Add the flats, rooms, shops or stalls in this building. You can add many at once, like S1 to S24.</p>
              <button class="pbtn primary" type="button" on:click={openAdd}><Plus size={16} /> Add units</button>
            </div>
          {:else if shown.length === 0}
            <p class="muted">No units match.</p>
          {:else}
            {#each floors as f (f.floor)}
              {#if floors.length > 1 || f.floor}<h3 class="floor">{f.floor ? `Floor ${f.floor}` : 'No floor given'}</h3>{/if}
              <div class="tiles">
                {#each f.items as u (u.id)}
                  <button class="tile {u.status}" type="button" on:click={() => openUnit(u)} title="{u.label}: {statusLabel(u.status)}">
                    <span class="tl">{u.label}</span>
                    <span class="tt">{typeLabel(u.unit_type)}{u.bedrooms ? ` · ${u.bedrooms} bed` : ''}</span>
                    <span class="tr">{u.monthly_rent ? money(u.monthly_rent) : 'No rent set'}</span>
                    {#if u.status === 'vacant' && u.advertised && u.monthly_rent}<span class="ad" title="On the marketplace"><Megaphone size={13} /></span>{/if}
                  </button>
                {/each}
              </div>
            {/each}
            <p class="legend"><Megaphone size={13} /> means the unit is shown on the marketplace to people looking to rent.</p>
          {/if}
        </section>

        <aside class="card side">
          <div class="side-head"><h2><Users size={18} /> Caretakers</h2></div>
          {#if canManageCaretakers}
            <p class="muted small">A caretaker can add units and update who lives where. They cannot add other caretakers.</p>
            {#each b.managers as m (m.id)}
              <div class="person">
                <span class="avatar">{(m.full_name || '?').charAt(0).toUpperCase()}</span>
                <span class="who"><strong>{m.full_name}</strong><span>{m.phone}</span></span>
                <button class="icon-btn" type="button" on:click={() => revokeCaretaker(m)} aria-label="Remove {m.full_name}"><Trash2 size={16} /></button>
              </div>
            {:else}
              <p class="muted">No caretakers yet.</p>
            {/each}
            <form class="grant" on:submit|preventDefault={grantCaretaker}>
              <input type="tel" bind:value={caretakerPhone} placeholder="Phone, e.g. 0991 234 567" aria-label="Caretaker phone number" />
              <button class="pbtn primary" type="submit" disabled={grantingCaretaker || !caretakerPhone.trim()}><UserPlus size={16} /> Add</button>
            </form>
            <p class="muted small">They need a LandLock account with this phone number.</p>
          {:else}
            <p class="muted">{b.owner_name || 'The owner'} chooses who can manage this building.</p>
          {/if}
        </aside>
      </div>
    {/if}
  </div>
</div>

{#if showAdd}
  <div class="overlay" on:click={() => (showAdd = false)} role="presentation">
    <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="add-title">
      <header class="sheet-head">
        <h2 id="add-title">Add units</h2>
        <button class="close" type="button" on:click={() => (showAdd = false)} aria-label="Close"><X size={20} /></button>
      </header>
      <form on:submit|preventDefault={saveUnits}>
        <div class="seg-ctl">
          <button type="button" class:on={mode === 'range'} on:click={() => (mode = 'range')}>Many, numbered</button>
          <button type="button" class:on={mode === 'one'} on:click={() => (mode = 'one')}>Just one</button>
        </div>

        {#if mode === 'range'}
          <div class="row3">
            <label>Starts with<input bind:value={add.prefix} placeholder="e.g. S or A-" maxlength="10" /></label>
            <label>From<input type="number" min="0" bind:value={add.range_from} required /></label>
            <label>To<input type="number" min="0" bind:value={add.range_to} required /></label>
          </div>
          <label class="check"><input type="checkbox" bind:checked={add.pad} /> Same length numbers (01, 02 … 10)</label>
          <p class="preview">
            {#if preview.length === 0}Check the numbers.
            {:else if preview.length > 300}That is more than 300 units. Add them in smaller groups.
            {:else}<b>{preview.length} unit{preview.length === 1 ? '' : 's'}:</b> {preview.length > 6 ? `${preview.slice(0, 3).join(', ')} … ${preview.slice(-2).join(', ')}` : preview.join(', ')}{/if}
          </p>
        {:else}
          <label>Unit name<input bind:value={add.label} placeholder="e.g. Flat 3B, Shop 12" maxlength="40" required /></label>
        {/if}

        <span class="lbl">Kind of unit</span>
        <div class="pills">
          {#each UNIT_TYPES as t}
            <button type="button" class="pill" class:on={add.unit_type === t.value} on:click={() => (add.unit_type = t.value)}>{t.label}</button>
          {/each}
        </div>

        <div class="row3">
          <label>Monthly rent (MK)<input type="number" min="0" step="1000" bind:value={add.monthly_rent} placeholder="e.g. 150000" /></label>
          <label>Floor<input bind:value={add.floor} placeholder="e.g. G, 1, 2" maxlength="20" /></label>
          <label>Size (m²)<input type="number" min="0" bind:value={add.size_sqm} /></label>
        </div>
        {#if roomy(add.unit_type)}
          <div class="row3">
            <label>Bedrooms<input type="number" min="0" bind:value={add.bedrooms} /></label>
            <label>Bathrooms<input type="number" min="0" bind:value={add.bathrooms} /></label>
          </div>
        {/if}
        <label class="check"><input type="checkbox" bind:checked={add.advertised} /> Show vacant ones on the marketplace</label>

        <footer class="sheet-foot">
          <button class="pbtn" type="button" on:click={() => (showAdd = false)}>Cancel</button>
          <button class="pbtn primary" type="submit" disabled={adding || !preview.length || preview.length > 300}>
            {adding ? 'Adding…' : `Add ${preview.length || ''} unit${preview.length === 1 ? '' : 's'}`}
          </button>
        </footer>
      </form>
    </div>
  </div>
{/if}

{#if editing}
  <div class="overlay" on:click={() => (editing = null)} role="presentation">
    <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="unit-title">
      <header class="sheet-head">
        <h2 id="unit-title">{editing.label}</h2>
        <button class="close" type="button" on:click={() => (editing = null)} aria-label="Close"><X size={20} /></button>
      </header>
      <form on:submit|preventDefault={saveUnit}>
        <span class="lbl">State</span>
        <div class="seg-ctl four">
          {#each UNIT_STATUSES as s}
            <button type="button" class="{s.value}" class:on={editing.status === s.value} on:click={() => (editing.status = s.value)}>{s.label}</button>
          {/each}
        </div>

        <div class="row3">
          <label>Name<input bind:value={editing.label} maxlength="40" required /></label>
          <label>Monthly rent (MK)<input type="number" min="0" step="1000" bind:value={editing.monthly_rent} /></label>
          <label>Floor<input bind:value={editing.floor} maxlength="20" /></label>
        </div>
        <span class="lbl">Kind of unit</span>
        <div class="pills">
          {#each UNIT_TYPES as t}
            <button type="button" class="pill" class:on={editing.unit_type === t.value} on:click={() => (editing.unit_type = t.value)}>{t.label}</button>
          {/each}
        </div>
        <div class="row3">
          {#if roomy(editing.unit_type)}
            <label><span><BedDouble size={14} /> Bedrooms</span><input type="number" min="0" bind:value={editing.bedrooms} /></label>
            <label>Bathrooms<input type="number" min="0" bind:value={editing.bathrooms} /></label>
          {/if}
          <label>Size (m²)<input type="number" min="0" bind:value={editing.size_sqm} /></label>
        </div>
        <label>Notes for people looking to rent<textarea rows="2" bind:value={editing.description} maxlength="1000"></textarea></label>
        <label class="check"><input type="checkbox" bind:checked={editing.advertised} /> Show on the marketplace while vacant</label>
        {#if editing.status === 'vacant' && editing.advertised && !editing.monthly_rent}
          <p class="note">Set a monthly rent so people can find it on the marketplace.</p>
        {/if}

        <footer class="sheet-foot spread">
          <button class="pbtn danger" type="button" on:click={removeUnit} disabled={['occupied', 'notice'].includes(editing.status)} title={['occupied', 'notice'].includes(editing.status) ? 'Mark it vacant first' : ''}><Trash2 size={16} /> Remove</button>
          <span class="gap"></span>
          <button class="pbtn" type="button" on:click={() => (editing = null)}>Cancel</button>
          <button class="pbtn primary" type="submit" disabled={savingUnit}>{savingUnit ? 'Saving…' : 'Save'}</button>
        </footer>
      </form>
    </div>
  </div>
{/if}

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 1240px; margin: 0 auto; padding: 1.25rem 1.5rem 4rem; }
  .sep { margin: 0 0.25rem; }
  .back { display: inline-flex; align-items: center; gap: 4px; font-size: 0.875rem; font-weight: 600; color: var(--color-primary); text-decoration: none; }

  .head { display: flex; align-items: center; gap: 1rem; flex-wrap: wrap; margin: 0.75rem 0 1.25rem; }
  .grow { flex: 1; min-width: 0; }
  .head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); overflow-wrap: anywhere; }
  .head p { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; margin: 0.2rem 0 0.4rem; color: var(--text-muted); }
  .bicon { width: 56px; height: 56px; border-radius: 18px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); }
  .chip { display: inline-block; font-size: 0.75rem; font-weight: 700; padding: 0.3rem 0.7rem; border-radius: var(--radius-pill); background: var(--color-primary-soft); color: var(--color-primary); }
  .chip.caretaker { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .chip.admin { background: var(--color-amber-soft); color: var(--color-amber-text); }

  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; min-width: 0; }
  .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; margin-bottom: 1rem; }
  .kpi { display: flex; flex-direction: column; }
  .kpi strong { font-size: 1.6rem; line-height: 1.15; font-weight: 800; color: var(--text-heading); overflow-wrap: anywhere; }
  .kpi strong.ok { color: var(--color-success); }
  .kpi span { font-size: 0.875rem; color: var(--text-muted); }

  .layout { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 1rem; align-items: start; }
  .toolbar { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 0.5rem; }
  .filters { display: flex; gap: 0.4rem; overflow-x: auto; scrollbar-width: none; max-width: 100%; }
  .filters::-webkit-scrollbar { display: none; }
  .pill { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; padding: 0.45rem 0.9rem; border-radius: var(--radius-pill); border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); font: inherit; font-size: 0.85rem; font-weight: 600; cursor: pointer; }
  .pill em { font-style: normal; color: var(--text-muted); font-weight: 600; }
  .pill.on { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .pill.on em { color: inherit; opacity: 0.85; }
  .sw { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
  .search { display: flex; align-items: center; gap: 6px; padding: 0 0.875rem; border-radius: var(--radius-pill); background: var(--surface-muted); color: var(--text-muted); }
  .search input { border: none; background: transparent; padding: 0.55rem 0; width: 140px; color: var(--text-heading); font: inherit; outline: none; }

  .floor { margin: 1rem 0 0.5rem; font-size: 0.8125rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-muted); }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 0.625rem; margin-top: 0.5rem; }
  .tile { position: relative; display: flex; flex-direction: column; align-items: flex-start; gap: 2px; padding: 0.75rem; min-height: 84px; border-radius: 16px; border: 2px solid transparent; text-align: left; cursor: pointer; font: inherit; color: var(--text-heading); transition: transform 0.12s, border-color 0.12s; }
  .tile:hover { transform: translateY(-1px); border-color: var(--color-primary); }
  .tl { font-weight: 800; font-size: 1rem; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 1rem; }
  .tt, .tr { font-size: 0.75rem; color: var(--text-muted); max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tr { margin-top: auto; font-weight: 600; color: var(--text-body); }
  .ad { position: absolute; top: 0.6rem; right: 0.6rem; color: var(--color-success); }
  .tile.vacant, .sw.vacant { background: var(--color-success-soft); }
  .sw.vacant { background: var(--color-success); }
  .tile.reserved { background: var(--color-blue-soft); }
  .sw.reserved { background: var(--color-blue); }
  .tile.occupied { background: var(--surface-sunken); }
  .sw.occupied { background: var(--text-subtle); }
  .tile.notice { background: var(--color-amber-soft); }
  .sw.notice { background: var(--color-amber); }
  .legend { display: flex; align-items: center; gap: 6px; margin: 1rem 0 0; font-size: 0.8125rem; color: var(--text-muted); }
  .muted { color: var(--text-muted); margin: 0.5rem 0; }
  .small { font-size: 0.8125rem; }

  .side-head h2 { display: flex; align-items: center; gap: 0.5rem; margin: 0; font-size: 1.0625rem; color: var(--text-heading); }
  .person { display: flex; align-items: center; gap: 0.75rem; padding: 0.6rem 0; border-bottom: 1px solid var(--border-subtle); }
  .avatar { width: 38px; height: 38px; border-radius: 50%; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--color-blue-soft); color: var(--color-blue-text); font-weight: 700; }
  .who { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .who strong { color: var(--text-heading); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .who span { font-size: 0.8125rem; color: var(--text-muted); }
  .icon-btn { width: 34px; height: 34px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--color-danger); display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .grant { display: flex; gap: 0.5rem; margin-top: 0.875rem; }
  .grant input { flex: 1; min-width: 0; border: 1px solid var(--border); border-radius: var(--radius-pill); padding: 0.6rem 0.9rem; background: var(--surface-card); color: var(--text-heading); font: inherit; font-size: 0.875rem; }

  .empty-big { text-align: center; padding: 2.5rem 1rem; display: flex; flex-direction: column; align-items: center; gap: 0.5rem; }
  .empty-icon { width: 56px; height: 56px; border-radius: 18px; background: var(--color-primary-soft); color: var(--color-primary); display: flex; align-items: center; justify-content: center; }
  .empty-big h3 { margin: 0; color: var(--text-heading); }
  .empty-big p { margin: 0 0 0.75rem; color: var(--text-muted); max-width: 400px; }

  .pbtn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.65rem 1.2rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; text-decoration: none; background: var(--surface-sunken); color: var(--text-heading); white-space: nowrap; }
  .pbtn:hover { background: var(--surface-hover); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .pbtn.primary:hover { background: var(--color-primary-hover); }
  .pbtn.danger { background: var(--color-danger-soft); color: var(--color-danger); }
  .pbtn:disabled { opacity: 0.5; cursor: not-allowed; }

  .overlay { position: fixed; inset: 0; z-index: 3000; background: rgba(8, 20, 14, 0.55); display: flex; align-items: center; justify-content: center; padding: 1rem; }
  .sheet { width: min(540px, 100%); max-height: 92vh; overflow-y: auto; background: var(--surface-card); color: var(--text-primary); border-radius: 24px; padding: 1.25rem; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.35); }
  .sheet-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 0.75rem; }
  .sheet-head h2 { margin: 0; font-size: 1.125rem; color: var(--text-heading); }
  .close { width: 38px; height: 38px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .sheet-foot { display: flex; justify-content: flex-end; gap: 0.5rem; margin-top: 1.25rem; flex-wrap: wrap; }
  .sheet-foot .gap { flex: 1; }
  form label, .lbl { display: flex; flex-direction: column; gap: 0.35rem; margin-top: 0.875rem; font-weight: 600; font-size: 0.8125rem; color: var(--text-heading); min-width: 0; }
  form label > span { display: inline-flex; align-items: center; gap: 4px; }
  form input:not([type='checkbox']), form textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 14px; padding: 0.6rem 0.8rem; background: var(--surface-card); color: var(--text-heading); font: inherit; font-weight: 400; font-size: 0.9375rem; }
  form input:focus, form textarea:focus { outline: 2px solid var(--color-primary); outline-offset: 1px; border-color: transparent; }
  .row3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0 0.75rem; }
  .check { flex-direction: row !important; align-items: center; gap: 0.5rem !important; font-weight: 500 !important; font-size: 0.875rem !important; }
  .check input { width: 18px; height: 18px; accent-color: var(--color-primary); }
  .pills { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-top: 0.4rem; }
  .preview { margin: 0.75rem 0 0; padding: 0.7rem 0.9rem; border-radius: 14px; background: var(--surface-muted); font-size: 0.875rem; color: var(--text-body); overflow-wrap: anywhere; }
  .note { margin: 0.75rem 0 0; padding: 0.7rem 0.9rem; border-radius: 14px; background: var(--color-amber-soft); color: var(--color-amber-text); font-size: 0.875rem; }
  .seg-ctl { display: flex; gap: 4px; padding: 4px; border-radius: var(--radius-pill); background: var(--surface-sunken); margin-top: 0.4rem; }
  .seg-ctl button { flex: 1; padding: 0.5rem 0.5rem; border-radius: var(--radius-pill); border: none; background: transparent; color: var(--text-muted); font: inherit; font-weight: 600; font-size: 0.85rem; cursor: pointer; white-space: nowrap; }
  .seg-ctl button.on { background: var(--surface-card); color: var(--text-heading); box-shadow: var(--shadow-card); }
  .seg-ctl.four button.on.vacant { background: var(--color-success); color: #fff; }
  .seg-ctl.four button.on.reserved { background: var(--color-blue); color: #fff; }
  .seg-ctl.four button.on.occupied { background: var(--color-primary); color: var(--text-on-primary); }
  .seg-ctl.four button.on.notice { background: var(--color-amber); color: #fff; }

  @media (max-width: 960px) {
    .layout { grid-template-columns: 1fr; }
  }
  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 6rem; }
    .head h1 { font-size: 1.5rem; }
    .bicon { display: none; }
    .head .pbtn { width: 100%; }
    .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.75rem; }
    .kpi strong { font-size: 1.3rem; }
    .tiles { grid-template-columns: repeat(auto-fill, minmax(100px, 1fr)); }
    .row3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .seg-ctl.four { flex-wrap: wrap; border-radius: 18px; }
    .seg-ctl.four button { flex: 1 1 45%; }
    .overlay { align-items: flex-end; padding: 0; }
    .sheet { border-radius: 24px 24px 0 0; padding-bottom: 1.5rem; }
  }
</style>
