<script>
  // One offer as the buyer or the owner sees it: the numbers, whose turn it
  // is, the buttons for that turn, and the full history.
  import { HandCoins, Check, X, Repeat, Undo2, ArrowRight, Clock } from 'lucide-svelte';
  import { showToast, confirmDialog } from '$lib/notify';
  import { actOnOffer, eventText } from '$lib/offers.js';

  let { offer, onchange = () => {}, compact = false } = $props();

  let mode = $state(''); // '' | 'counter' | 'revise'
  let amount = $state('');
  let note = $state('');
  let busy = $state(false);

  const mk = (v) => `MK ${Number(v || 0).toLocaleString()}`;
  let seller = $derived(offer.role === 'seller');
  let live = $derived(['pending', 'countered', 'accepted'].includes(offer.status));
  let headline = $derived(
    offer.status === 'accepted' || offer.status === 'sold' ? offer.agreed_amount
      : offer.status === 'countered' ? offer.counter_amount : offer.amount
  );
  let vsAsking = $derived(offer.asking_price ? Math.round(((headline - offer.asking_price) / offer.asking_price) * 100) : null);
  let turnText = $derived.by(() => {
    if (offer.status === 'pending') return seller ? `${offer.other_name} is waiting for your answer` : 'Waiting for the owner to answer';
    if (offer.status === 'countered') return seller ? `Waiting for ${offer.other_name} to answer your counter-offer` : 'The owner answered with another price';
    if (offer.status === 'accepted' && !offer.transaction_id) return seller ? 'Agreed. Start the sale when you are ready.' : 'Agreed. The owner will start the sale on LandLock.';
    if (offer.status === 'accepted') return 'Sale in progress: buyer, witness and chief approve it on LandLock.';
    return '';
  });

  function open(which) {
    mode = which;
    amount = String(Math.round(which === 'counter' ? offer.amount : offer.counter_amount || offer.amount));
    note = '';
  }

  async function act(action, body = {}) {
    busy = true;
    try {
      const updated = await actOnOffer(offer.id, action, body);
      mode = '';
      onchange(updated);
      const words = { accept: 'Offer accepted', decline: 'Declined', counter: 'Counter-offer sent', revise: 'Offer changed',
        withdraw: 'Offer withdrawn', cancel: 'Accepted offer cancelled' };
      showToast('success', words[action] || 'Done');
    } catch (err) {
      showToast('error', err.message);
    } finally {
      busy = false;
    }
  }

  async function confirmThen(action, message, title, confirmText, danger = false) {
    if (await confirmDialog(message, { title, confirmText, danger })) act(action);
  }

  function sendAmount() {
    const value = Number(String(amount).replace(/[^\d.]/g, ''));
    if (!value) return showToast('error', 'Enter an amount in MK');
    act(mode, { amount: value, note: note.trim() });
  }

  function when(iso) {
    return iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) : '';
  }
</script>

