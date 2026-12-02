<script>
  // Heart toggle for a listing (FR-3.1). Optimistic: see toggleFavorite().
  import { Heart } from 'lucide-svelte';
  import { favoriteIds, toggleFavorite } from '$lib/marketplace.js';

  let { listingId, size = 20, variant = 'overlay' } = $props();
  let busy = $state(false);
  let saved = $derived($favoriteIds.has(listingId));

  async function onClick(event) {
    event.preventDefault();
    event.stopPropagation();
    if (busy) return;
    busy = true;
    await toggleFavorite(listingId);
    busy = false;
  }
</script>

<button
  type="button"
  class="fav {variant}"
  class:saved
  aria-pressed={saved}
  aria-label={saved ? 'Remove from saved plots' : 'Save this plot'}
  title={saved ? 'Remove from saved plots' : 'Save this plot'}
  onclick={onClick}
>
  <Heart {size} fill={saved ? 'currentColor' : 'none'} />
  {#if variant === 'labelled'}
    <span>{saved ? 'Saved' : 'Save'}</span>
  {/if}
</button>

<style>
  .fav {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    border: none;
    cursor: pointer;
    color: var(--text-secondary);
    transition: transform 0.15s, color 0.15s, background 0.15s;
  }
  .fav:active { transform: scale(0.9); }
  .fav.saved { color: var(--color-error); }
  .overlay {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: color-mix(in srgb, var(--surface-card) 92%, transparent);
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
  }
  .labelled {
    padding: 0.625rem 1rem;
    border-radius: 10px;
    background: var(--surface-card);
    border: 1px solid var(--border);
    font-weight: 600;
    font-size: 0.9375rem;
  }
  .labelled:hover { border-color: var(--border-strong); }
</style>
