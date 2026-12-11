# Lab 9 homework — simulate a failed release

1. Create a branch `test/failed-release`.
2. Break something on purpose (choose one):
   - change an expected value in a test so it fails, or
   - put a wrong type in `.env.example` and a test that loads it, or
   - add a ruff error (an unused import).
3. Open a pull request. Watch GitHub Actions.

| Question | Your answer |
|---|---|
| Which job failed? At which step? | |
| Paste the key error line from the log | |
| Did the `docker` job run? Why / why not? | |
| Could this change be merged with branch protection on? | |
| How did you fix it (commit link)? | |

Screenshot of the red run and of the green run after the fix.
