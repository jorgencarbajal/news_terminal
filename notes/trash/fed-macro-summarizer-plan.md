# Fed & Macro Summarizer — Project Plan

A local open-weight LLM that reads Fed communications and economic releases, writes a short summary, scores each one (hawkish/dovish, topics), and stores the results in Postgres. It runs on kepler and shows up on markets.jorgecarbajal.dev.

---

## Goal

- Learn how to self-host and serve an open-weight model.
- Add an LLM layer to the market aggregator so I don't have to read every Fed speech and release.
- Produce scored, timestamped data that can be used later as a feature in the SPY strategy.

## What it shows on a resume

- Self-hosted LLM inference (no paid API)
- Structured output: the model returns JSON that matches a schema
- A scheduled data pipeline (Python + systemd timers + Postgres)
- Evaluation: model output compared against my own hand labels, with a measured result

---

## How it works

```
collectors (systemd timers)
   -> raw documents into Postgres (with source timestamps)
   -> LLM worker picks up unprocessed rows
   -> local model server (Ollama or llama.cpp) returns JSON
   -> validate JSON -> write to analysis table
   -> website reads analysis table
```

### 1. Collectors (Python)
Pull new documents on a schedule and save the raw text.

Start with:
- FOMC statements and minutes (federalreserve.gov)
- Fed speeches (federalreserve.gov press releases and speeches feeds)
- Key releases: CPI and jobs report (BLS), GDP and PCE (BEA)

Later (phase 2):
- Media interview transcripts for the Fed chair and Treasury secretary

Rules:
- Store the source's publish time and the time I collected it, as separate columns, both in UTC.
- Store a hash of the text so the same document isn't processed twice.

### 2. Model server
- Run Ollama or llama.cpp's server on kepler as a systemd service.
- Start with an 8–14B instruct model at Q4. Try a few and pick the one that scores best in the evaluation step.
- Hardware: an 8–14B model at Q4 needs about 5–9 GB of memory plus room for context. A 12–16 GB GPU is enough. CPU-only works for testing but is slow.

### 3. LLM worker
- Finds documents that haven't been analyzed yet.
- Sends each one with a fixed prompt and a JSON schema.
- Validates the response (pydantic). If it's invalid, retry once, then mark it failed.
- Saves the model name, quantization, and prompt version with every result so results can be compared later.

Example output:

```json
{
  "summary": "Three to five sentences in plain English.",
  "stance_score": -1,
  "stance_reason": "One sentence on why.",
  "topics": ["inflation", "labor market", "rate path"],
  "mentions_rate_change": true,
  "confidence": 0.7
}
```

`stance_score` is an integer from -2 (very dovish) to +2 (very hawkish).

### 4. Database (Postgres)

| Table | What it holds |
|---|---|
| `documents` | id, source, title, url, published_at, collected_at, text, text_hash |
| `analyses` | id, document_id, model, quant, prompt_version, summary, stance_score, topics, raw_json, created_at |
| `labels` | document_id, my_stance_score, notes (hand labels for evaluation) |

### 5. Website
- A page on markets.jorgecarbajal.dev (behind the login) listing recent documents with the summary, score, and a link to the source.
- A simple chart of stance score over time.

---

## Evaluation (the part that makes it a real project)

1. Hand-label about 100 documents with my own stance score.
2. Run each candidate model/quant on the same 100.
3. Measure, for each one:
   - Agreement with my labels (exact match and within ±1)
   - Valid-JSON rate
   - Seconds per document and memory used
   - Consistency: run the same document twice and check whether the score changes
4. Pick a model based on the results, and write the results up in the README.

---

## Phases

| Phase | Deliverable |
|---|---|
| 1 | Model server running on kepler as a service; one test script returns valid JSON |
| 2 | Collectors for FOMC statements and Fed speeches saving to Postgres |
| 3 | LLM worker processing new documents automatically |
| 4 | Hand labels plus evaluation of 2–4 models; results in the README |
| 5 | Page on the website showing summaries and the score chart |
| 6 | Add economic releases, then interview transcripts |

---

## Resume bullet (fill in the real numbers)

> Built a self-hosted LLM pipeline that collects Fed communications and economic releases, returns schema-validated summaries and hawkish/dovish scores, and stores them in Postgres; evaluated N models against X hand-labeled documents, reaching Y% agreement within ±1 at Z sec/doc on a single consumer GPU.

---

## Notes and risks

- **Timestamps matter.** If these scores are later used as features in the SPY model, the publish time has to be accurate, or the backtest will use information before it existed.
- **Training-data leakage (for later).** A model may already "know" how past events turned out. If the scores are used in a backtest, test on documents published after the model's training cutoff.
- **Source terms.** Fed and government sources are public. Check the terms before storing full text from paid news sources.
- **Open question:** does kepler have a GPU, or a PCIe slot and a power supply that could take one?
