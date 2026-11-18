# Project Pitch: A News-Based Fear/Greed Index

**Question:** Does a fear/greed index built only from news headlines track or lead market fear (VIX)?

**Data:** Several years of historical financial headlines, plus VIX, SPY, and credit spreads for comparison.

**Method:**
1. Embed each headline and cluster each day's news into topics (BERTopic: UMAP + HDBSCAN).
2. Score each headline's sentiment with FinBERT.
3. Combine into a daily 0–100 fear/greed index, broken down by topic.
4. Test against VIX with Pearson correlation on daily changes: same day, and with news shifted 1–5 days earlier to see if news leads.

**Deliverable:** A website where you pick a day and see the fear/greed score, the day's topics, and a short summary of each.

**Evaluation:** Hypothesis test results, FinBERT vs. ~200 hand-labeled headlines, and whether known events (e.g., COVID crash, SVB collapse) show up as their own topics.
