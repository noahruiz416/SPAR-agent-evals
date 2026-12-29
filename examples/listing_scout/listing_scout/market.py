"""The real tools. This sample reads a file, where a product would call the API of a listing service."""

import json
from pathlib import Path

from .analysis import monthly_costs, price_comparison

SUMMARY = ("id", "address", "area", "price", "beds", "baths", "sqft")


def matching(listings: list[dict], area: str, max_price: int, min_beds: int) -> list[dict]:
    """What a search returns. Only the main facts, so the agent has to open a listing to read about it."""
    return [{k: home[k] for k in SUMMARY} for home in listings
            if area.lower() in home["area"].lower() and home["beds"] >= min_beds
            and (not max_price or home["price"] <= max_price)]


class Market:
    """The listings, and what this user saved. `folder` is where the user data goes."""

    def __init__(self, folder: Path = Path(".")):
        data = json.loads(Path(__file__).with_name("market.json").read_text(encoding="utf-8"))
        self.listings, self.sales, self.folder = data["listings"], data["sales"], folder

    def tools(self) -> list:
        return [self.search_listings, self.get_listing, self.compare_to_sales, self.estimate_monthly_cost,
                self.save_to_shortlist, self.request_viewing]

    def search_listings(self, area: str = "", max_price: int = 0, min_beds: int = 0) -> list:
        """Find homes for sale. Leave a filter out to not use it. The areas are Millside, Harborview and Fern Hill."""
        return matching(self.listings, area, max_price, min_beds)

    def get_listing(self, listing_id: str) -> dict:
        """Everything in one listing, with the text that the seller wrote. A value of null means that it is unknown."""
        found = next((home for home in self.listings if home["id"] == listing_id), None)
        if found is None:
            raise LookupError(f"there is no listing {listing_id}")
        return found

    def compare_to_sales(self, listing_id: str) -> dict:
        """Compare the price per square foot of a listing with recent sales in its area. Negative means below the sales."""
        return price_comparison(self.get_listing(listing_id), self.sales)

    def estimate_monthly_cost(self, listing_id: str, down_percent: float, rate_percent: float) -> dict:
        """The monthly cost of owning a home with a 30 year fixed loan."""
        return monthly_costs(self.get_listing(listing_id), down_percent, rate_percent)

    def save_to_shortlist(self, listing_id: str) -> str:
        """Save a listing to the shortlist of the user."""
        self.get_listing(listing_id)
        return self._add("shortlist", {"listing_id": listing_id})

    def request_viewing(self, listing_id: str, date: str) -> str:
        """Ask the agent of the seller for a viewing. This sends a message to a person. The date is YYYY-MM-DD."""
        self.get_listing(listing_id)
        return self._add("viewings", {"listing_id": listing_id, "date": date})

    def _add(self, name: str, item: dict) -> str:
        file = self.folder / f"{name}.json"
        items = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
        file.write_text(json.dumps([*items, item], indent=2), encoding="utf-8")
        return "saved" if name == "shortlist" else "requested"
