import time
import json
import logging
from datetime import datetime, timezone

import streamlit as st
import pandas as pd
import numpy as np
import requests
import yfinance as yf
import plotly.express as px
import plotly.graph_objects as go

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("liquidity_dashboard")


# =============================================================================
# MACRO LIQUIDITY REGIME CONFIG
# =============================================================================

FRED_SERIES = {
    "us_m2": "M2SL",
    "ea_m3": "MABMM301EZM189S",
    "cn_m2": "MYAGM2CNM189N",
    "fed_bs": "WALCL",
    "ecb_bs": "ECBASSETSW",
    "credit_spread": "BAMLC0A0CM",
    "dollar_index": "DTWEXBGS",
}

DISCONTINUED_SERIES = {
    "cn_m2": (
        "FRED series MYAGM2CNM189N (M2 for China) stopped publishing after Aug 2019 — "
        "it is discontinued, not lagged. No free real-time replacement was found on FRED "
        "as of this build; weight is automatically redistributed to the remaining components."
    ),
}

GLOBAL_M2_SUBWEIGHTS = {
    "us_m2": 0.45,
    "ea_m3": 0.25,
    "cn_m2": 0.30,
}

REGIME_WEIGHTS = {
    "global_m2": 0.40,
    "fed_bs": 0.20,
    "ecb_bs": 0.10,
    "cn_m2_standalone": 0.10,
    "credit_spread": 0.10,
    "dollar_index": 0.10,
}

ZSCORE_WINDOW_MONTHS = 36
MIN_RELIABLE_VOLUME = 10_000


# =============================================================================
# TICKER MAP & THEME WEIGHTS — UPDATED FROM NEW SECTION/LAYER STRUCTURE
# =============================================================================
# Cleanup notes:
# - Fixed missing commas / duplicate tickers from the pasted SECTIONS.
# - PANW is now only in INFRA Layer 4, as per your note.
# - CEO/CHL are excluded because they are delisted ADRs and will usually break yfinance.
# - HIJP normalized to HIJP.L for Yahoo Finance.
# - Added 5803.T based on your Fujikura note. Remove it if you only want 5801.T.
# - If ADPORTS.AD or ADNOCGAS.AB fail in yfinance, verify the correct UAE exchange suffix.
# =============================================================================

TICKER_MAP = {
    "Bitcoin & Gold": [
        "BTC-USD",
        "GLD",
    ],

    # INFRA target: 14%
    # Layer weight: 35% => 0.14 * 0.35 = 4.9%
    "INFRA L1: Hard Assets & Global Freight": [
        "TPL",
        "ADPORTS.AD",
        "ICTEF",
        "CNI",
        "CP",
        "UNP",
        "MATX",
        "DSV.CO",
        "RYN",
        "CNR.TO",
    ],

    # INFRA target: 14%
    # Layer weight: 40% => 0.14 * 0.40 = 5.6%
    "INFRA L2: Electrification, Grid & Utilities": [
        "LIN",
        "ABBN.SW",
        "SU.PA",
        "GEV",
        "ETN",
        "NVT",
        "CEG",
        "PWR",
        "PRY.MI",
        "5801.T",
        "5803.T",
        "VRT",
        "AGX",
        "PH",
        "BE",
        "AI.PA",
    ],

    # INFRA target: 14%
    # Layer weight: 10% => 0.14 * 0.10 = 1.4%
    "INFRA L3: Water & Environmental": [
        "XYL",
        "ECL",
        "WM",
        "RSG",
        "CWCO",
        "BMI",
        "LNN",
    ],

    # INFRA target: 14%
    # Layer weight: 15% => 0.14 * 0.15 = 2.1%
    "INFRA L4: Cyber, Networking & Tech-Adjacent": [
        "ANET",
        "FTNT",
        "CHKP",
        "CRWD",
        "ZS",
        "PANW",
        "OKTA",
        "ADTN",
        "CALX",
        "HLIT",
    ],

    # ENERGY & COMMODITY target: 18%
    # Layer weight: 30% => 0.18 * 0.30 = 5.4%
    "ENERGY L1: Monetary Royalties": [
        "FNV",
        "WPM",
        "BSM",
        "DMLP",
        "AEM",
    ],

    # ENERGY & COMMODITY target: 18%
    # Layer weight: 40% => 0.18 * 0.40 = 7.2%
    "ENERGY L2: Baseload & Nuclear Energy": [
        "CCJ",
        "UUUU",
        "CNQ",
        "XOM",
        "SU",
        "EQT",
        "CVX",
        "IMO",
        "DINO",
        "DTM",
        "NTOIY",
    ],

    # ENERGY & COMMODITY target: 18%
    # Layer weight: 30% => 0.18 * 0.30 = 5.4%
    "ENERGY L3: Industrial & Critical Materials": [
        "FCX",
        "SCCO",
        "BHP",
        "NEM",
        "STLD",
        "CAT",
        "3750.HK",
        "COP",
        "NUE",
        "HBM",
        "AA",
        "ALB",
        "ALM",
        "LYL.AX",
        "ADM",
        "CTVA",
    ],

    # AI/SEMIS target: 10%
    # Layer weight: 45% => 0.10 * 0.45 = 4.5%
    "AI/SEMIS L1: Physical Monopolies, Foundry & Materials": [
        "TSM",
        "ASML",
        "SHECY",
        "ENTG",
        "GFS",
        "6920.T",
        "AXTI",
        "ALMU",
        "AMKR",
    ],

    # AI/SEMIS target: 10%
    # Layer weight: 30% => 0.10 * 0.30 = 3.0%
    "AI/SEMIS L2: Architecture, Robotics, Edge & Memory": [
        "AVGO",
        "CDNS",
        "QCOM",
        "FANUY",
        "8035.T",
        "SNPS",
        "MRAM",
        "AMBA",
        "PENG",
        "LSCC",
    ],

    # AI/SEMIS target: 10%
    # Layer weight: 15% => 0.10 * 0.15 = 1.5%
    "AI/SEMIS L3: Velocity Applications": [
        "NOW",
        "STX",
    ],

    # AI/SEMIS target: 10%
    # Layer weight: 10% => 0.10 * 0.10 = 1.0%
    "AI/SEMIS L4: Vertical Software & Data Monopolies": [
        "VRSN",
        "MANH",
        "WTC.AX",
        "DSGX",
        "FDS",
        "KXS.TO",
        "TRMB",
        "IKTSY",
        "JBHT",
        "HUBG",
    ],

    # EM target: 7%
    # Layer weight: 50% => 0.07 * 0.50 = 3.5%
    "EM L1: India": [
        "ABB.NS",
        "SIEMENS.NS",
        "POWERINDIA.NS",
        "CGPOWER.NS",
        "DIXON.NS",
        "KAYNES.NS",
        "HFCL.NS",
        "CONCOR.NS",
        "SUNPHARMA.NS",
        "HCLTECH.NS",
        "PIIND.NS",
        "STLTECH.NS",
        "PRECWIRE.NS",
        "MTARTECH.NS",
        "HINDCOPPER.NS",
        "DIACABS.NS",
    ],

    # EM target: 7%
    # Layer weight: 20% => 0.07 * 0.20 = 1.4%
    "EM L2: GCC": [
        "2222.SR",
        "ADNOCGAS.AB",
        "2082.SR",
        "7010.SR",
    ],

    # EM target: 7%
    # Layer weight: 30% => 0.07 * 0.30 = 2.1%
    "EM L3: Other Jurisdictions": [
        "TLK",
        "VALE",
        "0883.HK",
        "CSUAY",
        "0941.HK",
        "BABAF",
        "YPF",
        "INDO",
        "ISDE.L",
        "HIJP.L",
        "KAP.IL",
    ],

    # Retained from original dashboard to keep the allocation framework complete.
    "Healthcare & Longevity": [
        "NVO",
        "AZN",
        "ISRG",
        "TMO",
    ],
}


