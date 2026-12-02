<script>
  // Shared verification link (FR-1.7): shows the plot's registry status now,
  // or warns that the owner/status changed since the link was made.
  import { ShieldCheck, ShieldAlert } from 'lucide-svelte';
  import { formatDate } from '$lib/marketplace.js';

  let { data } = $props();
  let r = $derived(data.result);
</script>

<svelte:head>
  <title>Plot verification · LandLock</title>
  <meta name="robots" content="noindex" />
</svelte:head>

<div class="verify-page">
  <div class="box" class:ok={r.valid}>
    {#if r.valid}
      <ShieldCheck size={44} />
      <h1>Verified by LandLock</h1>
      <p class="plot">{r.plot.plot_name || `Plot MLW-${r.plot.id}`}{r.plot.location ? ` · ${r.plot.location}` : ''}</p>
      <ul>
        <li>Registry status: <strong>{r.verification.registry_status}</strong>
          {#if r.verification.approved_at}(since {formatDate(r.verification.approved_at)}){/if}</li>
        <li>Authority document: <strong>{r.verification.authority_document.verified ? 'verified' : 'not verified'}</strong></li>
        <li>Owner's national ID: <strong>{r.verification.owner_identity_verified ? 'verified' : 'not verified'}</strong></li>
        <li>On the market: <strong>{r.listed ? 'yes' : 'no'}</strong></li>
      </ul>
      <p class="checked">Checked {new Date(r.checked_at).toLocaleString()}. The owner and status are the same as when this link was shared.</p>
      {#if r.listed}<a class="btn" href={`/plots/${r.plot.id}`}>View the listing</a>{/if}
    {:else}
      <ShieldAlert size={44} />
      <h1>{r.reason === 'changed' ? 'This record has changed' : 'Link not valid'}</h1>
      <p>
        {#if r.reason === 'changed'}
          The plot's owner or registry status has changed since this link was shared, or the link was mistyped. Ask the seller for a new link before paying anything.
        {:else if r.reason === 'unreachable'}
          We could not reach LandLock right now. Try again shortly.
        {:else}
          We could not verify this plot from this link.
        {/if}
      </p>
    {/if}
  </div>
</div>

<style>
  .verify-page { min-height: 100vh; background: #f8fafc; display: flex; align-items: center; justify-content: center; padding: 1rem; color: #0f172a; }
  .box { max-width: 480px; width: 100%; background: #fff; border: 2px solid #fca5a5; border-radius: 16px; padding: 2rem 1.5rem; text-align: center; color: #b91c1c; display: flex; flex-direction: column; align-items: center; gap: 0.75rem; }
  .box.ok { border-color: #86efac; color: #047857; }
  h1 { font-size: 1.5rem; color: #0f172a; }
  p { color: #334155; }
  .plot { font-weight: 700; }
  ul { list-style: none; text-align: left; color: #334155; display: flex; flex-direction: column; gap: 0.375rem; padding: 0; }
  .checked { font-size: 0.8125rem; color: #64748b; }
  .btn { display: inline-block; padding: 0.625rem 1rem; border-radius: 10px; background: #007A3D; color: #fff; font-weight: 600; text-decoration: none; }
</style>
