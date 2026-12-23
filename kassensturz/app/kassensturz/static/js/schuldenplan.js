// Kassensturz – Oberfläche, schuldenplan: Kredite, Dispo, Karten und PayPal-Raten gemeinsam abbezahlen.

import { $, D, PCT, api, fieldError, fmtMonth, html, money, on, openSheet, parseMoney, raw, sheetHead, toInput, toast } from "./core.js";

const KIND = { loan: "Kredit", overdraft: "Dispo", card: "Kreditkarte", paypal: "PayPal" };
const STRATEGY = { rate: "Höchster Zins zuerst", small: "Kleinste Schuld zuerst" };
const monthYear = (iso) => fmtMonth.format(D(iso));
const span = (n) => [n >= 12 ? `${Math.floor(n / 12)} ${n < 24 ? "Jahr" : "Jahre"}` : "", n % 12 ? `${n % 12} ${n % 12 === 1 ? "Monat" : "Monate"}` : ""].filter(Boolean).join(" und ");

function debtText(d) {
  if (d.paid_in_full) return "Kreditkarte, wird jeden Monat ganz bezahlt";
  if (d.missing.length) return `${KIND[d.kind]}, Angaben fehlen. Trag sie beim Konto ein.`;
  if (d.kind === "paypal") return "PayPal, feste Raten";
  return [`${KIND[d.kind]}, ${PCT.format(d.rate_milli / 1000)} % Zins`, d.payment_cents ? `${money(d.payment_cents)} im Monat` : "keine feste Rate",
    d.extra ? "" : "ohne Zusatzzahlung"].filter(Boolean).join(", ");
}

function result(o) {
  const plan = o.plans[o.strategy], other = o.plans[o.strategy === "rate" ? "small" : "rate"];
  if (!plan.done) return html`<p class="note">So wird ${plan.open.join(" und ")} nie abbezahlt: Es geht zu wenig ab. Trag einen Zusatzbetrag oder eine Rate ein.</p>`;
  const saved = plan.interest_saved_cents !== null && (plan.months_saved > 0 || plan.interest_saved_cents > 0)
    ? html` Das sind ${plan.months_saved ? `${span(plan.months_saved)} früher und ` : ""}<strong>${money(plan.interest_saved_cents)}</strong> weniger Zinsen als mit den festen Raten allein.`
    : !o.base.done ? html` Mit den festen Raten allein würdest du nie fertig.` : "";
  const gap = other.done ? other.interest_cents - plan.interest_cents : 0;
  return html`<p>Schuldenfrei im <strong>${monthYear(plan.end_date)}</strong>, bis dahin ${money(plan.interest_cents)} Zinsen.${saved}</p>
    ${gap > 0 ? html`<p class="small muted">„${STRATEGY[o.strategy === "rate" ? "small" : "rate"]}“ würde ${money(gap)} mehr Zinsen kosten.</p>`
      : gap < 0 ? html`<p class="small muted">„${STRATEGY[o.strategy === "rate" ? "small" : "rate"]}“ würde ${money(-gap)} Zinsen sparen.</p>` : ""}
    <h3 style="margin-top:18px">In dieser Reihenfolge abbezahlt</h3>
    <ol class="list">${plan.steps.map((s) => html`<li class="row static"><span class="title">${s.name}</span><span class="amount">${s.months ? monthYear(s.end_date) : "sofort"}</span></li>`)}</ol>`;
}

