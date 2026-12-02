<script lang="ts">
  import { onMount } from 'svelte';
  import { browser } from '$app/environment';
  import { AlertTriangle, MapPin, ChevronRight } from 'lucide-svelte';
  import StaffShell from '$lib/components/StaffShell.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';

  const API = 'http://localhost:5000';
  let claims: any[] = [];
  let loading = true;
  let error = '';
  let q = '';

  async function loadClaims() {
    try {
      const response = await fetch(`${API}/api/chief/disputed-claims`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
      });
      if (!response.ok) throw new Error('Could not load disputed claims');
      claims = await response.json();
    } catch (err) {
      error = err instanceof Error ? err.message : 'Could not load disputed claims';
    } finally {
      loading = false;
    }
  }

  function place(c: any) {
    return [c.village, c.traditional_authority, c.district].filter(Boolean).join(', ') || c.location || 'Location not recorded';
  }
  function when(iso: string) {
    return iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '';
  }

  $: shown = claims.filter((c) => {
    const s = q.trim().toLowerCase();
    return !s || [c.plot_name, c.owner_name, c.id, place(c)].join(' ').toLowerCase().includes(s);
  });

  onMount(() => { if (browser) loadClaims(); });
</script>

<svelte:head><title>Disputed claims - LandLock</title></svelte:head>

<StaffShell kit role="chief" active="/dashboard/chief/disputed" title="Disputed claims" subtitle="Claims where someone else says the land is theirs">
  <section class="card">
    <div class="card-head">
      <h2><AlertTriangle size={18} /> {loading ? 'Loading' : `${claims.length} claim${claims.length === 1 ? '' : 's'}`}</h2>
      {#if claims.length > 4}<input class="search" type="search" placeholder="Search name, plot or village" bind:value={q} />{/if}
    </div>
    {#if loading}
      {#each Array(4) as _}
        <div class="row">
          <Skeleton width="40px" height="40px" radius="12px" />
          <div class="row-text"><Skeleton width="45%" height="1rem" /><Skeleton width="30%" height="0.8rem" style="margin-top: 0.4rem;" /></div>
          <Skeleton width="80px" height="1.5rem" radius="999px" />
        </div>
      {/each}
    {:else if error}
      <p class="error-text">{error}</p>
    {:else if claims.length === 0}
      <div class="empty-big">
        <span class="empty-icon"><AlertTriangle size={26} /></span>
        <h3>No disputes</h3>
        <p>When a claim is disputed it shows up here for you to resolve.</p>
      </div>
    {:else}
      {#each shown as c (c.id)}
        <a class="row" href={`/dashboard/chief/pending/${c.id}`}>
          <span class="row-icon bad">{(c.owner_name || c.plot_name || '?').charAt(0).toUpperCase()}</span>
          <span class="row-text">
            <strong>{c.plot_name || `Claim ${c.id}`}</strong>
            <span>{c.owner_name || 'Unknown owner'} · <MapPin size={12} /> {place(c)}</span>
          </span>
          <span class="row-meta hide-sm">{when(c.updated_at || c.created_at)}</span>
          <span class="status bad">Disputed</span>
          <ChevronRight size={18} class="chev" />
        </a>
      {:else}
        <p class="empty">Nothing matches "{q}".</p>
      {/each}
    {/if}
  </section>
</StaffShell>

<style>
  .search { border: none; background: var(--surface-sunken); color: var(--text-heading); border-radius: 999px; padding: 0.55rem 1rem; font-size: 0.875rem; min-width: 0; width: 260px; }
  .search:focus { outline: 2px solid var(--color-primary); outline-offset: 1px; }
  @media (max-width: 640px) { .hide-sm { display: none; } .search { width: 100%; } .card-head { flex-wrap: wrap; } }
</style>