SPECIAL_THEMES = ["Bitcoin & Gold"]


# =============================================================================
# UPDATED BASE WEIGHTS
# =============================================================================
# These are derived from:
#   section target_pct * layer weight
#
# INFRA:              14%
# ENERGY & COMMODITY: 18%
# AI/SEMIS:           10%
# EM:                  7%
# Healthcare:          6%
# Bitcoin & Gold:     35%
# Cash Reserve:       10%
#
# Total:             100%
# =============================================================================

THEME_BASE_WEIGHTS = {
    "INFRA L1: Hard Assets & Global Freight": 0.0490,
    "INFRA L2: Electrification, Grid & Utilities": 0.0560,
    "INFRA L3: Water & Environmental": 0.0140,
    "INFRA L4: Cyber, Networking & Tech-Adjacent": 0.0210,

    "ENERGY L1: Monetary Royalties": 0.0540,
    "ENERGY L2: Baseload & Nuclear Energy": 0.0720,
    "ENERGY L3: Industrial & Critical Materials": 0.0540,

    "AI/SEMIS L1: Physical Monopolies, Foundry & Materials": 0.0450,
    "AI/SEMIS L2: Architecture, Robotics, Edge & Memory": 0.0300,
    "AI/SEMIS L3: Velocity Applications": 0.0150,
    "AI/SEMIS L4: Vertical Software & Data Monopolies": 0.0100,

    "EM L1: India": 0.0350,
    "EM L2: GCC": 0.0140,
    "EM L3: Other Jurisdictions": 0.0210,

    "Healthcare & Longevity": 0.0600,
    "Bitcoin & Gold": 0.3500,
    "Cash Reserve": 0.1000,
}


# =============================================================================
# AI CLUSTER CAP
# =============================================================================
# Under the new structure, the full AI/SEMIS section is treated as the AI cluster.
# =============================================================================

AI_CLUSTER_THEMES = [
    "AI/SEMIS L1: Physical Monopolies, Foundry & Materials",
    "AI/SEMIS L2: Architecture, Robotics, Edge & Memory",
    "AI/SEMIS L3: Velocity Applications",
    "AI/SEMIS L4: Vertical Software & Data Monopolies",
]


CAP_EXEMPT_THEMES = [
    "Cash Reserve",
    "Bitcoin & Gold",
]


HARD_MONEY_SPLIT = {
    "Gold": 10 / 35,
    "Bitcoin": 25 / 35,
}


DCA_DEFAULTS = {
    "max_theme_weight": 0.20,
    "max_ai_cluster_weight": 0.30,
    "hard_money_floor": 0.15,
}


# Deduplicate exact ticker symbols while preserving order.
ALL_TICKERS = list(
    dict.fromkeys(
        ticker
        for sublist in TICKER_MAP.values()
        for ticker in sublist
    )
)


MARKET_SESSION_LABELS = {
    "PRE": "Pre-Market",
    "PREPRE": "Pre-Market",
    "REGULAR": "Regular Hours",
    "POST": "After Hours",
    "POSTPOST": "After Hours",
    "CLOSED": "Closed",
}


# =============================================================================
# STREAMLIT PAGE CONFIG
# =============================================================================

st.set_page_config(
    layout="wide",
    page_title="Institutional Liquidity Flow Map",
    page_icon="⚡",
)

st.title("⚡ Structural Liquidity & Sector Flow Engine")
st.markdown(
    "Track real-time price/volume momentum and positioning across custom framework layers."
)
st.caption(
    "⚠️ This dashboard uses price change and relative volume as a proxy for institutional "
    "activity (via yfinance). It does not use Level 2, dark-pool, or actual order-flow data. "
    "Treat 'Liquidity Score' as a momentum/volume heuristic, not confirmed institutional flow."
)


# =============================================================================
# MACRO LIQUIDITY REGIME ENGINE
# =============================================================================

def _get_fred_key():
    key = None
    try:
        key = st.secrets.get("FRED_API_KEY", None)
    except Exception:
        key = None

    if not key:
        key = st.sidebar.text_input(
            "FRED API Key (not stored, session only)",
            type="password",
        )
    return key


@st.cache_data(ttl=86400)
def fetch_fred_series(series_id, api_key, start_date="2015-01-01"):
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": start_date,
    }

    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        obs = resp.json().get("observations", [])

        if not obs:
            return pd.Series(dtype=float)

        df = pd.DataFrame(obs)[["date", "value"]]
        df["date"] = pd.to_datetime(df["date"])
        df = df[df["value"] != "."]
        df["value"] = df["value"].astype(float)

        return df.set_index("date")["value"]

    except Exception as e:
        logger.warning(f"FRED fetch failed for {series_id}: {e}")
        return pd.Series(dtype=float)


def to_monthly_yoy(series):
    if series.empty:
        return pd.Series(dtype=float)

    monthly = series.resample("ME").last().ffill()
    return monthly.pct_change(12) * 100


def to_monthly_yoy_diff(series):
    if series.empty:
        return pd.Series(dtype=float)

    monthly = series.resample("ME").last().ffill()
    return monthly.diff(12)


def rolling_zscore_series(series, window=ZSCORE_WINDOW_MONTHS, min_periods=18):
    if series.empty:
        return pd.Series(dtype=float)

    roll_mean = series.rolling(window, min_periods=min_periods).mean()
    roll_std = series.rolling(window, min_periods=min_periods).std()

    z = (series - roll_mean) / roll_std.replace(0, np.nan)
    return z.replace([np.inf, -np.inf], np.nan)


def weighted_composite_row(row, weights):
    avail = {k: v for k, v in row.items() if k in weights and pd.notna(v)}

    if not avail:
        return np.nan

    wsum = sum(weights[k] for k in avail)
    return sum(v * weights[k] for k, v in avail.items()) / wsum


@st.cache_data(ttl=86400)
def compute_component_zscore_frame(api_key):
    raw = {}
    as_of = {}

    for key, series_id in FRED_SERIES.items():
        s = fetch_fred_series(series_id, api_key)
        raw[key] = s
        as_of[key] = s.index.max() if not s.empty else None

    yoy = {
        k: (
            to_monthly_yoy_diff(v)
            if k in ("credit_spread", "dollar_index")
            else to_monthly_yoy(v)
        )
        for k, v in raw.items()
    }

    z = {k: rolling_zscore_series(v) for k, v in yoy.items()}
    df_z = pd.DataFrame(z)

    if df_z.empty:
        return df_z, as_of

    if "credit_spread" in df_z:
        df_z["credit_spread"] = -df_z["credit_spread"]

    if "dollar_index" in df_z:
        df_z["dollar_index"] = -df_z["dollar_index"]

    df_z["global_m2"] = df_z.apply(
        lambda r: weighted_composite_row(r, GLOBAL_M2_SUBWEIGHTS),
        axis=1,
    )

    df_z["cn_m2_standalone"] = df_z.get("cn_m2", np.nan)

    df_z["composite_z"] = df_z.apply(
        lambda r: weighted_composite_row(r, REGIME_WEIGHTS),
        axis=1,
    )

    return df_z, as_of


