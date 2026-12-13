// Kassensturz – Oberfläche, schutz: PIN-Sperre mit Auto-Sperre und Privatmodus (Beträge verbergen).

import { $, HIDDEN, api, fieldError, guard, html, privacy, raw, setPrivacy, sheetStack, toast } from "./core.js";
import { rerender } from "./router.js";

const LOCK_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>';
const EYE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
const EYE_OFF = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 3l18 18M10.6 5.1A10.6 10.6 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4M6.6 6.6A17.6 17.6 0 0 0 2 12s3.6 7 10 7a9.7 9.7 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';

export const lockState = { enabled: false, unlocked: true, idle_minutes: 5, idle_choices: [5], reset_active: false };
let lastActivity = Date.now();
let idleTimer = null;

/* ------------------------------------------------------------------ Privatmodus */
// Beträge, die der Server schon als Text schickt („23,40 € mehr als sonst“), verbirgt diese Suche.
const AMOUNT = /(?:[−+-]\s?)?\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?\s?€/g;
function maskText(node) {
  const text = node.nodeValue;
  if (text && text.includes("€")) {
    const masked = text.replace(AMOUNT, HIDDEN);
    if (masked !== text) node.nodeValue = masked;
  }
}
export function maskTree(root) {
  if (!privacy.on || !root) return;
  if (root.nodeType === Node.TEXT_NODE) { maskText(root); return; }
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) maskText(walk.currentNode);
  if (root.querySelectorAll) {
    root.querySelectorAll("[title], [aria-label]").forEach((el) => {
      for (const name of ["title", "aria-label"]) {
        const value = el.getAttribute(name);
        if (value && value.includes("€")) el.setAttribute(name, value.replace(AMOUNT, HIDDEN));
      }
    });
  }
}
const observer = new MutationObserver((records) => {
  if (!privacy.on) return;
  for (const r of records) {
    if (r.type === "characterData") maskText(r.target);
    else r.addedNodes.forEach((n) => maskTree(n));
  }
});

function drawPrivacyButton() {
  const btn = $("#privacy-btn");
  if (!btn) return;
  btn.innerHTML = privacy.on ? EYE_OFF : EYE;
  btn.setAttribute("aria-pressed", privacy.on ? "true" : "false");
  btn.setAttribute("aria-label", privacy.on ? "Beträge zeigen" : "Beträge verbergen");
  btn.title = privacy.on ? "Beträge zeigen" : "Beträge verbergen (Privatmodus)";
}
export function togglePrivacy(on = !privacy.on) {
  setPrivacy(on);
  drawPrivacyButton();
  const box = $("#privacy-check");
  if (box) box.checked = privacy.on;
  toast(privacy.on ? "Privatmodus an: Beträge sind verborgen" : "Beträge werden wieder gezeigt");
  rerender();
}

/* ------------------------------------------------------------------ Sperre */
function drawLockButton() {
  const btn = $("#lock-btn");
  if (btn) btn.hidden = !lockState.enabled;
}

function showLockScreen() {
  if ($("#lock-screen")) return;
  // Keine Daten im Hintergrund stehen lassen: Seite leeren, offene Fenster schließen.
  [...sheetStack].forEach((s) => s.close());
  $("#view").innerHTML = "";
  document.documentElement.classList.add("locked");
  const el = document.createElement("div");
  el.id = "lock-screen";
  el.setAttribute("role", "dialog");
  el.setAttribute("aria-modal", "true");
  el.setAttribute("aria-labelledby", "lock-title");
  el.innerHTML = html`<form class="lock-card" id="lock-form" autocomplete="off">
      <span class="lock-icon">${raw(LOCK_ICON)}</span>
      <h1 id="lock-title">Kassensturz ist gesperrt</h1>
      <p class="muted small">Gib deine PIN ein.</p>
      <input class="input lock-pin" id="lock-pin" type="password" inputmode="numeric" pattern="[0-9]*" maxlength="12"
        autocomplete="off" aria-label="PIN" required>
      <p class="small lock-error" id="lock-error" role="alert"></p>
      <button class="btn primary" type="submit">Entsperren</button>
    </form>`.s;
  document.body.appendChild(el);
  const input = $("#lock-pin");
  setTimeout(() => input.focus(), 30);
  $("#lock-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("#lock-form button");
    btn.disabled = true;
    try {
      const r = await api("lock/unlock", { method: "POST", body: { pin: input.value } });
      guard.token = r.token || "";
      Object.assign(lockState, r);
      el.remove();
      document.documentElement.classList.remove("locked");
      lastActivity = Date.now();
      rerender();
    } catch (err) {
      $("#lock-error").textContent = err.message;
      input.value = "";
      input.focus();
    } finally {
      btn.disabled = false;
    }
  });
}

export async function lockNow() {
  try { await api("lock/lock", { method: "POST" }); } catch { /* gesperrt wird trotzdem */ }
  guard.token = "";
  lockState.unlocked = false;
  showLockScreen();
}

function startIdleTimer() {
  clearInterval(idleTimer);
  idleTimer = null;
  if (!lockState.enabled) return;
  idleTimer = setInterval(() => {
    if ($("#lock-screen")) return;
    if (Date.now() - lastActivity >= lockState.idle_minutes * 60000) lockNow();
  }, 10000);
}

export async function refreshLock() {
  try { Object.assign(lockState, await api("lock")); } catch { /* ohne Antwort bleibt der alte Stand */ }
  drawLockButton();
  startIdleTimer();
  return lockState;
}

