import os
import re
import pandas as pd
import psycopg2
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

st.set_page_config(page_title="AirWatch India", layout="wide")


def secret(name, required=False):
    """Read a secret from Streamlit Cloud, or from the .env file on a laptop."""
    try:
        return str(st.secrets[name]).strip()
    except Exception:
        from dotenv import load_dotenv
        load_dotenv(r"C:\Users\HP\.env")
        value = (os.getenv(name) or "").strip()
        if required and not value:
            st.error(f'{name} not found. Add it under Settings > Secrets as: {name} = "..."')
            st.stop()
        return value


def db_url():
    return secret("DATABASE_URL", required=True)


@st.cache_data(ttl=600)
def q(sql, params=None):
    conn = psycopg2.connect(db_url(), connect_timeout=30)
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        cur.close()
        return pd.DataFrame(rows, columns=cols)
    finally:
        conn.close()


def write(statements):
    """Run several (sql, params) statements in one transaction. Not cached."""
    conn = psycopg2.connect(db_url(), connect_timeout=30)
    try:
        cur = conn.cursor()
        result = None
        for sql, params in statements:
            cur.execute(sql, params)
            if cur.description:
                result = cur.fetchall()
        conn.commit()
        cur.close()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def brevo_send(to_email, subject, text):
    """Send one email through Brevo. Raises an error if it fails."""
    api_key = secret("BREVO_API_KEY")
    sender = secret("SENDER_EMAIL")
    if not api_key or not sender:
        raise RuntimeError("BREVO_API_KEY or SENDER_EMAIL is missing")
    r = requests.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={"api-key": api_key, "content-type": "application/json",
                 "accept": "application/json"},
        json={"sender": {"name": "AirWatch India", "email": sender},
              "to": [{"email": to_email}],
              "subject": subject,
              "textContent": text},
        timeout=30,
    )
    if r.status_code not in (200, 201, 202):
        raise RuntimeError(f"Brevo error {r.status_code}")


def base_url():
    return secret("DASHBOARD_URL").rstrip("/")


def send_confirmation(to_email, token, city, limit, change=False):
    """Send the 'please confirm' email."""
    base = base_url()
    if not base:
        raise RuntimeError("DASHBOARD_URL is missing")
    link = f"{base}/?confirm={token}"
    if change:
        subject = "Please confirm your new AirWatch India alert settings"
        intro = (f"Someone (hopefully you) asked to change the alert settings for this email to: "
                 f"{city}, alert above AQI {limit}.\n\n"
                 f"Your current settings stay the same until you confirm.\n\n")
    else:
        subject = "Please confirm your AirWatch India alerts"
        intro = (f"Someone (hopefully you) asked to receive air quality alerts from AirWatch India "
                 f"for {city}, when the AQI goes above {limit}.\n\n")
    text = (
        "Hello,\n\n" + intro +
        f"Please confirm by opening this link:\n{link}\n\n"
        "If you did not ask for this, just ignore this email and nothing will change.\n"
    )
    brevo_send(to_email, subject, text)


def category(a):
    if pd.isna(a):
        return "n/a"
    a = float(a)
    return ("Good" if a <= 50 else "Satisfactory" if a <= 100 else "Moderate" if a <= 200
            else "Poor" if a <= 300 else "Very Poor" if a <= 400 else "Severe")


CAT_ORDER = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"]
CAT_COLORS = {"Good": "#00B050", "Satisfactory": "#92D050", "Moderate": "#FFC000",
              "Poor": "#FF7F27", "Very Poor": "#E53935", "Severe": "#7E0023"}


