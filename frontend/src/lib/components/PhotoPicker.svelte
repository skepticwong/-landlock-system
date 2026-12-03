<script>
  // Pick photos (camera or gallery), shrink them for upload and show
  // thumbnails with a caption box under each, like a Facebook post.
  // Parent binds `files` (File[]) and `captions` (string[], same order).
  import { onDestroy } from 'svelte';
  import { Camera, X, CopyCheck } from 'lucide-svelte';
  import { shrinkPhoto, CAPTION_MAX } from '$lib/rentals.js';

  export let files = [];
  export let captions = [];
  export let min = 2;
  export let max = 12;
  export let label = 'Add photo';

  let input;
  let busy = false;
  let urls = new Map();

  // Keep captions the same length as files
  $: if (captions.length !== files.length) captions = files.map((_, i) => captions[i] || '');
  $: firstText = captions.find((c) => c && c.trim()) || '';
  $: canCopy = files.length > 1 && firstText && captions.some((c) => c !== firstText);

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
    captions = [...captions, ...shrunk.map(() => '')];
    busy = false;
  }

  function remove(index) {
    const file = files[index];
    const url = urls.get(file);
    if (url) URL.revokeObjectURL(url);
    urls.delete(file);
    files = files.filter((_, i) => i !== index);
    captions = captions.filter((_, i) => i !== index);
  }

  function copyToAll() {
    captions = files.map(() => firstText);
  }

  onDestroy(() => urls.forEach((u) => URL.revokeObjectURL(u)));
</script>

<div class="picker">
  {#each files as f, i (f)}
    <figure class="item">
      <div class="thumb">
        <img src={urlFor(f)} alt={captions[i] || `Photo ${i + 1}`} />
        <button type="button" class="rm" on:click={() => remove(i)} aria-label="Remove photo {i + 1}"><X size={14} /></button>
      </div>
      <textarea
        rows="2"
        maxlength={CAPTION_MAX}
        placeholder="Say something about this photo"
        aria-label="Caption for photo {i + 1}"
        bind:value={captions[i]}
      ></textarea>
    </figure>
  {/each}
  {#if files.length < max}
    <button type="button" class="add" on:click={() => input.click()} disabled={busy}>
      <Camera size={22} />
      <span>{busy ? 'Preparing…' : label}</span>
    </button>
  {/if}
  <input bind:this={input} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden on:change={picked} />
</div>
<div class="foot">
  <p class="count" class:short={files.length < min}>
    {files.length} of at least {min} photos{files.length < min ? `: add ${min - files.length} more` : ''}
  </p>
  {#if canCopy}
    <button type="button" class="copy" on:click={copyToAll}><CopyCheck size={14} /> Use "{firstText.length > 24 ? firstText.slice(0, 24) + '…' : firstText}" for all photos</button>
  {/if}
</div>

<style>
  .picker { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 0.6rem; margin-top: 0.4rem; align-items: start; }
  .item { margin: 0; display: flex; flex-direction: column; gap: 0.35rem; min-width: 0; }
  .thumb, .add { position: relative; aspect-ratio: 4 / 3; border-radius: 14px; overflow: hidden; }
  .thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .rm { position: absolute; top: 4px; right: 4px; width: 24px; height: 24px; border-radius: 50%; border: none; background: rgba(0, 0, 0, 0.6); color: #fff; display: flex; align-items: center; justify-content: center; cursor: pointer; }
  textarea { width: 100%; box-sizing: border-box; resize: none; border: 1px solid var(--border); border-radius: 10px; padding: 0.4rem 0.55rem; font: inherit; font-size: 0.8125rem; line-height: 1.35; background: var(--surface-card); color: var(--text-heading); }
  textarea:focus { outline: none; border-color: var(--color-primary); }
  .add { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; border: 2px dashed var(--border-strong); background: var(--surface-muted); color: var(--text-muted); font: inherit; font-size: 0.75rem; font-weight: 600; cursor: pointer; }
  .add:hover { border-color: var(--color-primary); color: var(--color-primary); }
  .add:disabled { cursor: progress; }
  .foot { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.4rem; }
  .count { margin: 0; font-size: 0.8125rem; color: var(--color-success-text); font-weight: 600; }
  .count.short { color: var(--color-amber-text); }
  .copy { display: inline-flex; align-items: center; gap: 5px; border: none; background: var(--surface-sunken); color: var(--text-heading); border-radius: 999px; padding: 0.35rem 0.75rem; font: inherit; font-size: 0.78rem; font-weight: 600; cursor: pointer; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .copy:hover { background: var(--surface-hover); }
</style>
