"""Explore the text layout of the official leaflet PDF."""
import subprocess, sys, requests, re
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", "/tmp/pm", "pymupdf"], check=True); sys.path.insert(0, "/tmp/pm")
import pymupdf
f = requests.get("https://endpoints.leaflets.schwarz/v4/flyer", params={"flyer_identifier": "aktionsprospekt-04-01-2027-09-01-2027-33b63b", "region_id": 0, "region_code": 0}, timeout=25).json()["flyer"]
b = requests.get(f["pdfUrl"], timeout=120).content; open("/tmp/l.pdf", "wb").write(b)
d = pymupdf.open("/tmp/l.pdf"); print(len(b), len(d), d[0].rect)
for n, p in enumerate(d):
    t = p.get_text()
    print(n + 1, len(t), len(re.findall(r"kg|g-Packung|Stück|Packung", t)), len(re.findall(r"\d+[.,]\d\d", t)), end=" | ")
print()
for n in (1, 2, 4):
    print("#### PAGE", n + 1)
    for bl in d[n].get_text("dict")["blocks"]:
        for l in bl.get("lines", []):
            s = "".join(x["text"] for x in l["spans"]).strip()
            if s: print(f'{l["bbox"][0]:.0f},{l["bbox"][1]:.0f},{l["bbox"][2]:.0f},{l["bbox"][3]:.0f},{l["spans"][0]["size"]:.0f}:{s[:60]}', end=" ¦ ")
    print()
