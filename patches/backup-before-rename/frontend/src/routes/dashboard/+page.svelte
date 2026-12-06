<script lang="ts">
  // Home for everyday users: what needs you, what changed lately, and how
  // your plots, listings and rentals are doing. One call: GET /api/home.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { get } from 'svelte/store';
  import { workspace } from '$lib/workspace.js';
  import {
    MapPin, ShieldCheck, Heart, ChevronRight, Plus, Store, Search, KeyRound, Inbox, HandCoins,
    CalendarDays, Bell, BellRing, CheckCircle2, Handshake, Briefcase, Flag, Star, BadgeCheck,
    ArrowLeftRight, Home as HomeIcon, Eye, MessageCircle, UserRound, Wrench
  } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { BACKEND_URL, formatPrice, mediaUrl } from '$lib/marketplace.js';

  const STATUS_LABELS: Record<string, string> = {
    pending: 'Waiting for checks', approve: 'Approved', approved: 'Approved', verified: 'Verified',
    reject: 'Rejected', rejected: 'Rejected', disputed: 'Disputed'
  };
  const LEASE_LABELS: Record<string, string> = { reserved: 'Held for you', active: 'Renting', notice: 'Notice given' };

  // What each kind of "needs you" item and update looks like
  const KIND_ICON: Record<string, any> = {
    sale: ArrowLeftRight, offer: HandCoins, enquiry: Inbox, visit: CalendarDays, lease: KeyRound,
    application: KeyRound, rating: Star, identity: UserRound, invite: Handshake, repair: Wrench
  };
  const UPDATE_ICON: Record<string, any> = {
    interest: Inbox, offer: HandCoins, visit: CalendarDays, approved: ShieldCheck, pending_approval: ArrowLeftRight,
    helper: Handshake, company: Briefcase, report: Flag, search_alert: Search, rental: KeyRound, lease: KeyRound,
    review: Star, sale: ArrowLeftRight, repair: Wrench
  };

  let loading = $state(true);
  let loadError = $state('');
  let data: any = $state(null);
  let showAllNeeds = $state(false);
  let showAllUpdates = $state(false);

  let needs = $derived(data?.needs_you ?? []);
  let shownNeeds = $derived(showAllNeeds ? needs : needs.slice(0, 5));
  let counts = $derived(data?.counts ?? {});
  let isSeller = $derived((counts.listings_live ?? 0) > 0);

  function auth() {
    return { Authorization: `Bearer ${localStorage.getItem('token')}` };
  }

  async function load() {
    loading = true;
    loadError = '';
    try {
      const me = await fetch(`${BACKEND_URL}/api/user/me`, { headers: auth() });
      if (!me.ok) throw new Error();
      const user = await me.json();
      if (user.is_superuser) { localStorage.setItem('user', JSON.stringify(user)); goto('/dashboard/admin'); return; }
      if (user.role === 'official') { goto('/dashboard/official'); return; }
      if (user.role === 'chief') { goto('/dashboard/chief'); return; }
      const res = await fetch(`${BACKEND_URL}/api/home`, { headers: auth() });
      if (!res.ok) throw new Error();
      data = await res.json();
    } catch {
      loadError = 'We could not load your home page. Check your connection and try again.';
    } finally {
      loading = false;
    }
  }

  onMount(() => {
    if (!browser) return;
    // Working as a company: its home is the company page
    if (get(workspace)) { goto('/company'); return; }
    if (!localStorage.getItem('token')) { goto('/login'); return; }
    load();
  });

  async function openUpdate(u: any) {
    if (!u.is_read) {
      fetch(`${BACKEND_URL}/api/notifications/${u.id}/read`, { method: 'POST', headers: auth() }).catch(() => {});
      data.updates = data.updates.map((x: any) => (x.id === u.id ? { ...x, is_read: 1 } : x));
      data.counts.unread = Math.max(0, (data.counts.unread || 1) - 1);
    }
    if (u.link) goto(u.link);
  }

  async function readAll() {
    await fetch(`${BACKEND_URL}/api/notifications/read-all`, { method: 'POST', headers: auth() }).catch(() => {});
    data.updates = data.updates.map((x: any) => ({ ...x, is_read: 1 }));
    data.counts.unread = 0;
  }

  function today() {
    return new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });
  }

  function timeAgo(iso: string) {
    if (!iso) return '';
    const mins = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return 'just now';
    if (mins < 60) return `${mins} min ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs} h ago`;
    const days = Math.floor(hrs / 24);
    if (days < 7) return days === 1 ? 'yesterday' : `${days} days ago`;
    return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  }

  function dayGroup(iso: string) {
    const d = new Date(iso);
    const start = new Date(); start.setHours(0, 0, 0, 0);
    if (d >= start) return 'Today';
    const y = new Date(start); y.setDate(y.getDate() - 1);
    if (d >= y) return 'Yesterday';
    return 'Earlier';
  }

  let groupedUpdates = $derived.by(() => {
    const out: { label: string; items: any[] }[] = [];
    for (const u of (data?.updates ?? []).slice(0, showAllUpdates ? 12 : 6)) {
      const label = dayGroup(u.created_at);
      const last = out[out.length - 1];
      if (last && last.label === label) last.items.push(u);
      else out.push({ label, items: [u] });
    }
    return out;
  });

  function statusTone(s: string) {
    if (['approve', 'approved', 'verified'].includes(s)) return 'ok';
    if (['reject', 'rejected', 'disputed'].includes(s)) return 'bad';
    return 'wait';
  }

  const quick = [
    { label: 'Browse homes and land', href: '/marketplace', icon: Search },
    { label: 'Find a place to rent', href: '/marketplace?listing_type=rent', icon: KeyRound },
    { label: 'Sell or rent out', href: '/my-plots', icon: Store },
    { label: 'Register land', href: '/register-land', icon: Plus }
  ];
