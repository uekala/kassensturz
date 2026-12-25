// Kassensturz – Oberfläche, wunschliste: erst aufschreiben, ein paar Tage warten, dann entscheiden.

import { $, api, childCats, confirmButton, dFull, dShort, fieldError, html, money, on, openSheet, parseMoney, personName, raw, sheetHead, store, toast, topCats } from "./core.js";
import { rerender } from "./router.js";

const days = (n) => (n === 1 ? "1 Tag" : `${n} Tage`);
const waitOptions = (chosen) => [1, 3, 7, 14, 30].map((n) => html`<option value="${n}" ${n === chosen ? raw("selected") : ""}>${days(n)}</option>`);
const owner = (w) => (w.owner_person_id ? html` <span class="chip neutral">${personName(w.owner_person_id)}</span>` : "");

const waitText = (w) => (w.due ? "Bedenkzeit ist um, willst du es noch?" : `noch ${days(w.days_left)} Bedenkzeit`);

export function wishesHtml(data) {
  return html`<section class="section" id="sec-wuensche"><div class="section-head"><h2>Wunschliste</h2><button class="link-btn" id="wi-add">Wunsch aufschreiben</button></div>
    ${data.saved_count ? html`<p class="small"><strong>${money(data.saved_cents)}</strong> nicht ausgegeben, weil du dich gegen ${data.saved_count === 1 ? "einen Wunsch" : `${data.saved_count} Wünsche`} entschieden hast.</p>` : ""}
    ${data.open.length ? html`<ul class="list">${data.open.map((w) => html`<li><button class="row" data-wish="${w.id}">
        <span class="title">${w.name}${owner(w)}</span><span class="sub">${waitText(w)}</span><span class="amount">${money(w.cents)}</span></button></li>`)}</ul>`
      : html`<p class="small muted">Etwas gesehen, das du haben willst? Schreib es auf, statt es gleich zu kaufen. Nach ein paar Tagen fragt Kassensturz, ob du es noch willst.</p>`}
    ${data.closed.length ? html`<details class="small"><summary>Zuletzt entschieden</summary><ul class="list">${data.closed.map((w) => html`<li><button class="row" data-wish="${w.id}">
        <span class="title">${w.name}${owner(w)}</span><span class="sub">${w.status === "bought" ? "gekauft" : "nicht gekauft"} am ${dShort(w.decided_on)}</span><span class="amount">${money(w.cents)}</span></button></li>`)}</ul></details>` : ""}
  </section>`;
}

export function bindWishes(view, data) {
  $("#wi-add", view).onclick = () => wishNewSheet(data);
  on(view, "[data-wish]", "click", (_e, el) => wishSheet([...data.open, ...data.closed].find((w) => w.id === Number(el.dataset.wish))));
}

function wishNewSheet(data) {
  const sh = openSheet(html`${sheetHead("Wunsch aufschreiben")}
    <label class="field"><span>Was möchtest du kaufen?</span><input class="input" id="wi-name" maxlength="80" placeholder="z. B. Kopfhörer" autofocus></label>
    <div class="field-row">
      <label class="field"><span>Preis in Euro</span><input class="input" id="wi-amt" inputmode="decimal" placeholder="0,00"></label>
      <label class="field"><span>Bedenkzeit</span><select id="wi-days">${waitOptions(data.wait_days)}</select></label>
    </div>
    <label class="field"><span>Kategorie (optional)</span><select id="wi-cat"><option value="">Keine</option>${topCats().filter((c) => c.kind === "expense").map((c) => html`<option value="${c.id}">${c.name}</option>${childCats(c.id).map((ch) => html`<option value="${ch.id}">\u00a0\u00a0${ch.name}</option>`)}`)}</select></label>
    ${store.persons.length ? html`<label class="field"><span>Gehört</span><select id="wi-owner"><option value="">Allen gemeinsam</option>${store.persons.filter((p) => !p.is_child).map((p) => html`<option value="${p.id}">${p.name}</option>`)}</select></label>` : ""}
    <div class="actions"><button class="btn primary" id="wi-save">Aufschreiben</button><button class="btn" data-close>Abbrechen</button></div>`.s);
  $("#wi-save", sh.el).onclick = async () => {
    const cents = parseMoney($("#wi-amt", sh.el).value);
    if (!$("#wi-name", sh.el).value.trim()) { fieldError($("#wi-name", sh.el), "Bitte eintragen, was du kaufen möchtest"); return; }
    if (!cents || cents < 0) { fieldError($("#wi-amt", sh.el), "Bitte einen Betrag eintragen"); return; }
    const body = { name: $("#wi-name", sh.el).value, cents, days: Number($("#wi-days", sh.el).value), category_id: Number($("#wi-cat", sh.el).value) || null };
    if ($("#wi-owner", sh.el)) body.owner_person_id = Number($("#wi-owner", sh.el).value) || null;
    try { await api("wishes", { method: "POST", body }); sh.close(); toast("Aufgeschrieben. Kassensturz fragt nach der Bedenkzeit nach"); rerender(); }
    catch (e) { toast(e.message, { error: true }); }
  };
}

export function wishSheet(w) {
  const open = w.status === "open";
  const sh = openSheet(html`${sheetHead(w.name)}
    <div class="big-amount">${money(w.cents)}</div>
    <p>${open ? (w.due ? "Die Bedenkzeit ist um. Willst du es noch?" : `Bedenkzeit bis ${dFull(w.remind_on)}.`) : `${w.status === "bought" ? "Gekauft" : "Nicht gekauft"} am ${dFull(w.decided_on)}.`}
      ${w.budget ? (w.budget.left_cents > 0 ? `Im Budget ${w.budget.name} sind noch ${money(w.budget.left_cents)} übrig.` : `Das Budget ${w.budget.name} ist aufgebraucht.`) : ""}</p>
    <label class="field"><span>${open ? "Noch warten" : "Neue Bedenkzeit"}</span><select id="wi-wait">${waitOptions(7)}</select></label>
    <div class="actions">${open ? html`<button class="btn primary" data-wish-act="drop">Doch nicht</button><button class="btn" data-wish-act="bought">Gekauft</button><button class="btn" data-wish-act="wait">Noch warten</button>`
      : html`<button class="btn" data-wish-act="reopen">Zurück auf die Liste</button>`}<button class="btn danger" id="wi-del">Löschen</button></div>`.s);
  const text = { drop: `Gut. ${money(w.cents)} nicht ausgegeben`, bought: "Als gekauft vermerkt", wait: "Bedenkzeit verlängert", reopen: "Steht wieder auf der Liste" };
  on(sh.el, "[data-wish-act]", "click", async (_e, el) => {
    const action = el.dataset.wishAct;
    const body = action === "wait" || action === "reopen" ? { days: Number($("#wi-wait", sh.el).value) } : {};
    try { await api(`wishes/${w.id}/${action}`, { method: "POST", body }); sh.close(); toast(text[action]); rerender(); }
    catch (e) { toast(e.message, { error: true }); }
  });
  confirmButton($("#wi-del", sh.el), "Wirklich löschen?", async () => {
    await api(`wishes/${w.id}`, { method: "DELETE" }); sh.close(); toast("Wunsch gelöscht"); rerender();
  });
}
