"""
Phoenix Heat Risk Dashboard
Built for FortyGuard Hackathon'26 — "Building the World's Temperature AI"

Run:
    streamlit run app.py
"""

import datetime as dt

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

from locations import PHOENIX_POIS, DOWNTOWN_PHOENIX_POLYGON
from risk import classify, is_alertable
from data_sources import get_current_conditions, get_current_conditions_bulk, get_trend, get_heatmap_tiles

load_dotenv()

st.set_page_config(
    page_title="Phoenix Heat Risk Dashboard",
    page_icon="🌡️",
    layout="wide",
)

# --------------------------------------------------------------------- #
# Sidebar — mode + client setup
# --------------------------------------------------------------------- #

st.sidebar.title("🌡️ Settings")

mode_label = st.sidebar.radio(
    "Data source",
    ["Demo (sample data)", "Live (FortyGuard API)"],
    help="Demo mode uses synthetic-but-realistic data so you can explore the "
         "app without spending API credits. Switch to Live once your key is ready.",
)
mode = "demo" if mode_label.startswith("Demo") else "live"

client = None
if mode == "live":
    import os
    from fortyguard import FortyGuardClient, FortyGuardError

    api_key_present = bool(os.getenv("FORTYGUARD_API_KEY"))
    if not api_key_present:
        st.sidebar.error(
            "No FORTYGUARD_API_KEY found. Add it to your .env file, then restart the app."
        )
        st.stop()
    try:
        client = FortyGuardClient()
    except FortyGuardError as e:
        st.sidebar.error(f"Could not initialize FortyGuard client: {e}")
        st.stop()

st.sidebar.markdown("---")
alert_threshold = st.sidebar.slider(
    "Alert threshold (°F)", min_value=90, max_value=125, value=103, step=1,
    help="Locations at or above this temperature are flagged as alerts. "
         "103°F aligns with the NWS 'Danger' heat-index band.",
)

st.sidebar.markdown("---")
st.sidebar.caption(
    "Coverage: U.S. only. Data: FortyGuard Temperature API "
    "(2m height, hyperlocal resolution)."
)

# --------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------- #

st.title("🌡️ Phoenix Heat Risk Dashboard")
st.caption(
    "Environmental intelligence for urban heat awareness — built on the "
    "FortyGuard Temperature API for FortyGuard Hackathon'26."
)

tab_overview, tab_trends, tab_compare, tab_heatmap = st.tabs(
    ["📍 Overview & Alerts", "📈 Trends", "⚖️ Compare Locations", "🗺️ Heatmap"]
)

# --------------------------------------------------------------------- #
# Tab 1 — Overview & Alerts
# --------------------------------------------------------------------- #

with tab_overview:
    st.subheader("Current conditions across Phoenix")

    col_date, col_time = st.columns(2)
    with col_date:
        sel_date = st.date_input(
            "Date", value=dt.date(2026, 8, 20),
            min_value=dt.date(2021, 1, 1), max_value=dt.date.today(),
        )
    with col_time:
        sel_time = st.time_input("Time", value=dt.time(15, 0))

    when = dt.datetime.combine(sel_date, sel_time)

    if st.button("🔄 Refresh conditions", type="primary"):
        st.session_state["run_overview"] = True

    if st.session_state.get("run_overview", True):
        rows = []
        with st.spinner("Fetching conditions (locations are fetched in parallel)..."):
            bulk = get_current_conditions_bulk(mode, client, PHOENIX_POIS, when)
            for poi in PHOENIX_POIS:
                conditions = bulk.get(poi["name"])
                if isinstance(conditions, Exception):
                    st.error(f"⚠️ {poi['name']}: {conditions}")
                    continue
                temp_f = conditions["temp_f"]
                risk = classify(temp_f) if temp_f is not None else None
                rows.append({
                    "Location": poi["name"],
                    "Type": poi["type"].replace("_", " ").title(),
                    "Temp (°F)": temp_f,
                    "Heat Index (°F)": conditions["heat_index_f"],
                    "Risk": risk.label if risk else "N/A",
                    "_risk_color": risk.color if risk else "#cccccc",
                    "Alert": "🚨" if temp_f and is_alertable(temp_f, alert_threshold) else "",
                })

        df = pd.DataFrame(rows)

        alerts = df[df["Alert"] == "🚨"]
        if len(alerts) > 0:
            st.error(
                f"⚠️ {len(alerts)} location(s) at or above {alert_threshold}°F: "
                + ", ".join(alerts["Location"].tolist())
            )
        else:
            st.success(f"✅ No locations currently at or above {alert_threshold}°F.")

        st.dataframe(
            df[["Location", "Type", "Temp (°F)", "Heat Index (°F)", "Risk", "Alert"]],
            use_container_width=True, hide_index=True,
        )

        fig = px.bar(
            df, x="Location", y="Temp (°F)", color="Risk",
            color_discrete_map={r: c for r, c in zip(df["Risk"], df["_risk_color"])},
            title=f"Temperature by location — {when.strftime('%b %d, %Y %I:%M %p')}",
        )
        st.plotly_chart(fig, use_container_width=True)

