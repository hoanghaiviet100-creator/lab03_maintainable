# Lab 7 — D.4 browser verification

Verified the UI and API from [main at `2eb8eff`](https://github.com/hoanghaiviet100-creator/lab03_maintainable/commit/2eb8eff), with Streamlit on loopback port 8507 and the API on port 8070. Used the offline stub model and a separate local SQLite database.

| D.4 scenario | Observed result |
|---|---|
| Click a sidebar example | Clicking the tuition example added the question to chat and returned `Your tuition is 9,450,000 VND.` |
| Ask about registering a thesis with 118 credits | The answer stated the 120-credit minimum and displayed `Sources: H26#5.3 — 5.3 Thesis registration`. |
| Ask for the capital of France | The assistant escalated to the Training Office, room I.101. |
| Press Enter with an empty input | The browser still displayed five chat messages. The API log showed no additional chat request. |
| Click 👍 on the tuition answer | The feedback API returned HTTP 201. The buttons for that answer disappeared and the UI displayed `✓ Thanks — feedback recorded.` |
| Stop the API and ask another question | After stopping the API, clicking the library example left the chat usable and displayed `Cannot reach the assistant. Is the backend running?` |

All six scenarios matched the expected behavior in D.4.
