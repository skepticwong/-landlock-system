<script lang="ts">
  // Company checks (FR-10.7): an admin opens the registration certificate
  // and verifies the company, or says what is wrong so they can fix it.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { Briefcase, FileText, Check, X, Inbox, ExternalLink } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast } from '$lib/notify';
  import { getMe } from '$lib/settings.js';
  import { adminOrgs, decideOrg, openOrgDocument } from '$lib/agents.js';

  const TABS = [
    { key: 'pending', label: 'Waiting' },
    { key: 'verified', label: 'Verified' },
    { key: 'rejected', label: 'Sent back' }
  ];

  let tab = 'pending';
  let orgs: any[] = [];
  let counts: Record<string, number> = { pending: 0, verified: 0, rejected: 0 };
  let notes: Record<number, string> = {};
  let rejecting: number | null = null;
  let busy: number | null = null;
  let loading = true;

  const when = (s: string) => (s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '');

  async function load() {
    loading = true;
    try {
      const body = await adminOrgs(tab);
      orgs = body.orgs;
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

  async function decide(o: any, action: 'verify' | 'reject') {
    if (action === 'reject' && !(notes[o.id] || '').trim()) {
      rejecting = o.id;
      showToast('info', 'Say what is wrong so they can fix it');
      return;
    }
    busy = o.id;
    try {
      await decideOrg(o.id, action, notes[o.id] || '');
      showToast('success', action === 'verify' ? `${o.name} is verified` : 'Sent back with your note');
      rejecting = null;
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      busy = null;
    }
  }

  async function viewDoc(o: any) {
    try {
      await openOrgDocument(o.id);
    } catch (err: any) {
      showToast('error', err.message);
    }
  }
</script>

<svelte:head><title>Company checks · LandLock</title></svelte:head>

<div class="page">
  <Navbar userType="admin" activeLink="/dashboard/admin/companies" userName="Administrator" />
  <main class="wrap">
    <header class="head">
      <h1>Company checks</h1>
      <p>Businesses that want to list under a company name. Open the certificate and check the name and number match.</p>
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
    {:else if !orgs.length}
      <div class="card empty">
        <span class="eicon"><Inbox size={22} /></span>
        <strong>{tab === 'pending' ? 'Nothing waiting' : 'Nothing here yet'}</strong>
      </div>
    {:else}
      {#each orgs as o (o.id)}
        <article class="card org">
          <div class="top">
            <span class="ricon"><Briefcase size={18} /></span>
            <div class="what">
              <strong>{o.name}</strong>
              <span class="sub">{o.kind_label}{o.district ? ` · ${o.district}` : ''} · {o.team_size} {o.team_size === 1 ? 'person' : 'people'}</span>
            </div>
            {#if o.verified}<a class="see" href={`/companies/${o.id}`} target="_blank" rel="noopener">Public page <ExternalLink size={13} /></a>{/if}
          </div>
          <dl>
            <div><dt>Registration no.</dt><dd class="mono">{o.reg_number}</dd></div>
            <div><dt>Started by</dt><dd>{o.creator_name || 'Unknown'}{o.creator_phone ? ` · ${o.creator_phone}` : ''}</dd></div>
            <div><dt>Business phone</dt><dd>{o.phone || '—'}</dd></div>
            <div><dt>Sent</dt><dd>{when(o.updated_at)}</dd></div>
          </dl>
          {#if o.has_document}
            <button class="btn ghost doc" on:click={() => viewDoc(o)}><FileText size={16} /> Open registration certificate</button>
          {:else}
            <p class="sub">No document attached.</p>
          {/if}
          {#if o.verification_status === 'pending'}
            {#if rejecting === o.id}
              <label class="note">
                <span>What is wrong? They will see this.</span>
                <input type="text" maxlength="500" placeholder="e.g. The name on the certificate does not match" bind:value={notes[o.id]} />
              </label>
            {/if}
            <div class="actions">
              {#if rejecting === o.id}
                <button class="btn ghost" on:click={() => (rejecting = null)}>Cancel</button>
                <button class="btn danger" disabled={busy === o.id} on:click={() => decide(o, 'reject')}><X size={15} /> Send back</button>
              {:else}
                <button class="btn ghost" on:click={() => (rejecting = o.id)}><X size={15} /> Something is wrong</button>
                <button class="btn primary" disabled={busy === o.id} on:click={() => decide(o, 'verify')}><Check size={15} /> Verify company</button>
              {/if}
            </div>
          {:else if o.review_note}
            <p class="done">Note: “{o.review_note}”</p>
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
  .eicon { width: 44px; height: 44px; border-radius: 14px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); margin-bottom: 0.3rem; }
  .org { display: flex; flex-direction: column; gap: 0.8rem; }
  .top { display: flex; gap: 0.7rem; align-items: flex-start; }
  .ricon { width: 36px; height: 36px; border-radius: 11px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); flex-shrink: 0; }
  .what { display: flex; flex-direction: column; min-width: 0; flex: 1; }
  .what strong { color: var(--text-heading); font-size: 1.05rem; overflow-wrap: anywhere; }
  .sub { color: var(--text-muted); font-size: 0.83rem; overflow-wrap: anywhere; margin: 0; }
  .see { display: inline-flex; align-items: center; gap: 3px; font-weight: 700; font-size: 0.85rem; color: var(--color-primary); text-decoration: none; white-space: nowrap; }
  dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 0.6rem 1rem; margin: 0; padding: 0.75rem 0.9rem; border: 1px solid var(--border-subtle); border-radius: 12px; }
  dt { font-size: 0.72rem; color: var(--text-subtle); font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
  dd { margin: 0; color: var(--text-heading); font-weight: 600; overflow-wrap: anywhere; font-size: 0.92rem; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .doc { align-self: flex-start; }
  .note { display: flex; flex-direction: column; gap: 0.3rem; font-size: 0.83rem; font-weight: 600; color: var(--text-muted); }
  .note input { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 12px; padding: 0.6rem 0.75rem; font: inherit; font-weight: 400; background: var(--surface-card); color: var(--text-heading); }
  .note input:focus { outline: none; border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .actions { display: flex; gap: 0.5rem; justify-content: flex-end; flex-wrap: wrap; }
  .btn { display: inline-flex; align-items: center; gap: 6px; border-radius: 999px; padding: 0.55rem 1rem; font: inherit; font-weight: 700; font-size: 0.9rem; cursor: pointer; border: 1px solid transparent; }
  .btn:disabled { opacity: 0.6; cursor: default; }
  .btn.ghost { background: var(--surface-card); border-color: var(--border); color: var(--text-heading); }
  .btn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .btn.danger { background: var(--color-danger); color: #fff; }
  .done { margin: 0; font-size: 0.85rem; color: var(--text-muted); }
  @media (max-width: 520px) { .actions .btn { flex: 1 1 auto; justify-content: center; } }
</style>
