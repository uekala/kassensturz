"""SQLite-Speicher. Eine Verbindung, durch ein Lock serialisiert – für einen Haushalt völlig ausreichend."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(os.environ.get("KASSENSTURZ_DATA", "/data"))

# Einkommensregeln. Leer: Verhalten wie bisher. Höchstens ein Hauptgehalt.
_SALARY_RULES = (
    "CREATE TABLE IF NOT EXISTS salary_rules("
    "id INTEGER PRIMARY KEY, name TEXT NOT NULL, account_id INTEGER, payer TEXT, keyword TEXT, "
    "min_cents INTEGER NOT NULL DEFAULT 0, expected_day INTEGER, expected_cents INTEGER, "
    "is_primary INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, created TEXT);"
    "CREATE UNIQUE INDEX IF NOT EXISTS salary_rules_one_primary ON salary_rules(is_primary) "
    "WHERE is_primary = 1;"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS connections(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  blz TEXT NOT NULL,
  login TEXT NOT NULL,
  customer_id TEXT,
  server TEXT NOT NULL,
  tan_mechanism TEXT,
  tan_medium TEXT,
  client_state BLOB,
  history_days INTEGER DEFAULT 365,
  last_sync TEXT,
  last_status TEXT,
  created TEXT
);

CREATE TABLE IF NOT EXISTS accounts(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'giro',
  iban TEXT,
  bank TEXT,
  connection_id INTEGER,
  fints_ref TEXT,
  currency TEXT DEFAULT 'EUR',
  balance_cents INTEGER,
  balance_date TEXT,
  settlement_pattern TEXT,
  in_forecast INTEGER DEFAULT 1,
  archived INTEGER DEFAULT 0,
  demo INTEGER DEFAULT 0,
  sort INTEGER DEFAULT 0,
  created TEXT
);

CREATE TABLE IF NOT EXISTS account_categories(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  name_key TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS account_images(
  account_id INTEGER PRIMARY KEY,
  content_type TEXT NOT NULL,
  data BLOB NOT NULL,
  revision TEXT NOT NULL
);

-- Wer zum Haushalt gehört. Ein Konto gehört einer Person oder allen (owner_person_id leer).
CREATE TABLE IF NOT EXISTS persons(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  color TEXT,
  sort INTEGER DEFAULT 0,
  created TEXT
);

-- Geteilte Ausgabe: wer welchen Teil einer Buchung trägt. Gezahlt hat, wem das Konto gehört.
CREATE TABLE IF NOT EXISTS tx_shares(
  tx_id INTEGER NOT NULL,
  person_id INTEGER NOT NULL,
  cents INTEGER NOT NULL,
  PRIMARY KEY(tx_id, person_id)
);
CREATE INDEX IF NOT EXISTS tx_shares_person ON tx_shares(person_id);

-- Eigenes Monatsbudget einer Person für eine Kategorie; zählt nur ihre eigenen Konten.
CREATE TABLE IF NOT EXISTS person_budgets(
  person_id INTEGER NOT NULL,
  category_id INTEGER NOT NULL,
  cents INTEGER NOT NULL,
  PRIMARY KEY(person_id, category_id)
);

-- Ausgleichszahlung zwischen zwei Personen, von Hand eingetragen.
CREATE TABLE IF NOT EXISTS settlements(
  id INTEGER PRIMARY KEY,
  from_person_id INTEGER NOT NULL,
  to_person_id INTEGER NOT NULL,
  cents INTEGER NOT NULL,
  on_date TEXT NOT NULL,
  note TEXT,
  created TEXT
);

CREATE TABLE IF NOT EXISTS categories(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  parent_id INTEGER,
  kind TEXT NOT NULL DEFAULT 'expense',
  color TEXT,
  budget_cents INTEGER,
  sort INTEGER DEFAULT 0,
  builtin_key TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS transactions(
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL,
  booking_date TEXT NOT NULL,
  value_date TEXT,
  amount_cents INTEGER NOT NULL,
  currency TEXT DEFAULT 'EUR',
  counterparty TEXT,
  counterparty_iban TEXT,
  purpose TEXT,
  booking_text TEXT,
  creditor_id TEXT,
  mandate_ref TEXT,
  end_to_end TEXT,
  category_id INTEGER,
  category_locked INTEGER DEFAULT 0,
  rule_ref TEXT,
  is_transfer INTEGER DEFAULT 0,
  contract_key TEXT,
  note TEXT,
  source TEXT,
  import_id INTEGER,
  hash TEXT,
  created TEXT
);
CREATE INDEX IF NOT EXISTS tx_account_date ON transactions(account_id, booking_date);
CREATE INDEX IF NOT EXISTS tx_date ON transactions(booking_date);
CREATE INDEX IF NOT EXISTS tx_hash ON transactions(account_id, hash);

CREATE TABLE IF NOT EXISTS splits(
  id INTEGER PRIMARY KEY,
  tx_id INTEGER NOT NULL,
  amount_cents INTEGER NOT NULL,
  category_id INTEGER,
  note TEXT
);
CREATE INDEX IF NOT EXISTS splits_tx ON splits(tx_id);

CREATE TABLE IF NOT EXISTS rules(
  id INTEGER PRIMARY KEY,
  pattern TEXT NOT NULL,
  field TEXT NOT NULL DEFAULT 'any',
  sign TEXT NOT NULL DEFAULT 'any',
  category_id INTEGER,
  mark_transfer INTEGER DEFAULT 0,
  priority INTEGER DEFAULT 100,
  enabled INTEGER DEFAULT 1,
  created TEXT
);

-- Was Kassensturz aus deinen Korrekturen gelernt hat: Empfänger → Kategorie.
CREATE TABLE IF NOT EXISTS learned_categories(
  id INTEGER PRIMARY KEY,
  key TEXT NOT NULL,
  sign TEXT NOT NULL,
  label TEXT,
  category_id INTEGER NOT NULL,
  updated TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS learned_categories_key ON learned_categories(key, sign);

-- Kategorie je Artikel auf Kassenbons; category_id 0: bleibt bei der Kategorie der Buchung
CREATE TABLE IF NOT EXISTS receipt_items(
  key TEXT PRIMARY KEY,
  category_id INTEGER NOT NULL,
  updated TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contracts(
  key TEXT PRIMARY KEY,
  name TEXT,
  counterparty TEXT,
  kind TEXT DEFAULT 'expense',
  interval TEXT,
  amount_cents INTEGER,
  prev_amount_cents INTEGER,
  first_date TEXT,
  last_date TEXT,
  next_due TEXT,
  count INTEGER DEFAULT 0,
  category_id INTEGER,
  account_id INTEGER,
  status TEXT DEFAULT 'detected',
  active INTEGER DEFAULT 1,
  manual INTEGER DEFAULT 0,
  match_pattern TEXT,
  customer_no TEXT,
  provider_address TEXT,
  provider_email TEXT,
  contract_end TEXT,
  notice_months INTEGER,
  cancelled_on TEXT,
  cancel_effective TEXT,
  notes TEXT,
  price_change_ack INTEGER,
  updated TEXT
);

CREATE TABLE IF NOT EXISTS provider_contacts(
  provider_key TEXT PRIMARY KEY,
  provider_name TEXT NOT NULL,
  email TEXT,
  postal_address TEXT,
  cancellation_url TEXT,
  contact_url TEXT,
  status TEXT NOT NULL DEFAULT 'unverified',
  checked_at TEXT,
  notes TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_contact_sources(
  id INTEGER PRIMARY KEY,
  provider_key TEXT NOT NULL,
  source_type TEXT NOT NULL DEFAULT 'official',
  title TEXT NOT NULL,
  url TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  excerpt TEXT,
  UNIQUE(provider_key, url)
);
CREATE INDEX IF NOT EXISTS provider_sources_provider ON provider_contact_sources(provider_key);

CREATE TABLE IF NOT EXISTS cancellation_events(
  id INTEGER PRIMARY KEY,
  contract_key TEXT NOT NULL,
  provider_key TEXT NOT NULL,
  mode TEXT NOT NULL DEFAULT 'ordinary',
  status TEXT NOT NULL DEFAULT 'prepared',
  prepared_at TEXT NOT NULL,
  handed_off_at TEXT,
  user_confirmed_sent_at TEXT,
  notes TEXT
);
CREATE INDEX IF NOT EXISTS cancellation_events_contract ON cancellation_events(contract_key, prepared_at);

CREATE TABLE IF NOT EXISTS imports(
  id INTEGER PRIMARY KEY,
  account_id INTEGER,
  source TEXT,
  filename TEXT,
  created TEXT,
  added INTEGER,
  skipped INTEGER
);

CREATE TABLE IF NOT EXISTS csv_profiles(
  signature TEXT PRIMARY KEY,
  mapping TEXT,
  account_id INTEGER,
  updated TEXT
);

-- Werte von Depots und anderen Konten ohne Buchungen, einer je Tag.
CREATE TABLE IF NOT EXISTS valuations(
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL,
  on_date TEXT NOT NULL,
  value_cents INTEGER NOT NULL,
  created TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS valuations_day ON valuations(account_id, on_date);

-- Wechselkurse für die Anzeige in Landeswährung: Einheiten je Euro und Tag des Kurses, siehe landeswaehrung.py.
-- tried_at ist der letzte Versuch, failed = 1 heißt, er ist gescheitert und der alte Kurs steht noch.
CREATE TABLE IF NOT EXISTS fx_rates(
  currency TEXT PRIMARY KEY,
  per_euro REAL,
  rate_on TEXT,
  tried_at TEXT,
  failed INTEGER NOT NULL DEFAULT 0
);

-- Positionen eines Depots: von der Bank abgerufen (source 'bank') oder von Hand gepflegt ('hand').
-- kind: 'wertpapier' oder 'krypto'. symbol: Kürzel für den Kursabruf (Börsenkürzel oder CoinGecko-ID).
-- price ist der Kurs in Euro je Stück, value_cents der Wert der Position, cost_cents der Einstand.
CREATE TABLE IF NOT EXISTS holdings(
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL,
  source TEXT NOT NULL DEFAULT 'hand',
  kind TEXT NOT NULL DEFAULT 'wertpapier',
  isin TEXT,
  symbol TEXT,
  name TEXT NOT NULL,
  quantity REAL NOT NULL,
  price REAL,
  price_date TEXT,
  value_cents INTEGER,
  cost_cents INTEGER,
  error TEXT,
  updated TEXT,
  created TEXT
);
CREATE INDEX IF NOT EXISTS holdings_account ON holdings(account_id);

-- Wertpapierbewegungen aus einem Transaktionsexport (Trade Republic), eine je Kauf, Verkauf oder Sparplan.
-- Die Positionen des Depots (holdings, source 'datei') sind ihre Summe je Wertpapier; source_id ist die
-- Transaktions-ID aus dem Export, damit überlappende Exporte nichts doppelt zählen.
CREATE TABLE IF NOT EXISTS depot_trades(
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL,
  source_id TEXT NOT NULL,
  on_date TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'wertpapier',
  symbol TEXT NOT NULL,
  name TEXT,
  shares REAL NOT NULL,
  cost_cents INTEGER,
  created TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS depot_trades_key ON depot_trades(account_id, source_id);

-- Selbsttest: Passt die Änderung des Bankstands zu den neu abgerufenen Buchungen?
CREATE TABLE IF NOT EXISTS balance_checks(
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL,
  checked_on TEXT NOT NULL,
  bank_cents INTEGER NOT NULL,
  last_tx_id INTEGER NOT NULL,
  diff_cents INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS balance_checks_account ON balance_checks(account_id, id);

CREATE TABLE IF NOT EXISTS goals(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  target_cents INTEGER NOT NULL,
  saved_cents INTEGER DEFAULT 0,
  due_date TEXT,
  account_id INTEGER,
  created TEXT
);

-- Erfolge je Person (0: Gerät ohne Person): Monatsmedaille, Abzeichen, erreichtes Sparziel, geschaffte Challenge.
-- Mitteilungen, die die App selbst abholt; person_id 0 = Handy ohne Person
CREATE TABLE IF NOT EXISTS phone_notices(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  person_id INTEGER NOT NULL,
  key TEXT NOT NULL,
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  kind TEXT NOT NULL,
  target TEXT NOT NULL,
  created TEXT NOT NULL,
  UNIQUE(person_id, key)
);
CREATE TABLE IF NOT EXISTS phone_notice_tokens(
  device_id TEXT NOT NULL PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS achievements(
  id INTEGER PRIMARY KEY,
  person_id INTEGER NOT NULL DEFAULT 0,
  key TEXT NOT NULL,
  kind TEXT NOT NULL,
  title TEXT NOT NULL,
  detail TEXT,
  level TEXT,
  earned_on TEXT NOT NULL,
  seen INTEGER NOT NULL DEFAULT 0,
  created TEXT,
  UNIQUE(person_id, key)
);

-- Freiwillige Wochen-Challenge: höchstens limit_cents in einer Kategorie.
CREATE TABLE IF NOT EXISTS challenges(
  id INTEGER PRIMARY KEY,
  person_id INTEGER NOT NULL DEFAULT 0,
  category_id INTEGER NOT NULL,
  limit_cents INTEGER NOT NULL,
  start TEXT NOT NULL,
  end TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'running',
  spent_cents INTEGER,
  created TEXT
);

CREATE TABLE IF NOT EXISTS receipts(
  id INTEGER PRIMARY KEY,
  tx_id INTEGER NOT NULL,
  filename TEXT NOT NULL,
  stored TEXT NOT NULL,
  mime TEXT NOT NULL,
  size INTEGER NOT NULL,
  created TEXT
);
CREATE INDEX IF NOT EXISTS receipts_tx ON receipts(tx_id);

CREATE TABLE IF NOT EXISTS notices(
  key TEXT PRIMARY KEY,
  created TEXT
);

-- Kreditkartenrechnungen zum Selbstüberweisen (Advanzia): Erinnerung vor der Frist, bis die Zahlung da ist.
CREATE TABLE IF NOT EXISTS card_bills(
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL,
  statement_date TEXT NOT NULL,
  due_date TEXT NOT NULL,
  due_estimated INTEGER NOT NULL DEFAULT 0,
  cents INTEGER NOT NULL,
  paid_cents INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'open',
  closed_on TEXT,
  created TEXT,
  UNIQUE(account_id, statement_date)
);

-- Käufe mit PayPal „Später bezahlen“, aus dem Aktivitätsbericht oder von Hand (code leer), siehe paypal_credit.
-- refunds: JSON, Transaktionscode einer Rückgabe → Cent. months und rate_cents nur, wenn von Hand eingetragen.
CREATE TABLE IF NOT EXISTS paypal_credits(
  id INTEGER PRIMARY KEY,
  account_id INTEGER NOT NULL,
  code TEXT,
  bought_on TEXT NOT NULL,
  payee TEXT NOT NULL,
  amount_cents INTEGER NOT NULL,
  refunds TEXT,
  months INTEGER,
  rate_cents INTEGER,
  closed_on TEXT,
  created TEXT,
  UNIQUE(account_id, code)
);

-- Geld, das zurückkommen soll: Retouren, Erstattungen, Auslagen. Offen, bis der Eingang da ist.
CREATE TABLE IF NOT EXISTS expected_incomes(
  id INTEGER PRIMARY KEY,
  label TEXT NOT NULL,
  cents INTEGER NOT NULL,
  tx_id INTEGER,
  account_id INTEGER NOT NULL,
  payee TEXT,
  since TEXT NOT NULL,
  due_date TEXT,
  note TEXT,
  status TEXT NOT NULL DEFAULT 'open',
  received_tx_id INTEGER,
  closed_on TEXT,
  created TEXT
);
CREATE INDEX IF NOT EXISTS expected_incomes_status ON expected_incomes(status, since);

-- Änderungsprotokoll: wer wann was geändert hat. Ohne Inhalte von Formularen.
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  actor TEXT NOT NULL,
  actor_kind TEXT NOT NULL,
  person_id INTEGER,
  text TEXT NOT NULL,
  account_id INTEGER,
  route TEXT
);
CREATE INDEX IF NOT EXISTS audit_log_actor ON audit_log(actor, id);

-- Ladevorgänge aus der App Ladecockpit; tx_id ist die Buchung, mit der die Bank sie abgerechnet hat.
CREATE TABLE IF NOT EXISTS charging_sessions(
  id INTEGER PRIMARY KEY,
  session_id TEXT NOT NULL UNIQUE,
  started TEXT NOT NULL,
  site TEXT,
  network TEXT,
  kwh_wh INTEGER NOT NULL,
  total_cents INTEGER NOT NULL,
  idle_cents INTEGER NOT NULL DEFAULT 0,
  tx_id INTEGER,
  source TEXT NOT NULL,
  created TEXT
);
CREATE INDEX IF NOT EXISTS charging_sessions_tx ON charging_sessions(tx_id);

-- Projekte bündeln Buchungen quer zu Kategorien; eine Buchung gehört zu höchstens einem Projekt.
CREATE TABLE IF NOT EXISTS projects(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  note TEXT,
  budget_cents INTEGER,
  archived INTEGER NOT NULL DEFAULT 0,
  created TEXT
);
CREATE TABLE IF NOT EXISTS project_tx(
  tx_id INTEGER PRIMARY KEY,
  project_id INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS project_tx_project ON project_tx(project_id);

-- Von Hand zugeordnete Verträge. Mit tx_id gilt der Eintrag für eine Buchung, mit series_key für alle Buchungen
-- dieses Empfängers oder Mandats, deren Betrag höchstens um tol_cents von amount_cents abweicht.
CREATE TABLE IF NOT EXISTS contract_links(
  id INTEGER PRIMARY KEY,
  contract_key TEXT NOT NULL,
  tx_id INTEGER UNIQUE,
  series_key TEXT,
  amount_cents INTEGER,
  tol_cents INTEGER,
  created TEXT
);
CREATE INDEX IF NOT EXISTS contract_links_contract ON contract_links(contract_key);

-- Änderung an genau einer erwarteten Zahlung eines Vertrags. due ist der berechnete Termin, moved_to der neue.
CREATE TABLE IF NOT EXISTS planned_changes(
  contract_key TEXT NOT NULL,
  due TEXT NOT NULL,
  skip INTEGER NOT NULL DEFAULT 0,
  amount_cents INTEGER,
  moved_to TEXT,
  updated TEXT,
  PRIMARY KEY(contract_key, due)
);

-- Einmalige Ausgaben, die schon feststehen. Offen zählen sie in der Prognose mit.
-- Regelmäßige Umbuchung zwischen eigenen Konten, von Hand angelegt oder eine erkannte bestätigt (status active),
-- oder eine erkannte Reihe, die nicht in die Prognose soll (status excluded, nur detected_key zählt).
CREATE TABLE IF NOT EXISTS transfer_rules(
  id INTEGER PRIMARY KEY,
  source_id INTEGER NOT NULL,
  target_id INTEGER NOT NULL,
  cents INTEGER NOT NULL DEFAULT 0,
  day INTEGER NOT NULL DEFAULT 1,
  months INTEGER NOT NULL DEFAULT 1,
  start_on TEXT NOT NULL,
  end_on TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  detected_key TEXT,
  note TEXT,
  created TEXT
);

CREATE TABLE IF NOT EXISTS planned_expenses(
  id INTEGER PRIMARY KEY,
  label TEXT NOT NULL,
  cents INTEGER NOT NULL,
  due_date TEXT NOT NULL,
  account_id INTEGER NOT NULL,
  note TEXT,
  status TEXT NOT NULL DEFAULT 'open',
  since TEXT NOT NULL,
  paid_tx_id INTEGER,
  closed_on TEXT,
  created TEXT
);
CREATE INDEX IF NOT EXISTS planned_expenses_status ON planned_expenses(status, due_date);

-- Wunschliste mit Bedenkzeit, siehe wuensche.py. Leerer Besitzer heißt: alle Erwachsenen.
CREATE TABLE IF NOT EXISTS wishes(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  cents INTEGER NOT NULL,
  category_id INTEGER,
  owner_person_id INTEGER,
  status TEXT NOT NULL DEFAULT 'open',
  remind_on TEXT NOT NULL,
  decided_on TEXT,
  created TEXT
);

-- Auffälligkeiten, die jemand als geprüft ausgeblendet hat (Schlüssel wie anomaly:double:123).
CREATE TABLE IF NOT EXISTS anomaly_acks(
  key TEXT PRIMARY KEY,
  created TEXT
);

CREATE TABLE IF NOT EXISTS eb_sessions(
  id INTEGER PRIMARY KEY,
  session_id TEXT,
  aspsp_name TEXT NOT NULL,
  aspsp_country TEXT NOT NULL,
  valid_until TEXT,
  status TEXT DEFAULT 'active',
  history_days INTEGER DEFAULT 365,
  last_sync TEXT,
  last_status TEXT,
  created TEXT
);

CREATE TABLE IF NOT EXISTS inbox(
  filename TEXT PRIMARY KEY,
  size INTEGER,
  mtime REAL,
  status TEXT,
  message TEXT,
  format TEXT,
  count INTEGER,
  created TEXT
);

CREATE TABLE IF NOT EXISTS mobile_pairings(
  id INTEGER PRIMARY KEY,
  secret_hash TEXT NOT NULL UNIQUE CHECK(length(trim(secret_hash)) > 0),
  created_at TEXT NOT NULL CHECK(length(trim(created_at)) > 0),
  expires_at TEXT NOT NULL CHECK(length(trim(expires_at)) > 0),
  consumed_at TEXT
);
CREATE INDEX IF NOT EXISTS mobile_pairings_expiry ON mobile_pairings(expires_at);

CREATE TABLE IF NOT EXISTS mobile_devices(
  id TEXT NOT NULL PRIMARY KEY CHECK(length(trim(id)) > 0),
  name TEXT NOT NULL CHECK(length(trim(name)) > 0),
  created_at TEXT NOT NULL CHECK(length(trim(created_at)) > 0),
  last_used_at TEXT,
  revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS mobile_devices_active ON mobile_devices(revoked_at, last_used_at);

CREATE TABLE IF NOT EXISTS mobile_tokens(
  token_hash TEXT NOT NULL PRIMARY KEY CHECK(length(trim(token_hash)) > 0),
  device_id TEXT NOT NULL CHECK(length(trim(device_id)) > 0),
  token_type TEXT NOT NULL CHECK(token_type IN ('access', 'refresh')),
  created_at TEXT NOT NULL CHECK(length(trim(created_at)) > 0),
  expires_at TEXT NOT NULL CHECK(length(trim(expires_at)) > 0),
  revoked_at TEXT,
  replaced_by_hash TEXT
);
CREATE INDEX IF NOT EXISTS mobile_tokens_device ON mobile_tokens(device_id, token_type);
CREATE INDEX IF NOT EXISTS mobile_tokens_expiry ON mobile_tokens(expires_at);
""" + _SALARY_RULES

