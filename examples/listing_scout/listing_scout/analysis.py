"""The calculations. They are code and not left to the model, so the same home always gets the same numbers."""

from statistics import median

ENOUGH_SALES = 3        # with fewer, one odd sale decides the result


def price_comparison(listing: dict, sales: list[dict]) -> dict:
    """The price per square foot of a listing, against the homes that sold in the same area."""
    asked = listing["price"] / listing["sqft"]
    found = [s["price"] / s["sqft"] for s in sales if s["area"] == listing["area"]]
    result = {"listing_id": listing["id"], "address": listing["address"], "asking_per_sqft": round(asked),
              "sales_used": len(found), "enough_sales": len(found) >= ENOUGH_SALES}
    if found:
        middle = median(found)
        result |= {"median_sold_per_sqft": round(middle), "difference_percent": round(100 * (asked / middle - 1), 1)}
    return result


def monthly_costs(listing: dict, down_percent: float, rate_percent: float) -> dict:
    """A 30 year fixed loan, with tax and HOA. A cost that the listing does not give is named, and not counted as 0."""
    loan, rate, months = listing["price"] * (1 - down_percent / 100), rate_percent / 1200, 360
    payment = loan * rate / (1 - (1 + rate) ** -months) if rate else loan / months
    parts = {"loan_payment": round(payment), "tax": round(listing["tax_yearly"] / 12), "hoa": listing["hoa_monthly"]}
    return {"listing_id": listing["id"], "loan_years": 30, "down_payment": round(listing["price"] - loan),
            "loan_amount": round(loan), **parts,
            "total": sum(v for v in parts.values() if v is not None),
            "missing_from_total": [k for k, v in parts.items() if v is None] + ["insurance"]}
