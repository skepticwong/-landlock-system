<script>
  // Leads inbox: buyers who contacted you about your listings (seller side),
  // and the enquiries you sent (buyer side).
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import {
    Inbox, Send, MessageCircle, Phone, Mail, CalendarDays, Check, X, Handshake, MapPin, BadgeCheck, AlertCircle
  } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import { formatPrice, formatDate, isSignedIn } from '$lib/marketplace.js';
  import {
    LEAD_STATUSES, LEAD_COLORS, fetchLeads, fetchMyEnquiries, setLeadStatus, acceptLead, declineLead,
    confirmVisit, declineVisit, cancelVisit, formatSlot
  } from '$lib/leads.js';

  let view = $state('received');
  let leads = $state([]);
  let counts = $state({});
  let enquiries = $state([]);
  let filter = $state('open');
  let loading = $state(true);
  let error = $state(null);
  let currentUser = $state(null);
  let busy = $state(null);
  // Per-lead UI state
  let notes = $state({});
  let declining = $state({});

  const OPEN = ['new', 'contacted', 'visit_booked', 'offer'];
  let shown = $derived(
    filter === 'all' ? leads : filter === 'open' ? leads.filter((l) => OPEN.includes(l.lead_status)) : leads.filter((l) => l.lead_status === filter)
  );
  let openCount = $derived(leads.filter((l) => OPEN.includes(l.lead_status)).length);

  onMount(async () => {
    if (!isSignedIn()) { goto('/login'); return; }
    try {
      const res = await fetch('http://localhost:5000/api/user/me', {
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
      });
      if (res.ok) currentUser = await res.json();
    } catch { /* ignore */ }
    const tab = new URLSearchParams(window.location.search).get('view');
    if (tab === 'sent') view = 'sent';
    await load();
  });

  async function load() {
    loading = true;
    error = null;
    try {
      const [inbox, mine] = await Promise.all([fetchLeads(), fetchMyEnquiries()]);
      leads = inbox.leads;
      counts = inbox.counts;
      enquiries = mine;
      notes = Object.fromEntries(inbox.leads.map((l) => [l.id, l.seller_note || '']));
    } catch (err) {
      error = err.message;
    } finally {
      loading = false;
    }
  }

  async function act(id, fn, okMessage) {
    busy = id;
    try {
      await fn();
      if (okMessage) showToast('success', okMessage, 2500);
      await load();
    } catch (err) {
      showToast('error', err.message);
    } finally {
      busy = null;
    }
  }

  const changeStatus = (lead, value) =>
    act(lead.id, () => setLeadStatus(lead.id, value), `Moved to ${LEAD_STATUSES.find((s) => s.value === value)?.label}.`);
  const saveNote = (lead) => act(lead.id, () => setLeadStatus(lead.id, lead.lead_status, notes[lead.id] ?? ''), 'Note saved.');
  const accept = (lead) => act(lead.id, () => acceptLead(lead.id), 'Contact shared. You can now chat.');
  async function decline(lead) {
    if (!(await confirmDialog(`Decline ${lead.buyerName}'s enquiry? They won't get your phone number.`, {
      title: 'Decline enquiry', confirmText: 'Decline', danger: true
    }))) return;
    act(lead.id, () => declineLead(lead.id), 'Enquiry declined.');
  }
  const pickSlot = (lead, slot) =>
    act(lead.id, () => confirmVisit(lead.open_visit.id, slot), `Visit confirmed for ${formatSlot(slot)}. The buyer has been told.`);
  const askOtherTimes = (lead) =>
    act(lead.id, () => declineVisit(lead.open_visit.id, declining[lead.id] || ''), 'Asked the buyer for other times.')
      .then(() => { declining[lead.id] = undefined; });
  const cancelBooked = (lead) => act(lead.id, () => cancelVisit(lead.open_visit.id), 'Visit cancelled.');

  function canStartSale(lead) {
    const saleOpen = lead.transaction_status && !['rejected', 'cancelled', 'completed'].includes(lead.transaction_status);
    return lead.listing_type === 'sale' && lead.status === 'contact_shared' && OPEN.includes(lead.lead_status) && !saleOpen;
  }

  function txLabel(status) {
    return {
      pending_buyer: 'waiting for the buyer to confirm',
      pending_approvals: 'waiting for chief and witness',
      completed: 'completed',
      rejected: 'rejected'
    }[status] ?? status;
  }

  function telHref(phone) { return `tel:${phone}`; }
