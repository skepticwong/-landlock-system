// src/lib/workspace.js
// Who you are working as: yourself (null) or one of your companies.
// Like switching to a Page on Facebook: same login, the app shows the
// company's listings, enquiries, offers and team until you switch back.
import { writable } from 'svelte/store';

const KEY = 'workspace';

function read() {
  try {
    const raw = typeof localStorage !== 'undefined' ? localStorage.getItem(KEY) : null;
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export const workspace = writable(read());

/** org: { id, name, member_role } or null for yourself */
export function switchTo(org) {
  const value = org ? { id: org.id, name: org.name, member_role: org.member_role || org.my_role || 'agent' } : null;
  try {
    if (value) localStorage.setItem(KEY, JSON.stringify(value));
    else localStorage.removeItem(KEY);
  } catch {
    /* private window: the switch still works until reload */
  }
  workspace.set(value);
}

/** Forget a company you no longer belong to (or that was removed). */
export function checkWorkspace(orgs) {
  const current = read();
  if (current && !orgs.some((o) => o.id === current.id)) switchTo(null);
}
