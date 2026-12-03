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

async function upload(path, form, method = 'POST') {
  const res = await fetch(`${API}${path}`, { method, headers: headers(false), body: form });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || data.message || 'Upload failed');
    err.status = res.status;
    throw err;
  }
  return data;
}

/** Shrink a phone photo (often 4-8 MB) to a ~1600px JPEG before upload. */
export async function shrinkPhoto(file, max = 1600, quality = 0.82) {
  if (typeof createImageBitmap === 'undefined' || !file.type.startsWith('image/')) return file;
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, max / Math.max(bmp.width, bmp.height));
    if (scale === 1 && file.size < 1.5e6) return file;
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    canvas.getContext('2d').drawImage(bmp, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality));
    return blob ? new File([blob], file.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' }) : file;
  } catch {
    return file;
  }
}

export const MIN_BUILDING_PHOTOS = 2;
export const MAX_BUILDING_PHOTOS = 12;
export const photoUrl = (path) => (path ? `http://localhost:5000${path}` : null);

export const listBuildings = () => call('/buildings');
export const getBuilding = (id) => call(`/buildings/${id}`);
export const CAPTION_MAX = 200;
export function createBuilding(plotId, body, photos, captions = []) {
  const form = new FormData();
  for (const [k, v] of Object.entries(body)) if (v !== undefined && v !== null) form.append(k, Array.isArray(v) ? JSON.stringify(v) : String(v));
  for (const f of photos) form.append('photos', f);
  form.append('captions', JSON.stringify(photos.map((_, i) => captions[i] || '')));
  return upload(`/plots/${plotId}/structures`, form);
}
export function addBuildingPhotos(buildingId, photos, captions = []) {
  const form = new FormData();
  for (const f of photos) form.append('photos', f);
  form.append('captions', JSON.stringify(photos.map((_, i) => captions[i] || '')));
  return upload(`/buildings/${buildingId}/photos`, form);
}
/** Text under one photo, or (photoId null) the same text under every photo */
export const captionBuildingPhoto = (buildingId, photoId, caption) =>
  call(`/buildings/${buildingId}/photos${photoId ? `/${photoId}` : ''}`, { method: 'PUT', body: { caption } });
export const MAX_UNIT_PHOTOS = 8;
/** A unit's own photos (optional; shown before the building's photos) */
export function addUnitPhotos(unitId, photos, captions = []) {
  const form = new FormData();
  for (const f of photos) form.append('photos', f);
  form.append('captions', JSON.stringify(photos.map((_, i) => captions[i] || '')));
  return upload(`/units/${unitId}/photos`, form);
}
export const captionUnitPhoto = (unitId, photoId, caption) => call(`/units/${unitId}/photos/${photoId}`, { method: 'PUT', body: { caption } });
export const deleteUnitPhoto = (unitId, photoId) => call(`/units/${unitId}/photos/${photoId}`, { method: 'DELETE' });
export const deleteBuildingPhoto = (buildingId, photoId) => call(`/buildings/${buildingId}/photos/${photoId}`, { method: 'DELETE' });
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
/** A building with several units to let, and the units still free */
export const getRentalBuilding = (id) => call(`/rental-buildings/${id}`);
export const applyForRental = (id, message) => call(`/rentals/${id}/apply`, { method: 'POST', body: { message } });

// Applications and leases (phase 2)
export const buildingApplications = (buildingId) => call(`/buildings/${buildingId}/applications`);
export const acceptApplication = (id, terms) => call(`/applications/${id}/accept`, { method: 'POST', body: terms });
export const declineApplication = (id, reason) => call(`/applications/${id}/decline`, { method: 'POST', body: { reason } });
export const withdrawApplication = (id) => call(`/applications/${id}/withdraw`, { method: 'POST' });
export const addTenant = (unitId, body) => call(`/units/${unitId}/leases`, { method: 'POST', body });
export const getLease = (id) => call(`/leases/${id}`);
export const leaseAction = (id, action, body = {}) => call(`/leases/${id}/${action}`, { method: 'POST', body });
export const myRentals = () => call('/my-rentals');

// Waiting lists
export const publicWaitlists = () => call('/waitlists');
export const setWaitlist = (buildingId, enabled) => call(`/buildings/${buildingId}/waitlist`, { method: 'PUT', body: { enabled } });
export const buildingWaitlist = (buildingId) => call(`/buildings/${buildingId}/waitlist`);
export const joinWaitlist = (buildingId, body) => call(`/buildings/${buildingId}/waitlist/join`, { method: 'POST', body });
export const removeFromWaitlist = (buildingId, entryId) => call(`/buildings/${buildingId}/waitlist/${entryId}`, { method: 'DELETE' });
export const waitlistAction = (entryId, action) => call(`/waitlist/${entryId}/${action}`, { method: 'POST' });

export const LEASE_STATUS = {
  reserved: 'Waiting to be confirmed',
  active: 'Active',
  notice: 'Notice given',
  ended: 'Ended',
  cancelled: 'Cancelled',
  expired: 'Hold ran out'
};

export function shortDate(iso) {
  if (!iso) return '';
  return new Date(iso.length === 10 ? `${iso}T00:00:00` : iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

/** "2 days 4 hours" / "5 hours" / "40 minutes" until an ISO time */
export function timeLeft(iso) {
  if (!iso) return '';
  const mins = Math.max(0, Math.round((new Date(iso).getTime() - Date.now()) / 60000));
  if (mins < 60) return `${mins} minute${mins === 1 ? '' : 's'}`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} hour${hrs === 1 ? '' : 's'}`;
  const days = Math.floor(hrs / 24);
  const rest = hrs % 24;
  return `${days} day${days === 1 ? '' : 's'}${rest ? ` ${rest} hour${rest === 1 ? '' : 's'}` : ''}`;
}

export const today = () => new Date().toISOString().slice(0, 10);
export const ordinal = (n) => `${n}${[, 'st', 'nd', 'rd'][(n % 100 >> 3) ^ 1 && n % 10] || 'th'}`;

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

const UNIT_WORDS = {
  flat: ['flat', 'flats'], room: ['room', 'rooms'], house: ['house', 'houses'], shop: ['shop', 'shops'],
  stall: ['market stall', 'market stalls'], office: ['office', 'offices'], warehouse: ['warehouse', 'warehouses'],
  parking: ['parking bay', 'parking bays']
};
/** "flats" for a building of flats, "units" when it mixes kinds. n === 1 gives the singular. */
export function unitWord(kinds, n = 2) {
  const list = [...new Set(kinds || [])];
  const pair = list.length === 1 ? UNIT_WORDS[list[0]] : null;
  return (pair || ['unit', 'units'])[n === 1 ? 0 : 1];
}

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
