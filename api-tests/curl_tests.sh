#!/usr/bin/env bash
# Manual API test script. Start the server first:
#   uvicorn assistant_api.main:create_app --factory --reload
set -u
BASE="${BASE:-http://127.0.0.1:8000}"
ADMIN="${API_ADMIN_KEY:-change-me}"
hr() { echo; echo "== $1"; }
hr "health (expect 200)";              curl -s -w "  [%{http_code}]\n" "$BASE/health"
hr "chat fee (expect 200)"
CHAT_RESP="$(curl -s -w "\n%{http_code}" -X POST "$BASE/v1/chat" -H "Content-Type: application/json" -d '{"message":"tuition for 18 credits and 2 retake","session_id":"demo"}')"
CHAT_BODY="$(printf '%s\n' "$CHAT_RESP" | sed '$d')"
CHAT_CODE="$(printf '%s\n' "$CHAT_RESP" | tail -n 1)"
printf '%s  [%s]\n' "$CHAT_BODY" "$CHAT_CODE"
REQ_ID="$(printf '%s' "$CHAT_BODY" | sed -n 's/.*"request_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')"
REQ_ID="${REQ_ID:-missing-id}"
hr "chat rule with source (200)";      curl -s -w "  [%{http_code}]\n" -X POST "$BASE/v1/chat" -H "Content-Type: application/json" -d '{"message":"can I register my thesis with 118 credits"}'
hr "chat empty (expect 422)";          curl -s -w "  [%{http_code}]\n" -X POST "$BASE/v1/chat" -H "Content-Type: application/json" -d '{"message":""}'
hr "chat wrong type (expect 422)";     curl -s -w "  [%{http_code}]\n" -X POST "$BASE/v1/chat" -H "Content-Type: application/json" -d '{"message":123}'
hr "feedback (expect 201)";            curl -s -w "  [%{http_code}]\n" -X POST "$BASE/v1/feedback" -H "Content-Type: application/json" -d "{\"request_id\":\"$REQ_ID\",\"rating\":1,\"comment\":\"clear answer\"}"
hr "feedback bad rating (422)";        curl -s -w "  [%{http_code}]\n" -X POST "$BASE/v1/feedback" -H "Content-Type: application/json" -d "{\"request_id\":\"$REQ_ID\",\"rating\":7}"
hr "list feedback no key (401)";       curl -s -w "  [%{http_code}]\n" "$BASE/v1/feedback"
hr "list feedback with key (200)";     curl -s -w "  [%{http_code}]\n" -H "X-API-Key: $ADMIN" "$BASE/v1/feedback"
hr "weather (200, or 503 if down)";    curl -s -w "  [%{http_code}]\n" -m 10 "$BASE/v1/weather"
hr "unknown route (404)";              curl -s -w "  [%{http_code}]\n" "$BASE/v1/nope"