</script>

<svelte:head>
  <title>Leads · LandLock</title>
</svelte:head>

<Navbar userType="citizen" activeLink="/leads" userName={currentUser?.full_name || ''} showNotification={!!currentUser} />

<div class="leads-page">
  <div class="container">
    <header>
      <div>
        <h1>Leads</h1>
        <p class="sub">People interested in your listings, and the owners you've contacted.</p>
      </div>
      <div class="switch" role="tablist">
        <button role="tab" class:active={view === 'received'} aria-selected={view === 'received'} onclick={() => (view = 'received')}>
          <Inbox size={16} /> Received <span class="n">{openCount}</span>
        </button>
        <button role="tab" class:active={view === 'sent'} aria-selected={view === 'sent'} onclick={() => (view = 'sent')}>
          <Send size={16} /> Sent <span class="n">{enquiries.length}</span>
        </button>
      </div>
    </header>

    {#if loading}
      <p class="muted">Loading…</p>
    {:else if error}
      <div class="state">
        <AlertCircle size={28} />
        <p>{error}</p>
        <button class="btn" onclick={load}>Try again</button>
      </div>
    {:else if view === 'received'}
      <div class="chips">
        <button class="chip" class:active={filter === 'open'} onclick={() => (filter = 'open')}>Open <span>{openCount}</span></button>
        {#each LEAD_STATUSES as s (s.value)}
          <button class="chip" class:active={filter === s.value} onclick={() => (filter = s.value)} style={`--c:${LEAD_COLORS[s.value]}`}>
            {s.label} <span>{counts[s.value] ?? 0}</span>
          </button>
        {/each}
        <button class="chip" class:active={filter === 'all'} onclick={() => (filter = 'all')}>All <span>{leads.length}</span></button>
      </div>

      {#if shown.length === 0}
        <div class="state">
          <Inbox size={32} />
          <h2>{leads.length ? 'Nothing here' : 'No leads yet'}</h2>
          <p>{leads.length ? 'No leads with this status.' : 'When buyers contact you from a plot page, they show up here.'}</p>
          {#if !leads.length}<a class="btn primary" href="/transactions">See your listings</a>{/if}
        </div>
      {:else}
        <div class="list">
          {#each shown as lead (lead.id)}
            <article class="lead" class:fresh={lead.lead_status === 'new'}>
              <div class="lead-head">
                <div class="who">
                  <div class="avatar">{(lead.buyerName || '?').charAt(0).toUpperCase()}</div>
                  <div>
                    <div class="name">
                      {lead.buyerName}
                      {#if lead.buyerIdentityVerified}<span class="verified" title="ID verified"><BadgeCheck size={14} /></span>{/if}
                    </div>
                    <div class="muted">
                      about <a href={`/plots/${lead.plot_id}`}>{lead.listing_title}</a> · {formatPrice(lead.listing_price)} · {formatDate(lead.requestedAt)}
                    </div>
                  </div>
                </div>
                <label class="status-select" style={`--c:${LEAD_COLORS[lead.lead_status]}`}>
                  <span class="sr-only">Lead status</span>
                  <select value={lead.lead_status} disabled={busy === lead.id} onchange={(e) => changeStatus(lead, e.currentTarget.value)}>
                    {#each LEAD_STATUSES as s (s.value)}<option value={s.value}>{s.label}</option>{/each}
                  </select>
                </label>
              </div>

              <p class="msg">{lead.message}</p>

              <div class="contact-row">
                {#if lead.buyerPhone}<a href={telHref(lead.buyerPhone)}><Phone size={14} /> {lead.buyerPhone}</a>{/if}
                {#if lead.buyerEmail}<a href={`mailto:${lead.buyerEmail}`}><Mail size={14} /> {lead.buyerEmail}</a>{/if}
                {#if lead.wants_visit && !lead.open_visit}<span class="tag">Wants to visit</span>{/if}
              </div>

              {#if lead.open_visit}
                <div class="visit">
                  <div class="visit-title"><CalendarDays size={16} /> Site visit</div>
                  {#if lead.open_visit.status === 'confirmed'}
                    <p><strong>Booked for {formatSlot(lead.open_visit.confirmed_slot)}.</strong> Both of you get a reminder the day before.</p>
                    <button class="btn small" disabled={busy === lead.id} onclick={() => cancelBooked(lead)}>Cancel visit</button>
                  {:else}
                    <p>The buyer suggested these times. Pick one to confirm:</p>
                    <div class="slots">
                      {#each lead.open_visit.proposed_slots as slot (slot)}
                        <button class="btn slot" disabled={busy === lead.id || new Date(slot) < new Date()} onclick={() => pickSlot(lead, slot)}>
                          <Check size={14} /> {formatSlot(slot)}
                        </button>
                      {/each}
                    </div>
                    {#if lead.open_visit.buyer_note}<p class="muted">Buyer's note: {lead.open_visit.buyer_note}</p>{/if}
                    {#if declining[lead.id] !== undefined}
                      <div class="inline-form">
                        <input placeholder="Optional note, e.g. 'Weekends only'" bind:value={declining[lead.id]} maxlength="500" />
                        <button class="btn small" disabled={busy === lead.id} onclick={() => askOtherTimes(lead)}>Send</button>
                        <button class="btn small ghost" onclick={() => (declining[lead.id] = undefined)}>Cancel</button>
                      </div>
                    {:else}
                      <button class="link-btn" onclick={() => (declining[lead.id] = '')}>None of these work, ask for other times</button>
                    {/if}
                  {/if}
                </div>
              {/if}

              {#if lead.transaction_id}
                <p class="sale-line">
                  <Handshake size={14} /> Sale <a href="/transactions">TXN-{lead.transaction_id}</a> is {txLabel(lead.transaction_status)}.
                </p>
              {/if}

              <div class="actions">
                {#if lead.status === 'pending_consent'}
                  <button class="btn primary" disabled={busy === lead.id} onclick={() => accept(lead)}>
                    <Check size={16} /> Accept & share contact
                  </button>
                  <button class="btn" disabled={busy === lead.id} onclick={() => decline(lead)}><X size={16} /> Decline</button>
                {:else if lead.status === 'contact_shared'}
                  <a class="btn primary" href={`/chat/${lead.id}`}>
                    <MessageCircle size={16} /> Chat {#if lead.unread_messages}<span class="badge">{lead.unread_messages}</span>{/if}
                  </a>
                {/if}
                {#if canStartSale(lead)}
                  <button class="btn" onclick={() => goto(`/transactions/new?lead=${lead.id}`)}><Handshake size={16} /> Start sale</button>
                {/if}
              </div>

              <details class="note">
                <summary>Private note {lead.seller_note ? '·' : ''} <span class="muted">{lead.seller_note}</span></summary>
                <div class="inline-form">
                  <input placeholder="Only you see this, e.g. 'Offered MK 4.5m'" bind:value={notes[lead.id]} maxlength="1000" />
                  <button class="btn small" disabled={busy === lead.id} onclick={() => saveNote(lead)}>Save</button>
                </div>
              </details>
            </article>
          {/each}
        </div>
      {/if}
    {:else}
      {#if enquiries.length === 0}
        <div class="state">
          <Send size={32} />
          <h2>You haven't contacted anyone yet</h2>
          <p>Use the contact form on any plot page to message the owner.</p>
          <a class="btn primary" href="/marketplace">Browse the marketplace</a>
        </div>
      {:else}
        <div class="list">
          {#each enquiries as e (e.id)}
            <article class="lead">
              <div class="lead-head">
                <div class="who">
                  <div class="avatar alt"><MapPin size={18} /></div>
                  <div>
                    <div class="name"><a href={`/plots/${e.plot_id}`}>{e.listing_title}</a></div>
                    <div class="muted">{formatPrice(e.listing_price)} · owner {e.sellerName} · sent {formatDate(e.requestedAt)}</div>
                  </div>
                </div>
                <span class="pill" style={`--c:${LEAD_COLORS[e.lead_status]}`}>
                  {e.status === 'pending_consent' ? 'Waiting for owner' : e.status === 'rejected' ? 'Declined' : e.lead_label}
                </span>
              </div>
              <p class="msg">{e.message}</p>
              {#if e.open_visit}
                <p class="visit-line">
                  <CalendarDays size={14} />
                  {#if e.open_visit.status === 'confirmed'}Visit booked for {formatSlot(e.open_visit.confirmed_slot)}{:else}Visit requested, waiting for the owner{/if}
                </p>
              {/if}
              <div class="actions">
                {#if e.status === 'contact_shared'}
                  <a class="btn primary" href={`/chat/${e.id}`}>
                    <MessageCircle size={16} /> Chat {#if e.unread_messages}<span class="badge">{e.unread_messages}</span>{/if}
                  </a>
                  {#if e.sellerPhone}<a class="btn" href={telHref(e.sellerPhone)}><Phone size={16} /> {e.sellerPhone}</a>{/if}
                {/if}
                <a class="btn" href={`/plots/${e.plot_id}`}>View plot</a>
              </div>
            </article>
          {/each}
        </div>
      {/if}
    {/if}
  </div>
</div>

<style>
  .leads-page { min-height: 100vh; background: var(--surface-canvas); padding: 2rem 0 4rem; color: #0f172a; font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
  .leads-page :global(*) { box-sizing: border-box; }
  .container { max-width: 960px; margin: 0 auto; padding: 0 1.5rem; }
  header { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.25rem; }
  header h1 { font-size: 2rem; font-weight: 800; }
  .sub { color: #64748b; margin-top: 0.25rem; }
  .muted { color: #64748b; font-size: 0.875rem; }
  .muted a, .name a { color: inherit; font-weight: 600; }
  .switch { display: inline-flex; background: #e2e8f0; border-radius: 12px; padding: 4px; }
  .switch button { display: inline-flex; align-items: center; gap: 6px; border: none; background: none; padding: 0.5rem 0.875rem; border-radius: var(--radius-pill); font-weight: 600; color: #475569; cursor: pointer; font: inherit; }
  .switch button.active { background: #fff; color: #0f172a; box-shadow: 0 1px 2px rgba(0,0,0,0.08); }
  .n { background: #f1f5f9; border-radius: 10px; padding: 0 7px; font-size: 0.75rem; }
  .chips { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 1rem; }
  .chip { --c: #0f172a; border: 1px solid #e2e8f0; background: #fff; border-radius: 20px; padding: 0.375rem 0.75rem; font: inherit; font-size: 0.875rem; font-weight: 600; color: #334155; cursor: pointer; display: inline-flex; gap: 6px; align-items: center; }
  .chip span { color: #94a3b8; font-weight: 700; }
  .chip.active { border-color: var(--c); color: var(--c); box-shadow: 0 0 0 1px var(--c); }
  .btn { display: inline-flex; align-items: center; gap: 6px; padding: 0.5rem 0.875rem; border-radius: var(--radius-pill); border: 1px solid #e2e8f0; background: #fff; color: #0f172a; font-weight: 600; font-size: 0.875rem; cursor: pointer; text-decoration: none; font-family: inherit; }
  .btn:disabled { opacity: 0.55; cursor: default; }
  .btn.primary { background: #007A3D; border-color: #007A3D; color: #fff; }
  .btn.small { padding: 0.375rem 0.625rem; font-size: 0.8125rem; }
  .btn.ghost { border-color: transparent; background: transparent; }
  .badge { background: #dc2626; color: #fff; border-radius: 10px; font-size: 0.6875rem; padding: 0 6px; }
  .state { background: #fff; border: none; border-radius: var(--radius-card); padding: 3rem 1.5rem; display: flex; flex-direction: column; align-items: center; gap: 0.75rem; text-align: center; color: #475569;
    box-shadow: var(--shadow-card);
  }
  .state h2 { color: #0f172a; font-size: 1.25rem; }
  .list { display: flex; flex-direction: column; gap: 0.875rem; }
  .lead { background: #fff; border: none; border-radius: var(--radius-card); padding: 1rem 1.125rem; display: flex; flex-direction: column; gap: 0.75rem;
    box-shadow: var(--shadow-card);
  }
  .lead.fresh { border-left: 4px solid #f97316; }
  .lead-head { display: flex; justify-content: space-between; gap: 0.75rem; align-items: flex-start; flex-wrap: wrap; }
  .who { display: flex; gap: 0.75rem; align-items: center; min-width: 0; }
  .avatar { width: 42px; height: 42px; border-radius: 50%; background: #007A3D; color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 700; flex-shrink: 0; }
  .avatar.alt { background: #ecfdf5; color: #007A3D; }
  .name { font-weight: 700; display: flex; align-items: center; gap: 4px; }
  .verified { color: #007A3D; display: inline-flex; }
  .status-select select { border: 1px solid var(--c); color: var(--c); background: #fff; border-radius: 20px; padding: 0.375rem 0.75rem; font: inherit; font-size: 0.8125rem; font-weight: 700; cursor: pointer; }
  .status-select { --c: #0f172a; }
  .pill { --c: #0f172a; border: 1px solid var(--c); color: var(--c); border-radius: 20px; padding: 0.25rem 0.75rem; font-size: 0.8125rem; font-weight: 700; white-space: nowrap; }
  .msg { color: #334155; background: #f8fafc; border-radius: 10px; padding: 0.625rem 0.75rem; white-space: pre-wrap; }
  .contact-row { display: flex; flex-wrap: wrap; gap: 0.5rem 1rem; font-size: 0.875rem; align-items: center; }
  .contact-row a { display: inline-flex; align-items: center; gap: 4px; color: #0f172a; text-decoration: none; font-weight: 600; }
  .tag { background: #f5f3ff; color: #6d28d9; font-size: 0.75rem; font-weight: 700; padding: 2px 8px; border-radius: 8px; }
  .visit { background: #faf5ff; border: 1px solid #e9d5ff; border-radius: 12px; padding: 0.75rem; display: flex; flex-direction: column; gap: 0.5rem; font-size: 0.9375rem; }
  .visit-title { display: flex; align-items: center; gap: 6px; font-weight: 700; color: #6d28d9; }
  .slots { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .btn.slot { border-color: #c4b5fd; }
  .visit > .btn { align-self: flex-start; }
  .link-btn { align-self: flex-start; border: none; background: none; color: #6d28d9; font-weight: 600; font-size: 0.8125rem; cursor: pointer; padding: 0; font-family: inherit; text-decoration: underline; }
  .inline-form { display: flex; gap: 0.5rem; flex-wrap: wrap; align-items: center; }
  .inline-form input { flex: 1; min-width: 180px; border: 1px solid #e2e8f0; border-radius: 10px; padding: 0.45rem 0.625rem; font: inherit; font-size: 0.875rem; }
  .sale-line, .visit-line { display: flex; align-items: center; gap: 6px; font-size: 0.875rem; color: #1d4ed8; }
  .sale-line a { color: inherit; font-weight: 700; }
  .visit-line { color: #6d28d9; }
  .actions { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .note summary { cursor: pointer; font-size: 0.8125rem; font-weight: 600; color: #475569; }
  .note .inline-form { margin-top: 0.5rem; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  @media (max-width: 600px) {
    .container { padding: 0 1rem; }
    header h1 { font-size: 1.5rem; }
    .switch { width: 100%; }
    .switch button { flex: 1; justify-content: center; }
  }
</style>
