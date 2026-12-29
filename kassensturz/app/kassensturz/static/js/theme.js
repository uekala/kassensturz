export const MODES = { system: "System", light: "Hell", dark: "Dunkel" };
export const ACCENTS = { green: "Grün", violet: "Violett" };

const KEY = "kassensturz.aussehen";

export function readPreference(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

export function writePreference(key, value) {
  try { localStorage.setItem(key, value); } catch { /* gilt bis zum Neuladen */ }
}

function initialTheme() {
  try { return JSON.parse(readPreference(KEY)) || {}; } catch { return {}; }
}

export const theme = { mode: "system", accent: "green" };

export function applyTheme({ mode, accent }, save = true) {
  theme.mode = Object.hasOwn(MODES, mode) ? mode : "system";
  theme.accent = Object.hasOwn(ACCENTS, accent) ? accent : "green";
  document.documentElement.dataset.theme = theme.mode;
  document.documentElement.dataset.accent = theme.accent;
  if (save) writePreference(KEY, JSON.stringify(theme));
}

applyTheme(initialTheme(), false);