# Spalten, die nach Version 0.1.0 dazugekommen sind
MIGRATIONS = {
    "accounts": [("eb_session_id", "INTEGER"), ("eb_uid", "TEXT"), ("eb_ident", "TEXT"),
                 # Fälligkeit eines Festgelds oder Laufzeitende eines Kredits
                 ("matures_on", "TEXT"),
                 # Besitzer im Haushalt; leer heißt gemeinsam
                 ("owner_person_id", "INTEGER"),
                 # Taschengeld: Betrag je Termin, Rhythmus (week, month) und nächster Termin
                 ("allowance_cents", "INTEGER"), ("allowance_interval", "TEXT"), ("allowance_next", "TEXT"),
                 # Kredit: Sollzins in Tausendstel Prozent pro Jahr und Monatsrate, für den Tilgungsplan
                 ("loan_rate_milli", "INTEGER"), ("loan_payment_cents", "INTEGER"),
                 # Kredit: Empfänger der Rate; jede Abbuchung an ihn zählt als Rate, egal wie hoch
                 ("loan_payee", "TEXT"),
                 # Ballonkredit: Schlussrate laut Vertrag; fällig am Laufzeitende (matures_on)
                 ("loan_balloon_cents", "INTEGER"),
                 # Fahrzeug: Wertverlust in Tausendstel Prozent pro Jahr; der Wert sinkt jeden Monat ein Stück
                 ("depreciation_milli", "INTEGER"),
                 # Kredit laut Vertrag: Kreditbetrag, Beginn (Auszahlung) und Anzahlung beim Kauf
                 ("loan_amount_cents", "INTEGER"), ("loan_start", "TEXT"), ("loan_down_cents", "INTEGER"),
                 # Kredit: Sachwert dahinter (Fahrzeug, Immobilie)
                 ("loan_asset_id", "INTEGER"),
                 # Sachwert: Beschreibung für die Schätzung, Tag der letzten Schätzung, geschätzter Wert am Kreditende
                 ("asset_details", "TEXT"), ("estimate_on", "TEXT"), ("asset_end_cents", "INTEGER"),
                 # Immobilie: Landeswährung, in der der Wert zusätzlich steht; leer heißt nur Euro
                 ("local_currency", "TEXT"),
                 # Depot und VL: Einzahlung je Monat und nächster Termin; der Wert wächst dann von selbst
                 ("saving_cents", "INTEGER"), ("saving_next", "TEXT"),
                 # Konto mit eingetragenem Wert, aus dem die Sparrate kommt; leer heißt von außen
                 ("saving_from", "INTEGER"),
                 # Girokonto: Dispo-Rahmen und Dispozins in Tausendstel Prozent pro Jahr, siehe dispo.py
                 ("overdraft_cents", "INTEGER"), ("overdraft_rate_milli", "INTEGER"),
                 # Quelle des Rahmens: bank vom Abruf, hand von Hand. Leer mit Rahmen gilt als hand.
                 ("overdraft_source", "TEXT"),
                 # ISO-Datum der letzten Abfrage der Kontodetails, auch wenn sie scheitert.
                 ("overdraft_checked", "TEXT"),
                 # Girokonto: 0 schaltet die Warnungen nach der Prognose ab (heute im Minus meldet es weiter)
                 ("forecast_warn", "INTEGER DEFAULT 1"),
                 # Girokonto: Ausgaben je Monat von Hand statt der Alltagsrate aus den Buchungen (0: keine)
                 ("everyday_override_cents", "INTEGER"),
                 ("account_category_id", "INTEGER"), ("account_icon", "TEXT"),
                 ("in_net_worth", "INTEGER NOT NULL DEFAULT 1")],
    # In der App von Hand gewählt; gilt vor dem, was die Erkennung bei jedem Abruf neu einträgt
    "contracts": [("own_category_id", "INTEGER"), ("own_account_id", "INTEGER"),
                  # Aus einer Buchung angelegt: endet von selbst, wenn nichts mehr abgebucht wird
                  ("auto_end", "INTEGER")],
    "cancellation_events": [("provider_confirmed_at", "TEXT"), ("aborted_at", "TEXT")],
    # Summe nachgetragener alter Buchungen seit diesem Abruf; der Selbsttest zählt sie nicht als neu
    "balance_checks": [("backfill_cents", "INTEGER DEFAULT 0")],
    # Kennung, mit der ein Mobilgerät eine von Hand angelegte Buchung genau einmal anlegt
    # Gläubiger-ID und IBAN hängen an dem Eintrag für den Namen, aus dem sie gelernt wurden
    "learned_categories": [("parent_id", "INTEGER")],
    # Gewicht beim Teilen gemeinsamer Ausgaben; 0 heißt, die Person trägt nichts mit
    # Besitzer eines Sparziels; leer heißt gemeinsam
    "goals": [("owner_person_id", "INTEGER"),
              # Reihenfolge beim Füllen aus dem Spar-Anteil; leer: nach dem Anlegen
              ("priority", "INTEGER")],
    "persons": [("share_weight", "INTEGER DEFAULT 1"),
                # Kinder sehen in der App nur ihr Eigenes und können nichts ändern
                ("is_child", "INTEGER DEFAULT 0"),
                # Eigener Benachrichtigungsdienst in Home Assistant, etwa notify.mobile_app_handy
                ("notify_service", "TEXT")],
    "transactions": [("client_request_id", "TEXT"),
                     # Steuerart einer von Hand markierten Buchung, siehe papers.TAX_KINDS
                     ("tax_kind", "TEXT"),
                     # Ende der Garantie für einen Kauf, von Hand gesetzt (ISO-Datum)
                     ("warranty_until", "TEXT")],
    # Frage nach der Kategorie einer Buchung: worum es geht und welche Kategorien zur Wahl stehen (JSON-Liste der IDs)
    "phone_notices": [("tx_id", "INTEGER"), ("choices", "TEXT")],
    # Prozent vom Einkommen der Periode, in Basispunkten (0-10000). Leer: Festbetrag.
    "categories": [("budget_bp", "INTEGER"),
                   # Gruppe für die Budget-Strategie (bedarf, wuensche, sparen); leer: Vorgabe
                   ("budget_group", "TEXT"),
                   # Nach einem Kauf melden, was vom Budget übrig ist (0, 1); leer: nur bei Shopping, siehe bremse.py
                   ("brake", "INTEGER")],
}


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


