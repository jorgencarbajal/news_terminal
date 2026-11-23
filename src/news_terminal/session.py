"""
session.py takes every piece of headline data and assigns it to a specific session depending on its created time
"""
import exchange_calendars as xcals
import pandas as pd

# build the NYSE calendar
CALENDAR = xcals.get_calendar("XNYS", start="2014-12-01")
# index = trading session dates, value = that session's real close in UTC (early closes included)
CLOSES = CALENDAR.closes


def assign_session(created_at : pd.Series) -> pd.DatetimeIndex:
    """
    - input is a Series of UTC created_at timestamps, one per article
    - for each timestamp, find the position of the first close after it (exactly at the close -> next session)
    - (searchsorted: find indices where elements should be inserted to maintain order)
    - return the session date for each timestamp
    """
    positions = CLOSES.searchsorted(created_at, side="right")

    return CLOSES.index[positions]
