"""Entry point of the web app: streamlit run web_app.py"""

import os

import streamlit as st

from config import LidlConfig

has_data = os.path.exists(LidlConfig.RECEIPTS_JSON_FILE)

dashboard = st.Page("dashboard.py", title="Dashboard", icon=":material/bar_chart:", url_path="dashboard", default=has_data)
receipts = st.Page(
    "webapp/receipts_page.py", title="Kassenbons holen", icon=":material/receipt_long:",
    url_path="kassenbons", default=not has_data,
)

page = st.navigation([dashboard, receipts])
with st.sidebar:
    st.html('<a href="/logout" target="_self">Abmelden</a>')
page.run()
