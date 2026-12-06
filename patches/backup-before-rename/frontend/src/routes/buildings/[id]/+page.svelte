<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { ArrowLeft, Plus, X, Camera, MapPin, UserPlus, Trash2, Megaphone, BedDouble, Users, Building2, Landmark, Search, Inbox, ListOrdered, KeyRound, Check, Clock, ShieldCheck, Pencil, Wrench, Siren, ChevronRight } from 'lucide-svelte';
  import RepairSheet from '$lib/components/RepairSheet.svelte';
  import { buildingRepairs, when as ago, visitText } from '$lib/repairs.js';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast, confirmDialog, promptDialog } from '$lib/notify';
  import {
    getBuilding, addUnits, updateUnit, deleteUnit, addCaretaker, removeCaretaker,
    UNIT_TYPES, UNIT_STATUSES, typeLabel, statusLabel, buildingTypeLabel, money, rangeLabels,
    buildingApplications, acceptApplication, declineApplication, addTenant, getLease, leaseAction,
    buildingWaitlist, setWaitlist, removeFromWaitlist, LEASE_STATUS, shortDate, timeLeft, today, ordinal,
    addBuildingPhotos, deleteBuildingPhoto, captionBuildingPhoto, addUnitPhotos, captionUnitPhoto, deleteUnitPhoto, MAX_UNIT_PHOTOS, shrinkPhoto, photoUrl, MAX_BUILDING_PHOTOS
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

  // Applications, leases, waiting list
  let applications: any[] = [];
  let waitlist: any[] = [];
  let lease: any = null;          // full lease of the unit being edited
  let leaseBusy = false;
  let noticeDate = '';
  let showNotice = false;
  let terms: any = null;          // terms sheet: { kind: 'accept' | 'add', app?, unit }
  let savingTerms = false;
  $: pendingApps = applications.filter((a) => a.status === 'pending');
  $: locked = !!(editing && (editing.lease || editing.offer));

  // Photos
  let photoInput: HTMLInputElement;
  let uploading = false;
  let viewing: any = null; // the photo open full size
  $: photos = b?.photos || [];
  $: needPhotos = b ? Math.max(0, b.min_photos - photos.length) : 0;

  async function uploadPhotos(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const chosen = [...(input.files || [])].slice(0, MAX_BUILDING_PHOTOS - photos.length);
    input.value = '';
    if (!chosen.length) return;
    uploading = true;
    try {
      const shrunk = await Promise.all(chosen.map((f) => shrinkPhoto(f)));
      b.photos = await addBuildingPhotos(id, shrunk);
      showToast('success', `${shrunk.length} photo${shrunk.length === 1 ? '' : 's'} added`);
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      uploading = false;
    }
  }

  async function dropPhoto(p: any) {
    if (!(await confirmDialog('Remove this photo?', { title: 'Remove photo', confirmText: 'Remove', danger: true }))) return;
    try {
      b.photos = await deleteBuildingPhoto(id, p.id);
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  // Captions: text under one photo, or the same text under all of them
  async function editCaption(p: any | null) {
    const value = await promptDialog(p ? 'This shows under the photo, like a caption on Facebook.' : 'This text will show under every photo of the building.', {
      title: p ? 'Photo caption' : 'Same caption for all photos', confirmText: 'Save', value: p?.caption || '',
      placeholder: 'For example: Front of the building, Kitchen, Parking'
    });
    if (value === null || value === undefined) return;
    try {
      b.photos = await captionBuildingPhoto(id, p ? p.id : null, value);
      if (viewing) viewing = b.photos.find((x: any) => x.id === viewing.id) || null;
      showToast('success', p ? 'Caption saved' : 'Caption added to every photo');
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  // A unit's own photos (optional). Saved straight away, not with the form.
  let unitPhotoInput: HTMLInputElement;
  let unitUploading = false;
  function setUnitPhotos(unitId: number, list: any[]) {
    b.units = b.units.map((u: any) => (u.id === unitId ? { ...u, photos: list } : u));
    if (editing && editing.id === unitId) editing = { ...editing, photos: list };
  }
  async function uploadUnitPhotos(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const have = editing?.photos?.length || 0;
    const chosen = [...(input.files || [])].slice(0, MAX_UNIT_PHOTOS - have);
    input.value = '';
    if (!chosen.length || !editing) return;
    unitUploading = true;
    try {
      const shrunk = await Promise.all(chosen.map((f) => shrinkPhoto(f)));
      setUnitPhotos(editing.id, await addUnitPhotos(editing.id, shrunk));
      showToast('success', `Photo${shrunk.length === 1 ? '' : 's'} added to ${editing.label}`);
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      unitUploading = false;
    }
  }
  async function editUnitCaption(p: any) {
    const value = await promptDialog(`Shown under this photo of ${editing.label}.`, {
      title: 'Photo caption', confirmText: 'Save', value: p.caption || '', placeholder: 'For example: Bigger kitchen, View from the balcony'
    });
    if (value === null || value === undefined) return;
    try { setUnitPhotos(editing.id, await captionUnitPhoto(editing.id, p.id, value)); } catch (err: any) { showToast('error', err.message); }
  }
  async function dropUnitPhoto(p: any) {
    if (!(await confirmDialog('Remove this photo of the unit?', { title: 'Remove photo', confirmText: 'Remove', danger: true }))) return;
    try { setUnitPhotos(editing.id, await deleteUnitPhoto(editing.id, p.id)); } catch (err: any) { showToast('error', err.message); }
  }

  // Repairs reported by tenants
  let repairs: any[] = [];
  let repairCounts: any = { open: 0, new: 0, closed: 0 };
  let repairView: 'open' | 'closed' = 'open';
  let openRepair: number | null = null;
  let repairsEl: HTMLElement;
  $: repairsByUnit = repairView === 'open'
    ? repairs.reduce((m: Record<number, number>, x: any) => ((m[x.unit_id] = (m[x.unit_id] || 0) + 1), m), {})
    : {};
  async function loadRepairs() {
    try {
      const body = await buildingRepairs(id, repairView);
      repairs = body.repairs;
      repairCounts = body.counts;
    } catch {
      repairs = [];
    }
  }
  function showRepairs(view: 'open' | 'closed') {
    if (repairView === view) return;
    repairView = view;
    loadRepairs();
  }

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
      [b, applications, waitlist] = await Promise.all([
        getBuilding(id), buildingApplications(id).catch(() => []), buildingWaitlist(id).catch(() => []), loadRepairs()
      ]);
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

  async function openUnit(u: any) {
    lease = null;
    showNotice = false;
    if (u.lease) getLease(u.lease.id).then((l) => (lease = l)).catch(() => (lease = null));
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

  function blankTerms(unit: any) {
    return { monthly_rent: unit?.monthly_rent ?? '', deposit: unit?.monthly_rent ?? '', start_date: today(), due_day: 1,
      grace_days: 5, notice_days: 30, late_fee: '', hold_hours: 72, terms: '', phone: '', deposit_received: false };
  }

  function openAccept(app: any) {
    const unit = units.find((u: any) => u.id === app.unit_id);
    terms = { kind: 'accept', app, unit, form: blankTerms(unit) };
  }

  function openAddTenant() {
    const unit = units.find((u: any) => u.id === editing.id);
    editing = null;
    terms = { kind: 'add', unit, form: blankTerms(unit) };
  }

  async function saveTerms() {
    savingTerms = true;
    const f = terms.form;
    const body: any = { monthly_rent: f.monthly_rent, deposit: f.deposit || 0, start_date: f.start_date, due_day: f.due_day,
      grace_days: f.grace_days, notice_days: f.notice_days, late_fee: f.late_fee, hold_hours: f.hold_hours, terms: f.terms };
    try {
      if (terms.kind === 'accept') {
        await acceptApplication(terms.app.id, body);
        showToast('success', `${terms.unit.label} is held for ${terms.app.applicant.full_name}. They need to confirm the lease.`);
      } else {
        await addTenant(terms.unit.id, { ...body, phone: f.phone, deposit_received: f.deposit_received });
        showToast('success', `Lease sent. The tenant confirms it from their account.`);
      }
      terms = null;
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      savingTerms = false;
    }
  }

  async function decline(app: any) {
    const ok = await confirmDialog(`Decline ${app.applicant.full_name}'s application for ${app.unit_label}?`, { title: 'Decline application', confirmText: 'Decline', danger: true });
    if (!ok) return;
    try {
      await declineApplication(app.id, '');
      showToast('success', 'Application declined');
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  async function act(action: string, body: any = {}, question = '') {
    if (question && !(await confirmDialog(question, { title: 'Please confirm', confirmText: 'Yes' }))) return;
    leaseBusy = true;
    try {
      lease = await leaseAction(lease.id, action, body);
      showNotice = false;
      showToast('success', 'Saved');
      await load();
      const u = units.find((x: any) => x.id === lease.unit_id);
      if (u && editing) editing = { ...editing, status: u.status, lease: u.lease, offer: u.offer };
      if (!['reserved', 'active', 'notice'].includes(lease.status)) lease = null;
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      leaseBusy = false;
    }
  }

  async function toggleWaitlist() {
    try {
      await setWaitlist(id, !b.waitlist_enabled);
      showToast('success', b.waitlist_enabled ? 'Waiting list turned off' : 'Waiting list turned on');
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  async function dropFromWaitlist(e: any) {
    if (!(await confirmDialog(`Take ${e.person.full_name} off the waiting list?`, { title: 'Remove from waiting list', confirmText: 'Remove', danger: true }))) return;
    try {
      await removeFromWaitlist(id, e.id);
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape' && openRepair) return;
    if (e.key === 'Escape') { showAdd = false; editing = null; terms = null; viewing = null; }
  }

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    const r = await fetch(`${API}/api/user/me`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } }).catch(() => null);
    if (!r || !r.ok) return goto('/login');
    currentUser = await r.json();
    await load();
    const params = $page.url.searchParams;
    const rid = Number(params.get('r'));
    if (rid) openRepair = rid;
    if (params.get('tab') === 'repairs' && repairsEl) repairsEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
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

      <section class="card photos-card" class:short={needPhotos}>
        {#if needPhotos}
          <p class="photo-warn">Add {needPhotos} more photo{needPhotos === 1 ? '' : 's'} of this building. Until then its units are not shown on the marketplace.</p>
        {/if}
        {#if photos.length > 1}
          <div class="ph-head"><button type="button" class="ph-all" on:click={() => editCaption(null)}><Pencil size={13} /> Same caption for all photos</button></div>
        {/if}
        <div class="strip">
          {#each photos as p, i (p.id)}
            <figure class="ph-item">
              <div class="ph">
                <button type="button" class="ph-open" on:click={() => (viewing = p)} aria-label="View photo {i + 1}"><img src={photoUrl(p.image_path)} alt={p.caption || `${b.label} photo ${i + 1}`} loading="lazy" /></button>
                <button type="button" class="ph-rm" on:click={() => dropPhoto(p)} aria-label="Remove photo {i + 1}"><X size={14} /></button>
              </div>
              <button type="button" class="ph-cap" class:empty={!p.caption} on:click={() => editCaption(p)}>
                {#if p.caption}{p.caption}{:else}<Pencil size={12} /> Add a caption{/if}
              </button>
            </figure>
          {/each}
          {#if photos.length < MAX_BUILDING_PHOTOS}
            <button type="button" class="ph-add" on:click={() => photoInput.click()} disabled={uploading}><Camera size={22} /><span>{uploading ? 'Uploading…' : 'Add photos'}</span></button>
          {/if}
          <input bind:this={photoInput} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden on:change={uploadPhotos} />
        </div>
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
                    <span class="tl">{u.label}{#if u.photos?.length}<span class="has-ph" title="Has its own photos"><Camera size={11} /></span>{/if}{#if repairView === 'open' && repairsByUnit[u.id]}<span class="has-fix" title="{repairsByUnit[u.id]} open repair{repairsByUnit[u.id] === 1 ? '' : 's'}"><Wrench size={11} /></span>{/if}</span>
                    <span class="tt">{u.lease ? u.lease.tenant_name : u.offer ? `Offered to ${u.offer.to}` : `${typeLabel(u.unit_type)}${u.bedrooms ? ` · ${u.bedrooms} bed` : ''}`}</span>
                    <span class="tr">{u.monthly_rent ? money(u.monthly_rent) : 'No rent set'}</span>
                    {#if u.applications}<span class="apps" title="{u.applications} application{u.applications === 1 ? '' : 's'}">{u.applications}</span>
                    {:else if u.lease?.status === 'reserved'}<span class="ad wait" title="Waiting for the tenant to confirm"><Clock size={13} /></span>
                    {:else if u.lease}<span class="ad leased" title="Lease on LandLock"><KeyRound size={13} /></span>
                    {:else if u.status === 'vacant' && u.advertised && u.monthly_rent}<span class="ad" title="On the marketplace"><Megaphone size={13} /></span>{/if}
                  </button>
                {/each}
              </div>
            {/each}
            <p class="legend"><span><Megaphone size={13} /> on the marketplace</span><span><KeyRound size={13} /> lease on LandLock</span><span><Clock size={13} /> waiting for the tenant</span><span><i class="apps-dot">2</i> applications</span>{#if repairCounts.open}<span class="fix-key"><Wrench size={13} /> open repair</span>{/if}</p>
          {/if}
        </section>

        <div class="side-col">
        <section class="card side repairs-card" bind:this={repairsEl}>
          <div class="side-head">
            <h2><Wrench size={18} /> Repairs</h2>
            {#if repairCounts.new}<span class="count" title="New">{repairCounts.new}</span>{/if}
          </div>
          <div class="rtabs" role="tablist" aria-label="Repairs">
            <button type="button" role="tab" aria-selected={repairView === 'open'} class:on={repairView === 'open'} on:click={() => showRepairs('open')}>Open <em>{repairCounts.open}</em></button>
            <button type="button" role="tab" aria-selected={repairView === 'closed'} class:on={repairView === 'closed'} on:click={() => showRepairs('closed')}>Finished <em>{repairCounts.closed}</em></button>
          </div>
          {#each repairs as x (x.id)}
            <button class="rrow" type="button" on:click={() => (openRepair = x.id)}>
              <span class="ricon" class:urgent={x.urgency === 'emergency'} class:new={x.status === 'reported'}>{#if x.urgency === 'emergency'}<Siren size={16} />{:else}<Wrench size={16} />{/if}</span>
              <span class="who">
                <strong>{x.title}</strong>
                <span>{x.unit_label} · {x.tenant_name}</span>
                <span class="rline"><b class="rstat {x.status}">{x.status_label}</b>{x.status === 'scheduled' && x.visit_at ? visitText(x.visit_at) : ago(x.updated_at)}</span>
              </span>
              <ChevronRight size={16} class="chev" />
            </button>
          {:else}
            <p class="muted small">{repairView === 'open' ? 'Nothing to fix. Tenants report problems from their account and you are told straight away.' : 'Finished repairs show here.'}</p>
          {/each}
        </section>

        <section class="card side">
          <div class="side-head"><h2><Inbox size={18} /> Applications</h2>{#if pendingApps.length}<span class="count">{pendingApps.length}</span>{/if}</div>
          {#each pendingApps as a (a.id)}
            <div class="app">
              <div class="app-top">
                <span class="avatar">{(a.applicant.full_name || '?').charAt(0).toUpperCase()}</span>
                <span class="who">
                  <strong>{a.applicant.full_name}{#if a.applicant.identity_verified} <ShieldCheck size={14} class="ok-ic" />{/if}</strong>
                  <span>{a.unit_label} · {a.applicant.phone || 'no phone'}</span>
                </span>
              </div>
              {#if a.from_waitlist}<p class="tag">From the waiting list</p>{/if}
              {#if a.message}<p class="msg">"{a.message}"</p>{/if}
              <div class="app-actions">
                <button class="pbtn small" type="button" on:click={() => decline(a)}>Decline</button>
                <button class="pbtn small primary" type="button" on:click={() => openAccept(a)}><Check size={15} /> Accept</button>
              </div>
            </div>
          {:else}
            <p class="muted small">No applications right now. People apply from the marketplace.</p>
          {/each}
        </section>

        <section class="card side">
          <div class="side-head">
            <h2><ListOrdered size={18} /> Waiting list</h2>
            {#if canManageCaretakers}
              <button class="switch" class:on={b.waitlist_enabled} type="button" role="switch" aria-checked={b.waitlist_enabled} on:click={toggleWaitlist} aria-label="Waiting list on or off"><span></span></button>
            {/if}
          </div>
          {#if !b.waitlist_enabled}
            <p class="muted small">Off. Turn it on for busy places like markets: when a unit frees up, it is offered to the first person in line, who has 48 hours to take it.</p>
          {:else if waitlist.length === 0}
            <p class="muted small">On. Nobody is waiting yet. People join from the marketplace.</p>
          {:else}
            {#each waitlist as e, i (e.id)}
              <div class="person">
                <span class="pos">{e.status === 'offered' ? '→' : e.position}</span>
                <span class="who"><strong>{e.person.full_name}</strong><span>{e.status === 'offered' ? `Offered ${e.offered_unit?.label}, ${timeLeft(e.offer_expires_at)} left` : `${e.unit_type ? typeLabel(e.unit_type) : 'Any unit'} · ${e.person.phone || ''}`}</span></span>
                <button class="icon-btn" type="button" on:click={() => dropFromWaitlist(e)} aria-label="Remove {e.person.full_name}"><Trash2 size={16} /></button>
              </div>
            {/each}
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
      </div>
    {/if}
  </div>
</div>

{#if openRepair}
  <RepairSheet repairId={openRepair} on:close={() => (openRepair = null)} on:changed={loadRepairs} />
{/if}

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
      {#if editing.lease}
        <section class="lease">
          {#if !lease}
            <Skeleton height="96px" radius="16px" />
          {:else}
            <div class="lease-head">
              <span class="avatar">{lease.tenant.full_name.charAt(0).toUpperCase()}</span>
              <span class="who"><strong>{lease.tenant.full_name}</strong><span>{lease.tenant.phone || ''}</span></span>
              <span class="lstatus {lease.status}">{LEASE_STATUS[lease.status]}</span>
            </div>
            <dl class="facts">
              <div><dt>Rent</dt><dd>{money(lease.monthly_rent)} on the {ordinal(lease.due_day)}</dd></div>
              <div><dt>Deposit</dt><dd>{lease.deposit ? money(lease.deposit) : 'None'}{#if lease.deposit}{lease.deposit_received_at ? ' · received' : ' · not yet received'}{/if}</dd></div>
              <div><dt>Starts</dt><dd>{shortDate(lease.start_date)}</dd></div>
              {#if lease.end_date}<div><dt>Ends</dt><dd>{shortDate(lease.end_date)}</dd></div>{/if}
            </dl>
            {#if lease.status === 'reserved'}
              <p class="hint"><Clock size={14} /> Held for {timeLeft(lease.hold_until)} more. {lease.tenant_confirmed_at ? 'The tenant has confirmed.' : 'Waiting for the tenant to confirm the terms.'}</p>
            {:else if lease.status === 'notice'}
              <p class="hint">{lease.notice_given_by === 'tenant' ? 'The tenant' : 'You'} gave notice{lease.notice_reason ? `: "${lease.notice_reason}"` : ''}. Confirm move-out once the keys are back.</p>
            {/if}
            {#if showNotice}
              <form class="notice-form" on:submit|preventDefault={() => act('notice', { end_date: noticeDate })}>
                <label>Lease ends on<input type="date" bind:value={noticeDate} min={today()} required /></label>
                <span class="muted small">The lease asks for {lease.notice_days} days' notice.</span>
                <div class="lease-actions"><button class="pbtn small" type="button" on:click={() => (showNotice = false)}>Back</button><button class="pbtn small primary" type="submit" disabled={leaseBusy}>Give notice</button></div>
              </form>
            {:else}
              <div class="lease-actions">
                {#if lease.can.record_deposit}<button class="pbtn small primary" type="button" disabled={leaseBusy} on:click={() => act('deposit-received', {}, `Record that ${lease.tenant.full_name} paid the ${money(lease.deposit)} deposit?`)}>Deposit received</button>{/if}
                {#if lease.can.extend_hold}<button class="pbtn small" type="button" disabled={leaseBusy} on:click={() => act('extend-hold', { hours: 24 })}>Hold 1 more day</button>{/if}
                {#if lease.can.give_notice}<button class="pbtn small" type="button" on:click={() => { noticeDate = new Date(Date.now() + lease.notice_days * 864e5).toISOString().slice(0, 10); showNotice = true; }}>Give notice</button>{/if}
                {#if lease.can.withdraw_notice}<button class="pbtn small" type="button" disabled={leaseBusy} on:click={() => act('withdraw-notice')}>Withdraw notice</button>{/if}
                {#if lease.can.end}<button class="pbtn small primary" type="button" disabled={leaseBusy} on:click={() => act('end', {}, `Confirm ${lease.tenant.full_name} has moved out of ${editing.label}? The unit becomes vacant.`)}>Confirm move-out</button>{/if}
                {#if lease.can.cancel}<button class="pbtn small danger" type="button" disabled={leaseBusy} on:click={() => act('cancel', {}, `Cancel the reservation for ${lease.tenant.full_name}? The unit becomes vacant.`)}>Cancel reservation</button>{/if}
              </div>
            {/if}
          {/if}
        </section>
      {:else if editing.offer}
        <p class="note">Offered to {editing.offer.to} from the waiting list. They have {timeLeft(editing.offer.expires_at)} to answer.</p>
      {:else}
        <button class="pbtn wide" type="button" on:click={openAddTenant}><UserPlus size={16} /> Add a tenant to {editing.label}</button>
      {/if}
      <form on:submit|preventDefault={saveUnit}>
        <span class="lbl">{locked ? 'State (set by the lease)' : 'State'}</span>
        <div class="seg-ctl four" class:locked>
          {#each UNIT_STATUSES as s}
            <button type="button" class="{s.value}" class:on={editing.status === s.value} disabled={locked} on:click={() => (editing.status = s.value)}>{s.label}</button>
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
        <div class="unit-photos">
          <div class="up-head">
            <strong>Photos of this {typeLabel(editing.unit_type).toLowerCase()}</strong>
            <span>Optional. Add them if it differs from the others. The building photos are always shown too.</span>
          </div>
          <div class="up-strip">
            {#each editing.photos || [] as p, i (p.id)}
              <figure class="up-item">
                <div class="up-thumb">
                  <img src={photoUrl(p.image_path)} alt={p.caption || `${editing.label} photo ${i + 1}`} />
                  <button type="button" class="ph-rm" on:click={() => dropUnitPhoto(p)} aria-label="Remove photo {i + 1}"><X size={13} /></button>
                </div>
                <button type="button" class="ph-cap" class:empty={!p.caption} on:click={() => editUnitCaption(p)}>{#if p.caption}{p.caption}{:else}<Pencil size={11} /> Caption{/if}</button>
              </figure>
            {/each}
            {#if (editing.photos?.length || 0) < MAX_UNIT_PHOTOS}
              <button type="button" class="up-add" on:click={() => unitPhotoInput.click()} disabled={unitUploading}><Camera size={18} /><span>{unitUploading ? 'Uploading…' : 'Add'}</span></button>
            {/if}
            <input bind:this={unitPhotoInput} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden on:change={uploadUnitPhotos} />
          </div>
        </div>
        <label class="check"><input type="checkbox" bind:checked={editing.advertised} /> Show on the marketplace while vacant</label>
        {#if editing.status === 'vacant' && editing.advertised && !editing.monthly_rent}
          <p class="note">Set a monthly rent so people can find it on the marketplace.</p>
        {/if}

        <footer class="sheet-foot spread">
          <button class="pbtn danger" type="button" on:click={removeUnit} disabled={locked || ['occupied', 'notice'].includes(editing.status)} title={locked || ['occupied', 'notice'].includes(editing.status) ? 'Only a free unit can be removed' : ''}><Trash2 size={16} /> Remove</button>
          <span class="gap"></span>
          <button class="pbtn" type="button" on:click={() => (editing = null)}>Cancel</button>
          <button class="pbtn primary" type="submit" disabled={savingUnit}>{savingUnit ? 'Saving…' : 'Save'}</button>
        </footer>
      </form>
    </div>
  </div>
{/if}

{#if viewing}
  <div class="overlay viewer" on:click={() => (viewing = null)} role="presentation">
    <figure class="view-fig" on:click|stopPropagation role="presentation">
      <img src={photoUrl(viewing.image_path)} alt={viewing.caption || ''} />
      <figcaption>
        <span>{viewing.caption || ''}</span>
        <button type="button" class="view-edit" on:click={() => editCaption(viewing)}><Pencil size={13} /> {viewing.caption ? 'Edit caption' : 'Add a caption'}</button>
      </figcaption>
    </figure>
    <button class="close floating" type="button" on:click={() => (viewing = null)} aria-label="Close"><X size={20} /></button>
  </div>
{/if}

{#if terms}
  <div class="overlay" on:click={() => (terms = null)} role="presentation">
    <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="terms-title">
      <header class="sheet-head">
        <h2 id="terms-title">{terms.kind === 'accept' ? `Let ${terms.unit?.label} to ${terms.app.applicant.full_name}` : `Add a tenant to ${terms.unit?.label}`}</h2>
        <button class="close" type="button" on:click={() => (terms = null)} aria-label="Close"><X size={20} /></button>
      </header>
      <p class="muted small">{terms.kind === 'accept'
        ? 'The unit is held for them while they confirm these terms. Other applicants for this unit are told it is taken.'
        : 'For someone who already rents here, or a tenant you found yourself. They confirm the terms from their own LandLock account.'}</p>
      <form on:submit|preventDefault={saveTerms}>
        {#if terms.kind === 'add'}
          <label>Tenant's phone<input type="tel" bind:value={terms.form.phone} placeholder="e.g. 0991 234 567" required /></label>
        {/if}
        <div class="row3">
          <label>Monthly rent (MK)<input type="number" min="1" step="1000" bind:value={terms.form.monthly_rent} required /></label>
          <label>Deposit (MK)<input type="number" min="0" step="1000" bind:value={terms.form.deposit} /></label>
          <label>Starts on<input type="date" bind:value={terms.form.start_date} required /></label>
        </div>
        <div class="row3">
          <label>Rent due on day<input type="number" min="1" max="28" bind:value={terms.form.due_day} required /></label>
          <label>Days of grace<input type="number" min="0" max="31" bind:value={terms.form.grace_days} /></label>
          <label>Notice (days)<input type="number" min="0" max="180" bind:value={terms.form.notice_days} /></label>
        </div>
        <div class="row3">
          <label>Late fee (MK, optional)<input type="number" min="0" step="500" bind:value={terms.form.late_fee} /></label>
          <label>Hold for (hours)<input type="number" min="1" max="336" bind:value={terms.form.hold_hours} /></label>
        </div>
        <label>Other terms (optional)<textarea rows="3" bind:value={terms.form.terms} maxlength="2000" placeholder="e.g. No pets. Water bill shared between flats."></textarea></label>
        {#if terms.kind === 'add' && Number(terms.form.deposit) > 0}
          <label class="check"><input type="checkbox" bind:checked={terms.form.deposit_received} /> I already have the deposit</label>
        {/if}
        <p class="note small">A late fee only applies if it is written here. LandLock never evicts anyone or locks anyone out.</p>
        <footer class="sheet-foot">
          <button class="pbtn" type="button" on:click={() => (terms = null)}>Cancel</button>
          <button class="pbtn primary" type="submit" disabled={savingTerms}>{savingTerms ? 'Saving…' : terms.kind === 'accept' ? 'Accept and hold' : 'Send lease'}</button>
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

  .photos-card { margin-bottom: 1rem; padding: 0.875rem; }
  .photos-card.short { outline: 2px solid var(--color-amber); }
  .photo-warn { margin: 0 0 0.75rem; padding: 0.6rem 0.85rem; border-radius: 12px; background: var(--color-amber-soft); color: var(--color-amber-text); font-size: 0.875rem; font-weight: 600; }
  .strip { display: flex; gap: 0.6rem; overflow-x: auto; scrollbar-width: thin; }
  .fix-key :global(svg) { color: var(--color-amber-text); }
  .has-fix { display: inline-flex; margin-left: 4px; color: var(--color-amber-text); vertical-align: middle; }
  .repairs-card { scroll-margin-top: 80px; }
  .rtabs { display: flex; gap: 0.35rem; margin: 0.5rem 0 0.25rem; }
  .rtabs button { border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); border-radius: 999px; padding: 0.3rem 0.75rem; font: inherit; font-size: 0.8rem; font-weight: 600; cursor: pointer; }
  .rtabs button.on { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .rtabs em { font-style: normal; opacity: 0.75; margin-left: 2px; }
  .rrow { width: 100%; display: flex; align-items: center; gap: 0.6rem; padding: 0.6rem 0; border: none; border-bottom: 1px solid var(--border-subtle); background: none; font: inherit; color: inherit; text-align: left; cursor: pointer; }
  .rrow:last-child { border-bottom: none; }
  .rrow .who { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .rrow .who strong { color: var(--text-heading); font-size: 0.9rem; overflow-wrap: anywhere; }
  .rrow .who span { font-size: 0.78rem; color: var(--text-muted); overflow-wrap: anywhere; }
  .rrow:hover .who strong { color: var(--color-primary); }
  .ricon { width: 32px; height: 32px; border-radius: 10px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--surface-sunken); color: var(--text-muted); }
  .ricon.new { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .ricon.urgent { background: var(--color-danger-soft); color: var(--color-danger); }
  .rrow .who .rline { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 3px; }
  .rrow { align-items: flex-start; }
  .rrow .ricon { margin-top: 2px; }
  :global(.rrow .chev) { align-self: center; }
  .rstat { font-size: 0.7rem; font-weight: 700; padding: 0.2rem 0.55rem; border-radius: 999px; white-space: nowrap; background: var(--surface-sunken); color: var(--text-heading); }
  .rstat.reported { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .rstat.scheduled { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .rstat.fixed, .rstat.closed { background: var(--color-primary-soft); color: var(--color-primary); }
  :global(.rrow .chev) { color: var(--text-muted); flex-shrink: 0; }
  .has-ph { display: inline-flex; margin-left: 4px; color: var(--text-muted); vertical-align: middle; }
  .unit-photos { margin-top: 0.9rem; padding: 0.8rem; border-radius: 14px; background: var(--surface-muted); }
  .up-head { display: flex; flex-direction: column; gap: 2px; margin-bottom: 0.6rem; }
  .up-head strong { font-size: 0.875rem; color: var(--text-heading); }
  .up-head span { font-size: 0.78rem; color: var(--text-muted); }
  .up-strip { display: flex; gap: 0.5rem; overflow-x: auto; }
  .up-item { margin: 0; flex: 0 0 auto; width: 96px; display: flex; flex-direction: column; gap: 3px; }
  .up-thumb, .up-add { position: relative; width: 96px; height: 72px; border-radius: 12px; overflow: hidden; flex: 0 0 auto; }
  .up-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .up-add { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; border: 2px dashed var(--border-strong); background: var(--surface-card); color: var(--text-muted); font: inherit; font-size: 0.75rem; font-weight: 600; cursor: pointer; }
  .up-add:hover { border-color: var(--color-primary); color: var(--color-primary); }
  .ph-item { margin: 0; flex: 0 0 auto; width: 150px; display: flex; flex-direction: column; gap: 4px; }
  .ph, .ph-add { position: relative; flex: 0 0 auto; width: 150px; height: 110px; border-radius: 16px; overflow: hidden; }
  .ph-cap { border: none; background: none; padding: 0 2px; text-align: left; font: inherit; font-size: 0.8rem; line-height: 1.3; color: var(--text-body); cursor: pointer; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
  .ph-cap.empty { display: inline-flex; align-items: center; gap: 4px; color: var(--text-muted); font-weight: 600; }
  .ph-cap:hover { color: var(--color-primary); }
  .ph-head { display: flex; justify-content: flex-end; margin: -0.25rem 0 0.5rem; }
  .ph-all { display: inline-flex; align-items: center; gap: 5px; border: none; background: var(--surface-sunken); color: var(--text-heading); border-radius: 999px; padding: 0.35rem 0.8rem; font: inherit; font-size: 0.8rem; font-weight: 600; cursor: pointer; }
  .ph-all:hover { background: var(--surface-hover); }
  .view-fig { margin: 0; display: flex; flex-direction: column; align-items: center; gap: 0.75rem; max-width: min(1000px, 100%); }
  .view-fig figcaption { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; justify-content: center; color: #fff; font-size: 0.95rem; text-align: center; }
  .view-edit { display: inline-flex; align-items: center; gap: 5px; border: none; border-radius: 999px; padding: 0.35rem 0.8rem; background: rgba(255, 255, 255, 0.15); color: #fff; font: inherit; font-size: 0.8rem; font-weight: 600; cursor: pointer; }
  .ph-open { padding: 0; border: none; width: 100%; height: 100%; cursor: zoom-in; background: var(--surface-sunken); }
  .ph img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .ph-rm { position: absolute; top: 6px; right: 6px; width: 26px; height: 26px; border-radius: 50%; border: none; background: rgba(0, 0, 0, 0.6); color: #fff; display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .ph-add { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; border: 2px dashed var(--border-strong); background: var(--surface-muted); color: var(--text-muted); font: inherit; font-size: 0.8rem; font-weight: 600; cursor: pointer; }
  .ph-add:hover { border-color: var(--color-primary); color: var(--color-primary); }
  .viewer { background: rgba(0, 0, 0, 0.88); }
  .viewer img { max-width: 100%; max-height: 80vh; border-radius: 12px; }
  .close.floating { position: fixed; top: 1rem; right: 1rem; }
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
  .legend { display: flex; align-items: center; flex-wrap: wrap; gap: 0.4rem 1rem; margin: 1rem 0 0; font-size: 0.8125rem; color: var(--text-muted); }
  .legend span { display: inline-flex; align-items: center; gap: 5px; }
  .ad.leased { color: var(--color-primary); }
  .ad.wait { color: var(--color-blue-text); }
  .apps, .apps-dot { position: absolute; top: 0.5rem; right: 0.5rem; min-width: 20px; height: 20px; padding: 0 6px; border-radius: 999px; background: var(--color-danger); color: #fff; font-size: 0.7rem; font-weight: 700; font-style: normal; display: inline-flex; align-items: center; justify-content: center; }
  .apps-dot { position: static; min-width: 16px; height: 16px; padding: 0 4px; font-size: 0.65rem; }

  .side-col { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }
  .side-head { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; margin-bottom: 0.25rem; }
  .count { min-width: 24px; height: 24px; padding: 0 8px; border-radius: 999px; background: var(--color-danger); color: #fff; font-size: 0.8rem; font-weight: 700; display: inline-flex; align-items: center; justify-content: center; }
  .app { padding: 0.75rem 0; border-bottom: 1px solid var(--border-subtle); }
  .app:last-child { border-bottom: none; }
  .app-top { display: flex; align-items: center; gap: 0.75rem; }
  .app .who strong { display: inline-flex; align-items: center; gap: 4px; }
  .app :global(.ok-ic) { color: var(--color-success); }
  .msg { margin: 0.5rem 0 0; padding: 0.5rem 0.75rem; border-radius: 12px; background: var(--surface-muted); font-size: 0.8125rem; color: var(--text-body); overflow-wrap: anywhere; }
  .tag { display: inline-block; margin: 0.5rem 0 0; padding: 0.2rem 0.6rem; border-radius: 999px; background: var(--color-blue-soft); color: var(--color-blue-text); font-size: 0.75rem; font-weight: 700; }
  .app-actions, .lease-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 0.4rem; margin-top: 0.6rem; }
  .pbtn.small { padding: 0.45rem 0.9rem; font-size: 0.8125rem; }
  .pbtn.wide { width: 100%; margin-bottom: 0.25rem; }
  .pos { width: 30px; height: 30px; border-radius: 50%; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--surface-sunken); color: var(--text-heading); font-weight: 800; font-size: 0.85rem; }
  .switch { width: 44px; height: 26px; border-radius: 999px; border: none; background: var(--surface-sunken); position: relative; cursor: pointer; flex-shrink: 0; }
  .switch span { position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%; background: var(--surface-card); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25); transition: left 0.15s; }
  .switch.on { background: var(--color-primary); }
  .switch.on span { left: 21px; }

  .lease { padding: 0.9rem; border-radius: 18px; background: var(--surface-muted); margin-bottom: 0.25rem; }
  .lease-head { display: flex; align-items: center; gap: 0.75rem; }
  .lstatus { font-size: 0.75rem; font-weight: 700; padding: 0.3rem 0.7rem; border-radius: 999px; white-space: nowrap; background: var(--color-primary-soft); color: var(--color-primary); }
  .lstatus.reserved { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .lstatus.notice { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.5rem 1rem; margin: 0.75rem 0 0; }
  .facts dt { font-size: 0.75rem; color: var(--text-muted); }
  .facts dd { margin: 0; font-weight: 600; font-size: 0.875rem; color: var(--text-heading); }
  .hint { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin: 0.75rem 0 0; font-size: 0.8125rem; color: var(--text-body); }
  .notice-form label { margin-top: 0.75rem; }
  .seg-ctl.locked { opacity: 0.6; }
  .seg-ctl button:disabled { cursor: not-allowed; }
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
