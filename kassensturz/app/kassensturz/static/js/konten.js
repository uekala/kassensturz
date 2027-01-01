// Kassensturz – Oberfläche, konten. Aufgeteilt aus app.js; Exporte und Importe zwischen den Modulen.

import { $, $$, D, GROUP_LABEL, ICON, KIND_LABEL, LOCAL_CURRENCIES, MATURING_KINDS, PCT, SAVINGS_KINDS, SAVING_KINDS, SAVING_SOURCE_KINDS, VALUE_KINDS, api, confirmButton, dFull, dShort, fieldError, fmtMonth, html, localMoney, money, on, openSheet, parseMoney, personName, raw, sheetHead, store, toInput, toast, todayIso } from "./core.js";
import { connectionSheet, syncSheet } from "./fints.js";
import { finanzguruSheet, importSheet, pickImportFile } from "./import.js";
import { drawPaypal } from "./paypal.js";
import { debtPlanSheet } from "./schuldenplan.js";
import { renderSeq, rerender } from "./router.js";
import { ACCOUNT_ICONS, accountAvatar, accountLayout, groupAccounts, openAccountCategorySheet, readAccountImage, setAccountLayout } from "./account-appearance.js";

/* ------------------------------------------------------------------ Konten & Bankzugänge */
export async function renderAccounts(view, _params, seq) {
  const hasLoans = store.accounts.some((a) => a.kind === "kredit" && !a.archived);
  const [conns, settings, eb, box, networth, loanList, prices] = await Promise.all([api("connections"), api("settings"), api("eb"), api("inbox"), api("networth"),
    hasLoans ? api("loans") : Promise.resolve(null), api("holdings/prices")]);
  const hasPaypal = store.accounts.some((a) => a.kind === "paypal" && !a.archived);
  if (seq !== renderSeq) return;
  const accounts = store.accounts;
  const source = (a) => {
    if (VALUE_KINDS.has(a.kind)) {
      const label = KIND_LABEL[a.kind] || a.kind;
      const due = MATURING_KINDS.has(a.kind) && a.matures_on ? `, ${a.kind === "kredit" ? "läuft bis" : "fällig am"} ${dFull(a.matures_on)}` : "";
      if (!a.balance_known) return `${label}, ${a.kind === "kredit" ? "Restschuld" : "Wert"} noch nicht eingetragen${due}`;
      const change = a.value_prev_cents !== null ? a.balance_now - a.value_prev_cents : null;
      const from = a.saving_from ? accounts.find((x) => x.id === a.saving_from) : null;
      const saving = a.saving_cents ? `, Sparrate ${money(a.saving_cents)} im Monat${from ? ` aus ${from.name}` : ""}` : "";
      const loss = a.depreciation_milli ? (a.depreciation_milli > 0 ? `, verliert ${PCT.format(a.depreciation_milli / 1000)} % im Jahr` : `, gewinnt ${PCT.format(-a.depreciation_milli / 1000)} % im Jahr`) : "";
      return label + (change !== null ? `, ${money(change, { plus: true })} seit ${dShort(a.value_prev_date)}` : "") + saving + loss + due;
    }
    if (a.kind === "taschengeld") return a.allowance_cents ? `${money(a.allowance_cents)} ${a.allowance_interval === "week" ? "jede Woche" : "jeden Monat"}` : "ohne automatische Gutschrift";
    const range = a.last_date ? `Umsätze bis ${dShort(a.last_date)}` : "noch keine Umsätze";
    const sess = eb.sessions.find((s) => s.id === a.eb_session_id);
    if (sess) return `${sess.aspsp_name} per Open Banking, ${range}`;
    const conn = conns.find((c) => c.id === a.connection_id);
    return conn ? `${conn.name} per FinTS, ${range}` : `Datei-Import, ${range}`;
  };
  // Ohne den privaten Schlüssel (nach einer Wiederherstellung oder Neuinstallation) ruft Kassensturz nichts ab.
  // Die verbundenen Banken bleiben trotzdem sichtbar, sonst sähe es aus, als wäre nie etwas eingerichtet gewesen.
  const ebPaused = !eb.configured && eb.sessions.length > 0;
  const ebRow = (s) => {
    if (ebPaused) {
      return html`<li class="row static"><span class="title">${s.aspsp_name} <span class="chip warn">wartet auf Schlüssel</span></span>
        <span class="sub">${s.accounts.map((a) => a.name).join(", ") || "keine Konten"}${s.last_sync ? `. Zuletzt abgerufen ${dFull(s.last_sync.slice(0, 10))}` : ""}</span></li>`;
    }
    const expired = s.status === "expired";
    const soon = !expired && s.days_left !== null && s.days_left <= 14;
    const chip = expired ? html` <span class="chip crit">abgelaufen</span>` : soon ? html` <span class="chip warn">noch ${Math.max(0, s.days_left)} Tage</span>` : "";
    const last = s.last_sync ? `, zuletzt ${dShort(s.last_sync.slice(0, 10))} ${s.last_sync.slice(11, 16)}` : "";
    return html`<li class="row static" style="grid-template-columns:1fr auto">
      <span class="title">${s.aspsp_name}${chip}</span>
      <span class="sub">${s.accounts.map((a) => a.name).join(", ") || "keine Konten"}. Freigabe bis ${s.valid_until ? dFull(s.valid_until.slice(0, 10)) : "–"}${last}${s.last_status && s.last_status !== "ok" ? html`<br><span style="color:var(--crit)">${s.last_status}</span>` : ""}</span>
      <span style="grid-row:1/span 2;grid-column:2;display:flex;gap:6px">
        ${expired || soon ? html`<button class="btn small primary" data-eb-renew="${s.id}">Erneuern</button>` : html`<button class="btn small primary" data-eb-sync="${s.id}">${raw(ICON.sync)}Abrufen</button>`}
        <button class="btn small" data-eb-edit="${s.id}" aria-label="Verbindung ${s.aspsp_name} bearbeiten">Mehr</button></span></li>`;
  };
  // Für das Vermögen zählen ausgewählte aktive Konten mit bekanntem Stand, ohne Taschengeld.
  const active = accounts.filter((a) => !a.archived);
  const known = active.filter((a) => a.balance_known && a.group !== "taschengeld");
  const live = known.filter((a) => a.in_net_worth !== 0);
  const sum = (list) => list.reduce((t, a) => t + a.balance_now, 0);
  const groups = Object.keys(GROUP_LABEL).map((g) => [GROUP_LABEL[g], sum(live.filter((a) => a.group === g))]);
  const worth = { total: sum(live), parts: groups.filter(([, c]) => c) };
  const included = new Set(live.map((a) => a.id));
  // Wert einer Immobilie im Ausland in Landeswährung, darunter der Tag des Kurses
  const localLine = (v) => !v ? "" : v.amount === null ? html`<small>Kurs für ${v.currency} fehlt noch</small>`
    : html`<small>≈ ${localMoney(v.amount, v.currency)}</small><small>Kurs vom ${dShort(v.rate_on)}</small>`;
  const accountRow = (a) => html`<li><button class="row account-row" data-acc="${a.id}">
    ${accountAvatar(a)}<span class="title">${a.name}${a.owner_person_id ? html` <span class="chip neutral">${personName(a.owner_person_id)}</span>` : ""}</span>
    <span class="sub">${VALUE_KINDS.has(a.kind) ? source(a) : `${KIND_LABEL[a.kind] || a.kind}, ${source(a)}`}
      ${a.in_net_worth === 0 && a.kind !== "taschengeld" && !a.archived ? html` <span class="chip neutral">Außerhalb des Vermögens</span>` : ""}
      ${!a.in_forecast && !a.archived && !VALUE_KINDS.has(a.kind) && a.kind !== "taschengeld" ? html` <span class="chip neutral">nicht in Prognose</span>` : ""}
      ${a.drift_cents ? html` <span class="chip warn">passt nicht</span>` : ""}${a.dispo?.used_cents ? html` <span class="chip ${a.dispo.over_cents ? "crit" : "warn"}">${a.dispo.over_cents ? "über Dispo" : "im Dispo"}</span>` : ""}</span>
    <span class="amount">${a.balance_known ? money(a.balance_now) : html`<span class="chip warn">${VALUE_KINDS.has(a.kind) ? "Wert fehlt" : "Stand fehlt"}</span>`}
      ${a.balance_known ? localLine(a.local_value) : ""}<small>${VALUE_KINDS.has(a.kind) ? (a.balance_known ? `Stand ${dShort(a.balance_date)}` : "") : `${a.tx_count} Buchungen`}</small></span></button></li>`;
  const points = (networth.history || []).map((h) => h.cents);
  const spark = points.length > 2 ? (() => {
    const lo = Math.min(...points), hi = Math.max(...points), span = hi - lo || 1;
    const xy = points.map((c, i) => `${(i / (points.length - 1) * 300).toFixed(1)},${(44 - (c - lo) / span * 40).toFixed(1)}`).join(" ");
    const first = networth.history[0];
    return html`<svg class="worth-spark" viewBox="0 0 300 48" preserveAspectRatio="none" role="img" aria-label="Verlauf des Vermögens"><polyline points="${xy}" /></svg>
      <p class="small muted">${money(points[points.length - 1] - points[0], { plus: true })} seit ${dFull(first.date)}</p>`;
  })() : "";
  const sambaPath = box.path && box.path.startsWith("/share/") ? "\\\\homeassistant.local\\share\\" + box.path.slice(7).replace(/\//g, "\\") : null;
  view.innerHTML = html`
    <div class="page-head"><h1>Konten</h1>
      <div class="actions" style="margin:0"><button class="btn small" id="a-import">${raw(ICON.file)}Datei importieren</button><button class="btn small" id="a-fg-check">Mit Finanzguru abgleichen</button>
      <button class="btn small" id="a-bank">${raw(ICON.bank)}Bank verbinden</button><button class="btn small" id="a-transfers">Umbuchungen</button></div></div>
    <div class="cols"><div>
      <section class="section" style="border-top:0">
        ${active.length ? html`<div class="worth"><span class="label">Nettovermögen</span><div class="big-amount">${known.length ? money(worth.total) : "–"}</div>
          ${worth.parts.length ? html`<p class="small muted">${worth.parts.map(([l, c]) => `${l} ${money(c)}`).join(" · ")}</p>` : ""}${spark}
          <details class="account-breakdown"><summary>Zusammensetzung</summary><ul class="list">${active.map((a) => html`<li class="row static"><span class="title">${a.name}</span>
            <span class="sub">${included.has(a.id) ? (a.balance_now < 0 ? "Abgezogen" : "Berücksichtigt") : a.kind === "taschengeld" ? "Taschengeld" : a.in_net_worth === 0 ? "Ausgeschlossen" : "Stand fehlt"}</span>
            <span class="amount">${a.balance_known ? money(a.balance_now) : "–"}</span></li>`)}</ul></details></div>` : ""}
        <div class="section-head account-view-tools"><h2>Kontengruppen</h2><div class="actions">
          <button type="button" class="btn small" data-account-layout="list" aria-pressed="${accountLayout === "list"}">Liste</button>
          <button type="button" class="btn small" data-account-layout="cards" aria-pressed="${accountLayout === "cards"}">Kacheln</button>
          <button type="button" class="btn small" id="a-category">Kontokategorie anlegen</button></div></div>
        ${active.length ? groupAccounts(active).map((group) => html`<section class="account-group"><h3>${group.title}</h3>
          <ul class="list account-${accountLayout}">${group.accounts.map(accountRow)}</ul></section>`)
          : html`<p class="muted">Noch keine Konten. Verbinde eine Bank oder importiere eine Datei.</p>`}
        ${accounts.some((a) => a.archived) ? html`<details class="account-breakdown"><summary>Archivierte Konten</summary><ul class="list">${accounts.filter((a) => a.archived).map(accountRow)}</ul></details>` : ""}
        <div class="actions"><button class="btn small" id="a-new">Konto ohne Import anlegen</button></div>
      </section>
      ${loanList && loanList.items.length ? raw(loansHtml(loanList)) : ""}
      ${hasPaypal ? html`<div id="pp-box"></div>` : ""}
      <section class="section">
        <div class="section-head"><h2>Eingangsordner</h2>${box.path ? html`<button class="link-btn" id="ib-scan">Jetzt prüfen</button>` : ""}</div>
        ${!box.path ? html`<p class="small muted">Ausgeschaltet. In der Konfiguration der App lässt sich unter „Eingangsordner“ ein Pfad eintragen.</p>`
          : html`<p class="small">Kontoauszug-Dateien, die in <code>${box.path}</code> landen, importiert Kassensturz innerhalb einer Minute${sambaPath ? html` – per Samba unter <code>${sambaPath}</code>` : ""}.
              Das Konto erkennt es an der IBAN oder am Format; beim ersten Mal fragt es nach.</p>
            ${box.files.length ? html`<ul class="list">${box.files.map((f) => html`<li class="row static" style="grid-template-columns:1fr auto">
              <span class="title">${f.filename}</span><span class="sub">${f.format ? f.format + ", " : ""}${f.count ? f.count + " Buchungen. " : ""}${f.message}</span>
              <span style="grid-row:1/span 2;grid-column:2;display:flex;gap:6px">${f.status === "pending" ? html`<button class="btn small primary" data-ib-assign="${f.filename}">Zuordnen</button>` : ""}
              <button class="btn small" data-ib-del="${f.filename}">Löschen</button></span></li>`)}</ul>` : ""}
            ${box.recent.length ? html`<p class="small muted">Zuletzt automatisch: ${box.recent.map((r) => `${r.filename} → ${r.account || "?"} (${r.added} neu)`).join("; ")}.</p>` : ""}`}
      </section>
    </div><div>
      <section class="section" style="border-top:0">
        <div class="section-head"><h2>Open Banking</h2>${eb.configured ? html`<button class="link-btn" id="eb-setup">Zugang ändern</button>` : ""}</div>
        ${eb.configured ? html`
          ${eb.sessions.length ? html`<ul class="list">${eb.sessions.map(ebRow)}</ul>` : html`<p class="small muted">Eingerichtet, aber noch keine Bank verbunden.</p>`}
          <div class="actions"><button class="btn small" id="eb-connect">${raw(ICON.bank)}Bank verbinden</button></div>`
          : ebPaused ? html`<p class="note">Der private Schlüssel von Enable Banking fehlt, etwa nach einer Wiederherstellung oder Neuinstallation. So lange ruft Kassensturz diese ${eb.sessions.length === 1 ? "Bank" : "Banken"} nicht ab. Die Freigaben bleiben bestehen.</p>
            <ul class="list">${eb.sessions.map(ebRow)}</ul>
            <div class="actions"><button class="btn small primary" id="eb-setup">Schlüssel hochladen</button></div>`
          : html`<p class="small muted">Umsätze automatisch über die offizielle EU-Schnittstelle abrufen – auch bei N26, Revolut und anderen Banken ohne FinTS. Über Enable Banking, für eigene Konten kostenlos.</p>
            <div class="actions"><button class="btn small primary" id="eb-setup">Open Banking einrichten</button></div>`}
      </section>
      ${prices.count ? html`<section class="section">
        <div class="section-head"><h2>Kurse</h2></div>
        <ul class="list"><li class="row static" style="grid-template-columns:1fr auto">
          <span class="title">${prices.count === 1 ? "1 Position" : `${prices.count} Positionen`} im Depot</span>
          <span class="sub">${prices.prices_at ? `Zuletzt ${dFull(prices.prices_at.slice(0, 10))} ${prices.prices_at.slice(11, 16)}` : "Noch nicht abgerufen"}, alle sechs Stunden automatisch</span>
          <span style="grid-row:1/span 2;grid-column:2"><button class="btn small primary" id="a-prices">${raw(ICON.sync)}Kurse abrufen</button></span></li></ul>
      </section>` : ""}
      <section class="section">
        <div class="section-head"><h2>Bankzugänge per FinTS</h2></div>
        ${!settings.product_id ? html`<p class="note">Für FinTS braucht Kassensturz eine Produkt-ID. Die Registrierung bei der Deutschen Kreditwirtschaft ist kostenlos:
          <a href="https://www.fints.org/de/hersteller/produktregistrierung" target="_blank" rel="noopener">fints.org</a>. Danach die ID in der Konfiguration der App eintragen.</p>` : ""}
        ${conns.length ? html`<ul class="list">${conns.map((c) => html`<li class="row static" style="grid-template-columns:1fr auto">
          <span class="title">${c.name}</span>
          <span class="sub">${c.last_sync ? `Zuletzt ${dFull(c.last_sync.slice(0, 10))} ${c.last_sync.slice(11, 16)}` : "Noch nicht abgerufen"}${c.has_pin ? (c.login_rejected ? ", automatischer Abruf angehalten" : ", täglich automatisch") : ""}${c.last_status && c.last_status !== "ok" ? html`<br><span style="color:var(--crit)">${c.last_status}</span>` : ""}</span>
          <span style="grid-row:1/span 2;grid-column:2;display:flex;gap:6px"><button class="btn small primary" data-sync="${c.id}">${raw(ICON.sync)}Abrufen</button>
          <button class="btn small" data-conn="${c.id}" aria-label="Bankzugang ${c.name} bearbeiten">Bearbeiten</button></span></li>`)}</ul>`
          : html`<p class="muted small">Noch kein FinTS-Zugang. Sparkassen, Volksbanken, ING, DKB, comdirect und viele andere unterstützen FinTS, Neobanken und PayPal nicht.</p>
            <div class="actions"><button class="btn small" id="fints-add">FinTS-Zugang hinzufügen</button></div>`}
      </section>
    </div></div>`.s;
  $("#a-import").onclick = () => pickImportFile();
  $("#a-fg-check").onclick = () => pickImportFile("compare");
  $("#a-bank").onclick = () => bankChooser(eb);
  $("#a-transfers").onclick = () => transfersSheet();
  $("#a-new").onclick = () => accountSheet(null);
  if ($("#a-prices")) $("#a-prices").onclick = (e) => fetchPrices(e.currentTarget);
  $("#a-category").onclick = () => openAccountCategorySheet(() => toast("Kontokategorie angelegt"));
  on(view, "[data-account-layout]", "click", (_event, button) => {
    if (button.dataset.accountLayout === accountLayout) return;
    setAccountLayout(button.dataset.accountLayout);
    for (const control of $$("[data-account-layout]", view)) control.setAttribute("aria-pressed", String(control === button));
    for (const list of $$(".account-group > ul", view)) list.className = `list account-${accountLayout}`;
  });
  if ($("#fints-add")) $("#fints-add").onclick = () => connectionSheet(null);
  if ($("#eb-setup")) $("#eb-setup").onclick = () => ebSetupSheet();
  if ($("#eb-connect")) $("#eb-connect").onclick = () => ebConnectSheet(null);
  if ($("#ib-scan")) $("#ib-scan").onclick = async () => {
    const r = await api("inbox/scan", { method: "POST" });
    toast(r.imported.length ? `${r.imported.length} ${r.imported.length === 1 ? "Datei" : "Dateien"} importiert` : r.pending ? "Nichts Neues – Dateien warten auf Zuordnung" : "Keine neuen Dateien");
    rerender();
  };
  on(view, "[data-acc]", "click", (_e, el) => accountSheet(accounts.find((a) => a.id === Number(el.dataset.acc))));
  if ($("#pp-box")) drawPaypal($("#pp-box"));
  if ($("#a-debts", view)) $("#a-debts", view).onclick = debtPlanSheet;
  on(view, "[data-loan]", "click", (_e, el) => loanSheet(accounts.find((a) => a.id === Number(el.dataset.loan))));
  on(view, "[data-conn]", "click", (_e, el) => connectionSheet(conns.find((c) => c.id === Number(el.dataset.conn))));
  on(view, "[data-sync]", "click", (_e, el) => syncSheet(conns.find((c) => c.id === Number(el.dataset.sync))));
  on(view, "[data-eb-sync]", "click", (_e, el) => ebSyncSheet(eb.sessions.find((s) => s.id === Number(el.dataset.ebSync))));
  on(view, "[data-eb-renew]", "click", (_e, el) => ebConnectSheet(eb.sessions.find((s) => s.id === Number(el.dataset.ebRenew))));
  on(view, "[data-eb-edit]", "click", (_e, el) => ebEditSheet(eb.sessions.find((s) => s.id === Number(el.dataset.ebEdit))));
  on(view, "[data-ib-assign]", "click", async (_e, el) => {
    try {
      const res = await api("inbox/analyze", { method: "POST", body: { filename: el.dataset.ibAssign } });
      if (res.kind === "finanzguru") finanzguruSheet(res); else importSheet(res);
    } catch (e) { toast(e.message, { error: true }); }
  });
  on(view, "[data-ib-del]", "click", (_e, el) => {
    if (el.dataset.armed) { api(`inbox/${encodeURIComponent(el.dataset.ibDel)}`, { method: "DELETE" }).then(() => { toast("Datei gelöscht"); rerender(); }); return; }
    el.dataset.armed = "1"; el.textContent = "Wirklich löschen?";
  });
}

export function bankChooser(eb) {
  const sh = openSheet(html`${sheetHead("Bank verbinden")}
    <div class="start-options" style="margin-top:8px">
      <button class="start-option" id="bc-eb">${raw(ICON.bank)}<div><strong>Open Banking</strong>
        <span>Offizielle EU-Schnittstelle über Enable Banking. Funktioniert auch mit N26, Revolut und anderen Banken ohne FinTS. Freigabe in der Banking-App, alle 90 bis 180 Tage erneuern.</span></div></button>
      <button class="start-option" id="bc-fints">${raw(ICON.sync)}<div><strong>FinTS</strong>
        <span>Direkt zur Bank, ohne Zwischendienst. Für Sparkassen, Volksbanken, ING, DKB, comdirect. Braucht eine kostenlose Produkt-ID.</span></div></button>
    </div>`.s);
  $("#bc-eb", sh.el).onclick = () => { sh.close(); eb.configured ? ebConnectSheet(null) : ebSetupSheet(); };
  $("#bc-fints", sh.el).onclick = () => { sh.close(); connectionSheet(null); };
}

export async function ebSetupSheet() {
  const eb = await api("eb");
  let pem = null;
  // Schlüssel fehlt, Banken sind aber verbunden: Dann geht es nur ums Wiederhochladen, nicht ums Einrichten.
  const restore = !eb.configured && eb.sessions.length > 0;
  const steps = html`<ol class="steps">
      <li>Auf <a href="https://enablebanking.com/sign-in/" target="_blank" rel="noopener">enablebanking.com</a> registrieren und im Control Panel unter „API applications“ eine neue App anlegen:
        Umgebung <strong>Production</strong>, Redirect-URL <code>${eb.redirect_url}</code>, Schlüssel im Browser erzeugen lassen. Der Browser lädt dabei eine .pem-Datei herunter.</li>
      <li>Bei der neuen App „Activate by linking accounts“ wählen und deine Konten einmal verknüpfen.</li>
      <li>App-ID und .pem-Datei hier eintragen.</li>
    </ol>`;
  const sh = openSheet(html`${sheetHead(restore ? "Schlüssel wieder hochladen" : "Open Banking einrichten")}
    ${restore ? html`<p class="small muted">Wähle die .pem-Datei aus, die du beim Einrichten bei Enable Banking heruntergeladen hast. Die Freigaben deiner Banken gelten weiter; danach ruft Kassensturz wieder täglich ab.</p>
      <details><summary class="link-btn">Die Datei ist nicht mehr da</summary>
        <p class="small muted">Dann legst du bei Enable Banking eine neue App mit neuem Schlüssel an und trägst hier die neue App-ID ein. Die Banken gibst du danach einmal neu frei.</p>${steps}</details>`
      : html`<p class="small muted">Kassensturz nutzt dafür Enable Banking, einen lizenzierten Kontoinformationsdienst. Für eigene Konten ist das kostenlos. Einmalig bei Enable Banking:</p>${steps}`}
    <label class="field"><span>App-ID</span><input class="input" id="eb-app" value="${eb.app_id}" placeholder="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee" autocomplete="off" spellcheck="false"></label>
    <label class="field"><span>Privater Schlüssel (.pem-Datei)</span><input type="file" id="eb-pem" accept=".pem,.key,.txt"></label>
    ${eb.has_key ? html`<p class="small muted" style="margin-top:-6px">Ein Schlüssel ist gespeichert. Nur auswählen, wenn du ihn ersetzen willst.</p>` : ""}
    <details><summary class="link-btn">Redirect-URL ändern</summary>
      <label class="field"><span>Muss genau so in der App bei Enable Banking stehen</span><input class="input" id="eb-redir" value="${eb.redirect_url}"></label></details>
    <p class="small muted">Der Schlüssel bleibt auf dem Home-Assistant-Gerät und ist von Backups ausgenommen. Nach einer Wiederherstellung lädst du ihn einfach neu hoch.</p>
    <div class="actions"><button class="btn primary" id="eb-save">Speichern und prüfen</button>${eb.configured ? html`<button class="btn danger" id="eb-del">Zugang entfernen</button>` : ""}</div>`.s);
  $("#eb-pem", sh.el).onchange = async (e) => { const f = e.target.files[0]; pem = f ? await f.text() : null; };
  $("#eb-save", sh.el).onclick = async () => {
    const btn = $("#eb-save", sh.el);
    btn.disabled = true;
    try {
      await api("eb/config", { method: "PUT", body: { app_id: $("#eb-app", sh.el).value, private_key: pem, redirect_url: $("#eb-redir", sh.el).value } });
      sh.close(); rerender();
      if (restore) toast("Schlüssel gespeichert. Mit „Abrufen“ holst du die Umsätze gleich nach"); else { toast("Open Banking ist eingerichtet"); ebConnectSheet(null); }
    } catch (e) { toast(e.message, { error: true }); btn.disabled = false; }
  };
  if ($("#eb-del", sh.el)) confirmButton($("#eb-del", sh.el), "Wirklich entfernen?", async () => { await api("eb/config", { method: "DELETE" }); sh.close(); rerender(); });
}

export const EB_COUNTRIES = [["DE", "Deutschland"], ["AT", "Österreich"], ["LU", "Luxemburg"], ["NL", "Niederlande"], ["BE", "Belgien"], ["FR", "Frankreich"],
  ["LT", "Litauen"], ["SE", "Schweden"], ["FI", "Finnland"], ["IE", "Irland"], ["ES", "Spanien"], ["IT", "Italien"]];

export function ebConnectSheet(renew) {
  const sh = openSheet("", { wide: true });
  let country = renew ? renew.aspsp_country : "DE";
  const busy = (title, text) => sh.set(html`${sheetHead(title)}<div class="progress"><div class="spinner"></div><span>${text}</span></div>`.s);
  const fail = (title, msg, retry) => {
    sh.set(html`${sheetHead(title)}<p>${msg}</p><div class="actions">${retry ? html`<button class="btn primary" id="eb-retry">Erneut versuchen</button>` : ""}<button class="btn" data-close>Schließen</button></div>`.s);
    if (retry) $("#eb-retry", sh.el).onclick = retry;
  };
  const pick = async () => {
    busy("Bank verbinden", "Lade Banken …");
    let banks;
    try { banks = await api("eb/aspsps?country=" + country); } catch (e) { fail("Bank verbinden", e.message, pick); return; }
    sh.set(html`${sheetHead("Bank verbinden")}
      <div class="filters"><select id="eb-country" aria-label="Land">${EB_COUNTRIES.map(([c, l]) => html`<option value="${c}" ${c === country ? raw("selected") : ""}>${l}</option>`)}</select>
        <label class="search">${raw(ICON.search)}<input id="eb-q" placeholder="Bank suchen" aria-label="Bank suchen" autofocus></label></div>
      <div class="cat-list" id="eb-banks" style="max-height:55vh">${banks.length ? banks.map((b) => html`<button data-bank="${b.name}">${b.name}${b.beta ? html` <span class="chip neutral">Beta</span>` : ""}</button>`) : html`<p class="muted small" style="padding:10px">Keine Banken für dieses Land.</p>`}</div>
      <p class="small muted">Nicht dabei? Manche Banken laufen unter dem Land, in dem sie ihren Sitz haben – PayPal etwa unter Luxemburg. Fehlt die Bank auch dort, bleibt der Datei-Import oder der Eingangsordner.</p>`.s);
    $("#eb-country", sh.el).onchange = (e) => { country = e.target.value; pick(); };
    $("#eb-q", sh.el).addEventListener("input", (e) => {
      const q = e.target.value.toLowerCase();
      $$("#eb-banks [data-bank]", sh.el).forEach((b) => { b.hidden = q && !b.textContent.toLowerCase().includes(q); });
    });
    on(sh.el, "[data-bank]", "click", (_e, el) => auth(el.dataset.bank));
  };
  const auth = async (name) => {
    busy(name, "Freigabe wird vorbereitet …");
    let a;
    try { a = await api("eb/auth", { method: "POST", body: { aspsp: name, country, renew_id: renew ? renew.id : null } }); }
    catch (e) { fail(name, e.message, () => auth(name)); return; }
    sh.set(html`${sheetHead(name + " freigeben")}
      <ol class="steps">
        <li>Bei der Bank anmelden und den Zugriff bestätigen.<div class="actions" style="margin-top:8px"><a class="btn primary" href="${a.url}" target="_blank" rel="noopener">Zur Bank</a></div></li>
        <li>Danach landest du auf der Seite von Enable Banking. Kopiere die komplette Adresse aus der Adresszeile des Browsers.</li>
        <li>Füge sie hier ein:
          <input class="input" id="eb-ret" placeholder="https://enablebanking.com/?code=…" style="width:100%;margin-top:6px" autocomplete="off" spellcheck="false">
          ${navigator.clipboard && navigator.clipboard.readText ? html`<button class="link-btn small" id="eb-paste" style="margin-top:6px">Aus der Zwischenablage einfügen</button>` : ""}</li>
      </ol>
      <p class="small muted">Die Freigabe gilt ${a.days} Tage. Rechtzeitig vorher erinnert Kassensturz dich ans Erneuern.</p>
      <div class="actions"><button class="btn primary" id="eb-done">Verbinden</button><button class="btn" data-close>Abbrechen</button></div>`.s);
    if ($("#eb-paste", sh.el)) $("#eb-paste", sh.el).onclick = async () => { try { $("#eb-ret", sh.el).value = await navigator.clipboard.readText(); } catch { toast("Zwischenablage nicht lesbar – bitte von Hand einfügen", { error: true }); } };
    $("#eb-done", sh.el).onclick = () => complete(name, $("#eb-ret", sh.el).value);
  };
  const complete = async (name, text) => {
    busy(name, "Konten werden verknüpft …");
    let r;
    try { r = await api("eb/complete", { method: "POST", body: { text } }); }
    catch (e) { fail(name, e.message, () => auth(name)); return; }
    const intro = html`<p>${r.accounts.length ? `Verknüpft: ${r.accounts.map((a) => a.name + (a.new ? " (neu)" : "")).join(", ")}.` : "Die Bank hat keine Konten freigegeben."}</p>`;
    pollJob(sh, r.job, name, intro);
  };
  if (renew) auth(renew.aspsp_name); else pick();
}

export function pollJob(sh, job, title, intro = "") {
  const step = async () => {
    if (!document.body.contains(sh.el)) return;
    try { job = await api(`jobs/${job.id}`); } catch (e) { sh.set(html`${sheetHead(title)}${intro}<p>${e.message}</p>`.s); return; }
    if (job.state === "running" || job.state === "waiting") {
      sh.set(html`${sheetHead(title)}${intro}<div class="progress"><div class="spinner"></div><span>${job.step}</span></div>`.s);
      setTimeout(step, 1000);
    } else if (job.state === "done") {
      const r = job.result || { accounts: [], added: 0 };
      sh.set(html`${sheetHead("Abruf fertig")}${intro}<p>${r.added ? `${r.added} neue Buchungen` : "Keine neuen Buchungen"}.</p>
        <ul class="list">${r.accounts.map((a) => html`<li class="row static"><span class="title">${a.name}</span><span class="amount">${a.added} neu</span></li>`)}</ul>
        <div class="actions"><button class="btn primary" data-close>Fertig</button></div>`.s);
      rerender();
    } else {
      sh.set(html`${sheetHead("Abruf fehlgeschlagen")}${intro}<p>${job.error || "Abgebrochen."}</p><div class="actions"><button class="btn" data-close>Schließen</button></div>`.s);
      rerender();
    }
  };
  step();
}

export async function ebSyncSheet(s) {
  const sh = openSheet(html`${sheetHead(s.aspsp_name)}<div class="progress"><div class="spinner"></div><span>Verbinde …</span></div>`.s);
  try { pollJob(sh, await api(`eb/sessions/${s.id}/sync`, { method: "POST" }), s.aspsp_name); }
  catch (e) { sh.set(html`${sheetHead(s.aspsp_name)}<p>${e.message}</p><div class="actions"><button class="btn" data-close>Schließen</button></div>`.s); }
}

export function ebEditSheet(s) {
  const sh = openSheet(html`${sheetHead(s.aspsp_name)}
    <dl class="facts">
      <dt>Konten</dt><dd>${s.accounts.map((a) => a.name).join(", ") || "keine"}</dd>
      <dt>Freigabe bis</dt><dd>${s.valid_until ? dFull(s.valid_until.slice(0, 10)) : "–"}${s.status === "expired" ? ", abgelaufen" : ""}</dd>
      <dt>Zuletzt abgerufen</dt><dd>${s.last_sync ? `${dFull(s.last_sync.slice(0, 10))} ${s.last_sync.slice(11, 16)}` : "noch nie"}</dd>
    </dl>
    <p class="small muted">Kassensturz ruft täglich zur eingestellten Uhrzeit automatisch ab. Banken erlauben ohne dich nur wenige Abrufe pro Tag.</p>
    <div class="actions"><button class="btn primary" id="ebe-sync">Jetzt abrufen</button><button class="btn" id="ebe-renew">Freigabe erneuern</button>
      <button class="btn danger" id="ebe-del">Verbindung trennen</button></div>`.s);
  $("#ebe-sync", sh.el).onclick = () => { sh.close(); ebSyncSheet(s); };
  $("#ebe-renew", sh.el).onclick = () => { sh.close(); ebConnectSheet(s); };
  confirmButton($("#ebe-del", sh.el), "Trennen? Konten und Buchungen bleiben", async () => {
    await api(`eb/sessions/${s.id}`, { method: "DELETE" }); sh.close(); toast("Verbindung getrennt"); rerender();
  });
}

// Dispo eines Girokontos in einem Satz: Rahmen, was noch geht, was das Minus kostet.
export function dispoLine(d) {
  const parts = [];
  if (d.limit_cents) parts.push(`Dispo ${money(d.limit_cents)}`);
  if (d.available_cents !== null && d.available_cents !== undefined) parts.push(d.over_cents ? `${money(d.over_cents)} über dem Rahmen` : `noch ${money(d.available_cents)} verfügbar`);
  if (d.used_cents && d.interest_month_cents) parts.push(`kostet etwa ${money(d.interest_month_cents)} Zinsen im Monat`);
  else if (d.used_cents && d.rate_milli === null) parts.push("Dispozins fehlt");
  return parts.join(" · ");
}

// Dispozins in Tausendstel Prozent: null für leer, undefined für etwas, das kein Zins von 0 bis 30 ist.
function parseOverdraftRate(text) {
  const value = text.trim().replace("%", "").trim();
  if (value === "") return null;
  const pct = Number(value.replace(",", "."));
  return pct >= 0 && pct <= 30 ? Math.round(pct * 1000) : undefined;
}

const LIMIT_SOURCE = {
  bank: "Kommt vom Bankabruf.",
  hand: "Von Hand eingetragen. Leeren, dann gilt beim nächsten Abruf wieder der Wert der Bank, falls sie einen liefert.",
};

// Treffer der Zinssuche. Titel, Zitat und Adresse stammen von fremden Seiten: html maskiert sie, Links nur mit https.
function rateResults(found) {
  const link = (url, label) => /^https:\/\//i.test(url || "") ? html`<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>` : label;
  const several = found.suggestions.length;
  return html`${found.suggestions.map((item) => html`<div class="alert info" style="display:block;cursor:default;margin:10px 0">
      <strong>${PCT.format(item.rate_milli / 1000)} %</strong> <span class="small muted">${link(item.url, item.domain)} · ${dFull(item.checked_on)}</span>
      <p class="small">„${item.quote}“</p><button type="button" class="btn small" data-rate="${item.rate_milli}">Übernehmen</button></div>`)}
    ${found.notice ? html`<p class="small muted">${found.notice}</p>` : ""}
    ${several ? "" : html`${found.links.map((item) => html`<p class="small">${link(item.url, item.title || item.domain)}</p>`)}
      ${found.search_url ? html`<p class="small">${link(found.search_url, "Selbst suchen")}</p>` : ""}`}`.s;
}

// Dispo-Rahmen und Dispozins eines Girokontos. Die Suche schlägt nur vor, gespeichert wird erst mit „Speichern“.
export function dispoSheet(a) {
  const limit = a.overdraft_cents || null;
  const rate = a.overdraft_rate_milli ?? null;
  const line = a.dispo && (a.dispo.limit_cents || a.dispo.used_cents) ? dispoLine(a.dispo) : "";
  const sh = openSheet(html`${sheetHead(`Dispo ${a.name}`)}
    ${line ? html`<p class="small muted">${line}</p>` : ""}
    <label class="field"><span>Dispo-Rahmen</span><input class="input" id="ds-limit" inputmode="decimal" value="${toInput(limit)}" placeholder="z. B. 2.000,00"></label>
    <p class="small muted" style="margin-top:-6px">${LIMIT_SOURCE[a.dispo && a.dispo.limit_source] || "Manche Banken liefern den Rahmen beim Abruf mit, sonst steht er im Kontoauszug."}</p>
    <label class="field"><span>Dispozins in % pro Jahr</span><input class="input" id="ds-rate" inputmode="decimal" value="${rate === null ? "" : PCT.format(rate / 1000)}" placeholder="z. B. 11,9"></label>
    <label class="field"><span>Bank</span><input class="input" id="ds-bank" value="${a.bank || ""}" maxlength="80" autocomplete="off"></label>
    <button type="button" class="btn small" id="ds-search">Zinssatz suchen</button>
    <p class="small muted" style="margin-top:6px">Gesucht wird nur nach dem Banknamen.</p>
    <div id="ds-found" aria-live="polite"></div>
    <div class="actions"><button class="btn primary" id="ds-save">Speichern</button></div>`.s);
  const search = $("#ds-search", sh.el);
  const found = $("#ds-found", sh.el);
  search.onclick = async () => {
    search.disabled = true;
    search.textContent = "Suche …";
    found.innerHTML = "";
    try {
      found.innerHTML = rateResults(await api(`accounts/${a.id}/overdraft-rate?bank=${encodeURIComponent($("#ds-bank", sh.el).value.trim())}`));
      on(found, "[data-rate]", "click", (_event, el) => {
        $("#ds-rate", sh.el).value = PCT.format(Number(el.dataset.rate) / 1000);
        toast("Eingetragen. Jetzt noch speichern.");
      });
    } catch (error) { toast(error.message, { error: true }); }
    finally { search.disabled = false; search.textContent = "Zinssatz suchen"; }
  };
  $("#ds-save", sh.el).onclick = async () => {
    const text = $("#ds-limit", sh.el).value.trim();
    const cents = text === "" ? null : parseMoney(text);
    if (text !== "" && cents === null) { fieldError($("#ds-limit", sh.el), "Bitte einen Betrag eintragen"); return; }
    const newRate = parseOverdraftRate($("#ds-rate", sh.el).value);
    if (newRate === undefined) { fieldError($("#ds-rate", sh.el), "Bitte eine Zahl zwischen 0 und 30 eintragen"); return; }
    const newLimit = Math.abs(cents || 0) || null;
    const body = {};
    if (newLimit !== limit) body.overdraft_cents = newLimit;
    if (newRate !== rate) body.overdraft_rate_milli = newRate;
    const save = $("#ds-save", sh.el);
    save.disabled = true;
    try {
      if (Object.keys(body).length) await api(`accounts/${a.id}`, { method: "PATCH", body });
      sh.close(); toast("Dispo gespeichert"); rerender();
    } catch (error) { toast(error.message, { error: true }); save.disabled = false; }
  };
}

// Prognose eines Girokontos zum Nachrechnen: woraus sich der Verlauf bis zum nächsten Gehalt zusammensetzt.
export async function accountForecastSheet(id) {
  let f;
  try { f = await api(`accounts/${id}/forecast`); } catch (e) { toast(e.message, { error: true }); return; }
  const a = f.account;
  if (!f.ready) {
    openSheet(html`${sheetHead(a.name)}<p>${f.reason}</p><div class="actions"><button class="btn" data-close>Schließen</button></div>`.s);
    return;
  }
  const shown = f.days.filter((d) => d.date <= f.until);
  const row = (label, cents, hint) => html`<dt>${label}</dt><dd><span class="num ${cents > 0 ? "pos" : ""}">${money(cents, { plus: cents > 0 })}</span>${hint ? html` <span class="small muted">${hint}</span>` : ""}</dd>`;
  const sh = openSheet(html`${sheetHead(`Prognose ${a.name}`)}
    <p class="small muted">Bis ${dShort(f.until)} (${f.period_label || "Zeitraum"}). ${f.note}</p>
    <dl class="facts">
      ${row("Kontostand heute", a.balance_cents)}
      ${row("Erwartete Einnahmen", f.income_cents)}
      ${row("Feste Zahlungen", f.fixed_out_cents)}
      ${row("Umbuchungen herein", f.transfers_in_cents)}
      ${row("Umbuchungen hinaus", f.transfers_out_cents)}
      ${row("Alltagsausgaben", f.everyday_cents, f.override_cents !== null && f.override_cents !== undefined ? `${money(f.override_cents)} im Monat, von Hand festgelegt` : `${money(f.daily_rate_cents)} am Tag${f.daily_saving_cents ? `, davon ${money(f.daily_saving_cents)} Sparen und Raten` : ""}`)}
      ${row("Stand am Ende", f.end_cents)}
      ${f.low ? html`<dt>Tiefster Stand</dt><dd>${money(f.low.cents)} am ${dShort(f.low.date)}</dd>` : ""}
      ${a.overdraft && a.overdraft.limit_cents ? html`<dt>Dispo-Rahmen</dt><dd>${money(a.overdraft.limit_cents)}</dd>` : ""}
    </dl>
    <h3>Alltagsausgaben dieses Kontos</h3>
    ${f.topup ? html`<p class="note">Dieses Konto füllst du von Hand auf, ein regelmäßiger Eingang fehlt. Deshalb rechnet die Prognose hier nur mit den festen Zahlungen, nicht mit Alltagsausgaben pro Tag. Soll doch ein Betrag zählen, trag ihn unter „Konto bearbeiten“ als Ausgaben im Monat ein.</p>` : ""}
    <p class="small muted">Alles ohne Verträge, Umbuchungen und große Einzelausgaben. ${f.everyday.explain || ""}${f.topup ? " Für dieses Konto nur zur Information." : ""}</p>
    ${f.everyday.categories.length ? html`<table class="map-table">${f.everyday.categories.map((c) => html`<tr><td>${c.name}</td><td class="num">${money(c.month_cents)} im Monat</td></tr>`)}</table>` : ""}
    ${(f.everyday.rare || []).length ? html`<h3>Vielleicht ein Jahresbeitrag</h3>
      <p class="small muted">Kam in sechs Monaten nur einmal und zählt deshalb nicht im Alltag. Als Vertrag steht die Zahlung an ihrem Tag in der Prognose.</p>
      <table class="map-table">${f.everyday.rare.map((r, i) => html`<tr><td>${r.name}<br><span class="small muted">${dShort(r.date)}</span></td><td class="num">${money(-r.cents)}</td><td><button class="btn small" data-rare="${i}">Als Vertrag, jährlich</button></td></tr>`)}</table>` : ""}
    <h3>Verlauf</h3>
    <table class="map-table">${shown.filter((d, i) => d.payments.length || i === shown.length - 1 || (f.low && d.date === f.low.date)).map((d) => html`<tr><td>${dShort(d.date)}</td><td>${d.payments.length ? d.payments.map((p) => `${p.name} ${money(p.amount_cents, { plus: p.amount_cents > 0 })}`).join(", ") : html`<span class="muted">nur Alltag</span>`}</td><td class="num ${d.balance_cents < 0 ? "neg" : ""}">${money(d.balance_cents)}</td></tr>`)}</table>
    <label class="check"><input type="checkbox" id="fc-warn" ${f.warn ? raw("checked") : ""}><span>Warnen, wenn dieses Konto nach der Prognose ins Minus rutscht</span></label>
    <div class="actions"><button class="btn" id="fc-tr">Umbuchungen</button><button class="btn" id="fc-edit">Konto bearbeiten</button><button class="btn" data-close>Schließen</button></div>`.s);
  $("#fc-warn", sh.el).onchange = async (e) => {
    try { await api(`accounts/${id}`, { method: "PATCH", body: { forecast_warn: e.target.checked ? 1 : 0 } }); toast("Gespeichert"); rerender(); }
    catch (err) { toast(err.message, { error: true }); }
  };
  on(sh.el, "[data-rare]", "click", async (_e, el) => {
    const r = f.everyday.rare[Number(el.dataset.rare)];
    try {
      await api("contracts", { method: "POST", body: { name: r.name, amount_cents: -r.cents, interval: "jährlich", next_due: r.next_due,
        account_id: r.account_id, category_id: r.category_id, match_pattern: r.name } });
    } catch (err) { toast(err.message, { error: true }); return; }
    toast(`${r.name} steht jetzt als jährlicher Vertrag in der Prognose.`);
    sh.close(); await rerender(); accountForecastSheet(id);
  });
  $("#fc-tr", sh.el).onclick = () => { sh.close(); transfersSheet(); };
  $("#fc-edit", sh.el).onclick = () => { const acc = store.accounts.find((x) => x.id === id); sh.close(); if (acc) accountSheet(acc); };
}

// Regelmäßige Umbuchungen zwischen eigenen Konten: von Hand anlegen, erkannte bestätigen oder ausschließen.
const INTERVALS = { 1: "monatlich", 3: "vierteljährlich", 6: "halbjährlich", 12: "jährlich" };
export async function transfersSheet() {
  let t;
  try { t = await api("transfers"); } catch (e) { toast(e.message, { error: true }); return; }
  const accs = store.accounts.filter((x) => !x.archived);
  const STATE = { counted: "zählt", confirmed: "bestätigt", excluded: "ausgeschlossen", replaced: "ersetzt durch eigene" };
  const opts = (sel) => accs.map((x) => html`<option value="${x.id}" ${x.id === sel ? raw("selected") : ""}>${x.name}</option>`);
  const sh = openSheet(html`${sheetHead("Regelmäßige Umbuchungen")}
    <p class="small muted">${t.text}</p>
    <h3>Eigene</h3>
    ${t.rules.length ? html`<ul class="list">${t.rules.map((r) => html`<li><div class="row"><span class="title">${r.source} → ${r.target}</span>
      <span class="sub">${INTERVALS[r.months]} am ${r.day}., ab ${dShort(r.start_on)}${r.end_on ? ` bis ${dShort(r.end_on)}` : ""}</span>
      <span class="amount">${money(r.cents)} <button class="btn small danger" data-tr-del="${r.id}">Entfernen</button></span></div></li>`)}</ul>` : html`<p class="muted">Noch keine.</p>`}
    <h3>Erkannt</h3>
    ${t.detected.length ? html`<ul class="list">${t.detected.map((d, i) => html`<li><div class="row"><span class="title">${d.source} → ${d.target}</span>
      <span class="sub">${money(d.cents)} um den ${d.day}., ${STATE[d.state] || d.state}</span>
      <span class="amount">${d.state === "counted" ? html`<button class="btn small" data-tr-ok="${i}">Bestätigen</button> <button class="btn small" data-tr-out="${i}">Ausschließen</button>`
        : d.state === "excluded" || d.state === "confirmed" ? html`<button class="btn small" data-tr-del="${d.rule_id}">${d.state === "excluded" ? "Wieder zählen" : "Bestätigung lösen"}</button>` : ""}</span></div></li>`)}</ul>`
      : html`<p class="muted">Kassensturz hat keine regelmäßige Umbuchung erkannt.</p>`}
    <h3>Neu</h3>
    <div class="field-row">
      <label class="field"><span>Von</span><select id="tr-src">${opts(null)}</select></label>
      <label class="field"><span>An</span><select id="tr-dst">${opts(accs[1] ? accs[1].id : null)}</select></label>
    </div>
    <div class="field-row">
      <label class="field"><span>Betrag</span><input class="input" id="tr-amt" inputmode="decimal" placeholder="z. B. 500,00"></label>
      <label class="field"><span>Am Tag</span><input class="input" id="tr-day" inputmode="numeric" value="1"></label>
      <label class="field"><span>Rhythmus</span><select id="tr-int">${Object.entries(INTERVALS).map(([k, l]) => html`<option value="${k}">${l}</option>`)}</select></label>
    </div>
    <div class="field-row">
      <label class="field"><span>Ab</span><input class="input" type="date" id="tr-start" value="${todayIso()}"></label>
      <label class="field"><span>Bis (optional)</span><input class="input" type="date" id="tr-end"></label>
    </div>
    <div class="actions"><button class="btn primary" id="tr-add">Anlegen</button><button class="btn" data-close>Schließen</button></div>`.s);
  const after = async (call, msg) => {
    try { await call(); } catch (e) { toast(e.message, { error: true }); return; }
    sh.close(); toast(msg); rerender(); transfersSheet();
  };
  on(sh.el, "[data-tr-del]", "click", (_e, el) => after(() => api(`transfers/${el.dataset.trDel}`, { method: "DELETE" }), "Entfernt"));
  on(sh.el, "[data-tr-out]", "click", (_e, el) => after(() => api("transfers/exclude", { method: "POST", body: { detected_key: t.detected[Number(el.dataset.trOut)].key } }), "Zählt nicht mehr"));
  on(sh.el, "[data-tr-ok]", "click", (_e, el) => {
    const d = t.detected[Number(el.dataset.trOk)];
    after(() => api("transfers", { method: "POST", body: { source_id: d.source_id, target_id: d.target_id, cents: d.cents, day: d.day, start_on: todayIso(), detected_key: d.key } }), "Bestätigt");
  });
  $("#tr-add", sh.el).onclick = () => after(() => api("transfers", { method: "POST", body: {
    source_id: Number($("#tr-src", sh.el).value), target_id: Number($("#tr-dst", sh.el).value),
    cents: Math.abs(parseMoney($("#tr-amt", sh.el).value) || 0), day: Number($("#tr-day", sh.el).value) || 1,
    months: Number($("#tr-int", sh.el).value), start_on: $("#tr-start", sh.el).value || todayIso(), end_on: $("#tr-end", sh.el).value || null } }), "Angelegt");
}

export function accountSheet(a) {
  const isNew = !a;
  a = a || { name: "", kind: "giro", iban: "", settlement_pattern: "", in_forecast: 1, archived: 0 };
  const credit = store.accounts.find((account) => !account.archived && account.loan_asset_id === a.id && a.id);
  // Woraus die Sparrate kommen kann: eigene Konten mit eingetragenem Wert, ohne Positionen.
  const sources = store.accounts.filter((x) => SAVING_SOURCE_KINDS.has(x.kind) && !x.archived && !x.holdings_count && x.id !== a.id);
  const sh = openSheet(html`${sheetHead(isNew ? "Konto anlegen" : a.name)}
    ${!isNew ? html`<div class="big-amount">${a.balance_known ? money(a.balance_now) : "Kontostand fehlt"}</div>
      <div class="actions" style="margin-top:0">${a.kind === "depot" || a.kind === "vl" ? html`<button class="btn small" id="ac-hold">Positionen${a.holdings_count ? ` (${a.holdings_count})` : ""}</button>` : ""}
      ${a.holdings_count ? "" : html`<button class="btn small" id="ac-bal">${a.kind === "kredit" ? "Restschuld eintragen" : VALUE_KINDS.has(a.kind) ? "Wert eintragen" : "Kontostand eintragen"}</button>`}
      ${a.kind === "giro" && a.in_forecast && a.balance_known ? html`<button class="btn small" id="ac-fc-view">Prognose</button>` : ""}
      ${a.kind === "giro" ? html`<button class="btn small" id="ac-dispo-open">Dispo</button>` : ""}
      ${a.kind === "kredit" ? html`<button class="btn small" id="ac-loan">Tilgungsplan</button>` : html`<a class="btn small" href="#/umsaetze?account=${a.id}" data-close>Buchungen ansehen</a>`}</div>
      ${a.dispo && (a.dispo.limit_cents || a.dispo.used_cents) ? html`<p class="small muted" style="margin:4px 0 10px">${dispoLine(a.dispo)}</p>` : ""}
      ${a.drift_cents ? html`<div class="alert warning" style="margin:10px 0"><div><strong>Kontostand passt nicht zu den Buchungen</strong>
        <p class="small">Die Bank zeigt seit ${dShort(a.drift_since)} ${money(Math.abs(a.drift_cents))} ${a.drift_cents > 0 ? "mehr" : "weniger"}, als die abgerufenen Buchungen erklären. Vermutlich fehlt eine Buchung oder ist doppelt. Der angezeigte Kontostand stammt von der Bank und stimmt; betroffen sind Auswertung und Budgets.</p>
        <button class="btn small" id="ac-drift">Geprüft, Hinweis ausblenden</button></div></div>` : ""}` : ""}
    <label class="field"><span>Name</span><input class="input" id="ac-name" value="${a.name}" ${isNew ? raw("autofocus") : ""}></label>
    <div class="field-row">
      <label class="field"><span>Art</span><select id="ac-kind">${Object.entries(KIND_LABEL).map(([k, l]) => html`<option value="${k}" ${k === a.kind ? raw("selected") : ""}>${l}</option>`)}</select></label>
      <label class="field"><span>IBAN</span><input class="input" id="ac-iban" value="${a.iban || ""}" autocomplete="off"></label>
    </div>
    <div class="account-editor">
      <div class="field-row">
        <label class="field"><span>Kontokategorie</span><select id="ac-category"><option value="">Automatisch nach Kontoart</option>
          ${a.account_category_id ? html`<option value="${a.account_category_id}" selected>${a.account_category_name}</option>` : ""}</select></label>
        <button type="button" class="link-btn" id="ac-category-new">Kontokategorie anlegen</button>
      </div>
      <div class="account-image-controls">
        <div id="ac-preview">${accountAvatar(a)}</div>
        <label class="field"><span>Kontosymbol</span><select id="ac-icon"><option value="">Automatisch</option>
          ${Object.entries(ACCOUNT_ICONS).map(([key, [label]]) => html`<option value="${key}" ${key === a.account_icon ? raw("selected") : ""}>${label}</option>`)}</select></label>
      </div>
      <label class="field"><span>Kontobild (PNG, JPG oder WebP, bis 256 KB)</span><input type="file" id="ac-image" accept="image/png,image/jpeg,image/webp"></label>
      <button type="button" class="link-btn" id="ac-image-remove" ${a.account_image_revision ? "" : raw("hidden")}>Bild entfernen</button>
      <label class="check" id="ac-worth-row" ${a.kind === "taschengeld" ? raw("hidden") : ""}><input type="checkbox" id="ac-worth" ${a.in_net_worth !== 0 ? raw("checked") : ""}><span>Im Nettovermögen berücksichtigen</span></label>
      ${credit ? html`<p class="small muted">Verknüpfter Kredit ${credit.name}${credit.balance_known ? html` · ${money(credit.balance_now)}` : ""}</p>` : ""}
    </div>
    <label class="field"><span>Abbuchungen auf anderen Konten, die dieses Konto ausgleichen</span>
      <input class="input" id="ac-settle" value="${a.settlement_pattern || ""}" placeholder="z. B. paypal oder american express"></label>
    <p class="small muted" style="margin-top:-6px">Solche Abbuchungen gelten als Umbuchung, damit Einkäufe nicht doppelt zählen. Mehrere Begriffe mit Komma trennen.</p>
    <label class="field" id="ac-due-field" ${MATURING_KINDS.has(a.kind) ? "" : raw("hidden")}><span id="ac-due-label">${a.kind === "kredit" ? "Läuft bis" : "Fällig am"}</span>
      <input class="input" type="date" id="ac-due" value="${a.matures_on || ""}"></label>
    <div id="ac-loan-terms" ${a.kind === "kredit" ? "" : raw("hidden")}>
      <div class="field-row">
        <label class="field"><span>Sollzins in % pro Jahr</span><input class="input" id="ac-rate" inputmode="decimal" value="${a.loan_rate_milli === null || a.loan_rate_milli === undefined ? "" : PCT.format(a.loan_rate_milli / 1000)}" placeholder="z. B. 3,49"></label>
        <label class="field"><span>Monatsrate</span><input class="input" id="ac-pay" inputmode="decimal" value="${toInput(a.loan_payment_cents)}" placeholder="z. B. 350,00"></label>
      </div>
      <label class="field" id="ac-asset-row"><span>Sachwert dahinter</span><select id="ac-asset"><option value="">keiner</option>${store.accounts.filter((x) => (x.kind === "fahrzeug" || x.kind === "immobilie") && !x.archived).map((x) => html`<option value="${x.id}" ${x.id === a.loan_asset_id ? raw("selected") : ""}>${x.name}</option>`)}</select></label>
      <div class="field-row">
        <label class="field"><span>Kreditbetrag</span><input class="input" id="ac-amount" inputmode="decimal" value="${toInput(a.loan_amount_cents)}" placeholder="z. B. 24.000,00"></label>
        <label class="field"><span>Kreditbeginn</span><input class="input" type="date" id="ac-start" value="${a.loan_start || ""}"></label>
        <label class="field"><span>Anzahlung</span><input class="input" id="ac-down" inputmode="decimal" value="${toInput(a.loan_down_cents)}" placeholder="optional"></label>
      </div>
      <p class="small muted" style="margin-top:-6px">Mit Zins und Rate rechnet Kassensturz den Tilgungsplan: Restschuld, Enddatum, Zinsen und was eine Sondertilgung bringt. Mit Kreditbetrag und Beginn reicht das sogar ohne eingetragene Restschuld.</p>
    </div>
    <div id="ac-dispo" ${a.kind === "giro" ? "" : raw("hidden")}>
      ${!isNew && a.kind === "giro" ? "" : html`<div class="field-row">
        <label class="field"><span>Dispo-Rahmen</span><input class="input" id="ac-od" inputmode="decimal" value="${toInput(a.overdraft_cents)}" placeholder="z. B. 2.000,00"></label>
        <label class="field"><span>Dispozins in % pro Jahr</span><input class="input" id="ac-od-rate" inputmode="decimal" value="${a.overdraft_rate_milli === null || a.overdraft_rate_milli === undefined ? "" : PCT.format(a.overdraft_rate_milli / 1000)}" placeholder="z. B. 11,9"></label>
      </div>
      <p class="small muted" style="margin-top:-6px">Steht im Kontoauszug oder im Online-Banking. Kassensturz zeigt dann, was bis zum Ende des Rahmens noch geht, was das Minus im Monat ungefähr kostet, und warnt, wenn das Konto nach der Prognose bis zum nächsten Gehalt ins Minus oder über den Rahmen rutscht.</p>`}
      <label class="field"><span>Ausgaben im Monat für die Prognose (leer: aus den Buchungen)</span><input class="input" id="ac-od-every" inputmode="decimal" value="${a.everyday_override_cents === null || a.everyday_override_cents === undefined ? "" : toInput(a.everyday_override_cents)}" placeholder="automatisch"></label>
      <p class="small muted" style="margin-top:-6px">Für Konten, deren Ausgaben die Automatik nicht trifft, etwa ein Verrechnungskonto, das du von Hand auffüllst: 0 heißt keine Ausgaben.</p>
      <label class="check"><input type="checkbox" id="ac-od-warn" ${a.forecast_warn === 0 ? "" : raw("checked")}><span>Warnen, wenn das Konto nach der Prognose ins Minus rutscht</span></label>
    </div>
    <div id="ac-saving" ${SAVING_KINDS.has(a.kind) ? "" : raw("hidden")}>
      <div class="field-row">
        <label class="field"><span>Sparrate im Monat</span><input class="input" id="ac-save-rate" inputmode="decimal" value="${toInput(a.saving_cents)}" placeholder="z. B. 40,00"></label>
        <label class="field"><span>Nächste Einzahlung am</span><input class="input" type="date" id="ac-save-next" value="${a.saving_next || ""}"></label>
      </div>
      ${sources.length ? html`<label class="field"><span>Kommt aus</span><select id="ac-save-from"><option value="">von außen (Girokonto, Arbeitgeber)</option>${sources.map((x) => html`<option value="${x.id}" ${x.id === a.saving_from ? raw("selected") : ""}>${x.name}</option>`)}</select></label>
      <p class="small muted" style="margin-top:-6px">Liegt das Geld schon beim Broker, wähl das Konto hier aus: Sein Wert sinkt am Termin um die Sparrate.</p>` : ""}
      <p class="small muted" style="margin-top:-6px">Am Termin wächst der Wert um die Sparrate, danach jeden Monat am selben Tag, vom Monatsletzten aus immer am Monatsletzten. Ohne Datum beginnt VL zum Monatsende (sie kommt mit dem Gehalt), ein Depot am Ersten des nächsten Monats. Kurs, Zinsen und Zulagen kennt Kassensturz nicht: Trag ab und zu den echten Wert ein, die nächste Einzahlung kommt obendrauf. Kontostand und Prognose ändert die Sparrate nicht.</p>
    </div>
    <div id="ac-loss" ${a.kind === "fahrzeug" || a.kind === "immobilie" ? "" : raw("hidden")}>
      <label class="field"><span>Beschreibung für die Marktwert-Schätzung</span><input class="input" id="ac-details" value="${a.asset_details || ""}" placeholder="z. B. VW Golf 8, Baujahr 2022, 35.000 km oder Wohnung, 80 m², Krefeld"></label>
      <label class="field"><span>Wertverlust in % pro Jahr (negativ: Wertsteigerung)</span><input class="input" id="ac-loss-pct" inputmode="decimal" value="${a.depreciation_milli ? PCT.format(a.depreciation_milli / 1000) : ""}" placeholder="z. B. 15"></label>
      <p class="small muted" style="margin-top:-6px">Der Wert sinkt jeden Monat um ein Zwölftel davon (bei negativem Wert steigt er), gerechnet vom zuletzt eingetragenen Wert. Ein neu eingetragener Wert gilt, auch eine Marktwert-Schätzung; leer heißt keine Änderung von selbst.</p>
    </div>
    <div id="ac-local" ${a.kind === "immobilie" ? "" : raw("hidden")}>
      <label class="field"><span>Landeswährung (für Immobilien im Ausland)</span><select id="ac-currency"><option value="">nur Euro</option>${Object.entries(LOCAL_CURRENCIES).map(([code, name]) => html`<option value="${code}" ${code === a.local_currency ? raw("selected") : ""}>${name} (${code})</option>`)}</select></label>
      <p class="small muted" style="margin-top:-6px">Unter dem Euro-Wert steht dann der umgerechnete Betrag mit dem Tag des Wechselkurses. Gerechnet wird weiter in Euro.</p>
    </div>
    <div id="ac-pocket" ${a.kind === "taschengeld" ? "" : raw("hidden")}>
      <div class="field-row">
        <label class="field"><span>Taschengeld je Termin</span><input class="input" id="ac-allow" inputmode="decimal" value="${toInput(a.allowance_cents)}" placeholder="z. B. 5,00"></label>
        <label class="field"><span>Rhythmus</span><select id="ac-allow-int"><option value="week" ${a.allowance_interval === "week" ? raw("selected") : ""}>jede Woche</option><option value="month" ${a.allowance_interval !== "week" ? raw("selected") : ""}>jeden Monat</option></select></label>
      </div>
      <p class="small muted" style="margin-top:-6px">${a.allowance_next ? `Nächste Gutschrift am ${dFull(a.allowance_next)}. ` : "Die erste Gutschrift kommt sofort, danach im gewählten Rhythmus. "}Ausgaben trägst du von Hand ein. Das Konto zählt nicht zum Vermögen und nicht zur Prognose. Wähle unten unter „Gehört“ das Kind.</p>
    </div>
    <label class="check" id="ac-fc-row" style="${a.kind === "taschengeld" ? "display:none" : ""}"><input type="checkbox" id="ac-fc" ${a.in_forecast ? raw("checked") : ""}><span>Zählt zum Kontostand und zur Prognose</span></label>
    ${store.persons.length ? html`<label class="field"><span>Gehört</span><select id="ac-owner"><option value="">Allen gemeinsam</option>${store.persons.map((p) => html`<option value="${p.id}" ${p.id === a.owner_person_id ? raw("selected") : ""}>${p.name}</option>`)}</select></label>
    <p class="small muted" style="margin-top:-6px">Ein eigenes Konto sieht in der App nur diese Person, ein gemeinsames sehen alle. Hier in der Weboberfläche bleibt alles sichtbar.</p>` : ""}
    ${!isNew ? html`<label class="check"><input type="checkbox" id="ac-arch" ${a.archived ? raw("checked") : ""}><span>Archivieren – Buchungen bleiben erhalten, fließen aber nicht mehr ein</span></label>` : ""}
    <div class="actions"><button class="btn primary" id="ac-save">${isNew ? "Anlegen" : "Speichern"}</button>
      ${!isNew ? html`<button class="btn danger" id="ac-del">Konto löschen</button>` : ""}</div>`.s);
  const categorySelect = $("#ac-category", sh.el);
  const addCategory = (category) => {
    if (![...categorySelect.options].some((option) => option.value === String(category.id))) {
      categorySelect.add(new Option(category.name, category.id));
    }
  };
  api("account-categories").then(({ items }) => items.forEach(addCategory)).catch((error) => toast(error.message, { error: true }));
  $("#ac-category-new", sh.el).onclick = () => openAccountCategorySheet((category) => {
    addCategory(category);
    categorySelect.value = category.id;
  });
  const imageField = $("#ac-image", sh.el);
  const removeImage = $("#ac-image-remove", sh.el);
  const save = $("#ac-save", sh.el);
  let newImage;
  let imageRead = 0;
  const refreshAvatar = () => {
    const preview = { ...a, kind: $("#ac-kind", sh.el).value, account_icon: $("#ac-icon", sh.el).value };
    $("#ac-preview", sh.el).innerHTML = accountAvatar(preview, newImage === null ? "" : newImage).s;
    removeImage.hidden = !(newImage || (newImage === undefined && a.account_image_revision));
  };
  $("#ac-icon", sh.el).onchange = refreshAvatar;
  imageField.onchange = async () => {
    if (!imageField.files.length) return;
    const read = ++imageRead;
    save.disabled = true;
    try {
      const selected = await readAccountImage(imageField.files[0]);
      if (read !== imageRead) return;
      newImage = selected;
      refreshAvatar();
    } catch (error) {
      if (read === imageRead) { imageField.value = ""; toast(error.message, { error: true }); }
    } finally { if (read === imageRead) save.disabled = false; }
  };
  removeImage.onclick = () => {
    ++imageRead;
    imageField.value = "";
    newImage = null;
    refreshAvatar();
    save.disabled = false;
  };
  save.onclick = async () => {
    const body = { name: $("#ac-name", sh.el).value.trim(), kind: $("#ac-kind", sh.el).value, iban: $("#ac-iban", sh.el).value.trim(),
      settlement_pattern: $("#ac-settle", sh.el).value.trim(), in_forecast: $("#ac-fc", sh.el).checked ? 1 : 0 };
    body.account_category_id = Number(categorySelect.value) || null;
    body.account_icon = $("#ac-icon", sh.el).value || null;
    if (body.kind !== "taschengeld") body.in_net_worth = $("#ac-worth", sh.el).checked;
    if (newImage !== undefined) body.account_image = newImage === null ? null : newImage.split(",", 2)[1];
    body.matures_on = MATURING_KINDS.has(body.kind) ? $("#ac-due", sh.el).value : "";
    if ($("#ac-owner", sh.el)) body.owner_person_id = Number($("#ac-owner", sh.el).value) || null;
    if (body.kind === "taschengeld") {
      body.allowance_cents = Math.abs(parseMoney($("#ac-allow", sh.el).value) || 0) || null;
      body.allowance_interval = $("#ac-allow-int", sh.el).value;
    }
    if (SAVING_KINDS.has(body.kind)) {
      body.saving_cents = Math.abs(parseMoney($("#ac-save-rate", sh.el).value) || 0) || null;
      body.saving_next = $("#ac-save-next", sh.el).value;
      if ($("#ac-save-from", sh.el)) body.saving_from = Number($("#ac-save-from", sh.el).value) || null;
    }
    if (body.kind === "fahrzeug" || body.kind === "immobilie") {
      const loss = $("#ac-loss-pct", sh.el).value.trim().replace("%", "").trim();
      const pct = loss === "" ? null : Number(loss.replace(",", "."));
      if (pct !== null && !(pct >= -20 && pct <= 50)) { toast("Erlaubt sind −20 bis 50 % im Jahr"); return; }
      body.depreciation_milli = pct ? Math.round(pct * 1000) : null;
      body.asset_details = $("#ac-details", sh.el).value.trim() || null;
    }
    if (body.kind === "immobilie") body.local_currency = $("#ac-currency", sh.el).value || null;
    if (!isNew) body.archived = $("#ac-arch", sh.el).checked ? 1 : 0;
    if (body.kind === "giro") {
      // Ein bestehendes Girokonto hat dafür sein eigenes Blatt (dispoSheet).
      if ($("#ac-od", sh.el)) {
        const odRate = parseOverdraftRate($("#ac-od-rate", sh.el).value);
        if (odRate === undefined) { toast("Der Dispozins ist keine Zahl zwischen 0 und 30"); return; }
        body.overdraft_rate_milli = odRate;
        body.overdraft_cents = Math.abs(parseMoney($("#ac-od", sh.el).value) || 0) || null;
      }
      body.forecast_warn = $("#ac-od-warn", sh.el).checked ? 1 : 0;
      const every = $("#ac-od-every", sh.el).value.trim();
      body.everyday_override_cents = every === "" ? null : Math.abs(parseMoney(every) || 0);
    }
    if (body.kind === "kredit") {
      const rate = $("#ac-rate", sh.el).value.trim().replace("%", "").trim();
      const pct = rate === "" ? null : Number(rate.replace(",", "."));
      if (pct !== null && !(pct >= 0 && pct <= 30)) { toast("Der Sollzins ist keine Zahl zwischen 0 und 30"); return; }
      body.loan_rate_milli = pct === null ? null : Math.round(pct * 1000);
      body.loan_payment_cents = Math.abs(parseMoney($("#ac-pay", sh.el).value) || 0) || null;
      body.loan_amount_cents = Math.abs(parseMoney($("#ac-amount", sh.el).value) || 0) || null;
      body.loan_start = $("#ac-start", sh.el).value || null;
      body.loan_down_cents = Math.abs(parseMoney($("#ac-down", sh.el).value) || 0) || null;
      body.loan_asset_id = Number($("#ac-asset", sh.el).value) || null;
    }
    try {
      save.disabled = true;
      imageField.disabled = true;
      removeImage.disabled = true;
      if (isNew) await api("accounts", { method: "POST", body }); else await api(`accounts/${a.id}`, { method: "PATCH", body });
      sh.close(); toast("Konto gespeichert"); rerender();
    } catch (e) { toast(e.message, { error: true }); }
    finally { save.disabled = false; imageField.disabled = false; removeImage.disabled = false; }
  };
  if ($("#ac-dispo-open", sh.el)) $("#ac-dispo-open", sh.el).onclick = () => { sh.close(); dispoSheet(a); };
  if ($("#ac-fc-view", sh.el)) $("#ac-fc-view", sh.el).onclick = () => { sh.close(); accountForecastSheet(a.id); };
  $("#ac-kind", sh.el).onchange = (e) => {
    const kind = e.target.value;
    if (isNew || (SAVINGS_KINDS.has(kind) && !SAVINGS_KINDS.has(a.kind))) $("#ac-fc", sh.el).checked = !SAVINGS_KINDS.has(kind);
    $("#ac-due-field", sh.el).hidden = !MATURING_KINDS.has(kind);
    $("#ac-pocket", sh.el).hidden = kind !== "taschengeld";
    $("#ac-saving", sh.el).hidden = !SAVING_KINDS.has(kind);
    $("#ac-loss", sh.el).hidden = kind !== "fahrzeug" && kind !== "immobilie";
    $("#ac-local", sh.el).hidden = kind !== "immobilie";
    $("#ac-asset-row", sh.el).hidden = kind !== "kredit";
    $("#ac-loan-terms", sh.el).hidden = kind !== "kredit";
    $("#ac-dispo", sh.el).hidden = kind !== "giro";
    $("#ac-fc-row", sh.el).style.display = kind === "taschengeld" ? "none" : "";
    $("#ac-worth-row", sh.el).hidden = kind === "taschengeld";
    refreshAvatar();
    $("#ac-due-label", sh.el).textContent = kind === "kredit" ? "Läuft bis" : "Fällig am";
  };
  if ($("#ac-bal", sh.el)) $("#ac-bal", sh.el).onclick = () => { sh.close(); balanceSheet(a); };
  if ($("#ac-loan", sh.el)) $("#ac-loan", sh.el).onclick = () => { sh.close(); loanSheet(a); };
  if ($("#ac-hold", sh.el)) $("#ac-hold", sh.el).onclick = () => { sh.close(); holdingsSheet(a); };
  if ($("#ac-drift", sh.el)) $("#ac-drift", sh.el).onclick = async () => {
    await api(`accounts/${a.id}/balance-check/reset`, { method: "POST" }); sh.close(); toast("Hinweis ausgeblendet"); rerender();
  };
  if ($("#ac-del", sh.el)) confirmButton($("#ac-del", sh.el), `Wirklich ${a.tx_count} Buchungen löschen?`, async () => {
    await api(`accounts/${a.id}`, { method: "DELETE" }); sh.close(); toast("Konto gelöscht"); rerender();
  });
}

// Abgleich mit den gebuchten Raten seit der eingetragenen Restschuld.
export function bookedHtml(p) {
  const b = p.booked;
  if (!b || !b.expected) return "";
  const months = (list) => list.map((m) => fmtMonth.format(D(m + "-15"))).join(", ");
  const to = b.counterparty ? ` an ${b.counterparty}` : "";
  const other = b.other && b.other.length ? ` Weitere Zahlungen${to}: ${b.other.map((o) => `${money(o.cents)} am ${dFull(o.date)}`).join(", ")}. War das eine Sondertilgung, trag die Restschuld neu ein.` : "";
  if (!b.count) return html`<p class="small muted">Keine Abbuchung über genau ${money(p.payment_cents)} gefunden. Die Schätzung nimmt an, dass jede Rate gezahlt wurde; kommt sie von einem Konto, das Kassensturz nicht kennt, passt das.</p>`.s;
  if (!b.missing.length) return html`<p class="small">✓ Alle ${b.expected} ${b.expected === 1 ? "Rate" : "Raten"} seit dem Eintrag sind gebucht${to}.${other}</p>`.s;
  return html`<div class="alert warning" style="display:block;cursor:default;margin:10px 0"><strong>${b.missing.length === 1 ? "Eine Rate fehlt" : `${b.missing.length} Raten fehlen`}</strong>
    <p class="small">Für ${months(b.missing)} ist keine Abbuchung über ${money(p.payment_cents)}${to} gebucht. Nach den gebuchten Raten wären es heute ${money(-b.rest_cents)} statt ${money(-p.today_cents)}.${other}</p></div>`.s;
}

// Alle Kredite auf einen Blick, wie in der App: Restschuld, Raten im Monat, schuldenfrei, je Kredit der Fortschritt.
export function loansHtml(l) {
  const row = (i) => {
    const pct = i.start_cents && i.paid_off_cents !== null ? Math.min(100, Math.round(i.paid_off_cents / Math.abs(i.start_cents) * 100)) : null;
    const facts = [i.payment_cents ? `${money(i.payment_cents)} im Monat` : "Rate fehlt",
      i.end_date ? `fertig ${fmtMonth.format(D(i.end_date))}` : "", i.payee ? `an ${i.payee}` : "Rate nicht verknüpft"].filter(Boolean).join(", ");
    return html`<li><button class="row" data-loan="${i.id}">
      <span class="title">${i.name}${i.missing_rates ? html` <span class="chip warn">${i.missing_rates === 1 ? "1 Rate fehlt" : `${i.missing_rates} Raten fehlen`}</span>` : ""}${!i.ready ? html` <span class="chip neutral">Angaben fehlen</span>` : ""}</span>
      <span class="sub">${facts}${pct !== null ? html`<span class="meter" style="display:block;margin-top:8px"><span class="fill" style="width:${pct}%"></span></span>` : ""}</span>
      <span class="amount">${i.rest_cents !== null ? money(-Math.abs(i.rest_cents)) : "–"}<small>${pct !== null ? `${pct} % getilgt` : ""}</small></span></button></li>`;
  };
  return html`<section class="section">
    <div class="section-head"><h2>Kredite</h2><button class="link-btn" id="a-debts">Schuldenplan</button></div>
    <p class="small muted">Restschuld ${money(-Math.abs(l.rest_cents))}${l.payment_cents ? `, zusammen ${money(l.payment_cents)} Raten im Monat` : ""}${l.interest_cents ? `, noch ${money(l.interest_cents)} Zinsen` : ""}${l.debt_free_on ? `, schuldenfrei ${fmtMonth.format(D(l.debt_free_on))}` : ""}.</p>
    <ul class="list">${l.items.map(row)}</ul></section>`.s;
}

// Wohin die Rate geht: Jede Abbuchung an diesen Empfänger zählt als Rate des Kredits.
async function payeeSheet(a, current) {
  let data;
  try { data = await api(`accounts/${a.id}/loan/payees`); } catch (err) { toast(err.message, { error: true }); return; }
  const sh = openSheet(html`${sheetHead(`Rate von ${a.name}`)}
    <p class="small muted">Wähl, an wen die Rate abgebucht wird. Jede Abbuchung an diesen Empfänger zählt dann als Rate, auch wenn der Betrag mal abweicht. Oben stehen Empfänger, die genau die Monatsrate bekommen haben.</p>
    ${data.items.length ? html`<ul class="list">${data.items.map((i) => html`<li><button class="row" data-payee-tx="${i.transaction_id}">
      <span class="title">${i.counterparty}${i.matches ? html` <span class="chip">passt zur Rate</span>` : ""}</span>
      <span class="sub">${i.count === 1 ? "1 Abbuchung" : `${i.count} Abbuchungen`} in 120 Tagen, zuletzt ${dShort(i.last_date)}</span>
      <span class="amount">${money(-i.last_cents)}</span></button></li>`)}</ul>`
      : html`<p class="muted">In den letzten 120 Tagen gibt es keine Abbuchung mit Empfänger.</p>`}
    ${current ? html`<div class="actions"><button class="btn" id="py-clear">Verknüpfung lösen</button></div>` : ""}`.s);
  const save = async (txId) => {
    try { await api(`accounts/${a.id}/loan/payee`, { method: "PUT", body: { transaction_id: txId } }); }
    catch (err) { toast(err.message, { error: true }); return; }
    sh.close(); toast(txId === null ? "Verknüpfung gelöst" : "Rate verknüpft"); loanSheet(a);
  };
  on(sh.el, "[data-payee-tx]", "click", (_e, el) => save(Number(el.dataset.payeeTx)));
  if ($("#py-clear", sh.el)) $("#py-clear", sh.el).onclick = () => save(null);
}

// Tilgungsplan eines Kredits: Restschuld heute, Enddatum, Zinsen, Sondertilgung, Plan je Jahr.
export async function loanSheet(a) {
  let p;
  try { p = await api(`accounts/${a.id}/loan`); } catch (err) { toast(err.message, { error: true }); return; }
  const need = { rate: "den Sollzins", payment: "die Monatsrate", balance: "die Restschuld" };
  const span = (n) => (n >= 12 ? `${Math.floor(n / 12)} ${Math.floor(n / 12) === 1 ? "Jahr" : "Jahre"}${n % 12 ? ` und ${n % 12} ${n % 12 === 1 ? "Monat" : "Monate"}` : ""}` : `${n} ${n === 1 ? "Monat" : "Monate"}`);
  const body = !p.ready
    ? html`<p class="muted">Für den Tilgungsplan fehlt noch: ${p.missing.map((m) => need[m]).join(", ")}. ${p.missing.includes("balance") ? "Die Restschuld trägst du über „Restschuld eintragen“ ein, " : ""}Zins und Rate stehen in den Angaben des Kontos.</p>
      <div class="actions"><button class="btn primary" id="ln-edit">Angaben ergänzen</button></div>`
    : !p.covers_interest
      ? html`<div class="big-amount">${money(-p.today_cents)}</div>
        <div class="alert critical"><div><strong>Die Rate deckt die Zinsen nicht</strong><p class="small">Im Monat fallen ${money(p.first_interest_cents)} Zinsen an, die Rate beträgt ${money(p.payment_cents)}. So wächst die Schuld. Prüfe Zins und Rate.</p></div></div>
        <div class="actions"><button class="btn primary" id="ln-edit">Angaben ändern</button></div>`
      : html`<div class="big-amount">${money(-p.today_cents)}</div>
        <p class="small muted">${p.months_since_entry ? `Geschätzt. Eingetragen waren ${money(p.entered_cents)} am ${dFull(p.entered_on)}, seitdem ${p.months_since_entry} ${p.months_since_entry === 1 ? "Rate" : "Raten"}.` : `Restschuld, eingetragen am ${dFull(p.entered_on)}.`}</p>
        ${raw(bookedHtml(p))}
        <dl class="facts">
          <dt>Sollzins</dt><dd>${PCT.format(p.rate_milli / 1000)} % pro Jahr</dd>
          <dt>Monatsrate</dt><dd>${money(p.payment_cents)}, davon zurzeit ${money(p.first_interest_cents)} Zinsen</dd>
          <dt>Fertig</dt><dd>${p.done ? `${fmtMonth.format(D(p.end_date))}, in ${span(p.months)}` : "in mehr als 60 Jahren"}</dd>
          <dt>Noch Zinsen</dt><dd>${money(p.interest_cents)}${p.done ? `, zusammen noch ${money(p.total_cents)}` : ""}</dd>
        </dl>
        ${p.end_differs ? html`<p class="small muted">Am Konto steht „läuft bis ${dFull(p.matures_on)}“. Nach Zins und Rate wäre der Kredit ${fmtMonth.format(D(p.end_date))} getilgt. Bleibt am Ende der Laufzeit eine Restschuld, ist das die Schlussrate oder die Anschlussfinanzierung.</p>` : ""}
        <h3 style="margin-top:18px">Sondertilgung</h3>
        <form class="afford" id="ln-extra-form"><input class="input" id="ln-extra" inputmode="decimal" placeholder="Betrag in Euro" aria-label="Sondertilgung in Euro"><button class="btn" type="submit">Rechnen</button></form>
        <div id="ln-extra-out" aria-live="polite"></div>
        ${p.years.length ? html`<h3 style="margin-top:18px">Plan je Jahr</h3>
          <table class="plan"><thead><tr><th>Jahr</th><th>Gezahlt</th><th>davon Zinsen</th><th>Rest am Ende</th></tr></thead>
          <tbody>${p.years.slice(0, 40).map((y) => html`<tr><td>${y.year}</td><td>${money(y.paid_cents)}</td><td>${money(y.interest_cents)}</td><td>${money(y.rest_cents)}</td></tr>`)}</tbody></table>` : ""}
        <p class="small muted">Gerechnet mit monatlicher Verrechnung und gleichbleibendem Zins. Die Bank rechnet taggenau; verbindlich ist ihr Auszug.</p>
        <div class="actions">${p.months_since_entry ? html`<button class="btn primary" id="ln-take">Geschätzte Restschuld übernehmen</button>` : ""}<button class="btn" id="ln-bal">Restschuld eintragen</button><button class="btn" id="ln-edit">Angaben ändern</button></div>`;
  const payee = html`<p class="small" style="margin-top:14px">Rate geht an: <strong>${p.payee || "noch nicht verknüpft"}</strong>
    <button class="link-btn" id="ln-payee">${p.payee ? "Ändern" : "Empfänger wählen"}</button></p>`;
  const sh = openSheet(html`${sheetHead(`Tilgungsplan ${a.name}`)}${body}${payee}`.s);
  $("#ln-payee", sh.el).onclick = () => { sh.close(); payeeSheet(a, p.payee); };
  $("#ln-edit", sh.el).onclick = () => { sh.close(); accountSheet(a); };
  if ($("#ln-bal", sh.el)) $("#ln-bal", sh.el).onclick = () => { sh.close(); balanceSheet(a); };
  if ($("#ln-take", sh.el)) $("#ln-take", sh.el).onclick = async () => {
    try { await api(`accounts/${a.id}/balance`, { method: "POST", body: { balance_cents: p.today_cents, date: todayIso() } }); sh.close(); toast("Restschuld übernommen"); rerender(); }
    catch (err) { toast(err.message, { error: true }); }
  };
  if ($("#ln-extra-form", sh.el)) $("#ln-extra-form", sh.el).onsubmit = async (e) => {
    e.preventDefault();
    const cents = Math.abs(parseMoney($("#ln-extra", sh.el).value) || 0);
    if (!cents) { fieldError($("#ln-extra", sh.el), "Bitte einen Betrag eintragen"); return; }
    try {
      const x = (await api(`accounts/${a.id}/loan?extra_cents=${cents}`)).extra;
      $("#ln-extra-out", sh.el).innerHTML = html`<div class="alert" style="margin-top:10px;display:block;cursor:default"><strong>${money(x.cents)} heute getilgt</strong>
        <p class="small">${x.months ? `Fertig ${fmtMonth.format(D(x.end_date))}${x.months_saved ? `, ${span(x.months_saved)} früher` : ", zur selben Zeit"}.` : "Damit wäre der Kredit sofort getilgt."} Du sparst ${money(x.interest_saved_cents)} Zinsen. Ob und wie viel du ohne Gebühr sondertilgen darfst, steht im Vertrag.</p></div>`.s;
    } catch (err) { toast(err.message, { error: true }); }
  };
}

export function balanceSheet(a) {
  const value = VALUE_KINDS.has(a.kind);
  const debt = a.kind === "kredit";
  const word = debt ? "Restschuld" : value ? "Wert" : "Kontostand";
  const sh = openSheet(html`${sheetHead(`${word} ${a.name}`)}
    <p class="small muted">${debt ? "Trag ein, wie viel du heute noch schuldest. Die Restschuld zählt im Vermögen als Minus. Jeder Eintrag bleibt erhalten, so siehst du, wie der Kredit schrumpft."
      : value ? "Trag den aktuellen Wert ein. Jeder Eintrag bleibt erhalten, so siehst du die Entwicklung."
      : "Trag den Stand ein, den deine Bank für heute anzeigt. Für Kreditkarten den offenen Betrag als Minus. Spätere Buchungen werden dazugerechnet."}</p>
    <div class="field-row">
      <label class="field"><span>${word}</span><input class="input" id="bal-amt" inputmode="decimal" value="${a.balance_known ? toInput(debt ? Math.abs(a.balance_now) : a.balance_now) : ""}" autofocus></label>
      <label class="field"><span>Stand vom</span><input class="input" type="date" id="bal-date" value="${todayIso()}"></label>
    </div>
    <div class="actions"><button class="btn primary" id="bal-save">Speichern</button></div>`.s);
  $("#bal-save", sh.el).onclick = async () => {
    const cents = parseMoney($("#bal-amt", sh.el).value);
    if (cents === null) { fieldError($("#bal-amt", sh.el), "Bitte einen Betrag eintragen"); return; }
    await api(`accounts/${a.id}/balance`, { method: "POST", body: { balance_cents: cents, date: $("#bal-date", sh.el).value } });
    sh.close(); toast(`${word} gespeichert`); rerender();
  };
}

/* ------------------------------------------------------------------ Depot-Positionen */
const QTY = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 8 });
const PRICE = new Intl.NumberFormat("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 6 });
const parseQty = (text) => {
  const t = String(text || "").trim().replace(/\./g, "").replace(",", ".");
  const n = Number(t);
  return t && Number.isFinite(n) && n > 0 ? n : null;
};

// Kurse aller Positionen mit Kurs aus dem Netz holen; der Knopf ist so lange gesperrt. true, wenn es geklappt hat.
export async function fetchPrices(button) {
  button.disabled = true;
  try {
    const r = await api("holdings/prices", { method: "POST" });
    toast(r.failed ? `${r.updated} Kurse geholt, ${r.failed} nicht` : r.updated === 1 ? "1 Kurs geholt" : `${r.updated} Kurse geholt`);
  } catch (e) { toast(e.message, { error: true }); button.disabled = false; return false; }
  rerender();
  return true;
}

export async function holdingsSheet(a) {
  const sh = openSheet(html`${sheetHead(`Positionen ${a.name}`)}<div class="progress"><div class="spinner"></div><span>Lade …</span></div>`.s);
  let data;
  try { data = await api(`accounts/${a.id}/holdings`); } catch (e) { sh.set(html`${sheetHead(`Positionen ${a.name}`)}<p>${e.message}</p>`.s); return; }
  const manual = data.items.some((i) => i.source === "hand" || i.source === "datei");
  sh.set(html`${sheetHead(`Positionen ${a.name}`)}
    <div class="big-amount">${money(data.total_cents)}</div>
    ${data.gain_cents !== null ? html`<p class="small ${data.gain_cents < 0 ? "" : "pos"}" style="margin-top:-6px">${money(data.gain_cents, { plus: true })} gegenüber Einstand ${money(data.cost_cents)}</p>` : ""}
    ${data.items.length ? html`<ul class="list">${data.items.map((i) => html`<li class="row ${i.source === "hand" ? "" : "static"}" data-hid="${i.id}">
        <span class="title">${i.name}</span><span class="sub">${QTY.format(i.quantity)} ${i.kind === "krypto" ? "" : "Stück"}${i.price ? ` × ${PRICE.format(i.price)} €` : ""}${i.price_date ? ` · ${dShort(i.price_date)}` : ""}${i.source === "bank" ? " · von der Bank" : i.source === "datei" ? " · aus dem Export" : ""}${i.error ? ` · ${i.error}` : ""}</span>
        <span class="amount">${i.value_cents === null ? "–" : money(i.value_cents)}${i.gain_cents !== null ? html`<small>${money(i.gain_cents, { plus: true })}</small>` : ""}</span></li>`)}</ul>`
      : html`<p class="small muted">Noch keine Positionen. Bei einem Depot mit FinTS-Abruf kommen sie mit dem nächsten Bankabruf. Sonst trag sie hier ein: Wertpapier oder Kryptowährung suchen, Stückzahl angeben. Den Kurs holt Kassensturz dann alle paar Stunden aus dem Netz (Yahoo Finance, CoinGecko); dabei gehen nur die Kürzel hinaus, keine Stückzahlen oder Beträge.</p>`}
    ${data.prices_at ? html`<p class="small muted">Kurse zuletzt geholt: ${dShort(data.prices_at.slice(0, 10))}, ${data.prices_at.slice(11, 16)} Uhr</p>` : ""}
    <div class="actions"><button class="btn primary" id="ho-add">Position hinzufügen</button>
      ${manual ? html`<button class="btn" id="ho-prices">Kurse jetzt holen</button>` : ""}</div>`.s);
  $("#ho-add", sh.el).onclick = () => { sh.close(); holdingSheet(a, null); };
  if ($("#ho-prices", sh.el)) $("#ho-prices", sh.el).onclick = async (e) => {
    if (await fetchPrices(e.currentTarget)) { sh.close(); holdingsSheet(a); }
  };
  on(sh.el, "[data-hid]", "click", (_e, row) => {
    const item = data.items.find((i) => i.id === Number(row.dataset.hid));
    if (item && item.source === "hand") { sh.close(); holdingSheet(a, item); }
  });
}

function holdingSheet(a, item) {
  const isNew = !item;
  let picked = null;
  const sh = openSheet(html`${sheetHead(isNew ? "Position hinzufügen" : item.name)}
    ${isNew ? html`<div class="field-row">
        <label class="field"><span>Art</span><select id="ho-kind"><option value="wertpapier">Aktie, ETF, Fonds</option><option value="krypto">Kryptowährung</option></select></label>
        <label class="field"><span>Suche</span><input class="input" id="ho-q" placeholder="ISIN, WKN oder Name" autofocus></label>
      </div>
      <div class="actions" style="margin-top:0"><button class="btn small" id="ho-search">Suchen</button></div>
      <ul class="list" id="ho-hits"></ul>
      <p class="small" id="ho-picked"></p>` : html`<p class="small muted">${item.isin || item.symbol}</p>`}
    <div class="field-row">
      <label class="field"><span>Stückzahl</span><input class="input" id="ho-qty" inputmode="decimal" value="${isNew ? "" : QTY.format(item.quantity).replace(/\./g, "")}"></label>
      <label class="field"><span>Einstand gesamt (optional)</span><input class="input" id="ho-cost" inputmode="decimal" value="${isNew ? "" : toInput(item.cost_cents)}" placeholder="z. B. 2.500,00"></label>
    </div>
    <p class="small muted" style="margin-top:-6px">Mit dem Einstand zeigt Kassensturz Gewinn oder Verlust der Position.</p>
    <div class="actions"><button class="btn primary" id="ho-save">${isNew ? "Hinzufügen" : "Speichern"}</button>
      ${!isNew ? html`<button class="btn danger" id="ho-del">Position löschen</button>` : ""}</div>`.s);
  const search = async () => {
    const q = $("#ho-q", sh.el).value.trim();
    if (q.length < 2) { fieldError($("#ho-q", sh.el), "Mindestens zwei Zeichen"); return; }
    $("#ho-hits", sh.el).innerHTML = html`<li class="row static"><span class="title">Suche …</span></li>`.s;
    try {
      const r = await api(`holdings/search?kind=${$("#ho-kind", sh.el).value}&q=${encodeURIComponent(q)}`);
      $("#ho-hits", sh.el).innerHTML = r.items.length ? r.items.map((h, n) => html`<li class="row" data-n="${n}"><span class="title">${h.name}</span><span class="sub">${h.code}${h.exchange ? ` · ${h.exchange}` : ""}</span></li>`.s).join("")
        : html`<li class="row static"><span class="title">Nichts gefunden</span></li>`.s;
      on($("#ho-hits", sh.el), "[data-n]", "click", (_e, row) => {
        picked = r.items[Number(row.dataset.n)];
        $("#ho-hits", sh.el).innerHTML = "";
        $("#ho-picked", sh.el).textContent = `Gewählt: ${picked.name} (${picked.code}${picked.exchange ? `, ${picked.exchange}` : ""})`;
        $("#ho-qty", sh.el).focus();
      });
    } catch (e) { $("#ho-hits", sh.el).innerHTML = ""; toast(e.message, { error: true }); }
  };
  if (isNew) {
    $("#ho-search", sh.el).onclick = search;
    $("#ho-q", sh.el).onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); search(); } };
    $("#ho-kind", sh.el).onchange = () => { picked = null; $("#ho-picked", sh.el).textContent = ""; $("#ho-hits", sh.el).innerHTML = ""; };
  }
  $("#ho-save", sh.el).onclick = async () => {
    const quantity = parseQty($("#ho-qty", sh.el).value);
    if (quantity === null) { fieldError($("#ho-qty", sh.el), "Bitte eine Stückzahl größer als 0"); return; }
    const costText = $("#ho-cost", sh.el).value.trim();
    const cost_cents = costText ? Math.abs(parseMoney(costText) || 0) || null : null;
    try {
      if (isNew) {
        if (!picked) { fieldError($("#ho-q", sh.el), "Bitte erst suchen und einen Treffer wählen"); return; }
        await api(`accounts/${a.id}/holdings`, { method: "POST", body: { kind: $("#ho-kind", sh.el).value, symbol: picked.symbol, isin: picked.isin, name: picked.name, quantity, cost_cents } });
      } else {
        await api(`holdings/${item.id}`, { method: "PATCH", body: { quantity, cost_cents } });
      }
      sh.close(); toast("Position gespeichert"); rerender(); holdingsSheet(a);
    } catch (e) { toast(e.message, { error: true }); }
  };
  if ($("#ho-del", sh.el)) confirmButton($("#ho-del", sh.el), "Wirklich löschen?", async () => {
    await api(`holdings/${item.id}`, { method: "DELETE" }); sh.close(); toast("Position gelöscht"); rerender(); holdingsSheet(a);
  });
}
