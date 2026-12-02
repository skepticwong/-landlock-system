<script>
  // Shared frame for the chief and official pages: navbar, pill tabs for the
  // role's sections, a page heading, and the shared card/list styles that the
  // citizen dashboard uses. Pages put their content in the default slot and
  // optional header buttons in the "actions" slot.
  import { CalendarDays, ArrowLeft } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';

  export let role = 'chief'; // 'chief' | 'official'
  export let active = '';
  export let title = '';
  export let subtitle = '';
  export let userName = '';
  export let backHref = '';
  export let backLabel = 'Back';
  export let counts = {}; // optional badge numbers by tab href
  // kit: turn on the shared card/list/button classes below. Older pages that
  // bring their own .card styles leave it off.
  export let kit = false;

  const TABS = {
    chief: [
      { label: 'Overview', href: '/dashboard/chief' },
      { label: 'Pending', href: '/dashboard/chief/pending' },
      { label: 'Verified', href: '/dashboard/chief/verified' },
      { label: 'Disputed', href: '/dashboard/chief/disputed' },
      { label: 'Reports', href: '/dashboard/chief/reports' }
    ],
    official: [
      { label: 'Overview', href: '/dashboard/official' },
      { label: 'Caseload', href: '/dashboard/official/caseload' },
      { label: 'Verified', href: '/dashboard/official/verified' },
      { label: 'Register plot', href: '/register-plot' },
      { label: 'Register citizen', href: '/dashboard/register-citizen' },
      { label: 'Chiefs', href: '/dashboard/official/register-chief' },
      { label: 'Chief areas', href: '/dashboard/official/chief-areas' },
      { label: 'Reports', href: '/dashboard/official/reports' }
    ]
  };
  $: tabs = TABS[role] || [];

  const today = new Date().toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
</script>

<Navbar userType={role} activeLink={active} userName={userName || (role === 'chief' ? 'Chief' : 'Official')} showNotification={false} />

