// Light / dark mode. The choice is stored in localStorage ('light' or
// 'dark'); with nothing stored the app follows the device setting.
// src/app.html applies the stored choice before the first paint.
import { writable } from 'svelte/store';
import { browser } from '$app/environment';

const KEY = 'theme';

function systemTheme() {
  return browser && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function storedTheme() {
  try {
    const value = localStorage.getItem(KEY);
    return value === 'dark' || value === 'light' ? value : null;
  } catch {
    return null;
  }
}

/** The theme on screen right now: 'light' or 'dark'. */
export const theme = writable(browser ? storedTheme() ?? systemTheme() : 'light');

if (browser) {
  // Follow the device while the user hasn't chosen.
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (!storedTheme()) theme.set(systemTheme());
  });
}

/** @param {'light' | 'dark'} value */
export function setTheme(value) {
  if (!browser) return;
  try { localStorage.setItem(KEY, value); } catch { /* private mode */ }
  document.documentElement.dataset.theme = value;
  theme.set(value);
}

export function toggleTheme() {
  setTheme((storedTheme() ?? systemTheme()) === 'dark' ? 'light' : 'dark');
}
