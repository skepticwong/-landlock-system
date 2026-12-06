<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { ClipboardList, CheckCircle2, Home, BarChart3, AlertTriangle, ChevronRight, ArrowLeftRight, Clock, ShieldCheck, FileText } from 'lucide-svelte';
  import StaffShell from '$lib/components/StaffShell.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';

  const API = 'http://localhost:5000';

  let currentUser: any = null;
  let stats = { pending_claims: 0, verified_this_month: 0, total_households: 0, registration_rate: 0, pending_transactions: 0 };
  let pending: any[] = [];
  let recentActivity: any[] = [];
  let isLoading = true;

  const authHeaders = () => ({ Authorization: `Bearer ${localStorage.getItem('token')}` });

  async function getJson(path: string, fallback: any) {
    try {
      const r = await fetch(`${API}${path}`, { headers: authHeaders() });
      return r.ok ? await r.json() : fallback;
    } catch {
      return fallback;
    }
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

  const quickActions = [
    { href: '/dashboard/chief/pending', label: 'Review claims', desc: 'Verify or reject', icon: ClipboardList },
    { href: '/transactions/approvals', label: 'Sales to witness', desc: 'Approve transfers', icon: ArrowLeftRight },
    { href: '/dashboard/chief/disputed', label: 'Disputes', desc: 'Claims in conflict', icon: AlertTriangle },
    { href: '/dashboard/chief/reports', label: 'Reports', desc: 'Village summary', icon: FileText }
  ];

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    const me = await getJson('/api/user/me', null);
    if (!me) return goto('/login');
    currentUser = me;
    [stats, pending, recentActivity] = await Promise.all([
      getJson('/api/chief/dashboard-stats', stats),
      getJson('/api/chief/pending-claims', []),
      getJson('/api/chief/recent-activity', [])
    ]);
    isLoading = false;
  });
</script>

<svelte:head><title>Chief dashboard - LandLock</title></svelte:head>

