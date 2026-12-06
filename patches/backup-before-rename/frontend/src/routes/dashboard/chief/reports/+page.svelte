<script lang="ts">
  import { onMount } from 'svelte';
  import { browser } from '$app/environment';
  import { BarChart3, Clock, ShieldCheck, Home, AlertTriangle, Printer } from 'lucide-svelte';
  import StaffShell from '$lib/components/StaffShell.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';

  const API = 'http://localhost:5000';
  let stats = { pending_claims: 0, verified_this_month: 0, total_households: 0, registration_rate: 0 };
  let verifiedTotal = 0;
  let disputedTotal = 0;
  let loading = true;
  let error = '';

  async function getJson(path: string) {
    const r = await fetch(`${API}${path}`, { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } });
    if (!r.ok) throw new Error('Could not load reports');
    return r.json();
  }

  async function loadReports() {
    try {
      const [s, v, d] = await Promise.all([
        getJson('/api/chief/dashboard-stats'),
        getJson('/api/chief/verified-claims'),
        getJson('/api/chief/disputed-claims')
      ]);
      stats = s;
      verifiedTotal = v.length;
      disputedTotal = d.length;
    } catch (err) {
      error = err instanceof Error ? err.message : 'Could not load reports';
    } finally {
      loading = false;
    }
  }

  $: total = stats.pending_claims + verifiedTotal + disputedTotal;
  $: bars = [
    { label: 'Verified', value: verifiedTotal, tone: 'ok' },
    { label: 'Pending', value: stats.pending_claims, tone: 'wait' },
    { label: 'Disputed', value: disputedTotal, tone: 'bad' }
  ];
  const pct = (n: number) => (total ? Math.round((n / total) * 100) : 0);
  $: rate = Math.max(0, Math.min(100, Number(stats.registration_rate) || 0));

  onMount(() => { if (browser) loadReports(); });
</script>

<svelte:head><title>Village reports - LandLock</title></svelte:head>

<StaffShell kit role="chief" active="/dashboard/chief/reports" title="Village reports" subtitle="How land registration is going in your area">
  <svelte:fragment slot="actions">
    <button class="pbtn" type="button" on:click={() => window.print()}><Printer size={16} /> Print</button>
  </svelte:fragment>

  {#if error}<p class="error-text">{error}</p>{/if}

  <section class="kpis">
    {#if loading}
      {#each Array(4) as _}
        <div class="card kpi"><Skeleton width="44px" height="44px" radius="14px" /><div class="kpi-text"><Skeleton width="48px" height="1.75rem" /><Skeleton width="90px" height="0.875rem" style="margin-top: 0.5rem;" /></div></div>
      {/each}
    {:else}
      <div class="card kpi"><span class="kpi-icon"><Clock size={22} /></span><span class="kpi-text"><strong>{stats.pending_claims}</strong><span>Pending claims</span></span></div>
      <div class="card kpi"><span class="kpi-icon"><ShieldCheck size={22} /></span><span class="kpi-text"><strong>{stats.verified_this_month}</strong><span>Verified this month</span></span></div>
      <div class="card kpi"><span class="kpi-icon"><Home size={22} /></span><span class="kpi-text"><strong>{stats.total_households}</strong><span>Households</span></span></div>
      <div class="card kpi"><span class="kpi-icon"><AlertTriangle size={22} /></span><span class="kpi-text"><strong>{disputedTotal}</strong><span>Open disputes</span></span></div>
    {/if}
  </section>

  <div class="two">
    <section class="card">
      <div class="card-head"><h2><BarChart3 size={18} /> Registration rate</h2></div>
      <div class="rate">
        <strong>{loading ? '–' : `${rate}%`}</strong>
        <span>of households have registered land</span>
      </div>
      <div class="track"><div class="fill" style="width: {loading ? 0 : rate}%"></div></div>
    </section>

    <section class="card">
      <div class="card-head"><h2>Claims by status</h2><span class="row-meta">{total} in total</span></div>
      {#each bars as b}
        <div class="bar">
          <span class="bar-label">{b.label}</span>
          <div class="track"><div class="fill {b.tone}" style="width: {loading ? 0 : pct(b.value)}%"></div></div>
          <span class="bar-num">{b.value}</span>
        </div>
      {/each}
    </section>
  </div>
</StaffShell>

<style>
  .two { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
  .rate strong { display: block; font-size: 2.5rem; font-weight: 800; color: var(--color-primary); line-height: 1.1; }
  .rate span { color: var(--text-muted); font-size: 0.9rem; }
  .track { height: 12px; border-radius: 999px; background: var(--surface-sunken); overflow: hidden; margin-top: 1rem; flex: 1; }
  .fill { height: 100%; border-radius: 999px; background: var(--color-primary); transition: width 0.6s ease; }
  .fill.wait { background: var(--color-amber); }
  .fill.bad { background: var(--color-danger); }
  .bar { display: flex; align-items: center; gap: 0.75rem; padding: 0.5rem 0; }
  .bar .track { margin-top: 0; }
  .bar-label { width: 72px; font-size: 0.875rem; font-weight: 600; color: var(--text-body); }
  .bar-num { width: 32px; text-align: right; font-weight: 700; color: var(--text-heading); }
  @media (max-width: 760px) { .two { grid-template-columns: 1fr; } }
</style>