# Steigt mit jeder Änderung am Aufbau der Datenbank. Steht als user_version in der Datei.
SCHEMA_VERSION = 39

# Erst nach dem Umbau der Mobile-Tabellen ergänzt, weil der nur die alten Spalten übernimmt.
MOBILE_MIGRATIONS = {
    # Person, der ein Gerät zugeordnet ist; ein Kopplungscode trägt sie bis zum Einlösen
    "mobile_devices": [("person_id", "INTEGER")],
    "mobile_pairings": [("person_id", "INTEGER")],
}

# Tabellen, die eine Person nur für ihre eigenen und die gemeinsamen Konten sieht.
# {accounts} steht für die Auswahl der sichtbaren Konto-IDs.
_SCOPED_VIEWS = {
    "accounts": "SELECT * FROM main.accounts WHERE id IN ({accounts})",
    "transactions": "SELECT * FROM main.transactions WHERE account_id IN ({accounts})",
    "splits": "SELECT * FROM main.splits WHERE tx_id IN "
              "(SELECT id FROM main.transactions WHERE account_id IN ({accounts}))",
    "receipts": "SELECT * FROM main.receipts WHERE tx_id IN "
                "(SELECT id FROM main.transactions WHERE account_id IN ({accounts}))",
    "valuations": "SELECT * FROM main.valuations WHERE account_id IN ({accounts})",
    "holdings": "SELECT * FROM main.holdings WHERE account_id IN ({accounts})",
    "depot_trades": "SELECT * FROM main.depot_trades WHERE account_id IN ({accounts})",
    "balance_checks": "SELECT * FROM main.balance_checks WHERE account_id IN ({accounts})",
    "expected_incomes": "SELECT * FROM main.expected_incomes WHERE account_id IN ({accounts})",
    "planned_expenses": "SELECT * FROM main.planned_expenses WHERE account_id IN ({accounts})",
    "paypal_credits": "SELECT * FROM main.paypal_credits WHERE account_id IN ({accounts})",
    "audit_log": "SELECT * FROM main.audit_log WHERE account_id IS NULL OR account_id IN ({accounts})",
    # Ladevorgänge ohne Buchung gehören dem Haushalt; mit Buchung nur, wenn die sichtbar ist
    "charging_sessions": "SELECT * FROM main.charging_sessions WHERE tx_id IS NULL OR tx_id IN "
                         "(SELECT id FROM main.transactions WHERE account_id IN ({accounts}))",
    "project_tx": "SELECT * FROM main.project_tx WHERE tx_id IN "
                  "(SELECT id FROM main.transactions WHERE account_id IN ({accounts}))",
    "imports": "SELECT * FROM main.imports WHERE account_id IS NULL OR account_id IN ({accounts})",
    "csv_profiles": "SELECT * FROM main.csv_profiles WHERE account_id IS NULL OR account_id IN ({accounts})",
    "contracts": "SELECT * FROM main.contracts WHERE account_id IS NULL OR account_id IN ({accounts})",
    "contract_links": "SELECT * FROM main.contract_links WHERE contract_key IN "
                      "(SELECT key FROM main.contracts WHERE account_id IS NULL OR account_id IN ({accounts})) "
                      "AND (tx_id IS NULL OR tx_id IN (SELECT id FROM main.transactions WHERE account_id IN ({accounts})))",
    "planned_changes": "SELECT * FROM main.planned_changes WHERE contract_key IN "
                       "(SELECT key FROM main.contracts WHERE account_id IS NULL OR account_id IN ({accounts}))",
    "cancellation_events": "SELECT * FROM main.cancellation_events WHERE contract_key IN "
                           "(SELECT key FROM main.contracts WHERE account_id IS NULL OR account_id IN ({accounts}))",
    # Ein Ziel gehört wie ein Konto einer Person oder allen; hängt es an einem Konto, muss auch das sichtbar sein
    "goals": "SELECT * FROM main.goals WHERE {owner} AND (account_id IS NULL OR account_id IN ({accounts}))",
    # Bankzugänge nur, wenn eines ihrer Konten sichtbar ist oder noch keines daran hängt
    "connections": "SELECT * FROM main.connections AS c WHERE "
                   "c.id IN (SELECT connection_id FROM main.accounts WHERE id IN ({accounts})) "
                   "OR NOT EXISTS (SELECT 1 FROM main.accounts WHERE connection_id = c.id)",
    "eb_sessions": "SELECT * FROM main.eb_sessions AS s WHERE "
                   "s.id IN (SELECT eb_session_id FROM main.accounts WHERE id IN ({accounts})) "
                   "OR NOT EXISTS (SELECT 1 FROM main.accounts WHERE eb_session_id = s.id)",
}


