"""Static configuration for the stock research module: pool, news feeds, themes.

Ported from PoliticalEventTrackingResearch (feeds, aliases), ResearchSignalContextPipelines
(theme taxonomy and exposure) and UsEquitySnapshotPipelines (feature set). Reading-only: no
broker, account or trading configuration lives here.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StockSpec:
    ticker: str
    name: str
    sector: str
    # Names, products and programs that identify the company. Ticker and name are implied.
    products: tuple[str, ...] = ()


@dataclass(frozen=True)
class FeedSpec:
    feed_id: str
    url: str
    source_type: str  # official_remarks | government_policy | regulatory_action
    author: str


IT, CS, CD, STP, HC, FIN, EN, IND, UTL = (
    "Information Technology",
    "Communication Services",
    "Consumer Discretionary",
    "Consumer Staples",
    "Health Care",
    "Financials",
    "Energy",
    "Industrials",
    "Utilities",
)

# Fallback pool used when no Russell 1000 feature snapshot is readable (see docs/stock-module.md).
STOCK_POOL: tuple[StockSpec, ...] = (
    StockSpec("AAPL", "Apple", IT, ("iPhone", "iPad", "Tim Cook")),
    StockSpec("MSFT", "Microsoft", IT, ("Azure", "OpenAI", "Copilot")),
    StockSpec("NVDA", "NVIDIA", IT, ("Blackwell", "CUDA")),
    StockSpec("AVGO", "Broadcom", IT, ("VMware",)),
    StockSpec("AMD", "Advanced Micro Devices", IT, ("Radeon", "EPYC", "MI300", "MI350")),
    StockSpec("INTC", "Intel", IT, ("Intel Foundry", "Gaudi", "CHIPS Act")),
    StockSpec("QCOM", "Qualcomm", IT, ("Snapdragon",)),
    StockSpec("MU", "Micron Technology", IT, ("Micron", "HBM", "High Bandwidth Memory")),
    StockSpec("TSM", "Taiwan Semiconductor", IT, ("TSMC",)),
    StockSpec("ORCL", "Oracle", IT, ()),
    StockSpec("CRM", "Salesforce", IT, ()),
    StockSpec("ADBE", "Adobe", IT, ()),
    StockSpec("CSCO", "Cisco Systems", IT, ("Cisco",)),
    StockSpec("DELL", "Dell Technologies", IT, ("Dell", "PowerEdge")),
    StockSpec("SMCI", "Super Micro Computer", IT, ("Supermicro", "Super Micro")),
    StockSpec("PANW", "Palo Alto Networks", IT, ()),
    StockSpec("CRWD", "CrowdStrike", IT, ()),
    StockSpec("PLTR", "Palantir", IT, ("Gotham",)),
    StockSpec("IONQ", "IonQ", IT, ()),
    StockSpec("GOOGL", "Alphabet", CS, ("Google", "GOOG", "Gemini", "Waymo")),
    StockSpec("META", "Meta Platforms", CS, ("Facebook", "Instagram", "WhatsApp", "Llama")),
    StockSpec("NFLX", "Netflix", CS, ()),
    StockSpec("RBLX", "Roblox", CS, ()),
    StockSpec("AMZN", "Amazon", CD, ("AWS", "Amazon Web Services", "Project Kuiper")),
    StockSpec("TSLA", "Tesla", CD, ("Cybertruck", "Optimus")),
    StockSpec("F", "Ford", CD, ("F-150", "Mustang Mach-E")),
    StockSpec("HD", "Home Depot", CD, ()),
    StockSpec("WMT", "Walmart", STP, ()),
    StockSpec("COST", "Costco", STP, ()),
    StockSpec("PG", "Procter & Gamble", STP, ()),
    StockSpec("KO", "Coca-Cola", STP, ()),
    StockSpec("PEP", "PepsiCo", STP, ()),
    StockSpec("LLY", "Eli Lilly", HC, ()),
    StockSpec("UNH", "UnitedHealth Group", HC, ("UnitedHealth", "UnitedHealthcare")),
    StockSpec("JNJ", "Johnson & Johnson", HC, ()),
    StockSpec("ABBV", "AbbVie", HC, ()),
    StockSpec("JPM", "JPMorgan Chase", FIN, ("JPMorgan", "Jamie Dimon")),
    StockSpec("V", "Visa Inc", FIN, ()),
    StockSpec("MA", "Mastercard", FIN, ()),
    StockSpec("COIN", "Coinbase", FIN, ()),
    StockSpec("SOFI", "SoFi Technologies", FIN, ("SoFi",)),
    StockSpec("MSTR", "Strategy Inc", FIN, ("MicroStrategy", "Michael Saylor")),
    StockSpec("XOM", "Exxon Mobil", EN, ("Exxon", "ExxonMobil")),
    StockSpec("CVX", "Chevron", EN, ()),
    StockSpec("BA", "Boeing", IND, ("737 MAX", "Starliner")),
    StockSpec("GE", "GE Aerospace", IND, ("General Electric",)),
    StockSpec("LMT", "Lockheed Martin", IND, ("F-35",)),
    StockSpec("NOC", "Northrop Grumman", IND, ("B-21",)),
    StockSpec("RTX", "RTX Corporation", IND, ("Raytheon", "Pratt Whitney")),
    StockSpec("VRT", "Vertiv", IND, ("Vertiv Holdings",)),
    StockSpec("OKLO", "Oklo", UTL, ()),
    StockSpec("SMR", "NuScale Power", UTL, ("NuScale",)),
    StockSpec("NEE", "NextEra Energy", UTL, ("NextEra",)),
    StockSpec("ENPH", "Enphase Energy", UTL, ("Enphase",)),
)
STOCK_BY_TICKER = {spec.ticker: spec for spec in STOCK_POOL}
STOCK_TICKERS: tuple[str, ...] = tuple(spec.ticker for spec in STOCK_POOL)

# Government and regulator feeds scanned for company mentions (from PoliticalEventTrackingResearch).
GOV_FEEDS: tuple[FeedSpec, ...] = (
    FeedSpec("whitehouse-actions", "https://www.whitehouse.gov/presidential-actions/feed/", "official_remarks", "White House"),
    FeedSpec("sec-press", "https://www.sec.gov/news/pressreleases.rss", "regulatory_action", "SEC"),
    FeedSpec("sec-speeches", "https://www.sec.gov/news/speeches-statements.rss", "regulatory_action", "SEC"),
    FeedSpec("fed-press", "https://www.federalreserve.gov/feeds/press_all.xml", "government_policy", "Federal Reserve"),
    FeedSpec("fed-speeches", "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml", "official_remarks", "Federal Reserve"),
    FeedSpec("nist-news", "https://www.nist.gov/news-events/news/rss.xml", "government_policy", "NIST"),
    FeedSpec("nist-cyber", "https://www.nist.gov/news-events/cybersecurity/rss.xml", "government_policy", "NIST"),
    FeedSpec("nist-energy", "https://www.nist.gov/news-events/energy/rss.xml", "government_policy", "NIST"),
    FeedSpec("cisa-news", "https://www.cisa.gov/news.xml", "regulatory_action", "CISA"),
)
# Per-company feeds: the feed itself names the company, so entity matching is by construction.
EDGAR_8K_URL = (
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={ticker}&type=8-K"
    "&dateb=&owner=include&count=10&output=atom"
)
TICKER_NEWS_URL = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US"


@dataclass(frozen=True)
class ThemeSpec:
    theme_id: str
    name: str
    sector: str


THEMES: tuple[ThemeSpec, ...] = (
    ThemeSpec("ai_compute", "AI compute platforms", "technology"),
    ThemeSpec("hbm_memory", "HBM and memory cycle", "technology"),
    ThemeSpec("foundry_semicap", "Foundry and semiconductor policy", "technology"),
    ThemeSpec("ai_server_infrastructure", "AI server and data-center hardware", "technology"),
    ThemeSpec("data_center_power", "Data-center power and cooling", "utilities"),
    ThemeSpec("cybersecurity", "Enterprise cybersecurity", "technology"),
    ThemeSpec("defense_aerospace", "Defense and aerospace", "industrials"),
    ThemeSpec("energy_security", "Energy security and hydrocarbons", "energy"),
    ThemeSpec("clean_energy_grid", "Clean energy and grid transition", "utilities"),
    ThemeSpec("financial_market_infrastructure", "Financial and market infrastructure", "financials"),
    ThemeSpec("healthcare_policy", "Healthcare policy and managed care", "healthcare"),
    ThemeSpec("consumer_platforms", "Consumer platforms and ads", "communication_services"),
    ThemeSpec("industrial_automation", "Industrial automation and reshoring", "industrials"),
    ThemeSpec("crypto_infrastructure", "Crypto infrastructure and digital assets", "financials"),
    ThemeSpec("automobility_ev", "Automobility and EV transition", "consumer_discretionary"),
)
THEME_BY_ID = {theme.theme_id: theme for theme in THEMES}

# Static versioned exposure map (from symbol_theme_exposure.csv; pool names only).
THEME_EXPOSURE: dict[str, tuple[str, ...]] = {
    "AAPL": ("consumer_platforms", "ai_compute"),
    "AMD": ("ai_compute", "foundry_semicap"),
    "AMZN": ("ai_compute", "consumer_platforms"),
    "AVGO": ("ai_compute", "foundry_semicap"),
    "BA": ("defense_aerospace", "industrial_automation"),
    "COIN": ("crypto_infrastructure", "financial_market_infrastructure"),
    "CRWD": ("cybersecurity",),
    "CVX": ("energy_security",),
    "DELL": ("ai_server_infrastructure", "ai_compute"),
    "ENPH": ("clean_energy_grid",),
    "F": ("automobility_ev", "industrial_automation"),
    "GE": ("industrial_automation", "defense_aerospace"),
    "GOOGL": ("ai_compute", "consumer_platforms"),
    "INTC": ("foundry_semicap", "ai_compute"),
    "IONQ": ("ai_compute",),
    "JPM": ("financial_market_infrastructure",),
    "LMT": ("defense_aerospace",),
    "META": ("ai_compute", "consumer_platforms"),
    "MSFT": ("ai_compute", "cybersecurity"),
    "MSTR": ("crypto_infrastructure",),
    "MU": ("hbm_memory", "ai_compute"),
    "NEE": ("data_center_power", "clean_energy_grid"),
    "NOC": ("defense_aerospace",),
    "NVDA": ("ai_compute",),
    "OKLO": ("data_center_power", "clean_energy_grid"),
    "ORCL": ("ai_compute", "ai_server_infrastructure"),
    "PANW": ("cybersecurity",),
    "PLTR": ("ai_compute", "defense_aerospace"),
    "QCOM": ("ai_compute", "consumer_platforms"),
    "RBLX": ("consumer_platforms",),
    "RTX": ("defense_aerospace",),
    "SMCI": ("ai_server_infrastructure", "data_center_power"),
    "SMR": ("data_center_power", "clean_energy_grid"),
    "SOFI": ("financial_market_infrastructure",),
    "TSLA": ("automobility_ev", "ai_compute", "data_center_power"),
    "TSM": ("foundry_semicap", "ai_compute"),
    "UNH": ("healthcare_policy",),
    "VRT": ("data_center_power", "ai_server_infrastructure"),
    "XOM": ("energy_security",),
}
