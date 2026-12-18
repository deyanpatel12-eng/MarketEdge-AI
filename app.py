
import streamlit as st
import time
import traceback
import pandas as pd
import plotly.graph_objects as go
from research_pipeline import run_research_pipeline, CHECKPOINT_DIR, QC_VERSION
from research_history import read_history, summary, released, export_record
from final_briefing import REPORT_FORMATS
from evaluation_lab import render_evaluation_lab
from market_data import (
    MARKET_TICKERS,
    fetch_market_data,
    get_market_snapshot,
    get_sector_performance,
    get_cross_asset_performance,
    get_correlation_matrix
)
st.set_page_config(
    page_title="MarketEdge AI",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# ==========================================
# TERMINAL STYLING
# ==========================================

st.markdown("""
<style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 1rem;
        max-width: 1800px;
    }

    [data-testid="stSidebar"] {
        display: none;
    }

    [data-testid="stMetric"] {
        background-color: #101B2C;
        border: 1px solid #263449;
        padding: 15px;
        border-radius: 6px;
    }

    [data-testid="stMetricValue"] {
        font-family: monospace;
        font-size: 19px;
    }

    [data-testid="stMetricLabel"] {
        color: #94A3B8;
    }

    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-color: #263449;
    }

    h1, h2, h3 {
        letter-spacing: -0.5px;
    }

    .terminal-label {
        color: #38BDF8;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 1.5px;
    }

    .terminal-status {
        color: #FBBF24;
        font-size: 12px;
        font-family: monospace;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# SIDEBAR
# ==========================================

header, status = st.columns([3, 2])
with header:
    st.markdown("# MARKETEDGE :blue[AI]")
    st.caption("GLOBAL MARKETS INTELLIGENCE TERMINAL")
with status:
    st.caption("● APPLICATION ONLINE | AI ENGINE: CONNECTED")
    st.caption("Yahoo Finance / FRED | Daily or delayed data")
page = st.radio("Workspace", ["Terminal", "Research History", "Evaluation Lab"], horizontal=True, label_visibility="collapsed")
st.divider()

# ==========================================
# MARKET INSTRUMENTS
# ==========================================

markets = ["S&P 500", "NASDAQ 100", "FTSE 100", "GBP/USD", "EUR/USD", "Gold", "Brent Crude"]

# ==========================================
# CHART STYLING
# ==========================================

def style_chart(fig, height=350):

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#101B2C",
        plot_bgcolor="#101B2C",
        font=dict(
            color="#94A3B8",
            size=11
        ),
        margin=dict(
            l=15, r=15, t=20, b=20
        ),
        height=height,
        xaxis=dict(
            gridcolor="#263449"
        ),
        yaxis=dict(
            gridcolor="#263449",
            side="right"
        ),
        legend=dict(
            orientation="h",
            y=1.1
        )
    )

    return fig


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_treasury_yields():
    import urllib.request
    import io
    series = ["DGS3MO", "DGS6MO", "DGS1", "DGS2", "DGS5", "DGS10", "DGS30"]
    start = (pd.Timestamp.today() - pd.Timedelta(days=90)).strftime("%Y-%m-%d")
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + ",".join(series) + "&cosd=" + start
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            frame = pd.read_csv(io.BytesIO(response.read()), index_col=0, parse_dates=True, na_values=["."])
        return frame[series].apply(pd.to_numeric, errors="coerce").dropna().sort_index()
    except Exception:
        return pd.DataFrame()


# ==========================================
# MARKET OVERVIEW
# ==========================================

def render_fields(data):
    """Render structured research as readable text, not raw JSON."""
    for key, value in data.items():
        label = key.replace("_", " ").capitalize()
        if value is None or value == [] or value == {} or value == "":
            continue
        st.markdown("**" + label + "**")
        if isinstance(value, dict):
            render_fields(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    with st.container(border=True):
                        render_fields(item)
                else:
                    st.text(str(item))
        else:
            st.text(str(value))


def render_report(result):
    st.subheader("Market Intelligence Report")
    if result.get("status") != "Completed":
        st.warning(f"Research {result.get('status', 'unavailable')} at {result.get('failed_stage', 'unknown stage')}. Completed stages may be reused when you retry.")
        return
    report = result.get("stage_7", {})
    if report.get("status") != "Completed":
        st.warning("No completed final briefing is available.")
        return
    cols = st.columns(3)
    cols[0].metric("AI review score", f"{report.get('quality_score', '—')}/100")
    cols[1].metric("Release decision", report.get("release_decision", "Unknown"))
    cols[2].metric("Verification", report.get("verification_status", "Unknown"))
    st.caption("AI-assisted quality assessment, not independent accuracy measurement. Dashboard prices are not verified event reactions.")
    st.caption(report.get("report_format", ""))
    body = report.get("briefing") or {}
    stage6 = result.get("stage_6", {})
    if (report.get("release_status") != "Conditional" or report.get("release_decision") != "Pass"
            or stage6.get("release_decision") != "Pass" or stage6.get("full_chain_reviewed") is not True
            or stage6.get("coverage_issues") or stage6.get("quality_control", {}).get("required_revisions")) :
        st.warning("Analytical conclusions withheld pending revision.")
        render_fields({key: body[key] for key in ("required_revisions", "critical_flag_explanations", "evaluation_limitations") if key in body})
        return
    st.info("Conditional research, not a confirmed market forecast.")
    if report.get("generated_at"):
        st.caption("Briefing assembled: " + pd.Timestamp(report["generated_at"]).strftime("%d/%m/%Y %H:%M UTC"))
    cross = body.get("cross_asset_analysis", {})
    assessments = body.get("asset_assessments", cross.get("asset_assessments", []))
    if assessments:
        st.markdown("**Cross-asset outlook**")
        table = pd.DataFrame(assessments)
        columns = [c for c in ["instrument", "time_horizon", "directional_bias", "confidence"] if c in table.columns]
        st.caption("Conditional instrument biases, not observed price movements or trade signals.")
        st.dataframe(table[columns].rename(columns=lambda c: c.replace("_", " ").title()), hide_index=True, width="stretch")
        if assessments:
            with st.expander("Instrument drivers, transmission and invalidation conditions"):
                render_fields({"asset_assessments": assessments})
    for key, value in body.items():
        if key == "asset_assessments":
            continue
        if key == "cross_asset_analysis" and isinstance(value, dict):
            with st.expander("Detailed cross-asset analysis"):
                render_fields(value)
        elif key == "scenario_analysis" and isinstance(value, list):
            st.markdown("**Scenario analysis**")
            if not value:
                st.caption("No scenario analysis available.")
            for scenario in value:
                if not isinstance(scenario, dict):
                    continue
                with st.container(border=True):
                    st.markdown("**" + str(scenario.get("scenario", "Scenario")) + " case**")
                    st.caption(str(scenario.get("time_horizon", "")) + " | Confidence: " + str(scenario.get("confidence", "Unknown")))
                    st.write(str(scenario.get("description", "")))
                    for implication in scenario.get("asset_implications", []):
                        st.text(str(implication))
                    with st.expander("Scenario assumptions and risks"):
                        render_fields({k: v for k, v in scenario.items() if k not in {"scenario", "description", "time_horizon", "confidence", "asset_implications"}})
        elif key in {"economic_analysis", "critical_analysis", "quality_control", "scenario_analysis"}:
            with st.expander(key.replace("_", " ").title()):
                render_fields({key: value})
        else:
            render_fields({key: value})


def render_analysis(result_area):
    st.markdown('<p class="terminal-label">02 / AI MARKET INTELLIGENCE</p>', unsafe_allow_html=True)
    st.caption("Institutional Cross-Asset Research Assistant")
    event = st.text_area("Enter financial news or an economic release", placeholder="Paste a central bank announcement, economic release or financial news article...", height=125)
    asset_options = ["Foreign Exchange", "Government Bonds", "Equities", "Energy", "Precious Metals", "Corporate Credit"]
    horizon_options = ["Immediate (0-24 hours)", "Short-term (1-30 days)", "Medium-term (1-6 months)"]
    col1, col2 = st.columns(2)
    with col1:
        assets = st.multiselect("Asset coverage", asset_options, default=asset_options)
    with col2:
        horizons = st.multiselect("Research horizons", horizon_options, default=horizon_options)
    briefing = st.radio("Briefing format", REPORT_FORMATS, horizontal=True)
    config = (event, tuple(assets), tuple(horizons), briefing)
    if st.button("Generate Market Intelligence Report", type="primary", width="stretch"):
        st.session_state.pop("research_result", None)
        st.session_state.pop("research_config", None)
        if not event.strip():
            st.warning("Please enter a financial event.")
        elif not assets or not horizons:
            st.warning("Select at least one asset class and research horizon.")
        else:
            started = time.monotonic()
            indicator = st.progress(0, text="Starting research...")
            def update_progress(index, name):
                indicator.progress(index / 6, text=f"{name} | {time.monotonic()-started:.0f}s elapsed")
            with st.spinner("Research running; please do not submit again..."):
                try:
                    result = run_research_pipeline(event, asset_classes=assets, horizons=horizons, report_format=briefing, progress=update_progress)
                    indicator.progress(1.0, text=f"{result.get('status', 'Finished')} | {time.monotonic()-started:.0f}s elapsed")
                    st.session_state["research_result"] = result
                    st.session_state["research_config"] = config
                except Exception as error:
                    traceback.print_exc()
                    indicator.empty()
                    st.error(f"Research interrupted ({type(error).__name__}). Check the terminal for details before retrying.")
    result = st.session_state.get("research_result") if st.session_state.get("research_config") == config else None
    modules = [("research", "Information Extraction"), ("research", "Source Verification"), ("stage_3", "Economic Analysis"), ("stage_4", "Cross-Asset Analysis"), ("stage_5", "Critical Analysis"), ("stage_6", "Quality Control"), ("stage_7", "Final Briefing")]
    with st.expander("Analytical pipeline status"):
        for number, (key, module) in enumerate(modules, start=1):
            left, right = st.columns([4, 1])
            left.write(f"{number:02d} | {module}")
            status = "STANDBY"
            if result:
                if result.get("failed_stage") == key:
                    status = result.get("status", "Failed").upper()
                elif key in result.get("completed_stages", []) or (key == "stage_7" and result.get("status") == "Completed" and result.get("stage_7", {}).get("status") == "Completed"):
                    status = "DONE"
                else:
                    status = "PENDING"
            right.caption(status)
    if result is not None:
        with result_area:
            render_report(result)
    elif "research_result" in st.session_state:
        st.caption("Inputs changed. Generate a report to display the selected research.")


def render_history():
    st.title("Research History")
    st.caption("Local saved research | Read-only archive | No AI requests")
    records, skipped = read_history(CHECKPOINT_DIR)
    if skipped:
        st.warning(f"{skipped} invalid or unreadable checkpoint(s) skipped.")
    if not records:
        st.info("No saved research yet. Generate a report in the Terminal.")
        return
    rows = [(r, summary(r, QC_VERSION)) for r in records]
    cols = st.columns(3)
    cols[0].metric("Saved research", len(rows))
    cols[1].metric("Released", sum(s["Release"] == "Pass" for _, s in rows))
    cols[2].metric("Withheld / revise", sum(s["Release"] in {"Withhold", "Revise"} for _, s in rows))
    query = st.text_input("Search research events", key="history_search").casefold().strip()
    decisions = st.multiselect("Release decision", sorted({str(s["Release"]) for _, s in rows}), key="history_decisions")
    matches = [(r, s) for r, s in rows if query in s["Event"].casefold() and (not decisions or s["Release"] in decisions)]
    if not matches:
        st.info("No matching research.")
        return
    frame = pd.DataFrame([s for _, s in matches])
    frame["Updated (UTC)"] = pd.to_datetime(frame["Updated (UTC)"], errors="coerce", utc=True).dt.strftime("%d/%m/%Y %H:%M")
    st.dataframe(frame, hide_index=True, width="stretch")
    lookup = {r["research_id"]: (r, s) for r, s in matches}
    selected = st.selectbox("Open saved research", list(lookup), format_func=lambda key: lookup[key][1]["Event"][:140] + " | " + key[:8], key="history_selected")
    record, details = lookup[selected]
    st.write(record["event"])
    st.caption("Historical snapshot, not a current market forecast. Repeated runs of the same configuration may overwrite its checkpoint.")
    st.download_button("Download research record (JSON)", export_record(record, QC_VERSION), file_name=f"marketedge-{selected[:12]}.json", mime="application/json")
    if released(record, QC_VERSION):
        render_report(record)
    else:
        st.warning("Analytical conclusions unavailable or withheld under current release safeguards. Older QC versions require reassessment in the Terminal.")
        st.write("Saved status: " + str(details["Status"]) + " | Archive decision: " + str(details["Release"]))
        import json
        notes = json.loads(export_record(record, QC_VERSION)).get("review_notes", {})
        render_fields(notes)


if page == "Terminal":


    st.markdown(
        '<p class="terminal-status">'
        'MARKET DATA | YAHOO FINANCE + FRED | DAILY / DELAYED'
        '</p>',
        unsafe_allow_html=True
    )

    # Market ticker cards

    ticker_assets = [
        "S&P 500",
        "NASDAQ 100",
        "FTSE 100",
        "GBP/USD",
        "Gold"
    ]

    columns = st.columns(5)

    for column, asset in zip(columns, ticker_assets):

        snapshot = get_market_snapshot(
            MARKET_TICKERS[asset]
        )

        if snapshot is None:
            column.metric(asset, "Unavailable")
            continue

        latest = snapshot["price"]
        change = snapshot["change_pct"]

        decimals = 4 if "/" in asset else 2

        column.metric(
            asset,
            f"{latest:,.{decimals}f}",
            f"{change:+.2f}%"
        )

        column.caption(
            f"Yahoo Finance\n\n{pd.Timestamp(snapshot['timestamp']).strftime('%d/%m/%Y')}"
        )   

    st.divider()

    chart_panel, analysis_panel = st.columns([3, 2], gap="medium")
    with chart_panel:
        # Interactive main chart

        st.markdown(
            '<p class="terminal-label">'
            '01 / MARKET PRICE ACTION'
            '</p>',
            unsafe_allow_html=True
        )

        col1, col2, col3 = st.columns([2, 1, 1])

        with col1:
            asset = st.selectbox(
                "Instrument",
                list(markets)
            )

        with col2:
            timeframe = st.selectbox(
                "Timeframe",
                ["1M", "3M", "6M", "1Y"],
                index=1
            )

        with col3:
            chart_type = st.selectbox(
                "Chart type",
                ["Candlestick", "Line"]
            )

        periods = {
            "1M": 22,
            "3M": 65,
            "6M": 130,
            "1Y": 260
        }

        data = fetch_market_data(
            MARKET_TICKERS[asset]
        ).tail(periods[timeframe])

        if data.empty:
            st.error("Market data unavailable. Please try again later.")


        else:
            st.caption(
                f"Source: Yahoo Finance | "
                f"Latest data date: {data.index[-1].strftime('%d/%m/%Y')} | "
                "Daily data, potentially delayed"
            ) 

            fig = go.Figure()

            if chart_type == "Candlestick":

                fig.add_trace(
                    go.Candlestick(
                        x=data.index,
                        open=data["Open"],
                        high=data["High"],
                        low=data["Low"],
                        close=data["Close"],
                        increasing_line_color="#34D399",
                        decreasing_line_color="#F87171",
                        name=asset
                    )
                )

            else:

                fig.add_trace(
                    go.Scatter(
                        x=data.index,
                        y=data["Close"],
                        mode="lines",
                        line=dict(
                            color="#38BDF8",
                            width=2
                        ),
                        fill="tozeroy",
                        fillcolor="rgba(56,189,248,0.08)",
                        name=asset
                    )
                )

                fig.update_yaxes(
                    range=[
                        data["Close"].min() * 0.99,
                        data["Close"].max() * 1.01
                    ]
                )

            fig.update_layout(
                xaxis_rangeslider_visible=False
            )

            fig.update_xaxes(
                tickformat="%d/%m/%Y",
                hoverformat="%d/%m/%Y",
                rangebreaks=[
                    dict(bounds=["sat", "mon"])
                ]
            )

            st.plotly_chart(
                style_chart(fig, 420),
                width="stretch"
            )

    with analysis_panel:
        analysis_container = st.container(border=True)
    # Reserve a full-width output area after the charts.
    # Secondary charts

    left, right = st.columns(2)

    with left:

        st.markdown(
            '<p class="terminal-label">'
            '03 / CROSS-ASSET PERFORMANCE'
            '</p>',
            unsafe_allow_html=True
        )

        snapshots = get_cross_asset_performance(list(markets))

        if snapshots.empty:
            st.warning("Cross-asset data unavailable.")
        else:
            performance = snapshots.set_index("Asset")["Change (%)"].sort_values()
            st.caption("Yahoo Finance | Latest daily bars vs previous close; dates may differ by market.")
            missing = [name for name in markets if name not in performance.index]
            if missing:
                st.warning("Unavailable: " + ", ".join(missing))
            fig = go.Figure(
                go.Bar(
                    x=performance.values,
                    y=performance.index,
                    orientation="h",
                    marker_color=[
                        "#34D399" if value >= 0
                        else "#F87171"
                        for value in performance
                    ],
                    text=[
                        f"{value:+.2f}%"
                        for value in performance
                    ],
                    textposition="auto"
                )
            )

            fig.update_xaxes(ticksuffix="%")

            st.plotly_chart(
                style_chart(fig, 320),
                width="stretch"
            )
            st.dataframe(snapshots[["Asset", "Timestamp"]].assign(Timestamp=lambda df: df["Timestamp"].map(lambda value: pd.Timestamp(value).strftime("%d/%m/%Y"))), hide_index=True, width="stretch")

    with right:

        st.markdown(
            '<p class="terminal-label">'
            '04 / US TREASURY YIELD CURVE'
            '</p>',
            unsafe_allow_html=True
        )

        maturities = ["3M", "6M", "1Y", "2Y", "5Y", "10Y", "30Y"]
        yields = fetch_treasury_yields()
        if len(yields) < 2:
            st.warning("Treasury yield data unavailable or insufficient. No simulated fallback is used.")
        else:
            latest = yields.iloc[-1]
            previous = yields.iloc[max(0, len(yields) - 22)]
            fig = go.Figure()
            for row, color, dash in [(latest, "#38BDF8", "solid"), (previous, "#64748B", "dash")]:
                fig.add_trace(go.Scatter(
                    x=maturities, y=row.tolist(), mode="lines+markers",
                    name=row.name.strftime("%d/%m/%Y"),
                    line=dict(color=color, width=2, dash=dash)
                ))
            fig.update_yaxes(ticksuffix="%")
            st.plotly_chart(style_chart(fig, 320), width="stretch")
            st.caption("Source: FRED / Federal Reserve H.15 | Daily constant-maturity yields | Comparison: up to 21 observations earlier")

    # Heatmap and correlation matrix

    left, right = st.columns(2)

    with left:

        st.markdown(
            '<p class="terminal-label">'
            '05 / SECTOR HEATMAP'
            '</p>',
            unsafe_allow_html=True
        )

        sector_data = get_sector_performance()
        if sector_data.empty:
            st.warning("Sector data unavailable. No simulated fallback is used.")
        else:
            sector_data = sector_data.dropna(subset=["Change (%)"])
            sectors = sector_data["Sector"].tolist()
            sector_returns = sector_data["Change (%)"].tolist()
            if len(sectors) < 11:
                st.warning(f"Only {len(sectors)} of 11 sectors available.")
            limit = max([abs(v) for v in sector_returns] + [0.01])
            fig = go.Figure(go.Treemap(
                labels=sectors,
                parents=[""] * len(sectors),
                values=[1] * len(sectors),
                customdata=sector_returns,
                texttemplate="%{label}<br>%{customdata:+.2f}%",
                marker=dict(colors=sector_returns,
                            colorscale=[[0, "#991B1B"], [0.5, "#263449"], [1, "#166534"]],
                            cmin=-limit, cmax=limit),
                hovertemplate="%{label}: %{customdata:+.2f}%<extra></extra>"
            ))
            st.plotly_chart(style_chart(fig, 350), width="stretch")
            dates = [pd.Timestamp(value).strftime("%d/%m/%Y") for value in sorted(set(sector_data["Timestamp"].astype(str).str[:10]))]
            st.caption("Yahoo Finance | US sector ETF proxies | Daily price changes | " + ", ".join(dates))
            st.caption("Equal-sized tiles; not weighted by market capitalisation.")

    with right:

        st.markdown(
            '<p class="terminal-label">'
            '06 / CROSS-ASSET CORRELATION'
            '</p>',
            unsafe_allow_html=True
        )

        correlation = get_correlation_matrix(markets, days=60)
        if correlation.empty or len(correlation) < 2 or correlation.isna().all().all():
            st.warning("Insufficient correlation data. No simulated fallback is used.")
        else:
            missing = [name for name in markets if name not in correlation.columns]
            if missing:
                st.warning("Missing instruments: " + ", ".join(missing))
            if correlation.isna().any().any():
                st.warning("Blank cells indicate insufficient overlapping returns or undefined correlation.")
            fig = go.Figure(go.Heatmap(
                z=correlation.values,
                x=correlation.columns.tolist(),
                y=correlation.index.tolist(),
                zmin=-1, zmax=1,
                colorscale="RdBu",
                texttemplate="%{z:.2f}",
                textfont=dict(size=10),
                hoverongaps=False,
                colorbar=dict(thickness=10, x=1.03, xanchor="left", tickfont=dict(size=10))
            ))
            style_chart(fig, 400)
            fig.update_layout(margin=dict(l=110, r=65, t=20, b=100))
            fig.update_yaxes(side="left", autorange="reversed", automargin=True, tickfont=dict(size=10))
            fig.update_xaxes(tickangle=-45, automargin=True, tickfont=dict(size=10))
            st.plotly_chart(fig, width="stretch")
            st.caption("Yahoo Finance | Pearson correlation of daily close-to-close returns | Latest 60 date rows; minimum 20 overlapping returns per pair.")
            st.caption("Market closing times and holidays differ. Gold and Brent use futures prices.")

    st.caption(
        "Ticker cards and price chart use Yahoo Finance daily data, potentially delayed. "
        "Cross-asset performance also uses Yahoo Finance daily data. Treasury yields use FRED. Sector heatmap uses Yahoo Finance ETF proxies. Correlations use historical Yahoo Finance returns. "
        "Data may be delayed, incomplete or revised."
    )


    result_area = st.container()
    with analysis_container:
        render_analysis(result_area)

# ==========================================
# AI MARKET ANALYSIS
# ==========================================

# ==========================================
# ADDITIONAL WORKSPACES
# ==========================================

elif page == "Research History":
    render_history()

elif page == "Evaluation Lab":
    render_evaluation_lab(CHECKPOINT_DIR, QC_VERSION)


# ==========================================
# TERMINAL FOOTER
# ==========================================

st.divider()

st.caption(
    "MARKETEDGE AI | GLOBAL MARKETS INTELLIGENCE "
    "| V2.0 DEVELOPMENT BUILD"
)
