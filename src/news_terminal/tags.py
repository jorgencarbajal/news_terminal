"""
For a market-wide fear/greed index those are mostly noise, so at query time you can leave them out with is_halt == False.
"""

import pandas as pd

# naming convention for the ruleset
TAG_VERSION = "rules_v1"
# we dont care about single company halts
HALT_PATTERN = r"^trading halt:|halted on (?:\w+ )?circuit breaker|halted,? news pending|\bshares\b.*\bhalted\b|\bshares resumed? trad"
# we also dont care about analyst rating, they are single company info
RATING_PATTERN = (
    r"price target|\bpt\b"
    r"|\b(?:maintains|reiterates|upgrades|downgrades|initiates coverage on|assumes coverage on)\b.*\b(?:buy|sell|hold|neutral|positive|negative|\w*weight|\w*perform)\b"
    r"|analyst ratings? for|top (?:upgrades|downgrades)"
)
# dont care about earnings
EARNINGS_PATTERN = (
    r"\beps\b|\bffo\b|financial results"
    r"|earnings (?:preview|scheduled|outlook|recap|call|report|beat|miss|date)|\bq[1-4]\b.{0,12}\bearnings\b"
    r"|\b(?:q[1-4]|fy ?\d*)(?: \d{4})? (?:adj\.? )?(?:sales|revenue|results|guidance|outlook)\b"
    r"|\b(?:reaffirms|raises|lowers|cuts|withdraws)\b.{0,30}\bguidance\b"
)
# same sentance shape, different company... remove
TEMPLATE_PATTERN = (
    r"stocks moving in|option alert|options activity|earnings scheduled for"
    r"|\b(?:gainers|losers)\b|52-week (?:highs|lows)|stocks to watch"
    r"|full earnings call transcript|invested in .* would be worth"
)
# author name for benzinga generated articles
TEMPLATE_AUTHOR = "Benzinga Insights"


def tag_articles(articles: pd.DataFrame) -> pd.DataFrame:
    """
    Function that takes the cleaned articles table (it needs the id, headline_norm and author columns) and returns a new DataFrame with id, one True/False column per tag, and tag_version.
    """
    text = articles["headline_norm"]

    tags = pd.DataFrame({"id": articles["id"]})
    tags["is_halt"] = text.str.contains(HALT_PATTERN)
    tags["is_rating"] = text.str.contains(RATING_PATTERN)
    tags["is_earnings"] = text.str.contains(EARNINGS_PATTERN)
    tags["is_template"] = text.str.contains(TEMPLATE_PATTERN) | (articles["author"] == TEMPLATE_AUTHOR)
    tags["tag_version"] = TAG_VERSION

    return tags