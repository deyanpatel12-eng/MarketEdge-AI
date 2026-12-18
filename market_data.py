
import yfinance as yf
import pandas as pd
import streamlit as st

# ==========================================
# GLOBAL MARKET INSTRUMENTS
# ==========================================

MARKET_TICKERS = {
    # Equity indices
    "S&P 500": "^GSPC",
    "NASDAQ 100": "^NDX",
    "Dow Jones": "^DJI",
    "FTSE 100": "^FTSE",
    "DAX": "^GDAXI",
    "Nikkei 225": "^N225",

    # Foreign exchange
    "GBP/USD": "GBPUSD=X",
    "EUR/USD": "EURUSD=X",
    "USD/JPY": "JPY=X",
    "USD/CHF": "CHF=X",
    "AUD/USD": "AUDUSD=X",
    "USD/CAD": "CAD=X",

    # Commodities
    "Gold": "GC=F",
    "Silver": "SI=F",
    "Brent Crude": "BZ=F",
    "WTI Crude": "CL=F",
    "Natural Gas": "NG=F",

    # Market indicators
    "US 10Y Yield": "^TNX",
    "VIX": "^VIX",
    "US Dollar Index": "DX-Y.NYB",

    # Corporate credit ETF proxies
    "Investment Grade Credit": "LQD",
    "High Yield Credit": "HYG"
}


# ==========================================
# US SECTOR ETF PROXIES
# ==========================================

SECTOR_TICKERS = {
    "Technology": "XLK",
    "Financials": "XLF",
    "Energy": "XLE",
    "Healthcare": "XLV",
    "Industrials": "XLI",
    "Utilities": "XLU",
    "Consumer Discretionary": "XLY",
    "Consumer Staples": "XLP",
    "Materials": "XLB",
    "Real Estate": "XLRE",
    "Communication Services": "XLC"
}


# ==========================================
# HISTORICAL MARKET DATA
# ==========================================

@st.cache_data(ttl=900, show_spinner=False)
def fetch_market_data(ticker, period="1y"):

    try:

        data = yf.Ticker(ticker).history(
            period=period,
            interval="1d",
            auto_adjust=False,
            timeout=15
        )

        if data.empty:
            return pd.DataFrame()

        required_columns = [
            "Open",
            "High",
            "Low",
            "Close"
        ]

        if not all(
            column in data.columns
            for column in required_columns
        ):
            return pd.DataFrame()

        data = data.dropna(
            subset=required_columns
        )

        return data.sort_index()

    except Exception:

        return pd.DataFrame()


# ==========================================
# MARKET SNAPSHOT
# ==========================================

def get_market_snapshot(ticker):

    data = fetch_market_data(
        ticker,
        period="5d"
    )

    if len(data) < 2:
        return None

    latest = float(data["Close"].iloc[-1])
    previous = float(data["Close"].iloc[-2])

    if previous == 0:
        return None

    change = latest - previous
    change_pct = (change / previous) * 100

    return {
        "ticker": ticker,
        "price": latest,
        "previous_close": previous,
        "change": change,
        "change_pct": change_pct,
        "timestamp": data.index[-1].isoformat(),
        "source": "Yahoo Finance",
        "frequency": "Daily",
        "status": "Available"
    }


# ==========================================
# SECTOR PERFORMANCE
# ==========================================

@st.cache_data(ttl=900, show_spinner=False)
def get_sector_performance():

    results = []

    for sector, ticker in SECTOR_TICKERS.items():

        snapshot = get_market_snapshot(ticker)

        if snapshot is not None:

            results.append({
                "Sector": sector,
                "Ticker": ticker,
                "Price": snapshot["price"],
                "Change (%)": snapshot["change_pct"],
                "Timestamp": snapshot["timestamp"]
            })

    return pd.DataFrame(results)


# ==========================================
# CROSS-ASSET PERFORMANCE
# ==========================================

def get_cross_asset_performance(assets):

    results = []

    for asset in assets:

        ticker = MARKET_TICKERS.get(asset)

        if ticker is None:
            continue

        snapshot = get_market_snapshot(ticker)

        if snapshot is not None:

            results.append({
                "Asset": asset,
                "Ticker": ticker,
                "Price": snapshot["price"],
                "Change (%)": snapshot["change_pct"],
                "Timestamp": snapshot["timestamp"]
            })

    return pd.DataFrame(results)


# ==========================================
# CROSS-ASSET CORRELATION
# ==========================================

def get_correlation_matrix(assets, days=60):

    prices = {}

    for asset in assets:

        ticker = MARKET_TICKERS.get(asset)

        if ticker is None:
            continue

        data = fetch_market_data(ticker)

        if not data.empty:

            close = data["Close"].copy()

            close.index = pd.to_datetime(
                close.index
            ).tz_localize(None).normalize()

            close = close[
                ~close.index.duplicated(keep="last")
            ]

            prices[asset] = close

    if len(prices) < 2:
        return pd.DataFrame()

    closing_prices = pd.DataFrame(prices)

    returns = closing_prices.pct_change(
        fill_method=None
    ).tail(days)

    return returns.corr(min_periods=20)
