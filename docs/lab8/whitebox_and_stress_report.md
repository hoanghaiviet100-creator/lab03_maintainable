## 1. Phạm vi & Mục tiêu

Báo cáo tổng hợp kết quả kiểm thử **White-Box Branch Testing**, **Stress Testing** và **Security Testing** cho hệ thống **FIT Study Assistant** trên 5 module lõi được phân công (`src/assistant_api/main.py`, `src/assistant_api/ratelimit.py`, `src/assistant_api/weather.py`, `src/assistant_core/rag/answerer.py`, `src/assistant_core/guard.py`) cùng các lớp bảo vệ dữ liệu & cấu hình liên quan (`db.py`, `config.py`, `tools.py`).

Toàn bộ ca kiểm thử được hiện thực hóa tại `tests/test_whitebox_and_stress.py` để tích hợp vào bộ hồi quy tự động ở Lab 9.

---

## 2. White-Box Branch Testing Matrix (Slide 31–32)

### 2.1. `src/assistant_api/main.py` — API Handlers & Error Handlers (`422`, `401`, `404`, `429`, `503`)

| Vị trí dòng | Nhánh điều kiện (`if` / `try-except`) | Nhánh được phủ | Kết quả kỳ vọng | Test function |
|---|---|---|---|---|
| L36–39 | `if repo is None:` | `True` (tạo SQLite in-memory + `init_db`) / `False` (inject `repo`) | Khởi tạo `Repository` mặc định không lỗi | `test_wb_main_create_app_default_repo_in_memory` |
| L48–52 | `RequestValidationError` (`loc[1:] or "body"`) | Field `message` rỗng; body thiếu hoàn toàn (`loc[1:] == ()` → `"body"`); JSON hỏng | HTTP `422`, `error.code == "invalid_request"` | `test_wb_main_422_field_error_and_body_fallback` |
| L58–60 | `if not settings.api_admin_key or x_api_key != settings.api_admin_key:` | Thiếu header; sai key; `api_admin_key=None` (fail-closed); đúng key | HTTP `401` (`missing_or_invalid_api_key`) / `200` | `test_wb_main_401_missing_wrong_and_unset_admin_key` |
| L73–75 | `client = request.client.host if ...` & `if not limiter.allow(client):` | Cho phép (`False` branch) → vượt ngưỡng (`True` branch) | HTTP `429` (`too_many_requests`) | `test_wb_main_429_rate_limit_and_chat_metadata_branches` |
| L83–84 | `topic=resp.sources[0].id if resp.sources else None`, `resolved=resp.intent.value != "unknown"` | Có source (`rule`) & không có source (`unknown`, `unresolved=1`) | Thống kê `/v1/stats/intents` ghi nhận đúng | `test_wb_main_429_rate_limit_and_chat_metadata_branches` |
| L99–100 | `if saved is None:` (`POST /v1/feedback`) | `request_id` không tồn tại | HTTP `404` (`unknown_request_id`) | `test_wb_main_404_feedback_unknown_request_id` |
| L119–122 | `try: weather.current() except ExternalServiceError:` | Upstream timeout và không có cache | HTTP `503` (`weather_service_unavailable`) | `test_wb_main_503_weather_unavailable` |

### 2.2. `src/assistant_api/ratelimit.py` — Sliding Window Rate Limiter

| Vị trí dòng | Nhánh điều kiện | Nhánh được phủ | Kết quả kỳ vọng | Test function |
|---|---|---|---|---|
| L18–19 | `if len(q) >= self.per_minute:` với `per_minute=0` | Chặn ngay từ lần gọi đầu tiên | `allow()` trả về `False` | `test_wb_ratelimit_zero_per_minute_blocks_all` |
| L15, L18 | `self._hits[key]` tách theo từng `key` | `"ip-a"` hết quota nhưng `"ip-b"` vẫn độc lập | `"ip-a"` → `False`, `"ip-b"` → `True` | `test_wb_ratelimit_isolates_keys_per_client` |
| L16–17 | `while q and now - q[0] > 60:` | Biên `now - q[0] == 60.0` (chưa pop) vs `60.01` (pop hết) | `60.0s` → `False`; `60.01s` → `True` | `test_wb_ratelimit_sliding_60s_window_exact_boundary` |

