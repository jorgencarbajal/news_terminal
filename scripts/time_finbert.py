import gzip
import json
import time
from pathlib import Path
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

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
headlines = sorted(headlines, key=len)
print(f"{len(headlines)} headlines loaded")

# load the tokenizer and classifier
tokenizer = AutoTokenizer.from_pretrained("ProsusAI/finbert")
model = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert")
model.eval()
print(model.config.id2label)

BATCH_SIZE = 32

# with the model in inference mode to avoid the training bookeeping
with torch.inference_mode():
    # a warmup to allow PyTorch setup to happen before the clock starts
    warmup = tokenizer(headlines[:BATCH_SIZE], padding=True, truncation=True, return_tensors="pt")
    model(**warmup)
    start = time.perf_counter()

    for i in range(0, len(headlines), BATCH_SIZE):
        batch = headlines[i:i+BATCH_SIZE]
        inputs = tokenizer(batch, padding=True, truncation=True, return_tensors="pt")

        probs = torch.softmax(model(**inputs).logits, dim=1)

    elapsed = time.perf_counter() - start

# find out how long the run is going to take
rate = len(headlines) / elapsed
print(f"{elapsed:.1f} s, {rate:.1f} headlines/s, full run ~{2_113_725 / rate / 3600:.1f} hours")
print(batch[0], probs[0])