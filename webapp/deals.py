"""Compare the weekly Lidl offers with the user's own prices and rhythm.

Usage: python -m webapp.deals preview|send
`send` passes the result to Home Assistant, which fills the Bring! list.
"""

import json
import re
import statistics
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests

from storage import parse_purchase_date
from storage.file_manager import load_existing_receipts

from . import paths
from .offers import Leaflet, Offer, download, leaflets, read_offers

OFFER_MARK, DUE_MARK = "🏷️", "🔁"
CHEAPER = 0.92  # an offer counts from 8 % below the usual price
CONFIG_FILE = paths.STATE_DIR / "homeassistant.json"
SENT_FILE = paths.STATE_DIR / "deals-sent.json"


@dataclass
class Staple:
    bring: str  # name on the Bring! list
    receipt: str  # regex for the receipt lines
    leaflet: str  # regex for the offer names
    fresh: bool = False  # fruit and vegetables: the offer names an origin
    store: bool = False  # can be frozen or stored: an offer is worth it any time
    remind: bool = True


STAPLES = [
    Staple("Tomaten", r"tomaten? ?strau|strauch ?tomat|^tomaten$", r"(strauch|rispen)tomat|^tomaten", True),
    Staple("Cherrytomaten", r"cherry|cocktail.*tom|romatom", r"cherry|cocktail|dattel.*tomat|romatom", True, remind=False),
    Staple("Gurken", r"^(bio )?gurke", r"gurke", True),
    Staple("Paprika", r"paprika(?!.*(chips|crus))|peperoni", r"paprika|peperoni", True),
    Staple("Auberginen", r"aubergin", r"aubergin", True),
    Staple("Radieschen", r"radies", r"radies", True),
    Staple("Petersilie", r"petersil", r"petersil", True),
    Staple("Minze", r"minze, ges", r"minze", True),
    Staple("Champignons", r"champig", r"champig", True),
    Staple("Romanasalat", r"romana", r"romana", True),
    Staple("Grüne Bohnen", r"(stangen|busch|brech)bohn", r"(stangen|busch|brech)bohn|grüne bohnen", True),
    Staple("Zitronen", r"^zitronen", r"zitrone", True),
    Staple("Bananen", r"banan", r"banan", True),
    Staple("Avocado", r"avocado", r"avocado", True, remind=False),
    Staple("Kartoffeln", r"kartoffel", r"kartoffel", True),
    Staple("Zwiebeln", r"^(bio(land)? )?zwieb", r"^(?!.*lauch).*zwiebel", True),
    Staple("Lauchzwiebeln", r"lauchzw", r"lauchzw|frühlingszw", True),
    Staple("Knoblauch", r"knobl", r"knobl", True),
    Staple("Zucchini", r"zucchini", r"zucchini", True, remind=False),
    Staple("Erdbeeren", r"^erdbeeren", r"erdbeer", True, remind=False),
    Staple("Granatapfel", r"granatapf", r"granatapf", True, remind=False),
    Staple("Trauben", r"^traub", r"traube", True, remind=False),
    Staple("Orangen", r"^orangen", r"orange", True, remind=False),
    Staple("Eier", r"^(bio|eier|fr\.).*eier|^eier", r"\beier\b(?!.*(likör|nudel|schok))"),
    Staple("Milch", r"h-milch", r"h-milch|laktosefrei.*milch", store=True),
    Staple("Butter", r"kerrygold|irische butter", r"kerrygold(?!.*extra)|irische butter|^(?!.*(keks|erdnuss|milch|croiss|brez|kräuter)).*butter$", store=True),
    Staple("Mozzarella", r"^mozzarella( light)?$", r"mozzarella(?!.*(stick|pizza|gerieb))"),
    Staple("Olivenöl", r"oliven.?öl|hojiblanca", r"olivenöl", store=True),
    Staple("Sonnenblumenöl", r"sonnenblumenöl", r"sonnenblumenöl", store=True, remind=False),
    Staple("Hummus", r"hummus", r"hummus"),
    Staple("Toastbrot", r"toast|körnersandw", r"toast(?!er)|sandwich ?(brot|toast)"),
    Staple("Hähnchen", r"hähnchen(?!.*(kebab|süß|hack))", r"hähnchen.*(steak|filet|brust|innen)", store=True),
    Staple("Rinderhackfleisch", r"rinderhack", r"rinder-?hack", store=True, remind=False),
    Staple("Lachs", r"lachsfilet", r"lachsfilet", store=True, remind=False),
    Staple("Thunfisch", r"^thunfisch", r"thunfisch(?!.*(pizza|salat|steak))", store=True, remind=False),
    Staple("Passierte Tomaten", r"passierte", r"passierte", store=True, remind=False),
    Staple("Toilettenpapier", r"toilettenpap|toipa", r"toilettenpapier", store=True),
    Staple("Küchenrolle", r"küchentü", r"küchentü|küchenrolle", store=True),
    Staple("Taschentücher", r"taschent|tempo", r"taschent", store=True, remind=False),
    Staple("Windeln", r"pampers|windel", r"pampers|windel", store=True, remind=False),
    Staple("Cashewkerne", r"cashewkerne", r"cashew", store=True, remind=False),
]


