# AirWatch India

Live air-quality dashboard, hourly alerts and forecasts for Delhi-NCR, Bengaluru, Pune, Mumbai and Kolkata.

**Live app:** https://shubham-kumar26-delhi-airwatch-dashboardapp-ngtw5x.streamlit.app
**Findings page:** the same app, Findings tab. Each finding has its SQL in `sql/`.

## What it does
- Pulls hourly PM2.5 and PM10 readings from monitoring stations, plus weather, every hour (GitHub Actions).
- Calculates AQI using the CPCB method, with 24-hour averages, and shows a live hourly view alongside it.
- Sends email alerts when AQI goes above a subscriber's limit, and an optional daily summary. Subscribers confirm by email (double opt-in).
- Forecasts the next 30 hours with Prophet, compared against a same-hour-yesterday baseline and a blend. The blend was the most accurate in backtesting (RMSE 32.9).

## Findings
1. Daily pollution cycle: when each city's air is worst and cleanest.
2. Diwali effect: PM2.5 before, during and after Diwali 2026.
3. Station spread: how much the cleanest and dirtiest station in a city differ.
4. Weekday vs weekend: a small and mixed difference across cities.
5. Why AQI apps differ: 24-hour CPCB averages vs hourly readings.

## Tracking and experiments
- `tracking_plan.md`: every event recorded, when it fires and why.
- `sql/06_signup_funnel.sql`: signup to confirmed to alert, by source (`?src=` tag).
- `sql/07_retention.sql`: weekly cohorts of confirmed subscribers.
- `ab_test_design.md`: planned A/B test on the confirmation email.

## Alert feedback (in progress)
Alert emails include "Was this alert useful?" with Yes and No links. Clicks are stored as `alert_feedback` events. Results will be reported once there is enough data.

## Stack
Python, pandas, Prophet, Streamlit, PostgreSQL (Neon), GitHub Actions, Brevo (email), Plotly.

## Run it yourself
1. Copy `.env.example` to `.env` and add your database URL and API keys. Never commit `.env`.
2. `pip install -r requirements.txt`
3. `streamlit run dashboard/app.py`

## Known limits
- Only monitoring stations with recent readings are included. Some cities have fewer stations than others.
- The AQI shown is a PM-based estimate, and readings can lag by a few hours. It is not medical advice.
