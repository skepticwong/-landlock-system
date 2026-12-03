<script>
  // Pick photos (camera or gallery), shrink them for upload and show
  // thumbnails. Parent binds `files` (File[]). Used for building photos.
  import { onDestroy } from 'svelte';
  import { Camera, X } from 'lucide-svelte';
  import { shrinkPhoto } from '$lib/rentals.js';

  export let files = [];
  export let min = 2;
  export let max = 12;
  export let label = 'Add photo';

  let input;
  let busy = false;
  let urls = new Map();

  function urlFor(file) {
    if (!urls.has(file)) urls.set(file, URL.createObjectURL(file));
    return urls.get(file);
  }

  async function picked(event) {
    const chosen = [...(event.currentTarget.files || [])].slice(0, Math.max(0, max - files.length));
    event.currentTarget.value = '';
    if (!chosen.length) return;
    busy = true;
    const shrunk = await Promise.all(chosen.map((f) => shrinkPhoto(f)));
    files = [...files, ...shrunk];
    busy = false;
  }

  function remove(file) {
    const url = urls.get(file);
    if (url) URL.revokeObjectURL(url);
    urls.delete(file);
    files = files.filter((f) => f !== file);
  }

  onDestroy(() => urls.forEach((u) => URL.revokeObjectURL(u)));
</script>

<div class="picker">
  {#each files as f, i (f)}
    <div class="thumb">
      <img src={urlFor(f)} alt="Photo {i + 1}" />
      <button type="button" class="rm" on:click={() => remove(f)} aria-label="Remove photo {i + 1}"><X size={14} /></button>
    </div>
  {/each}
  {#if files.length < max}
    <button type="button" class="add" on:click={() => input.click()} disabled={busy}>
      <Camera size={22} />
      <span>{busy ? 'Preparing…' : label}</span>
    </button>
  {/if}
  <input bind:this={input} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden on:change={picked} />
</div>
<p class="count" class:short={files.length < min}>
  {files.length} of at least {min} photos{files.length < min ? `: add ${min - files.length} more` : ''}
</p>

<style>
  .picker { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 0.5rem; margin-top: 0.4rem; }
  .thumb, .add { position: relative; aspect-ratio: 1; border-radius: 14px; overflow: hidden; }
  .thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .rm { position: absolute; top: 4px; right: 4px; width: 24px; height: 24px; border-radius: 50%; border: none; background: rgba(0, 0, 0, 0.6); color: #fff; display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .add { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; border: 2px dashed var(--border-strong); background: var(--surface-muted); color: var(--text-muted); font: inherit; font-size: 0.75rem; font-weight: 600; cursor: pointer; }
  .add:hover { border-color: var(--color-primary); color: var(--color-primary); }
  .add:disabled { cursor: progress; }
  .count { margin: 0.4rem 0 0; font-size: 0.8125rem; color: var(--color-success-text); font-weight: 600; }
  .count.short { color: var(--color-amber-text); }
</style>
