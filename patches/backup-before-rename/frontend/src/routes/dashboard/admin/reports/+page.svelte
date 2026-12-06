<script lang="ts">
  // Reported listings (FR-7.3): people flag a listing, an admin looks at it
  // and either takes it off the marketplace or keeps it up.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { Flag, Trash2, Check, ExternalLink, Inbox } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import { getMe } from '$lib/settings.js';
  import { adminReports, decideReport } from '$lib/trust.js';

  const TABS = [
    { key: 'open', label: 'Waiting' },
    { key: 'actioned', label: 'Taken down' },
    { key: 'dismissed', label: 'Kept up' }
  ];

  let tab = 'open';
  let reports: any[] = [];
  let counts: Record<string, number> = { open: 0, actioned: 0, dismissed: 0 };
  let notes: Record<number, string> = {};
  let busy: number | null = null;
  let loading = true;

  const mk = (v: any) => (v ? `MK ${Number(v).toLocaleString()}` : 'Price on request');
  const when = (s: string) => (s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '');

  async function load() {
    loading = true;
    try {
      const body = await adminReports(tab);
      reports = body.reports;
      counts = body.counts;
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      loading = false;
    }
  }

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    try {
      const me = await getMe();
      if (!me.is_superuser) return goto('/dashboard');
    } catch {
      return goto('/login');
    }
    load();
  });

  function pick(key: string) {
    if (tab === key) return;
    tab = key;
    load();
  }

  async function decide(r: any, action: 'dismiss' | 'remove_listing') {
    if (action === 'remove_listing') {
      const ok = await confirmDialog(
        `“${r.title || 'This listing'}” will leave the marketplace and ${r.owner_name || 'the owner'} will be told why. Other reports on it close too.`,
        { title: 'Take this listing down?', confirmText: 'Take it down', danger: true }
      );
      if (!ok) return;
    }
    busy = r.id;
    try {
      await decideReport(r.id, action, notes[r.id] || '');
      showToast('success', action === 'remove_listing' ? 'Listing taken down' : 'Listing kept up');
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      busy = null;
    }
  }
</script>

<svelte:head><title>Reported listings · LandLock</title></svelte:head>

