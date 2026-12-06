<script lang="ts">
  // One repair request, for the tenant or the landlord/caretaker. The server
  // says which (repair.role) and what each side may do next.
  import { createEventDispatcher, onMount, tick } from 'svelte';
  import { X, Check, CalendarClock, Wrench, Phone, Camera, Send, RotateCcw, DoorOpen, Siren } from 'lucide-svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import { photoUrl } from '$lib/rentals.js';
  import { getRepair, repairAction, addRepairPhotos, STEPS, stepIndex, EVENT_TEXT, CLOSED_HOW, when, visitText } from '$lib/repairs.js';

  export let repairId: number;
  const dispatch = createEventDispatcher();

  let r: any = null;
  let busy = false;
  let text = '';
  let mode: '' | 'schedule' | 'fixed' | 'reopen' = '';
  let visitAt = '';
  let note = '';
  let viewing: any = null;
  let photoInput: HTMLInputElement;
  let feed: HTMLElement;

  $: landlord = r?.role === 'landlord';
  $: open = r && ['reported', 'seen', 'scheduled'].includes(r.status);
  $: step = r ? stepIndex(r.status) : 0;

  async function load() {
    try {
      r = await getRepair(repairId);
      await tick();
      if (feed) feed.scrollTop = feed.scrollHeight;
    } catch (err: any) {
      showToast('error', err.message);
      dispatch('close');
    }
  }

  async function act(action: string, body: any = {}, done = 'Saved') {
    busy = true;
    try {
      r = await repairAction(repairId, action, body);
      mode = '';
      note = '';
      if (done) showToast('success', done);
      dispatch('changed', r);
      await tick();
      if (feed) feed.scrollTop = feed.scrollHeight;
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      busy = false;
    }
  }

  function startSchedule() {
    const d = new Date(Date.now() + 864e5);
    d.setHours(9, 0, 0, 0);
    const pad = (n: number) => String(n).padStart(2, '0');
    visitAt = r.visit_at || `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T09:00`;
    note = '';
    mode = 'schedule';
  }

  async function sendMessage() {
    const t = text.trim();
    if (!t) return;
    text = '';
    await act('messages', { text: t }, '');
  }

  async function withdraw() {
    if (!(await confirmDialog('Your landlord will be told you no longer need this fixed.', { title: 'Withdraw this request?', confirmText: 'Withdraw', danger: true }))) return;
    act('withdraw', {}, 'Request withdrawn');
  }

  async function uploadPhotos(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const chosen = [...(input.files || [])];
    input.value = '';
    if (!chosen.length) return;
    busy = true;
    try {
      r = await addRepairPhotos(repairId, chosen);
      dispatch('changed', r);
    } catch (err: any) {
      showToast('error', err.message);
    } finally {
      busy = false;
    }
  }

  function onKey(e: KeyboardEvent) {
    if (e.key !== 'Escape') return;
    if (viewing) viewing = null;
    else dispatch('close');
  }

  onMount(load);
</script>

<svelte:window on:keydown={onKey} />

