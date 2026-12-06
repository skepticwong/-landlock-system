<script lang="ts">
  // One place for everything a person is doing on LandLock, whoever they are:
  // buying, renting, selling land, and letting out buildings. Each section
  // only shows when it applies; empty ones become "get started" tiles.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import {
    ShoppingBag, KeyRound, Tag, Building2, MapPin, ArrowRight, Bell, Search, Plus, Inbox, Pencil, Trash2,
    Check, Clock, Landmark, Camera, ListOrdered, Handshake, HandCoins, Star
  } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import { showToast, confirmDialog, promptDialog } from '$lib/notify';
  import { fetchTransactions, fetchMyListings, deleteListing, listingImageUrl } from '$lib/api.js';
  import { fetchLeads, fetchMyEnquiries, changeListingPrice } from '$lib/leads.js';
  import { myOffers } from '$lib/offers.js';
  import { reviewableSales, rateSale } from '$lib/trust.js';
  import Stars from '$lib/components/Stars.svelte';
  import { myRentals, listBuildings, money, typeLabel, buildingTypeLabel, LEASE_STATUS, shortDate, timeLeft, photoUrl } from '$lib/rentals.js';

  type Tab = 'all' | 'buying' | 'renting' | 'selling' | 'letting';

  let currentUser: any = null;
  let loading = true;
  let tab: Tab = 'all';

  let deals: any[] = [];
  let listings: any[] = [];
  let leads: any[] = [];
  let enquiries: any[] = [];
  let rentals: any = { leases: [], applications: [], waitlist: [] };
  let buildings: any[] = [];
  let offers: any[] = [];
  let toRate: any[] = [];
  let rateText: Record<number, string> = {};
  let ratePick: Record<number, number> = {};

  const LIVE_LEASE = ['reserved', 'active', 'notice'];
  const DEAL_DONE = ['completed', 'rejected', 'cancelled'];

  // ── Buying ──
  $: buyingDeals = deals.filter((d) => d.my_role === 'buyer');
  $: openEnquiries = enquiries.filter((e) => !['rejected', 'closed', 'sold'].includes(e.lead_status) && e.status !== 'rejected');
  $: pastEnquiries = enquiries.filter((e) => !openEnquiries.includes(e));
  // ── Offers (either side) ──
  const OFFER_LIVE = ['pending', 'countered', 'accepted'];
  $: buyerOffers = offers.filter((o) => o.role === 'buyer');
  $: sellerOffers = offers.filter((o) => o.role === 'seller' && OFFER_LIVE.includes(o.status));
  $: myTurnOffers = offers.filter((o) => o.my_turn);
  $: unrated = toRate.filter((r) => !r.my_rating);
  // ── Renting ──
  $: myLeases = rentals.leases || [];
  $: liveLeases = myLeases.filter((l: any) => LIVE_LEASE.includes(l.status));
  $: pendingApps = (rentals.applications || []).filter((a: any) => a.status === 'pending');
  $: queue = rentals.waitlist || [];
  // ── Selling ──
  $: sellingDeals = deals.filter((d) => d.my_role === 'seller');
  $: activeListings = listings.filter((l) => l.status === 'active');
  $: newLeads = leads.filter((l) => l.lead_status === 'new');
  // ── Letting ──
  $: unitTotals = buildings.reduce(
    (t, b) => ({ total: t.total + (b.counts?.total || 0), vacant: t.vacant + (b.counts?.vacant || 0), occupied: t.occupied + (b.counts?.occupied || 0) + (b.counts?.notice || 0) }),
    { total: 0, vacant: 0, occupied: 0 }
  );
  $: waitingApps = buildings.reduce((n, b) => n + (b.pending_applications || 0), 0);
  // ── Approvals asked of me (witness / chief on someone else's sale) ──
  $: approvalDeals = deals.filter((d) => ['witness', 'chief'].includes(d.my_role) && d.status === 'pending_approvals'
    && ((d.my_role === 'witness' && d.witness_approval_status === 'pending') || (d.my_role === 'chief' && d.chief_approval_status === 'pending')));

  $: counts = {
    buying: buyingDeals.filter((d) => !DEAL_DONE.includes(d.status)).length + openEnquiries.length + buyerOffers.filter((o) => OFFER_LIVE.includes(o.status)).length,
    renting: liveLeases.length + pendingApps.length + queue.length,
    selling: sellingDeals.filter((d) => !DEAL_DONE.includes(d.status)).length + activeListings.length + sellerOffers.length,
    letting: buildings.length
  };
  $: has = {
    buying: buyingDeals.length + enquiries.length + buyerOffers.length + toRate.length > 0,
    renting: myLeases.length + (rentals.applications || []).length + queue.length > 0,
    selling: sellingDeals.length + listings.length + leads.length + sellerOffers.length > 0,
    letting: buildings.length > 0
  };

  // Things waiting on this person, across every role
  $: todo = [
    ...unrated.map((r) => ({
      icon: Star, text: `Rate ${r.seller_name || 'the seller'} for ${r.plot_name}`, href: '/transactions?tab=buying#rate', cta: 'Rate'
    })),
    ...myTurnOffers.map((o) => ({
      icon: HandCoins, text: offerTodo(o), href: `/leads?c=${o.interest_id}`, cta: o.status === 'accepted' ? 'Start sale' : 'Answer'
    })),
    ...buyingDeals.filter((d) => d.status === 'pending_buyer').map((d) => ({
      icon: ShoppingBag, text: `Confirm your purchase of ${dealName(d)}`, href: '/transactions/approvals', cta: 'Confirm'
    })),
    ...approvalDeals.map((d) => ({
      icon: Landmark, text: `You are asked to approve the sale of ${dealName(d)} as ${d.my_role}`, href: '/transactions/approvals', cta: 'Review'
    })),
    ...myLeases.filter((l: any) => l.can?.confirm).map((l: any) => ({
      icon: KeyRound, text: `${l.unit_label} at ${l.building_label} is held for you${l.hold_until ? ` for ${timeLeft(l.hold_until)}` : ''}`, href: '/my-rentals', cta: 'Confirm'
    })),
    ...queue.filter((w: any) => w.status === 'offered').map((w: any) => ({
      icon: ListOrdered, text: `Your turn on the waiting list at ${w.building_label}`, href: '/my-rentals', cta: 'See offer'
    })),
    ...(newLeads.length ? [{ icon: Inbox, text: `${newLeads.length} new ${newLeads.length === 1 ? 'person wants' : 'people want'} your land`, href: '/leads', cta: 'Reply' }] : []),
    ...buildings.filter((b) => b.pending_applications > 0).map((b) => ({
      icon: Building2, text: `${b.pending_applications} rental application${b.pending_applications === 1 ? '' : 's'} at ${b.label}`, href: `/buildings/${b.id}`, cta: 'Decide'
    })),
    ...buildings.filter((b) => (b.photos?.length || 0) < (b.min_photos || 2)).map((b) => ({
      icon: Camera, text: `${b.label} needs photos before its units show in the marketplace`, href: `/buildings/${b.id}`, cta: 'Add photos'
    }))
  ];

  const plural = (n: number, one: string, many = one + 's') => `${n} ${n === 1 ? one : many}`;

  function offerTodo(o: any) {
    const amt = money(o.status === 'countered' ? o.counter_amount : o.amount);
    if (o.status === 'accepted') return `You agreed ${money(o.agreed_amount)} with ${o.other_name} for ${o.listing_title}. Start the sale`;
    if (o.role === 'seller') return `${o.other_name} offered ${amt} for ${o.listing_title}`;
    return `The owner of ${o.listing_title} answered your offer with ${amt}`;
  }

  function offerTone(o: any) {
    return o.status === 'accepted' || o.status === 'sold' ? 'green' : ['pending', 'countered'].includes(o.status) ? 'amber' : 'grey';
  }

  async function sendRating(r: any) {
    const rating = ratePick[r.transaction_id];
    if (!rating) { showToast('error', 'Pick 1 to 5 stars'); return; }
    try {
      await rateSale(r.transaction_id, rating, (rateText[r.transaction_id] || '').trim());
      toRate = toRate.map((x) => (x.transaction_id === r.transaction_id ? { ...x, my_rating: rating, my_text: rateText[r.transaction_id] } : x));
      showToast('success', 'Thanks for rating the seller.');
    } catch (e: any) { showToast('error', e.message); }
  }

  function dealName(d: any) {
    return d.plot_name || (d.plot_id ? `plot MLW-${d.plot_id}` : 'a plot');
  }

  function dealStatus(d: any): { label: string; tone: string } {
    switch (d.status) {
      case 'pending_buyer': return { label: d.my_role === 'buyer' ? 'Waiting for you' : 'Waiting for buyer', tone: 'blue' };
      case 'pending_approvals': {
        const left = [d.chief_approval_status === 'pending' && 'chief', d.witness_approval_status === 'pending' && 'witness'].filter(Boolean);
        return { label: left.length ? `Waiting for ${left.join(' and ')}` : 'Being processed', tone: 'blue' };
      }
      case 'completed': return { label: 'Completed', tone: 'green' };
      case 'rejected': return { label: 'Rejected', tone: 'red' };
      case 'cancelled': return { label: 'Cancelled', tone: 'grey' };
      default: return { label: 'In progress', tone: 'blue' };
    }
  }

  function leaseTone(s: string) {
    return s === 'active' ? 'green' : s === 'notice' ? 'amber' : s === 'reserved' ? 'blue' : 'grey';
  }

  function enquiryTone(e: any) {
    if (e.status === 'rejected' || e.lead_status === 'closed') return 'grey';
    if (e.lead_status === 'sold') return 'green';
    return e.contact_shared ? 'green' : 'blue';
  }

  function cover(l: any) {
    return l.images?.length ? listingImageUrl(l.images[0].image_path) : null;
  }

  function buildingCover(b: any) {
    return b.photos?.length ? photoUrl(b.photos[0].url || b.photos[0].image_path) : null;
  }

  async function loadAll() {
    loading = true;
    const results = await Promise.allSettled([
      fetchTransactions(), fetchMyListings(), fetchLeads(), fetchMyEnquiries(), myRentals(), listBuildings(), myOffers(), reviewableSales()
    ]);
    const val = (i: number, fallback: any) => (results[i].status === 'fulfilled' ? (results[i] as any).value ?? fallback : fallback);
    deals = val(0, []);
    listings = val(1, []);
    const leadData = val(2, { leads: [] });
    leads = Array.isArray(leadData) ? leadData : leadData.leads || [];
    enquiries = val(3, []);
    rentals = val(4, { leases: [], applications: [], waitlist: [] });
    buildings = val(5, []);
    offers = val(6, []);
    toRate = val(7, []);
    loading = false;
    if (results.every((r) => r.status === 'rejected')) showToast('error', 'Could not load your activity. Is the server running?');
  }

  onMount(async () => {
    if (!browser) return;
    if (!localStorage.getItem('token')) { goto('/login'); return; }
    const want = new URLSearchParams(location.search).get('tab');
    if (want && ['buying', 'renting', 'selling', 'letting'].includes(want)) tab = want as Tab;
    fetch('http://localhost:5000/api/user/me', { headers: { Authorization: `Bearer ${localStorage.getItem('token')}` } })
      .then((r) => (r.ok ? r.json() : null)).then((u) => (currentUser = u)).catch(() => {});
    await loadAll();
  });

  function pick(t: Tab) {
    tab = t;
    const url = new URL(location.href);
    if (t === 'all') url.searchParams.delete('tab'); else url.searchParams.set('tab', t);
    history.replaceState(history.state, '', url);
  }

  $: show = (s: Exclude<Tab, 'all'>) => (tab === 'all' ? has[s] : tab === s);
  $: starters = (['buying', 'renting', 'selling', 'letting'] as const).filter((s) => (tab === 'all' ? !has[s] : tab === s && !has[s]));

  async function removeListing(l: any) {
    if (!(await confirmDialog('Take this listing off the marketplace?', { title: 'Remove listing', confirmText: 'Remove', danger: true }))) return;
    try {
      await deleteListing(l.id);
      listings = listings.filter((x) => x.id !== l.id);
      showToast('success', 'Listing removed from the marketplace.');
    } catch (e: any) { showToast('error', e.message); }
  }

  async function changePrice(l: any) {
    const value = await promptDialog('New asking price in MK. People who saved this plot or a matching search are told about price drops.', {
      title: 'Change price', confirmText: 'Save price', inputType: 'number', value: String(l.asking_price ?? '')
    });
    if (value === null || value === undefined || value === '') return;
    try {
      const updated = await changeListingPrice(l.id, Number(value));
      listings = listings.map((x) => (x.id === l.id ? { ...x, asking_price: updated.asking_price } : x));
      showToast('success', updated.price_drop ? 'Price lowered. Interested people have been alerted.' : 'Price updated.');
    } catch (e: any) { showToast('error', e.message); }
  }

  const TABS: { key: Tab; label: string; icon: any }[] = [
    { key: 'all', label: 'Everything', icon: Handshake },
    { key: 'buying', label: 'Buying', icon: ShoppingBag },
    { key: 'renting', label: 'Renting', icon: KeyRound },
    { key: 'selling', label: 'Selling', icon: Tag },
    { key: 'letting', label: 'Letting', icon: Building2 }
  ];

  const STARTERS = {
    buying: { icon: ShoppingBag, title: 'Buy land or a home', text: 'Browse verified plots and houses for sale, save the ones you like and contact owners safely.', cta: 'Browse for sale', href: '/marketplace?listing_type=sale' },
    renting: { icon: KeyRound, title: 'Rent a flat, room or shop', text: 'Find a place to live or trade, apply in a few taps, or join a waiting list for a busy building.', cta: 'Find a place to rent', href: '/marketplace?listing_type=rent' },
    selling: { icon: Tag, title: 'Sell or lease your land', text: 'List a registered plot. Buyers reach you through LandLock and the transfer is witnessed and recorded.', cta: 'Choose a plot', href: '/my-plots' },
    letting: { icon: Building2, title: 'Let out a building', text: 'Add a house, flats or shops on your land, set the rent and let tenants apply. A caretaker can run it for you.', cta: 'Add a building', href: '/buildings' }
  };
