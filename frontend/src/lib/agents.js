// src/lib/agents.js
// Helpers acting for an owner on one plot, and companies (FR-10).
import { browser } from '$app/environment';
import { BACKEND_URL } from '$lib/marketplace.js';

const API = `${BACKEND_URL}/api`;

async function call(path, { method = 'GET', body, form } = {}) {
  const token = browser ? localStorage.getItem('token') : null;
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${API}${path}`, {
    method,
    headers,
    body: form ?? (body !== undefined ? JSON.stringify(body) : undefined)
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || data.message || 'Something went wrong');
    err.status = res.status;
    throw err;
  }
  return data;
}

// Helpers
export const grantOptions = () => call('/grants/options');
export const myGrants = () => call('/grants');
export const inviteHelper = (body) => call('/grants', { method: 'POST', body });
export const previewInvite = (code) => call(`/grants/code/${encodeURIComponent(code.trim().toUpperCase())}`);
export const acceptInvite = (code) => call(`/grants/code/${encodeURIComponent(code.trim().toUpperCase())}/accept`, { method: 'POST' });
export const endGrant = (id) => call(`/grants/${id}/end`, { method: 'POST' });
export const plotHistory = (plotId) => call(`/plots/${plotId}/history`);
export const myWork = () => call('/me/work');

// Companies
export const ORG_KINDS = [
  { value: 'agency', label: 'Estate agency' },
  { value: 'developer', label: 'Property developer' },
  { value: 'landlord', label: 'Landlord or property manager' },
  { value: 'other', label: 'Other business' }
];
export const ORG_ROLES = [
  { value: 'agent', label: 'Listing agent', help: 'Lists plots under the company and manages their own listings' },
  { value: 'manager', label: 'Manager', help: 'Manages every company listing and adds listing agents' },
  { value: 'owner', label: 'Owner', help: 'Everything, including changing roles' }
];
export const myOrgs = () => call('/orgs/mine');
export const getOrg = (id) => call(`/orgs/${id}`);
export const createOrg = (fields, file) => {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) if (v !== undefined && v !== null) form.append(k, v);
  form.append('document', file);
  return call('/orgs', { method: 'POST', form });
};
export const updateOrg = (id, body) => call(`/orgs/${id}`, { method: 'PUT', body });
export const resendOrgDocument = (id, file) => {
  const form = new FormData();
  form.append('document', file);
  return call(`/orgs/${id}/document`, { method: 'POST', form });
};
export const addMember = (id, phone, member_role) => call(`/orgs/${id}/members`, { method: 'POST', body: { phone, member_role } });
export const changeMember = (id, userId, member_role) => call(`/orgs/${id}/members/${userId}`, { method: 'PUT', body: { member_role } });
export const removeMember = (id, userId) => call(`/orgs/${id}/members/${userId}`, { method: 'DELETE' });

// Admin
export const adminOrgs = (status = 'pending') => call(`/admin/orgs?status=${status}`);
export const decideOrg = (id, action, note = '') => call(`/admin/orgs/${id}`, { method: 'POST', body: { action, note } });
export async function openOrgDocument(id) {
  const token = localStorage.getItem('token');
  const res = await fetch(`${API}/admin/orgs/${id}/document`, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) throw new Error('Could not open the document');
  const url = URL.createObjectURL(await res.blob());
  window.open(url, '_blank', 'noopener');
}
