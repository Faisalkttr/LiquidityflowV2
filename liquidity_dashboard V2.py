"""
⚡ STRUCTURAL LIQUIDITY & SECTOR FLOW ENGINE — v3.1 (rectified build)
Source of truth: Ticker universe.xlsx / Sheet1

9 sections · 23 themes · 159 tickers · targets sum to 100%
    INFRA 13 | ENERGY & COMMODITY 17 | AI/SEMIS 9 | EM 7 | HEALTH 5
    BTC 24 | GOLD 10 | CASH 10 | ROBOTICS 5

Edit the SECTIONS block only. Every weight, map and cluster is derived from it.
"""

import time
import json
import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests
import streamlit as st
import yfinance as yf
import plotly.express as px
import plotly.graph_objects as go

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("liquidity_dashboard")


# =============================================================================
# 1. PORTFOLIO CONFIG — SOURCE OF TRUTH
# =============================================================================
# section : pillar name
# target  : pillar % of total portfolio
# kind    : "equity" | "hard_money" | "cash"
# layers  : [{theme, weight, tickers, note}]
#           tickers as list -> equal weight; as dict -> explicit weights
#
# Yahoo normalisation vs. raw sheet:
#   ABBN->ABBN.SW | ADPORTS->ADPORTS.AD | GRID(Tantalus)->GRID.TO
#   ABB India->ABB.NS | Siemens India->SIEMENS.NS | PI Industries->PIIND.NS
#   ARAMCO->2222.SR | ADCONGAS->ADNOCGAS.AB | ACWA POWER->2082.SR | STC->7010.SR
#   Vale->VALE | FANUC->6954.T | Lasertec->6920.T | IFX-GY->IFX.DE | DSY-FP->DSY.PA
#   CHL->0941.HK | CEO->0883.HK (delisted ADRs)
# Dropped vs. old script (absent from new sheet): RYN, CNR.TO, AI.PA, LNN, AEM,
#   IMO, DINO, DTM, NTOIY, ADM, CTVA, AMKR, FANUY, LSCC, JBHT, HUBG, 5801.T
# =============================================================================

SECTIONS = [
    {
        "section": "INFRA",
        "target": 0.13,
        "kind": "equity",
        "layers": [
            {
                "theme": "INFRA L1: Hard Assets & Global Freight",
                "weight": 0.35,
                "tickers": ["TPL", "ADPORTS.AD", "ICTEY", "CNI", "CP", "UNP",
                            "MATX", "DSV.CO"],
                "note": "Perpetual tolls on physical commerce: Class I rails, port "
                        "monopolies, Jones Act maritime, freight forwarding.",
            },
            {
                "theme": "INFRA L2: Electrification, Grid & AI-Power Build",
                "weight": 0.40,
                "tickers": ["ABBN.SW", "SU.PA", "ETN", "GEV", "CEG", "PWR",
                            "PRY.MI", "FUWAY", "VRT", "AGX", "LIN", "NVT", "PH",
                            "BE", "ADUR", "ZBRA", "TER", "HUBB", "ERII",
                            "GRID.TO", "POWL"],
                "note": "Full electrification stack: grid OEMs, generation kit, clean "
                        "baseload, EPC, HV/optical cabling, DC power & cooling.",
            },
            {
                "theme": "INFRA L3: Water & Environmental",
                "weight": 0.10,
                "tickers": ["XYL", "ECL", "WM", "RSG", "CWCO", "BMI"],
                "note": "Water scarcity & waste oligopolies.",
            },
            {
                "theme": "INFRA L4: Cyber, Networking & Edge",
                "weight": 0.15,
                "tickers": ["ANET", "CRWD", "FTNT", "PANW", "OKTA", "ADTN",
                            "CALX", "HLIT", "ZS", "CHKP", "ALAB", "CRDO", "P"],
                "note": "Zero-trust perimeter + AI-factory networking & broadband access.",
            },
        ],
    },
    {
        "section": "ENERGY & COMMODITY",
        "target": 0.17,
        "kind": "equity",
        "layers": [
            {
                "theme": "ENERGY L1: Monetary Royalties",
                "weight": 0.30,
                "tickers": ["FNV", "WPM", "BSM", "DMLP"],
                "note": "Asset-light gold/silver royalty engines; lowest-cost duration "
                        "play on monetary debasement.",
            },
            {
                "theme": "ENERGY L2: Baseload & Nuclear Fuel",
                "weight": 0.40,
                "tickers": ["CCJ", "UUUU", "CNQ", "XOM", "SU", "EQT", "CVX"],
                "note": "Uranium pure-plays, oil sands, one light supermajor, gas.",
            },
            {
                "theme": "ENERGY L3: Industrial & Critical Materials",
                "weight": 0.30,
                "tickers": ["FCX", "SCCO", "BHP", "NEM", "STLD", "CAT", "3750.HK",
                            "HBM", "AA", "ALB", "ALM", "LYSCF", "NUE", "COP"],
                "note": "Copper, bulk, gold, mill-tech steel, machinery, batteries, "
                        "aluminium, tungsten, rare earths.",
            },
        ],
    },
    {
        "section": "AI/SEMIS",
        "target": 0.09,
        "kind": "equity",
        "layers": [
            {
                "theme": "AI/SEMIS L1: Physical Monopolies, Foundry & Materials",
                "weight": 0.45,
                "tickers": ["TSM", "ASML", "SHECY", "ENTG", "GFS", "6920.T",
                            "AXTI", "ALMU"],
                "note": "Advanced foundry, EUV litho, wafers, filtration, photonics "
                        "substrate satellites.",
            },
            {
                "theme": "AI/SEMIS L2: Architecture, Edge AI & Memory",
                "weight": 0.30,
                "tickers": ["AVGO", "CDNS", "SNPS", "8035.T", "QCOM", "MRAM",
                            "AMBA", "PENG"],
                "note": "Custom ASICs, EDA duopoly, edge silicon, memory/IP.",
            },
            {
                "theme": "AI/SEMIS L3: Velocity Applications",
                "weight": 0.15,
                "tickers": ["NOW", "STX"],
                "note": "Enterprise AI workflow + high-capacity mass storage.",
            },
            {
                "theme": "AI/SEMIS L4: Vertical Software & Data Monopolies",
                "weight": 0.10,
                "tickers": ["VRSN", "MANH", "WTC.AX", "DSGX", "FDS", "KXS.TO",
                            "TRMB", "IKTSY"],
                "note": "Toll-booth data monopolies: registry, supply chain, logistics, "
                        "financial data, certification, geospatial.",
            },
        ],
    },
    {
        "section": "EM",
        "target": 0.07,
        "kind": "equity",
        "layers": [
            {
                "theme": "EM L1: India — Grid, Manufacturing, Consumption",
                "weight": 0.50,
                "tickers": ["POWERINDIA.NS", "CGPOWER.NS", "DIXON.NS", "KAYNES.NS",
                            "HFCL.NS", "CONCOR.NS", "SUNPHARMA.NS", "HCLTECH.NS",
                            "ABB.NS", "SIEMENS.NS", "PIIND.NS", "STLTECH.NS",
                            "PRECWIRE.NS", "MTARTECH.NS", "HINDCOPPER.NS",
                            "DIACABS.NS"],
                "note": "India capex / EMS super-cycle.",
            },
            {
                "theme": "EM L2: GCC",
                "weight": 0.20,
                "tickers": ["2222.SR", "ADNOCGAS.AB", "2082.SR", "7010.SR"],
                "note": "Petrodollar recycling into energy, gas, desal, digital infra.",
            },
            {
                "theme": "EM L3: Other EM / China / LatAm",
                "weight": 0.30,
                "tickers": ["VALE", "TLK", "BABAF", "0941.HK", "CSUAY", "0883.HK",
                            "YPF", "INDO", "ISDE.L", "HIJP.L", "KAP.IL"],
                "note": "Resource-rich EM + China value + LatAm energy.",
            },
        ],
    },
    {
        "section": "HEALTH OVERLAY",
        "target": 0.05,
        "kind": "equity",
        "layers": [
            {
                "theme": "HEALTH: Biotech & Longevity",
                "weight": 1.00,
                "tickers": {"NVO": 0.30, "AZN": 0.20, "ISRG": 0.20,
                            "TMO": 0.15, "RHHBY": 0.15},
                "note": "GLP-1 metabolic monopoly, oncology/rare disease, surgical "
                        "robotics, life-science tools. Explicit 30/20/20/15/15.",
            },
        ],
    },
    {
        "section": "BTC",
        "target": 0.24,
        "kind": "hard_money",
        "layers": [
            {
                "theme": "BTC — Core (Cold Wallet)",
                "weight": 0.90,
                "tickers": ["BTC-USD"],
                "note": "Self-custody BTC is the asset. BTC-USD is a PRICE PROXY only.",
            },
            {
                "theme": "BTC — Satellites (MSTR / RIOT / IREN)",
                "weight": 0.10,
                "tickers": ["MSTR", "RIOT", "IREN"],
                "note": "Capped high-volatility satellites — trim into NAV-premium "
                        "strength.",
            },
        ],
    },
    {
        "section": "GOLD",
        "target": 0.10,
        "kind": "hard_money",
        "layers": [
            {
                "theme": "GOLD — Physical",
                "weight": 1.00,
                "tickers": ["GLD"],
                "note": "Monetary hedge, no counterparty. GLD is a price proxy for "
                        "physical bullion, not the holding itself.",
            },
        ],
    },
    {
        "section": "CASH",
        "target": 0.10,
        "kind": "cash",
        "layers": [
            {
                "theme": "CASH — Dry Powder",
                "weight": 1.00,
                "tickers": [],
                "note": "Tactical parking. Drawdowns only.",
            },
        ],
    },
    {
        "section": "ROBOTICS",
        "target": 0.05,
        "kind": "equity",
        "layers": [
            {
                "theme": "ROBOTICS L1: Motion, Actuation & Factory Logistics",
                "weight": 0.35,
                "tickers": ["6954.T", "6268.T", "6594.T", "6273.T", "6383.T"],
                "note": "FANUC, Nabtesco reducers, Nidec servos, SMC pneumatics, "
                        "Daifuku intralogistics.",
            },
            {
                "theme": "ROBOTICS L2: Sense, Control & Digital Twin",
                "weight": 0.20,
                "tickers": ["OMRNY", "CGNX", "AME", "DSY.PA"],
                "note": "Omron, Cognex vision, AMETEK instrumentation, Dassault twin.",
            },
            {
                "theme": "ROBOTICS L3: Edge & Power Silicon",
                "weight": 0.30,
                "tickers": ["IFX.DE", "NXPI", "MCHP", "TXN", "RNECY", "ARM", "ASX"],
                "note": "Infineon, NXP, Microchip, TI, Renesas, ARM, ASE packaging.",
            },
            {
                "theme": "ROBOTICS L4: EMS & Integration",
                "weight": 0.15,
                "tickers": ["FLEX", "JBL", "TEL"],
                "note": "Flex, Jabil, TE Connectivity. AI leaving the chatbox and "
                        "entering the factory.",
            },
        ],
    },
]

