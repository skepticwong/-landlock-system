// src/lib/trust.js
// Seller profiles, ratings after a sale, and reporting a listing.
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
    throw err;
  }
  return data;
}

export const getSeller = (id) => call(`/sellers/${id}`);
export const reviewableSales = () => call('/transactions/reviewable');
export const rateSale = (txId, rating, text = '') => call(`/transactions/${txId}/review`, { method: 'POST', body: { rating, text } });
export const reportReasons = () => call('/report-reasons');
export const reportListing = (listingId, reason, details = '') => call(`/listings/${listingId}/report`, { method: 'POST', body: { reason, details } });
export const adminReports = (status = 'open') => call(`/admin/reports?status=${status}`);
export const decideReport = (id, action, note = '') => call(`/admin/reports/${id}`, { method: 'POST', body: { action, note } });
