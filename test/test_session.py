import pandas as pd
from news_terminal.session import assign_session


def to_utc(times: list[str]) -> pd.Series:
    """
    helper that turns a list of strings into a pandas series of UTC timestamps
    """
    return pd.to_datetime(pd.Series(times), utc=True)


def test_normal_close():
    """
    - 4 pm ET close (21:00 UTC): one second before stays, one second after moves on
    - next session is Fri because Thu is Thanksgiving
    """
    result = assign_session(to_utc(["2025-11-26T20:59:59Z", "2025-11-26T21:00:01Z"]))
    assert list(result) == [pd.Timestamp("2025-11-26"), pd.Timestamp("2025-11-28")]


def test_early_close():
    """
    - day after Thanksgiving closes at 1 pm ET (18:00 UTC), not 4 pm
    """
    result = assign_session(to_utc(["2025-11-28T17:59:59Z", "2025-11-28T18:00:01Z"]))
    assert list(result) == [pd.Timestamp("2025-11-28"), pd.Timestamp("2025-12-01")]


def test_exactly_at_close():
    """
    - an article stamped exactly at the close goes to the next session
    """
    result = assign_session(to_utc(["2025-11-26T21:00:00Z"]))
    assert list(result) == [pd.Timestamp("2025-11-28")]


def test_weekend():
    """
    - Saturday and Sunday news rolls into Monday
    """
    result = assign_session(to_utc(["2025-11-29T12:00:00Z", "2025-11-30T12:00:00Z"]))
    assert list(result) == [pd.Timestamp("2025-12-01"), pd.Timestamp("2025-12-01")]


def test_holiday():
    """
    - July 4 (Fri) news rolls into Mon July 7
    """
    result = assign_session(to_utc(["2025-07-04T15:00:00Z"]))
    assert list(result) == [pd.Timestamp("2025-07-07")]


def test_special_closure():
    """
    - 2025-01-09 (national day of mourning) was closed, so its news rolls into Jan 10
    """
    result = assign_session(to_utc(["2025-01-09T15:00:00Z"]))
    assert list(result) == [pd.Timestamp("2025-01-10")]


def test_dst():
    """
    - after clocks spring forward, 4 pm ET is 20:00 UTC instead of 21:00
    """
    result = assign_session(to_utc(["2025-03-10T19:59:59Z", "2025-03-10T20:00:01Z"]))
    assert list(result) == [pd.Timestamp("2025-03-10"), pd.Timestamp("2025-03-11")]


def test_first_day_of_data():
    """
    - data starts 2015-01-01 (holiday), so it rolls into the first session, 2015-01-02
    """
    result = assign_session(to_utc(["2015-01-01T03:00:00Z"]))
    assert list(result) == [pd.Timestamp("2015-01-02")]