<div class="staff" class:kit>
  <div class="staff-wrap">
    <div class="staff-top">
      <nav class="staff-pills" aria-label="Sections">
        {#each tabs as tab}
          <a class="staff-pill" class:active={tab.href === active} href={tab.href}>
            {tab.label}
            {#if counts[tab.href]}<span class="staff-count">{counts[tab.href]}</span>{/if}
          </a>
        {/each}
      </nav>
      <span class="staff-date"><CalendarDays size={16} /> {today}</span>
    </div>

    {#if title}
      <header class="staff-head">
        <div>
          {#if backHref}
            <a class="staff-back" href={backHref}><ArrowLeft size={16} /> {backLabel}</a>
          {/if}
          <h1>{title}</h1>
          {#if subtitle}<p>{subtitle}</p>{/if}
        </div>
        <div class="staff-actions"><slot name="actions" /></div>
      </header>
    {/if}

    <slot />
  </div>
</div>

<style>
  :global(body:has(.staff)) { background: var(--surface-canvas); }
  .staff { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .staff-wrap { max-width: 1240px; margin: 0 auto; padding: 1.25rem 1.5rem 3rem; }

  .staff-top { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
  .staff-pills { display: flex; gap: 0.5rem; overflow-x: auto; scrollbar-width: none; min-width: 0; }
  .staff-pills::-webkit-scrollbar { display: none; }
  .staff-pill { display: inline-flex; align-items: center; gap: 6px; padding: 0.55rem 1.1rem; border-radius: var(--radius-pill); background: var(--surface-card); color: var(--text-primary); font-weight: 600; font-size: 0.9rem; text-decoration: none; white-space: nowrap; }
  .staff-pill:hover { background: var(--color-primary-soft); }
  .staff-pill.active { background: var(--color-primary); color: var(--text-on-primary); }
  .staff-count { min-width: 20px; height: 20px; padding: 0 6px; border-radius: 999px; background: var(--color-danger); color: #fff; font-size: 0.75rem; display: inline-flex; align-items: center; justify-content: center; }
  .staff-date { flex-shrink: 0; display: inline-flex; align-items: center; gap: 6px; padding: 0.55rem 1rem; border-radius: var(--radius-pill); background: var(--surface-card); color: var(--text-muted); font-size: 0.875rem; font-weight: 600; }

  .staff-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin: 1.5rem 0 1.25rem; }
  .staff-head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .staff-head p { margin: 0.25rem 0 0; color: var(--text-muted); font-size: 0.9375rem; }
  .staff-back { display: inline-flex; align-items: center; gap: 4px; margin-bottom: 0.5rem; font-size: 0.875rem; font-weight: 600; color: var(--color-primary); text-decoration: none; }
  .staff-actions { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .staff-actions:empty { display: none; }

  /* ── Shared building blocks for the pages inside ── */
  .staff.kit :global(.card) { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; border: none; }
  .staff.kit :global(.kpis) { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; margin-bottom: 1rem; }
  .staff.kit :global(.kpi) { display: flex; align-items: center; gap: 0.875rem; text-decoration: none; color: inherit; transition: transform 0.15s; }
  .staff.kit :global(a.kpi:hover) { transform: translateY(-2px); }
  .staff.kit :global(.kpi-icon) { width: 44px; height: 44px; border-radius: 14px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; background: var(--color-primary-soft); color: var(--color-primary); }
  .staff.kit :global(.kpi-text) { display: flex; flex-direction: column; min-width: 0; }
  .staff.kit :global(.kpi-text strong) { font-size: 1.75rem; line-height: 1.1; font-weight: 700; color: var(--text-heading); }
  .staff.kit :global(.kpi-text span) { font-size: 0.875rem; color: var(--text-muted); }
  .staff.kit :global(.kpi.hero) { background: var(--color-primary); color: var(--text-on-primary); }
  .staff.kit :global(.kpi.hero.hot) { background: var(--color-danger); }
  .staff.kit :global(.kpi.hero .kpi-icon) { background: rgba(255, 255, 255, 0.18); color: #fff; }
  .staff.kit :global(.kpi.hero .kpi-text strong) { color: #fff; }
  .staff.kit :global(.kpi.hero .kpi-text span) { color: rgba(255, 255, 255, 0.9); }

  .staff.kit :global(.grid2) { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 1rem; align-items: start; }
  .staff.kit :global(.col) { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }
  .staff.kit :global(.card-head) { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; margin-bottom: 0.75rem; }
  .staff.kit :global(.card-head h2) { display: flex; align-items: center; gap: 0.5rem; font-size: 1.0625rem; font-weight: 700; margin: 0; color: var(--text-heading); }
  .staff.kit :global(.link) { display: inline-flex; align-items: center; gap: 2px; font-size: 0.875rem; font-weight: 600; color: var(--color-primary); text-decoration: none; background: none; border: none; cursor: pointer; }

  .staff.kit :global(.row) { display: flex; align-items: center; gap: 0.875rem; padding: 0.75rem; margin: 0 -0.75rem; border-radius: 14px; text-decoration: none; color: inherit; }
  .staff.kit :global(a.row:hover) { background: var(--surface-muted); }
  .staff.kit :global(.row-icon) { width: 40px; height: 40px; border-radius: 12px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); flex-shrink: 0; font-weight: 700; }
  .staff.kit :global(.row-icon.warn) { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .staff.kit :global(.row-icon.bad) { background: var(--color-danger-soft); color: var(--color-danger); }
  .staff.kit :global(.row-text) { display: flex; flex-direction: column; min-width: 0; flex: 1; }
  .staff.kit :global(.row-text strong) { font-weight: 600; color: var(--text-heading); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .staff.kit :global(.row-text > span) { display: flex; align-items: center; gap: 4px; font-size: 0.8125rem; color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .staff.kit :global(.row .chev) { color: var(--text-subtle); flex-shrink: 0; }
  .staff.kit :global(.row-meta) { font-size: 0.8125rem; color: var(--text-muted); white-space: nowrap; }

  .staff.kit :global(.status) { font-size: 0.75rem; font-weight: 700; padding: 0.3rem 0.7rem; border-radius: var(--radius-pill); white-space: nowrap; text-transform: capitalize; }
  .staff.kit :global(.status.ok) { background: var(--color-primary-soft); color: var(--color-primary); }
  .staff.kit :global(.status.wait) { background: var(--color-warning-soft); color: var(--color-amber-text); }
  .staff.kit :global(.status.bad) { background: var(--color-danger-soft); color: var(--color-danger); }

  .staff.kit :global(.empty) { color: var(--text-muted); font-size: 0.9375rem; margin: 0.25rem 0; }
  .staff.kit :global(.empty-big) { text-align: center; padding: 2.5rem 1rem; display: flex; flex-direction: column; align-items: center; gap: 0.5rem; }
  .staff.kit :global(.empty-big .empty-icon) { width: 56px; height: 56px; border-radius: 18px; background: var(--color-primary-soft); color: var(--color-primary); display: flex; align-items: center; justify-content: center; margin-bottom: 0.25rem; }
  .staff.kit :global(.empty-big h3) { margin: 0; font-size: 1.0625rem; color: var(--text-heading); }
  .staff.kit :global(.empty-big p) { margin: 0; color: var(--text-muted); font-size: 0.9rem; max-width: 380px; }
  .staff.kit :global(.error-text) { color: var(--color-error-text); }

  .staff.kit :global(.pbtn) { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.6rem 1.1rem; border-radius: var(--radius-pill); border: none; font-weight: 600; font-size: 0.875rem; cursor: pointer; text-decoration: none; background: var(--surface-sunken); color: var(--text-heading); transition: background 0.15s, opacity 0.15s; }
  .staff.kit :global(.pbtn:hover) { background: var(--surface-hover); }
  .staff.kit :global(.pbtn.primary) { background: var(--color-primary); color: var(--text-on-primary); }
  .staff.kit :global(.pbtn.primary:hover) { background: var(--color-primary-hover); }
  .staff.kit :global(.pbtn.danger) { background: var(--color-danger-soft); color: var(--color-danger); }
  .staff.kit :global(.pbtn.danger:hover) { background: var(--color-danger); color: #fff; }
  .staff.kit :global(.pbtn:disabled) { opacity: 0.5; cursor: not-allowed; }

  @media (max-width: 960px) {
    .staff.kit :global(.grid2) { grid-template-columns: 1fr; }
  }
  @media (max-width: 760px) {
    .staff-wrap { padding: 1rem 1rem 6rem; }
    .staff-date { display: none; }
    .staff-head h1 { font-size: 1.5rem; }
    .staff.kit :global(.kpis) { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.75rem; }
    .staff.kit :global(.kpi-text strong) { font-size: 1.5rem; }
  }
</style>
