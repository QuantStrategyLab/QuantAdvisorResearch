"""Display labels, company background text and horizon windows of the advisory report."""

from __future__ import annotations

from typing import Any

HORIZON_WINDOWS = {
    "short": "1-10 trading days",
    "medium": "2-12 weeks",
    "long": "1-3 years",
    "not_applicable": "Not applicable",
}
# Upstream producers may still send the earlier Chinese window labels.
_LEGACY_WINDOW_UNITS = {
    "\u4e2a\u4ea4\u6613\u65e5": " trading days",
    "\u5468": " weeks",
    "\u5e74": " years",
}
CADENCE_LABELS = {
    "daily": "daily",
    "weekly": "weekly",
    "monthly": "monthly",
}

SECTOR_LABELS = {
    "technology": "Technology",
    "energy": "Energy",
    "financials": "Financials",
    "healthcare": "Health care",
    "industrials": "Industrials",
    "consumer": "Consumer",
    "consumer_discretionary": "Consumer discretionary",
    "communication_services": "Communication services",
    "utilities": "Utilities",
}

THEME_LABELS = {
    "ai_compute": "AI compute platforms",
    "hbm_memory": "HBM / memory",
    "foundry_semicap": "Foundry / semiconductor equipment",
    "ai_server_infrastructure": "AI servers / data-center hardware",
    "data_center_power": "Data-center power and cooling",
    "cybersecurity": "Enterprise cybersecurity",
    "defense_aerospace": "Defense and aerospace",
    "energy_security": "Energy security / oil and gas",
    "clean_energy_grid": "Clean energy / grid",
    "financial_market_infrastructure": "Financial and market infrastructure",
    "healthcare_policy": "Health policy / managed care",
    "consumer_platforms": "Consumer platforms / advertising",
    "industrial_automation": "Industrial automation / reshoring",
    "crypto_infrastructure": "Crypto infrastructure",
    "automobility_ev": "Automotive intelligence / EV transition",
}

COMPANY_PROFILES = {
    "AMD": {
        "business": "AMD designs CPUs, GPUs, AI accelerators and data-center chips.",
        "prospect": "The outlook rests on AI accelerator volume, data-center server upgrades and demand for a second supplier besides NVIDIA.",
    },
    "AVGO": {
        "business": "Broadcom makes networking chips, custom ASICs, semiconductor connectivity products and enterprise software.",
        "prospect": "The outlook rests on AI data-center networking, custom accelerators, cloud capital spending and software cash flow.",
    },
    "COIN": {
        "business": "Coinbase is a major US crypto-asset trading and custody platform.",
        "prospect": "The outlook depends on regulatory clarity for digital assets, trading activity and institutional custody demand.",
    },
    "CVX": {
        "business": "Chevron is an integrated oil and gas company covering exploration and production, refining and natural gas.",
        "prospect": "The outlook rests on energy security, oil and gas supply constraints, cash flow and shareholder returns.",
    },
    "DELL": {
        "business": "Dell makes enterprise servers, storage, PCs and AI server infrastructure.",
        "prospect": "The outlook rests on AI servers, enterprise infrastructure upgrades and data-center capital spending.",
    },
    "INTC": {
        "business": "Intel makes CPUs and data-center chips, and runs its own process technology and foundry business.",
        "prospect": "The outlook rests on US semiconductor manufacturing, the CHIPS Act, a foundry recovery, and AI PC and data-center demand.",
    },
    "MSTR": {
        "business": "Strategy runs an enterprise software business and holds a large bitcoin position.",
        "prospect": "The outlook depends on the bitcoin price, access to capital markets and digital-asset regulation.",
    },
    "MU": {
        "business": "Micron makes memory chips, including DRAM, NAND and HBM.",
        "prospect": "The outlook rests on AI server demand for HBM and high-end DRAM, and on a recovery in the memory cycle.",
    },
    "NEE": {
        "business": "NextEra Energy is a large US electric utility and renewable energy company.",
        "prospect": "The outlook rests on grid investment, data-center power demand, and renewable and storage projects.",
    },
    "TSM": {
        "business": "TSMC is a leading global foundry serving AI, smartphone, high-performance computing and automotive chip customers.",
        "prospect": "The outlook rests on advanced process nodes, AI chip foundry demand and long-term semiconductor outsourcing.",
    },
    "VRT": {
        "business": "Vertiv makes data-center power, cooling, racks and critical infrastructure equipment.",
        "prospect": "The outlook rests on AI data-center construction, higher power density, liquid cooling and power infrastructure upgrades.",
    },
    "XOM": {
        "business": "Exxon Mobil is an integrated oil and gas company covering production, refining, chemicals and LNG.",
        "prospect": "The outlook rests on energy security, LNG demand, oil and gas supply constraints and long-term cash flow.",
    },
}

