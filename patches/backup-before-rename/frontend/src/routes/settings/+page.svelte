<script lang="ts">
  // Settings for everyone: account details, password, which SMS they get,
  // how their name shows to buyers, and light or dark mode.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { UserRound, Lock, MessageSquare, EyeOff, Palette, LifeBuoy, SlidersHorizontal, Sun, Moon, Smartphone, Check } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast } from '$lib/notify';
  import { getMe, updateMe, changePassword, getPreferences, savePreferences, getPublicSettings } from '$lib/settings.js';
  import { themeChoice, setTheme, followSystemTheme } from '$lib/theme.js';

  let me: any = null;
  let prefs: any = {};
  let support = '';
  let loading = true;

  let account = { full_name: '', email: '', phone: '' };
  let savingAccount = false;
  let password = '';
  let confirm = '';
  let savingPassword = false;
  let theme = 'system';

  $: userType = !me ? 'citizen' : me.is_superuser ? 'admin' : me.role === 'official' ? 'official' : me.role === 'chief' ? 'chief' : 'citizen';
  $: accountChanged = !!me && (account.full_name !== (me.full_name || '') || account.email !== (me.email || '') || account.phone !== (me.phone || ''));
  $: passwordProblem = !password ? '' : password.length < 8 ? 'At least 8 characters' : confirm && confirm !== password ? 'The two passwords are different' : '';

  const SMS = [
    { key: 'sms_leads', title: 'Buyers and visits', text: 'Someone is interested in your land, or a site visit is booked or changed.' },
    { key: 'sms_rentals', title: 'Renting', text: 'Applications, held units, waiting-list offers and notices on your rentals.' },
    { key: 'sms_price_alerts', title: 'Saved searches', text: 'New plots and price drops that match a search you saved with SMS on.' }
  ];
  const THEMES = [
    { key: 'light', label: 'Light', icon: Sun },
    { key: 'dark', label: 'Dark', icon: Moon },
    { key: 'system', label: 'Match my phone', icon: Smartphone }
  ];

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    theme = themeChoice();
    try {
      const [user, p, pub] = await Promise.all([getMe(), getPreferences(), getPublicSettings()]);
      me = user;
      prefs = p;
      support = pub?.support_phone || '';
      resetAccount();
    } catch (err: any) {
      if (err.status === 401) return goto('/login');
      showToast('error', err.message);
    } finally {
      loading = false;
    }
  });

  function resetAccount() {
    account = { full_name: me.full_name || '', email: me.email || '', phone: me.phone || '' };
  }

  async function saveAccount() {
    const changes: any = {};
    for (const k of ['full_name', 'email', 'phone']) if ((account as any)[k] !== (me[k] || '')) changes[k] = (account as any)[k];
    savingAccount = true;
    try {
      const saved = await updateMe(changes);
      me = { ...me, ...saved };
      resetAccount();
      try {
        const stored = JSON.parse(localStorage.getItem('user') || '{}');
        localStorage.setItem('user', JSON.stringify({ ...stored, full_name: saved.full_name, email: saved.email, phone: saved.phone }));
      } catch { /* ignore */ }
      showToast('success', 'Your details are saved');
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      savingAccount = false;
    }
  }

  async function savePassword() {
    if (password.length < 8 || password !== confirm) return;
    savingPassword = true;
    try {
      await changePassword(password);
      password = confirm = '';
      showToast('success', 'Password changed');
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      savingPassword = false;
    }
  }

  async function flip(key: string) {
    const before = prefs[key];
    prefs = { ...prefs, [key]: !before };
    try {
      prefs = await savePreferences({ [key]: prefs[key] });
      showToast('success', 'Saved', 1800);
    } catch (err: any) {
      prefs = { ...prefs, [key]: before };
      showToast('error', err.message);
    }
  }

  function pickTheme(value: string) {
    theme = value;
    if (value === 'system') followSystemTheme();
    else setTheme(value as 'light' | 'dark');
    savePreferences({ theme: value }).catch(() => {});
  }
</script>

<svelte:head>
  <title>Settings - LandLock</title>
</svelte:head>

<Navbar {userType} activeLink="/settings" userName={me?.full_name || ''} />

