// Kassensturz – Oberfläche, steuer: Sammlung für die Steuererklärung, Vorschläge, Freistellungsaufträge.

import { $, $$, api, confirmButton, dFull, fieldError, html, money, on, openSheet, parseMoney, raw, sheetHead, toInput, toast } from "./core.js";

const entries = (n) => `${n} ${n === 1 ? "Buchung" : "Buchungen"}`;

/* ------------------------------------------------------------------ Steuer */
export async function drawTax(box, year) {
  let t, s;
  try {
    t = await api("tax" + (year ? `?year=${year}` : ""));
    s = await api(`tax/suggestions?year=${t.year}`);
  } catch { return; }
  const years = [...new Set([t.year, ...t.years, ...s.years])].sort((a, b) => b - a);
  box.innerHTML = html`
    <div class="actions" style="margin-top:0">
      <select class="input" id="tax-year" aria-label="Jahr" style="width:auto">${years.map((y) => html`<option value="${y}" ${y === t.year ? raw("selected") : ""}>${y}</option>`)}</select>
      ${t.count ? html`<a class="btn small" href="api/tax.csv?year=${t.year}" download>Als CSV</a>` : ""}
      ${s.count ? html`<button class="btn small primary" id="tax-suggest">${s.count === 1 ? "1 Vorschlag" : `${s.count} Vorschläge`} ansehen</button>` : ""}
    </div>
    ${t.count ? html`
      <ul class="list">${t.groups.map((g) => html`<li class="row" data-tax-kind="${g.kind}" tabindex="0" role="button">
        <span class="title">${g.label}</span>
        <span class="sub">${entries(g.count)}${g.missing_receipts ? `, ${g.missing_receipts} ohne Beleg` : ""}</span>
        <span class="amount">${money(g.total_cents)}</span></li>`)}</ul>
      <p class="small muted">Zusammen ${money(t.total_cents)} in ${t.year}. Die Liste ist eine Sammlung für die Steuererklärung, keine Steuerberatung.</p>`
      : html`<p class="small muted">Für ${t.year} ist noch nichts markiert. Öffne eine Buchung und wähle unter „Für die Steuererklärung“ eine Art, zum Beispiel Handwerkerleistung oder Spende${s.count ? ", oder sieh dir die Vorschläge an" : ""}.</p>`}`.s;
  $("#tax-year", box).onchange = (e) => drawTax(box, e.target.value);
  if ($("#tax-suggest", box)) $("#tax-suggest", box).onclick = () => suggestionSheet(s, t.kinds, () => drawTax(box, t.year));
  $$("[data-tax-kind]", box).forEach((row) => {
    const open = () => {
      const g = t.groups.find((x) => x.kind === row.dataset.taxKind);
      openSheet(html`${sheetHead(`${g.label} ${t.year}`)}
        <ul class="list">${g.items.map((i) => html`<li class="row static">
          <span class="title">${i.counterparty || i.purpose || "Buchung"}</span>
          <span class="sub">${dFull(i.booking_date)}, ${i.receipt_count ? (i.receipt_count === 1 ? "1 Beleg" : `${i.receipt_count} Belege`) : "ohne Beleg"}</span>
          <span class="amount">${money(-i.amount_cents)}</span></li>`)}</ul>
        <p class="small muted">Summe ${money(g.total_cents)}. Belege hängst du in der Buchung an, unter Umsätze.</p>`.s);
    };
    row.onclick = open;
    row.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } };
  });
}