COMPANY_RISKS = {
    "AMD": "Key risks: strong AI accelerator competition, customer orders below expectations, margin swings, and a drawdown after a fast rise.",
    "AVGO": "Key risks: slower cloud capital spending, concentrated custom-chip orders, weak software integration, and a valuation sensitive to AI demand.",
    "COIN": "Key risks: volatile crypto prices and volumes, changing regulation, falling fee rates and rising compliance costs.",
    "CVX": "Key risks: lower oil and gas prices, project overspending, geopolitical and policy changes, and cyclical drawdowns in energy stocks.",
    "DELL": "Key risks: thin AI server margins, uneven conversion of orders to revenue, cyclical hardware demand, and high growth already priced in.",
    "INTC": "Key risks: a hard foundry transition, capital spending and cash-flow pressure, slow progress on advanced nodes, and intense competition.",
    "MSTR": "Key risks: large bitcoin price swings, changing funding conditions, a shrinking premium to net asset value, and changing regulation.",
    "MU": "Key risks: a memory-cycle reversal, weaker HBM supply, demand or pricing, customer concentration, and valuation and drawdown pressure after strong momentum.",
    "NEE": "Key risks: higher rates weighing on utility valuations, delayed grid and renewable permits, capital spending pressure, and slower power demand.",
    "TSM": "Key risks: high capital spending on advanced nodes, cyclical customer demand, geopolitical risk, and overly high AI chip expectations.",
    "VRT": "Key risks: slower data-center construction, weak order conversion or delivery, stronger liquid-cooling competition, and high growth already priced in.",
    "XOM": "Key risks: lower oil and gas prices, shrinking refining margins, geopolitical and policy changes, and cyclical drawdowns in energy stocks.",
}


def english_window(value: Any) -> str:
    """A horizon window with its unit in English, whatever language the producer used."""
    text = str(value or "").strip()
    for unit, english in _LEGACY_WINDOW_UNITS.items():
        if text.endswith(unit):
            return text.removesuffix(unit).rstrip() + english
    return text


def sector_label(value: Any) -> str:
    text = str(value or "").strip()
    return SECTOR_LABELS.get(text, text or "Uncategorized")


def theme_label(theme_id: Any, theme_name: Any = "") -> str:
    theme_key = str(theme_id or "").strip()
    fallback = str(theme_name or "").strip()
    return THEME_LABELS.get(theme_key, fallback or theme_key or "Uncategorized theme")


def event_evidence_label(confidence: Any) -> str:
    labels = {
        "high": "High-confidence event source",
        "medium": "Medium-confidence event source",
        "mixed": "Mixed-confidence event sources",
        "low": "Low-confidence event source only; verify first",
        "unknown": "Event source confidence not verified",
        "no_event": "No clear event catalyst",
    }
    return labels.get(str(confidence or "").strip(), "No clear event catalyst")


def company_profile(symbol: Any, name: Any = "") -> dict[str, str]:
    symbol_text = str(symbol or "").upper()
    profile = COMPANY_PROFILES.get(symbol_text)
    if profile:
        return profile
    display_name = str(name or symbol_text).strip() or symbol_text
    return {
        "business": f"{display_name} ({symbol_text}) is in the current observation pool.",
        "prospect": "The rationale still needs review against industry demand, company filings, valuation and price trend.",
    }


def company_risk_summary(symbol: Any) -> str:
    symbol_text = str(symbol or "").upper()
    return COMPANY_RISKS.get(
        symbol_text,
        "Key risks: weaker industry demand, a valuation sensitive to growth assumptions, delayed results, and drawdowns from price volatility.",
    )
