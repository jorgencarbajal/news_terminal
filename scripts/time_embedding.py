import gzip
import json
import time
from pathlib import Path
from sentence_transformers import SentenceTransformer

RAW_DIR = Path("data/raw/alpaca/news/2024")
headlines = []

# decompress the gzips and load the headlines into the headlines list
for path in sorted(RAW_DIR.glob("*.json.gz")):
    day = json.load(gzip.open(path, "rt", encoding="utf-8"))
    for page in day["pages"]:
        for article in page["news"]:
            headlines.append(article["headline"])
    if len(headlines) >= 1000:
        break

# take only 1000
headlines = headlines[:1000]
print(f"{len(headlines)} headlines loaded")

model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
model.encode(headlines[:32])

start = time.perf_counter()

embeddings = model.encode(headlines, batch_size=32)

elapsed = time.perf_counter() - start

rate = len(headlines) / elapsed
print(f"{elapsed:.1f} s, {rate:.1f} headlines/s, full run ~{2_113_725 / rate / 3600:.1f} hours")
print(embeddings.shape)