/** Vorschläge ankreuzen, die Art anpassen und zusammen übernehmen. Anfangs ist nichts angekreuzt. */
function suggestionSheet(s, kinds, done) {
  let items = s.items.map((i) => ({ ...i, on: false }));
  const sh = openSheet("", { onClose: done });
  const draw = () => {
    const picked = items.filter((i) => i.on);
    const count = picked.reduce((n, i) => n + i.count, 0);
    sh.set(html`${sheetHead(`Vorschläge für ${s.year}`)}
      <p class="small muted">Diese Ausgaben könnten für die Steuererklärung zählen. Ob sie es tun, entscheidest du. Bei Handwerkern zählt nur der Lohnanteil auf der Rechnung.</p>
      ${items.length ? html`<ul class="list">${items.map((i, n) => html`<li><div class="row static" style="border-bottom:0">
        <span class="title"><label><input type="checkbox" data-sg="${n}" ${i.on ? raw("checked") : ""}> ${i.payee}</label></span>
        <span class="sub">${entries(i.count)}, zuletzt ${dFull(i.last_date)}. ${i.reason}.</span>
        <span class="amount">${money(i.total_cents)}</span></div>
        <div class="actions" style="margin:0 0 12px"><select class="input" style="width:auto" data-sg-kind="${n}" aria-label="Steuerart für ${i.payee}">${kinds.map((k) => html`<option value="${k.key}" ${k.key === i.kind ? raw("selected") : ""}>${k.label}</option>`)}</select>
          <button class="btn small" data-sg-no="${n}">Nicht mehr vorschlagen</button></div></li>`)}</ul>
        <div class="actions"><button class="btn primary" id="sg-save" ${count ? "" : raw("disabled")}>${count ? `${entries(count)} übernehmen` : "Übernehmen"}</button>
          <button class="btn" id="sg-all">${items.every((i) => i.on) ? "Keine" : "Alle"} auswählen</button></div>`
        : html`<p class="muted">Keine weiteren Vorschläge.</p>`}`.s);
    on(sh.el, "[data-sg]", "change", (e, el) => { items[Number(el.dataset.sg)].on = el.checked; draw(); });
    on(sh.el, "[data-sg-kind]", "change", (e, el) => { items[Number(el.dataset.sgKind)].kind = el.value; });
    on(sh.el, "[data-sg-no]", "click", async (e, el) => {
      const item = items[Number(el.dataset.sgNo)];
      try { await api("tax/suggestions/dismiss", { method: "POST", body: { payee: item.payee, dismissed: true } }); }
      catch (err) { toast(err.message, { error: true }); return; }
      items = items.filter((i) => i.payee !== item.payee);
      draw();
    });
    if (!items.length) return;
    $("#sg-all", sh.el).onclick = () => { const all = !items.every((i) => i.on); items.forEach((i) => { i.on = all; }); draw(); };
    $("#sg-save", sh.el).onclick = async (e) => {
      e.target.disabled = true;
      let updated = 0;
      try {
        for (const kind of new Set(picked.map((i) => i.kind))) {
          const ids = picked.filter((i) => i.kind === kind).flatMap((i) => i.ids);
          for (let at = 0; at < ids.length; at += 500) {
            updated += (await api("tax/suggestions/accept", { method: "POST", body: { ids: ids.slice(at, at + 500), kind } })).updated;
          }
        }
      } catch (err) { toast(err.message, { error: true }); e.target.disabled = false; return; }
      toast(`${entries(updated)} übernommen`);
      sh.close();
    };
  };
  draw();
}