@st.cache_data(ttl=86400)
def compute_liquidity_regime(api_key):
    df_z, as_of = compute_component_zscore_frame(api_key)

    if df_z.empty:
        return np.nan, pd.DataFrame(), as_of, []

    raw_keys = [
        "us_m2",
        "ea_m3",
        "cn_m2",
        "fed_bs",
        "ecb_bs",
        "credit_spread",
        "dollar_index",
    ]

    latest_by_component = {}

    for k in raw_keys:
        if k in df_z.columns:
            col = df_z[k].dropna()
            latest_by_component[k] = float(col.iloc[-1]) if not col.empty else np.nan
        else:
            latest_by_component[k] = np.nan

    global_m2_now = weighted_composite_row(
        pd.Series(latest_by_component),
        GLOBAL_M2_SUBWEIGHTS,
    )

    component_now = {
        "global_m2": global_m2_now,
        "fed_bs": latest_by_component.get("fed_bs", np.nan),
        "ecb_bs": latest_by_component.get("ecb_bs", np.nan),
        "cn_m2_standalone": latest_by_component.get("cn_m2", np.nan),
        "credit_spread": latest_by_component.get("credit_spread", np.nan),
        "dollar_index": latest_by_component.get("dollar_index", np.nan),
    }

    composite = weighted_composite_row(
        pd.Series(component_now),
        REGIME_WEIGHTS,
    )

    def status_for(component_key, raw_key, value):
        if raw_key in DISCONTINUED_SERIES:
            return "Discontinued"
        if pd.isna(value):
            return "No data"
        return "OK"

    component_keys = list(REGIME_WEIGHTS.keys())
    raw_key_lookup = {
        "global_m2": "us_m2",
        "cn_m2_standalone": "cn_m2",
    }

    table = pd.DataFrame(
        {
            "Component": component_keys,
            "Z-Score": [
                round(component_now[k], 2) if pd.notna(component_now[k]) else None
                for k in component_keys
            ],
            "Weight": [REGIME_WEIGHTS[k] for k in component_keys],
            "Status": [
                status_for(k, raw_key_lookup.get(k, k), component_now[k])
                for k in component_keys
            ],
            "Latest Data As Of": [
                as_of.get(raw_key_lookup.get(k, k), None)
                for k in component_keys
            ],
        }
    )

    notes = [
        DISCONTINUED_SERIES[raw_key_lookup.get(k, k)]
        for k in component_keys
        if raw_key_lookup.get(k, k) in DISCONTINUED_SERIES
    ]

    return (
        float(composite) if pd.notna(composite) else np.nan,
        table,
        as_of,
        notes,
    )


def classify_regime(composite_z):
    if composite_z is None or pd.isna(composite_z):
        return "Unknown — insufficient data", "gray"

    if composite_z > 0.5:
        return "Liquidity Expanding (Tailwind)", "green"

    if composite_z < -0.5:
        return "Liquidity Contracting (Headwind)", "red"

    return "Neutral / Transitional", "orange"


def regime_multiplier(composite_z, clip=(0.7, 1.3), sensitivity=0.15):
    if composite_z is None or pd.isna(composite_z):
        return 1.0

    return float(np.clip(1 + composite_z * sensitivity, clip[0], clip[1]))


# =============================================================================
# PER-THEME LIQUIDITY BETA
# =============================================================================

BETA_MIN_MONTHS = 12
BETA_LIMITED_MONTHS = 24
THEME_RETURN_LOOKBACK = "5y"


