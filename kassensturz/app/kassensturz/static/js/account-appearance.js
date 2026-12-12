import { $, GROUP_LABEL, ICON, api, html, openSheet, raw, sheetHead, toast } from "./core.js";
import { readPreference, writePreference } from "./theme.js";

export const ACCOUNT_ICONS = {
  wallet: ["Portemonnaie", "M3 6h17v13H3z M15 10h6v5h-6z M3 6l12-3v3"],
  bank: ["Bank"],
  card: ["Kreditkarte", "M3 5h18v14H3z M3 9h18 M6 15h4"],
  savings: ["Sparschwein", "M6 9a5 5 0 0 1 4-2l3-3v3h3l3 3h2v5h-3l-1 4h-3v-2H8v2H5v-4l-2-2v-3h3z M16 11h.01"],
  depot: ["Diagramm", "M4 3v17h17 M7 14l4-4 4 2 5-6"],
  home: ["Haus", "M3 11l9-8 9 8 M5 10v10h14V10 M10 20v-6h4v6"],
  car: ["Auto", "M4 10l2-5h12l2 5 M3 10h18v7H3z M5 17v2m14-2v2 M6 13h2m8 0h2"],
  cash: ["Bargeld", "M3 6h18v12H3z M3 10a4 4 0 0 0 4-4m14 4a4 4 0 0 1-4-4 M3 14a4 4 0 0 1 4 4m14-4a4 4 0 0 0-4 4 M12 11v2"],
};
const DEFAULT_ICONS = { giro: "bank", tagesgeld: "savings", sparkonto: "savings", festgeld: "savings", vl: "savings", depot: "depot", immobilie: "home", fahrzeug: "car", kredit: "bank", kreditkarte: "card", bargeld: "cash" };
const LAYOUT_KEY = "kassensturz.kontenansicht";
export let accountLayout = readPreference(LAYOUT_KEY) === "cards" ? "cards" : "list";

export function setAccountLayout(layout) {
  accountLayout = layout;
  writePreference(LAYOUT_KEY, layout);
}

export function accountAvatar(account, imageUrl) {
  const key = account.account_icon || DEFAULT_ICONS[account.kind] || "wallet";
  const path = ACCOUNT_ICONS[key]?.[1];
  const symbol = path ? html`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>` : raw(ICON.bank);
  const url = imageUrl ?? (account.account_image_revision ? `api/accounts/${account.id}/image?v=${account.account_image_revision}` : "");
  return html`<span class="account-avatar" aria-hidden="true">${symbol}${url ? html`<img src="${url}" alt="" decoding="async">` : ""}</span>`;
}

export function groupAccounts(accounts) {
  const builtIn = { ...GROUP_LABEL, taschengeld: "Taschengeld", sonstige: "Weitere Konten" };
  const groups = new Map(Object.entries(builtIn).map(([key, title]) => [key, { title, accounts: [] }]));
  for (const account of accounts) {
    const key = account.account_category_name ? `category-${account.account_category_id}` : (Object.hasOwn(builtIn, account.group) ? account.group : "sonstige");
    if (!groups.has(key)) groups.set(key, { title: account.account_category_name, accounts: [] });
    groups.get(key).accounts.push(account);
  }
  return [...groups.values()].filter((group) => group.accounts.length);
}

export function openAccountCategorySheet(onCreated) {
  const sheet = openSheet(html`${sheetHead("Kontokategorie anlegen")}
    <form><label class="field"><span>Name</span><input class="input" name="name" maxlength="48" required autofocus></label>
    <div class="actions"><button class="btn primary" type="submit">Anlegen</button></div></form>`.s);
  $("form", sheet.el).onsubmit = async (event) => {
    event.preventDefault();
    const name = $("[name=name]", sheet.el).value.trim();
    if (!name) return;
    const button = $("[type=submit]", sheet.el);
    button.disabled = true;
    try {
      const category = await api("account-categories", { method: "POST", body: { name } });
      sheet.close();
      onCreated(category);
    } catch (error) {
      toast(error.message, { error: true });
    } finally { button.disabled = false; }
  };
}

export function readAccountImage(file) {
  if (!file || file.size > 256 * 1024 || !["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
    return Promise.reject(new Error("Wähle ein PNG-, JPG- oder WebP-Bild bis 256 KB."));
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("Das Bild konnte nicht gelesen werden."));
    reader.readAsDataURL(file);
  });
}
