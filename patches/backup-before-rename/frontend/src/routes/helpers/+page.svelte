<script lang="ts">
  // Helpers (FR-10.2 to 10.4): an owner lets someone they trust act for them
  // on one plot, for a set time. The helper uses their own account.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { page } from '$app/stores';
  import { Users, UserPlus, Copy, Check, X, Clock, History, Handshake, Store, Inbox, KeyRound, ChevronDown } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import { grantOptions, myGrants, inviteHelper, previewInvite, acceptInvite, endGrant, plotHistory } from '$lib/agents.js';

  let loading = true;
  let options: any = { capabilities: [], durations: [], default_days: 90 };
  let given: any[] = [];
  let helping: any[] = [];
  let plots: any[] = [];

  // invite form
  let form = { plot_id: '', capability: 'list', days: 90, phone: '', note: '' };
  let sending = false;
  let created: any = null;
  let copied = false;

  // a code someone sent me
  let codeInput = '';
  let invite: any = null;
  let inviteError = '';
  let accepting = false;

  let historyOpen: Record<number, any[] | null> = {};
  let showPast = false;

  $: active = given.filter((g) => g.status === 'active' || g.status === 'invited');
  $: past = given.filter((g) => g.status !== 'active' && g.status !== 'invited');
  $: listablePlots = plots.filter((p) => ['verified', 'approved', 'approve'].includes(p.status));

  const fmt = (s: string) => (s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '');
  const mk = (v: any) => (v ? `MK ${Number(v).toLocaleString()}` : 'Price on request');
  const STATUS: Record<string, string> = {
    active: 'Helping', invited: 'Waiting for a yes', revoked: 'Stopped by you', stepped_down: 'They stepped down',
    expired: 'Ended', replaced: 'Replaced'
  };

  async function load() {
    const body = await myGrants();
    given = body.given;
    helping = body.helping;
    plots = body.plots;
  }

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    const params = $page.url.searchParams;
    try {
      [options] = await Promise.all([grantOptions(), load()]);
      form.days = options.default_days;
      const wanted = params.get('plot');
      if (wanted && plots.some((p) => String(p.id) === wanted)) form.plot_id = wanted;
      else if (listablePlots.length === 1) form.plot_id = String(listablePlots[0].id);
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      loading = false;
    }
    const code = params.get('code');
    if (code) {
      codeInput = code;
      checkCode();
    }
  });

  async function checkCode() {
    inviteError = '';
    invite = null;
    if (codeInput.trim().length < 6) {
      inviteError = 'Enter the 8-letter code';
      return;
    }
    try {
      invite = await previewInvite(codeInput);
    } catch (err: any) {
      inviteError = err.message;
    }
  }

  async function sayYes() {
    accepting = true;
    try {
      await acceptInvite(codeInput);
      showToast('success', `You are now helping ${invite.owner_name}`);
      invite = null;
      codeInput = '';
      goto('/helpers', { replaceState: true });
      await load();
    } catch (err: any) {
      inviteError = err.message;
    } finally {
      accepting = false;
    }
  }

  async function sendInvite() {
    if (!form.plot_id) return showToast('error', 'Choose a plot');
    sending = true;
    try {
      created = await inviteHelper({ ...form, plot_id: Number(form.plot_id), phone: form.phone.trim() || undefined });
      copied = false;
      form.phone = '';
      form.note = '';
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      sending = false;
    }
  }

  $: inviteLink = created?.code && browser ? `${window.location.origin}/helpers?code=${created.code}` : '';
  $: shareText = created ? `I would like your help with my plot on LandLock. Open ${inviteLink} or enter the code ${created.code} on the Helpers page.` : '';

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(shareText);
      copied = true;
    } catch {
      showToast('info', `Code: ${created.code}`);
    }
  }

  async function stop(g: any, mine: boolean) {
    const who = mine ? g.owner_name : g.helper_name || 'this person';
    const ok = await confirmDialog(
      mine
        ? `You will stop helping ${who} with ${g.plot_name}. Listings you put up stay on the marketplace.`
        : g.status === 'invited'
          ? `The code for ${g.plot_name} will stop working.`
          : `${who} will no longer be able to act on ${g.plot_name}. Listings they put up stay, and you can manage them yourself.`,
      { title: mine ? 'Step down?' : g.status === 'invited' ? 'Cancel this invite?' : 'Stop their help?', confirmText: mine ? 'Step down' : 'Stop', danger: true }
    );
    if (!ok) return;
    try {
      await endGrant(g.id);
      showToast('success', mine ? 'You stepped down' : 'Done');
      if (created?.id === g.id) created = null;
      await load();
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  async function toggleHistory(g: any) {
    if (historyOpen[g.id]) {
      historyOpen = { ...historyOpen, [g.id]: null };
      return;
    }
    try {
      historyOpen = { ...historyOpen, [g.id]: await plotHistory(g.plot_id) };
    } catch (err: any) {
      showToast('error', err.message);
    }
  }
</script>

<svelte:head><title>Helpers · LandLock</title></svelte:head>

<div class="page">
  <Navbar />
  <main class="wrap">
    <header class="head">
      <h1>Helpers</h1>
      <p>Let someone you trust list a plot or answer buyers for you. They use their own account, only for the plot you choose, and you can stop it at any time.</p>
    </header>

    {#if invite}
      <section class="card invite">
        <span class="bigicon"><Handshake size={22} /></span>
        <div class="grow">
          <h2>{invite.owner_name} asked for your help</h2>
          <p class="lead"><strong>{invite.capability_label}</strong> for <strong>{invite.plot_name}</strong>{invite.district ? `, ${invite.district}` : ''}, for {invite.days} days.</p>
          <p class="muted">{invite.capability_help}</p>
          {#if invite.note}<blockquote>“{invite.note}”</blockquote>{/if}
          <div class="actions start">
            <button class="btn primary" disabled={accepting} on:click={sayYes}><Check size={16} /> Say yes</button>
            <button class="btn ghost" on:click={() => { invite = null; codeInput = ''; goto('/helpers', { replaceState: true }); }}>Not now</button>
          </div>
        </div>
      </section>
    {/if}

    {#if loading}
      <div class="card sk"><Skeleton width="40%" height="1.1rem" /><Skeleton height="0.9rem" /><Skeleton width="70%" height="0.9rem" /></div>
    {:else}
      {#if helping.length}
        <section>
          <h2 class="sec">Plots you help with</h2>
          <div class="grid">
            {#each helping as g (g.id)}
              <article class="card help">
                <span class="pill self">{g.capability_label}</span>
                <div class="grow">
                  <strong class="title">{g.plot_name}</strong>
                  <span class="sub">For {g.owner_name}{g.district ? ` · ${g.district}` : ''}</span>
                </div>
                {#if g.listing}
                  <p class="listing-line">{g.listing.status === 'active' ? 'On the marketplace' : 'Listing ' + g.listing.status}{' · '}{mk(g.listing.asking_price)}</p>
                {:else}
                  <p class="listing-line muted">Not on the marketplace yet</p>
                {/if}
                <p class="ends"><Clock size={13} /> Until {fmt(g.expires_at)}</p>
                <div class="actions start wrapbtn">
                  {#if g.powers.includes('list') && (!g.listing || g.listing.status !== 'active')}
                    <a class="btn primary sm" href={`/sell-or-lease/new?plotId=${g.plot_id}`}><Store size={15} /> List it</a>
                  {/if}
                  {#if g.listing?.status === 'active'}
                    <a class="btn ghost sm" href={`/plots/${g.plot_id}`}>See listing</a>
                  {/if}
                  {#if g.powers.includes('inquiries')}
                    <a class="btn ghost sm" href="/leads"><Inbox size={15} /> Enquiries</a>
                  {/if}
                  <button class="btn text sm" on:click={() => stop(g, true)}>Step down</button>
                </div>
              </article>
            {/each}
          </div>
        </section>
      {/if}

      {#if plots.length || !helping.length}
      <section class="card">
        <h2><span class="sicon"><UserPlus size={18} /></span> Ask someone to help</h2>
        {#if !listablePlots.length}
          <p class="muted">Once one of your plots is approved by the land registry you can ask someone to help sell or rent it. <a href="/my-plots">See my plots</a></p>
        {:else}
          <div class="field">
            <label for="plot">Which plot</label>
            <select id="plot" bind:value={form.plot_id}>
              <option value="" disabled>Choose a plot</option>
              {#each listablePlots as p}<option value={String(p.id)}>{p.name}{p.district ? ` · ${p.district}` : ''}</option>{/each}
            </select>
          </div>
          <fieldset class="field">
            <legend>What they can do</legend>
            <div class="caps">
              {#each options.capabilities as c}
                <label class="cap" class:on={form.capability === c.value}>
                  <input type="radio" name="cap" value={c.value} bind:group={form.capability} />
                  <strong>{c.label}</strong>
                  <span>{c.help}</span>
                </label>
              {/each}
            </div>
          </fieldset>
          <fieldset class="field">
            <legend>For how long</legend>
            <div class="chips">
              {#each options.durations as d}
                <button type="button" class="chip" class:on={form.days === d} on:click={() => (form.days = d)}>{d === 365 ? '1 year' : `${d} days`}</button>
              {/each}
            </div>
          </fieldset>
          <div class="two">
            <div class="field">
              <label for="phone">Their phone number <span class="opt">(optional)</span></label>
              <input id="phone" inputmode="tel" placeholder="0999 123 456" bind:value={form.phone} />
              <span class="hint">If they are on LandLock we tell them straight away. Otherwise send them the code.</span>
            </div>
            <div class="field">
              <label for="note">A note for them <span class="opt">(optional)</span></label>
              <input id="note" maxlength="300" placeholder="e.g. Please don't go below MK 4.5 million" bind:value={form.note} />
            </div>
          </div>
          <div class="actions">
            <button class="btn primary" disabled={sending || !form.plot_id} on:click={sendInvite}><UserPlus size={16} /> Create invite</button>
          </div>

          {#if created?.code}
            <div class="codebox">
              <div>
                <span class="muted small">Send them this code. It works once, for 7 days.</span>
                <div class="code">{created.code}</div>
              </div>
              <div class="actions start wrapbtn">
                <button class="btn ghost sm" on:click={copyLink}>{#if copied}<Check size={15} /> Copied{:else}<Copy size={15} /> Copy message{/if}</button>
                <a class="btn ghost sm" href={`https://wa.me/?text=${encodeURIComponent(shareText)}`} target="_blank" rel="noopener">Share on WhatsApp</a>
              </div>
            </div>
          {/if}
        {/if}
      </section>
      {/if}

      {#if active.length}
        <section>
          <h2 class="sec">People helping you</h2>
          <div class="card list">
            {#each active as g (g.id)}
              <div class="item">
                <span class="avatar">{(g.helper_name || '?').charAt(0).toUpperCase()}</span>
                <div class="grow">
                  <strong>{g.helper_name || 'Not taken up yet'}</strong>
                  <span class="sub">{g.capability_label} · {g.plot_name}</span>
                  <span class="sub">
                    {#if g.status === 'invited'}Code <b class="mono">{g.code}</b>{' · '}works until {fmt(g.invite_expires_at)}{:else}Until {fmt(g.expires_at)}{g.helper_phone ? ` · ${g.helper_phone}` : ''}{/if}
                  </span>
                  {#if historyOpen[g.id]}
                    <ul class="history">
                      {#each historyOpen[g.id] || [] as h (h.id)}
                        <li><b>{h.actor_name}</b> {h.label}{h.detail && h.action !== 'help_started' ? ` (${h.detail})` : ''}{h.via_label ? ` ${h.via_label}` : ''}<span class="when">{fmt(h.created_at)}</span></li>
                      {:else}
                        <li class="muted">Nothing changed yet.</li>
                      {/each}
                    </ul>
                  {/if}
                </div>
                <div class="side">
                  <span class="pill" class:wait={g.status === 'invited'}>{STATUS[g.status]}</span>
                  <div class="actions wrapbtn">
                    {#if g.status === 'active'}<button class="btn text sm" on:click={() => toggleHistory(g)}><History size={14} /> {historyOpen[g.id] ? 'Hide' : 'What they did'}</button>{/if}
                    <button class="btn text danger sm" on:click={() => stop(g, false)}>{g.status === 'invited' ? 'Cancel' : 'Stop'}</button>
                  </div>
                </div>
              </div>
            {/each}
          </div>
        </section>
      {/if}

      {#if past.length}
        <button class="pastbtn" on:click={() => (showPast = !showPast)}>
          <ChevronDown size={16} style={showPast ? 'transform: rotate(180deg)' : ''} /> Past help ({past.length})
        </button>
        {#if showPast}
          <div class="card list">
            {#each past as g (g.id)}
              <div class="item">
                <span class="avatar muted-av">{(g.helper_name || '?').charAt(0).toUpperCase()}</span>
                <div class="grow">
                  <strong>{g.helper_name || 'Invite not used'}</strong>
                  <span class="sub">{g.capability_label} · {g.plot_name} · {STATUS[g.status] || g.status} {fmt(g.ended_at)}</span>
                </div>
              </div>
            {/each}
          </div>
        {/if}
      {/if}

      {#if !invite}
        <section class="card codein">
          <span class="sicon"><KeyRound size={18} /></span>
          <div class="grow">
            <strong>Someone sent you a code?</strong>
            <form class="coderow" on:submit|preventDefault={checkCode}>
              <input aria-label="Invite code" placeholder="K7QM2XPA" maxlength="12" bind:value={codeInput} />
              <button class="btn ghost" type="submit">Check</button>
            </form>
            {#if inviteError}<p class="err">{inviteError}</p>{/if}
          </div>
        </section>
      {/if}
    {/if}
  </main>
</div>

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 880px; margin: 0 auto; padding: 1.5rem 1rem 5rem; display: flex; flex-direction: column; gap: 1rem; }
  .head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .head p { margin: 0.25rem 0 0; color: var(--text-muted); max-width: 60ch; }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.15rem 1.2rem; min-width: 0; }
  .sk { display: flex; flex-direction: column; gap: 0.6rem; }
  h2 { display: flex; align-items: center; gap: 0.6rem; margin: 0 0 0.8rem; font-size: 1.05rem; font-weight: 700; color: var(--text-heading); }
  h2.sec { margin: 0.4rem 0 0.6rem; }
  .sicon, .bigicon { width: 34px; height: 34px; border-radius: 11px; display: inline-flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); flex-shrink: 0; }
  .bigicon { width: 44px; height: 44px; border-radius: 14px; }
  .muted { color: var(--text-muted); }
  .small { font-size: 0.8rem; }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .sub { color: var(--text-muted); font-size: 0.83rem; overflow-wrap: anywhere; }
  .invite { display: flex; gap: 0.9rem; align-items: flex-start; border: 2px solid var(--color-primary); }
  .invite h2 { margin: 0 0 0.3rem; }
  .invite .lead { margin: 0; color: var(--text-heading); }
  .invite .muted { margin: 0.3rem 0 0; font-size: 0.88rem; }
  blockquote { margin: 0.6rem 0 0; padding: 0.5rem 0.75rem; border-left: 3px solid var(--border-strong); background: var(--surface-sunken); border-radius: 0 10px 10px 0; font-size: 0.9rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); gap: 0.8rem; }
  .pill.self { align-self: flex-start; }
  .help { display: flex; flex-direction: column; gap: 0.45rem; }
  .row { display: flex; gap: 0.6rem; align-items: flex-start; }
  .title { color: var(--text-heading); }
  .listing-line { margin: 0; font-size: 0.88rem; color: var(--text-primary); }
  .ends { margin: 0; display: inline-flex; align-items: center; gap: 4px; font-size: 0.8rem; color: var(--text-subtle); }
  .pill { font-size: 0.72rem; font-weight: 700; padding: 3px 9px; border-radius: 999px; background: var(--color-primary-soft); color: var(--color-primary); white-space: nowrap; }
  .pill.wait { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .field { display: flex; flex-direction: column; gap: 0.35rem; margin: 0 0 0.9rem; border: none; padding: 0; min-width: 0; }
  label, legend { font-weight: 600; color: var(--text-heading); font-size: 0.9rem; padding: 0; }
  .opt { color: var(--text-subtle); font-weight: 400; }
  .hint { color: var(--text-subtle); font-size: 0.78rem; }
  input, select { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 12px; padding: 0.6rem 0.75rem; font: inherit; background: var(--surface-card); color: var(--text-heading); }
  input:focus, select:focus { outline: none; border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .caps { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0.6rem; margin-top: 0.35rem; }
  .cap { display: flex; flex-direction: column; gap: 0.25rem; padding: 0.75rem 0.85rem; border: 1.5px solid var(--border); border-radius: 14px; cursor: pointer; font-weight: 400; }
  .cap input { position: absolute; opacity: 0; width: 1px; height: 1px; pointer-events: none; }
  .cap strong { color: var(--text-heading); font-size: 0.92rem; }
  .cap span { color: var(--text-muted); font-size: 0.8rem; line-height: 1.35; }
  .cap.on { border-color: var(--color-primary); background: var(--color-primary-soft); }
  .cap:focus-within { box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .chips { display: flex; gap: 0.4rem; flex-wrap: wrap; margin-top: 0.35rem; }
  .chip { border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); border-radius: 999px; padding: 0.4rem 0.85rem; font: inherit; font-size: 0.88rem; font-weight: 600; cursor: pointer; }
  .chip.on { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 0 0.8rem; }
  .actions { display: flex; gap: 0.5rem; justify-content: flex-end; }
  .actions.start { justify-content: flex-start; margin-top: 0.7rem; }
  .wrapbtn { flex-wrap: wrap; }
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; border-radius: 999px; padding: 0.55rem 1rem; font: inherit; font-weight: 700; font-size: 0.9rem; cursor: pointer; border: 1px solid transparent; text-decoration: none; white-space: nowrap; }
  .btn.sm { padding: 0.4rem 0.8rem; font-size: 0.84rem; }
  .btn:disabled { opacity: 0.6; cursor: default; }
  .btn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .btn.ghost { background: var(--surface-card); border-color: var(--border); color: var(--text-heading); }
  .btn.text { background: none; color: var(--text-muted); padding-left: 0.4rem; padding-right: 0.4rem; }
  .btn.text.danger { color: var(--color-error-text); }
  .codebox { margin-top: 1rem; display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; flex-wrap: wrap; padding: 0.9rem 1rem; border-radius: 14px; background: var(--color-success-soft); border: 1px solid var(--color-success-border); }
  .code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 1.6rem; font-weight: 800; letter-spacing: 0.18em; color: var(--text-heading); }
  .codebox .actions.start { margin-top: 0; }
  .list { padding: 0.3rem 1.2rem; }
  .item { display: flex; gap: 0.75rem; align-items: flex-start; padding: 0.85rem 0; border-top: 1px solid var(--border-subtle); }
  .item:first-child { border-top: none; }
  .item strong { color: var(--text-heading); }
  .avatar { width: 38px; height: 38px; border-radius: 50%; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; font-weight: 700; flex-shrink: 0; }
  .muted-av { background: var(--surface-sunken); color: var(--text-muted); }
  .side { display: flex; flex-direction: column; align-items: flex-end; gap: 0.3rem; }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; letter-spacing: 0.08em; color: var(--text-heading); }
  .history { list-style: none; margin: 0.5rem 0 0; padding: 0.5rem 0.7rem; background: var(--surface-sunken); border-radius: 10px; display: flex; flex-direction: column; gap: 0.35rem; font-size: 0.83rem; }
  .history .when { color: var(--text-subtle); margin-left: 0.4rem; font-size: 0.75rem; }
  .pastbtn { align-self: flex-start; display: inline-flex; align-items: center; gap: 4px; background: none; border: none; color: var(--text-muted); font: inherit; font-weight: 600; cursor: pointer; padding: 0; }
  .codein { display: flex; gap: 0.75rem; align-items: flex-start; }
  .codein strong { color: var(--text-heading); }
  .coderow { display: flex; gap: 0.5rem; margin-top: 0.5rem; max-width: 380px; }
  .coderow input { text-transform: uppercase; letter-spacing: 0.1em; }
  .err { margin: 0.4rem 0 0; color: var(--color-error-text); font-size: 0.85rem; }
  a:not(.btn) { color: var(--color-primary); font-weight: 600; }
  @media (max-width: 640px) {
    .two { grid-template-columns: 1fr; }
    .item { flex-wrap: wrap; }
    .side { flex-direction: row; align-items: center; width: 100%; justify-content: space-between; padding-left: calc(38px + 0.75rem); }
    .codebox .actions { width: 100%; }
  }
</style>
