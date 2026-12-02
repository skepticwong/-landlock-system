// src/lib/leads.js
// Buyer leads, site visits, saved searches and price changes.
import { browser } from '$app/environment';
import { BACKEND_URL } from '$lib/marketplace.js';

const API = `${BACKEND_URL}/api`;

function headers(json = false) {
  const token = browser ? localStorage.getItem('token') : null;
  return {
    ...(json ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {})
  };
}

async function call(path, { method = 'GET', body } = {}) {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: headers(body !== undefined),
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

export const LEAD_STATUSES = [
  { value: 'new', label: 'New' },
  { value: 'contacted', label: 'Contacted' },
  { value: 'visit_booked', label: 'Visit booked' },
  { value: 'offer', label: 'Offer' },
  { value: 'sold', label: 'Sold' },
  { value: 'closed', label: 'Closed' }
];

export const LEAD_COLORS = {
  new: '#f97316',
  contacted: '#0891b2',
  visit_booked: '#7c3aed',
  offer: '#2563eb',
  sold: '#16a34a',
  closed: '#64748b'
};

// ── Leads ────────────────────────────────────────────────
export const sendContactForm = (listingId, form) =>
  call(`/listings/${listingId}/interest`, { method: 'POST', body: form });
export const fetchLeads = () => call('/leads');
export const fetchMyEnquiries = () => call('/interests/my');
export const setLeadStatus = (id, lead_status, seller_note) =>
  call(`/leads/${id}/status`, {
    method: 'PUT',
    body: seller_note === undefined ? { lead_status } : { lead_status, seller_note }
  });
export const acceptLead = (id) => call(`/interests/${id}/approve`, { method: 'POST' });
export const declineLead = (id) => call(`/interests/${id}/reject`, { method: 'POST' });
export const fetchSalePrefill = (id) => call(`/leads/${id}/sale-prefill`);

// ── Site visits ──────────────────────────────────────────
export const requestVisit = (interestId, slots, note = '') =>
  call(`/interests/${interestId}/visits`, { method: 'POST', body: { slots, note } });
export const confirmVisit = (visitId, slot, note = '') =>
  call(`/visits/${visitId}/confirm`, { method: 'POST', body: { slot, note } });
export const declineVisit = (visitId, note = '') =>
  call(`/visits/${visitId}/decline`, { method: 'POST', body: { note } });
export const cancelVisit = (visitId) => call(`/visits/${visitId}/cancel`, { method: 'POST' });

// ── Saved searches ───────────────────────────────────────
export const fetchSavedSearches = () => call('/saved-searches');
export const createSavedSearch = (filters, options = {}) =>
  call('/saved-searches', { method: 'POST', body: { filters, ...options } });
export const updateSavedSearch = (id, changes) =>
  call(`/saved-searches/${id}`, { method: 'PUT', body: changes });
export const deleteSavedSearch = (id) => call(`/saved-searches/${id}`, { method: 'DELETE' });

// ── Listing price ────────────────────────────────────────
export const changeListingPrice = (listingId, asking_price) =>
  call(`/listings/${listingId}/price`, { method: 'PUT', body: { asking_price } });

// ── Helpers ──────────────────────────────────────────────

/** "Fri 05 Dec, 10:00" in the viewer's locale. */
export function formatSlot(slot) {
  if (!slot) return '';
  const d = new Date(slot);
  if (Number.isNaN(d.getTime())) return slot;
  return d.toLocaleString('en-GB', {
    weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'
  });
}

/** Value for <input type="datetime-local" min=...>: now, rounded up to the hour. */
export function minSlotValue() {
  const d = new Date();
  d.setMinutes(0, 0, 0);
  d.setHours(d.getHours() + 1);
  return toLocalInput(d);
}

/** A sensible default suggestion: N days from now at 10:00. */
export function suggestedSlot(daysAhead) {
  const d = new Date();
  d.setDate(d.getDate() + daysAhead);
  d.setHours(10, 0, 0, 0);
  return toLocalInput(d);
}

function toLocalInput(d) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Filters as marketplace URL params, and back. */
export function filtersToQuery(filters) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters || {})) {
    if (value === null || value === undefined || value === '' || (key === 'listing_type' && value === 'all')) continue;
    params.set(key, String(value));
  }
  return params.toString();
}