</script>

<svelte:head>
  <title>Transactions - LandLock</title>
</svelte:head>

<Navbar userType="citizen" activeLink="/transactions" userName={currentUser?.full_name || ''} />

<div class="page">
  <div class="wrap">
    <header class="head">
      <div>
        <h1>Transactions</h1>
        <p>Everything you are buying, renting, selling or letting, in one place.</p>
      </div>
      <div class="head-actions">
        <a class="pbtn" href="/marketplace"><Search size={16} /> Find property</a>
        <a class="pbtn primary" href="/my-plots"><Plus size={16} /> Sell or lease land</a>
      </div>
    </header>

    <nav class="tabs" aria-label="Show">
      {#each TABS as t (t.key)}
        <button class="tab" class:active={tab === t.key} on:click={() => pick(t.key)}>
          <svelte:component this={t.icon} size={16} />
          <span>{t.label}</span>
          {#if t.key !== 'all' && !loading && counts[t.key]}<span class="n">{counts[t.key]}</span>{/if}
        </button>
      {/each}
    </nav>

    {#if loading}
      <div class="tiles">
        {#each Array(4) as _}<div class="card"><Skeleton width="40%" height="0.9rem" /><Skeleton width="30%" height="1.8rem" style="margin-top:0.75rem" /></div>{/each}
      </div>
      <div class="card" style="margin-top:1rem"><Skeleton height="1rem" /><Skeleton width="70%" height="1rem" style="margin-top:0.75rem" /></div>
    {:else}
      {#if tab === 'all'}
        <div class="tiles">
          <button class="tile" on:click={() => pick('buying')}>
            <span class="ticon buy"><ShoppingBag size={18} /></span>
            <span class="tlabel">Buying</span>
            <strong>{counts.buying}</strong>
            <span class="tsub">{plural(buyingDeals.filter((d) => !DEAL_DONE.includes(d.status)).length, 'deal')} · {plural(buyerOffers.filter((o) => OFFER_LIVE.includes(o.status)).length, 'offer')} · {plural(openEnquiries.length, 'enquiry', 'enquiries')}</span>
          </button>
          <button class="tile" on:click={() => pick('renting')}>
            <span class="ticon rent"><KeyRound size={18} /></span>
            <span class="tlabel">Renting</span>
            <strong>{counts.renting}</strong>
            <span class="tsub">{plural(liveLeases.length, 'place')} · {pendingApps.length} applied</span>
          </button>
          <button class="tile" on:click={() => pick('selling')}>
            <span class="ticon sell"><Tag size={18} /></span>
            <span class="tlabel">Selling</span>
            <strong>{counts.selling}</strong>
            <span class="tsub">{activeListings.length} listed · {sellerOffers.length} {sellerOffers.length === 1 ? 'offer' : 'offers'} · {leads.length} interested</span>
          </button>
          <button class="tile" on:click={() => pick('letting')}>
            <span class="ticon let"><Building2 size={18} /></span>
            <span class="tlabel">Letting</span>
            <strong>{unitTotals.total}</strong>
            <span class="tsub">units · {unitTotals.vacant} vacant · {unitTotals.occupied} let</span>
          </button>
        </div>

        {#if todo.length}
          <section class="card todo">
            <h2 class="sec-title"><Bell size={18} /> Needs you</h2>
            {#each todo as t}
              <a class="todo-row" href={t.href}>
                <span class="todo-icon"><svelte:component this={t.icon} size={16} /></span>
                <span class="grow">{t.text}</span>
                <span class="go">{t.cta} <ArrowRight size={14} /></span>
              </a>
            {/each}
          </section>
        {/if}
      {/if}

      <!-- Buying -->
      {#if show('buying') && has.buying}
        <section class="block">
          <div class="block-head">
            <h2 class="sec-title"><ShoppingBag size={18} /> Buying</h2>
            <a class="link" href="/saved">Saved plots and searches <ArrowRight size={14} /></a>
          </div>
          {#if buyingDeals.length}
            <div class="card list">
              {#each buyingDeals as d (d.id)}
                {@const st = dealStatus(d)}
                <div class="row">
                  <span class="ricon"><Handshake size={18} /></span>
                  <div class="grow">
                    <strong>{dealName(d)}</strong>
                    <span class="meta">From {d.seller_name || 'the owner'}{d.plot_district ? ` · ${d.plot_district}` : ''} · started {shortDate(d.created_at)}</span>
                  </div>
                  <span class="amount">{money(d.amount)}</span>
                  <span class="chip {st.tone}">{st.label}</span>
                </div>
              {/each}
            </div>
          {/if}
          {#if unrated.length}
            <h3 class="sub" id="rate">Rate your sellers</h3>
            <div class="card list">
              {#each unrated as r (r.transaction_id)}
                <div class="row rate-row">
                  <span class="ricon"><Star size={18} /></span>
                  <div class="grow">
                    <strong>{r.seller_name || 'The seller'} · {r.plot_name}</strong>
                    <span class="meta">Bought for {money(r.amount)} · completed {shortDate(r.completed_at)}</span>
                    <div class="rate-form">
                      <Stars size={22} value={ratePick[r.transaction_id] || 0} onpick={(n) => (ratePick = { ...ratePick, [r.transaction_id]: n })} label="Your rating" />
                      <input placeholder="How was it? (optional)" maxlength="1000" bind:value={rateText[r.transaction_id]} />
                      <button class="pbtn primary" on:click={() => sendRating(r)}>Send</button>
                    </div>
                  </div>
                </div>
              {/each}
            </div>
          {/if}
          {#if buyerOffers.length}
            <h3 class="sub">Your offers</h3>
            <div class="card list">
              {#each buyerOffers as o (o.id)}
                <a class="row link-row" href={`/leads?c=${o.interest_id}`}>
                  <span class="ricon"><HandCoins size={18} /></span>
                  <div class="grow">
                    <strong>{o.listing_title}</strong>
                    <span class="meta">{o.role === 'seller' ? `From ${o.other_name}` : `Asking ${money(o.asking_price)}`} · {shortDate(o.updated_at)}</span>
                  </div>
                  <span class="amount">{money(o.agreed_amount || (o.status === 'countered' ? o.counter_amount : o.amount))}</span>
                  <span class="chip {offerTone(o)}">{o.status_label}</span>
                </a>
              {/each}
            </div>
          {/if}
          {#if enquiries.length}
            <h3 class="sub">Your enquiries</h3>
            <div class="card list">
              {#each [...openEnquiries, ...pastEnquiries] as e (e.id)}
                <a class="row link-row" href={`/leads?c=${e.id}`}>
                  <span class="ricon"><Inbox size={18} /></span>
                  <div class="grow">
                    <strong>{e.listing_title}</strong>
                    <span class="meta">{e.listing_location || e.parcelId}{e.listing_price ? ` · ${money(e.listing_price)}` : ''}</span>
                  </div>
                  <span class="chip {enquiryTone(e)}">{e.status === 'rejected' ? 'Declined' : e.status === 'pending_consent' ? 'Waiting for owner' : e.lead_label}</span>
                </a>
              {/each}
            </div>
          {/if}
        </section>
      {/if}

      <!-- Renting -->
      {#if show('renting') && has.renting}
        <section class="block">
          <div class="block-head">
            <h2 class="sec-title"><KeyRound size={18} /> Renting</h2>
            <a class="link" href="/my-rentals">Open my rentals <ArrowRight size={14} /></a>
          </div>
          <div class="card list">
            {#each myLeases as l (l.id)}
              <a class="row link-row" href="/my-rentals">
                <span class="ricon"><KeyRound size={18} /></span>
                <div class="grow">
                  <strong>{l.unit_label} · {l.building_label}</strong>
                  <span class="meta"><MapPin size={12} /> {l.location || typeLabel(l.unit_type)}{l.start_date ? ` · from ${shortDate(l.start_date)}` : ''}</span>
                </div>
                <span class="amount">{money(l.monthly_rent)}<small>/mo</small></span>
                <span class="chip {leaseTone(l.status)}">{LEASE_STATUS[l.status] || l.status}</span>
              </a>
            {/each}
            {#each rentals.applications || [] as a (a.id)}
              <a class="row link-row" href="/my-rentals">
                <span class="ricon"><Clock size={18} /></span>
                <div class="grow">
                  <strong>Applied for {a.unit_label} · {a.building_label}</strong>
                  <span class="meta">{a.location || ''}{a.unit_rent ? ` · ${money(a.unit_rent)}/mo` : ''} · {shortDate(a.created_at)}</span>
                </div>
                <span class="chip {a.status === 'pending' ? 'blue' : a.status === 'accepted' ? 'green' : a.status === 'declined' ? 'red' : 'grey'}">{a.status === 'pending' ? 'Waiting for landlord' : a.status === 'accepted' ? 'Accepted' : a.status === 'declined' ? 'Declined' : 'Withdrawn'}</span>
              </a>
            {/each}
            {#each queue as w (w.id)}
              <a class="row link-row" href="/my-rentals">
                <span class="ricon"><ListOrdered size={18} /></span>
                <div class="grow">
                  <strong>Waiting list · {w.building_label}</strong>
                  <span class="meta">{w.location || ''}{w.unit_type ? ` · ${typeLabel(w.unit_type)}` : ''}</span>
                </div>
                <span class="chip {w.status === 'offered' ? 'green' : 'blue'}">{w.status === 'offered' ? 'Your turn' : `Number ${w.position} in line`}</span>
              </a>
            {/each}
          </div>
        </section>
      {/if}

      <!-- Selling -->
      {#if show('selling') && has.selling}
        <section class="block">
          <div class="block-head">
            <h2 class="sec-title"><Tag size={18} /> Selling</h2>
            <a class="link" href="/leads">Interested people{leads.length ? ` (${leads.length})` : ''} <ArrowRight size={14} /></a>
          </div>
          {#if sellerOffers.length}
            <h3 class="sub">Offers on your land</h3>
            <div class="card list">
              {#each sellerOffers as o (o.id)}
                <a class="row link-row" href={`/leads?c=${o.interest_id}`}>
                  <span class="ricon"><HandCoins size={18} /></span>
                  <div class="grow">
                    <strong>{o.listing_title}</strong>
                    <span class="meta">{o.role === 'seller' ? `From ${o.other_name}` : `Asking ${money(o.asking_price)}`} · {shortDate(o.updated_at)}</span>
                  </div>
                  <span class="amount">{money(o.agreed_amount || (o.status === 'countered' ? o.counter_amount : o.amount))}</span>
                  <span class="chip {offerTone(o)}">{o.status_label}</span>
                </a>
              {/each}
            </div>
          {/if}
          {#if sellingDeals.length}
            <div class="card list">
              {#each sellingDeals as d (d.id)}
                {@const st = dealStatus(d)}
                <div class="row">
                  <span class="ricon"><Handshake size={18} /></span>
                  <div class="grow">
                    <strong>{dealName(d)}</strong>
                    <span class="meta">To {d.buyer_name || d.counterparty || 'the buyer'} · started {shortDate(d.created_at)}</span>
                  </div>
                  <span class="amount">{money(d.amount)}</span>
                  <span class="chip {st.tone}">{st.label}</span>
                </div>
              {/each}
            </div>
          {/if}
          {#if listings.length}
            <h3 class="sub">Your listings</h3>
            <div class="cards">
              {#each listings as l (l.id)}
                <div class="card listing">
                  <a class="cover" href={l.plot_id ? `/plots/${l.plot_id}` : '/my-plots'}>
                    {#if cover(l)}<img src={cover(l)} alt={l.title} />{:else}<span class="nophoto"><Camera size={22} /> No photos</span>{/if}
                    <span class="badge">{l.listing_type === 'sale' ? 'For sale' : 'For lease'}</span>
                  </a>
                  <div class="lbody">
                    <strong>{l.title}</strong>
                    {#if l.location}<span class="meta"><MapPin size={12} /> {l.location}</span>{/if}
                    <span class="price">{money(l.asking_price) || 'Price on request'}{#if l.listing_type !== 'sale'}<small> / month</small>{/if}</span>
                    <div class="lfoot">
                      <span class="chip {l.status === 'active' ? 'green' : 'grey'}">{l.status === 'active' ? 'Listed' : l.status === 'cancelled' ? 'Removed' : l.status}</span>
                      {#if l.status === 'active'}
                        <button class="icon-btn" title="Change price" aria-label="Change price" on:click={() => changePrice(l)}><Pencil size={15} /></button>
                        <button class="icon-btn" title="Remove listing" aria-label="Remove listing" on:click={() => removeListing(l)}><Trash2 size={15} /></button>
                      {/if}
                    </div>
                  </div>
                </div>
              {/each}
            </div>
          {/if}
        </section>
      {/if}

      <!-- Letting -->
      {#if show('letting') && has.letting}
        <section class="block">
          <div class="block-head">
            <h2 class="sec-title"><Building2 size={18} /> Letting</h2>
            <a class="link" href="/buildings">All buildings <ArrowRight size={14} /></a>
          </div>
          <div class="cards">
            {#each buildings as b (b.id)}
              <a class="card listing" href={`/buildings/${b.id}`}>
                <span class="cover">
                  {#if buildingCover(b)}<img src={buildingCover(b)} alt={b.label} />{:else}<span class="nophoto"><Camera size={22} /> Needs photos</span>{/if}
                  <span class="badge">{b.government ? 'Government' : b.role === 'caretaker' ? 'You look after it' : buildingTypeLabel(b.structure_type)}</span>
                </span>
                <span class="lbody">
                  <strong>{b.label}</strong>
                  {#if b.location}<span class="meta"><MapPin size={12} /> {b.location}</span>{/if}
                  <span class="occ">
                    <span><b>{b.counts?.total || 0}</b> units</span>
                    <span><b>{b.counts?.vacant || 0}</b> vacant</span>
                    <span><b>{(b.counts?.occupied || 0) + (b.counts?.notice || 0)}</b> let</span>
                  </span>
                  {#if b.pending_applications}<span class="chip blue">{b.pending_applications} application{b.pending_applications === 1 ? '' : 's'} waiting</span>{/if}
                  {#if (b.photos?.length || 0) < (b.min_photos || 2)}<span class="chip amber">Add photos to list it</span>{/if}
                </span>
              </a>
            {/each}
          </div>
        </section>
      {/if}

      {#if starters.length}
        <section class="block">
          {#if tab === 'all'}<h2 class="sec-title">More you can do</h2>{/if}
          <div class="starters">
            {#each starters as s}
              {@const st = STARTERS[s]}
              <div class="card starter">
                <span class="ticon {s === 'buying' ? 'buy' : s === 'renting' ? 'rent' : s === 'selling' ? 'sell' : 'let'}"><svelte:component this={st.icon} size={18} /></span>
                <strong>{st.title}</strong>
                <p>{st.text}</p>
                <a class="pbtn small" href={st.href}>{st.cta} <ArrowRight size={14} /></a>
              </div>
            {/each}
          </div>
        </section>
      {/if}
    {/if}
  </div>
</div>

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 1100px; margin: 0 auto; padding: 1.5rem 1.5rem 4rem; }
  .head { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-bottom: 1rem; }
  .head h1 { margin: 0; font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; color: var(--text-heading); }
  .head p { margin: 0.25rem 0 0; color: var(--text-muted); }
  .head-actions { display: flex; gap: 0.5rem; flex-wrap: wrap; }

  .tabs { display: flex; gap: 0.4rem; overflow-x: auto; padding-bottom: 2px; margin-bottom: 1.25rem; scrollbar-width: none; }
  .tab { display: inline-flex; align-items: center; gap: 6px; padding: 0.55rem 1rem; border-radius: var(--radius-pill); border: none; background: var(--surface-card); color: var(--text-body); font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; white-space: nowrap; box-shadow: var(--shadow-card); }
  .tab:hover { color: var(--text-heading); }
  .tab.active { background: var(--color-primary); color: var(--text-on-primary); }
  .tab .n { font-size: 0.75rem; padding: 0 0.45rem; border-radius: 999px; background: var(--surface-sunken); color: var(--text-heading); }
  .tab.active .n { background: rgba(255, 255, 255, 0.25); color: inherit; }

  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; min-width: 0; }
  .tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; }
  .tile { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; text-align: left; border: none; font: inherit; cursor: pointer; background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.1rem 1.25rem; color: var(--text-body); min-width: 0; }
  .tile:hover { outline: 2px solid var(--color-primary-soft); }
  .tile strong { font-size: 1.75rem; font-weight: 800; color: var(--text-heading); line-height: 1.2; }
  .tlabel { font-weight: 600; color: var(--text-muted); font-size: 0.85rem; margin-top: 0.5rem; }
  .tsub { font-size: 0.8rem; color: var(--text-muted); }
  .ticon { width: 38px; height: 38px; border-radius: 12px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
  .ticon.buy { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .ticon.rent { background: var(--color-primary-soft); color: var(--color-primary); }
  .ticon.sell { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .ticon.let { background: var(--surface-sunken); color: var(--text-heading); }

  .todo { margin-top: 1rem; padding: 1rem 1.25rem; }
  .todo-row { display: flex; align-items: center; gap: 0.75rem; padding: 0.7rem 0; border-top: 1px solid var(--border-subtle); text-decoration: none; color: var(--text-body); font-size: 0.925rem; }
  .todo-row:first-of-type { border-top: none; }
  .todo-icon { width: 32px; height: 32px; border-radius: 10px; background: var(--color-amber-soft); color: var(--color-amber-text); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
  .go { display: inline-flex; align-items: center; gap: 4px; font-weight: 700; color: var(--color-primary); white-space: nowrap; font-size: 0.875rem; }

  .block { margin-top: 1.75rem; }
  .block-head { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 0.75rem; }
  .sec-title { display: flex; align-items: center; gap: 0.5rem; margin: 0 0 0.25rem; font-size: 1.0625rem; color: var(--text-heading); }
  .block > .sec-title { margin-bottom: 0.75rem; }
  .sub { margin: 1.1rem 0 0.6rem; font-size: 0.9rem; color: var(--text-muted); font-weight: 700; }
  .link { display: inline-flex; align-items: center; gap: 4px; color: var(--color-primary); font-weight: 600; font-size: 0.875rem; text-decoration: none; }

  .list { padding: 0.25rem 1.25rem; }
  .row { display: flex; align-items: center; gap: 0.75rem; padding: 0.8rem 0; border-bottom: 1px solid var(--border-subtle); color: inherit; text-decoration: none; }
  .row:last-child { border-bottom: none; }
  .link-row:hover strong { color: var(--color-primary); }
  .ricon { width: 38px; height: 38px; border-radius: 12px; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .grow strong { color: var(--text-heading); overflow-wrap: anywhere; }
  .meta { display: flex; align-items: center; gap: 4px; font-size: 0.8125rem; color: var(--text-muted); overflow-wrap: anywhere; flex-wrap: wrap; }
  .amount { font-weight: 700; color: var(--text-heading); white-space: nowrap; font-size: 0.925rem; }
  .amount small, .price small { font-weight: 500; color: var(--text-muted); }

  .chip { font-size: 0.75rem; font-weight: 700; padding: 0.3rem 0.7rem; border-radius: 999px; white-space: nowrap; background: var(--surface-sunken); color: var(--text-heading); align-self: center; }
  .chip.green { background: var(--color-primary-soft); color: var(--color-primary); }
  .chip.blue { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .chip.amber { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .chip.red { background: var(--color-danger-soft); color: var(--color-danger); }

  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(260px, 100%), 1fr)); gap: 1rem; }
  .listing { padding: 0; overflow: hidden; display: flex; flex-direction: column; text-decoration: none; color: inherit; }
  .cover { position: relative; display: block; text-decoration: none; height: 150px; background: var(--surface-muted); }
  .cover img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .nophoto { height: 100%; display: flex; align-items: center; justify-content: center; gap: 6px; color: var(--text-muted); font-size: 0.85rem; }
  .badge { position: absolute; top: 10px; left: 10px; background: var(--surface-card); color: var(--text-heading); font-size: 0.75rem; font-weight: 700; padding: 0.25rem 0.65rem; border-radius: 999px; }
  .lbody { padding: 0.9rem 1rem 1rem; display: flex; flex-direction: column; gap: 4px; align-items: flex-start; }
  .lbody .chip { align-self: flex-start; }
  .lbody strong { color: var(--text-heading); overflow-wrap: anywhere; }
  .price { font-weight: 800; color: var(--text-heading); font-size: 1.05rem; margin-top: 2px; }
  .lfoot { display: flex; align-items: center; gap: 0.4rem; margin-top: 0.4rem; width: 100%; }
  .lfoot .chip { margin-right: auto; }
  .occ { display: flex; gap: 0.75rem; font-size: 0.8125rem; color: var(--text-muted); margin: 2px 0 4px; }
  .occ b { color: var(--text-heading); }
  .icon-btn { width: 34px; height: 34px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; flex-shrink: 0; }
  .icon-btn:hover { background: var(--surface-hover); }

  .starters { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(240px, 100%), 1fr)); gap: 1rem; }
  .starter { display: flex; flex-direction: column; align-items: flex-start; gap: 0.4rem; }
  .starter strong { color: var(--text-heading); margin-top: 0.35rem; }
  .starter p { margin: 0 0 0.5rem; color: var(--text-muted); font-size: 0.875rem; line-height: 1.45; flex: 1; }

  .pbtn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.65rem 1.2rem; border-radius: var(--radius-pill); border: none; font: inherit; font-weight: 600; font-size: 0.9rem; cursor: pointer; text-decoration: none; background: var(--surface-card); color: var(--text-heading); white-space: nowrap; box-shadow: var(--shadow-card); }
  .starter .pbtn { background: var(--surface-sunken); box-shadow: none; }
  .pbtn:hover { background: var(--surface-hover); }
  .pbtn.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .pbtn.primary:hover { background: var(--color-primary-hover); }
  .pbtn.small { padding: 0.5rem 0.95rem; font-size: 0.85rem; }

  @media (max-width: 860px) { .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 560px) {
    .wrap { padding: 1rem 1rem 5rem; }
    .head-actions { width: 100%; }
    .head-actions .pbtn { flex: 1; }
    .tile { padding: 0.9rem 1rem; }
    .row { flex-wrap: wrap; }
    .row .grow { flex-basis: calc(100% - 50px); }
    .row .amount { margin-left: 50px; }
  }
  .rate-row { align-items: flex-start; }
  .rate-form { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.5rem; }
  .rate-form input { flex: 1; min-width: 160px; border: 1px solid var(--border); border-radius: 999px; padding: 0.5rem 0.85rem; font: inherit; font-size: 0.875rem; background: var(--surface-card); color: var(--text-heading); }
</style>
