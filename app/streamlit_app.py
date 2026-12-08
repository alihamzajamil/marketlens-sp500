"""MarketLens dashboard: `uv run streamlit run app/streamlit_app.py`.

Eight sections, one per research question. Every page reads the tables the
milestone scripts precomputed under ``data/processed/`` and ``data/results/``;
the app never downloads data or fits a model.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="MarketLens", page_icon=":material/insights:", layout="wide")

SECTIONS = [
    st.Page("sections/overview.py", title="Overview", icon=":material/home:", default=True),
    st.Page("sections/performance.py", title="Returns and risk", icon=":material/trending_up:"),
    st.Page("sections/crashes.py", title="Crashes and recovery", icon=":material/trending_down:"),
    st.Page("sections/calendar.py", title="Calendar effects", icon=":material/calendar_month:"),
    st.Page("sections/economy.py", title="The economy", icon=":material/account_balance:"),
    st.Page("sections/forecasts.py", title="Forecasts", icon=":material/model_training:"),
    st.Page("sections/strategies.py", title="Timing strategies", icon=":material/tune:"),
    st.Page("sections/lump_sum.py", title="Lump sum or instalments", icon=":material/savings:"),
]

st.navigation(SECTIONS).run()
st.sidebar.caption(
    "Historical analysis of the S&P 500. Not investment advice: past market behaviour "
    "does not guarantee future results."
)
