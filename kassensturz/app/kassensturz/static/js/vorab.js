// Kassensturz – Oberfläche, vorab: Vorabpauschale auf Fonds und ETFs, geschätzt.

import { $, api, dFull, fieldError, html, money, on, openSheet, raw, sheetHead, toast } from "./core.js";

const EXEMPT_LABEL = { 30: "Aktienfonds, 30 % steuerfrei", 15: "Mischfonds, 15 % steuerfrei", 0: "Sonstiger Fonds, nichts steuerfrei",
  60: "Immobilienfonds, 60 % steuerfrei", 80: "Auslandsimmobilien, 80 % steuerfrei" };
const pieces = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 6 });

function groupText(g) {
  if (g.booked_cents !== null) return `${money(g.booked_cents)} sind schon abgebucht`;
  const covered = g.has_order ? `${money(g.covered_cents)} deckt der Freistellungsauftrag` : "Kein Freistellungsauftrag eingetragen";
  return `Steuerpflichtig ${money(g.taxable_cents)}. ${covered}${g.tax_cents ? `. ${g.payer ? `Von ${g.payer}` : "Kein Konto dieser Bank gefunden"}` : ""}`;
}

export async function drawVorab(box) {
  let v;
  try { v = await api("vorabpauschale"); } catch { return; }
  show(box, v);
}

function show(box, v) {
  box.innerHTML = html`
    ${v.items.length ? html`
      <p>${v.tax_cents ? html`Für ${v.year} zieht die Bank ab ${dFull(v.due)} etwa <strong>${money(v.tax_cents)}</strong> Steuer auf deine Fonds ein.` : html`Für ${v.year} fällt voraussichtlich keine Steuer an.`}</p>
      <ul class="list">${v.groups.map((g) => html`<li class="row static"><span class="title">${g.bank}</span>
        <span class="sub">${groupText(g)}</span><span class="amount">${money(g.booked_cents ?? g.tax_cents)}</span></li>`)}</ul>
      <h3 class="sheet-sub">Fonds</h3>
      <ul class="list">${v.items.map((i, n) => html`<li><button class="row" data-vb="${n}">
        <span class="title">${i.name}</span><span class="sub">${i.error || `${i.account}, ${i.exempt_percent} % steuerfrei`}</span>
        <span class="amount">${i.vorab_cents === null ? "–" : money(i.vorab_cents)}</span></button></li>`)}</ul>
      <div class="field"><label for="vb-church">Kirchensteuer</label><select class="input" id="vb-church" style="width:auto">
        ${[[0, "Keine"], [8, "8 % (Bayern, Baden-Württemberg)"], [9, "9 % (übrige Länder)"]].map(([k, l]) => html`<option value="${k}" ${k === v.church ? raw("selected") : ""}>${l}</option>`)}</select></div>
      <div class="actions"><button class="btn small" id="vb-refresh">Kurse des Jahres abrufen</button></div>
      ${v.upper_limit ? html`<p class="small muted">Hast du ${v.year} Anteile dazugekauft, trag beim Fonds die Stückzahl vom Jahresanfang ein. Sonst zählt alles für das ganze Jahr, und die Schätzung ist zu hoch.</p>` : ""}`
      : html`<p class="small muted">Keine Fonds oder ETFs mit Positionen gefunden.</p>`}
    <p class="small muted">Gerechnet mit dem Basiszins ${(v.base_rate / 100).toLocaleString("de-DE", { minimumFractionDigits: 2 })} %${v.base_rate_known ? "" : " aus dem Vorjahr, der neue ist noch nicht bekannt"}. Das ist eine Schätzung, genau rechnet deine Bank. Der Betrag steht auch in der Prognose.</p>`.s;
  on(box, "[data-vb]", "click", (e, el) => positionSheet(v.items[Number(el.dataset.vb)], v, (next) => show(box, next)));
  if ($("#vb-church", box)) $("#vb-church", box).onchange = async (e) => {
    try { show(box, await api("vorabpauschale/church", { method: "PUT", body: { church: Number(e.target.value) } })); }
    catch (err) { toast(err.message, { error: true }); }
  };
  if ($("#vb-refresh", box)) $("#vb-refresh", box).onclick = async (e) => {
    e.target.disabled = true;
    try { show(box, await api("vorabpauschale/refresh", { method: "POST" })); toast("Kurse abgerufen"); }
    catch (err) { toast(err.message, { error: true }); e.target.disabled = false; }
  };
}

function positionSheet(item, v, done) {
  const sh = openSheet(html`${sheetHead(item.name)}
    <p class="small muted">${pieces.format(item.quantity)} Anteile, heute ${money(item.value_cents)}. ${item.basis === "trades" ? "Die Käufe kommen aus dem Transaktionsexport." : ""}</p>
    <div class="field"><label for="vb-kind">Art des Fonds</label><select class="input" id="vb-kind">
      ${v.exempt_choices.map((k) => html`<option value="${k}" ${k === item.exempt_percent ? raw("selected") : ""}>${EXEMPT_LABEL[k]}</option>`)}</select></div>
    ${item.basis === "trades" ? "" : html`<div class="field"><label for="vb-start">Anteile am 1. Januar ${v.year}</label>
      <input class="input" id="vb-start" inputmode="decimal" placeholder="alle" value="${item.start_quantity === null ? "" : pieces.format(item.start_quantity).replace(/\./g, "")}"></div>
      <p class="small muted">Leer heißt: alle Anteile waren schon da. Den Rest rechnet Kassensturz als gleichmäßig über das Jahr gekauft.</p>`}
    <div class="actions"><button class="btn primary" id="vb-save">Speichern</button></div>`.s);
  $("#vb-save", sh.el).onclick = async () => {
    const field = $("#vb-start", sh.el);
    const text = field ? field.value.trim().replace(/\./g, "").replace(",", ".") : "";
    const start = field ? (text === "" ? null : Number(text)) : item.start_quantity;
    if (start !== null && !(start >= 0)) return fieldError(field, "Bitte gib eine Stückzahl ein.");
    try {
      const next = await api("vorabpauschale/position", { method: "PUT", body: { key: item.key, exempt_percent: Number($("#vb-kind", sh.el).value), start_quantity: start } });
      sh.close(); done(next);
    } catch (e) { toast(e.message, { error: true }); }
  };
}