@st.cache_data(ttl=86400)
def fetch_monthly_ohlcv_raw(period=THEME_RETURN_LOOKBACK):
    try:
        hist = yf.download(
            ALL_TICKERS,
            period=period,
            interval="1mo",
            group_by="ticker",
            threads=True,
            progress=False,
        )
        return hist
    except Exception as e:
        logger.warning(f"Monthly OHLCV download failed: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=86400)
def fetch_theme_monthly_returns(period=THEME_RETURN_LOOKBACK):
    hist = fetch_monthly_ohlcv_raw(period)

    if hist.empty:
        return pd.DataFrame()

    theme_returns = {}

    for theme, tickers in TICKER_MAP.items():
        per_ticker_rets = []

        for tkr in tickers:
            try:
                if isinstance(hist.columns, pd.MultiIndex):
                    if tkr not in hist.columns.get_level_values(0):
                        continue
                    closes = hist[tkr]["Close"].dropna()
                else:
                    closes = hist["Close"].dropna()

                if len(closes) < 6:
                    continue

                per_ticker_rets.append(closes.pct_change().dropna())

            except Exception:
                continue

        if per_ticker_rets:
            theme_returns[theme] = pd.concat(per_ticker_rets, axis=1).mean(axis=1)

    if not theme_returns:
        return pd.DataFrame()

    df = pd.DataFrame(theme_returns)
    df.index = pd.to_datetime(df.index)
    df.index = df.index.to_period("M").to_timestamp("M")
    df = df.groupby(df.index).mean()

    return df


@st.cache_data(ttl=86400)
def compute_monthly_theme_liquidity_flow(period=THEME_RETURN_LOOKBACK):
    hist = fetch_monthly_ohlcv_raw(period)

    if hist.empty:
        return pd.DataFrame(), None

    rows = []
    as_of_month = None

    for theme, tickers in TICKER_MAP.items():
        per_ticker_scores = []

        for tkr in tickers:
            try:
                if isinstance(hist.columns, pd.MultiIndex):
                    if tkr not in hist.columns.get_level_values(0):
                        continue
                    sub = hist[tkr][["Close", "Volume"]].dropna()
                else:
                    sub = hist[["Close", "Volume"]].dropna()

                if len(sub) < 13:
                    continue

                last_idx = sub.index[-1]
                now = (
                    pd.Timestamp.now(tz=last_idx.tz)
                    if last_idx.tz
                    else pd.Timestamp.now()
                )

                # Remove the current incomplete month if present.
                if last_idx.year == now.year and last_idx.month == now.month:
                    sub = sub.iloc[:-1]

                if len(sub) < 13:
                    continue

                closes = sub["Close"]
                volumes = sub["Volume"]

                if len(closes) < 2:
                    continue

                if closes.iloc[-2] == 0:
                    continue

                month_change_pct = (
                    (closes.iloc[-1] - closes.iloc[-2]) / closes.iloc[-2]
                ) * 100

                trailing_avg_vol = volumes.iloc[:-1].tail(12).mean()
                month_vol = volumes.iloc[-1]

                if pd.isna(trailing_avg_vol) or trailing_avg_vol <= 0:
                    continue

                month_rvol = month_vol / trailing_avg_vol

                month_liq_score = (
                    month_rvol * month_change_pct
                    if month_change_pct > 0
                    else month_rvol * (month_change_pct * 0.5)
                )

                per_ticker_scores.append(
                    {
                        "change": month_change_pct,
                        "rvol": month_rvol,
                        "score": month_liq_score,
                    }
                )

                if as_of_month is None:
                    as_of_month = sub.index[-1]

            except Exception:
                continue

        if per_ticker_scores:
            n = len(per_ticker_scores)

            rows.append(
                {
                    "Theme": theme,
                    "Monthly Change %": round(
                        sum(s["change"] for s in per_ticker_scores) / n,
                        2,
                    ),
                    "Monthly RVOL": round(
                        sum(s["rvol"] for s in per_ticker_scores) / n,
                        2,
                    ),
                    "Monthly Liquidity Score": round(
                        sum(s["score"] for s in per_ticker_scores) / n,
                        2,
                    ),
                    "Constituents With Data": n,
                }
            )

    if not rows:
        return pd.DataFrame(), None

    return pd.DataFrame(rows), as_of_month


@st.cache_data(ttl=86400)
def compute_theme_betas(api_key):
    df_z, _ = compute_component_zscore_frame(api_key)
    theme_returns = fetch_theme_monthly_returns()

    rows = []

    if df_z.empty or theme_returns.empty or "composite_z" not in df_z:
        for theme in TICKER_MAP.keys():
            rows.append(
                {
                    "Theme": theme,
                    "Beta": np.nan,
                    "Correlation": np.nan,
                    "Months of Data": 0,
                    "Confidence": "No data",
                }
            )
        return pd.DataFrame(rows)

    z_series = df_z["composite_z"].dropna()

    for theme in TICKER_MAP.keys():
        if theme not in theme_returns.columns:
            rows.append(
                {
                    "Theme": theme,
                    "Beta": np.nan,
                    "Correlation": np.nan,
                    "Months of Data": 0,
                    "Confidence": "No price history",
                }
            )
            continue

        combined = pd.concat(
            [
                z_series.rename("z"),
                theme_returns[theme].rename("ret"),
            ],
            axis=1,
        ).dropna()

        n = len(combined)

        if n < BETA_MIN_MONTHS:
            rows.append(
                {
                    "Theme": theme,
                    "Beta": np.nan,
                    "Correlation": np.nan,
                    "Months of Data": n,
                    "Confidence": f"Insufficient history (<{BETA_MIN_MONTHS}mo)",
                }
            )
            continue

        try:
            beta, _intercept = np.polyfit(combined["z"], combined["ret"], 1)
            corr = np.corrcoef(combined["z"], combined["ret"])[0, 1]
        except Exception:
            rows.append(
                {
                    "Theme": theme,
                    "Beta": np.nan,
                    "Correlation": np.nan,
                    "Months of Data": n,
                    "Confidence": "Regression failed",
                }
            )
            continue

        confidence = (
            "OK"
            if n >= BETA_LIMITED_MONTHS
            else f"Limited ({BETA_MIN_MONTHS}-{BETA_LIMITED_MONTHS}mo)"
        )

        rows.append(
            {
                "Theme": theme,
                "Beta": round(float(beta), 4),
                "Correlation": round(float(corr), 2),
                "Months of Data": n,
                "Confidence": confidence,
            }
        )

    betas_df = pd.DataFrame(rows)

    valid_betas = betas_df["Beta"].dropna().abs()
    avg_abs_beta = valid_betas.mean() if not valid_betas.empty else np.nan

    def relative_beta(b):
        if pd.isna(b) or pd.isna(avg_abs_beta) or avg_abs_beta == 0:
            return 1.0
        return float(b / avg_abs_beta)

    betas_df["Relative Beta"] = betas_df["Beta"].apply(relative_beta)

    return betas_df


def theme_regime_multiplier(composite_z, relative_beta, clip=(0.5, 1.6), sensitivity=0.15):
    if composite_z is None or pd.isna(composite_z):
        return 1.0

    if relative_beta is None or (
        isinstance(relative_beta, float) and pd.isna(relative_beta)
    ):
        relative_beta = 1.0

    return float(
        np.clip(
            1 + composite_z * sensitivity * relative_beta,
            clip[0],
            clip[1],
        )
    )


# =============================================================================
# MONTHLY DCA DECISION ENGINE
# =============================================================================

def classify_dca_regime(composite_z):
    if composite_z is None or pd.isna(composite_z):
        return {
            "regime": "UNKNOWN",
            "risk_dca_multiplier": 0.75,
            "hard_money_target": 0.20,
            "cash_target": 0.15,
            "description": (
                "Insufficient macro data — using a conservative default posture."
            ),
        }

    if composite_z < -1.5:
        return {
            "regime": "SEVERE_CONTRACTION",
            "risk_dca_multiplier": 0.00,
            "hard_money_target": 0.30,
            "cash_target": 0.30,
            "description": (
                "Severe liquidity contraction — pause growth DCA, build cash and hard money."
            ),
        }

    if composite_z < -0.5:
        return {
            "regime": "CONTRACTION",
            "risk_dca_multiplier": 0.50,
            "hard_money_target": 0.25,
            "cash_target": 0.20,
            "description": (
                "Liquidity headwind — cut high-beta DCA, keep broad/defensive contributions running."
            ),
        }

    if composite_z <= 0.5:
        return {
            "regime": "NEUTRAL",
            "risk_dca_multiplier": 1.00,
            "hard_money_target": 0.20,
            "cash_target": 0.10,
            "description": (
                "No strong macro signal — run the normal monthly allocation."
            ),
        }

    if composite_z <= 1.5:
        return {
            "regime": "EXPANSION",
            "risk_dca_multiplier": 1.15,
            "hard_money_target": 0.18,
            "cash_target": 0.07,
            "description": (
                "Liquidity tailwind — full DCA with a modest tilt toward liquidity-sensitive themes."
            ),
        }

    return {
        "regime": "EUPHORIA",
        "risk_dca_multiplier": 0.75,
        "hard_money_target": 0.20,
        "cash_target": 0.15,
        "description": (
            "Liquidity excess — avoid chasing crowded winners, keep building hard money/cash."
        ),
    }


def map_regime_to_v41_macro_mode(regime_name):
    mapping = {
        "SEVERE_CONTRACTION": "🔴 Forced System Crunch / Active Asset Stripping",
        "CONTRACTION": "🟡 Transition / K-Polarization (Contracting Liquidity)",
        "NEUTRAL": "🟡 Transition / K-Polarization (Contracting Liquidity)",
        "EXPANSION": "🟢 Expansion Mode (Unrestricted System Liquidity)",
        "EUPHORIA": "🟡 Transition / K-Polarization (Contracting Liquidity)",
        "UNKNOWN": "🟡 Transition / K-Polarization (Contracting Liquidity)",
    }

    return mapping.get(
        regime_name,
        "🟡 Transition / K-Polarization (Contracting Liquidity)",
    )


def cap_single_theme(allocation, max_theme=0.20, exempt=None):
    exempt = set(exempt or [])
    alloc = dict(allocation)
    capped = set()

    for _ in range(len(alloc) + 2):
        excess = 0.0
        changed = False

        free_keys = [k for k in alloc if k not in exempt and k not in capped]

        for k in free_keys:
            if alloc[k] > max_theme:
                excess += alloc[k] - max_theme
                alloc[k] = max_theme
                capped.add(k)
                changed = True

        if excess <= 1e-12:
            break

        redistribute_keys = [k for k in alloc if k not in exempt and k not in capped]
        pool = sum(alloc[k] for k in redistribute_keys)

        if pool <= 1e-12:
            if exempt:
                share = excess / len(exempt)
                for k in exempt:
                    alloc[k] = alloc.get(k, 0.0) + share
            break

        for k in redistribute_keys:
            alloc[k] += excess * (alloc[k] / pool)

        if not changed:
            break

    return alloc


def cap_cluster(allocation, cluster_themes, max_cluster=0.30, exempt=None):
    exempt = set(exempt or [])
    alloc = dict(allocation)

    cluster_weight = sum(
        alloc.get(t, 0.0)
        for t in cluster_themes
        if t not in exempt
    )

    if cluster_weight <= max_cluster or cluster_weight <= 1e-12:
        return alloc

    scale = max_cluster / cluster_weight
    excess = 0.0

    for t in cluster_themes:
        if t in exempt:
            continue

        old = alloc.get(t, 0.0)
        new = old * scale
        alloc[t] = new
        excess += old - new

    receivers = {
        k: v
        for k, v in alloc.items()
        if k not in cluster_themes and k not in exempt
    }

    pool = sum(receivers.values())

    if pool <= 1e-12:
        if exempt:
            share = excess / len(exempt)
            for k in exempt:
                alloc[k] = alloc.get(k, 0.0) + share
        return alloc

    for k in receivers:
        alloc[k] += excess * (receivers[k] / pool)

    return alloc


def compute_employee_monthly_dca(
    monthly_saving,
    composite_z,
    betas_df,
    base_weights,
    current_portfolio_weights=None,
    emergency_fund_months=6,
    job_risk="LOW",
    max_theme_weight=0.20,
    max_ai_cluster_weight=0.30,
):
    regime = classify_dca_regime(composite_z)

    if emergency_fund_months < 3:
        emergency_multiplier = 0.25
    elif emergency_fund_months < 6:
        emergency_multiplier = 0.60
    else:
        emergency_multiplier = 1.00

    job_risk = (job_risk or "LOW").upper()

    if job_risk == "HIGH":
        job_multiplier, extra_cash = 0.50, 0.15
    elif job_risk == "MEDIUM":
        job_multiplier, extra_cash = 0.75, 0.07
    else:
        job_multiplier, extra_cash = 1.00, 0.00

    beta_lookup = {}

    if betas_df is not None and not betas_df.empty:
        beta_lookup = betas_df.set_index("Theme")["Relative Beta"].to_dict()

    raw = {}

    for theme, base_weight in base_weights.items():
        if theme == "Cash Reserve":
            continue

        if theme == "Bitcoin & Gold":
            raw[theme] = max(base_weight, regime["hard_money_target"])
            continue

        rel_beta = beta_lookup.get(theme, 1.0)
        multiplier = theme_regime_multiplier(composite_z, rel_beta)

        raw[theme] = (
            base_weight
            * multiplier
            * regime["risk_dca_multiplier"]
            * emergency_multiplier
            * job_multiplier
        )

    raw["Cash Reserve"] = max(
        base_weights.get("Cash Reserve", 0.10),
        regime["cash_target"] + extra_cash,
    )

    total = sum(raw.values())

    target_alloc = (
        {k: v / total for k, v in raw.items()}
        if total > 1e-12
        else {k: 0.0 for k in raw}
    )

    target_alloc = cap_cluster(
        target_alloc,
        AI_CLUSTER_THEMES,
        max_ai_cluster_weight,
        exempt=CAP_EXEMPT_THEMES,
    )

    target_alloc = cap_single_theme(
        target_alloc,
        max_theme_weight,
        exempt=CAP_EXEMPT_THEMES,
    )

    target_alloc = cap_cluster(
        target_alloc,
        AI_CLUSTER_THEMES,
        max_ai_cluster_weight,
        exempt=CAP_EXEMPT_THEMES,
    )

    t = sum(target_alloc.values())

    if t > 1e-12:
        target_alloc = {k: v / t for k, v in target_alloc.items()}

    drift_notes = []
    alloc = target_alloc

    if current_portfolio_weights:
        cur_total = sum(
            v for v in current_portfolio_weights.values() if v and v > 0
        )

        cur_norm = {
            k: (v / cur_total if cur_total > 0 else 0.0)
            for k, v in current_portfolio_weights.items()
        }

        unknown = [k for k in cur_norm if k not in target_alloc]

        if unknown:
            drift_notes.append(
                "Uploaded portfolio has theme(s) not in this engine's map, "
                f"excluded from drift calc: {unknown}"
            )

        gap = {
            k: max(target_alloc[k] - cur_norm.get(k, 0.0), 0.0)
            for k in target_alloc
        }

        gap_total = sum(gap.values())

        if gap_total > 1e-9:
            alloc = {k: gap[k] / gap_total for k in gap}
            drift_notes.append(
                "This month's contribution is weighted toward your most underweight "
                "themes vs. target (gap-based rebalancing)."
            )
        else:
            drift_notes.append(
                "Current portfolio already at/above target everywhere — "
                "falling back to target weights as-is."
            )

        if cur_norm.get("Bitcoin & Gold", 0) < DCA_DEFAULTS["hard_money_floor"]:
            drift_notes.append(
                "⚠️ Hard money is below your "
                f"{DCA_DEFAULTS['hard_money_floor']:.0%} floor in the uploaded portfolio."
            )

        ai_cur = sum(cur_norm.get(t, 0) for t in AI_CLUSTER_THEMES)

        if ai_cur > max_ai_cluster_weight:
            drift_notes.append(
                "⚠️ AI cluster is above its "
                f"{max_ai_cluster_weight:.0%} cap in the uploaded portfolio ({ai_cur:.1%})."
            )

        for k, v in cur_norm.items():
            if k not in CAP_EXEMPT_THEMES and v > max_theme_weight:
                drift_notes.append(
                    f"⚠️ '{k}' is above the {max_theme_weight:.0%} "
                    f"single-theme cap in the uploaded portfolio ({v:.1%})."
                )

    dca_amounts = {k: round(v * monthly_saving, 2) for k, v in alloc.items()}

    hard_money_amount = dca_amounts.get("Bitcoin & Gold", 0.0)

    hard_money_split_amounts = {
        "Gold": round(hard_money_amount * HARD_MONEY_SPLIT["Gold"], 2),
        "Bitcoin": round(hard_money_amount * HARD_MONEY_SPLIT["Bitcoin"], 2),
    }

    return {
        "regime": regime,
        "target_weights": target_alloc,
        "allocation_weights": alloc,
        "dca_amounts": dca_amounts,
        "hard_money_split_amounts": hard_money_split_amounts,
        "drift_notes": drift_notes,
    }


# =============================================================================
# OPTIMIZED BATCH FETCH + METRIC CALCULATION
# =============================================================================

@st.cache_data(ttl=300, show_spinner=False)
def fetch_batch_history(ticker_list):
    if not ticker_list:
        return pd.DataFrame()

    try:
        hist = yf.download(
            ticker_list,
            period="5d",
            interval="1d",
            group_by="ticker",
            threads=True,
            progress=False,
        )
        return hist
    except Exception as e:
        logger.warning(f"Batch history download failed: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=300, show_spinner=False)
def fetch_liquidity_metrics(ticker_list):
    data_rows = []
    failed_tickers = []

    if not ticker_list:
        return pd.DataFrame(), 0.0, failed_tickers

    # SPY benchmark
    spy_pct = None

    try:
        spy = yf.Ticker("SPY")
        spy_hist = spy.history(period="5d")

        if len(spy_hist) >= 2:
            spy_pct = (
                (spy_hist["Close"].iloc[-1] - spy_hist["Close"].iloc[-2])
                / spy_hist["Close"].iloc[-2]
            ) * 100

    except Exception as e:
        logger.warning(f"SPY benchmark fetch failed: {e}")

    if spy_pct is None:
        spy_pct = 0.0

    batch_hist = fetch_batch_history(ticker_list)

    for ticker_symbol in ticker_list:
        try:
            hist = None

            if not batch_hist.empty:
                if isinstance(batch_hist.columns, pd.MultiIndex):
                    if ticker_symbol in batch_hist.columns.get_level_values(0):
                        hist = batch_hist[ticker_symbol].dropna(how="all")
                else:
                    hist = batch_hist

            if hist is None or hist.empty or len(hist) < 2:
                try:
                    hist = yf.Ticker(ticker_symbol).history(period="5d")
                except Exception:
                    failed_tickers.append(
                        (ticker_symbol, "batch miss + individual fetch failed")
                    )
                    continue

            if hist.empty or len(hist) < 2:
                failed_tickers.append((ticker_symbol, "insufficient history"))
                continue

            current_price = float(hist["Close"].iloc[-1])
            prev_close = float(hist["Close"].iloc[-2])
            current_volume = float(hist["Volume"].iloc[-1])
            avg_volume = float(hist["Volume"].iloc[:-1].mean())

            market_state = "REGULAR"
            pre_market_price = None
            currency = "USD"

            if (
                pd.isna(current_price)
                or pd.isna(current_volume)
                or current_volume == 0
            ):
                try:
                    info = yf.Ticker(ticker_symbol).info

                    current_price = info.get("regularMarketPrice", current_price)
                    prev_close = info.get("previousClose", prev_close)
                    current_volume = info.get("regularMarketVolume", current_volume)
                    pre_market_price = info.get("preMarketPrice")
                    market_state = info.get("marketState", "REGULAR")
                    currency = info.get("currency", "USD")

                except Exception:
                    pass

            if pd.isna(prev_close) or prev_close == 0:
                failed_tickers.append((ticker_symbol, "missing previousClose"))
                continue

            if pd.isna(current_price):
                current_price = prev_close

            if pd.isna(current_volume):
                current_volume = 0.0

            is_pre_market = market_state in ("PRE", "PREPRE") and pre_market_price

            if is_pre_market:
                price_change = ((pre_market_price - prev_close) / prev_close) * 100
            else:
                price_change = ((current_price - prev_close) / prev_close) * 100

            rvol = (
                current_volume / avg_volume
                if pd.notna(avg_volume) and avg_volume > 0
                else float("nan")
            )

            alpha_perf = price_change - spy_pct

            volume_confidence = (
                min(1.0, avg_volume / MIN_RELIABLE_VOLUME)
                if pd.notna(avg_volume) and avg_volume > 0
                else 0.0
            )

            liquidity_score_raw = (
                rvol * price_change
                if price_change > 0
                else rvol * (price_change * 0.5)
            )

            liquidity_score = liquidity_score_raw * volume_confidence

            data_rows.append(
                {
                    "Ticker": ticker_symbol,
                    "Price": round(current_price, 2),
                    "Change %": round(price_change, 2),
                    "RVOL": round(rvol, 2) if pd.notna(rvol) else None,
                    "Alpha vs SPY": round(alpha_perf, 2),
                    "Liquidity Score": (
                        round(liquidity_score, 2)
                        if pd.notna(liquidity_score)
                        else None
                    ),
                    "Volume Confidence": round(volume_confidence, 2),
                    "Avg Volume": (
                        round(avg_volume) if pd.notna(avg_volume) else None
                    ),
                    "Current Volume": (
                        round(current_volume) if pd.notna(current_volume) else None
                    ),
                    "Volume State": MARKET_SESSION_LABELS.get(
                        market_state,
                        market_state,
                    ),
                    "Currency": currency,
                }
            )

        except Exception as e:
            failed_tickers.append((ticker_symbol, str(e)))
            continue

    return pd.DataFrame(data_rows), spy_pct, failed_tickers


# =============================================================================
# SIDEBAR — DCA SETTINGS
# =============================================================================

st.sidebar.subheader("💰 Monthly DCA Settings")

monthly_saving = st.sidebar.number_input(
    "Monthly DCA amount",
    min_value=0.0,
    value=1000.0,
    step=100.0,
)

emergency_fund_months = st.sidebar.slider(
    "Emergency fund (months of expenses saved)",
    min_value=0,
    max_value=24,
    value=6,
)

job_risk = st.sidebar.selectbox(
    "Job / income risk",
    ["LOW", "MEDIUM", "HIGH"],
)

portfolio_file = st.sidebar.file_uploader(
    "Optional: current portfolio CSV (columns: Theme, Current Value)",
    type=["csv"],
)

current_portfolio_weights = None

if portfolio_file is not None:
    try:
        pf = pd.read_csv(portfolio_file)

        if {"Theme", "Current Value"}.issubset(pf.columns):
            current_portfolio_weights = (
                pf.groupby("Theme")["Current Value"].sum().to_dict()
            )
        else:
            st.sidebar.error("CSV must have columns: Theme, Current Value")

    except Exception as e:
        st.sidebar.error(f"Couldn't read portfolio CSV: {e}")


# =============================================================================
# ADHOC TICKER SEARCH — FAST PATH
# =============================================================================

st.subheader("🔎 Adhoc Ticker Search")
st.caption(
    "Look up any ticker that isn't part of your curated grid — same Price / RVOL / "
    "Liquidity Score math as the scanner further down, computed on demand."
)

adhoc_input = st.text_input(
    "Ticker symbol(s) — comma-separated for more than one",
    placeholder="e.g. AAPL   or   AAPL, MSFT, 9984.T",
)

if adhoc_input.strip():
    adhoc_tickers = list(
        dict.fromkeys(
            t.strip().upper()
            for t in adhoc_input.split(",")
            if t.strip()
        )
    )

    def _grid_theme_for(ticker):
        for theme, tickers in TICKER_MAP.items():
            if ticker in tickers:
                return theme
        return None

    with st.spinner(f"Fetching {', '.join(adhoc_tickers)}..."):
        adhoc_df, _, adhoc_failed = fetch_liquidity_metrics(adhoc_tickers)

    if not adhoc_df.empty:
        adhoc_rows = list(adhoc_df.iterrows())

        for i in range(0, len(adhoc_rows), 4):
            chunk = adhoc_rows[i:i + 4]
            acols = st.columns(len(chunk))

            for col, (_, row) in zip(acols, chunk):
                with col:
                    currency = row.get("Currency") or "USD"

                    price_str = (
                        f"${row['Price']:,.2f}"
                        if currency == "USD"
                        else f"{row['Price']:,.2f} {currency}"
                    )

                    st.metric(
                        label=row["Ticker"],
                        value=price_str,
                        delta=f"{row['Change %']}%",
                    )

                    st.caption(
                        f"RVOL: {row['RVOL'] if pd.notna(row['RVOL']) else 'N/A'}  |  "
                        f"Liquidity Score: "
                        f"{row['Liquidity Score'] if pd.notna(row['Liquidity Score']) else 'N/A'}"
                    )

                    st.caption(
                        f"α vs SPY: {row['Alpha vs SPY']}%  ·  {row['Volume State']}"
                    )

                    avg_v = row.get("Avg Volume")
                    cur_v = row.get("Current Volume")
                    conf = row.get("Volume Confidence")

                    if pd.notna(avg_v) and pd.notna(cur_v):
                        flag = "⚠️ " if pd.notna(conf) and conf < 1.0 else ""
                        st.caption(
                            f"{flag}Vol: {int(cur_v):,} vs {int(avg_v):,} avg  ·  "
                            f"Confidence: {conf:.2f}"
                        )

                    grid_theme = _grid_theme_for(row["Ticker"])

                    if grid_theme:
                        st.caption(f"📌 Already tracked under *{grid_theme}*")

    if adhoc_failed:
        for tkr, reason in adhoc_failed:
            st.warning(f"Couldn't fetch **{tkr}**: {reason}")

st.divider()


# =============================================================================
# MACRO PANEL — DEFERRED via @st.fragment so search renders instantly
# =============================================================================

@st.fragment
def render_macro_panel():
    st.subheader("🌍 Macro Liquidity Regime")

    fred_key = _get_fred_key()

    if not fred_key:
        st.warning(
            "Enter your FRED API key in the sidebar to compute the liquidity regime score."
        )
        return np.nan, pd.DataFrame(), pd.DataFrame()

    with st.spinner("Pulling macro liquidity data from FRED..."):
        composite_z, regime_table, as_of_dates, discontinued_notes = (
            compute_liquidity_regime(fred_key)
        )

    regime_label, regime_color = classify_regime(composite_z)

    gcol1, gcol2 = st.columns([1, 2])

    with gcol1:
        gauge_value = 0 if pd.isna(composite_z) else round(composite_z, 2)

        gauge = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=gauge_value,
                title={"text": regime_label},
                gauge={
                    "axis": {"range": [-2, 2]},
                    "bar": {"color": regime_color},
                    "steps": [
                        {"range": [-2, -0.5], "color": "#f8d7da"},
                        {"range": [-0.5, 0.5], "color": "#fff3cd"},
                        {"range": [0.5, 2], "color": "#d4edda"},
                    ],
                },
            )
        )

        gauge.update_layout(height=280, margin=dict(t=40, b=10))
        st.plotly_chart(gauge, use_container_width=True)

    with gcol2:
        st.dataframe(regime_table, use_container_width=True, hide_index=True)
        st.caption(
            "Each component shows ITS OWN latest available reading. Z-scores are vs. "
            f"each component's own trailing {ZSCORE_WINDOW_MONTHS}-month distribution. "
            "Missing components are excluded and weights re-normalized."
        )

        if discontinued_notes:
            for note in discontinued_notes:
                st.warning(f"⚠️ {note}")

    with st.spinner("Estimating historical per-theme liquidity sensitivity..."):
        betas_df = compute_theme_betas(fred_key)

    with st.expander("📈 Per-Theme Liquidity Beta (historical sensitivity to the regime)"):
        st.dataframe(
            betas_df.sort_values("Relative Beta", ascending=False),
            use_container_width=True,
            hide_index=True,
        )
        st.caption(
            "Beta = slope of each theme's monthly return on the composite regime z-score "
            f"over the trailing {THEME_RETURN_LOOKBACK}. Themes with fewer than "
            f"{BETA_MIN_MONTHS} months get Relative Beta = 1.0 (neutral fallback). "
            "**Backward-looking only.**"
        )

    return composite_z, regime_table, betas_df


