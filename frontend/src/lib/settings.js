// src/lib/settings.js
// System settings (admin), each person's preferences, and their account.
const API = 'http://localhost:5000/api';

async function call(path, { method = 'GET', body } = {}) {
  const h = {};
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem('token') : null;
  if (token) h.Authorization = `Bearer ${token}`;
  if (body !== undefined) h['Content-Type'] = 'application/json';
  const res = await fetch(`${API}${path}`, { method, headers: h, body: body !== undefined ? JSON.stringify(body) : undefined });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || data.message || 'Something went wrong');
    err.status = res.status;
    throw err;
  }
  return data;
}

let publicCache = null;
/** Notice banner, support phone and photo rules. Shared by every page. */
export function getPublicSettings(fresh = false) {
  if (!publicCache || fresh) publicCache = call('/settings/public').catch(() => ({}));
  return publicCache;
}

export const getMe = () => call('/user/me');
export const updateMe = (changes) => call('/user/me', { method: 'PUT', body: changes });
export const changePassword = (password) => call('/auth/change-password', { method: 'POST', body: { password } });
export const getPreferences = () => call('/user/me/preferences');
export const savePreferences = (changes) => call('/user/me/preferences', { method: 'PUT', body: changes });

export const getSystemSettings = () => call('/admin/settings');
export async function saveSystemSettings(changes) {
  const out = await call('/admin/settings', { method: 'PUT', body: { changes } });
  publicCache = null;
  return out;
}
export async function resetSystemSetting(key) {
  const out = await call(`/admin/settings/${encodeURIComponent(key)}`, { method: 'DELETE' });
  publicCache = null;
  return out;
}

/** How a setting's value reads to a person ("72 hours", "MK 15,000", "On"). */
export function showValue(item, value = item.value) {
  if (item.kind === 'bool') return value ? 'On' : 'Off';
  if (item.kind === 'text') return value ? `“${value}”` : 'Empty';
  if (item.key.endsWith('_mwk')) return `MK ${Number(value).toLocaleString()}`;
  if (item.key.endsWith('_percent')) return `${value}%`;
  if (item.key.endsWith('_hours')) return `${value} hours`;
  if (item.key.endsWith('_years')) return `${value} years`;
  return String(value);
}
