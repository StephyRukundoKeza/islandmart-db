"""Tests for apply_contract in python/common.py: it must keep, rename and clean columns exactly as the data contract says."""

import pandas as pd
import pytest

from common import apply_contract

CONTRACT = {
    "key": "id",
    "keep": {
        "id": {"rename": "product_id", "reason": "key"},
        "title": {"strip": True, "reason": "product name"},
        "brand": {"fill_missing": "Unknown", "reason": "group by brand"},
        "price": {"round": 2, "reason": "revenue"},
    },
    "drop": {"description": "long free text"},
}


def raw_products(rows):
    return pd.DataFrame(rows, columns=["id", "title", "brand", "price", "description"])


def test_keeps_and_renames_only_contract_columns():
    df = raw_products([[1, "Tea", "Vanilla", 120.0, "nice tea"]])
    clean = apply_contract(df, CONTRACT, verbose=False)
    assert list(clean.columns) == ["product_id", "title", "brand", "price"]


def test_cleans_values():
    df = raw_products([[1, "  Tea  ", None, 120.456, "nice tea"]])
    row = apply_contract(df, CONTRACT, verbose=False).iloc[0]
    assert row["title"] == "Tea"
    assert row["brand"] == "Unknown"
    assert row["price"] == 120.46


def test_keeps_one_row_per_key():
    df = raw_products([
        [1, "Tea", "Vanilla", 120.0, "first copy"],
        [1, "Tea", "Vanilla", 120.0, "second copy"],
        [2, "Rice", "Eagle", 95.0, "rice"],
    ])
    clean = apply_contract(df, CONTRACT, verbose=False)
    assert sorted(clean["product_id"]) == [1, 2]


def test_missing_contract_column_stops_the_load():
    df = raw_products([[1, "Tea", "Vanilla", 120.0, "nice tea"]]).drop(columns=["price"])
    with pytest.raises(SystemExit):
        apply_contract(df, CONTRACT, verbose=False)