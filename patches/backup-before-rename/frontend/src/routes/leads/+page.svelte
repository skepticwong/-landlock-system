<script>
  // Leads as a chat inbox: every enquiry is a conversation. Selling = buyers
  // who contacted you about your listings, Buying = owners you contacted.
  // Pending enquiries show the buyer's first message with Accept / Decline;
  // once the owner accepts, the thread becomes a normal two-way chat.
  import { onMount, onDestroy, tick } from 'svelte';
  import { goto, replaceState } from '$app/navigation';
  import {
    Search, Send, Phone, CalendarDays, Check, X, Handshake, MapPin, AlertCircle,
    ArrowLeft, MessageCircle, StickyNote, Clock
  } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import { workspace } from '$lib/workspace.js';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import VerifiedBadge from '$lib/components/VerifiedBadge.svelte';
  import OfferPanel from '$lib/components/OfferPanel.svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import { BACKEND_URL, formatPrice, isSignedIn } from '$lib/marketplace.js';
  import {
    LEAD_STATUSES, LEAD_COLORS, fetchLeads, fetchMyEnquiries, setLeadStatus, acceptLead, declineLead,
    confirmVisit, declineVisit, cancelVisit, formatSlot
  } from '$lib/leads.js';

  const API = `${BACKEND_URL}/api`;
  const OPEN = ['new', 'contacted', 'visit_booked', 'offer'];

  let leads = $state([]);
  let enquiries = $state([]);
  let loading = $state(true);
  let error = $state(null);
  let currentUser = $state(null);

  let box = $state('all'); // all | selling | buying
  let query = $state('');
  let selectedId = $state(null);

  let messages = $state([]);
  let messagesFor = $state(null);
  let messagesLoading = $state(false);
  let draft = $state('');
  let sending = $state(false);
  let busy = $state(false);
  let showNote = $state(false);
  let note = $state('');
  let askingOtherTimes = $state(false);
  let otherTimesNote = $state('');
  let threadEl = $state(null);
  let pollTimer = null;
  let listTimer = null;

  // ── Conversations ──
  function activityTime(c) {
    return c.last_message?.created_at || c.last_activity_at || c.requestedAt || '';
  }
  // Working as a company: only that company's chats. As yourself: your own,
  // without the ones you answer for a company.
  let conversations = $derived(
    [
      ...leads.map((l) => ({ ...l, kind: 'selling', who: l.buyerName, verified: !!l.buyerIdentityVerified })),
      ...enquiries.map((e) => ({ ...e, kind: 'buying', who: e.sellerName, verified: !!e.sellerIdentityVerified }))
    ]
      .filter((c) => ($workspace
        ? c.kind === 'selling' && c.org_id === $workspace.id
        : !(c.kind === 'selling' && c.org_id && c.acting_for?.org)))
      .sort((a, b) => activityTime(b).localeCompare(activityTime(a)))
  );
  let shown = $derived(
    conversations.filter((c) => {
      if (!$workspace && box !== 'all' && c.kind !== box) return false;
      if (!query.trim()) return true;
      const q = query.trim().toLowerCase();
      return [c.who, c.listing_title, c.message, c.last_message?.text].some((v) => (v || '').toLowerCase().includes(q));
    })
  );
  let active = $derived(conversations.find((c) => c.id === selectedId) ?? null);
  let unreadTotal = $derived(conversations.reduce((n, c) => n + (c.unread_messages || 0), 0));
  let pendingCount = $derived(leads.filter((l) => l.status === 'pending_consent').length);

  onMount(async () => {
    if (!isSignedIn()) { goto('/login'); return; }
    try {
      const res = await fetch(`${API}/user/me`, { headers: authHeaders() });
      if (res.ok) currentUser = await res.json();
    } catch { /* ignore */ }
    const params = new URLSearchParams(window.location.search);
    if (params.get('view') === 'sent') box = 'buying';
    const wanted = Number(params.get('c'));
    await loadList();
    if (wanted && conversations.some((c) => c.id === wanted)) select(wanted, false);
    else if (window.matchMedia('(min-width: 861px)').matches && shown.length) select(shown[0].id, false);
    listTimer = setInterval(() => loadList(true), 20000);
  });

  onDestroy(() => {
    clearInterval(pollTimer);
    clearInterval(listTimer);
  });

  function authHeaders(json = false) {
    const token = localStorage.getItem('token');
    return {
      ...(json ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    };
  }

  async function loadList(silent = false) {
    if (!silent) { loading = true; error = null; }
    try {
      const [inbox, mine] = await Promise.all([fetchLeads(), fetchMyEnquiries()]);
      leads = inbox.leads;
      enquiries = mine;
    } catch (err) {
      if (!silent) error = err.message;
    } finally {
      if (!silent) loading = false;
    }
  }

  function select(id, updateUrl = true) {
    selectedId = id;
    draft = '';
    showNote = false;
    askingOtherTimes = false;
    const conv = conversations.find((c) => c.id === id);
    note = conv?.seller_note || '';
    if (updateUrl) {
      const url = new URL(window.location.href);
      url.searchParams.set('c', String(id));
      url.searchParams.delete('view');
      replaceState(url, {});
    }
    startThread();
  }

  function closeThread() {
    selectedId = null;
    clearInterval(pollTimer);
    const url = new URL(window.location.href);
    url.searchParams.delete('c');
    replaceState(url, {});
  }

  // ── Messages ──
  function startThread() {
    clearInterval(pollTimer);
    messages = [];
    messagesFor = null;
    if (active?.status !== 'contact_shared') return;
    loadMessages(true);
    pollTimer = setInterval(() => loadMessages(false), 4000);
  }

  async function loadMessages(first) {
    const id = selectedId;
    if (!id) return;
    if (first) messagesLoading = true;
    try {
      const res = await fetch(`${API}/interests/${id}/messages`, { headers: authHeaders() });
      if (!res.ok) return;
      const list = await res.json();
      if (id !== selectedId) return;
      const grew = list.length !== messages.length;
      messages = list;
      messagesFor = id;
      markRead(id);
      if (grew || first) scrollToEnd();
    } catch { /* keep the old messages */ } finally {
      if (first) messagesLoading = false;
    }
  }

  function markRead(id) {
    leads = leads.map((l) => (l.id === id ? { ...l, unread_messages: 0 } : l));
    enquiries = enquiries.map((e) => (e.id === id ? { ...e, unread_messages: 0 } : e));
  }

  async function scrollToEnd() {
    await tick();
    if (threadEl) threadEl.scrollTop = threadEl.scrollHeight;
  }

  async function send(e) {
    e?.preventDefault();
    const text = draft.trim();
    if (!text || sending || !active) return;
    sending = true;
    try {
      const res = await fetch(`${API}/interests/${active.id}/messages`, {
        method: 'POST',
        headers: authHeaders(true),
        body: JSON.stringify({ message: text })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || 'Could not send the message');
      draft = '';
      await loadMessages(false);
      loadList(true);
    } catch (err) {
      showToast('error', err.message);
    } finally {
      sending = false;
    }
  }

  function onComposerKey(e) {
    if (e.key === 'Enter' && !e.shiftKey) send(e);
  }

  // ── Lead actions (owner side) ──
  async function act(fn, okMessage) {
    busy = true;
    try {
      await fn();
      if (okMessage) showToast('success', okMessage, 2500);
      await loadList(true);
      startThread();
    } catch (err) {
      showToast('error', err.message);
    } finally {
      busy = false;
    }
  }

  const accept = () => act(() => acceptLead(active.id), 'Contact shared. You can chat now.');
  async function decline() {
    if (!(await confirmDialog(`Decline ${active.buyerName}'s enquiry? They won't get your phone number.`, {
      title: 'Decline enquiry', confirmText: 'Decline', danger: true
    }))) return;
    act(() => declineLead(active.id), 'Enquiry declined.');
  }
  const changeStatus = (value) =>
    act(() => setLeadStatus(active.id, value), `Moved to ${LEAD_STATUSES.find((s) => s.value === value)?.label}.`);
  const saveNote = () => act(() => setLeadStatus(active.id, active.lead_status, note), 'Note saved.').then(() => (showNote = false));
  const pickSlot = (slot) =>
    act(() => confirmVisit(active.open_visit.id, slot), `Visit confirmed for ${formatSlot(slot)}. The buyer has been told.`);
  const askOtherTimes = () =>
    act(() => declineVisit(active.open_visit.id, otherTimesNote), 'Asked the buyer for other times.')
      .then(() => { askingOtherTimes = false; otherTimesNote = ''; });
  const cancelBooked = () => act(() => cancelVisit(active.open_visit.id), 'Visit cancelled.');

  function canStartSale(c) {
    if (!c || c.kind !== 'selling' || c.acting_for) return false; // only the owner starts a sale
    const saleOpen = c.transaction_status && !['rejected', 'cancelled', 'completed'].includes(c.transaction_status);
    return c.listing_type === 'sale' && c.status === 'contact_shared' && OPEN.includes(c.lead_status) && !saleOpen;
  }

  // ── Formatting ──
  function phoneOf(c) { return c.kind === 'selling' ? c.buyerPhone : c.sellerPhone; }
  function initial(name) { return (name || '?').trim().charAt(0).toUpperCase(); }

  function shortTime(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const now = new Date();
    if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
    const days = (now - d) / 86400000;
    if (days < 6) return d.toLocaleDateString('en-GB', { weekday: 'short' });
    return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' });
  }
  function clock(iso) {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
  }
  function dayLabel(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const today = new Date();
    const yesterday = new Date(); yesterday.setDate(today.getDate() - 1);
    if (d.toDateString() === today.toDateString()) return 'Today';
    if (d.toDateString() === yesterday.toDateString()) return 'Yesterday';
    return d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
  }

  function preview(c) {
    if (c.last_message) return (c.last_message.is_mine ? 'You: ' : '') + c.last_message.text;
    if (c.status === 'pending_consent') return c.kind === 'selling' ? `New enquiry: ${c.message}` : `You: ${c.message}`;
    if (c.status === 'rejected') return 'Enquiry declined';
    return c.message;
  }

  function txLabel(status) {
    return {
      pending_buyer: 'waiting for the buyer to confirm',
      pending_approvals: 'waiting for chief and witness',
      completed: 'completed',
      rejected: 'rejected'
    }[status] ?? status;
  }

  // The enquiry itself is the first bubble until the chat has messages
  // (accepting copies it into the chat, so it is not shown twice).
  let showOpening = $derived(active && !(active.status === 'contact_shared' && messages.length));
  let openingIsMine = $derived(active?.kind === 'buying');

  // Messages grouped with a day divider whenever the date changes.
  let thread = $derived.by(() => {
    const out = [];
    let lastDay = '';
    for (const m of messages) {
      const day = dayLabel(m.created_at);
      if (day && day !== lastDay) { out.push({ divider: day, key: `d-${m.id}` }); lastDay = day; }
      out.push({ ...m, key: m.id });
    }
    return out;
  });
</script>

<svelte:head>
  <title>{unreadTotal ? `(${unreadTotal}) ` : ''}Leads · LandLock</title>
</svelte:head>

<Navbar userType="citizen" activeLink="/leads" userName={currentUser?.full_name || ''} showNotification={!!currentUser} />

<div class="leads-page">
  <div class="inbox" class:has-active={!!active}>
    <!-- Conversation list -->
    <aside class="list-pane">
      <div class="list-head">
        <h1>{$workspace ? 'Enquiries' : 'Leads'}</h1>
        {#if $workspace}<p class="ws-note">Buyers writing about {$workspace.name}'s listings</p>{/if}
        {#if !$workspace}
        <div class="tabs" role="tablist">
          <button role="tab" class:active={box === 'all'} aria-selected={box === 'all'} onclick={() => (box = 'all')}>All</button>
          <button role="tab" class:active={box === 'selling'} aria-selected={box === 'selling'} onclick={() => (box = 'selling')}>
            Selling {#if pendingCount}<span class="dot-count">{pendingCount}</span>{/if}
          </button>
          <button role="tab" class:active={box === 'buying'} aria-selected={box === 'buying'} onclick={() => (box = 'buying')}>Buying</button>
        </div>
        {/if}
        <label class="search">
          <Search size={16} />
          <input placeholder="Search people or plots" bind:value={query} />
        </label>
      </div>

      <div class="conv-list">
        {#if loading}
          {#each [1, 2, 3, 4, 5] as i (i)}
            <div class="conv skeleton-row">
              <Skeleton circle width="44px" height="44px" />
              <div class="grow"><Skeleton width="60%" height="14px" /><Skeleton width="85%" height="12px" style="margin-top:8px" /></div>
            </div>
          {/each}
        {:else if error}
          <div class="empty">
            <AlertCircle size={24} />
            <p>{error}</p>
            <button class="btn" onclick={() => loadList()}>Try again</button>
          </div>
        {:else if shown.length === 0}
          <div class="empty">
            <MessageCircle size={28} />
            {#if conversations.length}
              <p>No conversations match.</p>
            {:else}
              <p><strong>No conversations yet.</strong></p>
              <p class="muted">When a buyer contacts you from a plot page, or you contact an owner, the chat shows up here.</p>
              <a class="btn primary" href="/marketplace">Browse the marketplace</a>
            {/if}
          </div>
        {:else}
          {#each shown as c (c.id)}
            <button class="conv" class:active={c.id === selectedId} class:unread={c.unread_messages || (c.kind === 'selling' && c.status === 'pending_consent')} onclick={() => select(c.id)}>
              <div class="avatar" class:buying={c.kind === 'buying'}>{initial(c.who)}</div>
              <div class="grow">
                <div class="row1">
                  <span class="name"><span class="name-text">{c.who}</span>{#if c.verified}<VerifiedBadge size={15} />{/if}</span>
                  <span class="time">{shortTime(activityTime(c))}</span>
                </div>
                <div class="row2">
                  <span class="listing">{c.kind === 'selling' ? 'Buyer' : c.seller_org ? 'Company' : 'Owner'} · {c.listing_title}</span>
                  {#if c.acting_for}<span class="for-tag">For {c.acting_for.owner_name.split(' ')[0]}</span>{/if}
                </div>
                <div class="row3">
                  <span class="preview">{preview(c)}</span>
                  {#if c.offers?.[0]?.my_turn}
                    <span class="badge offer">Offer</span>
                  {:else if c.unread_messages}
                    <span class="badge">{c.unread_messages}</span>
                  {:else if c.kind === 'selling' && c.status === 'pending_consent'}
                    <span class="badge new">New</span>
                  {/if}
                </div>
              </div>
            </button>
          {/each}
        {/if}
      </div>
    </aside>

    <!-- Thread -->
    <section class="thread-pane">
      {#if !active}
        <div class="no-thread">
          <MessageCircle size={40} />
          <p>Pick a conversation to read and reply.</p>
        </div>
      {:else}
        <header class="thread-head">
          <button class="icon-btn back" onclick={closeThread} aria-label="Back to conversations"><ArrowLeft size={18} /></button>
          <div class="avatar" class:buying={active.kind === 'buying'}>{initial(active.who)}</div>
          <div class="grow head-text">
            <div class="name">
              <span class="name-text">{active.who}</span>
              {#if active.verified}<VerifiedBadge size={17} label={active.kind === 'selling' ? "Buyer's ID verified" : active.seller_org ? 'Verified company' : "Owner's ID verified"} />{/if}
            </div>
            <div class="muted small">
              {#if active.plot_id}
                <a href={`/plots/${active.plot_id}`}><MapPin size={12} /> {active.listing_title}</a>
              {:else}
                {active.listing_title}
              {/if}
              · {formatPrice(active.listing_price)}
              {#if active.acting_for}{' · '}<span class="for-tag">You are answering for {active.acting_for.owner_name}{active.acting_for.org ? ` (${active.acting_for.org.name})` : ''}</span>{/if}
            </div>
          </div>
          <div class="head-actions">
            {#if active.kind === 'selling' && active.status !== 'rejected'}
              <label class="status-select" style={`--c:${LEAD_COLORS[active.lead_status]}`}>
                <span class="sr-only">Lead status</span>
                <select value={active.lead_status} disabled={busy} onchange={(e) => changeStatus(e.currentTarget.value)}>
                  {#each LEAD_STATUSES as s (s.value)}<option value={s.value}>{s.label}</option>{/each}
                </select>
              </label>
            {:else if active.kind === 'buying'}
              <span class="pill" style={`--c:${LEAD_COLORS[active.lead_status]}`}>
                {active.status === 'pending_consent' ? (active.seller_org ? `Waiting for ${active.seller_org.name}` : 'Waiting for owner') : active.status === 'rejected' ? 'Declined' : active.lead_label}
              </span>
            {/if}
            {#if phoneOf(active)}
              <a class="icon-btn" href={`tel:${phoneOf(active)}`} title={`Call ${phoneOf(active)}`} aria-label="Call"><Phone size={18} /></a>
            {/if}
            {#if active.kind === 'selling'}
              <button class="icon-btn" class:on={showNote || active.seller_note} onclick={() => (showNote = !showNote)} title="Private note" aria-label="Private note"><StickyNote size={18} /></button>
            {/if}
            {#if canStartSale(active)}
              <button class="btn primary small" onclick={() => goto(`/transactions/new?lead=${active.id}`)}><Handshake size={16} /> Start sale</button>
            {/if}
          </div>
        </header>

        {#if showNote}
          <div class="note-bar">
            <input placeholder="Only you see this, e.g. 'Offered MK 4.5m'" bind:value={note} maxlength="1000" />
            <button class="btn small" disabled={busy} onclick={saveNote}>Save</button>
          </div>
        {/if}

        {#if active.offers?.length}
          <div class="offer-strip">
            <OfferPanel offer={active.offers[0]} onchange={() => loadList(true)} />
          </div>
        {/if}

        <div class="messages" bind:this={threadEl}>
          {#if active.transaction_id}
            <div class="system"><Handshake size={14} /> Sale <a href="/transactions">TXN-{active.transaction_id}</a> is {txLabel(active.transaction_status)}.</div>
          {/if}

          {#if showOpening}
            <div class="divider"><span>{dayLabel(active.requestedAt)}</span></div>
            <div class="bubble-row" class:mine={openingIsMine}>
              <div class="bubble" class:mine={openingIsMine}>
                <span class="enquiry-tag">Enquiry about {active.listing_title}</span>
                <p>{active.message}</p>
                {#if active.kind === 'selling' && (active.buyerPhone || active.buyerEmail)}
                  <p class="contact-line">{[active.buyerPhone, active.buyerEmail].filter(Boolean).join(' · ')}</p>
                {/if}
                <span class="meta">{clock(active.requestedAt)}</span>
              </div>
            </div>
          {/if}

          {#if messagesLoading && messagesFor !== active.id}
            <div class="bubble-row"><Skeleton width="55%" height="44px" radius="18px" /></div>
            <div class="bubble-row mine"><Skeleton width="40%" height="44px" radius="18px" /></div>
          {/if}

          {#each thread as m (m.key)}
            {#if m.divider}
              <div class="divider"><span>{m.divider}</span></div>
            {:else}
              <div class="bubble-row" class:mine={m.isMine}>
                <div class="bubble" class:mine={m.isMine}>
                  <p>{m.message}</p>
                  <span class="meta">{clock(m.created_at)}{#if m.isMine}{m.is_read ? ' · Seen' : ''}{/if}</span>
                </div>
              </div>
            {/if}
          {/each}

          {#if active.open_visit}
            <div class="visit-card">
              <div class="visit-title"><CalendarDays size={16} /> Site visit</div>
              {#if active.open_visit.status === 'confirmed'}
                <p><strong>Booked for {formatSlot(active.open_visit.confirmed_slot)}.</strong> You both get a reminder the day before.</p>
                {#if active.open_visit.seller_note}<p class="muted small">{active.seller_org ? active.seller_org.name : 'Owner'}: {active.open_visit.seller_note}</p>{/if}
                {#if active.kind === 'selling'}
                  <button class="btn small" disabled={busy} onclick={cancelBooked}>Cancel visit</button>
                {/if}
              {:else if active.kind === 'selling'}
                <p>The buyer suggested these times. Pick one to confirm:</p>
                <div class="slots">
                  {#each active.open_visit.proposed_slots as slot (slot)}
                    <button class="btn small" disabled={busy || new Date(slot) < new Date()} onclick={() => pickSlot(slot)}>
                      <Check size={14} /> {formatSlot(slot)}
                    </button>
                  {/each}
                </div>
                {#if active.open_visit.buyer_note}<p class="muted small">Buyer's note: {active.open_visit.buyer_note}</p>{/if}
                {#if askingOtherTimes}
                  <div class="inline-form">
                    <input placeholder="Optional note, e.g. 'Weekends only'" bind:value={otherTimesNote} maxlength="500" />
                    <button class="btn small" disabled={busy} onclick={askOtherTimes}>Send</button>
                    <button class="btn small ghost" onclick={() => (askingOtherTimes = false)}>Cancel</button>
                  </div>
                {:else}
                  <button class="link-btn" onclick={() => (askingOtherTimes = true)}>None of these work, ask for other times</button>
                {/if}
              {:else}
                <p><Clock size={14} /> You asked to visit. Waiting for {active.seller_org ? active.seller_org.name : 'the owner'} to pick a time.</p>
              {/if}
            </div>
          {:else if active.kind === 'selling' && active.wants_visit && active.status !== 'rejected'}
            <div class="system"><CalendarDays size={14} /> This buyer would like to visit the plot.</div>
          {/if}
        </div>

        <footer class="composer-area">
          {#if active.status === 'contact_shared'}
            <form class="composer" onsubmit={send}>
              <textarea rows="1" placeholder="Write a message…" bind:value={draft} onkeydown={onComposerKey} maxlength="2000"></textarea>
              <button class="send" type="submit" disabled={!draft.trim() || sending} aria-label="Send"><Send size={18} /></button>
            </form>
          {:else if active.status === 'pending_consent' && active.kind === 'selling'}
            <div class="consent">
              <p>Accept to share your phone number and start chatting with {active.who}.</p>
              <div class="consent-actions">
                <button class="btn" disabled={busy} onclick={decline}><X size={16} /> Decline</button>
                <button class="btn primary" disabled={busy} onclick={accept}><Check size={16} /> Accept and reply</button>
              </div>
            </div>
          {:else if active.status === 'pending_consent'}
            <p class="locked"><Clock size={16} /> Waiting for {active.seller_org ? active.seller_org.name : 'the owner'} to accept. You can chat here as soon as they do.</p>
          {:else}
            <p class="locked"><X size={16} /> {active.kind === 'selling' ? 'You declined this enquiry.' : `${active.seller_org ? active.seller_org.name : 'The owner'} declined this enquiry.`}</p>
          {/if}
        </footer>
      {/if}
    </section>
  </div>
</div>

<style>
  .leads-page { padding: 1.25rem 1.5rem 1.5rem; background: var(--surface-canvas); min-height: calc(100vh - 72px); color: var(--text-heading); font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
  .leads-page :global(*) { box-sizing: border-box; }
  .leads-page p { margin: 0; }
  .inbox { display: grid; grid-template-columns: 340px minmax(0, 1fr); gap: 1rem; height: calc(100vh - 72px - 2.75rem); min-height: 520px; max-width: 1400px; margin: 0 auto; }

  /* List pane */
  .list-pane, .thread-pane { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
  .list-head { padding: 1.125rem 1.125rem 0.75rem; display: flex; flex-direction: column; gap: 0.75rem; border-bottom: 1px solid var(--border); }
  .list-head h1 { font-size: 1.5rem; font-weight: 800; margin: 0; }
  .tabs { display: flex; gap: 4px; background: var(--surface-canvas); border-radius: var(--radius-pill); padding: 4px; }
  .tabs button { flex: 1; border: none; background: transparent; border-radius: var(--radius-pill); padding: 7px 10px; font-weight: 600; font-size: 0.8125rem; color: var(--text-muted); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px; }
  .tabs button.active { background: var(--surface-card); color: var(--text-heading); box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08); }
  .dot-count { background: var(--color-error); color: var(--text-on-primary); border-radius: var(--radius-pill); font-size: 0.6875rem; padding: 0 6px; line-height: 16px; }
  .search { display: flex; align-items: center; gap: 8px; background: var(--surface-canvas); border-radius: var(--radius-pill); padding: 0 12px; color: var(--text-muted); }
  .search input { border: none; background: transparent; padding: 9px 0; flex: 1; font: inherit; font-size: 0.875rem; outline: none; color: var(--text-heading); }

  .conv-list { flex: 1; overflow-y: auto; padding: 6px; }
  .conv { width: 100%; display: flex; gap: 12px; align-items: center; padding: 10px; border: none; background: transparent; border-radius: 14px; text-align: left; cursor: pointer; font: inherit; color: inherit; }
  .conv:hover { background: var(--surface-canvas); }
  .conv.active { background: var(--color-primary-soft); }
  .skeleton-row { cursor: default; }
  .grow { flex: 1; min-width: 0; }
  .avatar { flex: 0 0 44px; width: 44px; height: 44px; border-radius: 50%; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 1.0625rem; }
  .avatar.buying { background: #0f766e; }
  .row1, .row3 { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .name { font-weight: 700; font-size: 0.9375rem; white-space: nowrap; min-width: 0; display: inline-flex; align-items: center; gap: 4px; }
  .time { font-size: 0.75rem; color: var(--text-muted); flex-shrink: 0; }
  .listing { display: block; font-size: 0.75rem; color: var(--color-primary); font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 1px; }
  .preview { font-size: 0.8125rem; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 2px; }
  .conv.unread .preview { color: var(--text-heading); font-weight: 600; }
  .conv.unread .time { color: var(--color-primary); font-weight: 700; }
  .badge { flex-shrink: 0; background: var(--color-primary); color: var(--text-on-primary); border-radius: var(--radius-pill); font-size: 0.6875rem; font-weight: 700; min-width: 20px; height: 20px; padding: 0 6px; display: inline-flex; align-items: center; justify-content: center; }
  .badge.new { background: var(--color-amber); }
  .empty { padding: 2.5rem 1rem; text-align: center; color: var(--text-muted); display: flex; flex-direction: column; align-items: center; gap: 0.625rem; }
  .empty strong { color: var(--text-heading); }

  /* Thread pane */
  .no-thread { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.75rem; color: var(--text-muted); }
  .thread-head { display: flex; align-items: center; gap: 12px; padding: 0.875rem 1.125rem; border-bottom: 1px solid var(--border); }
  .head-text .small a { color: var(--color-primary); text-decoration: none; font-weight: 600; display: inline-flex; align-items: center; gap: 3px; }
  .head-text .small a:hover { text-decoration: underline; }
  .head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
  .name-text { overflow: hidden; text-overflow: ellipsis; }
  .icon-btn { width: 38px; height: 38px; border-radius: 50%; border: none; background: var(--surface-canvas); color: var(--text-body); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; text-decoration: none; flex-shrink: 0; }
  .icon-btn:hover, .icon-btn.on { background: var(--color-primary-soft); color: var(--color-primary); }
  .icon-btn.back { display: none; }
  .status-select select { appearance: none; border: none; border-radius: var(--radius-pill); padding: 8px 14px; font: inherit; font-size: 0.8125rem; font-weight: 700; cursor: pointer; color: var(--c); background: color-mix(in srgb, var(--c) 12%, var(--surface-card)); }
  .pill { border-radius: var(--radius-pill); padding: 6px 12px; font-size: 0.8125rem; font-weight: 700; color: var(--c); background: color-mix(in srgb, var(--c) 12%, var(--surface-card)); }
  .note-bar { display: flex; gap: 8px; padding: 0.625rem 1.125rem; background: var(--color-amber-soft); border-bottom: 1px solid var(--color-amber-border); }
  .note-bar input, .inline-form input { flex: 1; border: 1px solid var(--border); border-radius: var(--radius-pill); padding: 8px 14px; font: inherit; font-size: 0.875rem; background: var(--surface-card); }

  .messages { flex: 1; overflow-y: auto; padding: 1rem 1.25rem; display: flex; flex-direction: column; gap: 6px; background: var(--surface-muted); }
  .divider { text-align: center; margin: 10px 0 6px; }
  .divider span { font-size: 0.75rem; color: var(--text-muted); background: var(--surface-card); border-radius: var(--radius-pill); padding: 4px 12px; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.05); }
  .bubble-row { display: flex; }
  .bubble-row.mine { justify-content: flex-end; }
  .bubble { max-width: min(560px, 75%); background: var(--surface-card); border-radius: 18px 18px 18px 6px; padding: 8px 12px 6px; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06); display: flex; flex-direction: column; gap: 2px; }
  .bubble.mine { background: var(--color-primary); color: var(--text-on-primary); border-radius: 18px 18px 6px 18px; }
  .bubble p { white-space: pre-wrap; word-break: break-word; font-size: 0.9375rem; line-height: 1.4; }
  .bubble .meta { align-self: flex-end; font-size: 0.6875rem; color: var(--text-muted); }
  .bubble.mine .meta { color: rgba(255, 255, 255, 0.8); }
  .enquiry-tag { font-size: 0.6875rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em; color: var(--color-primary); }
  .bubble.mine .enquiry-tag { color: rgba(255, 255, 255, 0.85); }
  .contact-line { font-size: 0.8125rem !important; opacity: 0.8; }
  .system { align-self: center; display: inline-flex; align-items: center; gap: 6px; font-size: 0.8125rem; color: var(--text-secondary); background: var(--surface-card); border-radius: var(--radius-pill); padding: 6px 14px; margin: 6px 0; }
  .system a { color: var(--color-primary); font-weight: 600; }
  .visit-card { align-self: center; width: min(460px, 100%); background: var(--surface-card); border-radius: 16px; padding: 0.875rem 1rem; margin-top: 8px; box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08); border-left: 4px solid var(--color-purple); display: flex; flex-direction: column; gap: 8px; font-size: 0.875rem; }
  .visit-title { display: flex; align-items: center; gap: 6px; font-weight: 700; color: var(--color-purple); }
  .visit-card p { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .slots { display: flex; flex-wrap: wrap; gap: 6px; }
  .inline-form { display: flex; gap: 6px; flex-wrap: wrap; }
  .link-btn { border: none; background: none; color: var(--color-primary); font-weight: 600; cursor: pointer; padding: 0; text-align: left; font: inherit; font-size: 0.8125rem; }

  .composer-area { border-top: 1px solid var(--border); padding: 0.75rem 1rem; background: var(--surface-card); }
  .composer { display: flex; align-items: flex-end; gap: 8px; }
  .composer textarea { flex: 1; resize: none; border: none; background: var(--surface-canvas); border-radius: 22px; padding: 11px 16px; font: inherit; font-size: 0.9375rem; max-height: 140px; field-sizing: content; outline: none; }
  .composer textarea:focus { box-shadow: 0 0 0 2px var(--color-primary-soft); }
  .send { width: 44px; height: 44px; border-radius: 50%; border: none; background: var(--color-primary); color: var(--text-on-primary); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; flex-shrink: 0; }
  .send:disabled { opacity: 0.45; cursor: default; }
  .consent { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .consent p { font-size: 0.875rem; color: var(--text-body); }
  .consent-actions { display: flex; gap: 8px; }
  .locked { display: flex; align-items: center; gap: 8px; color: var(--text-muted); font-size: 0.875rem; justify-content: center; padding: 6px 0; }

  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.5625rem 1rem; border-radius: var(--radius-pill); border: none; background: var(--surface-canvas); color: var(--text-heading); font-weight: 600; font-size: 0.875rem; cursor: pointer; text-decoration: none; font-family: inherit; }
  .btn:hover { background: var(--surface-hover); }
  .btn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .btn.primary:hover { background: var(--color-primary-hover); }
  .btn.small { padding: 0.4375rem 0.875rem; font-size: 0.8125rem; }
  .btn.ghost { background: transparent; }
  .btn:disabled { opacity: 0.55; cursor: default; }
  .muted { color: var(--text-muted); }
  .small { font-size: 0.8125rem; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }

  @media (max-width: 860px) {
    .leads-page { padding: 0.75rem; }
    .inbox { grid-template-columns: 1fr; height: calc(100vh - 64px - 1.5rem - 72px); }
    .inbox.has-active .list-pane { display: none; }
    .inbox:not(.has-active) .thread-pane { display: none; }
    .icon-btn.back { display: inline-flex; }
    .thread-head { flex-wrap: wrap; padding: 0.75rem; }
    .head-actions { width: 100%; justify-content: flex-start; }
    .bubble { max-width: 85%; }
  }
  .offer-strip { padding: 0.75rem 1rem 0; }
  .badge.offer { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .for-tag { display: inline-block; font-size: 0.72rem; font-weight: 700; padding: 1px 8px; border-radius: 999px; background: var(--color-blue-soft); color: var(--color-blue-text); white-space: nowrap; }
  .ws-note { margin: -0.4rem 0 0.75rem; font-size: 0.85rem; color: var(--text-muted); }
</style>