# --------------------------------------------------------------------- #
# Tab 2 — Trends
# --------------------------------------------------------------------- #

with tab_trends:
    st.subheader("Temperature trend over time")

    poi_names = [p["name"] for p in PHOENIX_POIS]
    trend_loc_name = st.selectbox("Location", poi_names, key="trend_loc")
    trend_poi = next(p for p in PHOENIX_POIS if p["name"] == trend_loc_name)

    col1, col2 = st.columns(2)
    with col1:
        trend_start = st.date_input(
            "Start date", value=dt.date(2026, 8, 1),
            min_value=dt.date(2021, 1, 1), max_value=dt.date.today(), key="trend_start",
        )
    with col2:
        trend_end = st.date_input(
            "End date", value=dt.date(2026, 8, 20),
            min_value=dt.date(2021, 1, 1), max_value=dt.date.today(), key="trend_end",
        )

    if trend_end < trend_start:
        st.warning("End date must be on or after start date.")
    elif (trend_end - trend_start).days > 60:
        st.warning("Please pick a range of 60 days or fewer (keeps demo/API calls fast).")
    else:
        if st.button("Generate trend", type="primary"):
            with st.spinner("Building trend..."):
                series = get_trend(mode, client, trend_poi, trend_start, trend_end)
            trend_df = pd.DataFrame(series)

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=trend_df["date"], y=trend_df["temp_f"],
                mode="lines+markers", name=trend_loc_name,
                line=dict(color="#d7191c"),
            ))
            fig.add_hline(
                y=alert_threshold, line_dash="dash", line_color="gray",
                annotation_text=f"Alert threshold ({alert_threshold}°F)",
            )
            fig.update_layout(
                title=f"Daily temperature (3pm) — {trend_loc_name}",
                xaxis_title="Date", yaxis_title="Temperature (°F)",
            )
            st.plotly_chart(fig, use_container_width=True)

            days_over = trend_df[trend_df["temp_f"] >= alert_threshold]
            st.metric(
                f"Days at/above {alert_threshold}°F",
                f"{len(days_over)} of {len(trend_df)}",
            )

# --------------------------------------------------------------------- #
# Tab 3 — Compare Locations
# --------------------------------------------------------------------- #

