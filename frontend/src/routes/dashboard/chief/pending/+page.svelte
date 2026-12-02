<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { WifiOff, MapPin, Calendar, Check, X, Eye, AlertTriangle, ClipboardList, Search } from 'lucide-svelte';
  import StaffShell from '$lib/components/StaffShell.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  const API = 'http://localhost:5000';

  interface Claim {
    id: string;
    parcelId: string;
    claimant: string;
    village: string;
    status: 'pending' | 'verified' | 'disputed';
    submittedDate: string;
    priority: 'high' | 'medium' | 'low';
    description: string;
  }

  let isOnline = true;
  let claims: Claim[] = [];
  let loadingClaims = true;
  let loadError = '';

  async function loadJurisdictionClaims() {
    try {
      const response = await fetch(`${API}/api/chief/pending-claims`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Could not load claims');
      claims = data.map((plot: any) => ({
        id: String(plot.id),
        parcelId: `MLW-${String(plot.id).padStart(4, '0')}`,
        claimant: plot.owner_name || plot.plot_name || 'Unknown claimant',
        village: plot.village || plot.traditional_authority || plot.district || 'Unknown',
        status: 'pending',
        submittedDate: plot.created_at || new Date().toISOString(),
        priority: plot.priority || 'medium',
        description: plot.description || plot.landmark_description || 'No description provided'
      }));
    } catch (err) {
      loadError = err instanceof Error ? err.message : 'Could not load claims';
    } finally {
      loadingClaims = false;
    }
  }

  let selectedClaim: Claim | null = null;
  let showVerifyModal = false;
  let showRejectModal = false;
  let rejectionReason = '';

  function handleOnline() {
    isOnline = true;
  }

  function handleOffline() {
    isOnline = false;
  }

  function daysWaiting(dateString: string) {
    const days = Math.floor((Date.now() - new Date(dateString).getTime()) / 86400000);
    if (days < 1) return 'Today';
    return days === 1 ? '1 day waiting' : `${days} days waiting`;
  }

  let q = '';
  $: open = claims.filter((c) => c.status === 'pending');
  $: shown = open.filter((c) => {
    const s = q.trim().toLowerCase();
    return !s || [c.claimant, c.parcelId, c.village, c.description].join(' ').toLowerCase().includes(s);
  });

  function formatDate(dateString: string) {
    return new Date(dateString).toLocaleDateString('en-US', {
      year: 'numeric',
      month: 'short',
      day: 'numeric'
    });
  }

  function openVerifyModal(claim: Claim) {
    selectedClaim = claim;
    showVerifyModal = true;
  }

  function openRejectModal(claim: Claim) {
    selectedClaim = claim;
    showRejectModal = true;
    rejectionReason = '';
  }

  function verifyClaim() {
    if (!selectedClaim) return;
    
    // Update claim status to verified
    const claimIndex = claims.findIndex(c => c.id === selectedClaim.id);
    if (claimIndex !== -1) {
      claims[claimIndex].status = 'verified';
    }
    
    showVerifyModal = false;
    selectedClaim = null;
    
    // TODO: Send verification to backend
    console.log('Claim verified');
  }

  function rejectClaim() {
    if (!selectedClaim || !rejectionReason.trim()) return;
    
    // Update claim status to disputed
    const claimIndex = claims.findIndex(c => c.id === selectedClaim.id);
    if (claimIndex !== -1) {
      claims[claimIndex].status = 'disputed';
    }
    
    showRejectModal = false;
    selectedClaim = null;
    rejectionReason = '';
    
    // TODO: Send rejection to backend
    console.log('Claim rejected:', rejectionReason);
  }

  function closeModal() {
    showVerifyModal = false;
    showRejectModal = false;
    selectedClaim = null;
    rejectionReason = '';
  }

  onMount(() => {
    if (!browser) return;
    isOnline = navigator.onLine;
    loadJurisdictionClaims();

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);

    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  });

  function viewClaimDetails(claim: Claim) {
    const numericId = String(claim.id).match(/\d+/)?.[0];
    if (numericId) goto(`/dashboard/chief/pending/${numericId}`);
  }
</script>

<svelte:head><title>Pending claims - LandLock</title></svelte:head>

