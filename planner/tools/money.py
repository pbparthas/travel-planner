"""Currency conversion (Frankfurter, free, no key) and a budget calculator."""

import json

import requests
from smolagents import tool

from planner.config import HEADERS, HTTP_TIMEOUT

FX_URLS = ["https://api.frankfurter.dev/v1/latest", "https://api.frankfurter.app/latest"]


@tool
def convert_currency(amount: float, from_currency: str, to_currency: str) -> str:
    """Convert money between currencies at today's reference rate (European Central Bank data).

    Args:
        amount: The amount to convert.
        from_currency: 3-letter code, e.g. "USD".
        to_currency: 3-letter code, e.g. "INR".
    """
    src, dst = from_currency.upper().strip(), to_currency.upper().strip()
    if src == dst:
        return f"{amount} {src} = {amount} {dst}"
    last_error = ""
    for url in FX_URLS:
        try:
            resp = requests.get(url, params={"base": src, "from": src, "symbols": dst, "to": dst},
                                headers=HEADERS, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            rate = data["rates"][dst]
            return f"{amount} {src} = {round(amount * rate, 2)} {dst} (rate {rate}, date {data.get('date')})"
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
    return f"Error: currency conversion failed ({last_error}). Check the currency codes."


@tool
def check_budget(budget: float, items_json: str) -> str:
    """Add up planned costs and compare them with the budget. Use it before giving the final plan.

    Args:
        budget: Total budget for the whole trip, in the trip's currency.
        items_json: JSON list of cost lines, each {"item": str, "amount": number}, e.g.
            '[{"item": "Hotel, 3 nights", "amount": 9000}, {"item": "Food", "amount": 6000}]'.
    """
    try:
        items = json.loads(items_json)
        total = round(sum(float(i["amount"]) for i in items), 2)
    except Exception as exc:
        return f"Error: items_json must be a JSON list of {{'item', 'amount'}} objects ({exc})"
    lines = [f"- {i['item']}: {i['amount']}" for i in items]
    status = "WITHIN budget" if total <= budget else "OVER budget"
    left = round(budget - total, 2)
    return "\n".join(lines + [f"Total: {total} of {budget} → {status} (remaining {left})"])
