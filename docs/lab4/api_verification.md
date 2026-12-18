# Lab 4 — Swagger and curl evidence

Verified against the merged Lab 4 snapshot [`8b894c7`](https://github.com/hoanghaiviet100-creator/lab03_maintainable/commit/8b894c7), using the original `lab04/starter` checkout and a loopback API on port 8040.

## Swagger UI

Opened `/docs`, selected `POST /v1/chat`, and submitted `tuition for 18 credits and 2 retake` using **Try it out**. Swagger displayed HTTP **200** and `Your tuition is 9,450,000 VND.`

![Successful POST /v1/chat in Swagger UI](swagger-chat.jpg)

## curl smoke test

Ran `BASE=http://127.0.0.1:8040 bash api-tests/curl_tests.sh` from the original starter folder using a local test admin key.

| Check | Expected HTTP status | Observed |
|---|---:|---:|
| Health | 200 | 200 |
| Fee chat | 200 | 200 |
| Rule chat with a source | 200 | 200 |
| Empty chat message | 422 | 422 |
| Wrong message type | 422 | 422 |
| Create feedback | 201 | 201 |
| Out-of-range feedback rating | 422 | 422 |
| List feedback without a key | 401 | 401 |
| List feedback with a key | 200 | 200 |
| Weather | 200, or 503 if upstream unavailable | 200 |
| Unknown route | 404 | 404 |

All 11 observed statuses matched the script's expectations. The rule response included a thesis-registration source, and the authenticated feedback response included the feedback created in the same run.