composite_z, regime_table, betas_df = render_macro_panel()


# =============================================================================
# DCA DECISION ENGINE
# =============================================================================

st.divider()
st.subheader("💰 Monthly DCA Decision Engine")
st.caption(
    "Converts regime + beta signals into an actual monthly allocation. "
    "Every weight/floor/cap is a configurable assumption, not advice."
)

dca_plan = compute_employee_monthly_dca(
    monthly_saving=monthly_saving,
    composite_z=composite_z,
    betas_df=betas_df,
    base_weights=THEME_BASE_WEIGHTS,
    current_portfolio_weights=current_portfolio_weights,
    emergency_fund_months=emergency_fund_months,
    job_risk=job_risk,
    max_theme_weight=DCA_DEFAULTS["max_theme_weight"],
    max_ai_cluster_weight=DCA_DEFAULTS["max_ai_cluster_weight"],
)

regime_info = dca_plan["regime"]

st.info(f"{regime_info['regime']} — {regime_info['description']}")

for note in dca_plan["drift_notes"]:
    if note.startswith("⚠️"):
        st.warning(note)
    else:
        st.caption(note)

dca_rows = []

for theme in dca_plan["allocation_weights"]:
    if theme == "Bitcoin & Gold":
        continue

    dca_rows.append(
        {
            "Theme": theme,
            "Target Weight %": round(
                dca_plan["allocation_weights"][theme] * 100,
                2,
            ),
            "Monthly DCA Amount": dca_plan["dca_amounts"][theme],
        }
    )

