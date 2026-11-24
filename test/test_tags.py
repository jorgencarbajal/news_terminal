import pandas as pd
from news_terminal.normalize import normalize_text
from news_terminal.tags import TAG_VERSION, tag_articles


def tag(headline: str, author: str = "Benzinga Newsdesk") -> pd.Series:
    """
    helper that tags one headline and returns its row of tags
    """
    articles = pd.DataFrame({"id": [1], "headline_norm": [normalize_text(headline)], "author": [author]})
    return tag_articles(articles).iloc[0]


def test_halt():
    """
    - exchange notices and single-stock halts are tagged
    """
    assert tag("Trading Halt: Halted at 7:50:00 p.m. ET - Trading Halt: Halt News Pending")["is_halt"]
    assert tag("Akerna Shares Halted On Circuit Breaker, Up 23%")["is_halt"]
    assert tag("Genius Group Shares Halted, News Pending")["is_halt"]
    assert tag("CBDMD Shares Resume Trade")["is_halt"]


def test_halt_traps():
    """
    - market-wide halts and the word "halts" in other news are not tagged
    """
    assert not tag("Stocks Halted On First Market-Wide Circuit Breaker")["is_halt"]
    assert not tag("S&P 500 Futures Halted, Limit Down, For 15 Minutes")["is_halt"]
    assert not tag("Johnson & Johnson Halts Production Of Its COVID-19 Vaccine")["is_halt"]


def test_rating():
    """
    - the three common rating formats are tagged
    """
    assert tag("Mizuho Maintains Outperform on Churchill Downs, Raises Price Target to $136")["is_rating"]
    assert tag("JP Morgan Downgrades Dominion Energy to Neutral")["is_rating"]
    assert tag("Barclays Maintains Equal-Weight on U.S. Bancorp")["is_rating"]
    assert tag("Analyst Ratings for Deere")["is_rating"]


def test_rating_traps():
    """
    - "upgrade" outside an analyst rating is not tagged
    """
    assert not tag("GE Signs Agreement With PGE To Upgrade Generator And Steam Turbine Assets")["is_rating"]
    assert not tag("Musk Upgrades 'System' For Interview With Robert Kennedy Jr")["is_rating"]


def test_earnings():
    """
    - report numbers, earnings phrases and guidance changes are tagged
    """
    assert tag("Informatica Q2 Adj. EPS $0.18 Misses $0.21 Estimate")["is_earnings"]
    assert tag("Correction: Keysight Sees Q4 Revenue $1.29B-$1.31B vs $1.39B Est.")["is_earnings"]
    assert tag("Recap: Catalent Q1 Earnings")["is_earnings"]
    assert tag("Akorn Reaffirms FY 2016 Guidance")["is_earnings"]


def test_earnings_traps():
    """
    - market wraps that mention earnings and Fed guidance are not tagged
    """
    assert not tag("S&P 500 Edges Higher Ahead Of Big Earnings, Market Volatility Decreases")["is_earnings"]
    assert not tag("Fed Maintains Forward Guidance As Inflation Cools")["is_earnings"]


def test_template():
    """
    - template headlines are tagged by pattern, Benzinga Insights by author
    """
    assert tag("3 Utilities Stocks Moving In Thursday's Pre-Market Session")["is_template"]
    assert tag("Lucid Gr Option Alert: Oct 14 $15.5 Calls Sweep (4) Near The Ask")["is_template"]
    assert tag("Earnings Outlook For Texas Instruments", author="Benzinga Insights")["is_template"]
    assert not tag("Earnings Outlook For Texas Instruments")["is_template"]


def test_tag_version():
    """
    - every row records the rules that made it
    """
    assert tag("Fed Cuts Rates")["tag_version"] == TAG_VERSION
