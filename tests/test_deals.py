"""Tests for the offer comparison."""

from datetime import date

from webapp.deals import STAPLES, best_offer, history, offer_unit
from webapp.offers import Offer, _expected, _join, _price

TOMATO = next(s for s in STAPLES if s.bring == "Tomaten")
LINES = [(date(2026, 12, d), "Tomaten Strauch", "kg", p) for d, p in ((1, 2.49), (8, 2.49), (15, 0.99), (22, 2.49), (29, 2.49))]
TODAY = date(2027, 1, 1)


def offer(name, details, price, always=False):
    return Offer(name, details, price, 1, 0, always)


def test_prices_and_hyphenation():
    assert [_price(t) for t in ("1.69*", "0.99", "2.-", "-.79", "1 kg")] == [1.69, 0.99, 2.0, 0.79, None]
    assert _join("Gemüse\u00ad zwiebeln und Gesell- schaft") == "Gemüsezwiebeln und Gesellschaft"
    assert abs(_expected("Je 1,1 kg 1 kg = 3.63") - 3.99) < 0.01


def test_usual_price_ignores_offers_and_rhythm_is_known():
    past = history(TOMATO, LINES, TODAY)
    assert past.usual["kg"] == 2.49 and past.best["kg"] == 0.99 and past.gap == 7


def test_only_real_offers_for_the_same_unit_count():
    past = history(TOMATO, LINES, TODAY)
    good = offer("Rispentomaten, lose", "Ursprung: Spanien Klasse I Je 1 kg", 1.49)
    assert offer_unit(good) == "kg"
    assert best_offer(TOMATO, [good], past)[0] is good
    for other in (
        offer("Rispentomaten, lose", "Ursprung: Spanien Je 1 kg", 2.45),  # hardly cheaper
        offer("Rispentomaten, lose", "Ursprung: Spanien Je 1 kg", 1.49, always=True),  # everyday price
        offer("Tomatensauce", "Versch. Sorten. Je 1 kg", 1.49),  # not fresh
        offer("Rispentomaten", "Ursprung: Spanien Je 500 g", 1.49),  # unit without own price
    ):
        assert best_offer(TOMATO, [other], past) is None


def test_week_choice_and_nothing_is_sent_twice(tmp_path, monkeypatch):
    import json
    from webapp import deals
    from webapp.offers import Leaflet

    now = Leaflet("a", date(2026, 12, 28), date(2027, 1, 2), "x")
    fireworks = Leaflet("b", date(2026, 12, 29), date(2027, 1, 1), "x")
    coming = Leaflet("c", date(2027, 1, 4), date(2027, 1, 9), "x")
    sheets = [fireworks, now, coming]
    assert deals.pick_week(sheets, date(2026, 12, 30), False) is now
    assert deals.pick_week(sheets, date(2027, 1, 3), False) is coming

    posts = []
    monkeypatch.setattr(deals, "SENT_FILE", tmp_path / "sent.json")
    monkeypatch.setattr(deals, "CONFIG_FILE", tmp_path / "ha.json")
    (tmp_path / "ha.json").write_text(json.dumps({"webhook": "http://x"}))
    reply = type("R", (), {"raise_for_status": lambda self: None})()
    monkeypatch.setattr(deals.requests, "post", lambda url, json, timeout: posts.append(json) or reply)
    a, b, c = ({"name": n, "kind": k} for n, k in (("A", "offer"), ("B", "due"), ("C", "offer")))
    assert deals.send({"start": "1", "items": [a, b]}) == 2
    assert deals.send({"start": "1", "items": [a, b]}) == 0
    assert deals.send({"start": "1", "items": [a, c, {"name": "D", "kind": "due"}]}) == 1
    assert deals.send({"start": "2", "items": [a]}) == 1
    assert [p["replace"] for p in posts] == [True, False, True]