export async function debtPlanSheet() {
  let o;
  try { o = await api("debt-plan"); } catch (e) { toast(e.message, { error: true }); return; }
  const sh = openSheet("", { wide: true });
  const save = async (change) => {
    const items = {};
    for (const d of o.items) {
      if (d.kind === "paypal") continue;
      items[d.id] = { extra: d.extra };
      if (d.kind !== "loan") items[d.id].payment_cents = d.payment_cents || 0;
      if (d.kind === "card" && d.rate_milli !== null) items[d.id].rate_milli = d.rate_milli;
    }
    const { item, ...rest } = change;
    if (item) items[item[0]] = item[1];
    o = await api("debt-plan", { method: "PUT", body: { extra_cents: o.extra_cents, once_cents: o.once_cents, strategy: o.strategy, items, ...rest } });
    draw();
  };
  const draw = () => {
    const planned = o.items.some((d) => d.planned);
    sh.set(html`${sheetHead("Schulden gemeinsam planen")}
      ${!o.items.length ? html`<p>Keine Schulden gefunden. Kredite legst du unter <em>Konten</em> an; Dispo, Kreditkarten und PayPal-Raten kommen von selbst dazu.</p>` : html`
      <p>Offen sind <strong>${money(o.rest_cents)}</strong>${o.payment_cents ? `, dafür gehen ${money(o.payment_cents)} im Monat ab` : ""}${o.interest_month_cents ? `. Zinsen zurzeit etwa ${money(o.interest_month_cents)} im Monat` : ""}.</p>
      <ul class="list">${o.items.map((d) => html`<li class="row static" style="grid-template-columns:1fr auto auto">
        <span class="title">${d.name}</span><span class="sub" style="white-space:normal">${debtText(d)}</span>
        <span class="amount" style="grid-column:2">${money(-d.rest_cents)}</span>
        ${d.kind !== "paypal" && !d.missing.length ? html`<button class="btn small" style="grid-row:1/span 2;grid-column:3" data-dp-edit="${d.id}">Ändern</button>` : ""}</li>`)}</ul>
      ${planned ? html`<h3 style="margin-top:18px">Dein Plan</h3>
      <div class="field"><label for="dp-extra">Zusätzlich im Monat</label><input class="input" id="dp-extra" inputmode="decimal" placeholder="0,00" value="${o.extra_cents ? toInput(o.extra_cents) : ""}"></div>
      <div class="field"><label for="dp-once">Einmalig jetzt</label><input class="input" id="dp-once" inputmode="decimal" placeholder="0,00" value="${o.once_cents ? toInput(o.once_cents) : ""}"></div>
      <div class="field"><label for="dp-strategy">Reihenfolge</label><select class="input" id="dp-strategy">${Object.entries(STRATEGY).map(([k, l]) => html`<option value="${k}" ${o.strategy === k ? raw("selected") : ""}>${l}</option>`)}</select></div>
      <div class="actions"><button class="btn primary" id="dp-save">Berechnen</button></div>
      ${result(o)}
      ${o.savings_cents ? html`<p class="small">Auf Tagesgeld und Sparkonten liegen ${money(o.savings_cents)}. Deine teuerste Schuld kostet ${PCT.format(o.highest_rate_milli / 1000)} % Zins. Bringt das Ersparte weniger, lohnt sich ein Teil davon als einmalige Zahlung. Behalte eine Reserve.</p>` : ""}` : ""}
      <p class="small muted">Eine Schätzung mit monatlichen Zinsen. Ist eine Schuld weg, fließt ihre Rate in die nächste. Ob dein Vertrag Sondertilgungen erlaubt und was sie kosten, steht dort. PayPal-Raten laufen fest mit.</p>`}`.s);
    on(sh.el, "[data-dp-edit]", "click", (_e, el) => editSheet(o.items.find((d) => d.id === el.dataset.dpEdit), (item) => save({ item })));
    if (!$("#dp-save", sh.el)) return;
    $("#dp-save", sh.el).onclick = async () => {
      const amount = (id) => { const f = $(id, sh.el); return f.value.trim() ? parseMoney(f.value) : 0; };
      const extra = amount("#dp-extra"), once = amount("#dp-once");
      if (extra === null || extra < 0) return fieldError($("#dp-extra", sh.el), "Bitte gib einen Betrag ein.");
      if (once === null || once < 0) return fieldError($("#dp-once", sh.el), "Bitte gib einen Betrag ein.");
      try { await save({ extra_cents: extra, once_cents: once, strategy: $("#dp-strategy", sh.el).value }); } catch (e) { toast(e.message, { error: true }); }
    };
  };
  draw();
}

function editSheet(d, done) {
  const sh = openSheet(html`${sheetHead(d.name)}
    ${d.kind === "card" ? html`<p class="small muted">Trag den Zins nur ein, wenn du die Rechnung nicht jeden Monat ganz bezahlst.</p>
      <div class="field"><label for="de-rate">Sollzins in % pro Jahr</label><input class="input" id="de-rate" inputmode="decimal" placeholder="leer: wird ganz bezahlt" value="${d.rate_milli === null ? "" : PCT.format(d.rate_milli / 1000)}"></div>` : ""}
    ${d.kind !== "loan" ? html`<div class="field"><label for="de-payment">So viel zahlst du im Monat zurück</label><input class="input" id="de-payment" inputmode="decimal" placeholder="0,00" value="${d.payment_cents ? toInput(d.payment_cents) : ""}"></div>` : ""}
    <label class="check"><input type="checkbox" id="de-extra" ${d.extra ? raw("checked") : ""}><span>Zusätzliches Geld darf hier hinein (Sondertilgung erlaubt)</span></label>
    <div class="actions"><button class="btn primary" id="de-save">Übernehmen</button></div>`.s);
  $("#de-save", sh.el).onclick = async () => {
    const item = { extra: $("#de-extra", sh.el).checked };
    if (d.kind !== "loan") {
      const f = $("#de-payment", sh.el);
      item.payment_cents = f.value.trim() ? parseMoney(f.value) : 0;
      if (item.payment_cents === null || item.payment_cents < 0) return fieldError(f, "Bitte gib einen Betrag ein.");
    }
    const r = $("#de-rate", sh.el);
    if (r && r.value.trim()) {
      const pct = Number(r.value.trim().replace("%", "").replace(",", "."));
      if (!(pct >= 0 && pct <= 30)) return fieldError(r, "Erlaubt sind 0 bis 30 Prozent.");
      item.rate_milli = Math.round(pct * 1000);
    }
    try { await done([d.id, item]); sh.close(); } catch (e) { toast(e.message, { error: true }); }
  };
}
