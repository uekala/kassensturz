// Kassensturz – Oberfläche, paypal: Käufe mit „Später bezahlen“, ihre Raten und was offen ist.

import { $, api, confirmButton, dFull, fieldError, html, money, on, openSheet, parseMoney, sheetHead, toInput, toast, todayIso } from "./core.js";
import { rerender } from "./router.js";

const rates = (n) => `${n} ${n === 1 ? "Rate" : "Raten"}`;

function facts(i) {
  if (i.status === "unclear") return `Gekauft am ${dFull(i.bought_on)}. Keine passende Zahlung gefunden`;
  if (i.status === "done") {
    if (i.refunded_cents >= i.amount_cents) return `Gekauft am ${dFull(i.bought_on)}, zurückgegeben`;
    return `Gekauft am ${dFull(i.bought_on)}, ${i.paid_count ? `${money(i.paid_cents)} bezahlt` : "erledigt"}`;
  }
  const due = i.due[0];
  const when = `${due.date < todayIso() ? "fällig seit" : "nächste Abbuchung"} ${dFull(due.date)}`;
  return i.months ? `Noch ${rates(i.open_count)}, ${when}: ${money(due.cents)}` : `Ganzer Betrag, ${when}`;
}

export async function drawPaypal(box) {
  let p;
  try { p = await api("paypal-credit"); } catch { return; }
  const row = (i) => html`<li><button class="row" data-pp="${i.id}">
    <span class="title">${i.payee}</span><span class="sub">${facts(i)}</span>
    <span class="amount">${money(i.status === "done" ? i.amount_cents : i.open_cents)}</span></button></li>`;
  const total = p.open.length + p.loose.length + p.unclear.length + p.done.length;
  box.innerHTML = html`<section class="section">
    <div class="section-head"><h2>PayPal später bezahlen</h2><button class="link-btn" id="pp-new">Kauf eintragen</button></div>
    ${total ? html`
      <p class="small muted">${p.open_count ? `Noch ${money(p.open_cents)} offen aus ${p.open_count === 1 ? "einem Kauf" : `${p.open_count} Käufen`}.` : "Aus bekannten Käufen ist nichts offen."}
        ${p.next ? `Nächste Abbuchung am ${dFull(p.next.date)}: ${money(p.next.cents)}.` : ""} Offene Beträge zählen in der Prognose.</p>
      ${p.open.length ? html`<ul class="list">${p.open.map(row)}</ul>` : ""}
      ${p.loose.length ? html`<h3 class="sheet-sub">Raten ohne bekannten Kauf</h3>
        <p class="small muted">Wie viele Raten noch kommen, ist nicht bekannt.</p>
        <ul class="list">${p.loose.map((s) => html`<li class="row static"><span class="title">Monatsrate seit ${dFull(s.since)}</span>
          <span class="sub">${s.count} gezahlt, nächste etwa am ${dFull(s.next_on)}</span>
          <span class="amount">${money(s.rate_cents)}</span></li>`)}</ul>` : ""}
      ${p.unclear.length ? html`<h3 class="sheet-sub">Unklar</h3>
        <p class="small muted">Diese Käufe zählen nicht in der Prognose. Trag den Ratenplan ein oder hake sie ab.</p>
        <ul class="list">${p.unclear.map(row)}</ul>` : ""}
      ${p.done.length ? html`<details class="account-breakdown"><summary>Erledigt (${p.done.length})</summary><ul class="list">${p.done.map(row)}</ul></details>` : ""}` : ""}
    <p class="small muted">${p.last_report ? `Letzter Kauf aus einem Bericht: ${dFull(p.last_report)}. ` : ""}Neue Käufe nennt nur der Aktivitätsbericht von PayPal (CSV). Importier ihn ab und zu in dein PayPal-Konto, oder trag den Kauf hier ein. Die Zahlungen erkennt Kassensturz selbst.</p></section>`.s;
  const items = [...p.open, ...p.unclear, ...p.done];
  on(box, "[data-pp]", "click", (e, el) => creditSheet(items.find((i) => i.id === Number(el.dataset.pp))));
  $("#pp-new", box).onclick = () => newSheet(p.accounts);
}

const planFields = (i) => html`
  <div class="field-row">
    <label class="field"><span>Monatsrate</span><input class="input" id="pp-rate" inputmode="decimal" value="${i && i.rate_cents ? toInput(i.rate_cents) : ""}" placeholder="0,00"></label>
    <label class="field"><span>Anzahl der Raten insgesamt</span><input class="input" id="pp-months" inputmode="numeric" value="${i && i.months ? i.months : ""}" placeholder="z. B. 12"></label>
  </div>`;

/** Rate und Anzahl aus dem Fenster; null bei leeren Feldern, undefined bei einem Fehler (schon gemeldet). */
function readPlan(sh) {
  const rate = $("#pp-rate", sh.el), months = $("#pp-months", sh.el);
  if (!rate.value.trim() && !months.value.trim()) return { rate_cents: null, months: null };
  const cents = parseMoney(rate.value), count = Number(months.value);
  if (!cents || cents < 0) { fieldError(rate, "Bitte gib die Monatsrate ein."); return undefined; }
  if (!Number.isInteger(count) || count < 1 || count > 60) { fieldError(months, "Bitte gib eine Anzahl von 1 bis 60 ein."); return undefined; }
  return { rate_cents: cents, months: count };
}