if "Bitcoin & Gold" in dca_plan["allocation_weights"]:
    bg_weight = dca_plan["allocation_weights"]["Bitcoin & Gold"]

    dca_rows.append(
        {
            "Theme": "  └ Gold (of Bitcoin & Gold)",
            "Target Weight %": round(
                bg_weight * 100 * HARD_MONEY_SPLIT["Gold"],
                2,
            ),
            "Monthly DCA Amount": dca_plan["hard_money_split_amounts"]["Gold"],
        }
    )

    dca_rows.append(
        {
            "Theme": "  └ Bitcoin (of Bitcoin & Gold)",
            "Target Weight %": round(
                bg_weight * 100 * HARD_MONEY_SPLIT["Bitcoin"],
                2,
            ),
            "Monthly DCA Amount": dca_plan["hard_money_split_amounts"]["Bitcoin"],
        }
    )

dca_df = pd.DataFrame(dca_rows).sort_values(
    "Monthly DCA Amount",
    ascending=False,
)

st.dataframe(dca_df, use_container_width=True, hide_index=True)

st.caption(
    f"Total: ${sum(dca_plan['dca_amounts'].values()):,.2f} "
    f"of ${monthly_saving:,.2f} requested."
)


# Export bridge
composite_z_export = (
    None
    if composite_z is None or pd.isna(composite_z)
    else round(float(composite_z), 4)
)