# US EPA breakpoints (PM2.5 uses the 2024 revision). Above the top band the same slope is
# kept, so values above 500 are possible, as on aqi.in.
US_PM25 = [(0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
           (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)]
US_PM10 = [(0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150),
           (255, 354, 151, 200), (355, 424, 201, 300), (425, 604, 301, 500)]


def us_index(c, bps):
    """US AQI sub-index for one pollutant concentration (not capped at 500)."""
    if c is None or pd.isna(c):
        return float("nan")
    for lo, hi, ilo, ihi in bps:
        if c <= hi:
            return ilo + (max(c, lo) - lo) * (ihi - ilo) / (hi - lo)
    lo, hi, ilo, ihi = bps[-1]
    return ilo + (c - lo) * (ihi - ilo) / (hi - lo)


CAT_EMOJI = {"Good": "🟢", "Satisfactory": "🟩", "Moderate": "🟨",
             "Poor": "🟧", "Very Poor": "🟥", "Severe": "🟫"}


def short_name(name):
    """'Padmapukur, Howrah - WBPCB' -> 'Padmapukur, Howrah'"""
    return str(name).split(" - ")[0]


def trim(text, n=24):
    """Keep card lines on one row so the cards stay aligned."""
    text = str(text)
    return text if len(text) <= n else text[: n - 1] + "…"


def advice(aqi):
    """General precautions for each CPCB AQI band (not medical advice)."""
    if aqi <= 50:
        tips = ["Air quality is good. A great time for outdoor exercise and fresh air.",
                "Open your windows to ventilate your home."]
    elif aqi <= 100:
        tips = ["Air quality is acceptable. Most people can carry on as normal.",
                "People with asthma or lung or heart conditions may notice mild discomfort."]
    elif aqi <= 200:
        tips = ["Children, older adults and people with asthma, lung or heart conditions "
                "should reduce long or heavy outdoor exertion.",
                "Keep any prescribed medicines handy.",
                "Everyone else can stay active outdoors but may prefer shorter sessions."]
    elif aqi <= 300:
        tips = ["Everyone should cut down on prolonged or heavy outdoor activity. "
                "Prefer indoor exercise.",
                "Keep windows closed during the worst hours and use an air purifier if you have one.",
                "If you go out, a well-fitted N95/FFP2-type mask helps. Ordinary cloth or surgical "
                "masks do not filter fine particles well.",
                "Children, older adults and people with heart or lung conditions should be extra careful."]
    elif aqi <= 400:
        tips = ["Avoid outdoor exercise. Limit time outside to what is necessary.",
                "Wear a well-fitted N95/FFP2-type mask if you go out. Ordinary cloth or surgical "
                "masks do not filter fine particles well.",
                "Keep windows closed and use an air purifier if you have one.",
                "Children, older adults and people with heart or lung conditions should stay "
                "indoors as much as possible."]
    else:
        tips = ["Health alert for everyone. Stay indoors as much as you can and avoid all "
                "outdoor exercise.",
                "Keep windows and doors closed. Use an air purifier, or spend time in one "
                "cleaner room, if you can.",
                "For any essential trip outside, wear a well-fitted N95/FFP2-type mask.",
                "If you or someone you care for has trouble breathing, chest pain or other severe "
                "symptoms, contact a doctor or emergency services."]
    return "\n".join("- " + t for t in tips)


def send_welcome(sid, email, city, limit, unsub_token):
    """Right after confirmation: email the current AQI of the user's city."""
    # do not send twice if the confirmation link is opened again
    seen = write([("select 1 from events where subscriber_id = %s and event_type = 'welcome_sent' "
                   "and created_at > now() - interval '30 minutes'", (sid,))])
    if seen:
        return
    res = write([("""select round(avg(aqi))::int, max(ts) from (
                       select distinct on (station_id) station_id, aqi, ts
                       from station_aqi
                       where aqi is not null and city = %s
                       order by station_id, ts desc
                     ) t where ts > now() - interval '12 hours'""", (city,))])
    aqi, ts = (res[0] if res else (None, None))
    base = base_url()
    unsub = f"{base}/?unsubscribe={unsub_token}" if base else "(unsubscribe link unavailable)"
    if aqi is None:
        now_line = (f"We do not have a recent AQI reading for {city} right now. "
                    f"Your alerts will start as soon as new data arrives.\n\n")
        above = False
    else:
        when = pd.Timestamp(ts).tz_convert("Asia/Kolkata")
        above = aqi > limit
        now_line = (f"Current AQI in {city}: {aqi} ({category(aqi)})\n"
                    f"Newest reading: {when:%d %b %Y, %I:%M %p} IST\n\n")
    limit_line = (f"Your alert limit is {limit}. " +
                  ("The air is above your limit right now." if above else
                   "You will get an email when the AQI goes above it.") + "\n\n")
    tips = (f"What you can do at this level:\n{advice(aqi)}\n\n" if aqi is not None else "")
    text = (
        "Hello,\n\nThank you for confirming your email for AirWatch India alerts.\n\n"
        + now_line + tips + limit_line +
        f"See live data: {base or 'the AirWatch India dashboard'}\n\n"
        "The AQI shown is a PM-based AQI (PM2.5 and PM10, CPCB method), updated every few hours "
        "with a delay. The tips are general precautions based on the CPCB AQI categories. "
        "This email is for information only and is not medical advice.\n\n"
        f"Unsubscribe at any time: {unsub}\n"
    )
    subject = (f"AirWatch India: {city} AQI is {aqi} ({category(aqi)})" if aqi is not None
               else "Welcome to AirWatch India alerts")
    brevo_send(email, subject, text)
    stmts = [("insert into events (subscriber_id, event_type, detail) values (%s, 'welcome_sent', %s)",
              (sid, f"{city} AQI {aqi}"))]
    if above:
        # this email already told them, so skip a duplicate alert on the next check
        stmts.append(("update subscribers set last_alert_at = now(), last_alert_band = %s "
                      "where subscriber_id = %s", (category(aqi), sid)))
    write(stmts)


# ---- confirm link: ?confirm=<token> ----
# ---- signup source tracking: ?src=<tag> (e.g. ?src=whatsapp) ----
_src = st.query_params.get("src")
if _src:
    st.session_state["src"] = "".join(c for c in str(_src).lower() if c.isalnum() or c in "-_")[:30]

confirm_token = st.query_params.get("confirm")
if confirm_token:
    try:
        res = write([
            ("""update subscribers set
                  city = coalesce(pending_city, city),
                  aqi_limit = coalesce(pending_limit, aqi_limit),
                  digest = coalesce(pending_digest, digest),
                  pending_city = null, pending_limit = null, pending_digest = null,
                  confirmed = true, active = true, last_alert_at = null
                where confirm_token = %s
                returning subscriber_id, city, aqi_limit, email, unsubscribe_token""",
             (confirm_token,)),
        ])
        if res:
            sid, c_city, c_limit, c_email, c_unsub = res[0]
            write([("insert into events (subscriber_id, event_type, detail) values (%s, 'confirmed', %s)",
                    (sid, f"{c_city} above {c_limit}"))])
            st.success(f"Your email is confirmed. You will get an alert when {c_city}'s AQI "
                       f"goes above {c_limit}.")
            try:
                send_welcome(sid, c_email, c_city, c_limit, c_unsub)
                st.info("We have also emailed you the current AQI for your city.")
            except Exception:
                st.caption("Your alerts are on. (We could not send the welcome email just now.)")
        else:
            st.warning("This confirmation link is not valid.")
    except Exception:
        st.error("Something went wrong. Please try the link again in a few minutes.")
    st.stop()

# ---- unsubscribe link: ?unsubscribe=<token> ----
token = st.query_params.get("unsubscribe")
if token:
    try:
        res = write([
            ("update subscribers set active = false where unsubscribe_token = %s "
             "returning subscriber_id", (token,)),
        ])
        if res:
            write([("insert into events (subscriber_id, event_type) values (%s, 'unsubscribe')",
                    (res[0][0],))])
            st.success("You have been unsubscribed. You will not get any more alert emails.")
        else:
            st.warning("This unsubscribe link is not valid.")
    except Exception:
        st.error("Something went wrong. Please try the link again in a few minutes.")
    st.stop()

# ---- alert feedback link: ?feedback=<token>&v=yes|no ----
fb_token = st.query_params.get("feedback")
if fb_token:
    fb_vote = st.query_params.get("v")
    if fb_vote not in ("yes", "no"):
        st.warning("This feedback link is not valid.")
        st.stop()
    try:
        res = write([
            ("select subscriber_id from subscribers where unsubscribe_token = %s and active", (fb_token,)),
        ])
        if res:
            write([("insert into events (subscriber_id, event_type, detail) values (%s, 'alert_feedback', %s)",
                    (res[0][0], f"useful={fb_vote}"))])
            st.success("Thank you. Your answer helps us make the alerts more useful.")
        else:
            st.warning("This feedback link is not valid, or you have unsubscribed.")
    except Exception:
        st.error("Something went wrong. Please try the link again in a few minutes.")
    st.stop()

st.title("AirWatch India")
st.caption("Near real-time air quality for 36 stations in 5 cities. Updated hourly. "
           "AQI shown is a PM-based AQI: CPCB method, 24-hour averages of PM2.5 and PM10, "
           "at least 16 hours of data, highest sub-index wins.")

# ---- latest reading per station (newest row that has an AQI) ----
latest = q("""
select distinct on (station_id) station_id, city, name, ts, pm25, pm10, pm25_24h, pm10_24h,
       aqi, category
from station_aqi
where aqi is not null
order by station_id, ts desc
""")
latest["ts"] = pd.to_datetime(latest["ts"], utc=True)
for c in ["aqi", "pm25", "pm10", "pm25_24h", "pm10_24h"]:
    latest[c] = pd.to_numeric(latest[c])
now = pd.Timestamp.now(tz="UTC")
latest["hours_ago"] = ((now - latest["ts"]).dt.total_seconds() / 3600).round(1)
latest["freshness"] = latest["hours_ago"].apply(
    lambda h: "Fresh" if h <= 6 else "Delayed" if h <= 24 else "Stale")

newest = latest["ts"].max().tz_convert("Asia/Kolkata")
age_h = (now - latest["ts"].max()).total_seconds() / 3600
st.write(f"**Newest reading:** {newest:%d %b %Y, %I:%M %p} IST, about {age_h:.0f} hours ago "
         f"(stations report with a delay of a few hours)")
if age_h > 6:
    st.warning(f"The newest reading is about {age_h:.0f} hours old, which is longer than usual. "
               "The data pipeline may be delayed, so treat these numbers as slightly out of date.")

# ---- live hourly AQI: latest hour only, not capped at 500 (closer to what apps like aqi.in show) ----
live = q("""
select distinct on (r.station_id) r.station_id, s.city, s.name, r.ts, r.pm25, r.pm10,
  round(greatest(
    case when r.pm25 > 250 then 400 + (r.pm25 - 250) * 100.0 / 130 else pm25_sub(r.pm25) end,
    case when r.pm10 > 430 then 400 + (r.pm10 - 430) * 100.0 / 80  else pm10_sub(r.pm10) end
  ))::int as live_aqi
from readings r
join stations s using (station_id)
where r.pm25 is not null or r.pm10 is not null
order by r.station_id, r.ts desc
""")
live["ts"] = pd.to_datetime(live["ts"], utc=True)
live["live_aqi"] = pd.to_numeric(live["live_aqi"])
live["pm25"] = pd.to_numeric(live["pm25"])
live["pm10"] = pd.to_numeric(live["pm10"])
live["hours_ago"] = ((now - live["ts"]).dt.total_seconds() / 3600).round(1)
live["us_aqi"] = pd.concat([live["pm25"].apply(lambda c: us_index(c, US_PM25)),
                            live["pm10"].apply(lambda c: us_index(c, US_PM10))],
                           axis=1).max(axis=1).round()
live_recent = live[live["hours_ago"] <= 12]
live_city = live_recent.groupby("city")["live_aqi"].mean().round(0)
us_city = live_recent.groupby("city")["us_aqi"].mean().round(0)

# ---- city cards ----
st.subheader("Current AQI by city")
fresh_rows = latest[latest["hours_ago"] <= 12]   # stale stations are left out of the average
city_aqi = (fresh_rows.groupby("city")
            .agg(aqi=("aqi", "mean"), lo=("aqi", "min"), hi=("aqi", "max"),
                 stations=("station_id", "count")).round(0)
            .reindex(sorted(latest["city"].unique())))
city_aqi["stations"] = city_aqi["stations"].fillna(0)
city_aqi = city_aqi.sort_values("aqi", ascending=False, na_position="last")
worst_station = {}
if len(fresh_rows):
    idx = fresh_rows.groupby("city")["aqi"].idxmax()
    worst_station = fresh_rows.loc[idx].set_index("city")["name"].to_dict()
cols = st.columns(len(city_aqi))
for col, (city_name, row) in zip(cols, city_aqi.iterrows()):
    card_cat = category(row["aqi"])
    card_value = "n/a" if pd.isna(row["aqi"]) else int(row["aqi"])
    card_note = f"{CAT_EMOJI.get(card_cat, '')} {card_cat} | {int(row['stations'])} stations".strip()
    col.metric(city_name, card_value, card_note, delta_color="off")
    if not pd.isna(row["aqi"]):
        col.caption(f"Range across stations: {int(row['lo'])} to {int(row['hi'])}")
        col.caption(f"Highest: {trim(short_name(worst_station.get(city_name, '')))} ({int(row['hi'])})")
        if city_name in live_city.index:
            us_txt = f" | US {int(us_city[city_name])}" if city_name in us_city.index and pd.notna(us_city[city_name]) else ""
            col.caption(f"Live hourly: CPCB {int(live_city[city_name])}{us_txt}")
st.caption("The big number is the official-style Indian (CPCB) AQI: a 24-hour average, capped at 500. "
           "'Live hourly' uses only the latest hour and is not capped, so it reacts faster. It is "
           "shown on the Indian (CPCB) scale and on the US EPA scale, which many apps such as aqi.in "
           "use and which gives higher numbers at very high pollution. City values average the "
           "stations whose latest reading is under 12 hours old. Pick a city below to see every station.")

# ---- email alert signup / settings (double opt-in) ----
st.subheader("Get an email alert")
st.write("Choose a city and an AQI limit. You will get an email when the city's AQI goes above it. "
         "We first send a link to confirm your email, and right after you confirm we email you "
         "the current AQI. You get at most one alert a day, plus an extra one if the air gets "
         "worse by a whole category. To change your settings later, submit this form again with "
         "the same email and confirm the change. You can unsubscribe at any time using the link "
         "in each email.")
with st.form("signup", clear_on_submit=True):
    f1, f2, f3 = st.columns([2, 1, 1])
    email = f1.text_input("Email address")
    sub_city = f2.selectbox("City", sorted(latest["city"].unique()), key="sub_city")
    limit = f3.select_slider("Alert me above AQI", options=[100, 150, 200, 250, 300, 350, 400],
                             value=200, key="sub_limit")
    want_digest = st.checkbox("Also send me a short daily morning summary (about 8 AM IST)")
    consent = st.checkbox("I agree to receive air quality alert emails from AirWatch India "
                          "and understand I can unsubscribe at any time.")
    submitted = st.form_submit_button("Subscribe")

if submitted:
    email_clean = email.strip().lower()
    limit = int(limit)
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email_clean):
        st.error("Please enter a valid email address.")
    elif not consent:
        st.error("Please tick the consent box to subscribe.")
    else:
        try:
            sid, ctoken, change = None, None, False
            row = write([
                ("""insert into subscribers (email, city, aqi_limit, consent, active, confirmed, digest)
                    values (%s, %s, %s, true, true, false, %s)
                    on conflict (email) do nothing
                    returning subscriber_id, confirm_token""",
                 (email_clean, sub_city, limit, want_digest)),
            ])
            if row:
                sid, ctoken = row[0]
                write([("insert into events (subscriber_id, event_type, detail) values (%s, 'signup', %s)",
                        (sid, f"{sub_city} above {limit} | src={st.session_state.get('src', 'direct')}"))])
            else:
                existing = write([("select subscriber_id, active, confirmed, city, aqi_limit, digest "
                                   "from subscribers where email = %s", (email_clean,))])
                sid, is_active, is_confirmed, cur_city, cur_limit, cur_digest = existing[0]
                if (is_active and is_confirmed and cur_city == sub_city and cur_limit == limit
                        and bool(cur_digest) == bool(want_digest)):
                    st.info("This email is already subscribed with these settings.")
                    sid = None
                else:
                    recent = write([("select 1 from events where subscriber_id = %s "
                                     "and event_type = 'confirmation_sent' "
                                     "and created_at > now() - interval '10 minutes'", (sid,))])
                    if recent:
                        st.info("A confirmation email was sent a moment ago. "
                                "Please check your inbox and spam folder.")
                        sid = None
                    elif is_active and is_confirmed:
                        # a settings change for a confirmed subscriber: wait for confirmation
                        change = True
                        upd = write([("""update subscribers set pending_city = %s, pending_limit = %s,
                                         pending_digest = %s,
                                         confirm_token = md5(random()::text || clock_timestamp()::text)
                                         where subscriber_id = %s returning confirm_token""",
                                      (sub_city, limit, bool(want_digest), sid))])
                        ctoken = upd[0][0]
                        write([("insert into events (subscriber_id, event_type, detail) values (%s, 'settings_change_requested', %s)",
                                (sid, f"{sub_city} above {limit}"))])
                    else:
                        # not confirmed yet, or came back after unsubscribing: restart cleanly
                        upd = write([("""update subscribers set city = %s, aqi_limit = %s,
                                         digest = %s, consent = true, active = true, confirmed = false,
                                         pending_city = null, pending_limit = null, pending_digest = null,
                                         last_alert_at = null, last_alert_band = null,
                                         confirm_token = md5(random()::text || clock_timestamp()::text)
                                         where subscriber_id = %s returning confirm_token""",
                                      (sub_city, limit, bool(want_digest), sid))])
                        ctoken = upd[0][0]
            if sid:
                send_confirmation(email_clean, ctoken, sub_city, limit, change)
                write([("insert into events (subscriber_id, event_type, detail) values (%s, 'confirmation_sent', %s)",
                        (sid, f"{sub_city} above {limit}"))])
                if change:
                    st.success("We sent a confirmation email. Click the link in it to apply your new "
                               "settings. Until then your current settings stay the same.")
                else:
                    st.success("Almost done. We sent you a confirmation email. Click the link in it to "
                               "start receiving alerts (check your spam folder if you do not see it).")
        except Exception:
            st.error("Sorry, signup failed. Please try again in a few minutes.")

