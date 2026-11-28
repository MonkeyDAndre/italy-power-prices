"""Ember benchmark panel: our value next to the published figure."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import data

COLUMNS = [
    "id",
    "description",
    "ember_value",
    "our_value",
    "difference",
    "unit",
    "status",
    "note",
    "source",
]


def panel(ids: list[str]) -> None:
    rows = [r for r in data.load_replication() if r["id"] in ids]
    with st.expander("Ember benchmark — does the pipeline reproduce the published figure?"):
        if not rows:
            st.info("Replication report not available. Run `italy-power replicate`.")
            return
        table = pd.DataFrame(rows)[COLUMNS]
        st.dataframe(table, hide_index=True, use_container_width=True)
