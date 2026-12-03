import os
from pathlib import Path
import pandas as pd
import psycopg2
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="AirWatch India - Findings", layout="wide")

# The SQL files live in the repo's sql/ folder, so the same query is on GitHub and on this page.
SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def secret(name):
    try:
        return str(st.secrets[name]).strip()
    except Exception:
        from dotenv import load_dotenv
        load_dotenv(r"C:\Users\HP\.env")
        return (os.getenv(name) or "").strip()


@st.cache_data(ttl=3600)
def run_sql_file(filename):
    sql = (SQL_DIR / filename).read_text(encoding="utf-8")
    conn = psycopg2.connect(secret("DATABASE_URL"), connect_timeout=30)
    try:
        df = pd.read_sql(sql, conn)
    finally:
        conn.close()
    return sql, df


st.title("Findings")
st.write("What the data shows so far. Each finding has a chart, a short explanation and the exact SQL used. "
         "Numbers update automatically as new hourly data arrives.")

# ---------------- Finding 1 ----------------
st.header("1. Daily pollution cycle")
try:
    sql1, df1 = run_sql_file("01_daily_cycle.sql")
    df1["avg_pm25"] = pd.to_numeric(df1["avg_pm25"])
    fig = px.line(df1, x="hour_ist", y="avg_pm25", color="city", markers=True,
                  labels={"hour_ist": "Hour of day (Indian time)", "avg_pm25": "Average PM2.5 (µg/m³)"})
    fig.update_xaxes(dtick=2)
    st.plotly_chart(fig, width="stretch")

    peaks = df1.loc[df1.groupby("city")["avg_pm25"].idxmax(), ["city", "hour_ist", "avg_pm25"]]
    lows = df1.loc[df1.groupby("city")["avg_pm25"].idxmin(), ["city", "hour_ist", "avg_pm25"]]
    summary = peaks.merge(lows, on="city", suffixes=("_worst", "_cleanest"))
    summary["worst hour"] = summary["hour_ist_worst"].map(lambda h: f"{h:02d}:00")
    summary["cleanest hour"] = summary["hour_ist_cleanest"].map(lambda h: f"{h:02d}:00")
    summary["worst vs cleanest"] = (summary["avg_pm25_worst"] / summary["avg_pm25_cleanest"]).round(1).astype(str) + "x"
    st.dataframe(summary[["city", "worst hour", "cleanest hour", "worst vs cleanest"]],
                 hide_index=True, width="stretch")
    st.markdown("**What it means:** pollution follows a daily rhythm. For runners, the cleanest hour in "
                "the table is the best time to exercise outdoors. Diwali (7-10 Nov 2026) is left out so "
                "festival spikes do not distort the usual pattern.")
    st.caption(f"Based on {int(df1['readings'].sum()):,} hourly station readings.")
    with st.expander("Show SQL"):
        st.code(sql1, language="sql")
except Exception as e:
    st.error(f"Could not load this finding: {e}")
