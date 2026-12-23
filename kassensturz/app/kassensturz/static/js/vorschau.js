// Kassensturz – Oberfläche, vorschau: die nächsten zwölf Monate mit „Was wäre, wenn“.

import { $, $$, D, api, dFull, dShort, fieldError, fmtMonth, html, money, moneyRound, on, openSheet, parseMoney, raw, sheetHead, toInput, toast, todayIso } from "./core.js";
import { niceStep } from "./uebersicht.js";

const TYPES = [["once", "Einmalige Zahlung"], ["monthly", "Monatliche Zahlung"], ["contract", "Vertrag oder Einkommen ändern"], ["everyday", "Ausgaben im Alltag"]];
const monthName = (key) => fmtMonth.format(D(`${key}-01`));

function chart(el, o) {
  const lines = [o.base.curve, ...(o.changed ? [o.changed.curve] : [])];
  const W = Math.max(300, el.clientWidth || 700), H = 210, L = 58, R = 8, T = 12, B = 24, n = lines[0].length - 1;
  let min = Math.min(0, ...lines.flat()), max = Math.max(...lines.flat(), min + 10000);
  const step = niceStep((max - min) / 4);
  min = Math.floor(min / step) * step; max = Math.ceil(max / step) * step;
  const x = (i) => L + (i / n) * (W - L - R), y = (v) => T + (1 - (v - min) / (max - min)) * (H - T - B);
  const path = (line) => line.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  let grid = "", labels = "";
  for (let v = min; v <= max + 1; v += step) grid += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="axis" x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${moneyRound(v)}</text>`;
  const every = W < 520 ? 3 : 2;
  o.base.months.forEach((m, i) => {
    const day = Math.round((D(`${m.month}-01`) - D(o.today)) / 86400000);
    if (day > 0 && i % every === 1) labels += `<text class="axis" x="${x(day)}" y="${H - 6}" text-anchor="middle">${new Intl.DateTimeFormat("de-DE", { month: "short", year: "2-digit" }).format(D(`${m.month}-01`))}</text>`;
  });
  const shown = o.changed || o.base, low = shown.curve.indexOf(shown.low.cents);
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Kontostand bis ${dFull(o.until)}">${grid}
    ${min < 0 ? `<line class="threshold" x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}"/>` : ""}
    <path class="line${o.changed ? " future" : ""}" d="${path(lines[0])}"/>${o.changed ? `<path class="line" d="${path(lines[1])}"/>` : ""}
    <circle class="dot low" cx="${x(low)}" cy="${y(shown.low.cents)}" r="4.5"/>${labels}</svg>`;
}

function changeText(c) {
  if (c.type === "once") return [c.label, `${dFull(c.date)}, ${money(c.cents, { plus: true })}`];
  if (c.type === "monthly") return [c.label, `${money(c.cents, { plus: true })} im Monat ab ${dFull(c.date)}${c.until ? ` bis ${dFull(c.until)}` : ""}`];
  if (c.type === "contract") return [c.name, c.cents ? `ab ${dFull(c.date)} ${money(Math.abs(c.cents))}` : `endet am ${dFull(c.date)}`];
  return ["Alltag", `ab ${dFull(c.date)} ${money(c.cents)} im Monat`];
}

export async function outlookSheet() {
  let o;
  try { o = await api("outlook"); } catch (e) { toast(e.message, { error: true }); return; }
  const sh = openSheet("", { wide: true });
  const plain = () => o.changes.map(({ name, ...c }) => c);
  const save = async (list) => {
    o = await api("outlook/changes", { method: "PUT", body: { changes: list } });
    draw();
  };
  const draw = () => {
    const shown = o.changed || o.base, diff = o.changed ? o.changed.end_cents - o.base.end_cents : 0;
    sh.set(html`${sheetHead("Die nächsten zwölf Monate")}
      <p>Ende ${monthName(o.until.slice(0, 7))} hast du voraussichtlich <strong>${money(shown.end_cents)}</strong>${o.changed ? `, ${money(Math.abs(diff))} ${diff < 0 ? "weniger" : "mehr"} als ohne deine Änderungen` : ""}.
        Am wenigsten ist es am ${dFull(shown.low.date)} mit <strong>${money(shown.low.cents)}</strong>.</p>
      <div class="chart" id="ol-chart"></div>
      ${o.changed ? html`<p class="small muted">Durchgezogen: mit deinen Änderungen. Gestrichelt: ohne.</p>` : ""}
      <div class="section-head" style="margin-top:18px"><h3>Was wäre, wenn</h3><button class="link-btn" id="ol-add">Änderung hinzufügen</button></div>
      ${o.changes.length ? html`<ul class="list">${o.changes.map((c, n) => { const [title, sub] = changeText(c); return html`<li class="row static" style="grid-template-columns:auto 1fr auto">
        <input type="checkbox" style="grid-row:1/span 2" data-ol-on="${n}" aria-label="${title} mitrechnen" ${c.on ? raw("checked") : ""}>
        <span class="title" style="grid-column:2">${title}</span><span class="sub" style="grid-column:2">${sub}</span>
        <button class="btn small" style="grid-row:1/span 2;grid-column:3" data-ol-edit="${n}">Ändern</button></li>`; })}</ul>`
        : html`<p class="small muted">Probier aus, was ein neuer Vertrag, ein höheres Gehalt oder eine große Anschaffung ausmacht. Das ändert nichts an deinen Daten.</p>`}
      <h3 style="margin-top:18px">Monat für Monat</h3>
      <ul class="list">${shown.months.map((m) => html`<li class="row static"><span class="title">${monthName(m.month)}</span>
        <span class="sub" style="white-space:normal">Rein ${money(m.in_cents)}, fest raus ${money(m.fixed_cents)}, Alltag ${money(m.everyday_cents)}${m.events.map((e) => html`<br>${dShort(e.date)} ${e.name}: ${money(e.cents, { plus: true })}`)}</span>
        <span class="amount">${money(m.end_cents)}</span></li>`)}</ul>
      ${o.loans.length ? html`<p class="small">${o.loans.map((l) => `${l.name} ist im ${monthName(l.date.slice(0, 7))} abbezahlt, danach bleiben ${money(l.cents)} im Monat mehr.`).join(" ")}</p>` : ""}
      <p class="small muted">Eine Schätzung aus Verträgen, Einkommen, Raten und ${money(o.everyday_month_cents)} für den Alltag im Monat. Der Betrag rechts ist der Stand am Monatsende.</p>`.s);
    chart($("#ol-chart", sh.el), o);
    $("#ol-add", sh.el).onclick = () => changeSheet(null, o, (c) => save([...plain(), c]));
    on(sh.el, "[data-ol-on]", "change", async (e, el) => {
      try { await save(plain().map((c, n) => (n === Number(el.dataset.olOn) ? { ...c, on: el.checked } : c))); } catch (err) { toast(err.message, { error: true }); draw(); }
    });
    on(sh.el, "[data-ol-edit]", "click", (e, el) => {
      const at = Number(el.dataset.olEdit);
      changeSheet(o.changes[at], o, (c) => save(plain().flatMap((old, n) => (n === at ? (c ? [c] : []) : [old]))));
    });
  };
  draw();
}

/** Eine Änderung anlegen oder bearbeiten. ``done(null)`` entfernt sie. */
function changeSheet(old, o, done) {
  const sh = openSheet(html`${sheetHead(old ? "Änderung bearbeiten" : "Was wäre, wenn")}
    <div class="field"><label for="oc-type">Was ändert sich?</label><select class="input" id="oc-type">${TYPES.map(([k, l]) => html`<option value="${k}" ${old && old.type === k ? raw("selected") : ""}>${l}</option>`)}</select></div>
    <div class="field" data-for="contract"><label for="oc-key">Vertrag oder Einkommen</label><select class="input" id="oc-key">
      ${o.contracts.map((c) => html`<option value="${c.key}" ${old && old.key === c.key ? raw("selected") : ""}>${c.name}, ${money(Math.abs(c.amount_cents))} ${c.interval}</option>`)}</select></div>
    <div class="field" data-for="once monthly"><label for="oc-label">Bezeichnung</label><input class="input" id="oc-label" maxlength="60" value="${old?.label || ""}"></div>
    <div class="field" data-for="once monthly"><span>Richtung</span>
      <label class="check"><input type="radio" name="oc-dir" value="-1" ${old && old.cents > 0 ? "" : raw("checked")}><span>Ausgabe</span></label>
      <label class="check"><input type="radio" name="oc-dir" value="1" ${old && old.cents > 0 ? raw("checked") : ""}><span>Einnahme</span></label></div>
    <div class="field"><label for="oc-cents" id="oc-cents-label">Betrag</label><input class="input" id="oc-cents" inputmode="decimal" placeholder="0,00" value="${old ? toInput(Math.abs(old.cents)) : ""}"></div>
    <div class="field"><label for="oc-date">Ab wann</label><input class="input" type="date" id="oc-date" value="${old ? old.date : todayIso()}"></div>
    <div class="field" data-for="monthly"><label for="oc-until">Bis (leer: ohne Ende)</label><input class="input" type="date" id="oc-until" value="${old?.until || ""}"></div>
    <div class="actions"><button class="btn primary" id="oc-save">Übernehmen</button>${old ? html`<button class="btn danger" id="oc-del">Entfernen</button>` : ""}</div>`.s);
  const type = () => $("#oc-type", sh.el).value;
  const LABEL = { once: "Betrag", monthly: "Betrag im Monat", contract: "Neuer Betrag (0, wenn er endet)", everyday: "Alltag im Monat" };
  const show = () => {
    $$("[data-for]", sh.el).forEach((el) => { el.hidden = !el.dataset.for.split(" ").includes(type()); });
    $("#oc-cents-label", sh.el).textContent = LABEL[type()];
  };
  $("#oc-type", sh.el).onchange = show;
  show();
  const finish = async (c) => { try { await done(c); sh.close(); } catch (e) { toast(e.message, { error: true }); } };
  if (old) $("#oc-del", sh.el).onclick = () => finish(null);
  $("#oc-save", sh.el).onclick = () => {
    const t = type(), field = $("#oc-cents", sh.el), cents = parseMoney(field.value), date = $("#oc-date", sh.el).value;
    if (cents === null || cents < 0 || (!cents && (t === "once" || t === "monthly"))) return fieldError(field, "Bitte gib einen Betrag ein.");
    if (!date) return fieldError($("#oc-date", sh.el), "Bitte wähle ein Datum.");
    const c = { type: t, on: old ? old.on : true, date, cents };
    if (t === "once" || t === "monthly") {
      c.label = $("#oc-label", sh.el).value.trim();
      if (!c.label) return fieldError($("#oc-label", sh.el), "Bitte gib eine Bezeichnung ein.");
      c.cents *= Number($('[name="oc-dir"]:checked', sh.el).value);
    }
    if (t === "monthly") c.until = $("#oc-until", sh.el).value || null;
    if (t === "contract") {
      c.key = $("#oc-key", sh.el).value;
      const contract = o.contracts.find((x) => x.key === c.key);
      if (!contract) return fieldError($("#oc-key", sh.el), "Es gibt noch keinen Vertrag.");
      if (contract.amount_cents < 0) c.cents = -c.cents || 0;
    }
    finish(c);
  };
}