### 2.3. `src/assistant_api/weather.py` — Cache, Retries & Malformed JSON Handling

| Vị trí dòng | Nhánh điều kiện | Nhánh được phủ | Kết quả kỳ vọng | Test function |
|---|---|---|---|---|
| L54–55, L66 | `if self._cache and ... < cache_ttl_s:` & `WMO.get(code, f"code {code}")` | Cache hit (bỏ qua HTTP); mã thời tiết lạ `999` | Gọi HTTP 1 lần; `description == "code 999"` | `test_wb_weather_fresh_cache_skips_network_and_unknown_wmo_code` |
| L58–74, L77 | `for attempt in range(retries + 1)` & `raise ExternalServiceError` | Hết 3 lần thử (`retries=2`) khi cache rỗng | Ném `ExternalServiceError` | `test_wb_weather_retries_exhausted_with_empty_cache_raises` |
| L58–70 | Thử lại thành công ở lần 2 | Lần 1 HTTP `500`, lần 2 HTTP `200` | Trả về `Weather(stale=False)` sau 2 calls | `test_wb_weather_retries_recover_on_second_attempt` |
| L75–76 | `if self._cache:` sau khi retry thất bại | Cache hết TTL (`cache_ttl_s=0`), upstream trả `503` | Trả về dữ liệu cũ với `stale=True` | `test_wb_weather_retries_exhausted_returns_stale_cache` |
| L71–74 | `except (httpx.HTTPError, KeyError, ValueError)` | `{}` (thiếu `"current"`), thiếu trường con (`KeyError`), HTML không phải JSON (`ValueError`) | Retry hết rồi ném `ExternalServiceError` với `__cause__` đúng loại | `test_wb_weather_malformed_json_keyerror_and_valueerror` |

### 2.4. `src/assistant_core/rag/answerer.py` — RAG Guardrails, Tool Calling & Fallback

| Vị trí dòng | Nhánh điều kiện | Nhánh được phủ | Kết quả kỳ vọng | Test function |
|---|---|---|---|---|
| L42–49 | `if not hits or hits[0].score < self.min_score:` | `hits` rỗng (`"zzzzqqqqxxxx"`) và `score < min_score` (`min_score=999.0`) | `path="abstain"`, `escalate=True`, `llm_calls == 0` | `test_wb_answerer_empty_hits_and_low_score_abstain_without_calling_llm` |
| L52–59 | `if self.llm is None:` | Chế độ retrieval-only baseline | `path="retrieval"`, `degraded=False`, `confidence=None` | `test_wb_answerer_llm_none_retrieval_only_baseline` |
| L64–68 | `try: tool_runner(raw) except InvalidRequest:` | LLM gọi tool `calc_fee` với `credits=99` | `path="tool"`, `intent=FEE`, `degraded=True` | `test_wb_answerer_tool_runner_invalid_request_returns_degraded_fee` |
| L69–71 | `if result is not None:` (`False` branch → `parse_draft`) | `tool_runner` trả `None` cho JSON trả lời thông thường | Đi tiếp vào `parse_draft`, `path="llm"` | `test_wb_answerer_tool_runner_none_continues_to_parse_draft` |
| L72–79 | `if draft.abstain:` | LLM trả `{"abstain": true, "confidence": 0.2}` | `path="abstain"`, `intent=UNKNOWN`, `escalate=True` | `test_wb_answerer_draft_abstain_true_escalates` |
| L61, L87–95 | `except ProviderError:` retry 1 lần rồi fallback | Lần 1 lỗi → lần 2 thành công; lỗi cả 2 lần (`retries=1`) | Thành công ở lần 2 (`degraded=False`) hoặc fallback `path="retrieval"`, `degraded=True` | `test_wb_answerer_llm_retries_once_then_succeeds_vs_falls_back` |

