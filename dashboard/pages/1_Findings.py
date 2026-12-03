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

# ---------------- Finding 2 ----------------
st.header("2. The Diwali effect")
try:
    sql2, df2 = run_sql_file("02_diwali_effect.sql")
    for c in ("avg_pm25", "peak_pm25"):
        df2[c] = pd.to_numeric(df2[c])
    df2["period"] = df2["period"].str[3:]
    fig2 = px.bar(df2, x="city", y="avg_pm25", color="period", barmode="group",
                  category_orders={"period": ["Before", "Diwali", "After"]},
                  labels={"avg_pm25": "Average PM2.5 (µg/m³)", "city": "", "period": ""})
    st.plotly_chart(fig2, width="stretch")

    wide = df2.pivot(index="city", columns="period", values="avg_pm25")
    peak = df2[df2["period"] == "Diwali"].set_index("city")["peak_pm25"]
    tbl = pd.DataFrame({
        "before": wide.get("Before"),
        "during Diwali": wide.get("Diwali"),
        "after": wide.get("After"),
        "rise during Diwali": (wide.get("Diwali") / wide.get("Before")).round(1).astype(str) + "x",
        "highest hourly reading": peak,
    }).reset_index()
    st.dataframe(tbl, hide_index=True, width="stretch")
    st.markdown("**What it means:** Diwali fireworks push PM2.5 far above normal for a few days. "
                "The 'after' column shows whether the air recovered or stayed high, since winter "
                "weather also traps pollution in November. This is why the forecast treats Diwali "
                "as a special event.")
    st.caption("Windows (Indian dates): before = 31 Oct-6 Nov, Diwali = 7-10 Nov, after = 11-17 Nov 2026. "
               f"Based on {int(df2['readings'].sum()):,} hourly station readings.")
    with st.expander("Show SQL"):
        st.code(sql2, language="sql")
except Exception as e:
    st.error(f"Could not load this finding: {e}")

# ---------------- Finding 3 ----------------
st.header("3. Air quality varies a lot inside one city")
try:
    sql3, df3 = run_sql_file("03_station_spread.sql")
    df3["avg_pm25"] = pd.to_numeric(df3["avg_pm25"])
    df3["station_short"] = df3["station"].str.split(",").str[0]
    fig3 = px.strip(df3, x="city", y="avg_pm25", hover_name="station",
                    labels={"avg_pm25": "Average PM2.5 (µg/m³), last 14 days", "city": ""})
    fig3.update_traces(marker=dict(size=12))
    st.plotly_chart(fig3, width="stretch")

    g = df3.groupby("city")
    tbl3 = pd.DataFrame({
        "stations": g.size(),
        "dirtiest station": g.apply(lambda d: d.loc[d["avg_pm25"].idxmax(), "station_short"]),
        "dirtiest PM2.5": g["avg_pm25"].max(),
        "cleanest station": g.apply(lambda d: d.loc[d["avg_pm25"].idxmin(), "station_short"]),
        "cleanest PM2.5": g["avg_pm25"].min(),
    })
    tbl3["dirtiest vs cleanest"] = (tbl3["dirtiest PM2.5"] / tbl3["cleanest PM2.5"]).round(1).astype(str) + "x"
    st.dataframe(tbl3.reset_index(), hide_index=True, width="stretch")
    st.markdown("**What it means:** one number for a whole city hides big differences between "
                "neighbourhoods. Each dot is one monitoring station. For a runner, the nearest station "
                "matters more than the city average, which is why the dashboard has a station explorer.")
    st.caption(f"Last 14 days, stations with at least 100 hourly readings. "
               f"Based on {int(df3['readings'].sum()):,} readings from {len(df3)} stations.")
    with st.expander("Show SQL"):
        st.code(sql3, language="sql")
except Exception as e:
    st.error(f"Could not load this finding: {e}")

# ---------------- Finding 4 ----------------
st.header("4. Weekdays vs weekends")
try:
    sql4, df4 = run_sql_file("04_weekday_weekend.sql")
    df4["avg_pm25"] = pd.to_numeric(df4["avg_pm25"])
    fig4 = px.bar(df4, x="city", y="avg_pm25", color="day_type", barmode="group",
                  category_orders={"day_type": ["Weekday", "Weekend"]},
                  labels={"avg_pm25": "Average PM2.5 (µg/m³)", "city": "", "day_type": ""})
    st.plotly_chart(fig4, width="stretch")

    wide4 = df4.pivot(index="city", columns="day_type", values="avg_pm25")
    tbl4 = pd.DataFrame({
        "weekday PM2.5": wide4.get("Weekday"),
        "weekend PM2.5": wide4.get("Weekend"),
    })
    tbl4["weekday vs weekend"] = (tbl4["weekday PM2.5"] / tbl4["weekend PM2.5"]).round(2).astype(str) + "x"
    st.dataframe(tbl4.reset_index(), hide_index=True, width="stretch")
    st.markdown("**What it means:** the weekday and weekend gap is small and mixed across cities. "
                "Delhi-NCR is about the same on both days, and the other cities go up on some days and down on others. "
                "So day of the week matters less here than the time of day.")
    st.caption("Last 60 days, Diwali excluded, Indian time. Weekends are Saturday and Sunday. "
               "Weather changes over 60 days can blur this effect, so read the gap as a trend, not a fixed number.")
    with st.expander("Show SQL"):
        st.code(sql4, language="sql")
except Exception as e:
    st.error(f"Could not load this finding: {e}")

# ---------------- Finding 5 ----------------
st.header("5. Why the AQI numbers differ between apps")
try:
    sql5, df5 = run_sql_file("05_scale_gap.sql")
    for c in ("avg_hourly_pm25", "highest_hour_pm25", "pct_hours_above_250"):
        df5[c] = pd.to_numeric(df5[c])
    fig5 = px.bar(df5, x="city", y=["avg_hourly_pm25", "highest_hour_pm25"], barmode="group",
                  labels={"value": "PM2.5 (µg/m³)", "city": "", "variable": ""})
    st.plotly_chart(fig5, width="stretch")

    tbl5 = df5.rename(columns={
        "city": "city", "avg_hourly_pm25": "average hourly PM2.5",
        "highest_hour_pm25": "highest single hour", "pct_hours_above_250": "% of hours above 250",
    })[["city", "average hourly PM2.5", "highest single hour", "% of hours above 250"]]
    st.dataframe(tbl5, hide_index=True, width="stretch")
    st.markdown("**What it means:** the official AQI averages 24 hours and is capped at 500, so it moves "
                "slowly. Apps that use the US scale react to the latest hour and are not capped, so their "
                "number can jump higher. Both can be right; they answer different questions. This dashboard "
                "shows the official view on the main page and the live hourly view on its own card.")
    st.caption("Last 7 days, all stations. Compares the same hourly readings under the two approaches.")
    with st.expander("Show SQL"):
        st.code(sql5, language="sql")
except Exception as e:
    st.error(f"Could not load this finding: {e}")
