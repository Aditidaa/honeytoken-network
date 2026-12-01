# Human naturalness study

The study is built into the app. No spreadsheet or form is needed.

1. Start the dashboard (`python run.py`) and press **Load demo case** (or issue your own document to at least two recipients).
2. Open **Human study** in the dashboard. Share the participant link (`http://<your-computer-ip>:8000/study`) with at least 20 people on the same network. Start the server with `HOST=0.0.0.0 python run.py` so others can reach it.
3. Each person answers five rounds: which of two passages reads more naturally (or no difference), whether the meaning differs, and any word that felt odd.
4. The dashboard shows the counts, an exact two-sided binomial p-value on how often copy A beat copy B, and the share who saw a meaning difference.

How to read it: a p-value above 0.05 and under 5% reporting a meaning difference supports the claim that the copies read equally naturally. Remove any flagged odd words from `htn/lexicon.py` and re-run.

The participant page is public to anyone who can reach the server, so run the study on a trusted network and stop the server afterwards.