class ScopedDatabase:
    """Nur-Lese-Sicht einer Person: eigene und gemeinsame Konten, sonst nichts.

    Eine eigene SQLite-Verbindung im Nur-Lese-Modus. Temporäre Sichten überdecken die
    Tabellen mit Kontobezug, deshalb sehen alle vorhandenen Abfragen von selbst nur,
    was die Person sehen darf – auch solche, die später dazukommen. Schreiben geht
    hier nicht; das läuft über die Hauptverbindung und wird dort einzeln geprüft.
    """

    def __init__(self, parent: Database, person_id: int | None, part: str = "all"):
        """``part``: "all" zeigt eigene und gemeinsame Konten, "own" nur die eigenen, "shared" nur die gemeinsamen."""
        self.parent = parent
        self.person_id = person_id
        self.part_kind = part
        self.path = parent.path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(f"file:{parent.path}?mode=ro", uri=True, check_same_thread=False,
                                    isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        # Die Zahl kommt aus der eigenen Datenbank; trotzdem nur als Ganzzahl einsetzen.
        mine = "0" if person_id is None else f"owner_person_id = {int(person_id)}"
        # Ein Kind sieht nur das Eigene. Erwachsene sehen dazu das Gemeinsame und die Taschengeld-Konten.
        # Ob jemand ein Kind ist, wird bei jeder Abfrage nachgesehen, nicht beim Anlegen der Sicht.
        adult = "1" if person_id is None else \
            f"(SELECT COALESCE(is_child, 0) FROM main.persons WHERE id = {int(person_id)}) = 0"
        pocket = "0" if person_id is None else "kind = 'taschengeld'"
        owner = {"all": f"({mine} OR ({adult} AND owner_person_id IS NULL))", "own": f"({mine})",
                 "shared": "owner_person_id IS NULL"}[part]
        account_owner = f"({mine} OR ({adult} AND (owner_person_id IS NULL OR {pocket})))" if part == "all" else owner
        accounts = f"SELECT id FROM main.accounts WHERE {account_owner}"
        for name, sql in _SCOPED_VIEWS.items():
            self.conn.execute(f"CREATE TEMP VIEW {name} AS {sql.format(accounts=accounts, owner=owner)}")

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    # Zustand der Datei, den die Zustandsprüfung liest
    @property
    def integrity(self) -> str:
        return self.parent.integrity

    @property
    def schema_before(self) -> int:
        return self.parent.schema_before

    @property
    def newer_schema(self) -> bool:
        return self.parent.newer_schema

    def has_private_accounts(self) -> bool:
        return self.parent.has_private_accounts()

    def scoped(self, person_id: int | None):
        return self.parent.scoped(person_id)

    def part(self, kind: str, person_id: int | None = None):
        return self.parent.part(kind, person_id)

    def query(self, sql: str, params=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params=()) -> dict | None:
        with self.lock:
            row = self.conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    def scalar(self, sql: str, params=()):
        with self.lock:
            row = self.conn.execute(sql, params).fetchone()
            return row[0] if row else None

    def get_setting(self, key: str, default=None):
        row = self.one("SELECT value FROM settings WHERE key = ?", (key,))
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except (TypeError, ValueError):
            return default

    def set_setting(self, key: str, value) -> None:
        # Einstellungen haben keinen Kontobezug und werden über die Hauptverbindung geschrieben.
        self.parent.set_setting(key, value)

    def _read_only(self, *args, **kwargs):
        raise RuntimeError("Die Sicht einer Person ist nur lesbar.")

    execute = execute_count = executemany = insert = update = tx = _read_only


class Database:
    def __init__(self, path: Path):
        # Finanzdaten liegen in einem privaten Verzeichnis. Verzeichnis und Hauptdatenbank
        # werden beschränkt, damit die WAL-/SHM-Begleitdateien von SQLite eine private
        # Zugriffsgrenze erben, auch wenn ihr eigener Modus von der umask abhängt.
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(path.parent, 0o700)
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=OFF")
        # Stand der Datei, bevor diese Version sie anfasst.
        self.schema_before = int(self.conn.execute("PRAGMA user_version").fetchone()[0])
        self.newer_schema = self.schema_before > SCHEMA_VERSION
        self.conn.executescript(SCHEMA)
        self._migrate()
        if not self.newer_schema:
            self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self.integrity = self._quick_check()
        self._depth = 0
        self._scoped: dict[tuple, ScopedDatabase] = {}

    def has_private_accounts(self) -> bool:
        """Ob etwas einer einzelnen Person gehört – ein Konto oder ein Sparziel. Erst dann wird getrennt."""
        return bool(self.scalar(
            "SELECT 1 FROM accounts WHERE owner_person_id IS NOT NULL UNION ALL "
            "SELECT 1 FROM goals WHERE owner_person_id IS NOT NULL LIMIT 1"))

    def scoped(self, person_id: int | None):
        """Sicht einer Person. Solange kein Konto jemandem gehört, ist das die ganze Datenbank."""
        if not self.has_private_accounts():
            return self
        return self._view("all", person_id)

    def part(self, kind: str, person_id: int | None = None):
        """Nur die gemeinsamen Konten ("shared") oder nur die eigenen einer Person ("own")."""
        if kind == "shared":
            # Ohne eigene Konten ist alles gemeinsam.
            return self._view("shared", None) if self.has_private_accounts() else self
        return self._view("own", person_id)

    def _view(self, kind: str, person_id: int | None):
        with self.lock:
            view = self._scoped.get((kind, person_id))
            if view is None:
                view = self._scoped[(kind, person_id)] = ScopedDatabase(self, person_id, kind)
            return view

    def _quick_check(self) -> str:
        """„ok“ oder die erste Meldung von SQLite. Läuft einmal beim Start."""
        try:
            row = self.conn.execute("PRAGMA quick_check(1)").fetchone()
            return str(row[0]) if row else "keine Antwort"
        except sqlite3.DatabaseError as error:
            return str(error)

    def close(self) -> None:
        """Das WAL in die Datenbankdatei schreiben und die Verbindung schließen.

        Beim Herunterfahren aufgerufen: Home Assistant stoppt die App für eine kalte
        Sicherung, und die Sicherung enthält dann eine vollständige Datenbankdatei statt
        Datenbank plus Write-Ahead-Log. Eine laufende Transaktion endet vorher (Sperre).
        """
        with self.lock:
            for view in self._scoped.values():
                view.close()
            self._scoped.clear()
            try:
                self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                self.conn.close()

    def _migrate(self) -> None:
        for table, cols in MIGRATIONS.items():
            have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})").fetchall()}
            for name, typ in cols:
                if name not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")
        self.conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS tx_client_request ON transactions(client_request_id) "
            "WHERE client_request_id IS NOT NULL"
        )
        self._migrate_mobile_tables()
        self._add_columns(MOBILE_MIGRATIONS)
        self.conn.executescript(_SALARY_RULES)

    def _add_columns(self, migrations: dict) -> None:
        for table, cols in migrations.items():
            have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})").fetchall()}
            for name, typ in cols:
                if name not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")

    def _migrate_mobile_tables(self) -> None:
        """Härtet die noch nicht produktiv genutzten Mobile-Tabellen verlustfrei nach."""
        specs = {
            "mobile_pairings": {
                "marker": "check(length(trim(secret_hash)) > 0)",
                "columns": "id, secret_hash, created_at, expires_at, consumed_at",
                "ddl": """
                    CREATE TABLE mobile_pairings__migration(
                      id INTEGER PRIMARY KEY,
                      secret_hash TEXT NOT NULL UNIQUE CHECK(length(trim(secret_hash)) > 0),
                      created_at TEXT NOT NULL CHECK(length(trim(created_at)) > 0),
                      expires_at TEXT NOT NULL CHECK(length(trim(expires_at)) > 0),
                      consumed_at TEXT
                    )
                """,
            },
            "mobile_devices": {
                "marker": "check(length(trim(id)) > 0)",
                "columns": "id, name, created_at, last_used_at, revoked_at",
                "ddl": """
                    CREATE TABLE mobile_devices__migration(
                      id TEXT NOT NULL PRIMARY KEY CHECK(length(trim(id)) > 0),
                      name TEXT NOT NULL CHECK(length(trim(name)) > 0),
                      created_at TEXT NOT NULL CHECK(length(trim(created_at)) > 0),
                      last_used_at TEXT,
                      revoked_at TEXT
                    )
                """,
            },
            "mobile_tokens": {
                "marker": "check(length(trim(token_hash)) > 0)",
                "columns": "token_hash, device_id, token_type, created_at, expires_at, revoked_at, replaced_by_hash",
                "ddl": """
                    CREATE TABLE mobile_tokens__migration(
                      token_hash TEXT NOT NULL PRIMARY KEY CHECK(length(trim(token_hash)) > 0),
                      device_id TEXT NOT NULL CHECK(length(trim(device_id)) > 0),
                      token_type TEXT NOT NULL CHECK(token_type IN ('access', 'refresh')),
                      created_at TEXT NOT NULL CHECK(length(trim(created_at)) > 0),
                      expires_at TEXT NOT NULL CHECK(length(trim(expires_at)) > 0),
                      revoked_at TEXT,
                      replaced_by_hash TEXT
                    )
                """,
            },
        }
        rebuild = []
        for table, spec in specs.items():
            row = self.conn.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table,),
            ).fetchone()
            definition = (row[0] or "").lower() if row else ""
            if spec["marker"] not in definition:
                rebuild.append((table, spec))

        if rebuild:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                for table, spec in rebuild:
                    temporary = f"{table}__migration"
                    self.conn.execute(f"DROP TABLE IF EXISTS {temporary}")
                    self.conn.execute(spec["ddl"])
                    self.conn.execute(
                        f"INSERT INTO {temporary} ({spec['columns']}) "
                        f"SELECT {spec['columns']} FROM {table}"
                    )
                    self.conn.execute(f"DROP TABLE {table}")
                    self.conn.execute(f"ALTER TABLE {temporary} RENAME TO {table}")
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS mobile_pairings_expiry ON mobile_pairings(expires_at)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS mobile_devices_active ON mobile_devices(revoked_at, last_used_at)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS mobile_tokens_device ON mobile_tokens(device_id, token_type)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS mobile_tokens_expiry ON mobile_tokens(expires_at)"
        )

    # --- Grundoperationen -------------------------------------------------
    def query(self, sql: str, params=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params=()) -> dict | None:
        with self.lock:
            row = self.conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    def scalar(self, sql: str, params=()):
        with self.lock:
            row = self.conn.execute(sql, params).fetchone()
            return row[0] if row else None

    def execute(self, sql: str, params=()) -> int:
        with self.lock:
            cur = self.conn.execute(sql, params)
            return cur.lastrowid

    def execute_count(self, sql: str, params=()) -> int:
        """Führt ein Statement aus und gibt die Anzahl geänderter Zeilen zurück."""
        with self.lock:
            cur = self.conn.execute(sql, params)
            return cur.rowcount

    def executemany(self, sql: str, seq) -> None:
        with self.lock:
            self.conn.executemany(sql, seq)

    @contextmanager
    def tx(self, *, immediate: bool = False):
        """Verschachtelbare Transaktion; immediate reserviert frühzeitig den Schreibzugriff."""
        with self.lock:
            outer = self._depth == 0
            if outer:
                self.conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            self._depth += 1
            try:
                yield self
            except Exception:
                self._depth -= 1
                if outer:
                    self.conn.execute("ROLLBACK")
                raise
            else:
                self._depth -= 1
                if outer:
                    self.conn.execute("COMMIT")

    def insert(self, table: str, data: dict) -> int:
        cols = ", ".join(data.keys())
        marks = ", ".join("?" for _ in data)
        return self.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(data.values()))

    def update(self, table: str, key_col: str, key, data: dict) -> None:
        if not data:
            return
        sets = ", ".join(f"{k} = ?" for k in data)
        self.execute(f"UPDATE {table} SET {sets} WHERE {key_col} = ?", (*data.values(), key))

    # --- Einstellungen ------------------------------------------------------
    def get_setting(self, key: str, default=None):
        row = self.one("SELECT value FROM settings WHERE key = ?", (key,))
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except (TypeError, ValueError):
            return default

    def set_setting(self, key: str, value) -> None:
        self.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )


_db: Database | None = None


def get_db() -> Database:
    global _db
    if _db is None:
        # Spät importiert: beide Module bauen auf diesem auf.
        from . import backup, inbox, umzug
        from .options import VERSION

        path = DATA_DIR / "kassensturz.sqlite"
        umzug.adopt_if_fresh(path, inbox.folder())
        backup.before_update(path, VERSION)
        _db = Database(path)
        _db.set_setting(backup.VERSION_KEY, VERSION)
    return _db


def close_db() -> None:
    """Die gemeinsame Datenbank beim Herunterfahren schließen (siehe Database.close)."""
    global _db
    if _db is not None:
        database, _db = _db, None
        database.close()


def reset_db_for_tests(path: Path) -> Database:
    global _db
    _db = Database(path)
    return _db