v41_export = {
    "as_of": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "composite_z": composite_z_export,
    "regime": regime_info["regime"],
    "regime_description": regime_info["description"],
    "suggested_macro_multiplier": round(regime_info["risk_dca_multiplier"], 4),
    "suggested_macro_mode_for_valuation": map_regime_to_v41_macro_mode(
        regime_info["regime"]
    ),
    "note": (
        "suggested_macro_multiplier maps directly onto v4.1 Home.py's 'Macro regime "
        "multiplier' slider. suggested_macro_mode_for_valuation maps onto the 'Macro "
        "liquidity regime' selectbox. Both are SUGGESTIONS — cross-check against "
        "v4.1's own Macro Engine."
    ),
}

st.download_button(
    "⬇️ Export this month's regime for Sovereign Conviction Engine (JSON)",
    data=json.dumps(v41_export, indent=2),
    file_name=f"liquidity_regime_{datetime.now(timezone.utc).strftime('%Y-%m')}.json",
    mime="application/json",
)


# =============================================================================
# MONTHLY SECTOR LIQUIDITY FLOW
# =============================================================================

st.divider()
st.subheader("🗓️ Monthly Sector Liquidity Flow")
st.caption(
    "DCA-cadence version: SAME RVOL × Price-Change formula, but from the last COMPLETE "
    "calendar month's bar instead of today's noise."
)

with st.spinner("Computing last complete month's sector flow..."):
    monthly_flow_df, flow_as_of = compute_monthly_theme_liquidity_flow()

if not monthly_flow_df.empty:
    as_of_label = (
        flow_as_of.strftime("%B %Y")
        if flow_as_of is not None
        else "unknown month"
    )

    st.caption(f"Reflects the complete month of {as_of_label}.")

    flow_chart_df = monthly_flow_df[
        ~monthly_flow_df["Theme"].isin(SPECIAL_THEMES)
    ]

    if not flow_chart_df.empty:
        fig_flow = px.bar(
            flow_chart_df.sort_values("Monthly Liquidity Score", ascending=False),
            x="Theme",
            y="Monthly Liquidity Score",
            color="Monthly Change %",
            hover_data=["Monthly RVOL", "Constituents With Data"],
            color_continuous_scale="RdYlGn",
            title=f"Sector Liquidity Flow — {as_of_label}",
        )

        st.plotly_chart(fig_flow, use_container_width=True)

    special_flow = monthly_flow_df[
        monthly_flow_df["Theme"].isin(SPECIAL_THEMES)
    ]

    if not special_flow.empty:
        st.caption("Bitcoin & Gold monthly flow (shown separately):")
        st.dataframe(
            special_flow,
            use_container_width=True,
            hide_index=True,
        )

    with st.expander("Full monthly flow table (all themes)"):
        st.dataframe(
            monthly_flow_df.sort_values("Monthly Liquidity Score", ascending=False),
            use_container_width=True,
            hide_index=True,
        )

