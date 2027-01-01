"""Read the food offers from Lidl's official leaflets.

The leaflet data of Lidl's own viewer only lists online articles, so the food
offers come from the text of the leaflet PDF: product names are small text,
prices are large numbers close to them.
"""

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterator, List, Optional

import requests

OVERVIEW = "https://www.lidl.de/c/online-prospekte/s10005610"
FLYER = "https://endpoints.leaflets.schwarz/v4/flyer"
PRICE = re.compile(r"^(?:(\d{1,3})\.(\d\d)|(\d{1,3})\.-|-?\.(\d\d))\*?$")
DETAIL = re.compile(r"^(je\b|ursprung|klasse|\d+[ -]?(g|kg|ml|l)\b|versch|\d+ ?x|ca\.|gekühlt|tiefgef|1 (kg|l) ?=)", re.I)


@dataclass
class Leaflet:
    id: str
    start: date
    end: date
    pdf: str

    @property
    def file(self) -> str:
        """The name changes with every new edition of the leaflet."""
        return self.pdf.rsplit("/", 1)[-1]


@dataclass
class Offer:
    name: str
    details: str
    price: float
    page: int
    distance: float
    always: bool  # on a "Dauerhaft im Sortiment" page, not a weekly offer


def leaflets() -> List[Leaflet]:
    page = requests.get(OVERVIEW, timeout=30)
    page.raise_for_status()
    result = []
    for name in dict.fromkeys(re.findall(r"/l/prospekte/(aktionsprospekt-[a-z0-9-]+)", page.text)):
        reply = requests.get(FLYER, params={"flyer_identifier": name, "region_id": 0, "region_code": 0}, timeout=30)
        reply.raise_for_status()
        flyer = reply.json()["flyer"]
        result.append(Leaflet(
            name, date.fromisoformat(flyer["offerStartDate"]), date.fromisoformat(flyer["offerEndDate"]), flyer["pdfUrl"],
        ))
    return result


def download(leaflet: Leaflet, folder: Path) -> Path:
    path = folder / leaflet.file
    if not path.exists():
        with requests.get(leaflet.pdf, timeout=180, stream=True) as reply:
            reply.raise_for_status()
            with open(path.with_suffix(".part"), "wb") as file:
                for chunk in reply.iter_content(1 << 20):
                    file.write(chunk)
        path.with_suffix(".part").rename(path)
    return path


def _gap(a, b) -> float:
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return (dx * dx + dy * dy) ** 0.5


def _join(text: str) -> str:
    """Undo the hyphenation of the leaflet."""
    text = re.sub("\u00ad ?", "", text)
    return re.sub(r"(?<=[a-zäöüß])- (?=[a-zäöüß])(?!und |oder )", "", text)


def _price(text: str) -> Optional[float]:
    m = PRICE.match(text.replace(" ", ""))
    if not m:
        return None
    if m[1]:
        return float(f"{m[1]}.{m[2]}")
    return float(m[3]) if m[3] else float(f"0.{m[4]}")


def page_offers(page, number: int) -> Iterator[Offer]:
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"]).strip()
            if text and abs(line["dir"][0] - 1) < 0.02:
                lines.append((line["bbox"], max(s["size"] for s in line["spans"]), text))
    always = any("dauerhaft im sortiment" in t.lower() for _, _, t in lines)
    prices = [(b, s, _price(t)) for b, s, t in lines if s >= 16 and _price(t) is not None]

    # Stack name and detail lines that share a left edge into one text block
    small = sorted((l for l in lines if 6.5 <= l[1] <= 14 and _price(l[2]) is None), key=lambda l: (round(l[0][0]), l[0][1]))
    blocks = []
    for box, size, text in small:
        last = blocks[-1] if blocks else None
        if last and abs(last["box"][0] - box[0]) < 3 and -3 <= box[1] - last["box"][3] < 5 and not (size > last["size"] + 1):
            last["lines"].append((size, text))
            last["box"] = (min(last["box"][0], box[0]), last["box"][1], max(last["box"][2], box[2]), box[3])
            last["size"] = size
        else:
            blocks.append({"box": tuple(box), "size": size, "lines": [(size, text)]})
    products = []
    for block in blocks:
        top = block["lines"][0][0]
        name = [t for s, t in block["lines"] if s >= top - 0.6 and not DETAIL.match(t)]
        details = [t for s, t in block["lines"] if t not in name]
        if name and details and any(DETAIL.match(t) for t in details):
            products.append((block["box"], " ".join(name), " ".join(details)))
    for box, name, details in products:
        name, details = _join(name), _join(details)
        expected = _expected(details)
        if expected:
            # The printed price per kg confirms which price belongs to it
            fitting = [p for p in prices if abs(p[2] - expected) <= max(0.02, 0.01 * expected)]
        else:
            # The price must not belong to another product that is closer to it
            fitting = [
                p for p in prices if _gap(p[0], box) < 60
                and _gap(p[0], box) <= min(_gap(p[0], other) for other, _, _ in products) + 0.1
            ]
        if fitting:
            pbox, _, price = min(fitting, key=lambda p: _gap(p[0], box))
            yield Offer(name, details, price, number, round(_gap(pbox, box)), always)


def _expected(details: str) -> Optional[float]:
    """The pack price worked out from "Je 500 g 1 kg = 3.18"."""
    per = re.search(r"1 (kg|l) ?= ?(\d+\.\d\d)", details)
    pack = re.search(r"[Jj]e (?:ca\. )?(?:(\d+) ?x ?)?(\d+(?:,\d+)?) ?(kg|g|ml|l)\b", details)
    if not per or not pack or "/" in details[pack.start():pack.end() + 2]:
        return None
    amount = float(pack[2].replace(",", ".")) * (int(pack[1]) if pack[1] else 1)
    if pack[3] in ("g", "ml"):
        amount /= 1000
    return amount * float(per[2])


def read_offers(path: Path) -> List[Offer]:
    import pymupdf

    with pymupdf.open(path) as document:
        return [offer for number, page in enumerate(document, 1) for offer in page_offers(page, number)]


if __name__ == "__main__":
    import sys
    folder = Path("/tmp")
    for sheet in leaflets():
        found = read_offers(download(sheet, folder))
        print(f"\n### {sheet.start} {sheet.end} {len(found)}")
        for o in found:
            print(f"{o.page}{'D' if o.always else ''}|{o.name[:48]}|{o.details[:42]}|{o.price}|{o.distance}", end=" ¦ ")