<div class="page">
  <Navbar userType="admin" activeLink="/dashboard/admin/reports" userName="Administrator" />
  <main class="wrap">
    <header class="head">
      <h1>Reported listings</h1>
      <p>Listings people flagged as wrong or unsafe. Look at each one, then take it down or keep it up.</p>
    </header>

    <div class="tabs" role="tablist">
      {#each TABS as t}
        <button type="button" role="tab" aria-selected={tab === t.key} class:on={tab === t.key} on:click={() => pick(t.key)}>
          {t.label} <span class="n">{counts[t.key] ?? 0}</span>
        </button>
      {/each}
    </div>

    {#if loading}
      <div class="card sk"><Skeleton width="45%" height="1.1rem" /><Skeleton height="0.9rem" /><Skeleton width="70%" height="0.9rem" /></div>
    {:else if !reports.length}
      <div class="card empty">
        <span class="eicon"><Inbox size={22} /></span>
        <strong>{tab === 'open' ? 'Nothing waiting' : 'Nothing here yet'}</strong>
        <p>{tab === 'open' ? 'When someone reports a listing it shows up here.' : 'Reports you settle are kept here.'}</p>
      </div>
    {:else}
      {#each reports as r (r.id)}
        <article class="card report">
          <div class="top">
            <span class="ricon"><Flag size={16} /></span>
            <div class="what">
              <strong>{r.reason_label}</strong>
              <span class="sub">Reported {when(r.created_at)} by {r.reporter_name || 'a user'}{#if r.reports_on_listing > 1}{' · '}<b class="many">{r.reports_on_listing} reports on this listing</b>{/if}</span>
            </div>
          </div>

          {#if r.details}<blockquote>{r.details}</blockquote>{/if}

          <div class="listing">
            <div class="lmain">
              <strong>{r.title || 'Untitled listing'}</strong>
              <span class="sub">{mk(r.asking_price)}{' · '}Owner: {r.owner_name || 'Unknown'}</span>
            </div>
            <span class="pill" class:gone={r.listing_status !== 'active'}>{r.listing_status === 'active' ? 'Live' : r.listing_status || 'Gone'}</span>
            {#if r.plot_id}<a class="see" href={`/plots/${r.plot_id}`} target="_blank" rel="noopener">See it <ExternalLink size={13} /></a>{/if}
          </div>

          {#if r.status === 'open'}
            <label class="note">
              <span>Note for the owner and the reporter (optional)</span>
              <input type="text" maxlength="500" placeholder="e.g. Seller could not show a title deed" bind:value={notes[r.id]} />
            </label>
            <div class="actions">
              <button type="button" class="btn ghost" disabled={busy === r.id} on:click={() => decide(r, 'dismiss')}><Check size={15} /> Keep it up</button>
              <button type="button" class="btn danger" disabled={busy === r.id} on:click={() => decide(r, 'remove_listing')}><Trash2 size={15} /> Take down listing</button>
            </div>
          {:else}
            <p class="done">{r.status === 'actioned' ? 'Taken down' : 'Kept up'} {when(r.reviewed_at)}{#if r.admin_note}{' · '}“{r.admin_note}”{/if}</p>
          {/if}
        </article>
      {/each}
    {/if}
  </main>
</div>

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 860px; margin: 0 auto; padding: 1.5rem 1rem 5rem; display: flex; flex-direction: column; gap: 1rem; }
  .head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .head p { margin: 0.25rem 0 0; color: var(--text-muted); }
  .tabs { display: flex; gap: 0.4rem; flex-wrap: wrap; }
  .tabs button { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); border-radius: 999px; padding: 0.45rem 0.9rem; font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; }
  .tabs button.on { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .n { font-size: 0.75rem; font-weight: 700; padding: 1px 7px; border-radius: 999px; background: var(--surface-sunken); color: var(--text-muted); }
  .tabs button.on .n { background: rgba(255, 255, 255, 0.22); color: inherit; }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.1rem 1.2rem; min-width: 0; }
  .sk { display: flex; flex-direction: column; gap: 0.6rem; }
  .empty { text-align: center; padding: 2.5rem 1rem; display: flex; flex-direction: column; align-items: center; gap: 0.3rem; }
  .empty p { margin: 0; color: var(--text-muted); }
  .eicon { width: 44px; height: 44px; border-radius: 14px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); margin-bottom: 0.3rem; }
  .report { display: flex; flex-direction: column; gap: 0.8rem; }
  .top { display: flex; gap: 0.7rem; align-items: flex-start; }
  .ricon { width: 34px; height: 34px; border-radius: 11px; display: flex; align-items: center; justify-content: center; background: var(--color-error-soft); color: var(--color-error-text); flex-shrink: 0; }
  .what { display: flex; flex-direction: column; min-width: 0; }
  .what strong { color: var(--text-heading); }
  .sub { color: var(--text-muted); font-size: 0.83rem; overflow-wrap: anywhere; }
  .many { color: var(--color-error-text); }
  blockquote { margin: 0; padding: 0.6rem 0.8rem; border-left: 3px solid var(--border-strong); background: var(--surface-sunken); border-radius: 0 10px 10px 0; color: var(--text-primary); font-size: 0.9rem; overflow-wrap: anywhere; }
  .listing { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; padding: 0.7rem 0.8rem; border: 1px solid var(--border-subtle); border-radius: 12px; }
  .lmain { display: flex; flex-direction: column; flex: 1 1 200px; min-width: 0; }
  .lmain strong { color: var(--text-heading); overflow-wrap: anywhere; }
  .pill { font-size: 0.75rem; font-weight: 700; padding: 2px 9px; border-radius: 999px; background: var(--color-success-soft); color: var(--color-success-text); text-transform: capitalize; }
  .pill.gone { background: var(--surface-sunken); color: var(--text-muted); }
  .see { display: inline-flex; align-items: center; gap: 3px; font-weight: 700; font-size: 0.85rem; color: var(--color-primary); text-decoration: none; }
  .note { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.83rem; font-weight: 600; color: var(--text-muted); }
  .note input { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 12px; padding: 0.6rem 0.75rem; font: inherit; font-weight: 400; background: var(--surface-card); color: var(--text-heading); }
  .note input:focus { outline: none; border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .actions { display: flex; gap: 0.5rem; justify-content: flex-end; flex-wrap: wrap; }
  .btn { display: inline-flex; align-items: center; gap: 6px; border-radius: 999px; padding: 0.55rem 1rem; font: inherit; font-weight: 700; font-size: 0.9rem; cursor: pointer; border: 1px solid transparent; }
  .btn:disabled { opacity: 0.6; cursor: default; }
  .btn.ghost { background: var(--surface-card); border-color: var(--border); color: var(--text-heading); }
  .btn.danger { background: var(--color-danger); color: #fff; }
  .done { margin: 0; font-size: 0.85rem; color: var(--text-muted); overflow-wrap: anywhere; }
  @media (max-width: 520px) {
    .actions .btn { flex: 1 1 auto; justify-content: center; }
  }
</style>