/* ------------------------------------------------------------------ Einstellungen */
export function drawLockSettings(box) {
  const s = lockState;
  const choices = s.idle_choices.map((m) => html`<option value="${m}" ${m === s.idle_minutes ? raw("selected") : ""}>${m === 60 ? "1 Stunde" : m === 1 ? "1 Minute" : `${m} Minuten`}</option>`);
  box.innerHTML = html`
    <label class="check"><input type="checkbox" id="privacy-check" ${privacy.on ? raw("checked") : ""}><span>Privatmodus: Beträge verbergen
      <span class="muted small">Zum Vorführen: Alle Beträge erscheinen als „${HIDDEN}“. Gilt nur in diesem Browser; das Auge oben schaltet ebenfalls um.</span></span></label>
    ${s.reset_active ? html`<div class="alert warning" style="margin:10px 0"><div><strong>Die Option „PIN zurücksetzen“ ist eingeschaltet</strong>
      <p class="small">Bitte die Option „PIN zurücksetzen“ (web_pin_reset) ausschalten und Kassensturz neu starten, dann lässt sich wieder eine PIN einrichten.</p></div></div>` : ""}
    ${s.enabled ? html`
      <p class="small" style="margin-top:14px">Die PIN-Sperre ist an. Ohne Bedienung sperrt Kassensturz nach der gewählten Zeit von selbst.</p>
      <label class="field"><span>Automatisch sperren nach</span><select class="input" id="lock-idle">${choices}</select></label>
      <label class="field"><span>Bisherige PIN</span><input class="input" id="lock-current" type="password" inputmode="numeric" maxlength="12" autocomplete="off"></label>
      <label class="field"><span>Neue PIN (4 bis 12 Ziffern)</span><input class="input" id="lock-new" type="password" inputmode="numeric" maxlength="12" autocomplete="new-password"></label>
      <div class="actions"><button class="btn" id="lock-change">PIN ändern</button><button class="btn danger" id="lock-remove">PIN entfernen</button><button class="btn" id="lock-now">Jetzt sperren</button></div>`
    : html`
      <p class="small" style="margin-top:14px">Mit einer PIN zeigt Kassensturz erst nach der Eingabe Daten, auch wenn der Browser angemeldet bleibt. Die PIN wird nur verschlüsselt (als Hash) gespeichert.</p>
      <label class="field"><span>PIN (4 bis 12 Ziffern)</span><input class="input" id="lock-new" type="password" inputmode="numeric" maxlength="12" autocomplete="new-password"></label>
      <label class="field"><span>PIN wiederholen</span><input class="input" id="lock-repeat" type="password" inputmode="numeric" maxlength="12" autocomplete="new-password"></label>
      <div class="actions"><button class="btn primary" id="lock-set" ${s.reset_active ? raw("disabled") : ""}>PIN einrichten</button></div>`}`.s;
  $("#privacy-check", box).onchange = (e) => togglePrivacy(e.target.checked);
  const send = async (body, text) => {
    const r = await api("lock", { method: "PUT", body });
    if (r.token !== undefined) guard.token = r.token || "";
    Object.assign(lockState, r);
    drawLockButton();
    startIdleTimer();
    drawLockSettings(box);
    toast(text);
  };
  const valid = (el) => {
    if (/^\d{4,12}$/.test(el.value)) return true;
    fieldError(el, "Die PIN besteht aus 4 bis 12 Ziffern.");
    return false;
  };
  if ($("#lock-set", box)) $("#lock-set", box).onclick = async () => {
    const pin = $("#lock-new", box), again = $("#lock-repeat", box);
    if (!valid(pin)) return;
    if (pin.value !== again.value) { fieldError(again, "Die beiden PINs sind nicht gleich."); return; }
    try { await send({ pin: pin.value }, "PIN eingerichtet. Kassensturz sperrt jetzt bei Nichtbenutzung"); }
    catch (err) { toast(err.message, { error: true }); }
  };
  if ($("#lock-idle", box)) $("#lock-idle", box).onchange = async (e) => {
    try { await send({ idle_minutes: Number(e.target.value) }, "Gespeichert"); } catch (err) { toast(err.message, { error: true }); }
  };
  if ($("#lock-change", box)) $("#lock-change", box).onclick = async () => {
    const current = $("#lock-current", box), pin = $("#lock-new", box);
    if (!current.value) { fieldError(current, "Bitte die bisherige PIN eingeben."); return; }
    if (!valid(pin)) return;
    try { await send({ pin: pin.value, current_pin: current.value }, "PIN geändert"); }
    catch (err) { fieldError(current, err.message); }
  };
  if ($("#lock-remove", box)) $("#lock-remove", box).onclick = async () => {
    const current = $("#lock-current", box);
    if (!current.value) { fieldError(current, "Zum Entfernen bitte die bisherige PIN eingeben."); return; }
    try { await send({ pin: null, current_pin: current.value }, "PIN entfernt"); }
    catch (err) { fieldError(current, err.message); }
  };
  if ($("#lock-now", box)) $("#lock-now", box).onclick = () => lockNow();
}

/* ------------------------------------------------------------------ Start */
export function initSchutz() {
  setPrivacy(privacy.on);
  guard.onLocked = () => { lockState.unlocked = false; showLockScreen(); };
  observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  const priv = $("#privacy-btn");
  if (priv) priv.onclick = () => togglePrivacy();
  const lock = $("#lock-btn");
  if (lock) { lock.innerHTML = LOCK_ICON; lock.onclick = () => lockNow(); }
  drawPrivacyButton();
  for (const ev of ["pointerdown", "keydown", "wheel", "touchstart", "scroll"]) {
    window.addEventListener(ev, () => { lastActivity = Date.now(); }, { passive: true, capture: true });
  }
  // Nach dem Zurückkehren in den Tab gleich prüfen, nicht erst beim nächsten Takt.
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && lockState.enabled && !$("#lock-screen")
        && Date.now() - lastActivity >= lockState.idle_minutes * 60000) lockNow();
  });
  return refreshLock();
}