</script>

<svelte:head>
  <title>Home · LandLock</title>
</svelte:head>

<Navbar userType="citizen" activeLink="/dashboard" userName={data?.me?.full_name || ''} />

<div class="canvas">
  <div class="wrap">
    {#if loadError}
      <section class="card error-card">
        <p>{loadError}</p>
        <button class="btn primary" onclick={load}>Try again</button>
      </section>
    {:else}
      <!-- Header: who, today, and the one-line summary -->
      <header class="hero card">
        <div class="hero-text">
          <span class="date">{today()}</span>
          {#if loading}
            <Skeleton width="260px" height="2rem" style="margin-top: 0.4rem;" />
            <Skeleton width="340px" height="1rem" style="margin-top: 0.6rem;" />
          {:else}
            <h1>
              {#if needs.length}{needs.length} {needs.length === 1 ? 'thing needs' : 'things need'} you{:else}You're all caught up{/if}
            </h1>
            <p>
              {#if counts.unread}{counts.unread} new {counts.unread === 1 ? 'update' : 'updates'} since you last looked.{:else}No new updates.{/if}
              {#if counts.listings_live}{' '}{counts.listings_live} of your {counts.listings_live === 1 ? 'listing is' : 'listings are'} live.{/if}
            </p>
          {/if}
        </div>
        <nav class="quick" aria-label="Quick actions">
          {#each quick as q}
            <a class="qa" href={q.href}><q.icon size={17} /> {q.label}</a>
          {/each}
        </nav>
      </header>

      <!-- Headline numbers -->
      <section class="kpis" aria-label="Summary">
        {#if loading}
          {#each Array(4) as _}
            <div class="card kpi"><Skeleton width="40px" height="40px" radius="12px" /><div class="kpi-text"><Skeleton width="40px" height="1.6rem" /><Skeleton width="90px" height="0.8rem" style="margin-top: 0.4rem;" /></div></div>
          {/each}
        {:else}
          <a class="card kpi" class:hot={needs.length} href="#needs">
            <span class="kpi-icon">{#if needs.length}<BellRing size={20} />{:else}<CheckCircle2 size={20} />{/if}</span>
            <span class="kpi-text"><strong>{needs.length}</strong><span>{needs.length ? 'Need you' : 'All caught up'}</span></span>
          </a>
          <a class="card kpi" href="/leads">
            <span class="kpi-icon"><MessageCircle size={20} /></span>
            <span class="kpi-text"><strong>{counts.enquiries_open}</strong><span>Open conversations</span></span>
          </a>
          <a class="card kpi" href="/leads">
            <span class="kpi-icon"><HandCoins size={20} /></span>
            <span class="kpi-text"><strong>{counts.offers_open}</strong><span>Live offers</span></span>
          </a>
          {#if isSeller}
            <a class="card kpi" href="/my-plots">
              <span class="kpi-icon"><Store size={20} /></span>
              <span class="kpi-text"><strong>{counts.listings_live}</strong><span>On the marketplace</span></span>
            </a>
          {:else}
            <a class="card kpi" href="/saved">
              <span class="kpi-icon"><Heart size={20} /></span>
              <span class="kpi-text"><strong>{counts.saved}</strong><span>Saved homes and plots</span></span>
            </a>
          {/if}
        {/if}
      </section>

      <div class="grid">
        <div class="col">
          <!-- Needs you -->
          <section class="card" id="needs">
            <div class="card-head">
              <h2><BellRing size={18} /> Needs you</h2>
              {#if needs.length}<span class="count">{needs.length}</span>{/if}
            </div>
            {#if loading}
              {#each Array(3) as _}
                <div class="row"><Skeleton width="40px" height="40px" radius="12px" /><div class="row-text"><Skeleton width="65%" height="1rem" /><Skeleton width="40%" height="0.8rem" style="margin-top: 0.4rem;" /></div></div>
              {/each}
            {:else if !needs.length}
              <div class="calm">
                <span class="calm-icon"><CheckCircle2 size={22} /></span>
                <div><strong>Nothing is waiting on you</strong><p>New enquiries, offers and approvals show up here first.</p></div>
              </div>
            {:else}
              {#each shownNeeds as n, i (i)}
                {@const Icon = KIND_ICON[n.kind] || Bell}
                <a class="row need" href={n.href}>
                  <span class="row-icon {n.kind}" class:urgent={n.urgent}><Icon size={18} /></span>
                  <span class="row-text">
                    <strong>{n.title}</strong>
                    {#if n.text}<span>{n.text}</span>{/if}
                  </span>
                  <span class="cta">{n.cta}</span>
                </a>
              {/each}
              {#if needs.length > 5}
                <button class="more" onclick={() => (showAllNeeds = !showAllNeeds)}>{showAllNeeds ? 'Show fewer' : `Show all ${needs.length}`}</button>
              {/if}
            {/if}
          </section>

          <!-- Recent updates -->
          <section class="card">
            <div class="card-head">
              <h2><Bell size={18} /> Recent updates</h2>
              {#if counts.unread}<button class="link" onclick={readAll}>Mark all read</button>{/if}
            </div>
            {#if loading}
              {#each Array(4) as _}
                <div class="upd"><Skeleton width="32px" height="32px" circle /><div class="row-text"><Skeleton width="55%" height="0.9rem" /><Skeleton width="80%" height="0.8rem" style="margin-top: 0.35rem;" /></div></div>
              {/each}
            {:else if !data.updates.length}
              <p class="empty">No updates yet. When buyers, owners, officials or chiefs act on your plots or deals, you'll see it here.</p>
            {:else}
              {#each groupedUpdates as g (g.label)}
                <h3 class="day">{g.label}</h3>
                {#each g.items as u (u.id)}
                  {@const Icon = UPDATE_ICON[u.type] || Bell}
                  <button class="upd" class:unread={!u.is_read} onclick={() => openUpdate(u)}>
                    <span class="upd-icon"><Icon size={16} /></span>
                    <span class="row-text">
                      <strong>{u.title}</strong>
                      <span class="msg">{u.message}</span>
                    </span>
                    <span class="time">{timeAgo(u.created_at)}</span>
                  </button>
                {/each}
              {/each}
              {#if data.updates.length > 6}
                <button class="more" onclick={() => (showAllUpdates = !showAllUpdates)}>{showAllUpdates ? 'Show fewer' : 'Show older updates'}</button>
              {/if}
            {/if}
          </section>
        </div>

        <aside class="col">
          {#if loading}
            <section class="card"><Skeleton width="50%" height="1.1rem" /><Skeleton height="3rem" style="margin-top: 0.8rem;" /><Skeleton height="3rem" style="margin-top: 0.6rem;" /></section>
          {:else}
            <!-- Listings performance -->
            {#if data.listings.length}
              <section class="card">
                <div class="card-head">
                  <h2><Store size={18} /> Your listings</h2>
                  <a class="link" href="/my-plots">Manage <ChevronRight size={15} /></a>
                </div>
                {#each data.listings as l (l.id)}
                  <a class="listing" href={`/plots/${l.plot_id}`}>
                    <span class="l-top">
                      <strong>{l.title}</strong>
                      <b>{formatPrice(l.asking_price)}</b>
                    </span>
                    <span class="stats">
                      <span title="Enquiries"><Inbox size={13} /> {l.enquiries}{#if l.new_enquiries}<em>{l.new_enquiries} new</em>{/if}</span>
                      <span title="Live offers"><HandCoins size={13} /> {l.offers} {l.offers === 1 ? 'offer' : 'offers'}</span>
                      <span title="People who saved it"><Heart size={13} /> {l.saved_by}</span>
                      {#if l.under_offer}<span class="tag">Under offer</span>{/if}
                    </span>
                  </a>
                {/each}
              </section>
            {/if}

            <!-- Rentals -->
            {#if data.rentals.length}
              <section class="card">
                <div class="card-head">
                  <h2><KeyRound size={18} /> Where you rent</h2>
                  <a class="link" href="/my-rentals">Open <ChevronRight size={15} /></a>
                </div>
                {#each data.rentals as r (r.lease_id)}
                  <a class="row compact" href="/my-rentals">
                    <span class="row-icon"><HomeIcon size={17} /></span>
                    <span class="row-text"><strong>{r.label} · {r.building}</strong><span>{formatPrice(r.monthly_rent)} a month</span></span>
                    <span class="status {r.status === 'active' ? 'ok' : 'wait'}">{LEASE_LABELS[r.status] || r.status}</span>
                  </a>
                {/each}
              </section>
            {/if}

            <!-- Plots -->
            <section class="card">
              <div class="card-head">
                <h2><MapPin size={18} /> Your land</h2>
                <a class="link" href="/register-land"><Plus size={15} /> Add</a>
              </div>
              {#if !data.plots.length}
                <p class="empty">You haven't registered land yet. Registering gives you a verified record you can sell, lease or pass on.</p>
                <a class="btn primary small" href="/register-land">Register a plot</a>
              {:else}
                <div class="plotstats">
                  <span><b>{counts.plots}</b> {counts.plots === 1 ? 'plot' : 'plots'}</span>
                  <span><BadgeCheck size={14} /> <b>{counts.plots_approved}</b> approved</span>
                  {#if counts.plots_pending}<span><b>{counts.plots_pending}</b> waiting</span>{/if}
                </div>
                {#each data.plots as p (p.id)}
                  <a class="row compact" href={`/my-plots/${p.id}`}>
                    <span class="row-icon"><MapPin size={16} /></span>
                    <span class="row-text"><strong>{p.name}</strong>{#if p.district}<span>{p.district}</span>{/if}</span>
                    <span class="status {statusTone(p.status)}">{STATUS_LABELS[p.status] || p.status}</span>
                  </a>
                {/each}
                {#if counts.plots > data.plots.length}<a class="more" href="/my-plots">See all {counts.plots}</a>{/if}
              {/if}
            </section>

            <!-- Saved searches -->
            {#if data.searches.length}
              <section class="card">
                <div class="card-head">
                  <h2><Search size={18} /> Your searches</h2>
                  <a class="link" href="/saved">All <ChevronRight size={15} /></a>
                </div>
                {#each data.searches as s (s.id)}
                  <a class="row compact" href="/saved">
                    <span class="row-text"><strong>{s.name}</strong></span>
                    {#if s.new_matches}<span class="status ok">{s.new_matches} new this week</span>{:else}<span class="muted small">No new matches</span>{/if}
                  </a>
                {/each}
              </section>
            {/if}

            <!-- Helping others / company -->
            {#if data.work.helping || data.work.orgs.length}
              <section class="card work">
                {#if data.work.helping}
                  <a class="row compact" href="/helpers">
                    <span class="row-icon"><Handshake size={17} /></span>
                    <span class="row-text"><strong>You help with {data.work.helping} {data.work.helping === 1 ? 'plot' : 'plots'}</strong><span>For other owners</span></span>
                    <ChevronRight size={17} class="chev" />
                  </a>
                {/if}
                {#each data.work.orgs as o (o.id)}
                  <a class="row compact" href="/company">
                    <span class="row-icon"><Briefcase size={17} /></span>
                    <span class="row-text"><strong>{o.name}</strong><span>{o.verified ? 'Verified company' : 'Waiting for checks'}</span></span>
                    <ChevronRight size={17} class="chev" />
                  </a>
                {/each}
              </section>
            {/if}
          {/if}
        </aside>
      </div>

      <!-- New on the marketplace -->
      {#if !loading && data.fresh.length}
        <section class="fresh">
          <div class="card-head">
            <h2><Eye size={18} /> New on LandLock</h2>
            <a class="link" href="/marketplace?sort=newest">See more <ChevronRight size={15} /></a>
          </div>
          <div class="fresh-grid">
            {#each data.fresh as f (f.id)}
              <a class="card fcard" href={`/plots/${f.plot_id}`}>
                {#if f.cover}<img src={mediaUrl(f.cover)} alt="" loading="lazy" />{:else}<span class="ph"><MapPin size={22} /></span>{/if}
                <span class="fbody">
                  <span class="ftype">{f.listing_type === 'sale' ? 'For sale' : 'To rent or lease'}</span>
                  <b>{formatPrice(f.asking_price)}</b>
                  <strong>{f.title}</strong>
                  {#if f.location}<small>{f.location}</small>{/if}
                </span>
              </a>
            {/each}
          </div>
        </section>
      {/if}
    {/if}
  </div>
</div>

<style>
  :global(body:has(.canvas)) { background: var(--surface-canvas); }
  .canvas { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 1240px; margin: 0 auto; padding: 1.25rem 1.5rem 4rem; display: flex; flex-direction: column; gap: 1rem; }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.15rem 1.25rem; min-width: 0; }

  .hero { display: flex; justify-content: space-between; align-items: flex-end; gap: 1.25rem; flex-wrap: wrap; padding: 1.5rem; background: linear-gradient(135deg, var(--color-primary-soft), var(--surface-card) 70%); }
  .hero-text { min-width: 0; }
  .date { font-size: 0.82rem; font-weight: 600; color: var(--text-muted); }
  h1 { margin: 0.15rem 0 0; font-size: 1.9rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .hero p { margin: 0.35rem 0 0; color: var(--text-muted); font-size: 1rem; }
  .hero p strong { color: var(--text-heading); }
  .quick { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .qa { display: inline-flex; align-items: center; gap: 6px; padding: 0.55rem 0.95rem; border-radius: 999px; background: var(--surface-card); color: var(--text-heading); font-weight: 600; font-size: 0.88rem; text-decoration: none; box-shadow: var(--shadow-card); white-space: nowrap; }
  .qa:hover { background: var(--color-primary); color: var(--text-on-primary); }

  .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; }
  .kpi { display: flex; align-items: center; gap: 0.8rem; text-decoration: none; color: inherit; }
  .kpi:hover { outline: 2px solid var(--color-primary-soft); }
  .kpi-icon { width: 42px; height: 42px; border-radius: 13px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); flex-shrink: 0; }
  .kpi-text { display: flex; flex-direction: column; min-width: 0; }
  .kpi-text strong { font-size: 1.6rem; font-weight: 800; line-height: 1.1; color: var(--text-heading); }
  .kpi-text span { font-size: 0.83rem; color: var(--text-muted); }
  .kpi.hot { background: var(--color-primary); }
  .kpi.hot .kpi-icon { background: rgba(255, 255, 255, 0.18); color: var(--text-on-primary); }
  .kpi.hot strong, .kpi.hot .kpi-text span { color: var(--text-on-primary); }

  .grid { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); gap: 1rem; align-items: start; }
  .col { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }
  .card-head { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; margin-bottom: 0.6rem; }
  h2 { display: flex; align-items: center; gap: 0.5rem; margin: 0; font-size: 1.02rem; font-weight: 700; color: var(--text-heading); }
  .count { font-size: 0.75rem; font-weight: 800; padding: 2px 9px; border-radius: 999px; background: var(--color-primary); color: var(--text-on-primary); }
  .link { display: inline-flex; align-items: center; gap: 2px; font-size: 0.85rem; font-weight: 700; color: var(--color-primary); text-decoration: none; background: none; border: none; cursor: pointer; font-family: inherit; padding: 0; }

  .row { display: flex; align-items: center; gap: 0.75rem; padding: 0.7rem 0.5rem; margin: 0 -0.5rem; border-radius: 12px; text-decoration: none; color: inherit; }
  .row:hover { background: var(--surface-sunken); }
  .row + .row { border-top: 1px solid var(--border-subtle); border-radius: 0 0 12px 12px; }
  .row.compact { padding: 0.55rem 0.5rem; }
  .row-icon { width: 40px; height: 40px; border-radius: 12px; display: flex; align-items: center; justify-content: center; background: var(--surface-sunken); color: var(--text-muted); flex-shrink: 0; }
  .compact .row-icon { width: 34px; height: 34px; border-radius: 10px; }
  .row-icon.sale, .row-icon.offer { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .row-icon.enquiry, .row-icon.visit { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .row-icon.lease, .row-icon.application { background: var(--color-primary-soft); color: var(--color-primary); }
  .row-icon.rating { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .row-icon.repair { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .row-icon.urgent { background: var(--color-danger-soft); color: var(--color-danger); }
  .row-icon.identity { background: var(--color-error-soft); color: var(--color-error-text); }
  .row-text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .row-text strong { font-size: 0.93rem; color: var(--text-heading); overflow-wrap: anywhere; }
  .row-text span { font-size: 0.82rem; color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; }
  .cta { flex-shrink: 0; padding: 0.4rem 0.85rem; border-radius: 999px; background: var(--color-primary); color: var(--text-on-primary); font-size: 0.8rem; font-weight: 700; white-space: nowrap; }
  .need:hover .cta { background: var(--color-primary-hover); }
  .more { display: block; width: 100%; margin-top: 0.4rem; padding: 0.5rem; border: none; background: none; color: var(--color-primary); font: inherit; font-weight: 700; font-size: 0.85rem; cursor: pointer; text-align: center; text-decoration: none; }
  .calm { display: flex; gap: 0.75rem; align-items: center; padding: 0.4rem 0; }
  .calm-icon { width: 42px; height: 42px; border-radius: 13px; display: flex; align-items: center; justify-content: center; background: var(--color-success-soft); color: var(--color-success-text); flex-shrink: 0; }
  .calm strong { color: var(--text-heading); }
  .calm p { margin: 2px 0 0; font-size: 0.85rem; color: var(--text-muted); }

  .day { margin: 0.6rem 0 0.2rem; font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-subtle); }
  .day:first-of-type { margin-top: 0; }
  .upd { display: flex; align-items: flex-start; gap: 0.7rem; width: 100%; padding: 0.6rem 0.5rem; margin: 0 -0.5rem; border: none; background: none; border-radius: 12px; text-align: left; font: inherit; color: inherit; cursor: pointer; box-sizing: content-box; }
  .upd:hover { background: var(--surface-sunken); }
  .upd-icon { width: 32px; height: 32px; border-radius: 50%; display: flex; align-items: center; justify-content: center; background: var(--surface-sunken); color: var(--text-muted); flex-shrink: 0; position: relative; }
  .upd.unread .upd-icon { background: var(--color-primary-soft); color: var(--color-primary); }
  .upd.unread .upd-icon::after { content: ''; position: absolute; top: -1px; right: -1px; width: 9px; height: 9px; border-radius: 50%; background: var(--color-primary); border: 2px solid var(--surface-card); }
  .upd .row-text strong { font-size: 0.88rem; font-weight: 600; }
  .upd.unread .row-text strong { font-weight: 800; }
  .upd .msg { -webkit-line-clamp: 2; }
  .time { flex-shrink: 0; font-size: 0.75rem; color: var(--text-subtle); white-space: nowrap; padding-top: 2px; }

  .listing { display: flex; flex-direction: column; gap: 0.35rem; padding: 0.7rem 0; border-top: 1px solid var(--border-subtle); text-decoration: none; color: inherit; }
  .listing:first-of-type { border-top: none; padding-top: 0.2rem; }
  .listing:hover strong { color: var(--color-primary); }
  .l-top { display: flex; justify-content: space-between; gap: 0.6rem; align-items: baseline; }
  .l-top strong { font-size: 0.92rem; color: var(--text-heading); min-width: 0; overflow-wrap: anywhere; }
  .l-top b { font-size: 0.88rem; color: var(--color-primary); white-space: nowrap; }
  .stats { display: flex; gap: 0.85rem; flex-wrap: wrap; align-items: center; font-size: 0.8rem; color: var(--text-muted); }
  .stats > span { display: inline-flex; align-items: center; gap: 4px; }
  .stats em { font-style: normal; margin-left: 4px; padding: 0 6px; border-radius: 999px; background: var(--color-blue-soft); color: var(--color-blue-text); font-weight: 700; font-size: 0.72rem; }
  .tag { padding: 1px 8px; border-radius: 999px; background: var(--color-amber-soft); color: var(--color-amber-text); font-weight: 700; font-size: 0.72rem; }

  .plotstats { display: flex; gap: 0.9rem; flex-wrap: wrap; font-size: 0.82rem; color: var(--text-muted); margin-bottom: 0.3rem; }
  .plotstats span { display: inline-flex; align-items: center; gap: 4px; }
  .plotstats b { color: var(--text-heading); }
  .status { flex-shrink: 0; padding: 0.22rem 0.65rem; border-radius: 999px; font-size: 0.74rem; font-weight: 700; white-space: nowrap; }
  .status.ok { background: var(--color-success-soft); color: var(--color-success-text); }
  .status.wait { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .status.bad { background: var(--color-error-soft); color: var(--color-error-text); }
  .muted { color: var(--text-muted); }
  .small { font-size: 0.78rem; }
  .empty { margin: 0 0 0.75rem; font-size: 0.88rem; color: var(--text-muted); }
  :global(.chev) { color: var(--text-subtle); flex-shrink: 0; }
  .work { padding-top: 0.6rem; padding-bottom: 0.6rem; }

  .fresh-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; }
  .fcard { display: flex; flex-direction: column; padding: 0; overflow: hidden; text-decoration: none; color: inherit; }
  .fcard:hover { outline: 2px solid var(--color-primary-soft); }
  .fcard img, .fcard .ph { width: 100%; height: 130px; object-fit: cover; background: var(--surface-sunken); display: flex; align-items: center; justify-content: center; color: var(--text-muted); }
  .fbody { display: flex; flex-direction: column; gap: 2px; padding: 0.75rem 0.9rem 0.9rem; min-width: 0; }
  .ftype { font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--color-success-text); }
  .fbody b { font-size: 1.05rem; color: var(--text-heading); }
  .fbody strong { font-size: 0.88rem; font-weight: 600; color: var(--text-heading); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .fbody small { font-size: 0.78rem; color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.6rem 1.1rem; border-radius: 999px; border: none; font: inherit; font-weight: 700; cursor: pointer; text-decoration: none; }
  .btn.small { padding: 0.45rem 0.95rem; font-size: 0.85rem; }
  .btn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .error-card { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
  .error-card p { margin: 0; }

  @media (max-width: 1024px) {
    .grid { grid-template-columns: 1fr; }
    .fresh-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 6rem; }
    .hero { padding: 1.2rem; }
    h1 { font-size: 1.55rem; }
    .quick { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; margin: 0 -1.2rem; padding: 0.2rem 1.2rem 0.4rem; width: calc(100% + 2.4rem); }
    .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.7rem; }
    .kpi { padding: 0.9rem; gap: 0.6rem; }
    .kpi-icon { width: 36px; height: 36px; }
    .kpi-text strong { font-size: 1.35rem; }
    .cta { padding: 0.35rem 0.7rem; }
    .upd { flex-wrap: wrap; }
    .upd .row-text { flex-basis: calc(100% - 50px); }
    .time { order: 3; padding: 0 0 0 calc(32px + 0.7rem); }
    .need { flex-wrap: wrap; }
    .need .row-text { flex-basis: calc(100% - 56px); }
    .need .cta { margin-left: calc(40px + 0.75rem); }
    .fresh-grid { display: flex; overflow-x: auto; scroll-snap-type: x mandatory; scrollbar-width: none; margin: 0 -1rem; padding: 0.2rem 1rem 0.6rem; }
    .fcard { flex: 0 0 72%; scroll-snap-align: start; }
  }
</style>