TICKER_NAMES = {
    "TPL": "Texas Pacific Land", "ADPORTS.AD": "Abu Dhabi Ports",
    "ICTEY": "Intl Container Terminal (ICTSI)", "CNI": "Canadian National Rail",
    "CP": "Canadian Pacific Kansas City", "UNP": "Union Pacific",
    "MATX": "Matson (Jones Act)", "DSV.CO": "DSV A/S",
    "ABBN.SW": "ABB Ltd", "SU.PA": "Schneider Electric", "ETN": "Eaton",
    "GEV": "GE Vernova", "CEG": "Constellation Energy", "PWR": "Quanta Services",
    "PRY.MI": "Prysmian", "FUWAY": "Fujikura", "VRT": "Vertiv",
    "AGX": "Argan Inc", "LIN": "Linde", "NVT": "nVent Electric",
    "PH": "Parker Hannifin", "BE": "Bloom Energy", "ADUR": "Aduro Clean Tech",
    "ZBRA": "Zebra Technologies", "TER": "Teradyne", "HUBB": "Hubbell",
    "ERII": "Energy Recovery", "GRID.TO": "Tantalus Systems", "POWL": "Powell Inds",
    "XYL": "Xylem", "ECL": "Ecolab", "WM": "Waste Management",
    "RSG": "Republic Services", "CWCO": "Consolidated Water", "BMI": "Badger Meter",
    "ANET": "Arista Networks", "CRWD": "CrowdStrike", "FTNT": "Fortinet",
    "PANW": "Palo Alto Networks", "OKTA": "Okta", "ADTN": "Adtran",
    "CALX": "Calix", "HLIT": "Harmonic", "ZS": "Zscaler", "CHKP": "Check Point",
    "ALAB": "Astera Labs", "CRDO": "Credo Technology", "P": "Everpure (VERIFY)",
    "FNV": "Franco-Nevada", "WPM": "Wheaton Precious Metals",
    "BSM": "Black Stone Minerals", "DMLP": "Dorchester Minerals",
    "CCJ": "Cameco", "UUUU": "Energy Fuels", "CNQ": "Canadian Natural",
    "XOM": "ExxonMobil", "SU": "Suncor", "EQT": "EQT Corp", "CVX": "Chevron",
    "FCX": "Freeport-McMoRan", "SCCO": "Southern Copper", "BHP": "BHP Group",
    "NEM": "Newmont", "STLD": "Steel Dynamics", "CAT": "Caterpillar",
    "3750.HK": "CATL (HK)", "HBM": "Hudbay Minerals", "AA": "Alcoa",
    "ALB": "Albemarle", "ALM": "Almonty (tungsten)", "LYSCF": "Lynas Rare Earths",
    "NUE": "Nucor", "COP": "ConocoPhillips",
    "TSM": "TSMC", "ASML": "ASML Holding", "SHECY": "Shin-Etsu Chemical",
    "ENTG": "Entegris", "GFS": "GlobalFoundries", "6920.T": "Lasertec",
    "AXTI": "AXT Inc", "ALMU": "Aeluma",
    "AVGO": "Broadcom", "CDNS": "Cadence", "SNPS": "Synopsys",
    "8035.T": "Tokyo Electron", "QCOM": "Qualcomm", "MRAM": "Everspin",
    "AMBA": "Ambarella", "PENG": "Penguin Solutions",
    "NOW": "ServiceNow", "STX": "Seagate",
    "VRSN": "VeriSign", "MANH": "Manhattan Associates", "WTC.AX": "WiseTech",
    "DSGX": "Descartes Systems", "FDS": "FactSet", "KXS.TO": "Kinaxis",
    "TRMB": "Trimble", "IKTSY": "Intertek",
    "POWERINDIA.NS": "Hitachi Energy India", "CGPOWER.NS": "CG Power",
    "DIXON.NS": "Dixon Technologies", "KAYNES.NS": "Kaynes Technology",
    "HFCL.NS": "HFCL", "CONCOR.NS": "Container Corp of India",
    "SUNPHARMA.NS": "Sun Pharma", "HCLTECH.NS": "HCLTech", "ABB.NS": "ABB India",
    "SIEMENS.NS": "Siemens India", "PIIND.NS": "PI Industries",
    "STLTECH.NS": "Sterlite Technologies", "PRECWIRE.NS": "Precision Wires",
    "MTARTECH.NS": "MTAR Technologies", "HINDCOPPER.NS": "Hindustan Copper",
    "DIACABS.NS": "Diamond Power Infra",
    "2222.SR": "Saudi Aramco", "ADNOCGAS.AB": "ADNOC Gas",
    "2082.SR": "ACWA Power", "7010.SR": "Saudi Telecom (STC)",
    "VALE": "Vale", "TLK": "Telkom Indonesia", "BABAF": "Alibaba (OTC)",
    "0941.HK": "China Mobile", "CSUAY": "China Shenhua Energy",
    "0883.HK": "CNOOC", "YPF": "YPF", "INDO": "Indonesia Energy",
    "ISDE.L": "iShares EM Islamic ETF", "HIJP.L": "HIJP (London)",
    "KAP.IL": "KAP (VERIFY VENUE)",
    "NVO": "Novo Nordisk", "AZN": "AstraZeneca", "ISRG": "Intuitive Surgical",
    "TMO": "Thermo Fisher", "RHHBY": "Roche",
    "BTC-USD": "Bitcoin (cold-wallet proxy)", "MSTR": "Strategy / MicroStrategy",
    "RIOT": "Riot Platforms", "IREN": "IREN Ltd", "GLD": "Gold (physical proxy)",
    "6954.T": "FANUC", "6268.T": "Nabtesco", "6594.T": "Nidec",
    "6273.T": "SMC Corp", "6383.T": "Daifuku",
    "OMRNY": "Omron", "CGNX": "Cognex", "AME": "AMETEK",
    "DSY.PA": "Dassault Systemes",
    "IFX.DE": "Infineon", "NXPI": "NXP Semis", "MCHP": "Microchip",
    "TXN": "Texas Instruments", "RNECY": "Renesas", "ARM": "ARM Holdings",
    "ASX": "ASE Technology", "FLEX": "Flex Ltd", "JBL": "Jabil",
    "TEL": "TE Connectivity",
}

# Same economic exposure, alternate venue. Tried IN ORDER when primary fails.
# Never maps between DIFFERENT companies.
TICKER_FALLBACKS = {
    "ICTEY": ["ICTEF", "ICT.PS"],
    "ADPORTS.AD": ["ADPORTS.AE"],
    "FUWAY": ["5803.T", "FUJHY"],
    "ABBN.SW": ["ABBNY", "ABLZF"],
    "SHECY": ["4063.T"],
    "IKTSY": ["ITRK.L"],
    "LYSCF": ["LYSDY", "LYC.AX"],
    "ALM": ["ALM.TO", "ALMTF"],
    "HBM": ["HBM.TO"],
    "3750.HK": ["300750.SZ"],
    "BABAF": ["BABA", "9988.HK"],
    "CSUAY": ["1088.HK"],
    "ADNOCGAS.AB": ["ADNOCGAS.AD"],
    "KAP.IL": ["KAP.L", "KSPI"],
    "6954.T": ["FANUY", "FANUF"],
    "OMRNY": ["6645.T"],
    "RNECY": ["6723.T"],
    "IFX.DE": ["IFNNY"],
    "DSY.PA": ["DASTY"],
    "GRID.TO": ["GRID.V"],
    "CHL": ["0941.HK"],
    "CEO": ["0883.HK"],
    "P": [],
}

CONFIG_NOTES = [
    "**`P` (Everpure)** — no verified live listing matches this thesis. It will sit "
    "in the failed-ticker panel until you confirm the symbol/venue.",
    "**`KAP.IL`** — `.IL` is not a Yahoo suffix. Fallbacks try `KAP.L` then `KSPI`.",
    "**`MRAM`** is Everspin, but your thesis text says *Rambus* (`RMBS`). Kept the "
    "ticker as written.",
    "**`LYSCF`** is Lynas Rare Earths, but your thesis text says *Lycopodium* "
    "(`LYL.AX`). Kept the ticker as written.",
    "**`CHL` / `CEO`** are delisted ADRs — substituted with `0941.HK` / `0883.HK`.",
    "**`TEL`** in Robotics L4 = **TE Connectivity** (matches the connectivity/"
    "instrumentation thesis), not Tokyo Electron (`8035.T`, already in AI/SEMIS L2).",
    "**`GRID (Tantalus System)`** = `GRID.TO` (Tantalus Systems, TSX), not the "
    "First Trust smart-grid ETF.",
    "**BTC Core / GOLD** are self-custody sleeves; `BTC-USD` and `GLD` are monitoring "
    "proxies whose volume stats are not equity-comparable.",
]


