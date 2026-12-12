"""Umsatzexport aus dem Advanzia-Portal als PDF – erfundene Beträge."""
from kassensturz import advanzia_pdf

TEXT = """Dear ERIKA BEISPIEL,
                                        Exported date range: December 1, 2026 - December 31, 2026



Date                      Counterparty             Description                Category                                            Amount

10.12.26               Einzahlung                                                        payment                                         € 1.234,50
11.12.26               Erfundener Laden          Kartenzahlung              shopping                                        € 12,99
12.12.26               Anderer Laden                                                     shopping                                        -€ 3,00
"""


def test_export_is_recognised_and_signed():
    assert advanzia_pdf.is_export(TEXT) and not advanzia_pdf.looks_like_advanzia(TEXT)
    rows = advanzia_pdf.rows_from_export(TEXT)
    got = [(r["booking_date"], r["counterparty"], r["amount_cents"], r["booking_text"]) for r in rows]
    assert got == [("2026-12-10", "Einzahlung", 123450, "payment"),
                   ("2026-12-11", "Erfundener Laden", -1299, "shopping"),
                   ("2026-12-12", "Anderer Laden", -300, "shopping")]
    assert rows[1]["purpose"] == "Kartenzahlung"


def test_monthly_statement_text_is_not_an_export():
    assert not advanzia_pdf.is_export("Advanzia Bank\nKontoauszug\n01.12.26 Laden 12,99")
