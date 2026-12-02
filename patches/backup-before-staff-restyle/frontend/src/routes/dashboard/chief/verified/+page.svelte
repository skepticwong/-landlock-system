<script lang="ts">
  import Navbar from '$lib/components/Navbar.svelte';
  import { CheckCircle, MapPin, User } from 'lucide-svelte';

  const API = 'http://localhost:5000';
  let claims: any[] = [];
  let loading = true;
  let error = '';

  async function loadClaims() {
    try {
      const token = localStorage.getItem('token');
      const response = await fetch(`${API}/api/chief/verified-claims`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (!response.ok) throw new Error('Could not load verified claims');
      claims = await response.json();
    } catch (err) {
      error = err instanceof Error ? err.message : 'Could not load verified claims';
    } finally {
      loading = false;
    }
  }

  import { onMount } from 'svelte';
  import { browser } from '$app/environment';
  onMount(() => { if (browser) loadClaims(); });
</script>

<Navbar userType="chief" activeLink="/dashboard/chief/verified" showNotification={false} />

<main class="page-content">
  <header><h1><CheckCircle /> Verified Claims</h1><p>Land claims verified in your jurisdiction</p></header>
  {#if loading}<p>Loading verified claims...</p>
  {:else if error}<p class="error">{error}</p>
  {:else if claims.length === 0}<div class="empty">No verified claims found.</div>
  {:else}
    <div class="claim-grid">
      {#each claims as claim}
        <article>
          <strong>{claim.plot_name || claim.name || `Claim ${claim.id}`}</strong>
          <p><User /> {claim.owner_name || 'Unknown owner'}</p>
          <p><MapPin /> {claim.location || claim.district || 'Location not recorded'}</p>
        </article>
      {/each}
    </div>
  {/if}
</main>

<style>
  :global(body) { background: var(--surface-canvas); }
  .page-content { margin-left: 260px; padding: 2rem; }
  header { margin-bottom: 2rem; }
  h1 { display:flex; align-items:center; gap:.5rem; }
  .claim-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:1rem; }
  article, .empty { background:var(--surface-card); border: none; border-radius: var(--radius-card); padding:1.25rem;
    box-shadow: var(--shadow-card);
  }
  article p { display:flex; gap:.5rem; align-items:center; color:var(--text-tertiary); }
  .error { color:var(--color-error); }
  @media (max-width: 768px) { .page-content { margin-left:0; padding-top:5rem; } }
</style>
