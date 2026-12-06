<script>
  // The notice an administrator sets in System settings ("notice_banner"),
  // shown at the top of every page. People can hide it; a new notice shows again.
  import { onMount } from 'svelte';
  import { Megaphone, X } from 'lucide-svelte';
  import { getPublicSettings } from '$lib/settings.js';

  const KEY = 'hidden_notice';
  let text = '';
  let hidden = true;

  onMount(async () => {
    const s = await getPublicSettings();
    text = (s && s.notice_banner) || '';
    try { hidden = !text || localStorage.getItem(KEY) === text; } catch { hidden = !text; }
  });

  function hide() {
    hidden = true;
    try { localStorage.setItem(KEY, text); } catch { /* private mode */ }
  }
</script>

{#if !hidden}
  <div class="notice" role="status">
    <Megaphone size={16} />
    <p>{text}</p>
    <button type="button" on:click={hide} aria-label="Hide this notice"><X size={16} /></button>
  </div>
{/if}

<style>
  .notice { display: flex; align-items: center; gap: 0.6rem; margin: 0.6rem 1rem 0; padding: 0.6rem 0.75rem 0.6rem 1rem; border-radius: 14px; background: var(--color-amber-soft); color: var(--color-amber-text); border: 1px solid var(--color-amber-border); font-size: 0.875rem; font-weight: 600; }
  .notice p { margin: 0; flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .notice :global(svg) { flex-shrink: 0; }
  button { border: none; background: transparent; color: inherit; cursor: pointer; display: flex; padding: 4px; border-radius: 8px; }
  button:hover { background: var(--surface-hover); }
</style>