<StaffShell kit role="chief" active="/dashboard/chief/pending" title="Pending claims" subtitle="Check each claim with the family and neighbours, then verify or reject it" counts={{ '/dashboard/chief/pending': open.length }}>
  {#if !isOnline}
    <div class="offline"><WifiOff size={18} /> You're offline. Verify and reject are paused until you reconnect.</div>
  {/if}

  {#if loadingClaims}
    <div class="claims">
      {#each Array(3) as _}
        <div class="card claim">
          <div class="claim-top"><Skeleton width="44px" height="44px" circle /><div class="who"><Skeleton width="140px" height="1rem" /><Skeleton width="90px" height="0.8rem" style="margin-top: 0.4rem;" /></div></div>
          <Skeleton width="100%" height="0.9rem" style="margin-top: 1rem;" />
          <Skeleton width="70%" height="0.9rem" style="margin-top: 0.4rem;" />
        </div>
      {/each}
    </div>
  {:else if loadError}
    <div class="card"><p class="error-text">{loadError}</p></div>
  {:else if open.length === 0}
    <div class="card empty-big">
      <span class="empty-icon"><ClipboardList size={26} /></span>
      <h3>No pending claims</h3>
      <p>Every claim has been reviewed. New claims from your area will show up here.</p>
    </div>
  {:else}
    {#if open.length > 3}
      <label class="search"><Search size={16} /><input type="search" placeholder="Search claimant, parcel or village" bind:value={q} /></label>
    {/if}
    <div class="claims">
      {#each shown as claim (claim.id)}
        <article class="card claim">
          <div class="claim-top">
            <span class="avatar">{claim.claimant.charAt(0).toUpperCase()}</span>
            <div class="who">
              <strong>{claim.claimant}</strong>
              <span>{claim.parcelId}</span>
            </div>
            <span class="status wait">{daysWaiting(claim.submittedDate)}</span>
          </div>
          <div class="facts">
            <span><MapPin size={14} /> {claim.village}</span>
            <span><Calendar size={14} /> {formatDate(claim.submittedDate)}</span>
          </div>
          <p class="desc">{claim.description}</p>
          <div class="claim-actions">
            <button class="pbtn" type="button" on:click={() => viewClaimDetails(claim)}><Eye size={16} /> Details</button>
            <button class="pbtn danger" type="button" on:click={() => openRejectModal(claim)} disabled={!isOnline}><X size={16} /> Reject</button>
            <button class="pbtn primary" type="button" on:click={() => openVerifyModal(claim)} disabled={!isOnline}><Check size={16} /> Verify</button>
          </div>
        </article>
      {:else}
        <p class="empty">Nothing matches "{q}".</p>
      {/each}
    </div>
  {/if}
</StaffShell>

{#if (showVerifyModal || showRejectModal) && selectedClaim}
  <div class="overlay" on:click={closeModal} role="presentation">
    <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="sheet-title">
      <header class="sheet-head">
        <h2 id="sheet-title">{showVerifyModal ? 'Verify this claim' : 'Reject this claim'}</h2>
        <button class="close" type="button" on:click={closeModal} aria-label="Close"><X size={20} /></button>
      </header>

      <div class="summary">
        <span class="avatar">{selectedClaim.claimant.charAt(0).toUpperCase()}</span>
        <div>
          <strong>{selectedClaim.claimant}</strong>
          <span>{selectedClaim.parcelId} · {selectedClaim.village}</span>
        </div>
      </div>

      {#if showVerifyModal}
        <div class="confirm">
          <p><AlertTriangle size={16} /> By verifying, you confirm that:</p>
          <ul>
            <li>You have checked who the claimant is</li>
            <li>The land description is accurate</li>
            <li>You know of no dispute over this land</li>
            <li>The claimant has a genuine right to it</li>
          </ul>
        </div>
      {:else}
        <label class="reason" for="rejection-reason">Why are you rejecting it?</label>
        <textarea id="rejection-reason" bind:value={rejectionReason} placeholder="For example: the neighbour says the boundary includes their field" rows="4"></textarea>
      {/if}

      <footer class="sheet-foot">
        <button class="sbtn" type="button" on:click={closeModal}>Cancel</button>
        {#if showVerifyModal}
          <button class="sbtn primary" type="button" on:click={verifyClaim}><Check size={16} /> Verify claim</button>
        {:else}
          <button class="sbtn danger" type="button" on:click={rejectClaim} disabled={!rejectionReason.trim()}><X size={16} /> Reject claim</button>
        {/if}
      </footer>
    </div>
  </div>
{/if}

<style>
  .offline { display: flex; align-items: center; gap: 8px; padding: 0.75rem 1rem; border-radius: 16px; background: var(--color-amber-soft); color: var(--color-amber-text); font-weight: 600; font-size: 0.9rem; margin-bottom: 1rem; }
  .search { display: flex; align-items: center; gap: 8px; max-width: 420px; padding: 0 1rem; border-radius: 999px; background: var(--surface-card); color: var(--text-muted); margin-bottom: 1rem; }
  .search input { flex: 1; border: none; background: transparent; padding: 0.7rem 0; color: var(--text-heading); font-size: 0.9rem; outline: none; }

  .claims { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 1rem; }
  .claim { display: flex; flex-direction: column; }
  .claim-top { display: flex; align-items: center; gap: 0.75rem; }
  .avatar { width: 44px; height: 44px; border-radius: 50%; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); font-weight: 700; font-size: 1.05rem; }
  .who { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .who strong { color: var(--text-heading); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .who span { font-size: 0.8125rem; color: var(--text-muted); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .facts { display: flex; flex-wrap: wrap; gap: 0.5rem 1rem; margin-top: 1rem; font-size: 0.8125rem; color: var(--text-secondary); }
  .facts span { display: inline-flex; align-items: center; gap: 4px; }
  .desc { margin: 0.75rem 0 1rem; color: var(--text-body); font-size: 0.9rem; line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 3; line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; flex: 1; }
  .claim-top :global(.status) { text-transform: none; }
  .claim-actions { display: flex; gap: 0.5rem; }
  .claim-actions :global(.pbtn) { flex: 1; padding-left: 0.5rem; padding-right: 0.5rem; }

  .overlay { position: fixed; inset: 0; z-index: 3000; background: rgba(8, 20, 14, 0.55); display: flex; align-items: center; justify-content: center; padding: 1rem; }
  .sheet { width: min(480px, 100%); background: var(--surface-card); color: var(--text-primary); border-radius: 24px; padding: 1.25rem; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.35); }
  .sheet-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 1rem; }
  .sheet-head h2 { margin: 0; font-size: 1.125rem; color: var(--text-heading); }
  .close { width: 38px; height: 38px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .summary { display: flex; align-items: center; gap: 0.75rem; padding: 0.875rem; border-radius: 16px; background: var(--surface-muted); }
  .summary div { display: flex; flex-direction: column; min-width: 0; }
  .summary strong { color: var(--text-heading); }
  .summary span { font-size: 0.8125rem; color: var(--text-muted); }
  .confirm { margin-top: 1rem; padding: 0.875rem 1rem; border-radius: 16px; background: var(--color-amber-soft); color: var(--color-amber-text); font-size: 0.875rem; }
  .confirm p { display: flex; align-items: center; gap: 6px; margin: 0 0 0.25rem; font-weight: 700; }
  .confirm ul { margin: 0; padding-left: 1.25rem; line-height: 1.6; }
  .reason { display: block; margin: 1rem 0 0.4rem; font-weight: 600; font-size: 0.875rem; color: var(--text-heading); }
  textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 16px; padding: 0.75rem 1rem; background: var(--surface-card); color: var(--text-heading); font: inherit; font-size: 0.9rem; resize: vertical; }
  textarea:focus { outline: 2px solid var(--color-primary); outline-offset: 1px; border-color: transparent; }
  .sheet-foot { display: flex; justify-content: flex-end; gap: 0.5rem; margin-top: 1.25rem; }
  .sbtn { display: inline-flex; align-items: center; gap: 6px; padding: 0.65rem 1.2rem; border-radius: 999px; border: none; font-weight: 600; font-size: 0.9rem; cursor: pointer; background: var(--surface-sunken); color: var(--text-heading); }
  .sbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .sbtn.danger { background: var(--color-danger); color: #fff; }
  .sbtn:disabled { opacity: 0.5; cursor: not-allowed; }

  @media (max-width: 640px) {
    .claims { grid-template-columns: 1fr; }
    .overlay { align-items: flex-end; padding: 0; }
    .sheet { border-radius: 24px 24px 0 0; padding-bottom: 1.5rem; }
  }
</style>