# =============================================================================
# 2. DERIVED STRUCTURES — do not hand-edit
# =============================================================================

def _normalise_holdings(tickers):
    """list -> equal weight; dict -> explicit weights. Always sums to 1."""
    if isinstance(tickers, dict):
        w = {k: float(v) for k, v in tickers.items()}
    else:
        w = {t: 1.0 for t in tickers}
    total = sum(w.values())
    if total <= 0:
        n = max(len(w), 1)
        return {k: 1.0 / n for k in w}
    return {k: v / total for k, v in w.items()}


TICKER_MAP = {}
THEME_BASE_WEIGHTS = {}
HOLDING_WEIGHTS = {}
THEME_SECTION = {}
THEME_KIND = {}
THEME_NOTE = {}
SECTION_TARGETS = {}

for _sec in SECTIONS:
    SECTION_TARGETS[_sec["section"]] = _sec["target"]
    for _layer in _sec["layers"]:
        _theme = _layer["theme"]
        _holdings = _normalise_holdings(_layer["tickers"])
        TICKER_MAP[_theme] = list(_holdings.keys())
        HOLDING_WEIGHTS[_theme] = _holdings
        THEME_BASE_WEIGHTS[_theme] = _sec["target"] * _layer["weight"]
        THEME_SECTION[_theme] = _sec["section"]
        THEME_KIND[_theme] = _sec["kind"]
        THEME_NOTE[_theme] = _layer.get("note", "")

ALL_THEMES = list(TICKER_MAP.keys())
EQUITY_THEMES = [t for t in ALL_THEMES if THEME_KIND[t] == "equity"]
HARD_MONEY_THEMES = [t for t in ALL_THEMES if THEME_KIND[t] == "hard_money"]
CASH_THEMES = [t for t in ALL_THEMES if THEME_KIND[t] == "cash"]
CASH_THEME = CASH_THEMES[0]

HARD_MONEY_BASE = sum(THEME_BASE_WEIGHTS[t] for t in HARD_MONEY_THEMES)
HARD_MONEY_SPLIT = {
    t: THEME_BASE_WEIGHTS[t] / HARD_MONEY_BASE for t in HARD_MONEY_THEMES
}

SPECIAL_THEMES = HARD_MONEY_THEMES[:]
CAP_EXEMPT_THEMES = ["BTC — Core (Cold Wallet)", "GOLD — Physical"] + CASH_THEMES

AI_CLUSTER_OPTIONS = {
    "AI/SEMIS only (narrow)": [
        t for t in ALL_THEMES if THEME_SECTION[t] == "AI/SEMIS"
    ],
    "AI/SEMIS + Robotics (default)": [
        t for t in ALL_THEMES if THEME_SECTION[t] in ("AI/SEMIS", "ROBOTICS")
    ],
    "Broad AI complex (+ INFRA L2/L4)": [
        t for t in ALL_THEMES
        if THEME_SECTION[t] in ("AI/SEMIS", "ROBOTICS")
        or t.startswith("INFRA L2") or t.startswith("INFRA L4")
    ],
}

ALL_TICKERS = list(dict.fromkeys(
    t for sublist in TICKER_MAP.values() for t in sublist
))

DCA_DEFAULTS = {
    "max_theme_weight": 0.20,
    "max_ai_cluster_weight": 0.30,
    "hard_money_floor": 0.15,
    "regime_sensitivity": 0.15,
}

MIN_RELIABLE_VOLUME = 10_000
DOWNLOAD_CHUNK_SIZE = 40
DOWNLOAD_PAUSE_SEC = 0.6

MARKET_SESSION_LABELS = {
    "PRE": "Pre-Market",
    "PREPRE": "Pre-Market",
    "REGULAR": "Regular Hours",
    "POST": "After Hours",
    "POSTPOST": "After Hours",
    "CLOSED": "Closed",
}


def validate_config():
    """Returns (issues, summary_df). Surfaces drift between sheet and code."""
    issues = []

    total = sum(THEME_BASE_WEIGHTS.values())
    if abs(total - 1.0) > 1e-6:
        issues.append(f"Theme base weights sum to {total:.4%}, not 100%.")

    for sec in SECTIONS:
        lw = sum(layer["weight"] for layer in sec["layers"])
        if abs(lw - 1.0) > 1e-6:
            issues.append(
                f"{sec['section']}: layer weights sum to {lw:.2%}, not 100%."
            )

    seen = {}
    for theme, tickers in TICKER_MAP.items():
        for t in tickers:
            seen.setdefault(t, []).append(theme)
    for t, themes in seen.items():
        if len(themes) > 1:
            issues.append(f"Duplicate ticker '{t}' appears in: {themes}")

    for theme, w in HOLDING_WEIGHTS.items():
        if w and abs(sum(w.values()) - 1.0) > 1e-6:
            issues.append(f"{theme}: holding weights do not sum to 100%.")

    rows = []
    for s in SECTION_TARGETS:
        themes_in_sec = [t for t in ALL_THEMES if THEME_SECTION[t] == s]
        rows.append({
            "Section": s,
            "Target %": round(SECTION_TARGETS[s] * 100, 2),
            "Themes": len(themes_in_sec),
            "Tickers": sum(len(TICKER_MAP[t]) for t in themes_in_sec),
        })
    return issues, pd.DataFrame(rows)


def build_target_ledger():
    rows = []
    for theme in ALL_THEMES:
        holdings = HOLDING_WEIGHTS[theme]
        if holdings:
            for sym, w in holdings.items():
                rows.append({
                    "Section": THEME_SECTION[theme],
                    "Theme": theme,
                    "Ticker": sym,
                    "Name": TICKER_NAMES.get(sym, sym),
                    "Theme Target %": round(THEME_BASE_WEIGHTS[theme] * 100, 3),
                    "Weight in Theme %": round(w * 100, 2),
                    "Portfolio Target %": round(
                        THEME_BASE_WEIGHTS[theme] * w * 100, 3),
                })
        else:
            rows.append({
                "Section": THEME_SECTION[theme],
                "Theme": theme,
                "Ticker": "—",
                "Name": "No listed security",
                "Theme Target %": round(THEME_BASE_WEIGHTS[theme] * 100, 3),
                "Weight in Theme %": 100.0,
                "Portfolio Target %": round(THEME_BASE_WEIGHTS[theme] * 100, 3),
            })
    return pd.DataFrame(rows)


def theme_for_ticker(ticker):
    for theme, tickers in TICKER_MAP.items():
        if ticker in tickers:
            return theme
    return "Other"


# =============================================================================
# 3. MACRO LIQUIDITY REGIME ENGINE (FRED)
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
        "FRED series MYAGM2CNM189N (M2 for China) stopped publishing after Aug 2019 "
        "— discontinued, not lagged. Its weight is automatically redistributed to "
        "the remaining components."
    ),
}

GLOBAL_M2_SUBWEIGHTS = {"us_m2": 0.45, "ea_m3": 0.25, "cn_m2": 0.30}

REGIME_WEIGHTS = {
    "global_m2": 0.40,
    "fed_bs": 0.20,
    "ecb_bs": 0.10,
    "cn_m2_standalone": 0.10,
    "credit_spread": 0.10,
    "dollar_index": 0.10,
}

ZSCORE_WINDOW_MONTHS = 36


@st.cache_data(ttl=86400, show_spinner=False)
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
    return series.resample("ME").last().ffill().pct_change(12) * 100


def to_monthly_yoy_diff(series):
    if series.empty:
        return pd.Series(dtype=float)
    return series.resample("ME").last().ffill().diff(12)


def rolling_zscore_series(series, window=ZSCORE_WINDOW_MONTHS, min_periods=18):
    if series.empty:
        return pd.Series(dtype=float)
    m = series.rolling(window, min_periods=min_periods).mean()
    s = series.rolling(window, min_periods=min_periods).std()
    z = (series - m) / s.replace(0, np.nan)
    return z.replace([np.inf, -np.inf], np.nan)


def weighted_composite_row(row, weights):
    avail = {k: v for k, v in row.items() if k in weights and pd.notna(v)}
    if not avail:
        return np.nan
    wsum = sum(weights[k] for k in avail)
    if wsum <= 0:
        return np.nan
    return sum(v * weights[k] for k, v in avail.items()) / wsum


@st.cache_data(ttl=86400, show_spinner=False)
def compute_component_zscore_frame(api_key):
    raw, as_of = {}, {}
    for key, sid in FRED_SERIES.items():
        s = fetch_fred_series(sid, api_key)
        raw[key] = s
        as_of[key] = s.index.max() if not s.empty else None

    yoy = {}
    for k, v in raw.items():
        if k in ("credit_spread", "dollar_index"):
            yoy[k] = to_monthly_yoy_diff(v)
        else:
            yoy[k] = to_monthly_yoy(v)

    df_z = pd.DataFrame({k: rolling_zscore_series(v) for k, v in yoy.items()})
    if df_z.empty:
        return df_z, as_of

    # Higher spreads / stronger dollar = TIGHTER liquidity -> invert sign.
    for k in ("credit_spread", "dollar_index"):
        if k in df_z.columns:
            df_z[k] = -df_z[k]

    df_z["global_m2"] = df_z.apply(
        lambda r: weighted_composite_row(r, GLOBAL_M2_SUBWEIGHTS), axis=1
    )
    if "cn_m2" in df_z.columns:
        df_z["cn_m2_standalone"] = df_z["cn_m2"]
    else:
        df_z["cn_m2_standalone"] = np.nan
    df_z["composite_z"] = df_z.apply(
        lambda r: weighted_composite_row(r, REGIME_WEIGHTS), axis=1
    )
    return df_z, as_of