### 2.5. `src/assistant_core/guard.py` — Privacy Patterns & 8-digit Student ID

| Vị trí dòng | Mẫu / Nhánh kiểm tra | Ca kiểm thử | Kết quả kỳ vọng | Test function |
|---|---|---|---|---|
| L7–10 | 3 mẫu hỏi thông tin bạn học (`friend`, `classmate`, `roommate`, `another/other student`) | Cả 3 mẫu + viết hoa/thường (`MY CLASSMATE'S ADDRESS`) | `is_private_request() == True` | `test_wb_guard_all_pii_patterns_and_8_digit_mssv_boundaries` |
| L11 | `\b\d{8}\b` (MSSV đúng 8 chữ số) | `22127001` (`True`) vs 7 số `2212700` (`False`) vs 9 số `221270019` (`False`) vs `118`/`450000` (`False`) | Khớp chính xác biên 8 chữ số | `test_wb_guard_all_pii_patterns_and_8_digit_mssv_boundaries` |
| `service.py` L76–77 | Chặn ở `AssistantService._rule` trước RAG | `"What is the GPA of 22127001?"` | Trả `PRIVATE_REPLY`, `path="abstain"`, `escalate=False` | `test_wb_guard_service_blocks_private_query_before_rag` |

---

## 3. Stress Testing Benchmark Report (Slide 23, 26, 30)

Đo thực tế trên môi trường local (MacBook Apple Silicon, Python 3.12.4, SQLite in-memory `StaticPool`, `StubLLM` tất định):

| Workload | Số lượt gọi | Tổng thời gian | Avg (ms) | p50 (ms) | p95 (ms) | Throughput | Mục tiêu | Kết quả |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `BM25Index.search(k=3)` | 1,200 | **8.78 ms** | 0.0073 | 0.0078 | 0.0093 | 136,677 ops/s | `< 1,000 ms` | **PASS** |
| `RateLimiter.allow()` (100 clients) | 5,000 | **1.18 ms** | 0.0002 | 0.0002 | 0.0003 | 4,237,328 ops/s | `< 1,000 ms` | **PASS** |
| `AssistantService.handle()` (full core + RAG) | 1,000 | **16.86 ms** | 0.0169 | 0.0055 | 0.0434 | 59,327 ops/s | `< 1,000 ms` | **PASS** |
| `TestClient` burst (`150 POST /v1/chat` + `50 GET`) | 200 | **177.93 ms** | 0.8897 | 0.8722 | 1.0120 | 1,124 req/s | Không lỗi / không treo | **PASS** |

**Kiểm tra bảo vệ chống ngập lụt (Single-IP Flood Protection):**
- Gửi burst `200` request liên tiếp từ 1 IP vào `POST /v1/chat` với `rate_limit_per_min=20`:
  - **20 request đầu:** HTTP `200`, ghi đúng 20 bản ghi vào DB.
  - **180 request sau:** Bị chặn tức thì bằng HTTP `429` (`Too many requests`), không đi xuống `AssistantService` và không ghi thêm vào DB.

---

## 4. Security Testing & Appendix Checklist (Slide 12, 40)

