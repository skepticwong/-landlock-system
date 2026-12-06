<script lang="ts">
  // Company profile (FR-10.5 to 10.7): a team of personal accounts working
  // under one business. Listings can go up under it once an admin has
  // checked the registration certificate.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { Briefcase, BadgeCheck, Clock, AlertTriangle, UserPlus, Upload, ExternalLink, Store, Trash2, Pencil, Inbox, HandCoins, Users, ArrowRightLeft, ChevronRight } from 'lucide-svelte';
  import { workspace, switchTo } from '$lib/workspace.js';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import { getMe } from '$lib/settings.js';
  import { ORG_KINDS, ORG_ROLES, myOrgs, createOrg, updateOrg, resendOrgDocument, addMember, changeMember, removeMember } from '$lib/agents.js';

  let me: any = null;
  let orgs: any[] = [];
  let pick = 0;
  let loading = true;

  // start a company
  let draft = { name: '', reg_number: '', kind: 'agency', phone: '', email: '', district: '', about: '' };
  let file: File | null = null;
  let creating = false;
  let startOpen = false;

  // edit details
  let editing = false;
  let details: any = {};
  // add to team
  let newPhone = '';
  let newRole = 'agent';
  let adding = false;
  let resendFile: File | null = null;

  $: org = orgs[pick];
  $: canManage = org && ['owner', 'manager'].includes(org.my_role);
  $: isOwner = org?.my_role === 'owner';

  const fmt = (s: string) => (s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '');
  const mk = (v: any) => (v ? `MK ${Number(v).toLocaleString()}` : 'Price on request');
  const kindLabel = (k: string) => ORG_KINDS.find((x) => x.value === k)?.label || 'Business';

  async function load() {
    orgs = await myOrgs();
    const ws = $workspace ? orgs.findIndex((o) => o.id === $workspace.id) : -1;
    if (ws >= 0) pick = ws;
    if (pick >= orgs.length) pick = 0;
  }
  $: inCompany = !!$workspace && org?.id === $workspace.id;
  $: w = org?.work || { enquiries_new: 0, conversations: 0, offers_live: 0, listings_live: 0, needs: [] };
  const when = (s: string) => (s ? new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '');

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) return goto('/login');
    try {
      [me] = await Promise.all([getMe(), load()]);
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      loading = false;
    }
  });

  function pickFile(e: Event, which: 'new' | 'resend') {
    const f = (e.target as HTMLInputElement).files?.[0] || null;
    if (f && f.size > 8 * 1024 * 1024) {
      showToast('error', 'The document must be 8 MB or smaller');
      return;
    }
    if (which === 'new') file = f;
    else resendFile = f;
  }

  async function start() {
    if (draft.name.trim().length < 3) return showToast('error', "Enter the company's registered name");
    if (!draft.reg_number.trim()) return showToast('error', 'Enter the registration number');
    if (!file) return showToast('error', 'Attach the registration certificate');
    creating = true;
    try {
      await createOrg(draft, file);
      showToast('success', 'Sent. An admin will check the certificate.');
      startOpen = false;
      await load();
      pick = orgs.length - 1;
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      creating = false;
    }
  }

  function startEdit() {
    details = { phone: org.phone || '', email: org.email || '', district: org.district || '', about: org.about || '', kind: org.kind || 'other' };
    editing = true;
  }

  async function saveDetails() {
    try {
      const updated = await updateOrg(org.id, details);
      orgs = orgs.map((o, i) => (i === pick ? updated : o));
      editing = false;
      showToast('success', 'Saved');
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  async function resend() {
    if (!resendFile) return showToast('error', 'Choose the document first');
    try {
      const updated = await resendOrgDocument(org.id, resendFile);
      orgs = orgs.map((o, i) => (i === pick ? updated : o));
      resendFile = null;
      showToast('success', 'Sent again. An admin will check it.');
    } catch (err: any) {
      showToast('error', err.message);
    }
  }

  async function add() {
    if (newPhone.trim().length < 9) return showToast('error', 'Enter their phone number');
    adding = true;
    try {
      const updated = await addMember(org.id, newPhone.trim(), newRole);
      orgs = orgs.map((o, i) => (i === pick ? updated : o));
      newPhone = '';
      showToast('success', 'Added to the team');
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      adding = false;
    }
  }

  async function setRole(m: any, role: string) {
    try {
      const updated = await changeMember(org.id, m.user_id, role);
      orgs = orgs.map((o, i) => (i === pick ? updated : o));
    } catch (err: any) {
      showToast('error', err.message);
      orgs = [...orgs];
    }
  }

  async function remove(m: any) {
    const self = m.user_id === me?.id;
    const ok = await confirmDialog(
      self ? `You will leave ${org.name}. Listings you put up stay with the company.` : `${m.name} will leave ${org.name}. Listings they put up stay with the company.`,
      { title: self ? 'Leave this company?' : 'Remove from the team?', confirmText: self ? 'Leave' : 'Remove', danger: true }
    );
    if (!ok) return;
    try {
      await removeMember(org.id, m.user_id);
      await load();
      showToast('success', self ? 'You left the company' : 'Removed');
    } catch (err: any) {
      showToast('error', err.message);
    }
  }
</script>

<svelte:head><title>Company · LandLock</title></svelte:head>

<div class="page">
  <Navbar />
  <main class="wrap">
    {#if loading}
      <div class="card sk"><Skeleton width="40%" height="1.4rem" /><Skeleton height="0.9rem" /><Skeleton width="60%" height="0.9rem" /></div>
    {:else}
      {#if orgs.length > 1 && !$workspace}
        <div class="switch">
          {#each orgs as o, i}<button class:on={i === pick} on:click={() => { pick = i; editing = false; }}>{o.name}</button>{/each}
        </div>
      {/if}

      {#if org}
        <header class="card hero">
          <span class="logo">{org.name.charAt(0).toUpperCase()}</span>
          <div class="grow">
            <h1>{org.name}</h1>
            <span class="sub">{kindLabel(org.kind)}{org.district ? ` · ${org.district}` : ''} · Reg. {org.reg_number}</span>
            <span class="sub">You are {ORG_ROLES.find((r) => r.value === org.my_role)?.label.toLowerCase()}</span>
          </div>
          <div class="heroacts">
            {#if org.verified}
              <a class="btn ghost sm" href={`/companies/${org.id}`}>Public page <ExternalLink size={14} /></a>
            {/if}
            {#if !inCompany}
              <button class="btn primary sm" on:click={() => switchTo(org)}><ArrowRightLeft size={14} /> Work as {org.name}</button>
            {/if}
          </div>
        </header>

        {#if inCompany && org.verified}
          <section class="kpis" aria-label="Company summary">
            <a class="card kpi hot" href="/leads"><span class="kic"><Inbox size={18} /></span><strong>{w.enquiries_new}</strong><span>New enquiries</span></a>
            <a class="card kpi" href="/leads"><span class="kic"><HandCoins size={18} /></span><strong>{w.offers_live}</strong><span>Live offers</span></a>
            <a class="card kpi" href="#listings"><span class="kic"><Store size={18} /></span><strong>{w.listings_live}</strong><span>{org.my_role === 'agent' ? 'Your live listings' : 'Live listings'}</span></a>
            <a class="card kpi" href="#team"><span class="kic"><Users size={18} /></span><strong>{org.team.length}</strong><span>In the team</span></a>
          </section>

          <section class="card">
            <div class="cardhead"><h2>Needs the company</h2>{#if w.needs.length}<span class="count">{w.needs.length}</span>{/if}</div>
            {#each w.needs.slice(0, 8) as n}
              <a class="item link need" href={n.href}>
                <span class="nic {n.kind}">{#if n.kind === 'offer'}<HandCoins size={17} />{:else}<Inbox size={17} />{/if}</span>
                <span class="grow"><strong>{n.title}</strong><span class="sub">{n.text} · {when(n.at)}</span></span>
                <span class="cta">{n.cta} <ChevronRight size={14} /></span>
              </a>
            {:else}
              <p class="muted small0">Nothing waiting. New enquiries and offers on {org.my_role === 'agent' ? 'your' : 'the company\'s'} listings show up here.</p>
            {/each}
          </section>
        {/if}

        {#if org.verification_status === 'pending'}
          <div class="banner wait"><Clock size={18} /><div><strong>We are checking your registration certificate.</strong> Until then the company page is hidden and listings cannot go up under it.</div></div>
        {:else if org.verification_status === 'rejected'}
          <div class="banner bad">
            <AlertTriangle size={18} />
            <div class="grow">
              <strong>Not verified yet.</strong> {org.review_note || ''}
              {#if canManage}
                <div class="resend">
                  <label class="filebtn"><Upload size={15} /> {resendFile ? resendFile.name : 'Choose a new document'}<input type="file" accept=".pdf,image/jpeg,image/png" on:change={(e) => pickFile(e, 'resend')} /></label>
                  <button class="btn primary sm" disabled={!resendFile} on:click={resend}>Send again</button>
                </div>
              {/if}
            </div>
          </div>
        {:else}
          <div class="banner ok"><BadgeCheck size={18} /><div><strong>Verified</strong> on {fmt(org.verified_at)}. Your team can list plots under the company.</div></div>
        {/if}

        <section class="card">
          <div class="cardhead">
            <h2>About</h2>
            {#if canManage && !editing}<button class="btn text sm" on:click={startEdit}><Pencil size={14} /> Edit</button>{/if}
          </div>
          {#if editing}
            <div class="two">
              <div class="field"><label for="kind">Kind of business</label>
                <select id="kind" bind:value={details.kind}>{#each ORG_KINDS as k}<option value={k.value}>{k.label}</option>{/each}</select></div>
              <div class="field"><label for="district">District</label><input id="district" bind:value={details.district} /></div>
              <div class="field"><label for="phone">Business phone</label><input id="phone" inputmode="tel" bind:value={details.phone} /></div>
              <div class="field"><label for="email">Business email</label><input id="email" type="email" bind:value={details.email} /></div>
            </div>
            <div class="field"><label for="about">About the company</label><textarea id="about" rows="3" maxlength="1000" bind:value={details.about}></textarea></div>
            <div class="actions"><button class="btn ghost" on:click={() => (editing = false)}>Cancel</button><button class="btn primary" on:click={saveDetails}>Save</button></div>
          {:else}
            <p class="about">{org.about || 'No description yet.'}</p>
            <dl>
              <div><dt>Phone</dt><dd>{org.phone || '—'}</dd></div>
              <div><dt>Email</dt><dd>{org.email || '—'}</dd></div>
            </dl>
          {/if}
        </section>

        <section class="card">
          <h2 id="team">Team ({org.team.length})</h2>
          <div class="list">
            {#each org.team as m (m.user_id)}
              <div class="item">
                <span class="avatar">{m.name.charAt(0).toUpperCase()}</span>
                <div class="grow">
                  <strong>{m.name}{m.user_id === me?.id ? ' (you)' : ''}</strong>
                  <span class="sub">{m.phone || ''}{m.phone ? ' · ' : ''}joined {fmt(m.joined_at)}</span>
                </div>
                {#if isOwner && m.user_id !== me?.id}
                  <select class="rolesel" aria-label={`Role for ${m.name}`} value={m.member_role} on:change={(e) => setRole(m, e.currentTarget.value)}>
                    {#each ORG_ROLES as r}<option value={r.value}>{r.label}</option>{/each}
                  </select>
                {:else}
                  <span class="pill">{m.role_label}</span>
                {/if}
                {#if m.user_id === me?.id || (canManage && (isOwner || m.member_role === 'agent'))}
                  <button class="icon" aria-label={m.user_id === me?.id ? 'Leave the company' : `Remove ${m.name}`} title={m.user_id === me?.id ? 'Leave' : 'Remove'} on:click={() => remove(m)}><Trash2 size={16} /></button>
                {/if}
              </div>
            {/each}
          </div>
          {#if canManage}
            <div class="addrow">
              <input aria-label="Phone number of the person to add" inputmode="tel" placeholder="Their phone number" bind:value={newPhone} />
              <select aria-label="Their role" bind:value={newRole}>
                {#each ORG_ROLES.filter((r) => isOwner || r.value !== 'owner') as r}<option value={r.value}>{r.label}</option>{/each}
              </select>
              <button class="btn primary" disabled={adding} on:click={add}><UserPlus size={16} /> Add</button>
            </div>
            <p class="hint">{ORG_ROLES.find((r) => r.value === newRole)?.help}. They need a LandLock account first.</p>
          {/if}
        </section>

        <section class="card">
          <div class="cardhead">
            <h2 id="listings">Company listings ({org.listings.length})</h2>
            {#if org.verified}<a class="btn ghost sm" href="/my-plots"><Store size={14} /> List a plot</a>{/if}
          </div>
          {#if org.listings.length}
            <div class="list">
              {#each org.listings as l (l.id)}
                <a class="item link" href={`/plots/${l.plot_id}`}>
                  <div class="grow">
                    <strong>{l.title}</strong>
                    <span class="sub">{mk(l.asking_price)} · {l.location || ''} · by {l.agent_name || 'Unknown'}</span>
                  </div>
                  <span class="pill" class:off={l.status !== 'active'}>{l.status === 'active' ? 'Live' : l.status}</span>
                </a>
              {/each}
            </div>
          {:else}
            <p class="muted">{org.verified ? 'When you list a plot, choose the company on the listing form and it shows up here.' : 'Listings can go up under the company once it is verified.'}</p>
          {/if}
        </section>
      {/if}

      {#if !orgs.length || startOpen}
        <section class="card">
          {#if !orgs.length}
            <span class="bigicon"><Briefcase size={24} /></span>
            <h1 class="title">Put your business on LandLock</h1>
            <p class="muted lead">For estate agencies, developers and landlords. Your team works from their own accounts, and buyers see your company name on every listing. An admin checks your registration certificate first.</p>
          {:else}
            <h2>Start another company</h2>
          {/if}
          {#if me && me.identity_status !== 'verified' && !me.is_superuser}
            <div class="banner wait"><AlertTriangle size={18} /><div>Verify your National ID first. <a href="/profile">Go to my profile</a></div></div>
          {:else}
            <div class="two">
              <div class="field"><label for="n">Registered name</label><input id="n" maxlength="120" placeholder="e.g. Kwacha Homes Ltd" bind:value={draft.name} /></div>
              <div class="field"><label for="r">Registration number</label><input id="r" maxlength="60" placeholder="From the certificate" bind:value={draft.reg_number} /></div>
              <div class="field"><label for="k">Kind of business</label>
                <select id="k" bind:value={draft.kind}>{#each ORG_KINDS as k}<option value={k.value}>{k.label}</option>{/each}</select></div>
              <div class="field"><label for="d">District</label><input id="d" maxlength="60" placeholder="e.g. Lilongwe" bind:value={draft.district} /></div>
              <div class="field"><label for="p">Business phone</label><input id="p" inputmode="tel" bind:value={draft.phone} /></div>
              <div class="field"><label for="e">Business email <span class="opt">(optional)</span></label><input id="e" type="email" bind:value={draft.email} /></div>
            </div>
            <div class="field"><label for="a">About <span class="opt">(optional)</span></label><textarea id="a" rows="3" maxlength="1000" bind:value={draft.about}></textarea></div>
            <div class="field">
              <span class="lbl">Registration certificate</span>
              <label class="filebtn big"><Upload size={16} /> {file ? file.name : 'Choose a PDF or photo (up to 8 MB)'}<input type="file" accept=".pdf,image/jpeg,image/png" on:change={(e) => pickFile(e, 'new')} /></label>
              <span class="hint">Only admins see this document.</span>
            </div>
            <div class="actions">
              {#if orgs.length}<button class="btn ghost" on:click={() => (startOpen = false)}>Cancel</button>{/if}
              <button class="btn primary" disabled={creating} on:click={start}>Send for checks</button>
            </div>
          {/if}
        </section>
      {:else}
        <button class="startbtn" on:click={() => (startOpen = true)}>+ Start another company</button>
      {/if}
    {/if}
  </main>
</div>

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 860px; margin: 0 auto; padding: 1.5rem 1rem 5rem; display: flex; flex-direction: column; gap: 1rem; }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.15rem 1.2rem; min-width: 0; }
  .sk { display: flex; flex-direction: column; gap: 0.6rem; }
  h1 { margin: 0; font-size: 1.5rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); overflow-wrap: anywhere; }
  h1.title { margin: 0.7rem 0 0.3rem; }
  h2 { margin: 0 0 0.7rem; font-size: 1.05rem; font-weight: 700; color: var(--text-heading); }
  .cardhead { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; margin-bottom: 0.5rem; }
  .cardhead h2 { margin: 0; }
  .lead { margin: 0 0 1rem; max-width: 62ch; }
  .muted { color: var(--text-muted); }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .sub { color: var(--text-muted); font-size: 0.85rem; overflow-wrap: anywhere; }
  .switch { display: flex; gap: 0.4rem; flex-wrap: wrap; }
  .switch button { border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); border-radius: 999px; padding: 0.4rem 0.9rem; font: inherit; font-weight: 600; cursor: pointer; }
  .switch button.on { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .heroacts { display: flex; gap: 0.5rem; flex-wrap: wrap; }
  .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.75rem; }
  .kpi { display: flex; flex-direction: column; gap: 2px; text-decoration: none; color: inherit; }
  .kpi strong { font-size: 1.6rem; font-weight: 800; color: var(--text-heading); line-height: 1.1; margin-top: 0.4rem; }
  .kpi > span:last-child { font-size: 0.85rem; color: var(--text-muted); }
  .kic { width: 34px; height: 34px; border-radius: 11px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); }
  .kpi.hot { background: var(--color-primary); }
  .kpi.hot strong, .kpi.hot > span:last-child { color: var(--text-on-primary); }
  .kpi.hot .kic { background: rgba(255, 255, 255, 0.18); color: var(--text-on-primary); }
  .count { min-width: 24px; height: 24px; padding: 0 8px; border-radius: 999px; background: var(--color-primary); color: var(--text-on-primary); font-size: 0.8rem; font-weight: 700; display: inline-flex; align-items: center; justify-content: center; }
  .nic { width: 36px; height: 36px; border-radius: 11px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--color-blue-soft); color: var(--color-blue-text); }
  .nic.offer { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .cta { display: inline-flex; align-items: center; gap: 2px; font-weight: 700; font-size: 0.85rem; color: var(--color-primary); white-space: nowrap; }
  .small0 { margin: 0; font-size: 0.9rem; }
  h2[id] { scroll-margin-top: 140px; }
  .hero { display: flex; gap: 0.9rem; align-items: center; flex-wrap: wrap; }
  .logo { width: 56px; height: 56px; border-radius: 16px; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; font-size: 1.5rem; font-weight: 800; flex-shrink: 0; }
  .bigicon { width: 48px; height: 48px; border-radius: 15px; display: inline-flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); }
  .banner { display: flex; gap: 0.6rem; align-items: flex-start; padding: 0.8rem 1rem; border-radius: 14px; font-size: 0.9rem; border: 1px solid; }
  .banner :global(svg) { flex-shrink: 0; margin-top: 2px; }
  .banner.wait { background: var(--color-amber-soft); border-color: var(--color-amber-border); color: var(--color-amber-text); }
  .banner.bad { background: var(--color-error-soft); border-color: var(--color-error-border); color: var(--color-error-text); }
  .banner.ok { background: var(--color-success-soft); border-color: var(--color-success-border); color: var(--color-success-text); }
  .banner a { color: inherit; font-weight: 700; }
  .resend { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.6rem; align-items: center; }
  .about { margin: 0 0 0.6rem; white-space: pre-line; }
  dl { display: flex; gap: 1.5rem; flex-wrap: wrap; margin: 0; }
  dt { font-size: 0.75rem; color: var(--text-subtle); font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }
  dd { margin: 0; color: var(--text-heading); font-weight: 600; overflow-wrap: anywhere; }
  .list { display: flex; flex-direction: column; }
  .item { display: flex; gap: 0.7rem; align-items: center; padding: 0.7rem 0; border-top: 1px solid var(--border-subtle); color: inherit; text-decoration: none; }
  .item:first-child { border-top: none; }
  .item strong { color: var(--text-heading); overflow-wrap: anywhere; }
  .item.link:hover strong { color: var(--color-primary); }
  .avatar { width: 36px; height: 36px; border-radius: 50%; background: var(--color-primary-soft); color: var(--color-primary); display: flex; align-items: center; justify-content: center; font-weight: 700; flex-shrink: 0; }
  .pill { font-size: 0.75rem; font-weight: 700; padding: 3px 9px; border-radius: 999px; background: var(--color-primary-soft); color: var(--color-primary); white-space: nowrap; text-transform: capitalize; }
  .pill.off { background: var(--surface-sunken); color: var(--text-muted); }
  .rolesel { width: auto; padding: 0.35rem 0.6rem; font-size: 0.85rem; }
  .icon { border: none; background: none; color: var(--text-muted); cursor: pointer; padding: 0.4rem; border-radius: 8px; display: inline-flex; }
  .icon:hover { color: var(--color-error-text); background: var(--color-error-soft); }
  .addrow { display: grid; grid-template-columns: 1fr auto auto; gap: 0.5rem; margin-top: 0.8rem; }
  .addrow select { width: auto; }
  .hint { color: var(--text-subtle); font-size: 0.78rem; margin: 0.35rem 0 0; }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 0 0.8rem; }
  .field { display: flex; flex-direction: column; gap: 0.35rem; margin-bottom: 0.85rem; min-width: 0; }
  label, .lbl { font-weight: 600; color: var(--text-heading); font-size: 0.9rem; }
  .opt { color: var(--text-subtle); font-weight: 400; }
  input, select, textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 12px; padding: 0.6rem 0.75rem; font: inherit; background: var(--surface-card); color: var(--text-heading); }
  textarea { resize: vertical; }
  input:focus, select:focus, textarea:focus { outline: none; border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .filebtn { display: inline-flex; align-items: center; gap: 6px; border: 1.5px dashed var(--border-strong); border-radius: 12px; padding: 0.55rem 0.85rem; cursor: pointer; font-weight: 600; font-size: 0.88rem; color: var(--text-heading); background: var(--surface-card); overflow-wrap: anywhere; }
  .filebtn.big { padding: 0.9rem 1rem; justify-content: center; }
  .filebtn input { display: none; }
  .actions { display: flex; gap: 0.5rem; justify-content: flex-end; flex-wrap: wrap; }
  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; border-radius: 999px; padding: 0.55rem 1rem; font: inherit; font-weight: 700; font-size: 0.9rem; cursor: pointer; border: 1px solid transparent; text-decoration: none; white-space: nowrap; }
  .btn.sm { padding: 0.4rem 0.8rem; font-size: 0.84rem; }
  .btn:disabled { opacity: 0.6; cursor: default; }
  .btn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .btn.ghost { background: var(--surface-card); border-color: var(--border); color: var(--text-heading); }
  .btn.text { background: none; color: var(--color-primary); padding: 0.3rem 0.4rem; }
  .startbtn { align-self: flex-start; background: none; border: none; color: var(--color-primary); font: inherit; font-weight: 700; cursor: pointer; padding: 0; }
  @media (max-width: 640px) {
    .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .heroacts { width: 100%; }
    .item.need .grow { flex-basis: auto; }
    .two { grid-template-columns: 1fr; }
    .addrow { grid-template-columns: 1fr 1fr; }
    .addrow input { grid-column: 1 / -1; }
    .item { flex-wrap: wrap; }
    .item .grow { flex-basis: calc(100% - 50px); }
    .rolesel { margin-left: calc(36px + 0.7rem); }
  }
</style>