<div class="overlay" on:click={() => dispatch('close')} role="presentation">
  <div class="sheet" on:click|stopPropagation role="dialog" aria-modal="true" aria-labelledby="repair-title">
    {#if !r}
      <p class="muted pad">Loading…</p>
    {:else}
      <header class="sheet-head">
        <span class="ic" class:urgent={r.urgency === 'emergency'}>{#if r.urgency === 'emergency'}<Siren size={18} />{:else}<Wrench size={18} />{/if}</span>
        <div class="grow">
          <h2 id="repair-title">{r.title}</h2>
          <span class="meta">{r.unit_label} · {r.building}{#if landlord && r.tenant_name}{' · '}{r.tenant_name}{/if}</span>
        </div>
        <button class="close" type="button" on:click={() => dispatch('close')} aria-label="Close"><X size={20} /></button>
      </header>

      <div class="chips">
        <span class="chip">{r.category_label}</span>
        <span class="chip u-{r.urgency}">{r.urgency_label}</span>
        {#if r.may_enter}<span class="chip"><DoorOpen size={13} /> Can come in if no one is home</span>{/if}
        {#if r.reopened}<span class="chip warn">Reopened {r.reopened === 1 ? 'once' : `${r.reopened} times`}</span>{/if}
      </div>

      {#if r.status === 'closed'}
        <p class="state done"><Check size={16} /> {CLOSED_HOW[r.closed_how] || 'Closed'} · {when(r.closed_at)}</p>
      {:else}
        <ol class="steps" aria-label="Progress">
          {#each STEPS as s, i}
            <li class:on={i <= step} class:now={i === step}><i></i><span>{s.label}</span></li>
          {/each}
        </ol>
      {/if}

      <!-- What happens next -->
      {#if r.status === 'scheduled' && r.visit_at}
        <p class="state visit"><CalendarClock size={16} /> Visit on {visitText(r.visit_at)}</p>
      {/if}

      {#if !landlord && r.status === 'fixed'}
        <div class="ask">
          <strong>Your landlord says this is fixed. Is it?</strong>
          <span>If you don't answer, it closes by itself on {new Date(r.auto_close_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}.</span>
          {#if mode === 'reopen'}
            <textarea rows="2" maxlength="500" bind:value={note} placeholder="What is still wrong?"></textarea>
            <div class="row-btns">
              <button class="pbtn" type="button" on:click={() => (mode = '')}>Back</button>
              <button class="pbtn danger" type="button" disabled={busy || !note.trim()} on:click={() => act('reopen', { note }, 'Reopened. Your landlord has been told.')}><RotateCcw size={15} /> Reopen</button>
            </div>
          {:else}
            <div class="row-btns">
              <button class="pbtn" type="button" on:click={() => { mode = 'reopen'; note = ''; }}>No, still broken</button>
              <button class="pbtn primary" type="button" disabled={busy} on:click={() => act('confirm', {}, 'Thanks. Marked as fixed.')}><Check size={15} /> Yes, it's fixed</button>
            </div>
          {/if}
        </div>
      {:else if !landlord && r.status === 'closed' && r.closed_how === 'auto'}
        {#if mode === 'reopen'}
          <div class="ask">
            <textarea rows="2" maxlength="500" bind:value={note} placeholder="What is still wrong?"></textarea>
            <div class="row-btns">
              <button class="pbtn" type="button" on:click={() => (mode = '')}>Back</button>
              <button class="pbtn danger" type="button" disabled={busy || !note.trim()} on:click={() => act('reopen', { note }, 'Reopened. Your landlord has been told.')}><RotateCcw size={15} /> Reopen</button>
            </div>
          </div>
        {:else}
          <button class="link" type="button" on:click={() => { mode = 'reopen'; note = ''; }}>Still broken? Reopen it</button>
        {/if}
      {:else if landlord && open}
        {#if mode === 'schedule'}
          <div class="ask">
            <label>When will someone come?<input type="datetime-local" bind:value={visitAt} required /></label>
            <label>Note for the tenant (optional)<input type="text" maxlength="500" bind:value={note} placeholder="e.g. Plumber Banda will come" /></label>
            <div class="row-btns">
              <button class="pbtn" type="button" on:click={() => (mode = '')}>Back</button>
              <button class="pbtn primary" type="button" disabled={busy || !visitAt} on:click={() => act('schedule', { visit_at: visitAt, note }, 'Visit booked. The tenant has been told.')}><CalendarClock size={15} /> Book visit</button>
            </div>
          </div>
        {:else if mode === 'fixed'}
          <div class="ask">
            <label>What was done? (optional)<input type="text" maxlength="500" bind:value={note} placeholder="e.g. Replaced the tap washer" /></label>
            <p class="muted small">The tenant will be asked to confirm. It closes by itself after 7 days if they don't answer.</p>
            <div class="row-btns">
              <button class="pbtn" type="button" on:click={() => (mode = '')}>Back</button>
              <button class="pbtn primary" type="button" disabled={busy} on:click={() => act('fixed', { note }, 'Marked fixed. The tenant will confirm.')}><Check size={15} /> Mark fixed</button>
            </div>
          </div>
        {:else}
          <div class="row-btns left">
            {#if r.tenant_phone}<a class="pbtn" href={`tel:${r.tenant_phone}`}><Phone size={15} /> Call tenant</a>{/if}
            <button class="pbtn" type="button" on:click={startSchedule}><CalendarClock size={15} /> {r.visit_at ? 'Change visit' : 'Book a visit'}</button>
            <button class="pbtn primary" type="button" on:click={() => { mode = 'fixed'; note = ''; }}><Check size={15} /> Mark fixed</button>
          </div>
        {/if}
      {:else if landlord && r.status === 'fixed'}
        <p class="state wait">Waiting for {r.tenant_name || 'the tenant'} to confirm. Closes by itself on {new Date(r.auto_close_at).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })}.</p>
      {/if}

      {#if r.photos?.length || r.status !== 'closed'}
        <div class="photos">
          {#each r.photos || [] as p, i (p.id)}
            <button type="button" class="ph" on:click={() => (viewing = p)} aria-label="View photo {i + 1}"><img src={photoUrl(p.image_path)} alt="Photo {i + 1}" loading="lazy" /></button>
          {/each}
          {#if r.status !== 'closed' && (r.photos?.length || 0) < 8}
            <button type="button" class="ph add" disabled={busy} on:click={() => photoInput.click()}><Camera size={18} /><span>Add photo</span></button>
            <input bind:this={photoInput} type="file" accept="image/jpeg,image/png,image/webp" multiple hidden on:change={uploadPhotos} />
          {/if}
        </div>
      {/if}

      <h3 class="sub">What happened</h3>
      <div class="feed" bind:this={feed}>
        {#each r.events as e (e.id)}
          {#if e.kind === 'message' || (e.kind === 'reported' && e.text)}
            <div class="bubble" class:mine={e.mine}>
              <span class="who">{e.mine ? 'You' : e.who}{#if e.kind === 'reported'}{' reported'}{/if} · {when(e.created_at)}</span>
              <p>{e.text}</p>
            </div>
          {:else}
            <div class="event">
              <i class="dot {e.kind}"></i>
              <span><b>{e.kind === 'auto_closed' ? '' : e.mine ? 'You' : e.who || ''}</b> {EVENT_TEXT[e.kind] ?? e.kind}{#if e.text}: {e.text}{/if} <em>{when(e.created_at)}</em></span>
            </div>
          {/if}
        {/each}
      </div>

      {#if r.status !== 'closed'}
        <form class="compose" on:submit|preventDefault={sendMessage}>
          <input type="text" maxlength="1000" bind:value={text} placeholder={landlord ? 'Message the tenant' : 'Message your landlord'} aria-label="Message" />
          <button class="send" type="submit" disabled={busy || !text.trim()} aria-label="Send"><Send size={17} /></button>
        </form>
      {/if}

      {#if !landlord && open}
        <button class="link muted-link" type="button" on:click={withdraw}>Don't need this anymore? Withdraw it</button>
      {/if}
    {/if}
  </div>
</div>

{#if viewing}
  <div class="viewer" on:click={() => (viewing = null)} role="presentation">
    <img src={photoUrl(viewing.image_path)} alt="" />
    <button class="close" type="button" aria-label="Close photo" on:click={() => (viewing = null)}><X size={20} /></button>
  </div>
{/if}

<style>
  .overlay { position: fixed; inset: 0; z-index: 3000; background: rgba(8, 20, 14, 0.55); display: flex; align-items: center; justify-content: center; padding: 1rem; }
  .sheet { width: min(560px, 100%); max-height: 92vh; overflow-y: auto; background: var(--surface-card); color: var(--text-primary); border-radius: 24px; padding: 1.25rem; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.35); display: flex; flex-direction: column; gap: 0.85rem; box-sizing: border-box; }
  .pad { padding: 2rem; text-align: center; }
  .sheet-head { display: flex; align-items: flex-start; gap: 0.7rem; }
  .sheet-head h2 { margin: 0; font-size: 1.125rem; color: var(--text-heading); overflow-wrap: anywhere; }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .meta { font-size: 0.83rem; color: var(--text-muted); overflow-wrap: anywhere; }
  .ic { width: 38px; height: 38px; border-radius: 12px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); }
  .ic.urgent { background: var(--color-danger-soft); color: var(--color-danger); }
  .close { width: 38px; height: 38px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; flex-shrink: 0; }

  .chips { display: flex; flex-wrap: wrap; gap: 0.35rem; }
  .chip { display: inline-flex; align-items: center; gap: 4px; font-size: 0.75rem; font-weight: 700; padding: 0.25rem 0.65rem; border-radius: 999px; background: var(--surface-sunken); color: var(--text-heading); }
  .chip.u-emergency { background: var(--color-danger-soft); color: var(--color-danger); }
  .chip.u-soon { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .chip.warn { background: var(--color-amber-soft); color: var(--color-amber-text); }

  .steps { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; }
  .steps li { display: flex; flex-direction: column; gap: 5px; font-size: 0.72rem; color: var(--text-muted); text-align: center; min-width: 0; }
  .steps li i { height: 6px; border-radius: 999px; background: var(--surface-sunken); }
  .steps li.on i { background: var(--color-primary); }
  .steps li.now span { color: var(--text-heading); font-weight: 700; }
  .steps span { overflow-wrap: anywhere; }

  .state { display: flex; align-items: center; gap: 6px; margin: 0; padding: 0.6rem 0.8rem; border-radius: 12px; font-size: 0.88rem; font-weight: 600; }
  .state.done { background: var(--color-success-soft); color: var(--color-success-text); }
  .state.visit { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .state.wait { background: var(--surface-muted); color: var(--text-body); font-weight: 500; }

  .ask { display: flex; flex-direction: column; gap: 0.5rem; padding: 0.85rem; border-radius: 16px; background: var(--surface-muted); }
  .ask strong { color: var(--text-heading); }
  .ask > span { font-size: 0.83rem; color: var(--text-muted); }
  .row-btns { display: flex; gap: 0.5rem; justify-content: flex-end; flex-wrap: wrap; }
  .row-btns.left { justify-content: flex-start; }
  label { display: flex; flex-direction: column; gap: 0.3rem; font-weight: 600; font-size: 0.85rem; color: var(--text-heading); }
  input, textarea { border: 1px solid var(--border); border-radius: 12px; padding: 0.6rem 0.75rem; background: var(--surface-card); color: var(--text-heading); font: inherit; font-weight: 400; box-sizing: border-box; width: 100%; min-width: 0; }
  input:focus, textarea:focus { outline: none; border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }

  .photos { display: flex; gap: 0.5rem; overflow-x: auto; padding-bottom: 2px; }
  .ph { width: 76px; height: 76px; flex-shrink: 0; border-radius: 12px; overflow: hidden; border: none; padding: 0; cursor: pointer; background: var(--surface-sunken); }
  .ph img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .ph.add { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; color: var(--text-muted); font: inherit; font-size: 0.72rem; font-weight: 600; border: 1.5px dashed var(--border-strong); background: transparent; }

  .sub { margin: 0.25rem 0 0; font-size: 0.9rem; color: var(--text-heading); }
  .feed { display: flex; flex-direction: column; gap: 0.5rem; max-height: 280px; overflow-y: auto; }
  .event { display: flex; align-items: flex-start; gap: 0.5rem; font-size: 0.83rem; color: var(--text-body); overflow-wrap: anywhere; }
  .event b { color: var(--text-heading); }
  .event em { font-style: normal; color: var(--text-muted); margin-left: 4px; white-space: nowrap; }
  .dot { width: 8px; height: 8px; margin-top: 6px; border-radius: 50%; flex-shrink: 0; background: var(--border-strong); }
  .dot.fixed, .dot.confirmed { background: var(--color-primary); }
  .dot.reopened { background: var(--color-danger); }
  .dot.scheduled { background: var(--color-blue-text); }
  .bubble { max-width: 85%; align-self: flex-start; padding: 0.5rem 0.75rem; border-radius: 14px 14px 14px 4px; background: var(--surface-sunken); }
  .bubble.mine { align-self: flex-end; border-radius: 14px 14px 4px 14px; background: var(--color-primary-soft); }
  .bubble .who { font-size: 0.72rem; color: var(--text-muted); font-weight: 600; }
  .bubble p { margin: 2px 0 0; font-size: 0.9rem; color: var(--text-heading); white-space: pre-line; overflow-wrap: anywhere; }

  .compose { display: flex; gap: 0.4rem; }
  .send { width: 42px; height: 42px; border-radius: 50%; border: none; flex-shrink: 0; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .send:disabled { opacity: 0.45; cursor: default; }

  .pbtn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.55rem 1rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 600; font-size: 0.87rem; cursor: pointer; text-decoration: none; background: var(--surface-sunken); color: var(--text-heading); white-space: nowrap; }
  .pbtn:hover { background: var(--surface-hover); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .pbtn.danger { background: var(--color-danger); color: #fff; }
  .pbtn:disabled { opacity: 0.5; cursor: not-allowed; }
  .link { align-self: flex-start; border: none; background: none; padding: 0; font: inherit; font-weight: 700; font-size: 0.87rem; color: var(--color-primary); cursor: pointer; }
  .muted-link { color: var(--text-muted); font-weight: 600; align-self: center; }
  .muted { color: var(--text-muted); margin: 0; }
  .small { font-size: 0.8rem; }

  .viewer { position: fixed; inset: 0; z-index: 3100; background: rgba(0, 0, 0, 0.88); display: flex; align-items: center; justify-content: center; padding: 1rem; }
  .viewer img { max-width: 100%; max-height: 90vh; border-radius: 12px; }
  .viewer .close { position: absolute; top: 1rem; right: 1rem; }

  @media (max-width: 640px) {
    .overlay { align-items: flex-end; padding: 0; }
    .sheet { border-radius: 24px 24px 0 0; padding-bottom: 1.5rem; }
    .row-btns .pbtn { flex: 1 1 auto; }
  }
</style>
