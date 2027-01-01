"""Explore the public Lidl leaflets (prints what they contain)."""
import json, re, collections, html
import requests
S = requests.Session()
t = S.get("https://www.lidl.de/c/online-prospekte/s10005610", timeout=25).text
ids = list(dict.fromkeys(re.findall(r"/l/prospekte/(aktionsprospekt-[a-z0-9-]+)", t)))
print(ids)
v = S.get(f"https://www.lidl.de/l/prospekte/{ids[-1]}/ar/0", timeout=25)
print("VIEW", v.status_code, len(v.text), v.url, set(re.findall(r"https://[a-z.-]*(?:leaflet|schwarz)[a-z./0-9-]*", v.text)))
for i in ids:
    r = S.get("https://endpoints.leaflets.schwarz/v4/flyer", params={"flyer_identifier": i, "region_id": 0, "region_code": 0}, timeout=25)
    print("FLY", i, r.status_code, len(r.text))
    if not r.ok: print(r.text[:200]); continue
    f = r.json().get("flyer", r.json())
    print(list(f)[:60]); print({k: f.get(k) for k in ("title", "startDate", "endDate", "offerStartDate", "offerEndDate", "pdfUrl", "hiResPdfUrl")})
    pr = f.get("products") or {}; pr = list(pr.values()) if isinstance(pr, dict) else pr
    print("PRODUCTS", len(pr), json.dumps(pr[:1], ensure_ascii=False)[:700]); print("TITLES", "; ".join(f"{p.get('title')}={p.get('price')}" for p in pr[:70]))
    pg = f.get("pages") or []; print("PAGES", len(pg), json.dumps(pg[1] if len(pg) > 1 else pg, ensure_ascii=False)[:600])