| Nhóm kiểm tra (Appendix p.40) | Vector tấn công / Kịch bản | Cơ chế phòng thủ của hệ thống | Hàm test kiểm chứng | Trạng thái |
|---|---|---|---|---|
| **Broken Access Control (A01)** | Gọi `GET /v1/feedback`, `GET /v1/stats/intents` thiếu `X-API-Key`, sai key, phân biệt hoa-thường, hoặc key có payload SQLi | `require_admin()` kiểm tra khớp chính xác `settings.api_admin_key` (fail-closed khi `None`) → `401` | `test_sec_admin_endpoints_reject_missing_invalid_and_sqli_api_key` | **PASS** |
| **SQL Injection & Privacy Persistence (A03)** | Chèn `"'; DROP TABLE interaction; --"`, `"' OR 1=1 --"`, `"UNION SELECT ..."` vào `message`, `session_id`, `comment`, `request_id` | SQLModel/SQLAlchemy dùng parameterized queries; bảng `interaction` không có cột `message`; `session_id` băm SHA-256 + salt | `test_sec_sqli_payloads_in_chat_and_feedback_parameterized_safe` | **PASS** |
| **Input Bounds & Fee Manipulation** | Chuỗi rỗng `""`, `2001` ký tự, `session_id` > 64 ký tự, `rating=5`, `comment` > 500 ký tự; học phí `0` hoặc `999` tín chỉ | Pydantic `min_length`/`max_length`/`ge`/`le` → `422`; `tuition()` kiểm tra `1 <= credits <= 30` | `test_sec_input_validation_oversized_empty_and_fee_manipulation` | **PASS** |
| **Sensitive Data Exposure (PII / MSSV)** | Hỏi điểm/SĐT bạn học (`another student`, `my friend's grade`, `22127001`) qua `POST /v1/chat` | `guard.is_private_request()` chặn trước khi gọi RAG/LLM, trả `PRIVATE_REPLY`, `sources=[]` | `test_sec_pii_guard_blocks_peer_records_and_mssv_over_http` | **PASS** |
| **Secret Leakage in `repr()` / Logs** | In `repr(settings)`/`str(settings)` và bật `logging.DEBUG` khi gửi request kèm `X-API-Key`, `llm_api_key`, `session_salt` | `Field(repr=False)` cho 3 khóa bí mật trong `Settings`; router/logger không ghi header hay secret | `test_sec_settings_repr_str_and_logs_never_leak_secrets` | **PASS** |
| **Error & Stacktrace Suppression** | Kích hoạt lỗi `401`, `404`, `422`, `429`, `503` và ngoại lệ nội bộ `RuntimeError` chưa bắt (`500`) | Exception handlers trả JSON chuẩn `{"error": {"code", "message"}}`; không lộ `Traceback`, đường dẫn file hay tên module | `test_sec_error_responses_never_leak_stacktrace_or_internal_paths` | **PASS** |

### Ghi nhận phát hiện bảo mật khi kiểm thử (Security Finding cho Lab 9)
- Khi kiểm tra `"tuition for -5 credits"` và `"tuition for 10 credits and -3 retake"` qua `POST /v1/chat`: hàm `tuition()` đã chặn số âm bằng `InvalidRequest`, **nhưng** hàm `parse_credits()` trong `src/assistant_core/tools.py` dùng regex `r"\d+"` nên làm rơi dấu `-` (chuyển `"-5"` thành `5` và trả `2,250,000 VND` thay vì báo lỗi như ca `X03` trên Slide 16).
- Đã giữ nguyên `src/` theo phân công file độc quyền của Lab 8, đồng thời ghi nhận để team bổ sung kiểm tra số âm ở `parse_credits()` trong Lab 9.

---

## 5. Lệnh tự kiểm thử & Kết quả (Self-Check)

```bash
# 1. Chạy bộ white-box, stress & security tests
.venv/bin/pytest -q tests/test_whitebox_and_stress.py
# -> 51 passed, 1 warning in 0.75s

# 2. Kiểm tra lint theo chuẩn pyproject.toml (E, F, I, B, UP, BLE)
.venv/bin/ruff check tests/test_whitebox_and_stress.py
# -> All checks passed!

# 3. Kiểm tra hồi quy toàn bộ test suite của repo
.venv/bin/pytest -q
# -> 115 passed, 1 warning in 2.63s
```