@st.cache_data(ttl=86400, show_spinner=False)
def compute_liquidity_regime(api_key):
    df_z, as_of = compute_component_zscore_frame(api_key)
    if df_z.empty:
        return np.nan, pd.DataFrame(), as_of, []

    latest = {}
    for k in FRED_SERIES:
        if k in df_z.columns:
            col = df_z[k].dropna()
            latest[k] = float(col.iloc[-1]) if not col.empty else np.nan
        else:
            latest[k] = np.nan

    component_now = {
        "global_m2": weighted_composite_row(
            pd.Series(latest), GLOBAL_M2_SUBWEIGHTS),
        "fed_bs": latest.get("fed_bs", np.nan),
        "ecb_bs": latest.get("ecb_bs", np.nan),
        "cn_m2_standalone": latest.get("cn_m2", np.nan),
        "credit_spread": latest.get("credit_spread", np.nan),
        "dollar_index": latest.get("dollar_index", np.nan),
    }
    composite = weighted_composite_row(pd.Series(component_now), REGIME_WEIGHTS)

    raw_lookup = {"global_m2": "us_m2", "cn_m2_standalone": "cn_m2"}

    def status_for(raw_key, value):
        if raw_key in DISCONTINUED_SERIES:
            return "Discontinued"
        if pd.isna(value):
            return "No data"
        return "OK"

    keys = list(REGIME_WEIGHTS.keys())
    table = pd.DataFrame({
        "Component": keys,
        "Z-Score": [
            round(component_now[k], 2) if pd.notna(component_now[k]) else None
            for k in keys
        ],
        "Weight": [REGIME_WEIGHTS[k] for k in keys],
        "Status": [status_for(raw_lookup.get(k, k), component_now[k]) for k in keys],
        "Latest Data As Of": [as_of.get(raw_lookup.get(k, k)) for k in keys],
    })
    notes = [
        DISCONTINUED_SERIES[raw_lookup[k]]
        for k in keys if raw_lookup.get(k) in DISCONTINUED_SERIES
    ]
    return (
        float(composite) if pd.notna(composite) else np.nan,
        table,
        as_of,
        notes,
    )


def classify_regime(z):
    if z is None or pd.isna(z):
        return "Unknown — insufficient data", "gray"
    if z > 0.5:
        return "Liquidity Expanding (Tailwind)", "green"
    if z < -0.5:
        return "Liquidity Contracting (Headwind)", "red"
    return "Neutral / Transitional", "orange"


# =============================================================================
# 4. SYMBOL RESOLUTION + CHUNKED PRICE HISTORY
# =============================================================================

_PRICE_FIELDS = {"Open", "High", "Low", "Close", "Adj Close", "Volume"}


