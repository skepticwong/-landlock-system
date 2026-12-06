// src/lib/repairs.js
// Tenant repair requests: the tenant reports, the landlord or caretaker books a
// visit and marks it fixed, the tenant confirms (or it closes itself after 7 days).
import { shrinkPhoto } from './rentals.js';

const API = 'http://localhost:5000/api';

function auth() {
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('token') : null;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function send(path, { method = 'GET', body, form } = {}) {
  const headers = auth();
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${API}${path}`, { method, headers, body: form || (body !== undefined ? JSON.stringify(body) : undefined) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || data.message || 'Something went wrong');
    err.status = res.status;
    throw err;
  }
  return data;
}

export const repairOptions = () => send('/repairs/options');
export const myRepairs = () => send('/repairs/mine');
export const buildingRepairs = (buildingId, status = 'open') => send(`/buildings/${buildingId}/repairs?status=${status}`);
export const getRepair = (id) => send(`/repairs/${id}`);
export const repairAction = (id, action, body = {}) => send(`/repairs/${id}/${action}`, { method: 'POST', body });

export async function reportRepair(leaseId, fields, photos = []) {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) if (v !== undefined && v !== null) form.append(k, String(v));
  for (const p of photos) form.append('photos', await shrinkPhoto(p));
  return send(`/leases/${leaseId}/repairs`, { method: 'POST', form });
}

export async function addRepairPhotos(id, photos) {
  const form = new FormData();
  for (const p of photos) form.append('photos', await shrinkPhoto(p));
  return send(`/repairs/${id}/photos`, { method: 'POST', form });
}

/** Steps shown on the progress bar. */
export const STEPS = [
  { key: 'reported', label: 'Reported' },
  { key: 'seen', label: 'Seen' },
  { key: 'scheduled', label: 'Visit booked' },
  { key: 'fixed', label: 'Fixed' },
  { key: 'closed', label: 'Done' }
];

export function stepIndex(status) {
  return Math.max(0, STEPS.findIndex((s) => s.key === status));
}

export const EVENT_TEXT = {
  reported: 'reported the problem',
  seen: 'saw the request',
  scheduled: 'booked a visit for',
  fixed: 'marked it fixed',
  confirmed: 'confirmed it is fixed',
  reopened: 'reopened it',
  withdrawn: 'withdrew the request',
  photos: 'added photos',
  auto_closed: 'Closed by itself',
  message: ''
};

export const CLOSED_HOW = { confirmed: 'Fixed and confirmed', withdrawn: 'Withdrawn', auto: 'Closed after 7 days' };

export function when(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const days = Math.floor((Date.now() - d.getTime()) / 864e5);
  const time = d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  if (days < 1 && d.getDate() === new Date().getDate()) return `Today ${time}`;
  if (days < 2) return `Yesterday ${time}`;
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) + ` ${time}`;
}

export function visitText(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}
