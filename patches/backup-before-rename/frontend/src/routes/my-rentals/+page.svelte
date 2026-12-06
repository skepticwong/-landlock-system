<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { page } from '$app/stores';
  import { KeyRound, MapPin, Clock, Phone, Inbox, ListOrdered, X, Check, Search, Gift, Wrench, Camera, Siren, ChevronRight } from 'lucide-svelte';
  import RepairSheet from '$lib/components/RepairSheet.svelte';
  import { repairOptions, myRepairs, reportRepair, CLOSED_HOW, when, visitText } from '$lib/repairs.js';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import {
    myRentals, leaseAction, withdrawApplication, waitlistAction, money, typeLabel, LEASE_STATUS,
    shortDate, timeLeft, today, ordinal
  } from '$lib/rentals.js';

  const API = 'http://localhost:5000';
  let currentUser: any = null;
  let data: any = { leases: [], applications: [], waitlist: [] };
  let loading = true;
  let busy = false;

  // Sheets
  let reviewing: any = null;   // lease being confirmed
  let agreed = false;
  let noticeFor: any = null;   // lease getting notice
  let noticeDate = '';
  let noticeReason = '';

  $: live = data.leases.filter((l: any) => ['reserved', 'active', 'notice'].includes(l.status));
  $: past = data.leases.filter((l: any) => !['reserved', 'active', 'notice'].includes(l.status));
  $: offers = data.waitlist.filter((w: any) => w.status === 'offered');
  $: waiting = data.waitlist.filter((w: any) => w.status === 'waiting');
  $: openApps = data.applications.filter((a: any) => a.status === 'pending');
  $: closedApps = data.applications.filter((a: any) => a.status !== 'pending').slice(0, 5);
  $: empty = !data.leases.length && !data.applications.length && !data.waitlist.length && !repairs.length;

  // Repairs
  let repairs: any[] = [];
  let opts: any = { categories: [], urgency: [], max_photos: 8 };
  let reportFor: any = null;   // lease the tenant is reporting a problem on
  let form = blankReport();
  let files: File[] = [];
  let previews: string[] = [];
  let fileInput: HTMLInputElement;
  let openRepair: number | null = null;
  let showClosed = false;
  let repairsEl: HTMLElement;
  $: openRepairs = repairs.filter((x: any) => x.status !== 'closed');
  $: closedRepairs = repairs.filter((x: any) => x.status === 'closed');
  $: canReport = live.filter((l: any) => ['active', 'notice'].includes(l.status));
  const STATUS_CLASS: Record<string, string> = { reported: 'pending', seen: 'pending', scheduled: 'pending', fixed: 'turn', closed: 'active' };

  function blankReport() {
    return { category: '', urgency: 'soon', title: '', description: '', may_enter: false };
  }
  function startReport(l: any) {
    reportFor = l;
    form = blankReport();
    files = [];
    previews.forEach((u) => URL.revokeObjectURL(u));
    previews = [];
  }
  function pickFiles(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const chosen = [...(input.files || [])].slice(0, opts.max_photos - files.length);
    input.value = '';
    files = [...files, ...chosen];
    previews = [...previews, ...chosen.map((f) => URL.createObjectURL(f))];
  }
  function dropFile(i: number) {
    URL.revokeObjectURL(previews[i]);
    files = files.filter((_, j) => j !== i);
    previews = previews.filter((_, j) => j !== i);
  }
  async function sendReport() {
    busy = true;
    try {
      const made = await reportRepair(reportFor.id, form, files);
      showToast('success', made.urgency === 'emergency' ? 'Sent. Your landlord gets an SMS straight away.' : 'Sent to your landlord');
      reportFor = null;
      await loadRepairs();
      openRepair = made.id;
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      busy = false;
    }
  }
  async function loadRepairs() {
    try { repairs = await myRepairs(); } catch { repairs = []; }
  }

  const appStatus: Record<string, string> = { pending: 'Waiting for the landlord', accepted: 'Accepted', declined: 'Declined', withdrawn: 'Withdrawn' };

  async function load() {
    try {
      data = await myRentals();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      loading = false;
    }
  }

  async function run(fn: () => Promise<any>, done: string) {
    busy = true;
    try {
      await fn();
      showToast('success', done);
      reviewing = null;
      noticeFor = null;
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      busy = false;
    }
  }

  async function ask(question: string, title: string, confirmText: string) {
    return confirmDialog(question, { title, confirmText, danger: true });
  }

  function openNotice(l: any) {
    noticeFor = l;
    noticeDate = new Date(Date.now() + 30 * 864e5).toISOString().slice(0, 10);
    noticeReason = '';
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape') { reviewing = null; noticeFor = null; reportFor = null; }
  }

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    const r = await fetch(`${API}/api/user/me`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } }).catch(() => null);
    if (!r || !r.ok) return goto('/login');
    currentUser = await r.json();
    repairOptions().then((o) => (opts = o)).catch(() => {});
    await Promise.all([load(), loadRepairs()]);
    const params = $page.url.searchParams;
    const rid = Number(params.get('r'));
    if (rid) openRepair = rid;
    if (params.get('tab') === 'repairs' && repairsEl) repairsEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