# ---- station explorer ----
st.subheader("AQI by station")
e1, e2 = st.columns([1, 2])
ex_city = e1.selectbox("City", sorted(latest["city"].unique()), key="station_city")
ex = latest[latest["city"] == ex_city].copy()
ex["station"] = ex["name"].apply(short_name)
ex["category"] = ex["aqi"].apply(category)
ex = ex.sort_values("aqi", ascending=False)
fig = px.bar(ex, x="aqi", y="station", orientation="h", color="category",
             color_discrete_map=CAT_COLORS, category_orders={"category": CAT_ORDER},
             hover_data={"aqi": True, "hours_ago": True, "freshness": True, "category": False},
             labels={"aqi": "AQI", "station": ""})
fig.update_yaxes(categoryorder="total ascending")
fig.update_layout(legend_title_text="", height=max(260, 42 * len(ex) + 90))
e2.plotly_chart(fig, width="stretch")

pick = e1.selectbox("Station details", ex["station"].tolist(), key="station_pick")
srow = ex[ex["station"] == pick].iloc[0]
e1.metric(pick, int(srow["aqi"]), f"{srow['category']} | {srow['freshness']}", delta_color="off")
lrow = live[live["name"] == srow["name"]]
if len(lrow):
    lv = lrow.iloc[0]
    lv_time = lv["ts"].tz_convert("Asia/Kolkata")
    us_val = f" | US scale **{int(lv['us_aqi'])}**" if pd.notna(lv["us_aqi"]) else ""
    e1.write(f"Live hourly AQI: CPCB scale **{int(lv['live_aqi'])}**{us_val}")
    e1.caption(f"Hour of {lv_time:%d %b, %I:%M %p} IST, about {lv['hours_ago']:.0f} hours ago")
