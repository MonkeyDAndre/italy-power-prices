"""Methodology and quality: documentation, data-quality checks, Ember replication, sources."""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
from components import data

from italy_power import paths

st.set_page_config(page_title="Methodology and quality", layout="wide")

STATUS_COLOURS = {
    "match": "#d6f0dc",
    "pass": "#d6f0dc",
    "warn": "#fdecc8",
    "deviation": "#fbd9d9",
    "fail": "#fbd9d9",
}
LOCAL = r"(?!https?://|#|mailto:)[^)]*"
RELATIVE_IMAGE = re.compile(rf"!\[([^\]]*)\]\({LOCAL}\)")
RELATIVE_LINK = re.compile(rf"\[([^\]]*)\]\({LOCAL}\)")
FENCE = re.compile(r"^\s*(```|~~~)")


def _strip_prose(text: str) -> str:
    # images first, so a nested badge [![alt](img.png)](x.md) collapses to its alt text
    return RELATIVE_LINK.sub(r"\1", RELATIVE_IMAGE.sub(r"\1", text))


def strip_relative_links(text: str) -> str:
    """Reduce relative links and local images to their text; leave fenced code untouched."""
    out: list[str] = []
    prose: list[str] = []
    in_fence = False
    for line in text.split("\n"):
        if FENCE.match(line):
            if not in_fence:
                out.append(_strip_prose("\n".join(prose)))
                prose = []
            in_fence = not in_fence
            out.append(line)
        elif in_fence:
            out.append(line)
        else:
            prose.append(line)
    out.append(_strip_prose("\n".join(prose)))
    return "\n".join(out)


def render_doc(relative: str) -> None:
    path = paths.PROJECT_ROOT / relative
    if not path.exists():
        st.info(f"`{relative}` is not available in this deployment.")
        return
    st.markdown(strip_relative_links(path.read_text(encoding="utf-8")))


def colour_status(value: object) -> str:
    colour = STATUS_COLOURS.get(str(value).lower())
    return f"background-color: {colour}; color: #191919" if colour else ""


def quality_tab() -> None:
    report = data.load_quality()
    if not report:
        st.info("Quality report not available. Run `italy-power validate`.")
        return
    summary = report.get("summary", {})
    cols = st.columns(3)
    for col, key in zip(cols, ("pass", "warn", "fail"), strict=True):
        col.metric(f"Checks: {key}", int(summary.get(key, 0)))
    if report.get("generated_at"):
        st.caption(f"Report generated {report['generated_at']}")
    results = pd.DataFrame(report.get("results", []))
    if results.empty:
        st.info("The report contains no individual results.")
        return
    issues = results[results["status"] != "pass"]
    if issues.empty:
        st.success("All checks passed.")
        return
    statuses = sorted(issues["status"].unique())
    chosen = st.multiselect("Status", statuses, default=statuses, key="quality_status")
    shown = issues[issues["status"].isin(chosen)]
    st.caption(f"{len(shown)} of {len(issues)} non-pass results shown")
    st.dataframe(
        shown.style.map(colour_status, subset=["status"]), hide_index=True, width="stretch"
    )


def replication_tab() -> None:
    rows = data.load_replication()
    if not rows:
        st.info("Replication report not available. Run `italy-power replicate`.")
        return
    table = pd.DataFrame(rows)
    st.caption(
        "Status is shown as text and colour. A deviation does not fail the build; "
        "it is explained in the Methodology tab."
    )
    st.dataframe(
        table.style.map(colour_status, subset=["status"]), hide_index=True, width="stretch"
    )
    for row in rows:
        if row.get("status") == "deviation":
            note = row.get("note") or "no note recorded"
            st.warning(
                f"{row['id']}: known deviation, its benchmark is under verification "
                f"(our value {row.get('our_value')} vs {row.get('ember_value')} "
                f"{row.get('unit', '')}). "
                f"Note: {note}"
            )


st.title("Methodology and quality")
tab_method, tab_quality, tab_replication, tab_sources = st.tabs(
    ["Methodology", "Data quality", "Replication", "Sources & licences"]
)
with tab_method:
    render_doc("docs/methodology.md")
with tab_quality:
    quality_tab()
with tab_replication:
    replication_tab()
with tab_sources:
    render_doc("docs/data-sources.md")
