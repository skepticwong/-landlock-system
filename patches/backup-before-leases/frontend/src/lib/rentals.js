// src/lib/rentals.js
// Buildings, units, caretakers and rental listings (rentals phase 1).
const API = 'http://localhost:5000/api';

function headers(json = false) {
  const h = {};
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('token') : null;
  if (token) h.Authorization = `Bearer ${token}`;
  if (json) h['Content-Type'] = 'application/json';
  return h;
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
    throw err;
  }
  return data;
}

export const listBuildings = () => call('/buildings');
export const getBuilding = (id) => call(`/buildings/${id}`);
export const createBuilding = (plotId, body) => call(`/plots/${plotId}/structures`, { method: 'POST', body });
export const addUnits = (buildingId, body) => call(`/buildings/${buildingId}/units`, { method: 'POST', body });
export const updateUnit = (id, body) => call(`/units/${id}`, { method: 'PUT', body });
export const deleteUnit = (id) => call(`/units/${id}`, { method: 'DELETE' });
export const addCaretaker = (buildingId, phone) =>
  call(`/buildings/${buildingId}/managers`, { method: 'POST', body: { phone } });
export const removeCaretaker = (buildingId, managerId) =>
  call(`/buildings/${buildingId}/managers/${managerId}`, { method: 'DELETE' });

export function searchRentals(filters = {}) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) {
    if (v !== '' && v !== null && v !== undefined) q.set(k, String(v));
  }
  const qs = q.toString();
  return call(`/rentals${qs ? `?${qs}` : ''}`);
}
export const getRental = (id) => call(`/rentals/${id}`);
export const enquireRental = (id, message) => call(`/rentals/${id}/enquire`, { method: 'POST', body: { message } });

export const UNIT_TYPES = [
  { value: 'flat', label: 'Flat' },
  { value: 'room', label: 'Room' },
  { value: 'house', label: 'House' },
  { value: 'shop', label: 'Shop' },
  { value: 'stall', label: 'Market stall' },
  { value: 'office', label: 'Office' },
  { value: 'warehouse', label: 'Warehouse' },
  { value: 'parking', label: 'Parking bay' },
  { value: 'other', label: 'Other' }
];

export const UNIT_STATUSES = [
  { value: 'vacant', label: 'Vacant' },
  { value: 'reserved', label: 'Reserved' },
  { value: 'occupied', label: 'Occupied' },
  { value: 'notice', label: 'On notice' }
];

export const BUILDING_TYPES = [
  { value: 'apartment', label: 'Apartment block' },
  { value: 'house', label: 'House' },
  { value: 'shop', label: 'Shops / market' },
  { value: 'office', label: 'Office block' },
  { value: 'warehouse', label: 'Warehouse' },
  { value: 'other', label: 'Other' }
];

export const typeLabel = (v) => UNIT_TYPES.find((t) => t.value === v)?.label || v || '';
export const statusLabel = (v) => UNIT_STATUSES.find((t) => t.value === v)?.label || v || '';
export const buildingTypeLabel = (v) => BUILDING_TYPES.find((t) => t.value === v)?.label || v || '';

export function money(n) {
  if (n === null || n === undefined || n === '') return '';
  return `MK ${Number(n).toLocaleString('en-GB', { maximumFractionDigits: 0 })}`;
}

/** Labels a numbered range will make, e.g. ("S", 1, 3, false) -> S1, S2, S3 */
export function rangeLabels(prefix, from, to, pad) {
  const a = parseInt(from, 10);
  const b = parseInt(to, 10);
  if (!Number.isFinite(a) || !Number.isFinite(b) || b < a) return [];
  const width = pad ? String(b).length : 0;
  const out = [];
  for (let n = a; n <= b && out.length < 301; n++) out.push(`${prefix || ''}${String(n).padStart(width, '0')}`);
  return out;
}
