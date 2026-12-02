<script lang="ts">
  // Citizen dashboard: soft canvas, borderless rounded cards, pill tabs,
  // headline numbers, and skeleton placeholders while loading.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import {
    MapPin, ShieldCheck, ArrowLeftRight, Heart, ChevronRight, Plus, Store,
    FileText, LifeBuoy, BellRing, CheckCircle2, Clock, CalendarDays
  } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';

  const API = 'http://localhost:5000';

  const STATUS_LABELS: Record<string, string> = {
    pending: 'Pending', approve: 'Approved', approved: 'Approved', verified: 'Verified',
    reject: 'Rejected', rejected: 'Rejected', disputed: 'Disputed',
  };
  const APPROVED = ['approve', 'approved', 'verified'];
  const CLOSED_TX = ['completed', 'cancelled', 'rejected'];

  let isLoading = $state(true);
  let loadError = $state('');
  let me: any = $state(null);
  let parcels: any[] = $state([]);
  let transactions: any[] = $state([]);
  let savedCount = $state(0);
  let activity: any[] = $state([]);

  let verifiedCount = $derived(parcels.filter((p) => APPROVED.includes(p.status)).length);
  let pendingPlots = $derived(parcels.filter((p) => p.status === 'pending').length);
  let openDeals = $derived(transactions.filter((t) => !CLOSED_TX.includes(t.status)));
  let needsMe = $derived(openDeals.filter((t) => waitingOnMe(t)));

  function headers() {
    return { Authorization: `Bearer ${localStorage.getItem('token')}` };
  }

  function waitingOnMe(t: any) {
    if (!me) return false;
    if (t.buyer_id === me.id && t.buyer_approval_status === 'pending') return true;
    if (t.witness_id === me.id && t.witness_approval_status === 'pending') return true;
    if (t.chief_id === me.id && t.chief_approval_status === 'pending') return true;
    return false;
  }

  async function getJson(path: string, fallback: any) {
    try {
      const res = await fetch(`${API}${path}`, { headers: headers() });
      return res.ok ? await res.json() : fallback;
    } catch {
      return fallback;
    }
  }

  async function load() {
    isLoading = true;
    loadError = '';
    const user = await getJson('/api/user/me', null);
    if (!user) {
      loadError = 'We could not load your dashboard. Check your connection and try again.';
      isLoading = false;
      return;
    }
    if (user.is_superuser) { localStorage.setItem('user', JSON.stringify(user)); goto('/dashboard/admin'); return; }
    if (user.role === 'official') { goto('/dashboard/official'); return; }
    if (user.role === 'chief') { goto('/dashboard/chief'); return; }
    me = user;

    const [p, t, favs, summary] = await Promise.all([
      getJson('/api/parcels', []),
      getJson('/api/transactions/my', []),
      getJson('/api/favorites/ids', []),
      getJson('/api/dashboard/summary', {}),
    ]);
    parcels = Array.isArray(p) ? p : [];
    transactions = Array.isArray(t) ? t : [];
    savedCount = Array.isArray(favs) ? favs.length : 0;
    activity = summary?.recent_activity ?? [];
    isLoading = false;
  }

  onMount(() => {
    if (!browser) return;
    if (!localStorage.getItem('token')) { goto('/login'); return; }
    load();
  });

  function plotNumber(id: string | number) {
    return String(id).replace(/^MLW-/, '');
  }

  function statusLabel(status: string) {
    return STATUS_LABELS[status] ?? (status ? status[0].toUpperCase() + status.slice(1) : 'Pending');
  }

  function statusTone(status: string) {
    if (APPROVED.includes(status)) return 'ok';
    if (['reject', 'rejected', 'disputed'].includes(status)) return 'bad';
    return 'wait';
  }

  function txTitle(t: any) {
    const plot = t.plot_name || `Plot MLW-${t.plot_id}`;
    if (me && t.seller_id === me.id) return `Selling ${plot}${t.buyer_name ? ' to ' + t.buyer_name : ''}`;
    if (me && t.buyer_id === me.id) return `Buying ${plot}${t.seller_name ? ' from ' + t.seller_name : ''}`;
    if (me && t.witness_id === me.id) return `Witness for ${plot}`;
    return plot;
  }

  function txStep(t: any) {
    if (waitingOnMe(t)) return 'Waiting for your approval';
    if (t.status === 'pending_buyer') return 'Waiting for the buyer';
    return 'Waiting for witness and chief';
  }

  function today() {
    return new Date().toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
  }

  function timeAgo(iso: string) {
    if (!iso) return '';
    const mins = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return 'just now';
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    return `${Math.floor(hrs / 24)}d ago`;
  }

  const tabs = [
    { label: 'Overview', href: '/dashboard' },
    { label: 'My plots', href: '/my-plots' },
    { label: 'Transactions', href: '/transactions' },
    { label: 'Saved', href: '/saved' },
  ];

  const quickActions = [
    { label: 'Register land', desc: 'Add a new plot', href: '/register-land', icon: Plus },
    { label: 'Sell or lease', desc: 'List a plot', href: '/sell-or-lease', icon: Store },
    { label: 'Certificates', desc: 'Your documents', href: '/certificates', icon: FileText },
    { label: 'Get help', desc: 'Support', href: '/support', icon: LifeBuoy },
  ];