<StaffShell kit role="chief" active="/dashboard/chief" userName={currentUser?.full_name} counts={{ '/dashboard/chief/pending': stats.pending_claims }}>
  <section class="kpis" aria-label="Summary">
    {#if isLoading}
      {#each Array(4) as _}
        <div class="card kpi">
          <Skeleton width="44px" height="44px" radius="14px" />
          <div class="kpi-text"><Skeleton width="48px" height="1.75rem" /><Skeleton width="90px" height="0.875rem" style="margin-top: 0.5rem;" /></div>
        </div>
      {/each}
    {:else}
      <a class="card kpi hero" class:hot={stats.pending_claims > 0} href="/dashboard/chief/pending">
        <span class="kpi-icon">{#if stats.pending_claims}<ClipboardList size={22} />{:else}<CheckCircle2 size={22} />{/if}</span>
        <span class="kpi-text">
          <strong>{stats.pending_claims}</strong>
          <span>{stats.pending_claims === 1 ? 'claim to review' : stats.pending_claims ? 'claims to review' : 'All caught up'}</span>
        </span>
      </a>
      <a class="card kpi" href="/dashboard/chief/verified">
        <span class="kpi-icon"><ShieldCheck size={22} /></span>
        <span class="kpi-text"><strong>{stats.verified_this_month}</strong><span>Verified this month</span></span>
      </a>
      <div class="card kpi">
        <span class="kpi-icon"><Home size={22} /></span>
        <span class="kpi-text"><strong>{stats.total_households}</strong><span>Households</span></span>
      </div>
      <a class="card kpi" href="/dashboard/chief/reports">
        <span class="kpi-icon"><BarChart3 size={22} /></span>
        <span class="kpi-text"><strong>{stats.registration_rate}%</strong><span>Registration rate</span></span>
      </a>
    {/if}
  </section>

  <div class="grid2">
    <div class="col">
      <section class="card">
        <div class="card-head">
          <h2><ClipboardList size={18} /> Waiting for you</h2>
          <a class="link" href="/dashboard/chief/pending">See all <ChevronRight size={16} /></a>
        </div>
        {#if isLoading}
          {#each Array(3) as _}
            <div class="row">
              <Skeleton width="40px" height="40px" radius="12px" />
              <div class="row-text"><Skeleton width="55%" height="1rem" /><Skeleton width="35%" height="0.8rem" style="margin-top: 0.4rem;" /></div>
            </div>
          {/each}
        {:else if pending.length === 0}
          <p class="empty">No land claims are waiting. New claims from your area show up here.</p>
        {:else}
          {#each pending.slice(0, 5) as p (p.id)}
            <a class="row" href={`/dashboard/chief/pending/${p.id}`}>
              <span class="row-icon warn">{(p.owner_name || p.plot_name || '?').charAt(0).toUpperCase()}</span>
              <span class="row-text">
                <strong>{p.plot_name || `Claim ${p.id}`}</strong>
                <span>{p.owner_name || 'Unknown claimant'} · {p.village || p.traditional_authority || p.district || 'Location not given'}</span>
              </span>
              <span class="row-meta"><Clock size={13} /> {timeAgo(p.created_at)}</span>
              <ChevronRight size={18} class="chev" />
            </a>
          {/each}
        {/if}
      </section>

      <section class="card">
        <div class="card-head"><h2><Clock size={18} /> Recent activity</h2></div>
        {#if isLoading}
          {#each Array(3) as _}
            <div class="act"><Skeleton width="10px" height="10px" circle /><Skeleton width="70%" height="0.9rem" /></div>
          {/each}
        {:else if recentActivity.length === 0}
          <p class="empty">Nothing has happened in your area yet.</p>
        {:else}
          {#each recentActivity as a, i (i)}
            <a class="act" href={`/dashboard/chief/pending/${a.plot_id}`}>
              <span class="dot" class:wait={a.status === 'pending'} class:bad={a.status === 'disputed'}></span>
              <span class="act-text"><strong>{a.owner_name}</strong> {a.status === 'pending' ? 'submitted a claim for' : a.status === 'disputed' ? 'has a disputed claim on' : 'has a verified claim for'} {a.plot_name}</span>
              <span class="act-time">{timeAgo(a.created_at)}</span>
            </a>
          {/each}
        {/if}
      </section>
    </div>

    <aside class="col">
      <section class="card">
        <div class="card-head"><h2>Quick actions</h2></div>
        <div class="actions">
          {#each quickActions as a}
            <a class="action" href={a.href}>
              <span class="action-icon"><svelte:component this={a.icon} size={20} /></span>
              <strong>{a.label}</strong>
              <span>{a.desc}</span>
            </a>
          {/each}
        </div>
      </section>

      {#if !isLoading && stats.pending_transactions > 0}
        <a class="card sales" href="/transactions/approvals">
          <span class="row-icon"><ArrowLeftRight size={18} /></span>
          <span class="row-text">
            <strong>{stats.pending_transactions} sale{stats.pending_transactions === 1 ? '' : 's'} need your approval</strong>
            <span>Witness and approve land transfers</span>
          </span>
          <ChevronRight size={18} class="chev" />
        </a>
      {/if}
    </aside>
  </div>
</StaffShell>

<style>
  .actions { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }
  .action { display: flex; flex-direction: column; gap: 2px; padding: 0.875rem; border-radius: 16px; background: var(--surface-muted); text-decoration: none; color: inherit; transition: background 0.15s; }
  .action:hover { background: var(--color-primary-soft); }
  .action-icon { width: 36px; height: 36px; border-radius: 12px; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; margin-bottom: 0.375rem; }
  .action strong { font-size: 0.9375rem; color: var(--text-heading); }
  .action span:last-child { font-size: 0.8125rem; color: var(--text-muted); }

  .act { display: flex; align-items: center; gap: 0.625rem; padding: 0.5rem 0; text-decoration: none; color: inherit; }
  .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--color-primary); flex-shrink: 0; }
  .dot.wait { background: var(--color-amber); }
  .dot.bad { background: var(--color-danger); }
  .act-text { flex: 1; font-size: 0.875rem; min-width: 0; color: var(--text-body); }
  .act-text strong { color: var(--text-heading); }
  .act-time { font-size: 0.75rem; color: var(--text-muted); white-space: nowrap; }

  .sales { display: flex; align-items: center; gap: 0.875rem; text-decoration: none; color: inherit; }
  .sales:hover { background: var(--color-primary-soft); }
</style>
