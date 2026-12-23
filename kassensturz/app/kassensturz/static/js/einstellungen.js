// Kassensturz – Oberfläche, einstellungen. Aufgeteilt aus app.js; Exporte und Importe zwischen den Modulen.

import { $, $$, api, confirmButton, dFull, dShort, fieldError, html, money, on, openSheet, parseMoney, personName, raw, relDay, sheetHead, store, toInput, toast, topCats } from "./core.js";
import { go, renderSeq, rerender } from "./router.js";
import { drawLockSettings, refreshLock } from "./schutz.js";
import { ACCENTS, MODES, applyTheme, theme } from "./theme.js";
import { drawExemption, drawTax } from "./steuer.js";
import { drawVorab } from "./vorab.js";
import { bindCategoryPicker, categoryPicker, drawHealth, drawWarranties } from "./umsaetze.js";

/* ------------------------------------------------------------------ Einstellungen */
// Änderungsprotokoll: jüngste zuerst, mit Uhrzeit und wer es war.
export const fmtStamp = new Intl.DateTimeFormat("de-DE", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
export function changeList(items) {
  return html`<ul class="list changes">${items.map((c) => html`<li class="row static"><span class="title">${c.text}</span>
    <span class="sub">${c.actor}${c.actor_kind === "phone" ? " (Handy)" : ""}, ${fmtStamp.format(new Date(c.at))}</span></li>`)}</ul>`;
}
export async function changesSheet() {
  const state = { offset: 0, actor: "", items: [] };
  const sh = openSheet(html`${sheetHead("Änderungen")}
    <label class="field"><span>Von</span><select class="input" id="chg-actor"><option value="">Allen</option></select></label>
    <p class="small muted" id="chg-count"></p><div id="chg-list"></div>
    <div class="actions"><button class="btn" id="chg-more" style="display:none">Weitere laden</button></div>`.s);
  const load = async (reset) => {
    if (reset) { state.offset = 0; state.items = []; }
    const q = new URLSearchParams({ offset: state.offset, limit: 100 });
    if (state.actor) q.set("actor", state.actor);
    let r;
    try { r = await api("changes?" + q); } catch (err) { toast(err.message, { error: true }); return; }
    state.items.push(...r.items);
    state.offset += r.items.length;
    const sel = $("#chg-actor", sh.el);
    if (sel.options.length === 1) r.actors.forEach((a) => sel.add(new Option(a, a)));
    $("#chg-count", sh.el).textContent = `${r.total} ${r.total === 1 ? "Eintrag" : "Einträge"}`;
    $("#chg-list", sh.el).innerHTML = state.items.length ? changeList(state.items).s : '<p class="muted">Keine Einträge.</p>';
    $("#chg-more", sh.el).style.display = state.offset >= r.total ? "none" : "";
  };
  $("#chg-actor", sh.el).onchange = (e) => { state.actor = e.target.value; load(true); };
  $("#chg-more", sh.el).onclick = () => load(false);
  await load(true);
}

// Zahlungskalender: Adresse für „Remote Calendar“ in Home Assistant, ein- und ausschalten.
export function calendarBox(cal) {
  if (!cal.enabled) {
    return html`<p class="small muted">Kommende Abbuchungen, Eingänge, geplante Ausgaben und letzte Tage zum Kündigen als Kalender in Home Assistant, ein Jahr im Voraus. Gut für Automationen, etwa eine Erinnerung am Tag vor einer großen Abbuchung.</p>
      <div class="actions" style="margin-top:8px"><button class="btn" id="cal-on">Kalender-Adresse erstellen</button></div>`.s;
  }
  return html`<p class="small">Diese Adresse in Home Assistant unter <em>Einstellungen → Geräte & Dienste → Integration hinzufügen → Remote Calendar</em> eintragen:</p>
    <p class="small"><code class="cal-url" id="cal-url">${cal.url}</code></p>
    <p class="small muted">Erreichbar nur im internen Netz des Servers, nicht übers Handy. Wer die Adresse kennt, sieht die Termine mit Beträgen; eine neue Adresse macht die alte ungültig.</p>
    ${cal.next.length ? html`<ul class="list">${cal.next.map((e) => html`<li class="row static"><span class="title">${e.summary}</span><span class="sub">${relDay(e.date)}</span></li>`)}</ul>
      <p class="small muted">${cal.count} Termine im nächsten Jahr.</p>` : html`<p class="small muted">Im nächsten Jahr steht noch nichts an.</p>`}
    <div class="actions" style="margin-top:8px"><button class="btn" id="cal-copy">Adresse kopieren</button><button class="btn" id="cal-renew">Neue Adresse</button><button class="btn" id="cal-off">Ausschalten</button></div>`.s;
}
export function bindCalendar(box) {
  const act = async (action, text) => {
    try { box.innerHTML = calendarBox(await api("calendar", { method: "POST", body: { action } })); bindCalendar(box); toast(text); }
    catch (err) { toast(err.message, { error: true }); }
  };
  if ($("#cal-on", box)) $("#cal-on", box).onclick = () => act("on", "Kalender-Adresse erstellt");
  if ($("#cal-renew", box)) $("#cal-renew", box).onclick = () => act("renew", "Neue Adresse. Trag sie in Home Assistant neu ein");
  if ($("#cal-off", box)) $("#cal-off", box).onclick = () => act("off", "Kalender ausgeschaltet");
  if ($("#cal-copy", box)) $("#cal-copy", box).onclick = async () => {
    try { await navigator.clipboard.writeText($("#cal-url", box).textContent); toast("Adresse kopiert"); }
    catch { toast("Kopieren ging nicht. Bitte die Adresse markieren und kopieren", { error: true }); }
  };
}

const GROUPS = ["aussehen", "du", "verbindungen", "kategorien", "steuer", "daten"];
const themeOptions = (values, selected) => Object.entries(values).map(([key, label]) =>
  html`<option value="${key}" ${selected === key ? raw("selected") : ""}>${label}</option>`);

export async function renderSettings(view, _params, seq) {
  const [s, rules, learned, devices, sharing, changes, cal, pg, salary] = await Promise.all([
    api("settings"),
    api("rules"),
    api("learned"),
    api("mobile/devices").catch(() => ({ items: [] })),
    api("household/sharing"),
    api("changes?limit=6"),
    api("calendar"),
    api("payees/groups").catch(() => ({ similarity: 90, groups: [], group_count: 0, separate: [] })),
    api("salary-rules").catch(() => ({ rules: [] })),
  ]);
  if (seq !== renderSeq) return;
  const p = s.profile || {};
  const basisChoice = s.month_basis_choice || s.month_basis || "auto";
  // Handys ohne Person fallen erst auf, wenn es eigene Konten gibt: Dann sehen sie nur noch die gemeinsamen.
  const unassigned = store.accounts.some((a) => a.owner_person_id) ? devices.items.filter((d) => !d.revoked_at && !d.person_id).length : 0;
  view.innerHTML = html`
    <div class="page-head"><h1>Einstellungen</h1></div>
    <nav class="chips group-nav" aria-label="Bereiche der Einstellungen">
      <button class="chip" data-jump="aussehen">Aussehen</button>
      <button class="chip" data-jump="du">Du &amp; Haushalt</button><button class="chip" data-jump="verbindungen">Verbindungen</button><button class="chip" data-jump="kategorien">Kategorien &amp; Regeln</button><button class="chip" data-jump="steuer">Steuer &amp; Garantien</button><button class="chip" data-jump="daten">Daten &amp; Verlauf</button>
    </nav>
    <div class="cols"><div>
      <h2 class="group-title" id="grp-aussehen" tabindex="-1">Aussehen</h2>
      <section class="section">
        <div class="field-row">
          <label class="field"><span>Darstellung</span><select id="s-theme">${themeOptions(MODES, theme.mode)}</select></label>
          <label class="field"><span>Akzentfarbe</span><select id="s-accent">${themeOptions(ACCENTS, theme.accent)}</select></label>
        </div>
      </section>
      <h2 class="group-title" id="grp-du" tabindex="-1">Du &amp; Haushalt<span class="small muted">Angaben, Puffer, Einkommen, Personen</span></h2>
      <section class="section">
        <div class="section-head"><h2>Deine Angaben für Kündigungen</h2></div>
        <label class="field"><span>Vor- und Nachname</span><input class="input" id="s-name" value="${p.name || ""}" autocomplete="name"></label>
        <label class="field"><span>Straße und Hausnummer</span><input class="input" id="s-street" value="${p.street || ""}" autocomplete="street-address"></label>
        <label class="field"><span>PLZ und Ort</span><input class="input" id="s-city" value="${p.city || ""}"></label>
        <label class="field"><span>E-Mail</span><input class="input" id="s-email" type="email" value="${p.email || ""}" autocomplete="email"></label>
        <div class="section-head" style="margin-top:22px"><h2>Sicherheitspuffer</h2></div>
        <label class="field"><span>So viel soll bei „frei verfügbar“ immer übrig bleiben</span><input class="input" id="s-buffer" inputmode="decimal" value="${toInput(s.buffer_cents)}" placeholder="0,00"></label>
        <label class="check"><input type="checkbox" id="s-reserve" ${s.deduct_reserve ? raw("checked") : ""}><span>Rücklage für viertel-, halb- und jährliche Kosten von „frei verfügbar“ abziehen
          <span class="muted small">Lass das aus, wenn du dafür schon Geld auf einem Tagesgeld- oder Sparkonto zurücklegst.</span></span></label>
        <div class="section-head" style="margin-top:22px"><h2>Monat rechnen nach</h2></div>
        <label class="check"><input type="radio" name="s-basis" value="auto" ${basisChoice === "auto" ? raw("checked") : ""}><span>Automatisch
          <span class="muted small">Gehaltsmonat, sobald Kassensturz einen Gehaltseingang kennt, sonst Kalendermonat. Gerade: ${s.month_basis === "salary" ? "Gehaltsmonat" : "Kalendermonat"}.</span></span></label>
        <label class="check"><input type="radio" name="s-basis" value="calendar" ${basisChoice === "calendar" ? raw("checked") : ""}><span>Kalendermonat
          <span class="muted small">Vom 1. bis zum Monatsletzten. Mitten im Monat fehlt dann oft noch das Gehalt.</span></span></label>
        <label class="check"><input type="radio" name="s-basis" value="salary" ${basisChoice === "salary" ? raw("checked") : ""}><span>Gehaltsmonat
          <span class="muted small">Von Gehaltseingang zu Gehaltseingang. Das Gehalt vom 30. November zählt zum Dezember, die Ausgaben bis zum nächsten Gehalt auch. Gilt für Auswertung, Budgets und Monatsbericht, auch in der App.</span></span></label>
        <div class="actions"><button class="btn primary" id="s-save">Speichern</button></div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Einkommen</h2><button class="link-btn" id="sr-add">Regel hinzufügen</button></div>
        ${salary.rules.length ? html`<ul class="list">${salary.rules.map((r) => html`<li class="row static">
          <span class="title">${r.name}${r.is_primary ? html` <span class="chip neutral">Hauptgehalt</span>` : ""}${r.active ? "" : html` <span class="chip neutral">Inaktiv</span>`}</span>
          <span class="sub">${[r.payer, r.keyword && ("„" + r.keyword + "“"), r.min_cents && ("ab " + money(r.min_cents)), r.expected_cents && money(r.expected_cents), r.expected_day && ("Tag " + r.expected_day), store.accounts.find((a) => a.id === r.account_id)?.name].filter(Boolean).join(" · ")}</span>
          <span class="amount"><button class="btn small" data-salary="${r.id}">Bearbeiten</button></span></li>`)}</ul>`
          : html`<p class="small muted">Noch keine Regeln. Mit einer Regel erkennt Kassensturz dein Gehalt und weitere Einkommen sicher.</p>`}
        <label class="check" style="margin-top:14px"><input type="checkbox" id="s-stable" ${s.budget_income_mode !== "periode" ? raw("checked") : ""}><span>Budgets nach regelmäßigem Einkommen<br>
          <span class="muted small">Prozent-Budgets und Notgroschen rechnen mit dem festen Betrag der Regel, sonst mit dem üblichen Eingang der letzten sechs Perioden. Weihnachtsgeld oder eine Prämie verschieben die Budgets dann nicht. Aus: Es zählt, was in der Periode eingegangen ist.</span></span></label>
        <label class="check" style="margin-top:14px"><input type="checkbox" id="s-budgets" ${s.forecast_reserve_budgets ? raw("checked") : ""}><span>Offene Budgets vom frei Verfügbaren abziehen</span></label>
      </section>
      <section class="section">
        <div class="section-head"><h2>PIN-Sperre und Privatmodus</h2></div>
        <div id="lock-box"></div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Haushalt</h2><button class="link-btn" id="p-add">Person hinzufügen</button></div>
        <p class="small muted">Für Paare und Familien: Lege an, wer mitmacht, und ordne Konten und Handys zu. Jede Person sieht in der App ihre eigenen Konten und die gemeinsamen. Diese Weboberfläche ist die Verwaltung und zeigt immer alles.</p>
        ${store.persons.length ? html`<ul class="list">${store.persons.map((p) => html`<li class="row static">
          <span class="title">${p.name}${p.is_child ? html` <span class="chip neutral">Kind</span>` : ""}</span>
          <span class="sub">${p.accounts === 1 ? "1 eigenes Konto" : `${p.accounts} eigene Konten`} · ${p.devices === 1 ? "1 Handy" : `${p.devices} Handys`}${store.persons.length > 1 ? ` · Anteil ${p.share_weight}` : ""}</span>
          <span class="amount"><button class="btn small" data-person="${p.id}">Bearbeiten</button></span></li>`)}</ul>`
          : html`<p class="small muted">Noch niemand angelegt. Solange kein Konto einer Person gehört, sieht jedes gekoppelte Handy alles.</p>`}
        ${unassigned ? html`<div class="alert warning" style="margin:10px 0"><div><strong>${unassigned === 1 ? "Ein Handy ist" : `${unassigned} Handys sind`} keiner Person zugeordnet</strong>
          <p class="small">Solche Handys sehen nur die gemeinsamen Konten. Ordne sie unter <a href="#/einstellungen?bereich=verbindungen">Verbindungen → Mobile Geräte</a> zu.</p></div></div>` : ""}
        ${store.persons.length > 1 ? html`
          <div class="section-head" style="margin-top:22px"><h2>Ausgleich</h2><button class="link-btn" id="st-add">Zahlung eintragen</button></div>
          ${sharing.balances.length ? html`<ul class="list">${sharing.balances.map((b) => html`<li class="row static">
            <span class="title">${b.from} schuldet ${b.to}</span><span class="sub">aus geteilten Ausgaben, abzüglich eingetragener Zahlungen</span>
            <span class="amount">${money(b.cents)}</span></li>`)}</ul>`
            : html`<p class="small muted">${sharing.items.length ? "Alles ausgeglichen." : "Noch nichts geteilt. Öffne unter Umsätze eine Ausgabe von einem eigenen Konto und wähle „Mit dem Haushalt teilen“."}</p>`}
          ${sharing.items.length ? html`<p class="small muted" style="margin-top:10px">Zuletzt geteilt: ${sharing.items.slice(0, 5).map((i) => `${i.label} ${money(i.total_cents)} (${i.payer}, ${dShort(i.booking_date)})`).join("; ")}.</p>` : ""}
          ${sharing.settlements.length ? html`<ul class="list">${sharing.settlements.slice(0, 5).map((x) => html`<li class="row static">
            <span class="title">${x.from} an ${x.to}</span><span class="sub">${dFull(x.on_date)}${x.note ? ` · ${x.note}` : ""}</span>
            <span class="amount" style="display:flex;gap:6px;align-items:center">${money(x.cents)}<button class="btn small" data-st-del="${x.id}">Entfernen</button></span></li>`)}</ul>` : ""}` : ""}
      </section>
      <h2 class="group-title" id="grp-verbindungen" tabindex="-1">Verbindungen<span class="small muted">Home Assistant, Kalender, Handys</span></h2>
      <section class="section">
        <div class="section-head"><h2>Home Assistant</h2></div>
        <p class="small">${s.ha ? "Verbunden. Kassensturz stellt diese Sensoren bereit:" : "Keine Verbindung zu Home Assistant – Sensoren und Benachrichtigungen sind aus."}</p>
        ${s.ha ? html`<p class="small muted">sensor.kassensturz_kontostand, _frei_verfuegbar, _prognose_monatsende, _tiefster_stand, _fixkosten_monat, _ausgaben_monat, _naechste_zahlung sowie je Konto und Budget einen Sensor.</p>` : ""}
        <p class="small muted">Warnschwelle ${s.options.warn_threshold} €, automatischer Abruf um ${s.options.sync_slots.join(", ")} Uhr, Benachrichtigung über ${s.options.notify_service || "persistente Meldungen"}. Ändern lässt sich das in der Konfiguration der App.</p>
        <div class="section-head" style="margin-top:22px"><h2>Zahlungskalender</h2></div>
        <div id="cal-box">${raw(calendarBox(cal))}</div>
      </section>
      <section class="section">
        <div class="section-head">
          <h2>Mobile Geräte</h2>
          <button class="link-btn" id="mobile-pair">Gerät koppeln</button>
        </div>
        ${store.persons.length ? html`<label class="field"><span>Das nächste Handy gehört</span><select id="mobile-pair-person"><option value="">Noch niemandem</option>${store.persons.map((p) => html`<option value="${p.id}">${p.name}</option>`)}</select></label>` : ""}
        <p class="small muted">Hier verwaltest du die Geräte, die auf Kassensturz Mobile zugreifen dürfen. Ein Pairing-Code ist fünf Minuten gültig und kann nur einmal verwendet werden.</p>
        ${s.options.mobile_server_url ? html`<p class="small muted">Mobile-Adresse für QR-Pairing: <code>${s.options.mobile_server_url}</code></p>` : html`<p class="small muted">Für QR-Pairing muss in den Home-Assistant-App-Optionen die externe HTTPS-Adresse als <code>mobile_server_url</code> hinterlegt sein. Ohne diese Einstellung bleibt die manuelle Code-Eingabe verfügbar.</p>`}
        <div id="mobile-pair-result" aria-live="polite"></div>
        <div id="mobile-device-list">
          ${devices.items.length ? html`<ul class="list">${devices.items.map((d) => html`
            <li class="row static">
              <span class="title">${d.name}</span>
              <span class="sub">${d.revoked_at ? "Widerrufen" : "Aktiv"} · hinzugefügt ${d.created_at ? dFull(d.created_at.slice(0, 10)) : "–"}${d.last_used_at ? ` · zuletzt aktiv ${dFull(d.last_used_at.slice(0, 10))}` : ""}</span>
              <span class="amount" style="display:flex;gap:6px;align-items:center">${!d.revoked_at && store.persons.length ? html`<select data-mobile-person="${d.id}" aria-label="Person für ${d.name}"><option value="">Niemand</option>${store.persons.map((p) => html`<option value="${p.id}" ${p.id === d.person_id ? raw("selected") : ""}>${p.name}</option>`)}</select>` : ""}${!d.revoked_at ? html`<button class="btn small danger" data-mobile-revoke="${d.id}">Widerrufen</button>` : html`<span class="small muted">Gesperrt</span>`}</span>
            </li>` )}</ul>` : html`<p class="small muted">Noch keine gekoppelten Geräte.</p>`}
        </div>
      </section>
    </div><div>
      <h2 class="group-title" id="grp-kategorien" tabindex="-1">Kategorien &amp; Regeln<span class="small muted">Wie Buchungen einsortiert werden</span></h2>
      <section class="section">
        <div class="section-head"><h2>Regeln für Kategorien</h2><button class="link-btn" id="r-add">Regel hinzufügen</button></div>
        ${rules.length ? html`<ul class="list">${rules.map((r) => html`<li class="row static"><span class="title">„${r.pattern}“</span>
          <span class="sub">${r.mark_transfer ? "Umbuchung" : r.category_name || "–"}${r.sign === "in" ? ", nur Eingänge" : r.sign === "out" ? ", nur Ausgänge" : ""}</span>
          <span class="amount"><button class="btn small" data-rdel="${r.id}">Entfernen</button></span></li>`)}</ul>`
          : html`<p class="small muted">Noch keine eigenen Regeln. Ändere bei einer Buchung die Kategorie, dann bietet Kassensturz an, das für ähnliche Buchungen zu merken.</p>`}
      </section>
      <section class="section">
        <div class="section-head"><h2>Gelernt</h2></div>
        ${learned.length ? html`<ul class="list">${learned.map((l) => html`<li class="row static"><span class="title">${l.label}</span>
          <span class="sub">${l.category_name || "–"}${l.sign === "in" ? ", Eingänge" : ""}</span>
          <span class="amount"><button class="btn small" data-ldel="${l.id}">Vergessen</button></span></li>`)}</ul>`
          : html`<p class="small muted">Noch nichts gelernt. Ändere bei einer Buchung die Kategorie, dann merkt sich Kassensturz den Empfänger und ordnet ähnliche Buchungen genauso zu.</p>`}
      </section>
      <section class="section">
        <div class="section-head"><h2>Ähnliche Empfänger</h2></div>
        <p class="small muted">Sehr ähnliche Namen zählen als ein Empfänger, etwa „REWE Markt GmbH 1234“ und „REWE MARKT GMBH Duisburg“. Das gilt für die Empfänger-Seite in der App, „An wen am meisten“ und die Auswertung. Verträge, Einkommen und Gelerntes bleiben beim genauen Namen. Namen wie „Stadt …“, „Sparkasse …“ oder PayPal werden nie über das erste Wort zusammengefasst.</p>
        <label class="field"><span>Zusammenfassen ab</span><select class="input" id="pg-sim">
          ${[[0, "Aus, jeder Name für sich"], [85, "85 % ähnlich"], [90, "90 % ähnlich (Standard)"], [95, "95 % ähnlich"], [100, "Nur gleiche Namen mit anderem Zusatz"]].map(([v, l]) => html`<option value="${v}" ${pg.similarity === v ? raw("selected") : ""}>${l}</option>`)}
        </select></label>
        ${pg.groups.length ? html`<ul class="list">${pg.groups.slice(0, 40).map((g) => html`<li class="row static"><span class="title">${g.name}</span>
          <span class="sub">${g.variants.map((v, i) => html`${i ? " · " : ""}${v.name} (${v.count}) <button class="link-btn" data-pg-split="${v.name}">trennen</button>`)}</span></li>`)}</ul>
          ${pg.group_count > 40 ? html`<p class="small muted">Die ersten 40 von ${pg.group_count} Gruppen.</p>` : ""}`
          : html`<p class="small muted">Gerade ist nichts zusammengefasst.</p>`}
        ${pg.separate.length ? html`<h3 class="sheet-sub">Getrennt</h3><ul class="list">${pg.separate.map((g) => html`<li class="row static"><span class="title">${g.name}</span>
          <span class="amount"><button class="btn small" data-pg-join="${g.name}">Wieder zusammenfassen</button></span></li>`)}</ul>` : ""}
      </section>
      <section class="section">
        <div class="section-head"><h2>Kategorien</h2><button class="link-btn" id="k-add">Unterkategorie hinzufügen</button></div>
        <p class="small muted">${topCats().map((c) => c.name).join(", ")}.</p>
        ${store.cats.some((c) => !c.builtin_key) ? html`<h3 class="sheet-sub">Eigene</h3><ul class="list">${store.cats.filter((c) => !c.builtin_key).map((c) => html`<li><button class="row" data-cat-edit="${c.id}">
          <span class="title">${c.name}</span><span class="sub">${c.parent_id ? `unter ${store.cats.find((p) => p.id === c.parent_id)?.name || "?"}` : "Oberkategorie"}</span></button></li>`)}</ul>` : ""}
      </section>
      <h2 class="group-title" id="grp-steuer" tabindex="-1">Steuer &amp; Garantien<span class="small muted">Belege für später</span></h2>
      <section class="section">
        <div class="section-head"><h2>Steuer</h2></div>
        <div id="tax-box"></div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Freistellungsaufträge</h2></div>
        <div id="exemption-box"></div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Vorabpauschale</h2></div>
        <div id="vorab-box"></div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Garantien</h2></div>
        <div id="warranty-box"></div>
      </section>
      <h2 class="group-title" id="grp-daten" tabindex="-1">Daten &amp; Verlauf<span class="small muted">Sicherung, Zustand, Änderungen</span></h2>
      <section class="section">
        <div class="section-head"><h2>Daten</h2></div>
        <div class="actions" style="margin-top:0">
          <a class="btn small" href="api/export.csv" download>Alle Buchungen als CSV</a>
          <a class="btn small" href="api/umzug/archive" download>Vollständige Sicherung</a>
          <a class="btn small" href="api/umzug/export" download>Nur Datenbank</a>
          <button class="btn small" id="d-recat">Alles neu kategorisieren</button>
          ${store.state.demo ? html`<button class="btn small danger" id="d-demo-off">Beispieldaten entfernen</button>` : html`<button class="btn small" id="d-demo">Beispieldaten laden</button>`}
        </div>
        <p class="small muted" style="margin-top:14px">Kassensturz ${s.options ? store.state.version : ""}. Alle Daten liegen nur auf diesem Home-Assistant-Gerät.</p>
      </section>
      <section class="section">
        <div class="section-head"><h2>Zustand</h2></div>
        <div id="health-box"></div>
      </section>
      <section class="section">
        <div class="section-head"><h2>Änderungen</h2>${changes.total > changes.items.length ? html`<button class="link-btn" id="chg-all">Alle ${changes.total} ansehen</button>` : ""}</div>
        ${changes.items.length ? changeList(changes.items) : html`<p class="small muted">Noch nichts geändert.</p>`}
        <p class="small muted">Wer wann was geändert hat, in der Weboberfläche oder am Handy. Bankabrufe und was Kassensturz von selbst erledigt, stehen nicht darin. Einträge bleiben gut ein Jahr.</p>
      </section>
    </div></div>`.s;
  // Sprungleiste: scrollt zur Gruppe und setzt den Fokus dorthin, damit Tastatur und Screenreader mitkommen.
  // Unterseiten: Jede Gruppe ist eine eigene Seite, die Adresse merkt sich die gewählte (#/einstellungen?bereich=daten).
  const active = GROUPS.includes(_params?.bereich) ? _params.bereich : GROUPS[0];
  let group = null;
  $$(".cols > div > *", view).forEach((el) => {
    if (el.classList.contains("group-title")) group = el.id.slice(4);
    el.hidden = group !== active;
  });
  $$(".cols > div", view).forEach((col) => { col.hidden = ![...col.children].some((c) => !c.hidden); });
  $(".cols", view).classList.add("single");
  const setAppearance = () => applyTheme({ mode: $("#s-theme", view).value, accent: $("#s-accent", view).value });
  $("#s-theme", view).onchange = setAppearance;
  $("#s-accent", view).onchange = setAppearance;
  $$("[data-jump]", view).forEach((b) => {
    if (b.dataset.jump === active) b.setAttribute("aria-current", "page");
    b.onclick = () => go("einstellungen", { bereich: b.dataset.jump });
  });
  drawLockSettings($("#lock-box"));
  refreshLock().then(() => { if ($("#lock-box")) drawLockSettings($("#lock-box")); });
  drawTax($("#tax-box"));
  drawExemption($("#exemption-box"));
  drawVorab($("#vorab-box"));
  drawWarranties($("#warranty-box"));
  drawHealth($("#health-box"));
  $("#mobile-pair").onclick = async () => {
    const button = $("#mobile-pair");
    button.disabled = true;
    try {
      const owner = $("#mobile-pair-person");
      const pairing = await api("mobile/pairings", { method: "POST", body: owner ? { person_id: Number(owner.value) || null } : undefined });
      $("#mobile-pair-result").innerHTML = html`
        <div class="note" style="margin:12px 0" role="status">
          <strong>Einmaliger Pairing-Code${pairing.person_id ? ` für ${personName(pairing.person_id)}` : ""}</strong>
          <p class="small muted">Gib diesen Code in Kassensturz Mobile ein. Er verfällt am ${new Date(pairing.expires_at).toLocaleString("de-DE")}. Er kann nur einmal verwendet werden.</p>
          ${pairing.qr_svg_base64 ? html`
            <div style="display:flex;justify-content:center;padding:12px 0">
              <img
                src="data:image/svg+xml;base64,${pairing.qr_svg_base64}"
                alt="Einmaliger Kassensturz-Pairing-QR-Code"
                width="240"
                height="240"
                style="max-width:100%;height:auto;background:white;padding:8px;border-radius:8px"
              >
            </div>
            <p class="small muted">Server: ${pairing.server_url}</p>
          ` : html`
            <p class="small muted">Kein QR-Code verfügbar. Trage Serveradresse und Code manuell in der App ein.</p>
          `}
          <code id="mobile-pair-secret" style="display:block;overflow-wrap:anywhere;padding:10px 0">${pairing.pairing_secret}</code>
          <button class="btn small" id="mobile-pair-copy">Code kopieren</button>
        </div>`.s;
      $("#mobile-pair-copy").onclick = async () => {
        const secret = $("#mobile-pair-secret").textContent;
        try {
          await navigator.clipboard.writeText(secret);
          toast("Pairing-Code kopiert");
        } catch {
          const field = document.createElement("textarea");
          field.value = secret;
          field.style.position = "fixed";
          field.style.opacity = "0";
          document.body.appendChild(field);
          field.select();
          const copied = document.execCommand("copy");
          field.remove();
          toast(copied ? "Pairing-Code kopiert" : "Code bitte manuell markieren und kopieren");
        }
      };
      button.textContent = "Neuen Code erzeugen";
    } catch (err) {
      toast(err.message, { error: true });
    } finally {
      button.disabled = false;
    }
  };
  $$("[data-mobile-revoke]", view).forEach((button) => confirmButton(button, "Wirklich widerrufen?", async () => {
    try {
      await api(`mobile/devices/${encodeURIComponent(button.dataset.mobileRevoke)}`, { method: "DELETE" });
      toast("Gerät wurde widerrufen");
      rerender();
    } catch (err) {
      toast(err.message, { error: true });
    }
  }));
  $("#p-add").onclick = () => personSheet();
  if ($("#chg-all")) $("#chg-all").onclick = () => changesSheet();
  bindCalendar($("#cal-box"));
  if ($("#st-add")) $("#st-add").onclick = () => settlementSheet(sharing.balances[0]);
  $$("[data-st-del]", view).forEach((button) => confirmButton(button, "Wirklich entfernen?", async () => {
    try { await api(`household/settlements/${button.dataset.stDel}`, { method: "DELETE" }); toast("Zahlung entfernt"); } catch (e) { toast(e.message, { error: true }); }
    rerender();
  }));
  on(view, "[data-person]", "click", (_e, el) => personSheet(store.persons.find((x) => x.id === Number(el.dataset.person))));
  on(view, "[data-mobile-person]", "change", async (_e, el) => {
    try {
      await api(`mobile/devices/${encodeURIComponent(el.dataset.mobilePerson)}`, { method: "PATCH", body: { person_id: Number(el.value) || null } });
      toast("Zuordnung gespeichert");
    } catch (err) { toast(err.message, { error: true }); }
    rerender();
  });
  $("#s-save").onclick = async () => {
    await api("settings", { method: "PUT", body: { profile: { name: $("#s-name").value, street: $("#s-street").value, city: $("#s-city").value, email: $("#s-email").value },
      buffer_cents: Math.abs(parseMoney($("#s-buffer").value) || 0), deduct_reserve: $("#s-reserve").checked,
      month_basis: ($('[name="s-basis"]:checked') || {}).value || "auto" } });
    toast("Gespeichert");
  };
  $("#sr-add").onclick = () => salarySheet();
  on(view, "[data-salary]", "click", (_e, el) => salarySheet(salary.rules.find((x) => x.id === Number(el.dataset.salary))));
  $("#s-stable").onchange = async (e) => {
    try { await api("settings", { method: "PUT", body: { budget_income_mode: e.target.checked ? "stabil" : "periode" } }); toast("Gespeichert"); }
    catch (err) { toast(err.message, { error: true }); rerender(); }
  };
  $("#s-budgets").onchange = async (e) => {
    try { await api("settings", { method: "PUT", body: { forecast_reserve_budgets: e.target.checked } }); toast("Gespeichert"); }
    catch (err) { toast(err.message, { error: true }); rerender(); }
  };
  // Beides ordnet Buchungen neu zu und lässt sich nicht zurückholen: zweimal tippen wie bei jedem anderen Löschen.
  $$("[data-rdel]", view).forEach((button) => confirmButton(button, "Wirklich entfernen?", async () => { const r = await api(`rules/${button.dataset.rdel}`, { method: "DELETE" }); toast(`Regel entfernt, ${r.recategorized} Buchungen neu zugeordnet`); rerender(); }));
  $$("[data-ldel]", view).forEach((button) => confirmButton(button, "Wirklich vergessen?", async () => { const r = await api(`learned/${button.dataset.ldel}`, { method: "DELETE" }); toast(`Vergessen, ${r.recategorized} Buchungen neu zugeordnet`); rerender(); }));
  $("#pg-sim").onchange = async (e) => {
    try { await api("settings", { method: "PUT", body: { payee_similarity: Number(e.target.value) } }); toast("Gespeichert"); } catch (err) { toast(err.message, { error: true }); }
    rerender();
  };
  const separate = async (name, value) => {
    try { await api("payees/separate", { method: "POST", body: { name, separate: value } }); toast(value ? "Getrennt" : "Wieder zusammengefasst"); } catch (err) { toast(err.message, { error: true }); }
    rerender();
  };
  on(view, "[data-pg-split]", "click", (_e, el) => separate(el.dataset.pgSplit, true));
  on(view, "[data-pg-join]", "click", (_e, el) => separate(el.dataset.pgJoin, false));
  $("#r-add").onclick = () => ruleSheet();
  $("#k-add").onclick = () => categorySheet();
  on(view, "[data-cat-edit]", "click", (_e, el) => ownCategorySheet(store.cats.find((c) => c.id === Number(el.dataset.catEdit))));
  $("#d-recat").onclick = async () => { const r = await api("recategorize", { method: "POST" }); toast(`${r.recategorized} Buchungen neu zugeordnet`); };
  if ($("#d-demo")) $("#d-demo").onclick = async () => { await api("demo", { method: "POST" }); toast("Beispieldaten geladen"); go(""); };
  if ($("#d-demo-off")) confirmButton($("#d-demo-off"), "Wirklich entfernen?", async () => { await api("demo", { method: "DELETE" }); toast("Beispieldaten entfernt"); rerender(); });
}

export function personSheet(person) {
  const sh = openSheet(html`${sheetHead(person ? person.name : "Person hinzufügen")}
    <label class="field"><span>Name</span><input class="input" id="pe-name" value="${person ? person.name : ""}" maxlength="40" ${person ? "" : raw("autofocus")}></label>
    <label class="check"><input type="checkbox" id="pe-child" ${person && person.is_child ? raw("checked") : ""}><span>Kind
      <span class="muted small">Ein Kind sieht in der App nur sein Taschengeld-Konto und kann nichts ändern.</span></span></label>
    ${person ? html`<label class="field"><span>Anteil an geteilten Ausgaben</span><input class="input" id="pe-weight" inputmode="numeric" value="${person.share_weight}"></label>
      <p class="small muted" style="margin-top:-6px">Gleiche Zahlen heißen: zu gleichen Teilen. 60 und 40 teilen im Verhältnis 60 zu 40. Mit 0 trägt die Person nichts mit, etwa ein Kind.</p>
      <label class="field"><span>Benachrichtigungsdienst</span><input class="input" id="pe-notify" value="${person.notify_service || ""}" placeholder="notify.mobile_app_handy" autocomplete="off" autocapitalize="off" spellcheck="false"></label>
      <p class="small muted" style="margin-top:-6px">Neue Buchungen auf eigenen Konten dieser Person gehen nur an diesen Dienst, Buchungen auf gemeinsamen Konten an alle. Bleibt das Feld leer, gilt der Dienst aus der Konfiguration der App.</p>`
      : html`<p class="small muted" style="margin-top:-6px">Danach ordnest du unter „Konten“ zu, welche Konten ihr gehören, und koppelst ihr Handy.</p>`}
    <div class="actions"><button class="btn primary" id="pe-save">${person ? "Speichern" : "Anlegen"}</button>
      ${person ? html`<button class="btn danger" id="pe-del">Person entfernen</button>` : ""}</div>`.s);
  $("#pe-save", sh.el).onclick = async () => {
    const body = { name: $("#pe-name", sh.el).value, is_child: $("#pe-child", sh.el).checked };
    if (person) {
      const weight = $("#pe-weight", sh.el).value.trim();
      if (!/^\d{1,4}$/.test(weight)) { toast("Der Anteil muss eine ganze Zahl sein."); return; }
      // Wird jemand zum Kind, trägt es von geteilten Ausgaben zunächst nichts.
      body.share_weight = body.is_child && !person.is_child ? 0 : Number(weight);
      body.notify_service = $("#pe-notify", sh.el).value.trim() || null;
    }
    try {
      if (person) await api(`persons/${person.id}`, { method: "PATCH", body }); else await api("persons", { method: "POST", body });
      sh.close(); toast("Gespeichert"); rerender();
    } catch (e) { toast(e.message, { error: true }); }
  };
  if (person) confirmButton($("#pe-del", sh.el), "Wirklich entfernen?", async () => {
    try { await api(`persons/${person.id}`, { method: "DELETE" }); sh.close(); toast("Person entfernt"); rerender(); } catch (e) { toast(e.message, { error: true }); }
  });
}

export function settlementSheet(open) {
  const option = (selected) => store.persons.map((p) => html`<option value="${p.id}" ${p.id === selected ? raw("selected") : ""}>${p.name}</option>`);
  const sh = openSheet(html`${sheetHead("Zahlung eintragen")}
    <p class="small muted">Hat jemand seinen Anteil überwiesen oder bar gegeben, trägst du das hier ein. Kassensturz bucht dabei nichts um.</p>
    <div class="field-row">
      <label class="field"><span>Von</span><select id="st-from">${option(open ? open.from_id : store.persons[0].id)}</select></label>
      <label class="field"><span>An</span><select id="st-to">${option(open ? open.to_id : store.persons[1].id)}</select></label>
    </div>
    <label class="field"><span>Betrag</span><input class="input" id="st-cents" inputmode="decimal" value="${open ? toInput(open.cents) : ""}" placeholder="0,00"></label>
    <label class="field"><span>Notiz</span><input class="input" id="st-note" maxlength="120"></label>
    <div class="actions"><button class="btn primary" id="st-save">Eintragen</button></div>`.s);
  $("#st-save", sh.el).onclick = async () => {
    const body = { from_person_id: Number($("#st-from", sh.el).value), to_person_id: Number($("#st-to", sh.el).value),
      cents: Math.abs(parseMoney($("#st-cents", sh.el).value) || 0), note: $("#st-note", sh.el).value };
    try { await api("household/settlements", { method: "POST", body }); sh.close(); toast("Zahlung eingetragen"); rerender(); } catch (e) { toast(e.message, { error: true }); }
  };
}

export function ruleSheet() {
  let cat = null;
  const sh = openSheet(html`${sheetHead("Regel hinzufügen")}
    <label class="field"><span>Wenn Name oder Zweck dieses Wort enthält</span><input class="input" id="ru-pat" autofocus placeholder="z. B. edeka"></label>
    <label class="field"><span>Für</span><select id="ru-sign"><option value="any">Ein- und Ausgänge</option><option value="out">nur Ausgänge</option><option value="in">nur Eingänge</option></select></label>
    <h3>Dann Kategorie</h3>${categoryPicker(null, -1)}
    <div class="actions"><button class="btn primary" id="ru-save">Regel anlegen</button></div>`.s);
  bindCategoryPicker(sh.el, (id) => { cat = id; });
  $("#ru-save", sh.el).onclick = async () => {
    if (!cat) { fieldError($("#cat-filter", sh.el), "Bitte eine Kategorie wählen"); return; }
    try { const r = await api("rules", { method: "POST", body: { pattern: $("#ru-pat", sh.el).value, sign: $("#ru-sign", sh.el).value, category_id: cat } }); sh.close(); toast(`Regel angelegt, ${r.recategorized} Buchungen neu zugeordnet`); rerender(); }
    catch (e) { toast(e.message, { error: true }); }
  };
}

export function categorySheet() {
  const sh = openSheet(html`${sheetHead("Unterkategorie hinzufügen")}
    <label class="field"><span>Name</span><input class="input" id="ka-name" autofocus></label>
    <label class="field"><span>Gehört zu</span><select id="ka-parent">${topCats().filter((c) => c.kind !== "transfer").map((c) => html`<option value="${c.id}">${c.name}</option>`)}</select></label>
    <div class="actions"><button class="btn primary" id="ka-save">Hinzufügen</button></div>`.s);
  $("#ka-save", sh.el).onclick = async () => {
    try { await api("categories", { method: "POST", body: { name: $("#ka-name", sh.el).value, parent_id: Number($("#ka-parent", sh.el).value) } }); sh.close(); toast("Kategorie hinzugefügt"); rerender(); }
    catch (e) { toast(e.message, { error: true }); }
  };
}

// Eine selbst angelegte Kategorie umbenennen, unter eine andere Oberkategorie verschieben oder löschen.
export function ownCategorySheet(c) {
  const tops = topCats().filter((t) => t.kind === c.kind && t.id !== c.id);
  const hasChildren = store.cats.some((x) => x.parent_id === c.id);
  const parent = tops.find((t) => t.id === c.parent_id);
  const sh = openSheet(html`${sheetHead("Kategorie bearbeiten")}
    <label class="field"><span>Name</span><input class="input" id="kb-name" maxlength="60" value="${c.name}"></label>
    ${hasChildren ? html`<p class="small muted">Sie hat Unterkategorien und bleibt deshalb Oberkategorie.</p>`
      : html`<label class="field"><span>Gehört zu</span><select id="kb-parent"><option value="">Keiner, eigene Oberkategorie</option>
          ${tops.map((t) => html`<option value="${t.id}" ${t.id === c.parent_id ? raw("selected") : ""}>${t.name}</option>`)}</select></label>
        <p class="small muted" style="margin-top:-6px">Beim Verschieben behalten alle Buchungen diese Kategorie.</p>`}
    <div class="actions"><button class="btn primary" id="kb-save">Speichern</button><button class="btn danger" id="kb-del">Kategorie löschen</button></div>
    <p class="small muted">Beim Löschen gehen ihre Buchungen und Regeln an „${parent ? parent.name : c.kind === "income" ? "Sonstige Einnahmen" : "Sonstiges"}“.</p>`.s);
  $("#kb-save", sh.el).onclick = async () => {
    const name = $("#kb-name", sh.el).value.trim();
    if (!name) { fieldError($("#kb-name", sh.el), "Bitte gib der Kategorie einen Namen."); return; }
    const body = { name };
    if ($("#kb-parent", sh.el)) body.parent_id = Number($("#kb-parent", sh.el).value) || null;
    try { await api(`categories/${c.id}`, { method: "PATCH", body }); sh.close(); toast("Kategorie gespeichert"); rerender(); }
    catch (e) { toast(e.message, { error: true }); }
  };
  confirmButton($("#kb-del", sh.el), "Wirklich löschen?", async () => {
    await api(`categories/${c.id}`, { method: "DELETE" }); sh.close(); toast("Kategorie gelöscht"); rerender();
  });
}

export function salarySheet(rule) {
  const opt = (id) => store.accounts.map((a) => html`<option value="${a.id}" ${a.id === id ? raw("selected") : ""}>${a.name}</option>`);
  const sh = openSheet(html`${sheetHead(rule ? "Einkommen bearbeiten" : "Einkommen hinzufügen")}
    <label class="field"><span>Name</span><input class="input" id="sr-name" maxlength="60" value="${rule ? rule.name : ""}" autofocus></label>
    <label class="field"><span>Konto</span><select id="sr-account"><option value="">Kein bestimmtes</option>${opt(rule && rule.account_id)}</select></label>
    <label class="field"><span>Auftraggeber oder IBAN</span><input class="input" id="sr-payer" maxlength="80" value="${rule ? rule.payer || "" : ""}"></label>
    <label class="field"><span>Stichwort</span><input class="input" id="sr-keyword" maxlength="80" value="${rule ? rule.keyword || "" : ""}"></label>
    <p class="small muted" style="margin-top:-6px">Mindestens Konto, Auftraggeber, IBAN oder Stichwort.</p>
    <div class="field-row">
      <label class="field"><span>Mindestbetrag</span><input class="input" id="sr-min" inputmode="decimal" placeholder="0,00" value="${rule && rule.min_cents ? toInput(rule.min_cents) : ""}"></label>
      <label class="field"><span>Erwarteter Betrag</span><input class="input" id="sr-exp" inputmode="decimal" placeholder="0,00" value="${rule && rule.expected_cents ? toInput(rule.expected_cents) : ""}"></label>
    </div>
    <label class="field"><span>Erwarteter Tag</span><input class="input" id="sr-day" inputmode="numeric" placeholder="1–31" value="${rule && rule.expected_day ? rule.expected_day : ""}"></label>
    <label class="check"><input type="checkbox" id="sr-primary" ${rule && rule.is_primary ? raw("checked") : ""}><span>Hauptgehalt</span></label>
    <label class="check"><input type="checkbox" id="sr-active" ${!rule || rule.active ? raw("checked") : ""}><span>Aktiv</span></label>
    <div class="actions"><button class="btn primary" id="sr-save">${rule ? "Speichern" : "Anlegen"}</button>
      ${rule ? html`<button class="btn danger" id="sr-del">Entfernen</button>` : ""}</div>`.s);
  const euro = (sel, empty) => {
    const text = $(sel, sh.el).value;
    if (!text.trim()) return empty;
    const cents = parseMoney(text);
    return cents === null ? text : Math.abs(cents);
  };
  $("#sr-save", sh.el).onclick = async () => {
    const day = $("#sr-day", sh.el).value.trim();
    const acc = $("#sr-account", sh.el).value;
    const body = {
      name: $("#sr-name", sh.el).value, account_id: acc ? Number(acc) : null,
      payer: $("#sr-payer", sh.el).value, keyword: $("#sr-keyword", sh.el).value,
      min_cents: euro("#sr-min", 0), expected_cents: euro("#sr-exp", null),
      expected_day: day === "" ? null : (/^\d{1,2}$/.test(day) ? Number(day) : day),
      is_primary: $("#sr-primary", sh.el).checked, active: $("#sr-active", sh.el).checked,
    };
    try {
      if (rule) await api(`salary-rules/${rule.id}`, { method: "PATCH", body });
      else await api("salary-rules", { method: "POST", body });
      sh.close(); toast(rule ? "Gespeichert" : "Regel angelegt"); rerender();
    } catch (e) { toast(e.message, { error: true }); }
  };
  if (rule) confirmButton($("#sr-del", sh.el), "Wirklich entfernen?", async () => {
    await api(`salary-rules/${rule.id}`, { method: "DELETE" });
    sh.close(); toast("Regel entfernt"); rerender();
  });
}