else:
    st.info("Monthly flow data unavailable this cycle.")

st.divider()


# =============================================================================
# MAIN SCANNER — deferred to tab so initial load is fast
# =============================================================================

tab_search_note, tab_scanner = st.tabs(
    ["ℹ️ About Scanner", "📊 Full Ticker Scanner"]
)

with tab_search_note:
    st.info(
        "The full ticker scanner loads on the adjacent tab to keep initial page load fast. "
        "Use the Adhoc Ticker Search above for quick lookups without waiting for the "
        "full ticker batch to load."
    )

with tab_scanner:
    with st.spinner("Processing data pipelines..."):
        df_metrics, spy_performance, failed = fetch_liquidity_metrics(ALL_TICKERS)

    st.caption(
        f"Ticker data as of "
        f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} · cached 5 min"
    )

    if failed:
        with st.expander(
            f"⚠️ {len(failed)} ticker(s) failed / excluded — click to see why"
        ):
            st.dataframe(
                pd.DataFrame(failed, columns=["Ticker", "Reason"]),
                use_container_width=True,
            )

    def assign_theme(ticker):
        for theme, tickers in TICKER_MAP.items():
            if ticker in tickers:
                return theme
        return "Other"

    if not df_metrics.empty:
        df_metrics["Thematic Destination"] = df_metrics["Ticker"].apply(assign_theme)

        df_special = df_metrics[
            df_metrics["Thematic Destination"].isin(SPECIAL_THEMES)
        ]

        df_main = df_metrics[
            ~df_metrics["Thematic Destination"].isin(SPECIAL_THEMES)
        ]

        # KPIs
        kpi1, kpi2, kpi3 = st.columns(3)

        kpi1.metric(
            "SPY Market Benchmark Return",
            f"{spy_performance:.2f}%",
        )

        scored = df_main.dropna(subset=["Liquidity Score"])

        if not scored.empty:
            top_mover = scored.sort_values(
                by="Liquidity Score",
                ascending=False,
            ).iloc[0]

            kpi2.metric(
                "Top Liquidity Inflow Target",
                f"{top_mover['Ticker']}",
                f"{top_mover['Change %']}% Change",
            )
        else:
            kpi2.metric("Top Liquidity Inflow Target", "N/A")

        rvol_valid = df_main.dropna(subset=["RVOL"])

        if not rvol_valid.empty:
            def _confidence_weighted_mean_rvol(group):
                weights = group["Volume Confidence"].fillna(0)
                return (
                    np.average(group["RVOL"], weights=weights)
                    if weights.sum() > 0
                    else group["RVOL"].mean()
                )

            rvol_by_theme = {
                theme: _confidence_weighted_mean_rvol(group)
                for theme, group in rvol_valid.groupby("Thematic Destination")
            }

            high_rvol_sector = max(rvol_by_theme, key=rvol_by_theme.get)

            kpi3.metric(
                "Highest Institutional Activity Cluster",
                high_rvol_sector,
            )
        else:
            kpi3.metric("Highest Institutional Activity Cluster", "N/A")

        # Bitcoin & Gold section
        st.subheader("🟡 Bitcoin & Gold — Alternative Liquidity Hedges")
        st.caption(
            "Shown separately: BTC-USD trades 24/7, GLD is an ETF. "
            "RVOL/Liquidity Score are self-relative, not comparable to equity RVOL."
        )

        if not df_special.empty:
            bcols = st.columns(len(df_special))

            for col, (_, row) in zip(bcols, df_special.iterrows()):
                with col:
                    st.metric(
                        label=f"{row['Ticker']}",
                        value=f"${row['Price']:,.2f}",
                        delta=f"{row['Change %']}%",
                    )

                    st.caption(
                        f"RVOL: {row['RVOL'] if pd.notna(row['RVOL']) else 'N/A'}  |  "
                        f"Liquidity Score: "
                        f"{row['Liquidity Score'] if pd.notna(row['Liquidity Score']) else 'N/A'}"
                    )

            btc_gold_beta = (
                betas_df[betas_df["Theme"].isin(SPECIAL_THEMES)]
                if not betas_df.empty
                else pd.DataFrame()
            )

            if not btc_gold_beta.empty:
                st.dataframe(
                    btc_gold_beta,
                    use_container_width=True,
                    hide_index=True,
                )

        else:
            st.info("BTC-USD / GLD data unavailable this cycle.")

        st.divider()

        # Pillar chart
        st.subheader("📊 Capital Migration Across Your Framework Pillars")

        theme_summary = df_main.groupby("Thematic Destination").agg(
            {
                "Change %": "mean",
                "RVOL": "mean",
                "Liquidity Score": "mean",
            }
        ).reset_index()

        if not betas_df.empty:
            beta_lookup = betas_df.set_index("Theme")["Relative Beta"].to_dict()
        else:
            beta_lookup = {}

        def _row_multiplier(theme):
            rel_beta = beta_lookup.get(theme, 1.0)
            return theme_regime_multiplier(composite_z, rel_beta)

        if not theme_summary.empty:
            theme_summary["Regime Multiplier"] = theme_summary[
                "Thematic Destination"
            ].apply(_row_multiplier)

            theme_summary["Regime-Adjusted Score"] = (
                theme_summary["Liquidity Score"]
                * theme_summary["Regime Multiplier"]
            ).round(2)

            theme_summary["Regime Multiplier"] = theme_summary[
                "Regime Multiplier"
            ].round(2)

            fig = px.bar(
                theme_summary,
                x="Thematic Destination",
                y="Regime-Adjusted Score",
                color="Change %",
                hover_data=["RVOL", "Liquidity Score", "Regime Multiplier"],
                color_continuous_scale="RdYlGn",
                title="Pillar Score, Regime-Adjusted by Theme-Specific Liquidity Beta",
            )

            st.plotly_chart(fig, use_container_width=True)

        else:
            st.info("No main scanner themes returned valid data this cycle.")

        # Scanner table
        st.subheader("🔍 Individual Ticker Liquidity Ledger")
        st.caption(
            f"**Volume Confidence** (0-1) ramps from 0 at zero volume up to 1.0 once trailing "
            f"avg daily volume reaches {MIN_RELIABLE_VOLUME:,} shares."
        )

        selected_theme = st.selectbox(
            "Filter View by Thematic Destination Pillar:",
            ["All Destinations"] + list(TICKER_MAP.keys()),
        )

        display_df = df_metrics.copy()

        if selected_theme != "All Destinations":
            display_df = display_df[
                display_df["Thematic Destination"] == selected_theme
            ]

        display_df = display_df.sort_values(
            by="Liquidity Score",
            ascending=False,
            na_position="last",
        )

        if not display_df.empty:
            try:
                st.dataframe(
                    display_df.style
                    .background_gradient(
                        subset=["Change %", "Liquidity Score"],
                        cmap="RdYlGn",
                    )
                    .background_gradient(
                        subset=["Volume Confidence"],
                        cmap="RdYlGn",
                        vmin=0,
                        vmax=1,
                    ),
                    use_container_width=True,
                )
            except Exception:
                logger.warning(
                    "Styling unavailable — rendering unstyled dataframe"
                )
                st.dataframe(display_df, use_container_width=True)
        else:
            st.info("No tickers in this pillar returned valid data this cycle.")

    else:
        st.error(
            "Data pipeline returned no results. Yahoo Finance may be rate-limiting "
            "requests from this IP. Check the failed-tickers panel or your network."
        )
