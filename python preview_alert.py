import os
from datetime import datetime

os.environ.setdefault("DASHBOARD_URL", "https://shubham-kumar26-delhi-airwatch-dashboardapp-ngtw5x.streamlit.app")

# Load only the function definitions from send_alerts.py, not the live sending code
src = open("send_alerts.py", encoding="utf-8").read().split("# ---------- test mode")[0]
ns = {"__name__": "preview"}
exec(src, ns)

print(ns["alert_text"]("Delhi-NCR", 250, 200, datetime.now(), "PREVIEWTOKEN", None))
