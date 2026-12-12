"""Umstieg von Finanzguru in der App: lesen, zuordnen, abgleichen, übernehmen – nur erfundene Daten."""
from test_finanzguru import export
from test_household import pair
from test_mobile_plans import home
from test_mobile_write import https_client


def _accounts(preview, **override):
    return [{"ref": a["ref"], "target": override.get(a["ref"], a["target"]), "name": a["suggest"]["name"],
             "kind": a["suggest"]["kind"]} for a in preview["accounts"]]


def test_finanzguru_from_the_phone(db, monkeypatch):
    h = home(db, monkeypatch)
    db.execute("UPDATE accounts SET owner_person_id = NULL WHERE id = ?", (h["bens"],))
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")
        ben = pair(client, h["ben"], "Bens Handy")
        assert "import.finanzguru" in client.get("/api/v1/me", headers=anna).json()["capabilities"]
        res = client.post("/api/v1/import/analyze?filename=finanzguru.xlsx", headers=anna, content=export())
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["kind"] == "finanzguru" and data["count"] == 8 and len(data["accounts"]) == 2
        assert {t["id"] for t in data["targets"]} == {h["shared"], h["bens"]}
        assert data["category_options"] and "rows" not in data
        # Ein anderes Handy kommt nicht an die Datei
        assert client.post("/api/v1/import/finanzguru/compare", headers=ben,
                           json={"token": data["token"], "accounts": _accounts(data)}).status_code == 400
        moved = client.post("/api/v1/import/finanzguru/preview", headers=anna,
                            json={"token": data["token"], "accounts": _accounts(data, **{data["accounts"][0]["ref"]: "skip"})})
        assert moved.status_code == 200 and moved.json()["accounts"][0]["will_add"] == 0
        compared = client.post("/api/v1/import/finanzguru/compare", headers=anna,
                               json={"token": data["token"], "accounts": _accounts(data)})
        assert compared.status_code == 200 and compared.json()["ready"] is False
        # Ohne eigene Buchungen fehlt im Abgleich nichts, also gibt es nichts nachzutragen; die Datei bleibt da
        nothing = client.post("/api/v1/import/finanzguru/missing", headers=anna, json={
            "token": data["token"], "accounts": _accounts(data), "refs": [a["ref"] for a in data["accounts"]]})
        assert nothing.status_code == 400 and "fehlt nichts" in nothing.text
        assert client.post("/api/v1/import/finanzguru/missing", headers=ben, json={
            "token": data["token"], "accounts": _accounts(data), "refs": []}).status_code == 400
        before = db.scalar("SELECT COUNT(*) FROM transactions")
        done = client.post("/api/v1/import/finanzguru/commit", headers=anna, json={
            "token": data["token"], "learn": True, "accounts": _accounts(data),
            "categories": [{"main": c["main"], "sub": c["sub"], "target": c["suggest"]} for c in data["categories"]]})
        assert done.status_code == 200, done.text
        assert done.json()["added"] == 8 and db.scalar("SELECT COUNT(*) FROM transactions") == before + 8


def test_finanzguru_needs_a_phone_that_sees_all_accounts(db, monkeypatch):
    h = home(db, monkeypatch)
    with https_client() as client:
        anna = pair(client, h["anna"], "Annas Handy")  # sieht Bens Konto nicht
        mia = pair(client, h["mia"], "Mias Handy")
        res = client.post("/api/v1/import/analyze?filename=finanzguru.xlsx", headers=anna, content=export())
        assert res.status_code == 403 and "alle Konten" in res.json()["error"]["message"]
        assert client.post("/api/v1/import/analyze?filename=finanzguru.xlsx", headers=mia,
                           content=export()).status_code == 403
        # Über den normalen Import kommt der Hinweis, wo es weitergeht
        plain = client.post("/api/v1/import?filename=finanzguru.xlsx", headers=anna, content=export())
        assert plain.status_code == 400 and "Finanzguru" in plain.json()["error"]["message"]