e1.write(f"24-hour average PM2.5: **{srow['pm25_24h']:.0f}** µg/m³"
         if pd.notna(srow["pm25_24h"]) else "24-hour average PM2.5: not available")
e1.write(f"24-hour average PM10: **{srow['pm10_24h']:.0f}** µg/m³"
         if pd.notna(srow["pm10_24h"]) else "24-hour average PM10: not available")
with e1.expander("What you can do at this level"):
    st.text(advice(float(srow["aqi"])))
    st.caption("General precautions based on the CPCB AQI categories. Not medical advice.")

# ---- weather ----
st.subheader("Current weather")
weather = q("""
select distinct on (city) city, ts, temperature, humidity, wind_speed, wind_dir
from weather
order by city, ts desc
""")
weather = weather.rename(columns={"temperature": "Temp (C)", "humidity": "Humidity (%)",
                                  "wind_speed": "Wind (km/h)", "wind_dir": "Wind dir (deg)"})
st.dataframe(weather.drop(columns=["ts"]), hide_index=True, width="stretch")

# ---- 7-day trend ----
st.subheader("AQI over the last 7 days")
trend = q("""
select city, date_trunc('hour', ts) as hour, round(avg(aqi)) as aqi
from station_aqi
where aqi is not null and ts > now() - interval '7 days'
group by 1, 2
order by 2
""")
trend["aqi"] = pd.to_numeric(trend["aqi"])
st.plotly_chart(px.line(trend, x="hour", y="aqi", color="city"), width="stretch")

