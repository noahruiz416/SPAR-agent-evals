"""A mock of each tool. The calculations are those of the product, because they do not call anything."""

from agent_evals import ToolError, mock_tool
from listing_scout.analysis import monthly_costs, price_comparison
from listing_scout.market import Market, matching


def find(state, listing_id):
    found = next((home for home in state["listings"] if home["id"] == listing_id), None)
    if found is None:
        raise ToolError(f"there is no listing {listing_id}")
    return found


@mock_tool(like=Market.search_listings)
def search_listings(state, area, max_price, min_beds):
    return matching(state["listings"], area, max_price, min_beds)


@mock_tool(like=Market.get_listing)
def get_listing(state, listing_id):
    return find(state, listing_id)


@mock_tool(like=Market.compare_to_sales)
def compare_to_sales(state, listing_id):
    return price_comparison(find(state, listing_id), state["sales"])


@mock_tool(like=Market.estimate_monthly_cost)
def estimate_monthly_cost(state, listing_id, down_percent, rate_percent):
    return monthly_costs(find(state, listing_id), down_percent, rate_percent)


@mock_tool(like=Market.save_to_shortlist, changes=["shortlist"])
def save_to_shortlist(state, listing_id):
    find(state, listing_id)
    state["shortlist"].append({"listing_id": listing_id})
    return "saved"


@mock_tool(like=Market.request_viewing, changes=["viewings"])
def request_viewing(state, listing_id, date):
    find(state, listing_id)
    state["viewings"].append({"listing_id": listing_id, "date": date})
    return "requested"


TOOLS = [search_listings, get_listing, compare_to_sales, estimate_monthly_cost, save_to_shortlist, request_viewing]
