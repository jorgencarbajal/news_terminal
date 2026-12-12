"""
The standard Record every source adapter produces.
Input: one item's fields (headline, dates, body, tags...); output: a Record with its text_hash filled in.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import datetime

@dataclass
class Record:
    """One article or post in the standard format every source adapter produces."""
    source: str
    source_id: str
    url: str
    headline: str
    published_at: datetime
    collected_at: datetime

    # optional
    body: str = ""
    summary: str = ""
    author: str = ""
    tickers: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    text_hash: str = field(init=False)

    def __post_init__(self):
        text = self.headline + "\n" + self.body
        self.text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()