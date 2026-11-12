# A News-Based Fear/Greed Index

Does a fear/greed index built only from news headlines track or lead market fear (VIX)?

Data: Several years of historical financial headlines, plus VIX, SPY.

1. Embed each headline and cluster each day's news into topics (BERTopic: UMAP + HDBSCAN).
2. Score each headline's sentiment with FinBERT.
3. Combine into a daily 0–100 fear/greed index, broken down by topic.
4. Test against VIX with Pearson correlation on daily changes

A website where you pick a day and see the fear/greed score, the day's topics, and a short summary of each.