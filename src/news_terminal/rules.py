"""
Classifies raw news headlines into market-relevant metadata.

This module takes a headline and optional summary, applies local keyword rules, and returns a packaged Classification object with category, affected assets, risk score, noise score, and matched terms. The resulting metadata can be stored with each news item and later used by the dashboard for display, filtering, and sorting.

- normalize text
- choose category
- choose affected assets
- calculate risk score
- calculate noise score
- return Classification object
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re


# module-level constants
CATEGORY_RULES: dict[str, tuple[tuple[str, int], ...]] = {
    "geopolitical": (
        ("geopolitical", 4),
        ("border", 3),
        ("embassy", 3),
        ("evacuation", 3),
        ("ceasefire", 3),
        ("military", 3),
        ("conflict", 3),
        ("missile", 3),
        ("red sea", 2),
        ("port incident", 2),
        ("shipping insurance", 2),
        ("tensions", 2),
    ),
    "macro": (
        ("fed", 4),
        ("central bank", 4),
        ("inflation", 4),
        ("treasury", 3),
        ("yields", 3),
        ("dollar", 3),
        ("rate cuts", 3),
        ("consumer sentiment", 3),
        ("futures", 2),
        ("volatility", 2),
    ),
    "energy": (
        ("oil", 5),
        ("crude", 5),
        ("natural gas", 4),
        ("pipeline", 4),
        ("inventory", 3),
        ("opec", 3),
        ("refinery", 3),
        ("energy", 2),
        ("shipping disruption", 2),
    ),
    "banking/credit": (
        ("bank", 5),
        ("banks", 5),
        ("credit", 5),
        ("loan", 4),
        ("liquidity", 4),
        ("spreads", 4),
        ("lender", 3),
        ("deposit", 3),
        ("credit-loss", 3),
    ),
    "trade/sanctions": (
        ("sanctions", 5),
        ("tariff", 5),
        ("tariffs", 5),
        ("export", 4),
        ("imports", 4),
        ("trade talks", 4),
        ("restriction", 3),
        ("restrictions", 3),
        ("licenses", 3),
        ("controls", 3),
    ),
    "earnings/noise": (
        ("earnings", 5),
        ("quarterly", 4),
        ("guidance", 4),
        ("beats", 4),
        ("misses", 4),
        ("margin outlook", 4),
        ("revenue", 3),
        ("eps", 3),
        ("next quarter", 2),
    ),
    "company-specific": (
        ("company", 3),
        ("ceo", 3),
        ("announces", 3),
        ("provider", 2),
        ("retailer", 2),
        ("chipmaker", 2),
        ("semiconductor maker", 2),
    ),
}

CATEGORY_TIEBREAK = (
    "energy",
    "banking/credit",
    "trade/sanctions",
    "geopolitical",
    "macro",
    "earnings/noise",
    "company-specific",
)

CATEGORY_BASE_RISK = {
    "geopolitical": 65,
    "macro": 50,
    "energy": 55,
    "banking/credit": 62,
    "trade/sanctions": 58,
    "company-specific": 30,
    "earnings/noise": 20,
}

CATEGORY_BASE_NOISE = {
    "geopolitical": 18,
    "macro": 22,
    "energy": 20,
    "banking/credit": 18,
    "trade/sanctions": 20,
    "company-specific": 68,
    "earnings/noise": 84,
}

CATEGORY_DEFAULT_ASSETS = {
    "geopolitical": ("VIX", "gold", "USD"),
    "macro": ("SPY", "QQQ", "USD"),
    "energy": ("oil", "SPY", "VIX"),
    "banking/credit": ("SPY", "VIX", "sector ETFs"),
    "trade/sanctions": ("SPY", "QQQ", "USD"),
    "company-specific": ("sector ETFs",),
    "earnings/noise": ("sector ETFs",),
}

ASSET_RULES: dict[str, tuple[str, ...]] = {
    "SPY": ("spy", "stocks", "equity", "equities", "futures", "risk-off", "macro"),
    "QQQ": ("qqq", "tech", "chip", "semiconductor", "cloud", "growth stocks"),
    "VIX": (
        "vix",
        "volatility",
        "risk-off",
        "escalate",
        "escalation",
        "emergency",
        "tensions",
        "credit spreads",
    ),
    "oil": ("oil", "crude", "opec", "refinery", "pipeline", "energy shipping"),
    "gold": ("gold", "haven", "safe-haven", "border", "geopolitical"),
    "USD": ("usd", "dollar", "fed", "central bank", "rates", "yields", "treasury"),
    "sector ETFs": (
        "bank",
        "energy",
        "retailer",
        "semiconductor",
        "industrials",
        "metals",
        "cloud",
    ),
}

ASSET_ORDER = ("SPY", "QQQ", "VIX", "oil", "gold", "USD", "sector ETFs")

RISK_SIGNAL_RULES = (
    ("emergency", 14),
    ("escalate", 12),
    ("escalation", 12),
    ("evacuation", 12),
    ("sanctions", 10),
    ("shipping disruption", 10),
    ("hotter inflation", 10),
    ("credit-loss", 9),
    ("liquidity", 9),
    ("outage", 8),
    ("tensions", 8),
    ("risk-off", 8),
    ("spreads widen", 8),
    ("restriction", 6),
    ("tariff", 6),
)

NOISE_SIGNAL_RULES = (
    ("earnings", 18),
    ("quarterly", 12),
    ("guidance", 12),
    ("beats", 10),
    ("misses", 10),
    ("company", 8),
    ("announces", 8),
)


@dataclass(frozen=True)
class Classification:
    category: str
    affected_assets: list[str]
    risk_score: int
    noise_score: int
    matched_terms: list[str]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def classify_headline(headline: str, summary: str = "") -> Classification:
    """Classify one headline and optional summary using local keyword rules."""
    text = _normalize_text(f"{headline} {summary}")
    category, matched_terms = _classify_category(text)
    assets = _classify_assets(text, category)

    risk_score = _score_from_rules(
        text=text,
        base=CATEGORY_BASE_RISK[category],
        rules=RISK_SIGNAL_RULES,
        minimum=0,
        maximum=100,
    )
    noise_score = _score_from_rules(
        text=text,
        base=CATEGORY_BASE_NOISE[category],
        rules=NOISE_SIGNAL_RULES,
        minimum=0,
        maximum=100,
    )

    return Classification(
        category=category,
        affected_assets=assets,
        risk_score=risk_score,
        noise_score=noise_score,
        matched_terms=matched_terms,
    )


def _classify_category(text: str) -> tuple[str, list[str]]:
    category_scores: dict[str, int] = {}
    category_matches: dict[str, list[str]] = {}

    # score the categories
    for category, rules in CATEGORY_RULES.items():
        score = 0
        matched_terms: list[str] = []

        for term, weight in rules:
            if _has_term(text, term):
                score += weight
                matched_terms.append(term)

        category_scores[category] = score
        category_matches[category] = matched_terms

    # pick the best one
    best_category = max(
        CATEGORY_TIEBREAK,
        key=lambda category: (
            category_scores[category],
            -CATEGORY_TIEBREAK.index(category),
        ),
    )

    # if nothing matches the key words we have defined, default
    if category_scores[best_category] == 0:
        return "company-specific", []

    return best_category, category_matches[best_category]


def _classify_assets(text: str, category: str) -> list[str]:
    # adds default tickers based on the category
    assets = set(CATEGORY_DEFAULT_ASSETS[category])

    # we then use those assets and terms to further add more tickers
    for asset, terms in ASSET_RULES.items():
        if any(_has_term(text, term) for term in terms):
            assets.add(asset)

    return [asset for asset in ASSET_ORDER if asset in assets]


def _score_from_rules(
    text: str,
    base: int,
    rules: tuple[tuple[str, int], ...],
    minimum: int,
    maximum: int,
) -> int:
    adjustment = sum(weight for term, weight in rules if _has_term(text, term))
    return max(minimum, min(maximum, base + adjustment))


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _has_term(text: str, term: str) -> bool:
    normalized_term = _normalize_text(term)

    if not normalized_term:
        return False

    if re.search(r"[^a-z0-9\s]", normalized_term) or " " in normalized_term:
        return normalized_term in text

    return re.search(rf"\b{re.escape(normalized_term)}\b", text) is not None