def _chunked(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _normalise_columns(h, chunk):
    """Force a (ticker, field) MultiIndex regardless of chunk size / yf version."""
    if isinstance(h.columns, pd.MultiIndex):
        lvl0 = set(h.columns.get_level_values(0))
        if (lvl0 & _PRICE_FIELDS) and not (lvl0 & set(chunk)):
            h = h.swaplevel(axis=1)
        return h
    h = h.copy()
    h.columns = pd.MultiIndex.from_product([[chunk[0]], h.columns])
    return h


def _download(symbols, period, interval, auto_adjust):
    """Chunked yf.download — avoids Yahoo throttling on ~160 symbols."""
    if not symbols:
        return pd.DataFrame()
    frames = []
    for chunk in _chunked(list(symbols), DOWNLOAD_CHUNK_SIZE):
        for attempt in range(2):
            try:
                h = yf.download(
                    chunk,
                    period=period,
                    interval=interval,
                    group_by="ticker",
                    auto_adjust=auto_adjust,
                    threads=True,
                    progress=False,
                )
                if h is not None and not h.empty:
                    frames.append(_normalise_columns(h, chunk))
                break
            except Exception as e:
                logger.warning(f"download chunk failed (attempt {attempt + 1}): {e}")
                time.sleep(1.0 + attempt)
        time.sleep(DOWNLOAD_PAUSE_SEC)

    if not frames:
        return pd.DataFrame()
    try:
        out = pd.concat(frames, axis=1)
        return out.loc[:, ~out.columns.duplicated()]
    except Exception as e:
        logger.warning(f"concat of download chunks failed: {e}")
        return frames[0]


def _extract(hist, symbol, cols=None):
    """Pull one symbol's frame out of a (possibly MultiIndex) download."""
    if hist is None or hist.empty:
        return None
    try:
        if isinstance(hist.columns, pd.MultiIndex):
            if symbol not in hist.columns.get_level_values(0):
                return None
            sub = hist[symbol]
        else:
            sub = hist
        sub = sub.dropna(how="all")
        if cols:
            keep = [c for c in cols if c in sub.columns]
            if not keep:
                return None
            sub = sub[keep].dropna()
        return sub if not sub.empty else None
    except Exception:
        return None


@st.cache_data(ttl=86400, show_spinner=False)
def resolve_symbols(symbols):
    """primary -> first working fallback. Cached daily. Returns 3-tuple."""
    symbols = list(symbols)
    if not symbols:
        return {}, [], []

    probe = _download(symbols, "5d", "1d", False)
    resolved, substitutions, unresolved, missing = {}, [], [], []

    for s in symbols:
        sub = _extract(probe, s, ["Close"])
        if sub is not None and sub["Close"].notna().sum() >= 2:
            resolved[s] = s
        else:
            missing.append(s)

    if missing:
        candidates = list(dict.fromkeys(
            alt for s in missing for alt in TICKER_FALLBACKS.get(s, [])
        ))
        alt_hist = _download(candidates, "5d", "1d", False) if candidates \
            else pd.DataFrame()
        for s in missing:
            hit = None
            for alt in TICKER_FALLBACKS.get(s, []):
                sub = _extract(alt_hist, alt, ["Close"])
                if sub is not None and sub["Close"].notna().sum() >= 2:
                    hit = alt
                    break
            if hit:
                resolved[s] = hit
                substitutions.append((s, hit))
            else:
                unresolved.append(s)

    return resolved, substitutions, unresolved


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_monthly_ohlcv_raw(period="5y"):
    resolved, _, _ = resolve_symbols(tuple(ALL_TICKERS))
    symbols = list(dict.fromkeys(resolved.values()))
    return _download(symbols, period, "1mo", True)


@st.cache_data(ttl=300, show_spinner=False)
def fetch_batch_history(symbols):
    return _download(list(symbols), "5d", "1d", False)


# =============================================================================
# 5. PER-THEME LIQUIDITY BETA + MONTHLY FLOW
# =============================================================================

BETA_MIN_MONTHS = 12
BETA_LIMITED_MONTHS = 24
THEME_RETURN_LOOKBACK = "5y"


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_theme_monthly_returns(period=THEME_RETURN_LOOKBACK):
    """Holding-weighted theme returns; columns labelled by ACTUAL surviving ticker."""
    hist = fetch_monthly_ohlcv_raw(period)
    if hist.empty:
        return pd.DataFrame()
    resolved, _, _ = resolve_symbols(tuple(ALL_TICKERS))

    out = {}
    for theme, tickers in TICKER_MAP.items():
        if THEME_KIND[theme] == "cash":
            continue
        series = {}
        for t in tickers:
            sub = _extract(hist, resolved.get(t, t), ["Close"])
            if sub is None or len(sub) < 6:
                continue
            series[t] = sub["Close"].pct_change().dropna()
        if not series:
            continue

        df = pd.DataFrame(series)
        w = pd.Series(
            {t: HOLDING_WEIGHTS[theme][t] for t in df.columns}, dtype=float
        )
        w = w / w.sum()                                   # renormalise over survivors
        num = df.mul(w, axis=1).sum(axis=1, min_count=1)
        den = df.notna().mul(w, axis=1).sum(axis=1)       # per-month renormalisation
        out[theme] = num / den.replace(0, np.nan)

    if not out:
        return pd.DataFrame()
    df = pd.DataFrame(out)
    df.index = pd.to_datetime(df.index).to_period("M").to_timestamp("M")
    return df.groupby(df.index).mean()


@st.cache_data(ttl=86400, show_spinner=False)
def compute_monthly_theme_liquidity_flow(period=THEME_RETURN_LOOKBACK):
    hist = fetch_monthly_ohlcv_raw(period)
    if hist.empty:
        return pd.DataFrame(), None
    resolved, _, _ = resolve_symbols(tuple(ALL_TICKERS))

    rows, as_of_month = [], None
    for theme, tickers in TICKER_MAP.items():
        if THEME_KIND[theme] == "cash":
            continue
        scores = []
        for t in tickers:
            sub = _extract(hist, resolved.get(t, t), ["Close", "Volume"])
            if sub is None or len(sub) < 13:
                continue

            last = sub.index[-1]
            now = pd.Timestamp.now(tz=last.tz) if last.tz else pd.Timestamp.now()
            if last.year == now.year and last.month == now.month:
                sub = sub.iloc[:-1]        # drop the incomplete current month
            if len(sub) < 13:
                continue

            closes, vols = sub["Close"], sub["Volume"]
            if closes.iloc[-2] == 0:
                continue
            chg = (closes.iloc[-1] - closes.iloc[-2]) / closes.iloc[-2] * 100
            avg_vol = vols.iloc[:-1].tail(12).mean()
            if pd.isna(avg_vol) or avg_vol <= 0:
                continue
            rvol = vols.iloc[-1] / avg_vol
            score = rvol * chg if chg > 0 else rvol * chg * 0.5
            scores.append({"ticker": t, "change": chg, "rvol": rvol, "score": score})
            if as_of_month is None:
                as_of_month = sub.index[-1]

        if scores:
            wts = np.array(
                [HOLDING_WEIGHTS[theme][s["ticker"]] for s in scores], dtype=float
            )
            wts = wts / wts.sum()
            rows.append({
                "Theme": theme,
                "Section": THEME_SECTION[theme],
                "Monthly Change %": round(float(np.average(
                    [s["change"] for s in scores], weights=wts)), 2),
                "Monthly RVOL": round(float(np.average(
                    [s["rvol"] for s in scores], weights=wts)), 2),
                "Monthly Liquidity Score": round(float(np.average(
                    [s["score"] for s in scores], weights=wts)), 2),
                "Constituents With Data": len(scores),
                "Constituents Total": len(tickers),
            })

    return (pd.DataFrame(rows) if rows else pd.DataFrame()), as_of_month


@st.cache_data(ttl=86400, show_spinner=False)
def compute_theme_betas(api_key):
    df_z, _ = compute_component_zscore_frame(api_key)
    theme_returns = fetch_theme_monthly_returns()
    rows = []

    def blank(theme, n, conf):
        return {"Theme": theme, "Beta": np.nan, "Correlation": np.nan,
                "Months of Data": n, "Confidence": conf}

    if df_z.empty or theme_returns.empty or "composite_z" not in df_z.columns:
        return pd.DataFrame([blank(t, 0, "No macro data") for t in ALL_THEMES])

    z = df_z["composite_z"].dropna()
    for theme in ALL_THEMES:
        if theme not in theme_returns.columns:
            rows.append(blank(theme, 0, "No price history"))
            continue
        comb = pd.concat(
            [z.rename("z"), theme_returns[theme].rename("ret")], axis=1
        ).dropna()
        n = len(comb)
        if n < BETA_MIN_MONTHS:
            rows.append(blank(theme, n, f"Insufficient (<{BETA_MIN_MONTHS}mo)"))
            continue
        try:
            beta, _intercept = np.polyfit(comb["z"], comb["ret"], 1)
            corr = np.corrcoef(comb["z"], comb["ret"])[0, 1]
        except Exception:
            rows.append(blank(theme, n, "Regression failed"))
            continue
        rows.append({
            "Theme": theme,
            "Beta": round(float(beta), 4),
            "Correlation": round(float(corr), 2),
            "Months of Data": n,
            "Confidence": "OK" if n >= BETA_LIMITED_MONTHS
                          else f"Limited ({BETA_MIN_MONTHS}-{BETA_LIMITED_MONTHS}mo)",
        })

    df = pd.DataFrame(rows)
    valid = df["Beta"].dropna().abs()
    avg_abs = valid.mean() if not valid.empty else np.nan
    df["Relative Beta"] = df["Beta"].apply(
        lambda b: 1.0 if pd.isna(b) or pd.isna(avg_abs) or avg_abs == 0
        else float(b / avg_abs)
    )
    return df


def theme_regime_multiplier(z, rel_beta, clip=(0.5, 1.6),
                            sensitivity=DCA_DEFAULTS["regime_sensitivity"]):
    if z is None or pd.isna(z):
        return 1.0
    if rel_beta is None or pd.isna(rel_beta):
        rel_beta = 1.0
    return float(np.clip(1 + z * sensitivity * rel_beta, clip[0], clip[1]))


# =============================================================================
# 6. MONTHLY DCA DECISION ENGINE
# =============================================================================

def classify_dca_regime(z):
    if z is None or pd.isna(z):
        return {
            "regime": "UNKNOWN", "risk_dca_multiplier": 0.75,
            "hard_money_target": 0.20, "cash_target": 0.15,
            "description": "Insufficient macro data — conservative default posture.",
        }
    if z < -1.5:
        return {
            "regime": "SEVERE_CONTRACTION", "risk_dca_multiplier": 0.00,
            "hard_money_target": 0.30, "cash_target": 0.30,
            "description": "Severe contraction — pause growth DCA, build cash and "
                           "hard money.",
        }
    if z < -0.5:
        return {
            "regime": "CONTRACTION", "risk_dca_multiplier": 0.50,
            "hard_money_target": 0.25, "cash_target": 0.20,
            "description": "Liquidity headwind — cut high-beta DCA, keep defensive "
                           "contributions running.",
        }
    if z <= 0.5:
        return {
            "regime": "NEUTRAL", "risk_dca_multiplier": 1.00,
            "hard_money_target": HARD_MONEY_BASE, "cash_target": 0.10,
            "description": "No strong macro signal — run the normal monthly "
                           "allocation.",
        }
    if z <= 1.5:
        return {
            "regime": "EXPANSION", "risk_dca_multiplier": 1.15,
            "hard_money_target": 0.30, "cash_target": 0.07,
            "description": "Liquidity tailwind — full DCA with a modest tilt toward "
                           "liquidity-sensitive themes.",
        }
    return {
        "regime": "EUPHORIA", "risk_dca_multiplier": 0.75,
        "hard_money_target": HARD_MONEY_BASE, "cash_target": 0.15,
        "description": "Liquidity excess — avoid chasing crowded winners, keep "
                       "building hard money / cash.",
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
    return mapping.get(regime_name, mapping["UNKNOWN"])


def cap_single_theme(allocation, max_theme=0.20, exempt=None):
    """Iterative water-filling: shave overweight, redistribute pro-rata."""
    exempt = set(exempt or [])
    alloc = dict(allocation)
    for _ in range(60):
        over = {k: v for k, v in alloc.items()
                if k not in exempt and v > max_theme + 1e-12}
        if not over:
            break
        excess = sum(v - max_theme for v in over.values())
        for k in over:
            alloc[k] = max_theme
        receivers = [k for k in alloc
                     if k not in exempt and alloc[k] < max_theme - 1e-12]
        pool = sum(alloc[k] for k in receivers)
        if pool <= 1e-12:
            ex_pool = sum(alloc[k] for k in alloc if k in exempt)
            if ex_pool > 0:
                for k in alloc:
                    if k in exempt:
                        alloc[k] += excess * alloc[k] / ex_pool
            break
        for k in receivers:
            alloc[k] += excess * alloc[k] / pool
    return alloc


def cap_cluster(allocation, cluster_themes, max_cluster=0.30, exempt=None):
    exempt = set(exempt or [])
    alloc = dict(allocation)
    cluster = [t for t in cluster_themes if t not in exempt]
    weight = sum(alloc.get(t, 0.0) for t in cluster)
    if weight <= max_cluster or weight <= 1e-12:
        return alloc

    scale = max_cluster / weight
    excess = 0.0
    for t in cluster:
        old = alloc.get(t, 0.0)
        alloc[t] = old * scale
        excess += old - alloc[t]

    receivers = {k: v for k, v in alloc.items()
                 if k not in cluster_themes and k not in exempt}
    pool = sum(receivers.values())
    if pool <= 1e-12:
        ex_pool = sum(alloc[k] for k in alloc if k in exempt)
        if ex_pool > 0:
            for k in alloc:
                if k in exempt:
                    alloc[k] += excess * alloc[k] / ex_pool
        return alloc
    for k in receivers:
        alloc[k] += excess * receivers[k] / pool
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
    ai_cluster_themes=None,
):
    regime = classify_dca_regime(composite_z)
    ai_cluster_themes = ai_cluster_themes or AI_CLUSTER_OPTIONS[
        "AI/SEMIS + Robotics (default)"
    ]

    if emergency_fund_months < 3:
        emergency_mult = 0.25
    elif emergency_fund_months < 6:
        emergency_mult = 0.60
    else:
        emergency_mult = 1.00

    job_risk = (job_risk or "LOW").upper()
    if job_risk == "HIGH":
        job_mult, extra_cash = 0.50, 0.15
    elif job_risk == "MEDIUM":
        job_mult, extra_cash = 0.75, 0.07
    else:
        job_mult, extra_cash = 1.00, 0.00

    beta_lookup = {}
    if betas_df is not None and not betas_df.empty \
            and "Relative Beta" in betas_df.columns:
        beta_lookup = betas_df.set_index("Theme")["Relative Beta"].to_dict()

    raw = {}

    # Hard money: floor at the regime target, preserve the sheet's internal split.
    hm_target = max(HARD_MONEY_BASE, regime["hard_money_target"])
    for t in HARD_MONEY_THEMES:
        raw[t] = hm_target * HARD_MONEY_SPLIT[t]

    # Risk sleeves.
    for theme, bw in base_weights.items():
        if THEME_KIND[theme] != "equity":
            continue
        mult = theme_regime_multiplier(composite_z, beta_lookup.get(theme, 1.0))
        raw[theme] = (bw * mult * regime["risk_dca_multiplier"]
                      * emergency_mult * job_mult)

    # Cash.
    raw[CASH_THEME] = max(
        base_weights.get(CASH_THEME, 0.10), regime["cash_target"] + extra_cash
    )

    total = sum(raw.values())
    if total > 1e-12:
        target = {k: v / total for k, v in raw.items()}
    else:
        target = {k: 0.0 for k in raw}

    target = cap_cluster(target, ai_cluster_themes, max_ai_cluster_weight,
                         CAP_EXEMPT_THEMES)
    target = cap_single_theme(target, max_theme_weight, CAP_EXEMPT_THEMES)
    target = cap_cluster(target, ai_cluster_themes, max_ai_cluster_weight,
                         CAP_EXEMPT_THEMES)
    t = sum(target.values())
    if t > 1e-12:
        target = {k: v / t for k, v in target.items()}

    drift_notes, alloc = [], target
    if current_portfolio_weights:
        cur_total = sum(
            v for v in current_portfolio_weights.values() if v and v > 0
        )
        cur = {k: (v / cur_total if cur_total > 0 else 0.0)
               for k, v in current_portfolio_weights.items()}

        unknown = [k for k in cur if k not in target]
        if unknown:
            drift_notes.append(
                f"Uploaded portfolio has unmapped theme(s), excluded from drift "
                f"calc: {unknown}"
            )

        gap = {k: max(target[k] - cur.get(k, 0.0), 0.0) for k in target}
        gt = sum(gap.values())
        if gt > 1e-9:
            alloc = {k: v / gt for k, v in gap.items()}
            drift_notes.append(
                "Contribution weighted toward your most underweight themes vs. "
                "target (gap-based rebalancing)."
            )
        else:
            drift_notes.append(
                "Portfolio already at/above target everywhere — using target "
                "weights as-is."
            )

        hm_cur = sum(cur.get(x, 0.0) for x in HARD_MONEY_THEMES)
        if hm_cur < DCA_DEFAULTS["hard_money_floor"]:
            drift_notes.append(
                f"⚠️ Hard money is {hm_cur:.1%}, below your "
                f"{DCA_DEFAULTS['hard_money_floor']:.0%} floor."
            )
        ai_cur = sum(cur.get(x, 0.0) for x in ai_cluster_themes)
        if ai_cur > max_ai_cluster_weight:
            drift_notes.append(
                f"⚠️ AI cluster {ai_cur:.1%} exceeds its "
                f"{max_ai_cluster_weight:.0%} cap."
            )
        for k, v in cur.items():
            if k not in CAP_EXEMPT_THEMES and v > max_theme_weight:
                drift_notes.append(
                    f"⚠️ '{k}' at {v:.1%} exceeds the {max_theme_weight:.0%} "
                    f"single-theme cap."
                )

    amounts = {k: round(v * monthly_saving, 2) for k, v in alloc.items()}

    orders = []
    for theme, amt in amounts.items():
        for sym, w in HOLDING_WEIGHTS[theme].items():
            orders.append({
                "Section": THEME_SECTION[theme],
                "Theme": theme,
                "Ticker": sym,
                "Name": TICKER_NAMES.get(sym, sym),
                "Weight in Theme %": round(w * 100, 2),
                "Order Amount": round(amt * w, 2),
            })
    if amounts.get(CASH_THEME, 0.0) > 0:
        orders.append({
            "Section": "CASH", "Theme": CASH_THEME, "Ticker": "CASH",
            "Name": "Dry powder (no purchase)", "Weight in Theme %": 100.0,
            "Order Amount": amounts[CASH_THEME],
        })

    return {
        "regime": regime,
        "target_weights": target,
        "allocation_weights": alloc,
        "dca_amounts": amounts,
        "order_sheet": pd.DataFrame(orders),
        "drift_notes": drift_notes,
        "ai_cluster_themes": ai_cluster_themes,
    }


# =============================================================================
# 7. DAILY LIQUIDITY METRICS
# =============================================================================

@st.cache_data(ttl=300, show_spinner=False)
def fetch_liquidity_metrics(canonical_tickers):
    """Returns (df, spy_pct, failed, substitutions)."""
    canonical_tickers = list(canonical_tickers)
    if not canonical_tickers:
        return pd.DataFrame(), 0.0, [], []

    resolved, substitutions, _ = resolve_symbols(tuple(canonical_tickers))
    symbols = list(dict.fromkeys(
        resolved.get(t, t) for t in canonical_tickers
    ))

    spy_pct = 0.0
    try:
        spy = yf.Ticker("SPY").history(period="5d")
        if len(spy) >= 2:
            spy_pct = float(
                (spy["Close"].iloc[-1] - spy["Close"].iloc[-2])
                / spy["Close"].iloc[-2] * 100
            )
    except Exception as e:
        logger.warning(f"SPY benchmark fetch failed: {e}")

    batch = fetch_batch_history(tuple(symbols))
    rows, failed = [], []

    for canon in canonical_tickers:
        sym = resolved.get(canon, canon)
        try:
            hist = _extract(batch, sym)
            if hist is None or len(hist) < 2:
                try:
                    hist = yf.Ticker(sym).history(period="5d")
                except Exception:
                    failed.append((canon, "batch miss + individual fetch failed"))
                    continue
            if hist is None or hist.empty or len(hist) < 2:
                failed.append((canon, "insufficient history"))
                continue

            price = float(hist["Close"].iloc[-1])
            prev = float(hist["Close"].iloc[-2])
            vol = float(hist["Volume"].iloc[-1])
            avg_vol = float(hist["Volume"].iloc[:-1].mean())
            state, pre_price, ccy = "REGULAR", None, "USD"

            if pd.isna(price) or pd.isna(vol) or vol == 0:
                try:
                    info = yf.Ticker(sym).info
                    price = info.get("regularMarketPrice", price)
                    prev = info.get("previousClose", prev)
                    vol = info.get("regularMarketVolume", vol)
                    pre_price = info.get("preMarketPrice")
                    state = info.get("marketState", "REGULAR")
                    ccy = info.get("currency", "USD")
                except Exception:
                    pass

            if pd.isna(prev) or prev == 0:
                failed.append((canon, "missing previousClose"))
                continue
            if pd.isna(price):
                price = prev
            if pd.isna(vol):
                vol = 0.0

            if state in ("PRE", "PREPRE") and pre_price:
                chg = (pre_price - prev) / prev * 100
            else:
                chg = (price - prev) / prev * 100

            rvol = vol / avg_vol if pd.notna(avg_vol) and avg_vol > 0 else np.nan
            conf = (min(1.0, avg_vol / MIN_RELIABLE_VOLUME)
                    if pd.notna(avg_vol) and avg_vol > 0 else 0.0)
            raw_score = rvol * chg if chg > 0 else rvol * chg * 0.5
            score = raw_score * conf

            rows.append({
                "Ticker": canon,
                "Yahoo Symbol": sym,
                "Name": TICKER_NAMES.get(canon, canon),
                "Price": round(price, 2),
                "Change %": round(chg, 2),
                "RVOL": round(rvol, 2) if pd.notna(rvol) else None,
                "Alpha vs SPY": round(chg - spy_pct, 2),
                "Liquidity Score": round(score, 2) if pd.notna(score) else None,
                "Volume Confidence": round(conf, 2),
                "Avg Volume": round(avg_vol) if pd.notna(avg_vol) else None,
                "Current Volume": round(vol) if pd.notna(vol) else None,
                "Volume State": MARKET_SESSION_LABELS.get(state, state),
                "Currency": ccy,
            })
        except Exception as e:
            failed.append((canon, str(e)))

    return pd.DataFrame(rows), float(spy_pct), failed, substitutions


# =============================================================================
# 8. UI
# =============================================================================

st.set_page_config(
    layout="wide",
    page_title="Structural Liquidity Flow Map",
    page_icon="⚡",
)

st.title("⚡ Structural Liquidity & Sector Flow Engine")
st.markdown(
    f"**{len(SECTIONS)} sections · {len(ALL_THEMES)} themes · "
    f"{len(ALL_TICKERS)} tickers** — rebuilt from `Ticker universe.xlsx`."
)
st.caption(
    "⚠️ Price change × relative volume is a **proxy** for institutional activity "
    "(yfinance). No Level 2, dark-pool or true order-flow data. Treat 'Liquidity "
    "Score' as a momentum/volume heuristic, not confirmed institutional flow."
)

# ------------------------------------------------------------------ sidebar
st.sidebar.subheader("💰 Monthly DCA Settings")
monthly_saving = st.sidebar.number_input(
    "Monthly DCA amount", min_value=0.0, value=1000.0, step=100.0
)
emergency_fund_months = st.sidebar.slider(
    "Emergency fund (months of expenses saved)", 0, 24, 6
)
job_risk = st.sidebar.selectbox("Job / income risk", ["LOW", "MEDIUM", "HIGH"])

st.sidebar.subheader("🛡️ Risk Caps")
max_theme_weight = st.sidebar.slider(
    "Max single-theme weight", 0.05, 0.50,
    DCA_DEFAULTS["max_theme_weight"], 0.01
)
ai_cluster_choice = st.sidebar.selectbox(
    "AI cluster definition", list(AI_CLUSTER_OPTIONS.keys()), index=1
)
max_ai_cluster_weight = st.sidebar.slider(
    "Max AI-cluster weight", 0.05, 0.60,
    DCA_DEFAULTS["max_ai_cluster_weight"], 0.01
)
AI_CLUSTER_THEMES = AI_CLUSTER_OPTIONS[ai_cluster_choice]
st.sidebar.caption(
    f"Cluster base weight: "
    f"{sum(THEME_BASE_WEIGHTS[t] for t in AI_CLUSTER_THEMES):.1%} · "
    f"{len(AI_CLUSTER_THEMES)} themes"
)

st.sidebar.subheader("🔑 Data Access")
_fred_secret = None
try:
    _fred_secret = st.secrets.get("FRED_API_KEY", None)
except Exception:
    _fred_secret = None
fred_key_input = st.sidebar.text_input(
    "FRED API Key (session only, not stored)",
    type="password",
    value="" if not _fred_secret else "",
)
FRED_KEY = _fred_secret or fred_key_input

st.sidebar.subheader("📂 Current Portfolio")
portfolio_file = st.sidebar.file_uploader(
    "Optional CSV (columns: Theme, Current Value)", type=["csv"]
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

if st.sidebar.button("🧹 Clear all caches"):
    st.cache_data.clear()
    st.rerun()

# --------------------------------------------------------- session defaults
st.session_state.setdefault("composite_z", np.nan)
st.session_state.setdefault("betas_df", pd.DataFrame())
st.session_state.setdefault("regime_table", pd.DataFrame())

# --------------------------------------------------------- config integrity
with st.expander("🧭 Allocation Map & Config Integrity", expanded=False):
    issues, section_summary = validate_config()
    c1, c2 = st.columns([1, 2])
    with c1:
        st.dataframe(section_summary, use_container_width=True, hide_index=True)
        st.metric("Total target", f"{sum(THEME_BASE_WEIGHTS.values()):.2%}")
        st.metric("Hard money (BTC + Gold)", f"{HARD_MONEY_BASE:.1%}")
    with c2:
        ledger_df = build_target_ledger()
        st.dataframe(ledger_df, use_container_width=True,
                     hide_index=True, height=320)
        st.download_button(
            "⬇️ Download full target allocation ledger (CSV)",
            ledger_df.to_csv(index=False).encode("utf-8"),
            "target_allocation_ledger.csv",
            "text/csv",
        )

    if issues:
        for i in issues:
            st.error(f"Config issue: {i}")
    else:
        st.success(
            "✅ Section targets, layer weights and holding weights all reconcile "
            "to 100%. No duplicate tickers across themes."
        )
    for note in CONFIG_NOTES:
        st.warning(note)

st.divider()

# ------------------------------------------------------------- adhoc search
st.subheader("🔎 Adhoc Ticker Search")
st.caption(
    "Any symbol outside the curated grid — identical Price / RVOL / Liquidity "
    "Score math, computed on demand without loading the full universe."
)
adhoc_input = st.text_input(
    "Ticker symbol(s), comma-separated",
    placeholder="e.g. AAPL   or   AAPL, MSFT, 9984.T",
)
if adhoc_input.strip():
    adhoc = list(dict.fromkeys(
        t.strip().upper() for t in adhoc_input.split(",") if t.strip()
    ))
    with st.spinner(f"Fetching {', '.join(adhoc)}..."):
        adf, _, afailed, asubs = fetch_liquidity_metrics(tuple(adhoc))

    if asubs:
        st.caption("Venue substitutions: " + ", ".join(
            f"{a} → {b}" for a, b in asubs
        ))
    if not adf.empty:
        arows = list(adf.iterrows())
        for i in range(0, len(arows), 4):
            cols = st.columns(len(arows[i:i + 4]))
            for col, (_, row) in zip(cols, arows[i:i + 4]):
                with col:
                    ccy = row.get("Currency") or "USD"
                    pstr = (f"${row['Price']:,.2f}" if ccy == "USD"
                            else f"{row['Price']:,.2f} {ccy}")
                    st.metric(row["Ticker"], pstr, f"{row['Change %']}%")
                    rv = row["RVOL"] if pd.notna(row["RVOL"]) else "N/A"
                    sc = (row["Liquidity Score"]
                          if pd.notna(row["Liquidity Score"]) else "N/A")
                    st.caption(f"RVOL: {rv}  |  Score: {sc}")
                    st.caption(
                        f"α vs SPY: {row['Alpha vs SPY']}% · {row['Volume State']}"
                    )
                    av, cv, cf = (row.get("Avg Volume"),
                                  row.get("Current Volume"),
                                  row.get("Volume Confidence"))
                    if pd.notna(av) and pd.notna(cv):
                        flag = "⚠️ " if pd.notna(cf) and cf < 1.0 else ""
                        st.caption(
                            f"{flag}Vol {int(cv):,} vs {int(av):,} avg · conf {cf:.2f}"
                        )
                    th = theme_for_ticker(row["Ticker"])
                    if th != "Other":
                        st.caption(f"📌 Tracked under *{th}*")
    for tkr, reason in afailed:
        st.warning(f"Couldn't fetch **{tkr}**: {reason}")

st.divider()


# --------------------------------------------------------------- macro panel
@st.fragment
def render_macro_panel(api_key):
    st.subheader("🌍 Macro Liquidity Regime")
    if not api_key:
        st.warning(
            "Enter your FRED API key in the sidebar to compute the regime score."
        )
        return

    with st.spinner("Pulling macro liquidity data from FRED..."):
        z, table, as_of, notes = compute_liquidity_regime(api_key)
    st.session_state["composite_z"] = z
    st.session_state["regime_table"] = table

    label, color = classify_regime(z)
    g1, g2 = st.columns([1, 2])
    with g1:
        gauge = go.Figure(go.Indicator(
            mode="gauge+number",
            value=0 if pd.isna(z) else round(z, 2),
            title={"text": label},
            gauge={
                "axis": {"range": [-2, 2]},
                "bar": {"color": color},
                "steps": [
                    {"range": [-2, -0.5], "color": "#f8d7da"},
                    {"range": [-0.5, 0.5], "color": "#fff3cd"},
                    {"range": [0.5, 2], "color": "#d4edda"},
                ],
            },
        ))
        gauge.update_layout(height=280, margin=dict(t=40, b=10))
        st.plotly_chart(gauge, use_container_width=True)
    with g2:
        st.dataframe(table, use_container_width=True, hide_index=True)
        st.caption(
            f"Each component uses ITS OWN latest reading, z-scored vs. its own "
            f"trailing {ZSCORE_WINDOW_MONTHS}-month distribution. Missing components "
            f"are excluded and weights re-normalised."
        )
        for n in notes:
            st.warning(f"⚠️ {n}")

    with st.spinner("Estimating per-theme liquidity sensitivity..."):
        betas = compute_theme_betas(api_key)
    st.session_state["betas_df"] = betas

    with st.expander("📈 Per-Theme Liquidity Beta"):
        st.dataframe(
            betas.sort_values("Relative Beta", ascending=False),
            use_container_width=True, hide_index=True,
        )
        st.caption(
            f"Beta = slope of monthly theme return on the composite regime z-score "
            f"over the trailing {THEME_RETURN_LOOKBACK}. Themes with fewer than "
            f"{BETA_MIN_MONTHS} months fall back to Relative Beta = 1.0. "
            f"**Backward-looking only.**"
        )

    if st.button("↻ Apply this regime to the DCA engine & scanner"):
        st.rerun(scope="app")


render_macro_panel(FRED_KEY)
composite_z = st.session_state["composite_z"]
betas_df = st.session_state["betas_df"]

# --------------------------------------------------------------- DCA engine
st.divider()
st.subheader("💰 Monthly DCA Decision Engine")
st.caption(
    "Regime + beta → theme allocation → per-ticker order sheet. Every weight, "
    "floor and cap is a configurable assumption, not advice."
)

dca_plan = compute_employee_monthly_dca(
    monthly_saving=monthly_saving,
    composite_z=composite_z,
    betas_df=betas_df,
    base_weights=THEME_BASE_WEIGHTS,
    current_portfolio_weights=current_portfolio_weights,
    emergency_fund_months=emergency_fund_months,
    job_risk=job_risk,
    max_theme_weight=max_theme_weight,
    max_ai_cluster_weight=max_ai_cluster_weight,
    ai_cluster_themes=AI_CLUSTER_THEMES,
)
regime_info = dca_plan["regime"]
st.info(f"**{regime_info['regime']}** — {regime_info['description']}")
for note in dca_plan["drift_notes"]:
    if note.startswith("⚠️"):
        st.warning(note)
    else:
        st.caption(note)

tab_theme, tab_orders = st.tabs(["📊 Theme Allocation", "🧾 Per-Ticker Order Sheet"])
with tab_theme:
    tdf = pd.DataFrame([{
        "Section": THEME_SECTION[t],
        "Theme": t,
        "Base Target %": round(THEME_BASE_WEIGHTS[t] * 100, 2),
        "Regime Target %": round(dca_plan["target_weights"].get(t, 0.0) * 100, 2),
        "This Month %": round(dca_plan["allocation_weights"][t] * 100, 2),
        "Monthly DCA Amount": dca_plan["dca_amounts"][t],
    } for t in ALL_THEMES]).sort_values("Monthly DCA Amount", ascending=False)
    st.dataframe(tdf, use_container_width=True, hide_index=True)
    st.caption(
        f"Total: **${sum(dca_plan['dca_amounts'].values()):,.2f}** of "
        f"${monthly_saving:,.2f} requested. Hard-money split preserved at "
        + ", ".join(f"{k}: {v:.1%}" for k, v in HARD_MONEY_SPLIT.items())
    )

with tab_orders:
    osheet = dca_plan["order_sheet"]
    osheet = osheet[osheet["Order Amount"] > 0].sort_values(
        "Order Amount", ascending=False
    )
    st.dataframe(osheet, use_container_width=True, hide_index=True)
    st.download_button(
        "⬇️ Download this month's order sheet (CSV)",
        osheet.to_csv(index=False).encode("utf-8"),
        f"order_sheet_{datetime.now(timezone.utc):%Y-%m}.csv",
        "text/csv",
    )
    st.caption(
        "Cold-wallet BTC and physical gold rows are purchase instructions for "
        "self-custody assets, not exchange-listed orders."
    )

v41_export = {
    "as_of": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "composite_z": (None if composite_z is None or pd.isna(composite_z)
                    else round(float(composite_z), 4)),
    "regime": regime_info["regime"],
    "regime_description": regime_info["description"],
    "suggested_macro_multiplier": round(regime_info["risk_dca_multiplier"], 4),
    "suggested_macro_mode_for_valuation": map_regime_to_v41_macro_mode(
        regime_info["regime"]),
    "ai_cluster_definition": ai_cluster_choice,
    "ai_cluster_weight": round(
        sum(dca_plan["target_weights"].get(t, 0.0) for t in AI_CLUSTER_THEMES), 4),
    "hard_money_weight": round(
        sum(dca_plan["target_weights"].get(t, 0.0) for t in HARD_MONEY_THEMES), 4),
    "note": (
        "suggested_macro_multiplier maps onto v4.1 Home.py's 'Macro regime "
        "multiplier' slider; suggested_macro_mode_for_valuation maps onto the "
        "'Macro liquidity regime' selectbox. Both are SUGGESTIONS — cross-check "
        "against v4.1's own Macro Engine."
    ),
}
st.download_button(
    "⬇️ Export regime for Sovereign Conviction Engine (JSON)",
    json.dumps(v41_export, indent=2),
    f"liquidity_regime_{datetime.now(timezone.utc):%Y-%m}.json",
    "application/json",
)

# -------------------------------------------------------------- monthly flow
st.divider()
st.subheader("🗓️ Monthly Sector Liquidity Flow")
st.caption(
    "DCA-cadence: same RVOL × Price-Change formula, but on the last COMPLETE "
    "calendar month's bar instead of today's noise."
)
with st.spinner("Computing last complete month's sector flow..."):
    monthly_flow_df, flow_as_of = compute_monthly_theme_liquidity_flow()

if not monthly_flow_df.empty:
    as_of_label = (flow_as_of.strftime("%B %Y")
                   if flow_as_of is not None else "unknown month")
    st.caption(f"Reflects the complete month of **{as_of_label}**.")

    eq = monthly_flow_df[~monthly_flow_df["Theme"].isin(SPECIAL_THEMES)]
    if not eq.empty:
        fig = px.bar(
            eq.sort_values("Monthly Liquidity Score", ascending=False),
            x="Theme", y="Monthly Liquidity Score", color="Monthly Change %",
            hover_data=["Monthly RVOL", "Constituents With Data",
                        "Constituents Total"],
            color_continuous_scale="RdYlGn",
            title=f"Sector Liquidity Flow — {as_of_label}",
        )
        fig.update_layout(xaxis_tickangle=-40, height=520)
        st.plotly_chart(fig, use_container_width=True)

    special = monthly_flow_df[monthly_flow_df["Theme"].isin(SPECIAL_THEMES)]
    if not special.empty:
        st.caption("Hard-money monthly flow (self-relative, not equity-comparable):")
        st.dataframe(special, use_container_width=True, hide_index=True)

    with st.expander("Full monthly flow table"):
        st.dataframe(
            monthly_flow_df.sort_values("Monthly Liquidity Score", ascending=False),
            use_container_width=True, hide_index=True,
        )
else:
    st.info("Monthly flow data unavailable this cycle.")

# ------------------------------------------------------------- main scanner
st.divider()
tab_about, tab_scanner = st.tabs(["ℹ️ About Scanner", "📊 Full Ticker Scanner"])
with tab_about:
    st.info(
        f"The full {len(ALL_TICKERS)}-symbol scanner loads on the adjacent tab to "
        f"keep initial page load fast. Downloads are chunked "
        f"({DOWNLOAD_CHUNK_SIZE}/batch) to avoid Yahoo throttling. Use the Adhoc "
        f"Search above for instant single-ticker lookups."
    )

with tab_scanner:
    with st.spinner("Processing data pipelines..."):
        df_metrics, spy_performance, failed, subs = fetch_liquidity_metrics(
            tuple(ALL_TICKERS)
        )
    st.caption(
        f"Data as of {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S UTC} · cached 5 min"
    )
    if subs:
        with st.expander(f"🔁 {len(subs)} symbol(s) auto-substituted to a working venue"):
            st.dataframe(
                pd.DataFrame(subs, columns=["Sheet Symbol", "Resolved Symbol"]),
                use_container_width=True, hide_index=True,
            )
    if failed:
        with st.expander(f"⚠️ {len(failed)} ticker(s) failed / excluded"):
            st.dataframe(
                pd.DataFrame(failed, columns=["Ticker", "Reason"]),
                use_container_width=True, hide_index=True,
            )

    if not df_metrics.empty:
        df_metrics["Theme"] = df_metrics["Ticker"].apply(theme_for_ticker)
        df_metrics["Section"] = df_metrics["Theme"].map(THEME_SECTION).fillna("Other")
        df_special = df_metrics[df_metrics["Theme"].isin(SPECIAL_THEMES)]
        df_main = df_metrics[~df_metrics["Theme"].isin(SPECIAL_THEMES)]

        k1, k2, k3 = st.columns(3)
        k1.metric("SPY Benchmark Return", f"{spy_performance:.2f}%")

        scored = df_main.dropna(subset=["Liquidity Score"])
        if not scored.empty:
            top = scored.sort_values("Liquidity Score", ascending=False).iloc[0]
            k2.metric("Top Liquidity Inflow Target", top["Ticker"],
                      f"{top['Change %']}% Change")
        else:
            k2.metric("Top Liquidity Inflow Target", "N/A")

        rv = df_main.dropna(subset=["RVOL"])
        if not rv.empty:
            def _wmean(g):
                w = g["Volume Confidence"].fillna(0)
                return (np.average(g["RVOL"], weights=w)
                        if w.sum() > 0 else g["RVOL"].mean())
            by_theme = {t: _wmean(g) for t, g in rv.groupby("Theme")}
            k3.metric("Highest Activity Cluster", max(by_theme, key=by_theme.get))
        else:
            k3.metric("Highest Activity Cluster", "N/A")

        st.subheader("🟡 Hard Money — BTC (Core + Satellites) & Physical Gold")
        st.caption(
            "BTC-USD trades 24/7; GLD is an ETF proxy for physical bullion. Their "
            "RVOL / Liquidity Scores are self-relative only."
        )
        if not df_special.empty:
            cols = st.columns(len(df_special))
            for col, (_, row) in zip(cols, df_special.iterrows()):
                with col:
                    st.metric(row["Ticker"], f"${row['Price']:,.2f}",
                              f"{row['Change %']}%")
                    st.caption(row["Name"])
                    rv = row["RVOL"] if pd.notna(row["RVOL"]) else "N/A"
                    sc = (row["Liquidity Score"]
                          if pd.notna(row["Liquidity Score"]) else "N/A")
                    st.caption(f"RVOL: {rv} | Score: {sc}")
            if not betas_df.empty and "Theme" in betas_df.columns:
                st.dataframe(
                    betas_df[betas_df["Theme"].isin(SPECIAL_THEMES)],
                    use_container_width=True, hide_index=True,
                )
        else:
            st.info("Hard-money proxy data unavailable this cycle.")

        st.divider()
        st.subheader("📊 Capital Migration Across Framework Pillars")
        summary = df_main.groupby("Theme").agg({
            "Change %": "mean", "RVOL": "mean", "Liquidity Score": "mean",
        }).reset_index()

        beta_lookup = (
            betas_df.set_index("Theme")["Relative Beta"].to_dict()
            if not betas_df.empty and "Relative Beta" in betas_df.columns else {}
        )
        if not summary.empty:
            summary["Regime Multiplier"] = summary["Theme"].apply(
                lambda t: theme_regime_multiplier(
                    composite_z, beta_lookup.get(t, 1.0))
            )
            summary["Regime-Adjusted Score"] = (
                summary["Liquidity Score"] * summary["Regime Multiplier"]
            ).round(2)
            summary["Regime Multiplier"] = summary["Regime Multiplier"].round(2)

            fig = px.bar(
                summary.sort_values("Regime-Adjusted Score", ascending=False),
                x="Theme", y="Regime-Adjusted Score", color="Change %",
                hover_data=["RVOL", "Liquidity Score", "Regime Multiplier"],
                color_continuous_scale="RdYlGn",
                title="Pillar Score, Regime-Adjusted by Theme Liquidity Beta",
            )
            fig.update_layout(xaxis_tickangle=-40, height=540)
            st.plotly_chart(fig, use_container_width=True)

            sec = summary.copy()
            sec["Section"] = sec["Theme"].map(THEME_SECTION)
            sec_agg = sec.groupby("Section")["Regime-Adjusted Score"].mean().reset_index()
            st.plotly_chart(
                px.bar(
                    sec_agg.sort_values("Regime-Adjusted Score", ascending=False),
                    x="Section", y="Regime-Adjusted Score",
                    color="Regime-Adjusted Score", color_continuous_scale="RdYlGn",
                    title="Section-Level Rollup",
                ),
                use_container_width=True,
            )
        else:
            st.info("No main-scanner themes returned valid data this cycle.")

        st.subheader("🔍 Individual Ticker Liquidity Ledger")
        st.caption(
            f"**Volume Confidence** (0–1) ramps to 1.0 once trailing average daily "
            f"volume reaches {MIN_RELIABLE_VOLUME:,} shares."
        )
        view = st.radio("Filter by", ["Section", "Theme"], horizontal=True)
        if view == "Section":
            sel = st.selectbox(
                "Section", ["All Sections"] + list(SECTION_TARGETS.keys())
            )
            display = (df_metrics if sel == "All Sections"
                       else df_metrics[df_metrics["Section"] == sel])
        else:
            sel = st.selectbox("Theme", ["All Themes"] + ALL_THEMES)
            display = (df_metrics if sel == "All Themes"
                       else df_metrics[df_metrics["Theme"] == sel])

        display = display.sort_values(
            "Liquidity Score", ascending=False, na_position="last"
        )
        if not display.empty:
            try:
                st.dataframe(
                    display.style
                    .background_gradient(subset=["Change %", "Liquidity Score"],
                                         cmap="RdYlGn")
                    .background_gradient(subset=["Volume Confidence"],
                                         cmap="RdYlGn", vmin=0, vmax=1),
                    use_container_width=True, hide_index=True, height=560,
                )
            except Exception:
                st.dataframe(display, use_container_width=True, hide_index=True)
            st.download_button(
                "⬇️ Export current view (CSV)",
                display.to_csv(index=False).encode("utf-8"),
                "liquidity_ledger.csv", "text/csv",
            )
        else:
            st.info("No tickers in this selection returned valid data this cycle.")
    else:
        st.error(
            "Data pipeline returned no results. Yahoo Finance may be rate-limiting "
            "this IP. Check the failed-tickers panel, clear caches, or retry."
        )
