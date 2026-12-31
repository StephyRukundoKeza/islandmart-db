"""Tests for dlt_currency_rates.py with a fake HTTP call: no internet needed."""
import pytest

from dlt_currency_rates import API_URL, fetch_rates


class FakeResponse:
    def __init__(self, rows, status=200):
        self.rows, self.status = rows, status

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError(f"HTTP {self.status}")

    def json(self):
        return self.rows


def test_asks_for_mur_rates_since_the_watermark():
    calls = []

    def fake_get(url, params, timeout):
        calls.append((url, params))
        return FakeResponse([{"date": "2026-12-28", "base": "USD", "quote": "MUR", "rate": 46.1}])

    rows = fetch_rates("USD", "2026-12-28", get=fake_get)

    assert calls == [(API_URL, {"base": "USD", "quotes": "MUR", "from": "2026-12-28"})]
    assert rows[0]["rate"] == 46.1


def test_an_api_error_stops_the_load():
    with pytest.raises(RuntimeError):
        fetch_rates("USD", "2026-12-28", get=lambda url, params, timeout: FakeResponse([], status=500))


def test_every_currency_is_fetched_from_the_same_watermark(monkeypatch):
    import dlt_currency_rates

    calls = []

    def fake_fetch(base, since, get=None):
        calls.append((base, since))
        return [{"date": day, "base": base, "quote": "MUR", "rate": 46.0} for day in ("2026-01-01", "2026-12-29")]

    monkeypatch.setattr(dlt_currency_rates, "fetch_rates", fake_fetch)

    rows = list(dlt_currency_rates.currency_rates())

    assert calls == [("USD", "2026-01-01"), ("EUR", "2026-01-01")]
    assert len(rows) == 4