function creditSheet(i) {
  const closable = i.status !== "done";
  const reopenable = i.status === "done" && i.closed;
  const sh = openSheet(html`${sheetHead(i.payee)}
    <dl class="facts">
      <dt>Gekauft</dt><dd>${dFull(i.bought_on)}, ${money(i.amount_cents)}</dd>
      ${i.refunded_cents ? html`<dt>Zurückgegeben</dt><dd>${money(i.refunded_cents)}</dd>` : ""}
      <dt>Bezahlt</dt><dd>${money(i.paid_cents)}${i.months ? ` in ${i.paid_count} von ${rates(i.months)}` : ""}</dd>
      ${closable ? html`<dt>Offen</dt><dd>${money(i.open_cents)}</dd>` : ""}
    </dl>
    ${i.status === "open" && i.due.length ? html`<h3 class="sheet-sub">Kommende Abbuchungen</h3>
      <ul class="list">${i.due.map((d) => html`<li class="row static"><span class="title">${dFull(d.date)}</span><span class="amount">${money(d.cents)}</span></li>`)}</ul>` : ""}
    ${closable ? html`<p class="small muted">${i.planned ? "Den Ratenplan hast du eingetragen." : i.months ? "Den Ratenplan hat Kassensturz aus den Zahlungen erkannt." : "Ohne Ratenplan rechnet Kassensturz mit dem ganzen Betrag 30 Tage nach dem Kauf."}</p>
      ${planFields(i)}
      <div class="actions"><button class="btn primary" id="pp-save">Ratenplan speichern</button><button class="btn" id="pp-close">Ist bezahlt</button>
        ${i.manual ? html`<button class="btn danger" id="pp-del">Löschen</button>` : ""}</div>` : ""}
    ${reopenable ? html`<div class="actions"><button class="btn" id="pp-open">Wieder öffnen</button></div>` : ""}`.s);
  const send = async (method, body) => {
    try { await api(`paypal-credit/${i.id}`, { method, body }); } catch (e) { toast(e.message, { error: true }); return; }
    sh.close(); rerender();
  };
  if ($("#pp-save", sh.el)) $("#pp-save", sh.el).onclick = () => { const plan = readPlan(sh); if (plan) send("PATCH", plan); };
  if ($("#pp-close", sh.el)) $("#pp-close", sh.el).onclick = () => send("PATCH", { closed: true });
  if ($("#pp-open", sh.el)) $("#pp-open", sh.el).onclick = () => send("PATCH", { closed: false });
  if ($("#pp-del", sh.el)) confirmButton($("#pp-del", sh.el), "Wirklich löschen?", () => send("DELETE"));
}

function newSheet(accounts) {
  const sh = openSheet(html`${sheetHead("PayPal-Kauf eintragen")}
    <p class="small muted">Für einen Kauf, der in keinem importierten Bericht steht. Kommt der Bericht später dazu, ersetzt er diesen Eintrag.</p>
    ${accounts.length > 1 ? html`<label class="field"><span>PayPal-Konto</span><select class="input" id="pp-acc">${accounts.map((a) => html`<option value="${a.id}">${a.name}</option>`)}</select></label>` : ""}
    <label class="field"><span>Gekauft bei</span><input class="input" id="pp-payee" maxlength="80"></label>
    <div class="field-row">
      <label class="field"><span>Betrag</span><input class="input" id="pp-amount" inputmode="decimal" placeholder="0,00"></label>
      <label class="field"><span>Gekauft am</span><input class="input" id="pp-date" type="date" max="${todayIso()}" value="${todayIso()}"></label>
    </div>
    ${planFields(null)}
    <p class="small muted">Ohne Raten gilt der ganze Betrag als 30 Tage nach dem Kauf fällig.</p>
    <div class="actions"><button class="btn primary" id="pp-save">Speichern</button></div>`.s);
  $("#pp-save", sh.el).onclick = async () => {
    const payee = $("#pp-payee", sh.el), amount = $("#pp-amount", sh.el), day = $("#pp-date", sh.el);
    const cents = parseMoney(amount.value);
    if (!payee.value.trim()) return fieldError(payee, "Bitte gib an, wo du gekauft hast.");
    if (!cents || cents < 0) return fieldError(amount, "Bitte gib einen Betrag ein.");
    if (!day.value) return fieldError(day, "Bitte gib das Kaufdatum ein.");
    const plan = readPlan(sh);
    if (!plan) return;
    const account = $("#pp-acc", sh.el) ? Number($("#pp-acc", sh.el).value) : accounts[0].id;
    try {
      await api("paypal-credit", { method: "POST", body: { account_id: account, payee: payee.value.trim(), bought_on: day.value, amount_cents: cents, ...plan } });
      sh.close(); rerender();
    } catch (e) { toast(e.message, { error: true }); }
  };
}