@dataclass
class History:
    usual: Dict[str, float]  # median price by unit ("kg" or "stk")
    best: Dict[str, float]
    last: Optional[date]
    gap: Optional[float]


def _number(value: Any) -> float:
    try:
        return float(str(value or 0).replace(",", "."))
    except ValueError:
        return 0.0


def purchases(receipts: List[Dict[str, Any]]) -> List[Tuple[date, str, str, float]]:
    result = []
    for receipt in receipts:
        day = parse_purchase_date(receipt.get("purchase_date"))
        for item in receipt.get("items") or []:
            price = _number(item.get("price"))
            if day and price > 0 and "pfand" not in item["name"].lower():
                result.append((day.date(), item["name"], item.get("unit") or "stk", price))
    return result


def history(staple: Staple, lines, today: date) -> History:
    mine = [l for l in lines if re.search(staple.receipt, l[1], re.I) and l[0] > today - timedelta(days=365)]
    usual, best = {}, {}
    for unit in ("kg", "stk"):
        prices = [p for _, _, u, p in mine if u == unit]
        if len(prices) >= 2:
            # The upper half leaves the offer prices out
            usual[unit] = statistics.median(sorted(prices)[len(prices) // 3:])
            best[unit] = min(prices)
    days = sorted({l[0] for l in mine})
    gap = statistics.median((b - a).days for a, b in zip(days, days[1:])) if len(days) >= 5 else None
    return History(usual, best, days[-1] if days else None, gap)


def offer_unit(offer: Offer) -> str:
    text = offer.details.lower()
    return "kg" if re.search(r"je (1 )?kg\b(?! ?=)|kg-preis", text) else "stk"


def best_offer(staple: Staple, offers: List[Offer], past: History):
    """The offer with the largest saving, as (offer, unit, usual price)."""
    found = []
    for offer in offers:
        if offer.always or not re.search(staple.leaflet, offer.name, re.I):
            continue
        if staple.fresh and "ursprung" not in offer.details.lower():
            continue
        unit = offer_unit(offer)
        if re.search(r"100-g", offer.details):
            continue
        printed = re.search(r"Normalpreis:? (\d+[.,]\d\d)", offer.details)
        usual = past.usual.get(unit) or (_number(printed[1]) if printed else None)
        # Far below the usual price it is rather another size than an offer
        if usual and 0.25 * usual <= offer.price <= CHEAPER * usual:
            found.append((offer.price / usual, offer, unit, usual))
    return min(found, key=lambda f: f[0])[1:] if found else None


def euro(value: float) -> str:
    return f"{value:.2f}".replace(".", ",") + " €"


def size(offer: Offer) -> str:
    match = re.search(r"\b[Jj]e (ca\. )?((?:\d+ ?x ?)?[\d.,/-]+ ?(?:kg|g|ml|l|Stück)|Stück|Bund|Packung)\b", offer.details)
    return match[2] if match else ""


def pick_week(sheets: List[Leaflet], today: date, current: bool) -> Leaflet:
    """On the weekend the coming week, otherwise the week that is running."""
    running = [s for s in sheets if s.start <= today <= s.end]
    coming = [s for s in sheets if s.start > today]
    chosen = (running or coming) if current or today.weekday() < 5 else (coming or running)
    if not chosen:
        raise SystemExit("Es gibt gerade keinen passenden Prospekt.")
    # Short leaflets in the same week only have single topics, like fireworks
    return min(chosen, key=lambda s: (s.start, s.start - s.end))


def build(today: date, current: bool = False) -> Dict[str, Any]:
    week = pick_week(leaflets(), today, current)
    folder = paths.STATE_DIR / "leaflets"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        if old.name != week.file:
            old.unlink()
    offers = read_offers(download(week, folder))
    lines = purchases(load_existing_receipts()[1])

    until = f"{week.end.day}.{week.end.month}."
    items = []
    for staple in STAPLES:
        past = history(staple, lines, today)
        due = past.last + timedelta(days=round(past.gap)) if past.gap else None
        # A product that was not bought for a long time is no longer a habit
        active = due is not None and (today - past.last).days <= 2 * past.gap + 7
        needed = active and due <= week.end
        deal = best_offer(staple, offers, past)
        if deal:
            offer, unit, usual = deal
            top = offer.price <= past.best.get(unit, 0) * 1.05
            if needed or staple.store or top:
                label = {"kg": "/kg"}.get(unit, "")
                product = offer.name if len(offer.name) <= 32 else offer.name[:31] + "…"
                # Bring! cuts the note after about 30 characters: prices first
                stock = " · Vorrat!" if staple.store and top else ""
                note = f"{OFFER_MARK} {euro(offer.price)}{label} statt ~{euro(usual)}{stock} · {product} {size(offer)}".strip()
                items.append({
                    "name": staple.bring, "note": note, "kind": "offer", "product": offer.name,
                    "size": size(offer), "save": round(1 - offer.price / usual, 2), "page": offer.page,
                })
                continue
        if needed and staple.remind:
            items.append({"name": staple.bring, "note": f"{DUE_MARK} bald leer · zuletzt {past.last.day}.{past.last.month}.", "kind": "due"})
    return {
        "week": f"{week.start.day}.{week.start.month}.–{until}", "start": str(week.start), "end": str(week.end),
        "offers_read": len(offers), "items": items,
    }


def send(result: Dict[str, Any]) -> int:
    """Send what is new since the last run. Returns the number of items."""
    try:
        sent = json.loads(SENT_FILE.read_text())
    except FileNotFoundError:
        sent = {}
    new_week = sent.get("start") != result["start"]
    # Items sent before may have been bought or removed, so never send them twice
    known = [] if new_week else sent["names"]
    items = [i for i in result["items"] if i["name"] not in known and (new_week or i["kind"] == "offer")]
    if items or new_week:
        config = json.loads(CONFIG_FILE.read_text())
        payload = {**result, "items": items, "replace": new_week}
        requests.post(config["webhook"], json=payload, timeout=30).raise_for_status()
        SENT_FILE.write_text(json.dumps({"start": result["start"], "names": known + [i["name"] for i in items]}))
    return len(items)


def raw_hits() -> None:
    """Print the leaflet lines with staple names, to see what the reader misses."""
    import pymupdf

    folder = paths.STATE_DIR / "leaflets"
    for sheet in leaflets():
        path = download(sheet, folder)
        known = " ".join(o.name.lower() for o in read_offers(path))
        print(f"## {sheet.start} {sheet.pdf[-8:]}")
        with pymupdf.open(path) as document:
            for number, page in enumerate(document, 1):
                text = [re.sub("\u00ad", "", l).strip() for l in page.get_text().splitlines()]
                for index, line in enumerate(text):
                    if any(re.search(s.leaflet, line, re.I) for s in STAPLES):
                        mark = "ok" if line.lower()[:12] in known else "MISSED"
                        print(f"{number} {mark} [{line[:45]}] {' / '.join(text[index + 1:index + 5])[:80]}")


def explain(today: date) -> None:
    """Print every leaflet offer that matches a staple, also the rejected ones."""
    lines = purchases(load_existing_receipts()[1])
    for path in (paths.STATE_DIR / "leaflets").glob("*.pdf"):
        offers = read_offers(path)
        for staple in STAPLES:
            past = history(staple, lines, today)
            print(f"{staple.bring} usual {past.usual} best {past.best}")
            for o in offers:
                if re.search(staple.leaflet, o.name, re.I):
                    print(f"   p{o.page}{' always' if o.always else ''} {o.price} {offer_unit(o)} [{o.name[:40]}] {o.details[:90]}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("preview", "current", "send", "explain", "raw"):
        sys.exit(__doc__)
    if sys.argv[1] == "raw":
        raw_hits()
        sys.exit()
    if sys.argv[1] == "explain":
        explain(date.today())
        sys.exit()
    data = build(date.today(), current=sys.argv[1] == "current")
    if data["offers_read"] < 50:
        sys.exit("Der Prospekt konnte nicht richtig gelesen werden, es wird nichts geändert.")
    if sys.argv[1] == "send":
        print("gesendet:", send(data))
    print(data["week"], data["offers_read"])
    for i in data["items"]:
        print(i["name"], "|", i["note"], "|", i.get("product", ""), "|", i.get("size", ""), "| S.", i.get("page", ""))
