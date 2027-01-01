"""Page to log in to Lidl Plus and to fetch the receipts."""

import json
import os
import time
from datetime import datetime

import streamlit as st

from config import LidlConfig
from webapp import jobs, paths

LOGIN_URL = "/lidl"

st.set_page_config(layout="centered", page_title="Kassenbons holen")


def when(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d.%m.%Y um %H:%M Uhr")


def count_receipts() -> int:
    try:
        with open(LidlConfig.RECEIPTS_JSON_FILE, encoding="utf-8") as file:
            return len(json.load(file))
    except (FileNotFoundError, json.JSONDecodeError):
        return 0


@st.fragment(run_every=1.5)
def progress() -> None:
    if not jobs.is_running():
        st.rerun()
    status = jobs.read_status()
    total, current = status.get("total", 0), status.get("current", 0)
    if total:
        st.progress(min(current / total, 1.0), f"Kassenbon {current} von {total}")
    else:
        st.info("Suche nach Kassenbons …")
    st.caption("Du kannst die Seite schließen, der Abruf läuft weiter.")


def start(mode: str) -> None:
    jobs.start(mode)
    # Give the process time to take the lock, so the page shows it as running
    for _ in range(40):
        time.sleep(0.1)
        if jobs.is_running():
            break


# Coming back from the Lidl login ("Fertig"): fetch right away
if "abrufen" in st.query_params:
    st.query_params.clear()
    if not jobs.is_running():
        start("auto")

running = jobs.is_running()
status = jobs.read_status()
stored = count_receipts()

st.title("Kassenbons holen")
if status.get("last_success"):
    st.caption(f"{stored} Kassenbons gespeichert · zuletzt aktualisiert am {when(status['last_success'])}")
elif stored:
    st.caption(f"{stored} Kassenbons gespeichert")

if not running:
    if status.get("state") == "failed":
        st.error(status["message"])
    elif status.get("state") == "running":
        st.error("Der letzte Abruf wurde unterbrochen. Starte ihn bitte neu.")
    elif status.get("state") == "done":
        added = status.get("added", 0)
        text = {0: "Keine neuen Kassenbons.", 1: "1 neuer Kassenbon."}.get(added, f"{added} neue Kassenbons.")
        if status.get("mode") == "refresh":
            text = "Alle Kassenbons wurden neu eingelesen."
        if status.get("errors"):
            st.warning(f"{text} {status['errors']} konnten nicht gelesen werden.")
        else:
            st.success(text)

login_first = not stored or status.get("login_needed", False)

st.subheader("1. Bei Lidl Plus anmelden")
st.write(
    "Öffnet die Lidl-Seite auf deinem Server, auch vom Handy aus. Am besten meldest "
    "du dich mit E-Mail und Lidl-Passwort an. Die Anmeldung bleibt gespeichert."
)
st.link_button("Lidl-Anmeldung öffnen", LOGIN_URL, type="primary" if login_first else "secondary")

st.subheader("2. Kassenbons abrufen")
if running:
    progress()
else:
    st.write("Neue Kassenbons kommen auch automatisch dazu, viermal am Tag.")
    if st.button("Jetzt aktualisieren" if stored else "Alle Kassenbons holen", type="secondary" if login_first else "primary"):
        start("auto")
        st.rerun()

if stored:
    with st.expander("Daten verwalten"):
        st.write("Liest alle Kassenbons erneut ein, zum Beispiel nach einem Update. Vorher wird eine Sicherung angelegt.")
        if st.button("Alle neu einlesen", disabled=running):
            start("refresh")
            st.rerun()
        with open(LidlConfig.RECEIPTS_JSON_FILE, "rb") as file:
            st.download_button("Daten herunterladen (JSON)", file.read(), "lidl_receipts.json", "application/json")

if os.path.exists(paths.LOG_FILE) and status.get("state") == "failed":
    with st.expander("Technisches Protokoll"):
        st.code(paths.LOG_FILE.read_text(encoding="utf-8")[-4000:], language=None)
