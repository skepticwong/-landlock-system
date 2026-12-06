<script lang="ts">
  // System settings: the rules for the whole of LandLock that an admin can
  // change without touching code. Changes are kept as a draft until Save.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { Wallet, KeyRound, Camera, TrendingUp, Globe, RotateCcw, Megaphone } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import { getMe, getSystemSettings, saveSystemSettings, resetSystemSetting, showValue } from '$lib/settings.js';

  const ICONS: Record<string, any> = { money: Wallet, renting: KeyRound, photos: Camera, prices: TrendingUp, platform: Globe };
  const UNITS: Record<string, string> = { _percent: '%', _mwk: 'MK', _hours: 'hours', _years: 'years' };

  let me: any = null;
  let groups: any[] = [];
  let draft: Record<string, any> = {};
  let loading = true;
  let saving = false;
  let errors: Record<string, string> = {};
  let hasErrors = false;

  $: items = groups.flatMap((g) => g.items);
  $: dirty = items.filter((i) => draft[i.key] !== undefined && String(draft[i.key]) !== String(i.value));

  function unit(key: string) {
    const end = Object.keys(UNITS).find((u) => key.endsWith(u));
    return end ? UNITS[end] : '';
  }

  function load(body: any) {
    groups = body.groups;
    draft = Object.fromEntries(body.groups.flatMap((g: any) => g.items.map((i: any) => [i.key, i.value])));
  }

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    try {
      me = await getMe();
      if (!me.is_superuser) return goto('/settings');
      load(await getSystemSettings());
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      loading = false;
    }
  });

  function check(item: any, value: any) {
    if (item.kind === 'bool') return '';
    if (item.kind === 'text') return item.max && String(value || '').length > item.max ? `At most ${item.max} characters` : '';
    if (value === '' || value === null || isNaN(Number(value))) return 'Enter a number';
    const n = Number(value);
    if (item.kind === 'int' && !Number.isInteger(n)) return 'Enter a whole number';
    if (item.min !== null && n < item.min) return `At least ${item.min}`;
    if (item.max !== null && n > item.max) return `At most ${item.max.toLocaleString()}`;
    return '';
  }

  $: errors = Object.fromEntries(items.map((i) => [i.key, check(i, draft[i.key])]).filter(([, e]) => e));
  $: hasErrors = dirty.some((i) => errors[i.key]);

  async function save() {
    const changes = Object.fromEntries(dirty.map((i) => [i.key, i.kind === 'bool' || i.kind === 'text' ? draft[i.key] : Number(draft[i.key])]));
    const signups = dirty.find((i) => i.key === 'allow_new_accounts' && !draft[i.key]);
    if (signups && !(await confirmDialog('Nobody new can create an account until you turn this back on. People who already have accounts are not affected.', { title: 'Pause sign-ups?', confirmText: 'Pause sign-ups', danger: true }))) return;
    saving = true;
    try {
      load(await saveSystemSettings(changes));
      showToast('success', dirty.length === 1 ? 'Setting saved' : 'Settings saved');
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      saving = false;
    }
  }

  async function reset(item: any) {
    try {
      load(await resetSystemSetting(item.key));
      showToast('success', `${item.label} is back to ${showValue(item, item.default)}`);
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  function discard() {
    draft = Object.fromEntries(items.map((i) => [i.key, i.value]));
  }

  function when(iso: string) {
    return iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '';
  }
</script>

<svelte:head>
  <title>System settings - LandLock</title>
</svelte:head>

<Navbar userType="admin" activeLink="/dashboard/admin/settings" userName={me?.full_name || 'Administrator'} />

<div class="page">
  <div class="wrap">
    <header class="head">
      <h1>System settings</h1>
      <p>Rules for everyone on LandLock. Changes apply as soon as you save.</p>
    </header>

    {#if loading}
      {#each [1, 2, 3] as n (n)}
        <div class="card"><Skeleton height="1.2rem" width="35%" /><div style="height:14px"></div><Skeleton height="3rem" /></div>
      {/each}
    {:else}
      {#each groups as g (g.key)}
        <section class="card">
          <h2><span class="sicon"><svelte:component this={ICONS[g.key] || Globe} size={18} /></span> {g.title}</h2>
          {#each g.items as item (item.key)}
            <div class="item" class:long={item.key === 'notice_banner'} class:edited={String(draft[item.key]) !== String(item.value)}>
              <div class="text">
                <label for={item.key}>{item.label}</label>
                {#if item.help}<p class="help">{item.help}</p>{/if}
                <p class="meta">
                  {#if item.changed}
                    Default {showValue(item, item.default)}{#if item.updated_at}{' · '}changed {when(item.updated_at)}{#if item.updated_by_name}{' by '}{item.updated_by_name}{/if}{/if}
                    {' · '}<button type="button" class="link" on:click={() => reset(item)}><RotateCcw size={12} /> Use default</button>
                  {:else}
                    Using the default
                  {/if}
                </p>
              </div>
              <div class="control">
                {#if item.kind === 'bool'}
                  <button id={item.key} type="button" class="switch" class:on={draft[item.key]} role="switch" aria-checked={!!draft[item.key]} on:click={() => (draft[item.key] = !draft[item.key])}><span></span></button>
                {:else if item.kind === 'text'}
                  {#if item.key === 'notice_banner'}
                    <textarea id={item.key} rows="2" maxlength={item.max} bind:value={draft[item.key]} placeholder="e.g. LandLock will be down on Sunday 6 to 8 AM"></textarea>
                    <small class="count">{(draft[item.key] || '').length} / {item.max}</small>
                  {:else}
                    <input id={item.key} maxlength={item.max} bind:value={draft[item.key]} inputmode={item.key.includes('phone') ? 'tel' : 'text'} />
                  {/if}
                {:else}
                  <div class="num" class:bad={errors[item.key]}>
                    {#if unit(item.key) === 'MK'}<span class="unit">MK</span>{/if}
                    <input id={item.key} type="number" inputmode="decimal" step={item.kind === 'int' ? 1 : 0.1} min={item.min} max={item.max} bind:value={draft[item.key]} />
                    {#if unit(item.key) && unit(item.key) !== 'MK'}<span class="unit">{unit(item.key)}</span>{/if}
                  </div>
                {/if}
                {#if errors[item.key]}<small class="err">{errors[item.key]}</small>{/if}
              </div>
            </div>
            {#if item.key === 'notice_banner' && draft.notice_banner}
              <div class="preview"><Megaphone size={16} /><span>{draft.notice_banner}</span></div>
            {/if}
          {/each}
        </section>
      {/each}
    {/if}
  </div>
</div>

{#if dirty.length}
  <div class="savebar" role="region" aria-label="Unsaved changes">
    <span>{dirty.length} unsaved {dirty.length === 1 ? 'change' : 'changes'}</span>
    <button type="button" class="pbtn" on:click={discard}>Discard</button>
    <button type="button" class="pbtn primary" disabled={saving || hasErrors} on:click={save}>{saving ? 'Saving…' : 'Save'}</button>
  </div>
{/if}

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 860px; margin: 0 auto; padding: 1.5rem 1.5rem 7rem; display: flex; flex-direction: column; gap: 1rem; }
  .head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .head p { margin: 0.25rem 0 0; color: var(--text-muted); }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; min-width: 0; }
  h2 { display: flex; align-items: center; gap: 0.6rem; margin: 0 0 0.4rem; font-size: 1.05rem; font-weight: 700; color: var(--text-heading); }
  .sicon { width: 34px; height: 34px; border-radius: 11px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); flex-shrink: 0; }
  .item { display: grid; grid-template-columns: minmax(0, 1fr) 220px; gap: 1rem; align-items: start; padding: 0.9rem 0; border-top: 1px solid var(--border-subtle); }
  .item:first-of-type { border-top: none; }
  .item.long { grid-template-columns: 1fr; gap: 0.5rem; }
  .item.long .control { align-items: stretch; }
  .item.long .count { align-self: flex-end; }
  .item.edited label::after { content: ' • edited'; color: var(--color-amber-text); font-size: 0.75rem; font-weight: 700; }
  label { font-weight: 600; color: var(--text-heading); font-size: 0.95rem; }
  .help { margin: 0.2rem 0 0; color: var(--text-muted); font-size: 0.83rem; line-height: 1.4; }
  .meta { margin: 0.3rem 0 0; color: var(--text-subtle); font-size: 0.75rem; display: flex; align-items: center; flex-wrap: wrap; gap: 0 2px; }
  .link { display: inline-flex; align-items: center; gap: 3px; border: none; background: none; padding: 0; font: inherit; font-weight: 700; color: var(--color-primary); cursor: pointer; }
  .control { display: flex; flex-direction: column; align-items: flex-end; gap: 0.25rem; min-width: 0; }
  .num { display: flex; align-items: center; width: 100%; border: 1px solid var(--border); border-radius: 12px; background: var(--surface-card); overflow: hidden; }
  .num:focus-within { border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .num.bad { border-color: var(--color-error); }
  .num input { border: none; box-shadow: none; text-align: right; }
  .num input:focus { box-shadow: none; }
  .unit { padding: 0 0.7rem; color: var(--text-muted); font-size: 0.85rem; font-weight: 600; white-space: nowrap; }
  input, textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 12px; padding: 0.6rem 0.75rem; font: inherit; background: var(--surface-card); color: var(--text-heading); }
  textarea { resize: vertical; }
  input:focus, textarea:focus { outline: none; border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .count { color: var(--text-subtle); font-size: 0.72rem; }
  .err { color: var(--color-error-text); font-size: 0.78rem; font-weight: 600; }
  .switch { position: relative; width: 46px; height: 28px; border-radius: 999px; border: none; background: var(--border-strong); cursor: pointer; flex-shrink: 0; transition: background 0.15s; }
  .switch span { position: absolute; top: 3px; left: 3px; width: 22px; height: 22px; border-radius: 50%; background: var(--surface-card); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25); transition: transform 0.15s; }
  .switch.on { background: var(--color-primary); }
  .switch.on span { transform: translateX(18px); }
  .preview { display: flex; align-items: center; gap: 0.5rem; margin: 0 0 0.6rem; padding: 0.55rem 0.8rem; border-radius: 12px; background: var(--color-amber-soft); color: var(--color-amber-text); border: 1px solid var(--color-amber-border); font-size: 0.85rem; font-weight: 600; overflow-wrap: anywhere; }
  .preview :global(svg) { flex-shrink: 0; }
  .savebar { position: fixed; z-index: 200; left: 50%; transform: translateX(-50%); bottom: 1.25rem; display: flex; align-items: center; gap: 0.6rem; padding: 0.55rem 0.6rem 0.55rem 1.1rem; border-radius: 999px; background: var(--surface-inverse); color: var(--text-on-inverse); box-shadow: 0 10px 30px rgba(0, 0, 0, 0.25); font-weight: 600; font-size: 0.9rem; max-width: calc(100vw - 2rem); box-sizing: border-box; }
  .savebar span { white-space: nowrap; margin-right: 0.3rem; }
  .pbtn { display: inline-flex; align-items: center; justify-content: center; padding: 0.5rem 1.05rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 700; font-size: 0.88rem; cursor: pointer; background: transparent; color: inherit; white-space: nowrap; }
  .pbtn:hover { background: color-mix(in srgb, var(--text-on-inverse) 12%, transparent); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .pbtn:disabled { opacity: 0.5; cursor: default; }
  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 9rem; }
    .item { grid-template-columns: 1fr; gap: 0.5rem; }
    .control { align-items: stretch; }
    .control .switch { align-self: flex-start; }
    .head h1 { font-size: 1.5rem; }
    .savebar { bottom: calc(var(--bottom-nav-height, 64px) + 0.75rem); }
  }
</style>
