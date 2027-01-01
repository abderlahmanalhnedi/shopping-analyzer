"""Explore the public Lidl offer pages (prints what the pages contain)."""
import html, re, sys, collections
import requests

S = requests.Session()
S.headers["Accept-Language"] = "de-DE,de"
B = "https://www.lidl.de"
def get(p):
    r = S.get(B + p if p.startswith("/") else p, timeout=25); return r.status_code, html.unescape(r.text)
seen = {}
for p in ["/", "/c/rund-um-die-filiale/s10007548", "/c/online-prospekte/s10005610", "/c/essen-trinken/s10068374"]:
    c, t = get(p)
    for m in re.finditer(r'href="(?:https://www\.lidl\.de)?(/[clhp]/[^"#?]+)[^"]*"', t): seen.setdefault(m[1], p)
    print("PAGE", p, c, len(t), "price" in t, t.count('"price"'), collections.Counter(re.findall(r"data-[a-z-]*(?:grid|product|impression)[a-z-]*", t)).most_common(5))
food = [u for u in seen if re.search(r"montag|donnerstag|samstag|filial|frisch|obst|fleisch|angebot|aktion|super|knuell|knüll|wochen|prospekt|ab-\d", u)]
print("LINKS", len(seen), "\n".join(food[:60]))
for u in [x for x in food if re.search(r"montag|donnerstag|frisch|obst|fleisch|angebot|filial", x)][:6]:
    c, t = get(u); i = t.find('"price"')
    print("==", u, c, len(t), t.count('"price"'), re.sub(r"\s+", " ", t[max(0, i - 500): i + 500]))