with tab_compare:
    st.subheader("Side-by-side location comparison")

    compare_names = st.multiselect(
        "Locations to compare", poi_names, default=poi_names[:3],
    )
    compare_date = st.date_input(
        "Date", value=dt.date(2026, 8, 20),
        min_value=dt.date(2021, 1, 1), max_value=dt.date.today(), key="compare_date",
    )
    compare_time = st.time_input("Time", value=dt.time(15, 0), key="compare_time")
    compare_when = dt.datetime.combine(compare_date, compare_time)

    if compare_names and st.button("Compare", type="primary"):
        selected_pois = [p for p in PHOENIX_POIS if p["name"] in compare_names]
        comp_rows = []
        with st.spinner("Fetching (in parallel)..."):
            bulk = get_current_conditions_bulk(mode, client, selected_pois, compare_when)
            for name in compare_names:
                conditions = bulk.get(name)
                if isinstance(conditions, Exception):
                    st.error(f"⚠️ {name}: {conditions}")
                    continue
                temp_f = conditions["temp_f"]
                risk = classify(temp_f) if temp_f is not None else None
                comp_rows.append({
                    "Location": name, "Temp (°F)": temp_f,
                    "Risk": risk.label if risk else "N/A",
                })
        comp_df = pd.DataFrame(comp_rows).sort_values("Temp (°F)", ascending=False)

        hottest = comp_df.iloc[0]
        coolest = comp_df.iloc[-1]
        spread = hottest["Temp (°F)"] - coolest["Temp (°F)"]

        c1, c2, c3 = st.columns(3)
        c1.metric("Hottest", hottest["Location"], f"{hottest['Temp (°F)']}°F")
        c2.metric("Coolest", coolest["Location"], f"{coolest['Temp (°F)']}°F")
        c3.metric("Spread", f"{spread:.1f}°F")

        fig = px.bar(comp_df, x="Location", y="Temp (°F)", color="Risk", text="Temp (°F)")
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(comp_df, use_container_width=True, hide_index=True)

# --------------------------------------------------------------------- #
# Tab 4 — Heatmap
# --------------------------------------------------------------------- #

with tab_heatmap:
    st.subheader("Downtown Phoenix thermal heatmap")
    st.caption(
        "Calls POST /v1/heatmap over a fixed downtown polygon "
        f"(area kept well under the {130} km² cap per handbook §7.7)."
    )

    hm_date = st.date_input(
        "Date", value=dt.date(2026, 8, 20),
        min_value=dt.date(2021, 1, 1), max_value=dt.date.today(), key="hm_date",
    )
    hm_time = st.time_input("Time", value=dt.time(15, 0), key="hm_time")
    granularity = st.select_slider("Granularity (m)", options=[60, 80, 100], value=100)

    if st.button("Generate heatmap", type="primary"):
        if mode == "demo":
            st.info("Demo mode shows a simulated grid (no API call).")

        try:
            hm_when = dt.datetime.combine(hm_date, hm_time)
            with st.spinner("Requesting heatmap (live calls can take up to ~30s)..."):
                tiles = get_heatmap_tiles(
                    mode, client, DOWNTOWN_PHOENIX_POLYGON, hm_when, granularity=granularity,
                )
            tiles_df = pd.DataFrame(tiles)

            fig = px.scatter(
                tiles_df, x="lon", y="lat", color="temp_f",
                color_continuous_scale="YlOrRd",
                title=f"Downtown Phoenix tile temperatures — {hm_when.strftime('%b %d, %Y %I:%M %p')}",
                labels={"lon": "Longitude", "lat": "Latitude", "temp_f": "°F"},
            )
            fig.update_traces(marker=dict(size=22, symbol="square"))
            fig.update_layout(height=550, yaxis_scaleanchor="x")
            st.plotly_chart(fig, use_container_width=True)

            c1, c2, c3 = st.columns(3)
            c1.metric("Min tile temp", f"{tiles_df['temp_f'].min():.1f}°F")
            c2.metric("Mean tile temp", f"{tiles_df['temp_f'].mean():.1f}°F")
            c3.metric("Max tile temp", f"{tiles_df['temp_f'].max():.1f}°F")
        except Exception as e:
            st.error(f"Heatmap request failed: {e}")

st.markdown("---")
st.caption(
    "Built with the FortyGuard Temperature API · Phoenix, AZ · "
    "FortyGuard Hackathon'26"
)