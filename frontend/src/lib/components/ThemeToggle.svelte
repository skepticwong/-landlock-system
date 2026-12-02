<script>
  // Sun / moon button that switches between light and dark mode.
  import { Sun, Moon } from 'lucide-svelte';
  import { theme, toggleTheme } from '$lib/theme.js';

  export let size = 44;
</script>

<button
  type="button"
  class="theme-toggle"
  style={`--tt-size:${size}px`}
  on:click={toggleTheme}
  aria-label={$theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
  title={$theme === 'dark' ? 'Light mode' : 'Dark mode'}
>
  {#if $theme === 'dark'}<Sun size={20} />{:else}<Moon size={20} />{/if}
</button>

<style>
  .theme-toggle {
    width: var(--tt-size);
    height: var(--tt-size);
    border-radius: 50%;
    border: none;
    background: var(--surface-card);
    color: var(--text-tertiary);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
    transition: background 0.2s ease, color 0.2s ease;
  }
  .theme-toggle:hover { background: var(--surface-sunken); color: var(--color-primary); }
</style>