</script>

<svelte:head>
  <title>Dashboard · LandLock</title>
</svelte:head>

<Navbar userType="citizen" activeLink="/dashboard" userName={me?.full_name || ''} userRole="Landowner" />

<div class="canvas">
  <div class="wrap">
    <!-- Top row: pill tabs + date -->
    <div class="toprow">
      <nav class="pills" aria-label="Dashboard sections">
        {#each tabs as tab}
          <a class="pill" class:active={tab.href === '/dashboard'} href={tab.href}>{tab.label}</a>
        {/each}
      </nav>
      <span class="date-pill"><CalendarDays size={16} /> {today()}</span>
    </div>

    {#if loadError}
      <section class="card error-card">
        <p>{loadError}</p>
        <button class="btn primary" onclick={load}>Try again</button>
      </section>
    {:else}
      <!-- Headline numbers -->
      <section class="kpis" aria-label="Summary">
        {#if isLoading}
          {#each Array(4) as _}
            <div class="card kpi">
              <Skeleton width="44px" height="44px" radius="14px" />
              <div class="kpi-text">
                <Skeleton width="48px" height="1.75rem" />
                <Skeleton width="90px" height="0.875rem" style="margin-top: 0.5rem;" />
              </div>
            </div>
          {/each}
        {:else}
          <a class="card kpi alert" class:calm={needsMe.length === 0} href="/transactions">
            <span class="kpi-icon">{#if needsMe.length}<BellRing size={22} />{:else}<CheckCircle2 size={22} />{/if}</span>
            <span class="kpi-text">
              <strong>{needsMe.length}</strong>
              <span>{needsMe.length === 1 ? 'thing needs you' : needsMe.length ? 'things need you' : 'All caught up'}</span>
            </span>
            {#if needsMe.length}<ChevronRight size={20} class="kpi-go" />{/if}
          </a>
          <a class="card kpi" href="/my-plots">
            <span class="kpi-icon green"><MapPin size={22} /></span>
            <span class="kpi-text"><strong>{parcels.length}</strong><span>Plots owned</span></span>
          </a>
          <a class="card kpi" href="/my-plots">
            <span class="kpi-icon green"><ShieldCheck size={22} /></span>
            <span class="kpi-text">
              <strong>{verifiedCount}</strong>
              <span>Approved{pendingPlots ? ` · ${pendingPlots} pending` : ''}</span>
            </span>
          </a>
          <a class="card kpi" href="/saved">
            <span class="kpi-icon green"><Heart size={22} /></span>
            <span class="kpi-text"><strong>{savedCount}</strong><span>Saved plots</span></span>
          </a>
        {/if}
      </section>

      <div class="grid">
        <div class="col">
          <!-- Needs your action / open deals -->
          <section class="card">
            <div class="card-head">
              <h2><ArrowLeftRight size={18} /> Open deals</h2>
              <a class="link" href="/transactions">See all <ChevronRight size={16} /></a>
            </div>
            {#if isLoading}
              {#each Array(2) as _}
                <div class="row">
                  <Skeleton width="40px" height="40px" radius="12px" />
                  <div class="row-text"><Skeleton width="60%" height="1rem" /><Skeleton width="40%" height="0.8rem" style="margin-top: 0.4rem;" /></div>
                </div>
              {/each}
            {:else if openDeals.length === 0}
              <p class="empty">No open sales or leases. When you sell, buy or witness a deal it shows up here.</p>
            {:else}
              {#each openDeals.slice(0, 5) as t (t.id)}
                <a class="row" class:urgent={waitingOnMe(t)} href="/transactions">
                  <span class="row-icon" class:hot={waitingOnMe(t)}><ArrowLeftRight size={18} /></span>
                  <span class="row-text">
                    <strong>{txTitle(t)}</strong>
                    <span><Clock size={13} /> {txStep(t)}</span>
                  </span>
                  {#if t.amount}<span class="amount">MK {Number(t.amount).toLocaleString()}</span>{/if}
                  <ChevronRight size={18} class="chev" />
                </a>
              {/each}
            {/if}
          </section>

          <!-- Plots -->
          <section class="card">
            <div class="card-head">
              <h2><MapPin size={18} /> Your plots</h2>
              <a class="link" href="/register-land"><Plus size={16} /> Add plot</a>
            </div>
            {#if isLoading}
              {#each Array(3) as _}
                <div class="row">
                  <Skeleton width="40px" height="40px" radius="12px" />
                  <div class="row-text"><Skeleton width="50%" height="1rem" /><Skeleton width="30%" height="0.8rem" style="margin-top: 0.4rem;" /></div>
                  <Skeleton width="72px" height="1.5rem" radius="999px" />
                </div>
              {/each}
            {:else if parcels.length === 0}
              <div class="empty center">
                <p>You haven't registered any land yet.</p>
                <a class="btn primary" href="/register-land">Register your first plot</a>
              </div>
            {:else}
              {#each parcels.slice(0, 6) as p (p.id)}
                <a class="row" href={`/my-plots/${plotNumber(p.id)}`}>
                  <span class="row-icon"><MapPin size={18} /></span>
                  <span class="row-text">
                    <strong>{p.plot_name || p.location || 'Unnamed plot'}</strong>
                    <span>{p.id}</span>
                  </span>
                  <span class="status {statusTone(p.status)}">{statusLabel(p.status)}</span>
                </a>
              {/each}
              {#if parcels.length > 6}
                <a class="more" href="/my-plots">See all {parcels.length} plots</a>
              {/if}
            {/if}
          </section>
        </div>

        <aside class="col">
          <section class="card">
            <div class="card-head"><h2>Quick actions</h2></div>
            <div class="actions">
              {#each quickActions as a}
                <a class="action" href={a.href}>
                  <span class="action-icon"><a.icon size={20} /></span>
                  <strong>{a.label}</strong>
                  <span>{a.desc}</span>
                </a>
              {/each}
            </div>
          </section>

          <section class="card">
            <div class="card-head"><h2>Recent activity</h2></div>
            {#if isLoading}
              {#each Array(3) as _}
                <div class="act"><Skeleton width="10px" height="10px" circle /><Skeleton width="70%" height="0.9rem" /></div>
              {/each}
            {:else if activity.length === 0}
              <p class="empty">Nothing yet.</p>
            {:else}
              {#each activity as item, i (i)}
                <div class="act">
                  <span class="dot" class:blue={item.type !== 'plot_registered'}></span>
                  <span class="act-text">{item.title || item.type}</span>
                  <span class="act-time">{timeAgo(item.created_at)}</span>
                </div>
              {/each}
            {/if}
          </section>
        </aside>
      </div>
    {/if}
  </div>
</div>

<style>
  :global(body:has(.canvas)) { background: var(--surface-canvas); }
  .canvas { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 1240px; margin: 0 auto; padding: 1.25rem 1.5rem 3rem; }

  .toprow { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
  .pills { display: flex; gap: 0.5rem; overflow-x: auto; scrollbar-width: none; }
  .pill { padding: 0.55rem 1.1rem; border-radius: var(--radius-pill); background: var(--surface-card); color: var(--text-primary); font-weight: 600; font-size: 0.9rem; text-decoration: none; white-space: nowrap; }
  .pill:hover { background: var(--color-primary-soft); }
  .pill.active { background: var(--color-primary); color: var(--text-on-primary); }
  .date-pill { display: inline-flex; align-items: center; gap: 6px; padding: 0.55rem 1rem; border-radius: var(--radius-pill); background: var(--surface-card); color: var(--text-muted); font-size: 0.875rem; font-weight: 600; }


  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; }

  .kpis { margin-top: 1.25rem; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; margin-bottom: 1rem; }
  .kpi { display: flex; align-items: center; gap: 0.875rem; text-decoration: none; color: inherit; position: relative; transition: transform 0.15s; }
  .kpi:hover { transform: translateY(-2px); }
  .kpi-icon { width: 44px; height: 44px; border-radius: 14px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; background: rgba(255,255,255,0.18); }
  .kpi-icon.green { background: var(--color-primary-soft); color: var(--color-primary); }
  .kpi-text { display: flex; flex-direction: column; min-width: 0; }
  .kpi-text strong { font-size: 1.75rem; line-height: 1.1; font-weight: 700; }
  .kpi-text span { font-size: 0.875rem; color: var(--text-muted); }
  .kpi.alert { background: var(--color-danger); color: var(--text-on-primary); }
  .kpi.alert .kpi-text span { color: rgba(255,255,255,0.9); }
  .kpi.alert.calm { background: var(--color-primary); }
  .kpi :global(.kpi-go) { margin-left: auto; }

  .grid { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 1rem; align-items: start; }
  .col { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }

  .card-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 0.75rem; }
  .card-head h2 { display: flex; align-items: center; gap: 0.5rem; font-size: 1.0625rem; font-weight: 700; margin: 0; }
  .link { display: inline-flex; align-items: center; gap: 2px; font-size: 0.875rem; font-weight: 600; color: var(--color-primary); text-decoration: none; }

  .row { display: flex; align-items: center; gap: 0.875rem; padding: 0.75rem; margin: 0 -0.75rem; border-radius: 14px; text-decoration: none; color: inherit; }
  a.row:hover { background: var(--surface-muted); }
  .row.urgent { background: var(--color-danger-soft); }
  .row-icon { width: 40px; height: 40px; border-radius: 12px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); flex-shrink: 0; }
  .row-icon.hot { background: var(--color-danger); color: var(--text-on-primary); }
  .row-text { display: flex; flex-direction: column; min-width: 0; flex: 1; }
  .row-text strong { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row-text span { display: inline-flex; align-items: center; gap: 4px; font-size: 0.8125rem; color: var(--text-muted); }
  .amount { font-weight: 700; color: var(--color-primary); white-space: nowrap; }
  .row :global(.chev) { color: #9AA3AD; flex-shrink: 0; }
  .status { font-size: 0.75rem; font-weight: 700; padding: 0.3rem 0.7rem; border-radius: var(--radius-pill); white-space: nowrap; }
  .status.ok { background: var(--color-primary-soft); color: var(--color-primary); }
  .status.wait { background: var(--color-warning-soft); color: var(--color-amber-text); }
  .status.bad { background: var(--color-danger-soft); color: var(--color-danger); }
  .more { display: block; text-align: center; margin-top: 0.5rem; font-weight: 600; font-size: 0.875rem; color: var(--color-primary); text-decoration: none; }

  .empty { color: var(--text-muted); font-size: 0.9375rem; margin: 0.25rem 0; }
  .empty.center { text-align: center; padding: 1rem 0; display: flex; flex-direction: column; align-items: center; gap: 0.75rem; }
  .error-card { margin-top: 1.5rem; display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }

  .actions { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }
  .action { display: flex; flex-direction: column; gap: 2px; padding: 0.875rem; border-radius: 16px; background: var(--surface-muted); text-decoration: none; color: inherit; transition: background 0.15s; }
  .action:hover { background: var(--color-primary-soft); }
  .action-icon { width: 36px; height: 36px; border-radius: 12px; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; margin-bottom: 0.375rem; }
  .action strong { font-size: 0.9375rem; }
  .action span:last-child { font-size: 0.8125rem; color: var(--text-muted); }

  .act { display: flex; align-items: center; gap: 0.625rem; padding: 0.5rem 0; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--color-primary); flex-shrink: 0; }
  .dot.blue { background: var(--color-info); }
  .act-text { flex: 1; font-size: 0.875rem; min-width: 0; }
  .act-time { font-size: 0.75rem; color: var(--text-muted); white-space: nowrap; }

  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.65rem 1.1rem; border-radius: var(--radius-pill); border: none; font-weight: 600; cursor: pointer; text-decoration: none; }
  .btn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .btn.primary:hover { background: var(--color-primary-hover); }

  @media (max-width: 1024px) {
    .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .grid { grid-template-columns: 1fr; }
  }
  @media (max-width: 600px) {
    .wrap { padding: 1rem 1rem 2rem; }
    .kpi { padding: 1rem; }
    .kpi-text strong { font-size: 1.4rem; }
    .date-pill { display: none; }
  }
</style>