/* ------------------------------------------------------------------ Freistellungsaufträge */
export async function drawExemption(box, year) {
  let x;
  try { x = await api("exemption" + (year ? `?year=${year}` : "")); } catch { return; }
  const redraw = () => drawExemption(box, x.year);
  box.innerHTML = html`
    <div class="actions" style="margin-top:0">
      <select class="input" id="ex-year" aria-label="Jahr" style="width:auto">${x.years.map((y) => html`<option value="${y}" ${y === x.year ? raw("selected") : ""}>${y}</option>`)}</select>
      <button class="btn small" id="ex-new">Auftrag eintragen</button>
    </div>
    <p>${money(x.assigned_cents)} von ${money(x.limit_cents)} verteilt${x.free_cents > 0 ? `, ${money(x.free_cents)} noch frei` : ""}.
      Gebuchte Zinsen und Dividenden ${x.year}: ${money(x.income_cents)}.</p>
    ${x.free_cents < 0 ? html`<p class="small" style="color:var(--crit)">Das sind ${money(-x.free_cents)} mehr als der Sparer-Pauschbetrag. Verringere einen Auftrag bei deiner Bank.</p>` : ""}
    <ul class="list">${x.orders.map((o) => html`<li><button class="row" data-ex="${o.id}">
      <span class="title">${o.bank}</span>
      <span class="sub">${money(o.used_cents)} von ${money(o.cents)} verbraucht${o.over_cents ? `, ${money(o.over_cents)} darüber` : ""}${o.accounts.length ? `. ${o.accounts.join(", ")}` : ". Kein Konto verknüpft"}</span>
      <span class="amount">${money(o.cents)}</span></button></li>`)}
    ${x.uncovered.map((u) => html`<li class="row static"><span class="title">${u.name}</span>
      <span class="sub">Kein Auftrag eingetragen</span><span class="amount">${money(u.income_cents)}</span></li>`)}</ul>
    <label class="small"><input type="checkbox" id="ex-joint" ${x.joint ? raw("checked") : ""}> Zusammen veranlagt (2.000 € statt 1.000 €)</label>
    <p class="small muted">Gezählt wird, was auf deinen Konten gebucht ist. Kursgewinne und die Vorabpauschale fehlen, und wo die Bank schon Steuer abgezogen hat, steht nur der Rest. Genau ist die Angabe deiner Bank.</p>`.s;
  $("#ex-year", box).onchange = (e) => drawExemption(box, e.target.value);
  $("#ex-new", box).onclick = () => orderSheet(null, x, redraw);
  on(box, "[data-ex]", "click", (e, el) => orderSheet(x.orders.find((o) => o.id === el.dataset.ex), x, redraw));
  $("#ex-joint", box).onchange = async (e) => {
    try { await api("exemption/joint", { method: "PUT", body: { joint: e.target.checked } }); } catch (err) { toast(err.message, { error: true }); }
    redraw();
  };
}

function orderSheet(order, x, done) {
  const taken = new Set(x.orders.filter((o) => o !== order).flatMap((o) => o.account_ids));
  const open = x.accounts.filter((a) => !taken.has(a.id));
  const sh = openSheet(html`${sheetHead(order ? "Freistellungsauftrag ändern" : "Freistellungsauftrag eintragen")}
    <p class="small muted">Trag ein, was du bei der Bank erteilt hast. Kassensturz schickt nichts an die Bank.</p>
    <div class="field"><label for="ex-bank">Bank</label><input class="input" id="ex-bank" maxlength="60" value="${order ? order.bank : ""}"></div>
    <div class="field"><label for="ex-cents">Betrag</label><input class="input" id="ex-cents" inputmode="decimal" value="${order ? toInput(order.cents) : ""}" placeholder="0,00"></div>
    <div class="field"><span>Konten bei dieser Bank</span>${open.map((a) => html`<label style="display:block"><input type="checkbox" data-ex-acc="${a.id}" ${order && order.account_ids.includes(a.id) ? raw("checked") : ""}> ${a.name}</label>`)}</div>
    <div class="actions"><button class="btn primary" id="ex-save">Speichern</button>
      ${order ? html`<button class="btn danger" id="ex-del">Entfernen</button>` : ""}</div>`.s);
  $("#ex-save", sh.el).onclick = async () => {
    const bank = $("#ex-bank", sh.el).value.trim();
    const cents = parseMoney($("#ex-cents", sh.el).value);
    if (!bank) return fieldError($("#ex-bank", sh.el), "Bitte gib den Namen der Bank ein.");
    if (!cents || cents < 0) return fieldError($("#ex-cents", sh.el), "Bitte gib einen Betrag ein.");
    // Ausgeblendete Konten stehen nicht zur Wahl, bleiben aber verknüpft.
    const hidden = order ? order.account_ids.filter((id) => !x.accounts.some((a) => a.id === id)) : [];
    const accountIds = [...hidden, ...$$("[data-ex-acc]", sh.el).filter((el) => el.checked).map((el) => Number(el.dataset.exAcc))];
    try {
      await api(`exemption/orders${order ? `/${order.id}` : ""}`, { method: order ? "PUT" : "POST", body: { bank, cents, account_ids: accountIds } });
      sh.close(); done();
    } catch (e) { toast(e.message, { error: true }); }
  };
  if (order) confirmButton($("#ex-del", sh.el), "Wirklich entfernen?", async () => {
    await api(`exemption/orders/${order.id}`, { method: "DELETE" });
    sh.close(); done();
  });
}
