from pathlib import Path

import pytest

from lead_agent.catalog import Catalog

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="module")
def cat():
    return Catalog(DATA)


def test_tiers_use_total_pounds(cat):
    q = cat.calculate_quote([{"sku": "WS-ESP", "lb": 20}, {"sku": "WS-COL", "lb": 10}], "US")
    assert q["ok"] and q["total_lb"] == 30 and q["price_tier"] == "25-49 lb"
    assert q["lines"][0]["price_per_lb"] == 11.75
    assert q["subtotal"] == 20 * 11.75 + 10 * 12.75
    assert q["shipping"] == round(30 * 0.90, 2)


def test_free_shipping_and_ground(cat):
    q = cat.calculate_quote([{"sku": "WS-HB", "lb": 50}], "US", ground=True)
    assert q["price_tier"] == "50+ lb" and q["shipping"] == 0
    assert q["lines"][0]["price_per_lb"] == 10.00  # 9.50 + 0.50 ground


def test_canada_flat_fee(cat):
    assert cat.calculate_quote([{"sku": "WS-HB", "lb": 20}], "ca")["shipping"] == 35.0


def test_minimum_and_unavailable_and_country(cat):
    assert not cat.calculate_quote([{"sku": "WS-HB", "lb": 5}], "US")["ok"]
    q = cat.calculate_quote([{"sku": "WS-KEN", "lb": 30}], "US")
    assert q["ok"] is False and "not available" in q["errors"][0]
    q = cat.calculate_quote([{"sku": "WS-ESP", "lb": 40}], "FR")
    assert q["ok"] is False and any("US and Canada" in e for e in q["errors"])
    assert not cat.calculate_quote([{"sku": "NOPE", "lb": 40}], "US")["ok"]


def test_existing_customer_by_email_domain_and_name(cat):
    assert cat.check_existing_customer("sam@maplestreetcafe.example", "")["found"]
    assert cat.check_existing_customer("", "riverbend bakery")["found"]
    assert not cat.check_existing_customer("ana@lunacafe.example", "Luna Cafe")["found"]