<div class="page">
  <div class="wrap">
    <header class="head">
      <h1>Settings</h1>
      <p>Your details, messages and how LandLock looks for you.</p>
    </header>

    {#if me?.is_superuser}
      <a class="admin-link card" href="/dashboard/admin/settings">
        <span class="sicon"><SlidersHorizontal size={18} /></span>
        <span class="grow"><strong>System settings</strong><small>Fees, hold times, photo rules, land tax and the notice for everyone</small></span>
        <span class="go">Open</span>
      </a>
    {/if}

    {#if loading}
      <div class="card"><Skeleton height="1.2rem" width="40%" /><div style="height:12px"></div><Skeleton height="2.6rem" /><div style="height:8px"></div><Skeleton height="2.6rem" /></div>
      <div class="card"><Skeleton height="1.2rem" width="30%" /><div style="height:12px"></div><Skeleton height="2.6rem" /></div>
    {:else if me}
      <section class="card">
        <h2><span class="sicon"><UserRound size={18} /></span> Your details</h2>
        <div class="grid">
          <label class="field wide">
            <span>Full name</span>
            <input bind:value={account.full_name} autocomplete="name" maxlength="120" />
          </label>
          <label class="field">
            <span>Phone</span>
            <input bind:value={account.phone} type="tel" autocomplete="tel" inputmode="tel" />
            <small>Used for sign-in and SMS.</small>
          </label>
          <label class="field">
            <span>Email</span>
            <input bind:value={account.email} type="email" autocomplete="email" />
          </label>
        </div>
        <div class="row-end">
          {#if accountChanged}<button class="pbtn" type="button" on:click={resetAccount}>Undo</button>{/if}
          <button class="pbtn primary" type="button" disabled={!accountChanged || savingAccount} on:click={saveAccount}>
            {savingAccount ? 'Saving…' : 'Save details'}
          </button>
        </div>
        <p class="note">ID check: <strong>{me.identity_status === 'verified' ? 'verified' : me.identity_status === 'not_required' ? 'not needed' : me.identity_status}</strong>.
          {#if !['verified', 'not_required', 'pending'].includes(me.identity_status)}<a href="/profile">Verify your National ID</a>{/if}</p>
      </section>

      <section class="card">
        <h2><span class="sicon"><Lock size={18} /></span> Password</h2>
        <div class="grid">
          <label class="field">
            <span>New password</span>
            <input bind:value={password} type="password" autocomplete="new-password" />
          </label>
          <label class="field">
            <span>Type it again</span>
            <input bind:value={confirm} type="password" autocomplete="new-password" />
          </label>
        </div>
        <div class="row-end">
          {#if passwordProblem}<span class="warn">{passwordProblem}</span>{/if}
          <button class="pbtn primary" type="button" disabled={!password || !!passwordProblem || confirm !== password || savingPassword} on:click={savePassword}>
            {savingPassword ? 'Changing…' : 'Change password'}
          </button>
        </div>
      </section>

      <section class="card">
        <h2><span class="sicon"><MessageSquare size={18} /></span> Text messages (SMS)</h2>
        <p class="lead">You always see these on LandLock. Choose which ones also come to your phone.</p>
        {#each SMS as s (s.key)}
          <div class="switch-row">
            <div class="grow"><strong>{s.title}</strong><small>{s.text}</small></div>
            <button type="button" class="switch" class:on={prefs[s.key]} role="switch" aria-checked={!!prefs[s.key]} aria-label={s.title} on:click={() => flip(s.key)}><span></span></button>
          </div>
        {/each}
      </section>

      <section class="card">
        <h2><span class="sicon"><EyeOff size={18} /></span> Privacy</h2>
        <div class="switch-row">
          <div class="grow"><strong>Show my full name to buyers</strong><small>Off: buyers see only your first name ({(me.full_name || '').split(' ')[0] || 'first name'}). Your phone is only shared after you accept someone.</small></div>
          <button type="button" class="switch" class:on={prefs.show_full_name} role="switch" aria-checked={!!prefs.show_full_name} aria-label="Show my full name to buyers" on:click={() => flip('show_full_name')}><span></span></button>
        </div>
      </section>

      <section class="card">
        <h2><span class="sicon"><Palette size={18} /></span> Appearance</h2>
        <div class="themes" role="radiogroup" aria-label="Theme">
          {#each THEMES as t (t.key)}
            <button type="button" class="theme" class:active={theme === t.key} role="radio" aria-checked={theme === t.key} on:click={() => pickTheme(t.key)}>
              <svelte:component this={t.icon} size={18} />
              <span>{t.label}</span>
              {#if theme === t.key}<Check size={14} />{/if}
            </button>
          {/each}
        </div>
      </section>

      <section class="card help">
        <h2><span class="sicon"><LifeBuoy size={18} /></span> Help</h2>
        <p class="lead">
          {#if support}Call or WhatsApp LandLock support on <a href="tel:{support}">{support}</a>.{:else}Ask your local land office or chief for help with LandLock.{/if}
        </p>
      </section>
    {/if}
  </div>
</div>

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 760px; margin: 0 auto; padding: 1.5rem 1.5rem 5rem; display: flex; flex-direction: column; gap: 1rem; }
  .head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .head p { margin: 0.25rem 0 0; color: var(--text-muted); }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; min-width: 0; }
  h2 { display: flex; align-items: center; gap: 0.6rem; margin: 0 0 0.9rem; font-size: 1.05rem; font-weight: 700; color: var(--text-heading); }
  .sicon { width: 34px; height: 34px; border-radius: 11px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); flex-shrink: 0; }
  .lead { margin: -0.3rem 0 0.6rem; color: var(--text-muted); font-size: 0.9rem; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0.8rem; }
  .field { display: flex; flex-direction: column; gap: 0.3rem; min-width: 0; }
  .field.wide { grid-column: 1 / -1; }
  .field span { font-size: 0.8rem; font-weight: 600; color: var(--text-muted); }
  .field small { font-size: 0.75rem; color: var(--text-muted); }
  input { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 12px; padding: 0.65rem 0.8rem; font: inherit; background: var(--surface-card); color: var(--text-heading); }
  input:focus { outline: none; border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .row-end { display: flex; justify-content: flex-end; align-items: center; gap: 0.5rem; margin-top: 0.9rem; flex-wrap: wrap; }
  .warn { color: var(--color-amber-text); font-size: 0.85rem; font-weight: 600; margin-right: auto; }
  .note { margin: 0.9rem 0 0; padding-top: 0.8rem; border-top: 1px solid var(--border-subtle); font-size: 0.85rem; color: var(--text-muted); }
  .note a, .lead a { color: var(--color-primary); font-weight: 600; }
  .pbtn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.6rem 1.15rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; background: var(--surface-sunken); color: var(--text-heading); white-space: nowrap; }
  .pbtn:hover { background: var(--surface-hover); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .pbtn.primary:hover { background: var(--color-primary-hover); }
  .pbtn:disabled { opacity: 0.5; cursor: default; }
  .switch-row { display: flex; align-items: center; gap: 1rem; padding: 0.75rem 0; border-top: 1px solid var(--border-subtle); }
  .switch-row:first-of-type { border-top: none; }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .grow strong { color: var(--text-heading); font-size: 0.95rem; }
  .grow small { color: var(--text-muted); font-size: 0.82rem; line-height: 1.4; }
  .switch { position: relative; width: 46px; height: 28px; border-radius: 999px; border: none; background: var(--border-strong); cursor: pointer; flex-shrink: 0; transition: background 0.15s; }
  .switch span { position: absolute; top: 3px; left: 3px; width: 22px; height: 22px; border-radius: 50%; background: var(--surface-card); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.25); transition: transform 0.15s; }
  .switch.on { background: var(--color-primary); }
  .switch.on span { transform: translateX(18px); }
  .switch:focus-visible { outline: 3px solid var(--color-primary-soft); }
  .themes { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.6rem; }
  .theme { display: flex; flex-direction: column; align-items: center; gap: 0.35rem; padding: 0.9rem 0.5rem; border-radius: 14px; border: 2px solid var(--border-subtle); background: var(--surface-muted); color: var(--text-body); font: inherit; font-size: 0.85rem; font-weight: 600; cursor: pointer; text-align: center; }
  .theme.active { border-color: var(--color-primary); color: var(--color-primary); background: var(--color-primary-soft); }
  .admin-link { display: flex; align-items: center; gap: 0.8rem; text-decoration: none; color: var(--text-body); }
  .admin-link small { display: block; color: var(--text-muted); font-size: 0.82rem; }
  .admin-link strong { color: var(--text-heading); }
  .admin-link .go { font-weight: 700; color: var(--color-primary); font-size: 0.9rem; }
  .admin-link:hover { outline: 2px solid var(--color-primary-soft); }
  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 6rem; }
    .grid { grid-template-columns: 1fr; }
    .head h1 { font-size: 1.5rem; }
  }
</style>
