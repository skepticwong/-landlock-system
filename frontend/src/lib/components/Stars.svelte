<script>
  // Star rating: shows a value, or lets the person pick one when `onpick` is given.
  import { Star } from 'lucide-svelte';
  let { value = 0, size = 14, onpick = null, label = '' } = $props();
  let hover = $state(0);
  let shown = $derived(hover || value || 0);
</script>

{#if onpick}
  <span class="stars pick" role="radiogroup" aria-label={label || 'Rating'}>
    {#each [1, 2, 3, 4, 5] as n (n)}
      <button type="button" role="radio" aria-checked={value === n} aria-label="{n} star{n === 1 ? '' : 's'}"
        onmouseenter={() => (hover = n)} onmouseleave={() => (hover = 0)} onclick={() => onpick(n)}>
        <Star size={size} fill={n <= shown ? 'currentColor' : 'none'} />
      </button>
    {/each}
  </span>
{:else}
  <span class="stars" aria-label={`${value} out of 5 stars`}>
    {#each [1, 2, 3, 4, 5] as n (n)}
      <Star size={size} fill={n <= Math.round(value) ? 'currentColor' : 'none'} />
    {/each}
  </span>
{/if}

<style>
  .stars { display: inline-flex; gap: 1px; color: var(--color-amber); vertical-align: middle; }
  .pick button { border: none; background: none; padding: 2px; cursor: pointer; color: inherit; display: flex; }
</style>
