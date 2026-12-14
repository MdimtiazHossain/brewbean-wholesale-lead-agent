"""Store data the agent's tools read: wholesale price list, policy and existing accounts."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

MIN_ORDER_LB = 10
GROUND_SURCHARGE_PER_LB = 0.50
US_SHIPPING_PER_LB = 0.90
FREE_SHIPPING_LB = 50
CANADA_FLAT_FEE = 35.0
SERVICE_COUNTRIES = {"US", "CA"}


@dataclass
class Product:
    sku: str
    name: str
    roast: str
    tiers: tuple[float, float, float]  # 10-24 lb, 25-49 lb, 50+ lb
    available: bool
    notes: str


def tier_index(total_lb: float) -> int:
    if total_lb >= 50:
        return 2
    if total_lb >= 25:
        return 1
    return 0


TIER_NAMES = ("10-24 lb", "25-49 lb", "50+ lb")


class Catalog:
    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)
        self.products = self._load_products()
        self.customers = self._load_customers()
        self.policy = (self.data_dir / "wholesale_policy.md").read_text(encoding="utf-8")

    def _load_products(self) -> dict[str, Product]:
        out = {}
        with open(self.data_dir / "wholesale_prices.csv", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[r["sku"]] = Product(
                    sku=r["sku"], name=r["name"], roast=r["roast"],
                    tiers=(float(r["price_10_24_lb"]), float(r["price_25_49_lb"]), float(r["price_50_plus_lb"])),
                    available=r["available"].strip().lower() == "yes", notes=r["notes"],
                )
        return out

    def _load_customers(self) -> list[dict]:
        with open(self.data_dir / "customers.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    # ---- tools -------------------------------------------------------------
    def list_wholesale_products(self) -> dict:
        return {
            "minimum_order_lb": MIN_ORDER_LB,
            "price_tiers": list(TIER_NAMES),
            "products": [
                {"sku": p.sku, "name": p.name, "roast": p.roast,
                 "price_per_lb": dict(zip(TIER_NAMES, p.tiers)),
                 "available": p.available, "notes": p.notes}
                for p in self.products.values()
            ],
        }

    def calculate_quote(self, items: list[dict], country: str = "US", ground: bool = False) -> dict:
        """Price one order. items: [{"sku": str, "lb": number}]. Never invents prices."""
        country = (country or "US").upper()
        errors, lines = [], []
        total_lb = 0.0
        for it in items:
            sku, lb = str(it.get("sku", "")).upper(), float(it.get("lb", 0) or 0)
            p = self.products.get(sku)
            if p is None:
                errors.append(f"Unknown SKU {sku!r}. Use list_wholesale_products for valid SKUs.")
                continue
            if not p.available:
                errors.append(f"{p.name} ({sku}) is not available: {p.notes}")
                continue
            if lb <= 0:
                errors.append(f"Pounds for {sku} must be more than 0.")
                continue
            lines.append((p, lb))
            total_lb += lb
        if country not in SERVICE_COUNTRIES:
            errors.append(f"We only ship wholesale to the US and Canada, not {country}.")
        if errors and not lines:
            return {"ok": False, "errors": errors}
        ti = tier_index(total_lb)
        out_lines, subtotal = [], 0.0
        for p, lb in lines:
            price = p.tiers[ti] + (GROUND_SURCHARGE_PER_LB if ground else 0.0)
            cost = round(price * lb, 2)
            subtotal += cost
            out_lines.append({"sku": p.sku, "name": p.name, "lb": lb, "price_per_lb": round(price, 2), "line_total": cost})
        if country == "CA":
            shipping = CANADA_FLAT_FEE
        elif total_lb >= FREE_SHIPPING_LB:
            shipping = 0.0
        else:
            shipping = round(total_lb * US_SHIPPING_PER_LB, 2)
        below_min = total_lb < MIN_ORDER_LB
        return {
            "ok": not errors and not below_min,
            "errors": errors + ([f"Order is {total_lb:g} lb; the wholesale minimum is {MIN_ORDER_LB} lb."] if below_min else []),
            "total_lb": total_lb,
            "price_tier": TIER_NAMES[ti],
            "lines": out_lines,
            "subtotal": round(subtotal, 2),
            "shipping": shipping,
            "total": round(subtotal + shipping, 2),
            "ground": ground,
            "country": country,
        }

    def check_existing_customer(self, email: str = "", business_name: str = "") -> dict:
        email = (email or "").strip().lower()
        name = (business_name or "").strip().lower()
        domain = email.split("@", 1)[1] if "@" in email else ""
        for c in self.customers:
            c_email = c["contact_email"].lower()
            if (email and email == c_email) or (domain and c_email.endswith("@" + domain)) or (
                name and name == c["business_name"].lower()
            ):
                return {"found": True, "account": c}
        return {"found": False}
