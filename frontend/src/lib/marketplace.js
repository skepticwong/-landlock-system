// src/lib/marketplace.js
// Public plot pages (FR-1) and favorites (FR-3) API helpers.
import { writable, get } from 'svelte/store';
import { browser } from '$app/environment';
import { showToast } from '$lib/notify';

// Set VITE_API_URL in frontend/.env to point at another backend.
export const BACKEND_URL = (import.meta.env.VITE_API_URL || 'http://localhost:5000').replace(/\/$/, '');
const API = `${BACKEND_URL}/api`;

function token() {
  return browser ? localStorage.getItem('token') : null;
}

function authHeaders() {
  const t = token();
  return t ? { Authorization: `Bearer ${t}` } : {};
}

export function isSignedIn() {
  return !!token();
}

export function mediaUrl(path) {
  if (!path) return null;
  return path.startsWith('http') ? path : `${BACKEND_URL}${path}`;
}

/**
 * Load the public page data for a plot. Works on the server (SSR, pass
 * SvelteKit's fetch) and in the browser. Never throws: an unreachable backend
 * comes back as { available: false, reason: 'unreachable' }.
 */
export async function fetchPublicPlot(plotId, fetchFn = fetch, withAuth = false) {
  try {
    const res = await fetchFn(`${API}/public/plots/${plotId}`, {
      headers: withAuth ? authHeaders() : {}
    });
    const body = await res.json().catch(() => null);
    if (body && typeof body.available === 'boolean') return body;
    return { available: false, reason: res.status === 404 ? 'not_found' : 'unreachable' };
  } catch {
    return { available: false, reason: 'unreachable' };
  }
}

export async function verifyPlotLink(plotId, code, fetchFn = fetch) {
  try {
    const res = await fetchFn(`${API}/public/plots/${plotId}/verify?code=${encodeURIComponent(code || '')}`);
    return await res.json();
  } catch {
    return { valid: false, reason: 'unreachable' };
  }
}

export async function fetchContactState(plotId) {
  if (!token()) return { state: 'signed_out' };
  const res = await fetch(`${API}/plots/${plotId}/contact`, { headers: authHeaders() });
  if (res.status === 401) return { state: 'signed_out' };
  if (!res.ok) throw new Error('Could not load contact details');
  return res.json();
}

/** Owner only: add photos to a listing (multipart, the backend keeps 5 at most). */
export async function uploadListingPhotos(listingId, files) {
  const body = new FormData();
  for (const file of files) body.append('images', file);
  const res = await fetch(`${API}/listings/${listingId}/images`, {
    method: 'POST',
    headers: authHeaders(),
    body
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || 'Could not upload the photos');
  return data;
}

export function verificationLink(plotId, code) {
  const origin = browser ? window.location.origin : '';
  return `${origin}/plots/${plotId}/verify?code=${code}`;
}

// ── Favorites ────────────────────────────────────────────

/** Listing ids the signed-in user has favorited. */
export const favoriteIds = writable(new Set());
let favoritesLoaded = false;

export async function loadFavoriteIds(force = false) {
  if (!token()) {
    favoriteIds.set(new Set());
    return;
  }
  if (favoritesLoaded && !force) return;
  try {
    const res = await fetch(`${API}/favorites/ids`, { headers: authHeaders() });
    if (res.ok) {
      favoriteIds.set(new Set(await res.json()));
      favoritesLoaded = true;
    }
  } catch {
    /* offline: keep what we have */
  }
}

/**
 * Heart toggle with an optimistic update (FR-3.2): the heart flips at once
 * and flips back with an error toast if the server refuses.
 * Returns the new favorited state, or null when the user must sign in.
 */
export async function toggleFavorite(listingId) {
  if (!token()) {
    showToast('info', 'Log in to save plots to your favorites.');
    return null;
  }
  const wasFavorite = get(favoriteIds).has(listingId);
  const apply = (fav) =>
    favoriteIds.update((ids) => {
      const next = new Set(ids);
      fav ? next.add(listingId) : next.delete(listingId);
      return next;
    });

  apply(!wasFavorite);
  try {
    const res = await fetch(`${API}/favorites/${listingId}`, {
      method: wasFavorite ? 'DELETE' : 'PUT',
      headers: authHeaders()
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.error || body.message || 'Could not update your saved plots');
    }
    showToast('success', wasFavorite ? 'Removed from saved plots.' : 'Saved. Find it under Saved Plots.', 2500);
    return !wasFavorite;
  } catch (err) {
    apply(wasFavorite);
    showToast('error', err.message || 'Could not update your saved plots');
    return wasFavorite;
  }
}

export async function fetchFavorites() {
  const res = await fetch(`${API}/favorites`, { headers: authHeaders() });
  if (!res.ok) throw new Error('Could not load your saved plots');
  return res.json();
}

export async function markFavoritesSeen() {
  await fetch(`${API}/favorites/seen`, { method: 'POST', headers: authHeaders() });
}

// ── Formatting ───────────────────────────────────────────

export function formatPrice(value) {
  if (value === null || value === undefined || value === '') return 'Price on request';
  return `MK ${Number(value).toLocaleString()}`;
}

export function formatArea(m2) {
  if (!m2) return null;
  if (m2 >= 10000) return `${(m2 / 10000).toFixed(2)} ha`;
  return `${Math.round(m2).toLocaleString()} m²`;
}

export function formatDate(value) {
  if (!value) return '';
  return new Date(value).toLocaleDateString('en-GB', { year: 'numeric', month: 'short', day: 'numeric' });
}