# ---- forecast ----
st.subheader("Forecast: next 24 hours (estimate)")
fc_city = st.selectbox("City", sorted(latest["city"].unique()), key="forecast_city")
fc = q("""
select target_ts, model, predicted_pm25, made_at
from forecasts
where city = %s
  and made_at = (select max(made_at) from forecasts where city = %s)
order by target_ts
""", params=(fc_city, fc_city))
if fc.empty:
    st.info("No forecast has been made yet. It appears after the next forecast run.")
else:
    fc["target_ts"] = pd.to_datetime(fc["target_ts"], utc=True)
    fc["made_at"] = pd.to_datetime(fc["made_at"], utc=True)
    fc["predicted_pm25"] = pd.to_numeric(fc["predicted_pm25"])
    made = fc["made_at"].max().tz_convert("Asia/Kolkata")
    blend = fc[fc["model"] == "blend"]
    this_hour = pd.Timestamp.now(tz="UTC").floor("h")
    upcoming = blend[(blend["target_ts"] >= this_hour) &
                     (blend["target_ts"] < this_hour + pd.Timedelta(hours=24))]
    if len(upcoming):
        best = upcoming.loc[upcoming["predicted_pm25"].idxmin()]
        worst = upcoming.loc[upcoming["predicted_pm25"].idxmax()]
        b_t = best["target_ts"].tz_convert("Asia/Kolkata")
        w_t = worst["target_ts"].tz_convert("Asia/Kolkata")
        k1, k2, k3 = st.columns(3)
        k1.metric("Expected cleanest hour (IST)", f"{b_t:%I:%M %p}")
        k1.caption(f"Forecast PM2.5 about {best['predicted_pm25']:.0f} µg/m³")
        k2.metric("Expected worst hour (IST)", f"{w_t:%I:%M %p}")
        k2.caption(f"Forecast PM2.5 about {worst['predicted_pm25']:.0f} µg/m³")
        k3.metric("Forecast made (IST)", f"{made:%d %b, %I:%M %p}")
        k3.caption("Refreshed a few times a day.")

    act = q("""
    select ts, pm25 from city_hourly
    where city = %s and ts > now() - interval '48 hours'
    order by ts
    """, params=(fc_city,))
    act["ts"] = pd.to_datetime(act["ts"], utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    act["pm25"] = pd.to_numeric(act["pm25"])
    figf = go.Figure()
    figf.add_trace(go.Scatter(x=act["ts"], y=act["pm25"], mode="lines", name="Observed"))
    for model, label, dash in [("blend", "Forecast (blend)", "solid"),
                               ("prophet", "Prophet", "dot"),
                               ("same_hour_yday", "Same hour yesterday", "dot")]:
        d = fc[fc["model"] == model]
        figf.add_trace(go.Scatter(
            x=d["target_ts"].dt.tz_convert("Asia/Kolkata").dt.tz_localize(None),
            y=d["predicted_pm25"], mode="lines", name=label,
            line=dict(dash=dash, width=3 if model == "blend" else 1.5)))
    figf.update_layout(yaxis_title="PM2.5 (µg/m³)", xaxis_title="Indian time",
                       legend_title_text="", height=380)
    st.plotly_chart(figf, width="stretch")
    st.caption("The forecast is the average of Prophet and the same hour yesterday. It captures the "
               "usual daily pattern but can miss sudden events such as firecracker nights or smoke "
               "episodes. Estimate only.")

st.markdown("**Forecast report card: how accurate has it really been?**")
score = q("""
select city, model, count(*) as hours, avg(abs_err) as mae
from forecast_scores
where hours_ahead >= 0 and target_ts > now() - interval '14 days'
group by 1, 2
""")
score["hours"] = pd.to_numeric(score["hours"])
score["mae"] = pd.to_numeric(score["mae"])
if score.empty or score["hours"].sum() < 40:
    st.info("The report card fills in as forecast hours pass and the real readings arrive. "
            f"Scored so far: {int(score['hours'].sum()) if len(score) else 0} forecast-hours "
            "(it needs a day or two).")
else:
    names = {"blend": "Blend (the forecast above)", "prophet": "Prophet",
             "same_hour_yday": "Same hour yesterday", "persistence": "Last value stays"}
    tot = (score.assign(w=score["mae"] * score["hours"])
           .groupby("model").agg(hours=("hours", "sum"), w=("w", "sum")))
    tot["Average error (µg/m³)"] = (tot["w"] / tot["hours"]).round(1)
    if "persistence" in tot.index:
        base = tot.loc["persistence", "Average error (µg/m³)"]
        tot["Better than 'last value stays' by"] = ((1 - tot["Average error (µg/m³)"] / base) * 100).round(0).astype(int).astype(str) + "%"
    tot = tot.drop(columns=["w"]).rename(columns={"hours": "Forecast-hours scored"})
    tot.index = [names.get(i, i) for i in tot.index]
    st.dataframe(tot.sort_values("Average error (µg/m³)"), width="stretch")
    piv = (score.pivot(index="city", columns="model", values="mae").round(1)
           .rename(columns=names))
    st.caption("Average error by city (µg/m³, lower is better), forecasts for the last 14 days:")
    st.dataframe(piv, width="stretch")
    st.caption("Only forecast hours that were still in the future when the forecast was made are scored.")

# ---- hour of day pattern ----
st.subheader("Typical day: average PM2.5 by hour (Indian time)")
c1, c2 = st.columns([1, 2])
selected = c1.selectbox("City", sorted(latest["city"].unique()), key="pattern_city")
skip = c1.checkbox("Exclude the Diwali period (7-10 Nov)", value=False)
extra = ""
if skip:
    extra = "and (r.ts at time zone 'Asia/Kolkata')::date not between '2026-11-07' and '2026-11-10'"
pattern = q(f"""
select extract(hour from r.ts at time zone 'Asia/Kolkata')::int as hour_ist,
       round(avg(r.pm25)::numeric, 0) as avg_pm25
from readings r
join stations s using (station_id)
where s.city = %s and r.pm25 is not null {extra}
group by 1
order by 1
""", params=(selected,))
pattern["avg_pm25"] = pd.to_numeric(pattern["avg_pm25"])
c2.plotly_chart(px.bar(pattern, x="hour_ist", y="avg_pm25"), width="stretch")

# ---- station table ----
st.subheader("All stations")
table = latest[["city", "name", "aqi", "category", "pm25", "pm10", "hours_ago", "freshness"]] \
    .sort_values(["city", "aqi"], ascending=[True, False])
st.dataframe(table, hide_index=True, width="stretch")
st.caption("Data: OpenAQ (government monitors) and Open-Meteo (weather). "
           "Fresh = reading within 6 hours. Some readings during Diwali were extremely high.")
