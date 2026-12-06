// src/lib/offers.js
// Offers on land for sale: make, counter, accept, decline, withdraw.
import { browser } from '$app/environment';
import { BACKEND_URL } from '$lib/marketplace.js';

const API = `${BACKEND_URL}/api`;

async function call(path, { method = 'GET', body } = {}) {
  const token = browser ? localStorage.getItem('token') : null;
  const res = await fetch(`${API}${path}`, {
    method,
    headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || data.message || 'Something went wrong');
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const makeOffer = (listingId, offer) => call(`/listings/${listingId}/offers`, { method: 'POST', body: offer });
export const myOffers = (role) => call(`/offers${role ? `?role=${role}` : ''}`);
export const getOffer = (id) => call(`/offers/${id}`);
/** action: accept | decline | counter | revise | withdraw | cancel */
export const actOnOffer = (id, action, body = {}) => call(`/offers/${id}/${action}`, { method: 'POST', body });

export const LIVE_OFFER = ['pending', 'countered', 'accepted'];

/** Words for one step in an offer's history. */
export function eventText(e, role) {
  const who = e.by === 'system' ? '' : e.by === role ? 'You' : e.by === 'buyer' ? 'Buyer' : 'Owner';
  const amt = e.amount ? ` MK ${Number(e.amount).toLocaleString()}` : '';
  switch (e.action) {
    case 'offered': return `${who} offered${amt}`;
    case 'countered': return `${who} countered with${amt}`;
    case 'revised': return `${who} changed the offer to${amt}`;
    case 'accepted': return `${who} accepted${amt}`;
    case 'declined': return who ? `${who} declined` : 'Closed: the owner accepted another offer';
    case 'declined_counter': return `${who} declined the counter-offer`;
    case 'withdrawn': return `${who} withdrew the offer`;
    case 'cancelled': return `${who} cancelled the accepted offer`;
    case 'expired': return 'Expired with no answer';
    case 'sale_started': return 'Sale started on LandLock';
    case 'sale_rejected': return 'The sale did not go through';
    case 'sold': return 'Sold';
    default: return e.action;
  }
}