</script>

<svelte:head><title>My rentals - LandLock</title></svelte:head>
<svelte:window on:keydown={onKey} />

<Navbar userType="citizen" activeLink="/my-rentals" userName={currentUser?.full_name || ''} />

<div class="page">
  <div class="wrap">
    <header class="head">
      <h1>My rentals</h1>
      <p>Places you rent, repairs, your applications, and waiting lists you are on.</p>
    </header>

    {#if loading}
      <div class="grid">{#each Array(2) as _}<div class="card"><Skeleton width="50%" height="1.2rem" /><Skeleton height="80px" radius="14px" style="margin-top: 1rem;" /></div>{/each}</div>
    {:else if empty}
      <section class="card empty-big">
        <span class="empty-icon"><KeyRound size={28} /></span>
        <h3>Nothing here yet</h3>
        <p>Find a flat, room, shop or stall to rent and apply from its page.</p>
        <a class="pbtn primary" href="/marketplace?listing_type=rent"><Search size={16} /> Find a place to rent</a>
      </section>
    {:else}
      {#each offers as o (o.id)}
        <section class="card offer">
          <span class="big-icon"><Gift size={24} /></span>
          <div class="grow">
            <strong>{o.offered_unit?.label} in {o.building_label} is yours to take</strong>
            <span>You reached the top of the waiting list. {o.offered_unit?.monthly_rent ? `${money(o.offered_unit.monthly_rent)} a month. ` : ''}Answer within {timeLeft(o.offer_expires_at)}.</span>
          </div>
          <div class="btns">
            <button class="pbtn" type="button" disabled={busy} on:click={async () => (await ask('The unit will go to the next person in line.', 'Pass on this unit?', 'Pass')) && run(() => waitlistAction(o.id, 'decline'), 'Passed. It goes to the next person.')}>Pass</button>
            <button class="pbtn primary" type="button" disabled={busy} on:click={() => run(() => waitlistAction(o.id, 'accept'), 'Accepted. The landlord will now send the lease terms.')}><Check size={16} /> Take it</button>
          </div>
        </section>
      {/each}

      {#if live.length}
        <h2 class="sec"><KeyRound size={18} /> Your homes and shops</h2>
        <div class="grid">
          {#each live as l (l.id)}
            <article class="card lease">
              <div class="top">
                <div class="grow">
                  <strong>{l.unit_label} · {l.building_label}</strong>
                  <span class="meta"><MapPin size={13} /> {l.location}</span>
                </div>
                <span class="lstatus {l.status}">{LEASE_STATUS[l.status]}</span>
              </div>
              <dl class="facts">
                <div><dt>Rent</dt><dd>{money(l.monthly_rent)} / month</dd></div>
                <div><dt>Due</dt><dd>On the {ordinal(l.due_day)}, {l.grace_days} days' grace</dd></div>
                <div><dt>Deposit</dt><dd>{l.deposit ? money(l.deposit) : 'None'}{#if l.deposit}{l.deposit_received_at ? ' · paid' : ' · not yet recorded'}{/if}</dd></div>
                <div><dt>{l.status === 'notice' ? 'Ends' : 'Starts'}</dt><dd>{shortDate(l.status === 'notice' ? l.end_date : l.start_date)}</dd></div>
              </dl>

              {#if l.status === 'reserved'}
                <p class="hint wait"><Clock size={14} />
                  {#if !l.tenant_confirmed_at}Held for you for {timeLeft(l.hold_until)}. Read and confirm the terms to keep it.
                  {:else if l.deposit && !l.deposit_received_at}You confirmed. Pay the {money(l.deposit)} deposit to the landlord; it becomes active once they record it.
                  {/if}
                </p>
              {:else if l.status === 'notice'}
                <p class="hint">{l.notice_given_by === 'tenant' ? 'You' : 'The landlord'} gave notice. The lease ends on {shortDate(l.end_date)}.</p>
              {/if}

              {#if l.contacts?.length}
                <div class="contacts">
                  {#each l.contacts as c}
                    <a class="contact" href={`tel:${c.phone}`}><Phone size={14} /> <span>{c.role}: <b>{c.full_name}</b> {c.phone}</span></a>
                  {/each}
                </div>
              {/if}

              <div class="actions">
                {#if l.can.cancel}<button class="pbtn small" type="button" disabled={busy} on:click={async () => (await ask('The landlord will be told and the unit goes back on the market.', 'Turn this place down?', 'Turn down')) && run(() => leaseAction(l.id, 'cancel'), 'Reservation cancelled')}>Turn down</button>{/if}
                {#if l.can.give_notice}<button class="pbtn small" type="button" on:click={() => openNotice(l)}>Give notice</button>{/if}
                {#if l.can.withdraw_notice}<button class="pbtn small" type="button" disabled={busy} on:click={() => run(() => leaseAction(l.id, 'withdraw-notice'), 'Notice withdrawn')}>Withdraw notice</button>{/if}
                {#if l.can.confirm}<button class="pbtn small primary" type="button" on:click={() => { reviewing = l; agreed = false; }}>Read and confirm</button>{/if}
                {#if ['active', 'notice'].includes(l.status)}<button class="pbtn small primary" type="button" on:click={() => startReport(l)}><Wrench size={15} /> Report a problem</button>{/if}
              </div>
            </article>
          {/each}
        </div>
      {/if}

      {#if canReport.length || repairs.length}
        <div class="sec-row" bind:this={repairsEl}>
          <h2 class="sec"><Wrench size={18} /> Repairs</h2>
          {#if canReport.length === 1}<button class="pbtn small" type="button" on:click={() => startReport(canReport[0])}><Wrench size={15} /> Report a problem</button>{/if}
        </div>
        <section class="card list">
          {#each openRepairs as x (x.id)}
            <button class="row rrow" type="button" on:click={() => (openRepair = x.id)}>
              <span class="ricon" class:urgent={x.urgency === 'emergency'}>{#if x.urgency === 'emergency'}<Siren size={17} />{:else}<Wrench size={17} />{/if}</span>
              <span class="grow">
                <strong>{x.title}</strong>
                <span class="meta">{x.category_label} · {x.unit_label}</span>
                <span class="rline"><b class="astatus {STATUS_CLASS[x.status]}">{x.my_turn ? 'Is it fixed?' : x.status_label}</b><span class="meta">{x.status === 'scheduled' && x.visit_at ? `Visit ${visitText(x.visit_at)}` : `Reported ${when(x.created_at)}`}</span></span>
              </span>
              <ChevronRight size={18} class="chev" />
            </button>
          {:else}
            <p class="muted pad-y">Something broken? Report it here and your landlord is told straight away. You can follow it until it is fixed.</p>
          {/each}
          {#if closedRepairs.length}
            <button class="more" type="button" on:click={() => (showClosed = !showClosed)}>{showClosed ? 'Hide' : 'Show'} {closedRepairs.length} finished</button>
            {#if showClosed}
              {#each closedRepairs as x (x.id)}
                <button class="row rrow" type="button" on:click={() => (openRepair = x.id)}>
                  <span class="ricon done"><Check size={17} /></span>
                  <span class="grow"><strong>{x.title}</strong><span class="meta">{x.unit_label} · {CLOSED_HOW[x.closed_how] || 'Closed'} {when(x.closed_at)}</span></span>
                  <ChevronRight size={18} class="chev" />
                </button>
              {/each}
            {/if}
          {/if}
        </section>
      {/if}

      {#if openApps.length || closedApps.length}
        <h2 class="sec"><Inbox size={18} /> Applications</h2>
        <section class="card list">
          {#each [...openApps, ...closedApps] as a (a.id)}
            <div class="row">
              <div class="grow">
                <strong>{a.unit_label} · {a.building_label}</strong>
                <span class="meta">{typeLabel(a.unit_type)}{a.unit_rent ? ` · ${money(a.unit_rent)} / month` : ''} · applied {shortDate(a.created_at)}</span>
                {#if a.decision_note}<span class="meta">"{a.decision_note}"</span>{/if}
              </div>
              <span class="astatus {a.status}">{appStatus[a.status] || a.status}</span>
              {#if a.status === 'pending'}
                <button class="icon-btn" type="button" aria-label="Withdraw application" title="Withdraw" disabled={busy} on:click={async () => (await ask(`Withdraw your application for ${a.unit_label}?`, 'Withdraw application', 'Withdraw')) && run(() => withdrawApplication(a.id), 'Application withdrawn')}><X size={16} /></button>
              {/if}
            </div>
          {/each}
        </section>
      {/if}

      {#if waiting.length}
        <h2 class="sec"><ListOrdered size={18} /> Waiting lists</h2>
        <section class="card list">
          {#each waiting as w (w.id)}
            <div class="row">
              <span class="pos">{w.position}</span>
              <div class="grow">
                <strong>{w.building_label}</strong>
                <span class="meta">{w.unit_type ? typeLabel(w.unit_type) : 'Any unit'} · {w.position === 1 ? 'You are next' : `${w.position - 1} ahead of you`}</span>
              </div>
              <button class="pbtn small" type="button" disabled={busy} on:click={async () => (await ask(`You lose your place in the line for ${w.building_label}.`, 'Leave the waiting list?', 'Leave')) && run(() => waitlistAction(w.id, 'leave'), 'You left the waiting list')}>Leave</button>
            </div>
          {/each}
        </section>
      {/if}

      {#if past.length}
        <h2 class="sec">Past</h2>
        <section class="card list">
          {#each past as l (l.id)}
            <div class="row">
              <div class="grow"><strong>{l.unit_label} · {l.building_label}</strong><span class="meta">{shortDate(l.start_date)}{l.end_date ? ` to ${shortDate(l.end_date)}` : ''}</span></div>
              <span class="astatus {l.status}">{LEASE_STATUS[l.status]}</span>
            </div>
          {/each}
        </section>
      {/if}
    {/if}
  </div>
</div>

{#if reviewing}
  <div class="overlay" on:click={() => (reviewing = null)} role="presentation">
    <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="review-title">
      <header class="sheet-head">
        <h2 id="review-title">Lease for {reviewing.unit_label}</h2>
        <button class="close" type="button" on:click={() => (reviewing = null)} aria-label="Close"><X size={20} /></button>
      </header>
      <p class="muted">{reviewing.building_label} · {reviewing.location}</p>
      <dl class="terms">
        <div><dt>Monthly rent</dt><dd>{money(reviewing.monthly_rent)}</dd></div>
        <div><dt>Rent is due</dt><dd>On the {ordinal(reviewing.due_day)} of each month, with {reviewing.grace_days} days' grace</dd></div>
        <div><dt>Deposit</dt><dd>{reviewing.deposit ? money(reviewing.deposit) : 'None'}</dd></div>
        <div><dt>Starts</dt><dd>{shortDate(reviewing.start_date)}</dd></div>
        <div><dt>Notice</dt><dd>{reviewing.notice_days} days from the landlord. You can give notice any time.</dd></div>
        <div><dt>Late fee</dt><dd>{reviewing.late_fee ? money(reviewing.late_fee) : 'None'}</dd></div>
      </dl>
      {#if reviewing.terms}<div class="extra"><b>Other terms</b><p>{reviewing.terms}</p></div>{/if}
      <label class="check"><input type="checkbox" bind:checked={agreed} /> I have read these terms and agree to them</label>
      <footer class="sheet-foot">
        <button class="pbtn" type="button" on:click={() => (reviewing = null)}>Not now</button>
        <button class="pbtn primary" type="button" disabled={!agreed || busy} on:click={() => run(() => leaseAction(reviewing.id, 'confirm'), 'Lease confirmed')}><Check size={16} /> Confirm lease</button>
      </footer>
    </div>
  </div>
{/if}

{#if openRepair}
  <RepairSheet repairId={openRepair} on:close={() => (openRepair = null)} on:changed={loadRepairs} />
{/if}

{#if reportFor}
  <div class="overlay" on:click={() => (reportFor = null)} role="presentation">
    <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="report-title">
      <header class="sheet-head">
        <h2 id="report-title">Report a problem</h2>
        <button class="close" type="button" on:click={() => (reportFor = null)} aria-label="Close"><X size={20} /></button>
      </header>
      <p class="muted">{reportFor.unit_label} · {reportFor.building_label}</p>
      <form on:submit|preventDefault={sendReport}>
        <span class="lbl">What is it about?</span>
        <div class="choices">
          {#each opts.categories as c}
            <button type="button" class="choice" class:on={form.category === c.value} on:click={() => (form.category = c.value)}>{c.label}</button>
          {/each}
        </div>
        <span class="lbl">How urgent?</span>
        <div class="urg">
          {#each opts.urgency as u}
            <button type="button" class="ucard {u.value}" class:on={form.urgency === u.value} on:click={() => (form.urgency = u.value)}><b>{u.label}</b><span>{u.help || ''}</span></button>
          {/each}
        </div>
        <label>In a few words<input type="text" maxlength="120" bind:value={form.title} placeholder="e.g. Kitchen tap is leaking" required /></label>
        <label>More detail (optional)<textarea rows="3" maxlength="2000" bind:value={form.description} placeholder="Where exactly, since when, anything you tried"></textarea></label>
        <span class="lbl">Photos (optional)</span>
        <div class="pics">
          {#each previews as src, i}
            <span class="pic"><img {src} alt="Photo {i + 1}" /><button type="button" aria-label="Remove photo {i + 1}" on:click={() => dropFile(i)}><X size={12} /></button></span>
          {/each}
          {#if files.length < opts.max_photos}
            <button type="button" class="pic add" on:click={() => fileInput.click()}><Camera size={18} /><span>Add</span></button>
          {/if}
          <input bind:this={fileInput} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden on:change={pickFiles} />
        </div>
        <label class="check"><input type="checkbox" bind:checked={form.may_enter} /> They can come in if I'm not home</label>
        {#if form.urgency === 'emergency'}<p class="hint wait"><Siren size={14} /> Your landlord gets an SMS straight away.</p>{/if}
        <footer class="sheet-foot">
          <button class="pbtn" type="button" on:click={() => (reportFor = null)}>Cancel</button>
          <button class="pbtn primary" type="submit" disabled={busy || !form.category || !form.title.trim()}><Wrench size={16} /> Send to landlord</button>
        </footer>
      </form>
    </div>
  </div>
{/if}

{#if noticeFor}
  <div class="overlay" on:click={() => (noticeFor = null)} role="presentation">
    <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="notice-title">
      <header class="sheet-head">
        <h2 id="notice-title">Give notice on {noticeFor.unit_label}</h2>
        <button class="close" type="button" on:click={() => (noticeFor = null)} aria-label="Close"><X size={20} /></button>
      </header>
      <form on:submit|preventDefault={() => run(() => leaseAction(noticeFor.id, 'notice', { end_date: noticeDate, reason: noticeReason }), 'Notice given. The landlord has been told.')}>
        <label>Last day<input type="date" bind:value={noticeDate} min={today()} required /></label>
        <label>Reason (optional)<textarea rows="2" bind:value={noticeReason} maxlength="500"></textarea></label>
        <p class="muted small">You can withdraw your notice later if you change your mind.</p>
        <footer class="sheet-foot">
          <button class="pbtn" type="button" on:click={() => (noticeFor = null)}>Cancel</button>
          <button class="pbtn primary" type="submit" disabled={busy}>Give notice</button>
        </footer>
      </form>
    </div>
  </div>
{/if}

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 1100px; margin: 0 auto; padding: 1.5rem 1.5rem 4rem; }
  .head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .head p { margin: 0.25rem 0 1.25rem; color: var(--text-muted); }
  .sec { display: flex; align-items: center; gap: 0.5rem; margin: 1.5rem 0 0.75rem; font-size: 1.0625rem; color: var(--text-heading); }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; min-width: 0; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(420px, 100%), 1fr)); gap: 1rem; }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .grow strong { color: var(--text-heading); overflow-wrap: anywhere; }
  .meta { display: flex; align-items: center; gap: 4px; font-size: 0.8125rem; color: var(--text-muted); overflow-wrap: anywhere; }

  .offer { display: flex; align-items: center; gap: 1rem; flex-wrap: wrap; margin-bottom: 1rem; background: var(--color-success-soft); }
  .offer .grow span { color: var(--color-success-text); font-size: 0.9rem; }
  .big-icon { width: 48px; height: 48px; border-radius: 16px; display: flex; align-items: center; justify-content: center; background: var(--color-primary); color: var(--text-on-primary); flex-shrink: 0; }
  .btns { display: flex; gap: 0.5rem; }

  .lease .top { display: flex; align-items: flex-start; gap: 0.75rem; }
  .lstatus, .astatus { font-size: 0.75rem; font-weight: 700; padding: 0.3rem 0.7rem; border-radius: 999px; white-space: nowrap; background: var(--surface-sunken); color: var(--text-heading); }
  .lstatus.active, .astatus.accepted, .astatus.active { background: var(--color-primary-soft); color: var(--color-primary); }
  .lstatus.reserved, .astatus.pending { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .lstatus.notice { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .astatus.declined { background: var(--color-danger-soft); color: var(--color-danger); }
  .facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.6rem 1rem; margin: 1rem 0 0; }
  .facts dt, .terms dt { font-size: 0.75rem; color: var(--text-muted); }
  .facts dd, .terms dd { margin: 0; font-weight: 600; font-size: 0.9rem; color: var(--text-heading); }
  .hint { display: flex; align-items: center; gap: 6px; margin: 0.9rem 0 0; padding: 0.6rem 0.8rem; border-radius: 12px; background: var(--surface-muted); font-size: 0.85rem; color: var(--text-body); }
  .hint.wait { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .contacts { display: flex; flex-direction: column; gap: 0.35rem; margin-top: 0.9rem; }
  .contact { display: flex; align-items: center; gap: 6px; font-size: 0.85rem; color: var(--text-body); text-decoration: none; }
  .contact b { color: var(--text-heading); }
  .actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 0.5rem; margin-top: 1rem; }
  .actions:empty { display: none; }

  .list { padding: 0.5rem 1.25rem; }
  .row { display: flex; align-items: center; gap: 0.75rem; padding: 0.75rem 0; border-bottom: 1px solid var(--border-subtle); }
  .row:last-child { border-bottom: none; }
  .pos { width: 34px; height: 34px; border-radius: 50%; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); font-weight: 800; }
  .icon-btn { width: 34px; height: 34px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; flex-shrink: 0; }

  .empty-big { text-align: center; padding: 3rem 1rem; display: flex; flex-direction: column; align-items: center; gap: 0.5rem; }
  .empty-icon { width: 60px; height: 60px; border-radius: 20px; background: var(--color-primary-soft); color: var(--color-primary); display: flex; align-items: center; justify-content: center; }
  .empty-big h3 { margin: 0; color: var(--text-heading); }
  .empty-big p { margin: 0 0 0.75rem; color: var(--text-muted); }

  .pbtn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.65rem 1.2rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; text-decoration: none; background: var(--surface-sunken); color: var(--text-heading); white-space: nowrap; }
  .pbtn:hover { background: var(--surface-hover); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .pbtn.primary:hover { background: var(--color-primary-hover); }
  .pbtn.small { padding: 0.5rem 0.95rem; font-size: 0.85rem; }
  .pbtn:disabled { opacity: 0.5; cursor: not-allowed; }
  .muted { color: var(--text-muted); margin: 0; }
  .small { font-size: 0.8125rem; }

  .overlay { position: fixed; inset: 0; z-index: 3000; background: rgba(8, 20, 14, 0.55); display: flex; align-items: center; justify-content: center; padding: 1rem; }
  .sheet { width: min(520px, 100%); max-height: 92vh; overflow-y: auto; background: var(--surface-card); color: var(--text-primary); border-radius: 24px; padding: 1.25rem; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.35); }
  .sheet-head { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; margin-bottom: 0.25rem; }
  .sheet-head h2 { margin: 0; font-size: 1.125rem; color: var(--text-heading); }
  .close { width: 38px; height: 38px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; flex-shrink: 0; }
  .sheet-foot { display: flex; justify-content: flex-end; gap: 0.5rem; margin-top: 1.25rem; flex-wrap: wrap; }
  .terms { display: flex; flex-direction: column; gap: 0.6rem; margin: 1rem 0 0; padding: 0.9rem 1rem; border-radius: 16px; background: var(--surface-muted); }
  .extra { margin-top: 0.75rem; font-size: 0.875rem; color: var(--text-body); }
  .extra p { margin: 0.25rem 0 0; white-space: pre-line; }
  label { display: flex; flex-direction: column; gap: 0.35rem; margin-top: 0.875rem; font-weight: 600; font-size: 0.875rem; color: var(--text-heading); }
  .check { flex-direction: row; align-items: center; gap: 0.5rem; font-weight: 500; margin-top: 1rem; }
  .check input { width: 18px; height: 18px; accent-color: var(--color-primary); }
  input:not([type='checkbox']), textarea { border: 1px solid var(--border); border-radius: 14px; padding: 0.6rem 0.8rem; background: var(--surface-card); color: var(--text-heading); font: inherit; font-weight: 400; }

  .sec-row { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; flex-wrap: wrap; scroll-margin-top: 80px; }
  .sec-row .sec { margin-bottom: 0.75rem; }
  .rrow { width: 100%; border: none; border-bottom: 1px solid var(--border-subtle); background: none; font: inherit; text-align: left; cursor: pointer; color: inherit; }
  .rline { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
  .rline .astatus { padding: 0.2rem 0.6rem; font-size: 0.72rem; }
  .rrow:hover strong { color: var(--color-primary); }
  .ricon { width: 36px; height: 36px; border-radius: 12px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); }
  .ricon.urgent { background: var(--color-danger-soft); color: var(--color-danger); }
  .ricon.done { background: var(--surface-sunken); color: var(--text-muted); }
  .astatus.turn { background: var(--color-amber-soft); color: var(--color-amber-text); }
  :global(.rrow .chev) { color: var(--text-muted); flex-shrink: 0; }
  .more { width: 100%; padding: 0.7rem 0; border: none; background: none; font: inherit; font-weight: 700; font-size: 0.85rem; color: var(--color-primary); cursor: pointer; }
  .pad-y { padding: 0.75rem 0; font-size: 0.9rem; }
  .lbl { display: block; margin-top: 0.875rem; font-weight: 600; font-size: 0.875rem; color: var(--text-heading); }
  .choices { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-top: 0.4rem; }
  .choice { padding: 0.45rem 0.85rem; border-radius: 999px; border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); font: inherit; font-size: 0.85rem; font-weight: 600; cursor: pointer; }
  .choice.on { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .urg { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.4rem; margin-top: 0.4rem; }
  .ucard { display: flex; flex-direction: column; gap: 2px; padding: 0.6rem; border-radius: 14px; border: 1.5px solid var(--border); background: var(--surface-card); color: var(--text-heading); font: inherit; text-align: left; cursor: pointer; min-width: 0; }
  .ucard b { font-size: 0.87rem; }
  .ucard span { font-size: 0.72rem; color: var(--text-muted); overflow-wrap: anywhere; }
  .ucard.on { border-color: var(--color-primary); background: var(--color-primary-soft); }
  .ucard.emergency.on { border-color: var(--color-danger); background: var(--color-danger-soft); }
  .ucard.emergency.on b { color: var(--color-danger); }
  .pics { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 0.4rem; }
  .pic { position: relative; width: 68px; height: 68px; border-radius: 12px; overflow: hidden; background: var(--surface-sunken); }
  .pic img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .pic button { position: absolute; top: 4px; right: 4px; width: 22px; height: 22px; border-radius: 50%; border: none; background: rgba(0, 0, 0, 0.6); color: #fff; display: flex; align-items: center; justify-content: center; cursor: pointer; padding: 0; }
  .pic.add { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; border: 1.5px dashed var(--border-strong); background: transparent; color: var(--text-muted); font: inherit; font-size: 0.72rem; font-weight: 600; cursor: pointer; }

  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 6rem; }
    .head h1 { font-size: 1.5rem; }
    .btns { width: 100%; }
    .btns .pbtn { flex: 1; }
    .overlay { align-items: flex-end; padding: 0; }
    .sheet { border-radius: 24px 24px 0 0; padding-bottom: 1.5rem; }
  }
</style>