<div class="offer" class:closed={!live}>
  <div class="top">
    <span class="icon"><HandCoins size={18} /></span>
    <div class="grow">
      <div class="label">{offer.status === 'countered' ? (seller ? 'Your counter-offer' : "Owner's counter-offer") : offer.status === 'accepted' || offer.status === 'sold' ? 'Agreed price' : seller ? `Offer from ${offer.other_name}` : 'Your offer'}{#if compact && offer.listing_title}{' · '}{offer.listing_title}{/if}</div>
      <div class="amount"><span class="num">{mk(headline)}</span>
        {#if vsAsking !== null && offer.asking_price}<span class="vs" class:below={vsAsking < 0}>{vsAsking === 0 ? 'asking price' : `${Math.abs(vsAsking)}% ${vsAsking < 0 ? 'below' : 'above'} asking`}</span>{/if}
      </div>
    </div>
    <span class="pill {offer.status}">{offer.status_label}</span>
  </div>

  {#if offer.status === 'countered'}
    <p class="line">{seller ? `${offer.other_name} offered` : 'You offered'} {mk(offer.amount)}{#if offer.counter_note}{' · '}{seller ? 'your note' : 'owner'}: “{offer.counter_note}”{/if}</p>
  {/if}
  {#if offer.conditions || offer.completion_date}
    <p class="line muted">
      {#if offer.completion_date}Complete by {new Date(offer.completion_date).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}{/if}{#if offer.conditions && offer.completion_date}{' · '}{/if}{#if offer.conditions}{offer.conditions}{/if}
    </p>
  {/if}
  {#if turnText}<p class="turn" class:mine={offer.my_turn}>{turnText}{#if offer.expires_at}<span class="exp"><Clock size={12} /> until {when(offer.expires_at)}</span>{/if}</p>{/if}

  {#if mode}
    <div class="form">
      <label>
        <span>{mode === 'counter' ? 'Your price' : 'Your new offer'}</span>
        <div class="money"><b>MK</b><input inputmode="numeric" bind:value={amount} aria-label="Amount in MK" /></div>
      </label>
      <input class="note" bind:value={note} maxlength="300" placeholder={mode === 'counter' ? 'Note (optional), e.g. includes fencing' : 'Note (optional)'} />
      <div class="actions">
        <button class="b primary" disabled={busy} onclick={sendAmount}>{mode === 'counter' ? 'Send counter-offer' : 'Send new offer'}</button>
        <button class="b" onclick={() => (mode = '')}>Cancel</button>
      </div>
    </div>
  {:else}
    <div class="actions">
      {#if seller && offer.status === 'pending'}
        <button class="b primary" disabled={busy} onclick={() => confirmThen('accept', `Accept ${mk(offer.amount)} from ${offer.other_name}? Other open offers on this plot will be closed.`, 'Accept this offer?', 'Accept')}><Check size={15} /> Accept</button>
        <button class="b" disabled={busy} onclick={() => open('counter')}><Repeat size={15} /> Counter</button>
        <button class="b" disabled={busy} onclick={() => act('decline')}><X size={15} /> Decline</button>
      {:else if !seller && offer.status === 'countered'}
        <button class="b primary" disabled={busy} onclick={() => confirmThen('accept', `Agree to buy for ${mk(offer.counter_amount)}?`, 'Accept the counter-offer?', 'Accept')}><Check size={15} /> Accept {mk(offer.counter_amount)}</button>
        <button class="b" disabled={busy} onclick={() => open('revise')}><Repeat size={15} /> Offer another price</button>
        <button class="b" disabled={busy} onclick={() => act('decline')}><X size={15} /> Decline</button>
      {:else if !seller && offer.status === 'pending'}
        <button class="b" disabled={busy} onclick={() => open('revise')}><Repeat size={15} /> Change offer</button>
        <button class="b" disabled={busy} onclick={() => confirmThen('withdraw', 'The owner will be told you withdrew.', 'Withdraw your offer?', 'Withdraw', true)}><Undo2 size={15} /> Withdraw</button>
      {:else if seller && offer.status === 'accepted' && !offer.transaction_id}
        <a class="b primary" href={`/transactions/new?lead=${offer.interest_id}`}>Start the sale <ArrowRight size={15} /></a>
        <button class="b" disabled={busy} onclick={() => confirmThen('cancel', 'The buyer will be told and the plot goes back on the market.', 'Cancel the accepted offer?', 'Cancel offer', true)}>Cancel offer</button>
      {:else if !seller && offer.status === 'accepted' && !offer.transaction_id}
        <button class="b" disabled={busy} onclick={() => confirmThen('withdraw', 'The owner will be told and the plot goes back on the market.', 'Pull out of this deal?', 'Withdraw', true)}><Undo2 size={15} /> Withdraw</button>
      {:else if offer.transaction_id}
        <a class="b" href="/transactions">See the sale <ArrowRight size={15} /></a>
      {/if}
    </div>
  {/if}

  {#if !compact && offer.events?.length}
    <details class="history" open={offer.events.length <= 3}>
      <summary>History</summary>
      <ol>
        {#each offer.events as e, i (i)}
          <li><span>{eventText(e, offer.role)}{#if e.note && e.action !== 'declined'}: “{e.note}”{/if}</span><time>{when(e.at)}</time></li>
        {/each}
      </ol>
    </details>
  {/if}
</div>

<style>
  .offer { display: flex; flex-direction: column; gap: 0.55rem; padding: 0.9rem 1rem; border-radius: 16px; background: var(--surface-muted); border: 1px solid var(--border-subtle); min-width: 0; }
  .offer.closed { opacity: 0.85; }
  .top { display: flex; align-items: flex-start; gap: 0.65rem; }
  .top .pill { margin-top: 2px; }
  .icon { width: 36px; height: 36px; border-radius: 11px; display: flex; align-items: center; justify-content: center; background: var(--color-primary-soft); color: var(--color-primary); flex-shrink: 0; }
  .grow { flex: 1; min-width: 0; }
  .label { font-size: 0.78rem; font-weight: 600; color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .amount { font-size: 1.15rem; font-weight: 800; color: var(--text-heading); display: flex; align-items: baseline; flex-wrap: wrap; gap: 0 0.45rem; }
  .num { white-space: nowrap; }
  .vs { font-size: 0.75rem; font-weight: 600; color: var(--color-amber-text); }
  .vs.below { color: var(--text-muted); }
  .pill { font-size: 0.72rem; font-weight: 700; padding: 0.2rem 0.6rem; border-radius: 999px; background: var(--surface-sunken); color: var(--text-heading); white-space: nowrap; flex-shrink: 0; }
  .pill.pending, .pill.countered { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .pill.accepted, .pill.sold { background: var(--color-success-soft); color: var(--color-success-text); }
  .pill.declined, .pill.cancelled { background: var(--color-error-soft); color: var(--color-error-text); }
  .line { margin: 0; font-size: 0.85rem; color: var(--text-body); overflow-wrap: anywhere; }
  .muted { color: var(--text-muted); }
  .turn { margin: 0; font-size: 0.85rem; font-weight: 600; color: var(--text-muted); display: flex; flex-wrap: wrap; gap: 0.2rem 0.6rem; align-items: center; }
  .turn.mine { color: var(--color-primary); }
  .exp { display: inline-flex; align-items: center; gap: 3px; font-weight: 500; color: var(--text-subtle); font-size: 0.78rem; }
  .actions { display: flex; flex-wrap: wrap; gap: 0.45rem; }
  .b { display: inline-flex; align-items: center; justify-content: center; gap: 5px; padding: 0.5rem 0.9rem; border-radius: 999px; border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); font: inherit; font-weight: 600; font-size: 0.85rem; cursor: pointer; text-decoration: none; white-space: nowrap; }
  .b:hover { border-color: var(--border-strong); }
  .b.primary { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .b.primary:hover { background: var(--color-primary-hover); }
  .b:disabled { opacity: 0.6; cursor: wait; }
  .form { display: flex; flex-direction: column; gap: 0.5rem; }
  .form label { display: flex; flex-direction: column; gap: 0.25rem; }
  .form label span { font-size: 0.78rem; font-weight: 600; color: var(--text-muted); }
  .money { display: flex; align-items: center; border: 1px solid var(--border); border-radius: 12px; background: var(--surface-card); overflow: hidden; }
  .money:focus-within { border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .money b { padding: 0 0.6rem 0 0.8rem; color: var(--text-muted); font-size: 0.85rem; }
  .money input { flex: 1; min-width: 0; border: none; padding: 0.6rem 0.75rem 0.6rem 0; font: inherit; font-weight: 700; background: transparent; color: var(--text-heading); outline: none; }
  .note { border: 1px solid var(--border); border-radius: 12px; padding: 0.55rem 0.75rem; font: inherit; font-size: 0.875rem; background: var(--surface-card); color: var(--text-heading); min-width: 0; }
  .note:focus { outline: none; border-color: var(--color-primary); }
  .history summary { cursor: pointer; font-size: 0.8rem; font-weight: 700; color: var(--text-muted); }
  .history ol { list-style: none; margin: 0.4rem 0 0; padding: 0 0 0 0.75rem; border-left: 2px solid var(--border-subtle); display: flex; flex-direction: column; gap: 0.35rem; }
  .history li { display: flex; justify-content: space-between; gap: 0.75rem; font-size: 0.8rem; color: var(--text-body); }
  .history time { color: var(--text-subtle); white-space: nowrap; }
</style>
