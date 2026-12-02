# Lab 8 — Master Test Plan, Black-Box Specification & Threshold Simulation

> **Mục tiêu Session 08:** Hoàn thiện kế hoạch mô phỏng, đánh giá, kiểm thử (Black-Box, White-Box, Stress, AI Test Set, User Test) cho nguyên mẫu **FIT Study Assistant** để sẵn sàng chuyển hóa thành bộ unit test tự động hoàn chỉnh ở **Lab 9**.

---

## 1. Cầu nối Session 07 (Trang 32): Open the Black Box

### 1.1. Bước lõi được chọn (`RagAnswerer.answer` & `AssistantService.handle`)
Luồng xử lý câu hỏi quy chế/học phí từ người dùng đi qua bộ định tuyến tất định (`route`), kiểm tra riêng tư (`is_private_request`), truy xuất BM25 (`Index.search`) và lớp bảo vệ đầu ra LLM (`parse_draft` + `min_score`).

### 1.2. Records & Dữ liệu bỏ qua (Abstraction)
```text
Message   { text: str (1..2000), session_id: str (max 64) }
Hit       { chunk: Chunk(id, title, text), score: float }
Draft     { answer: str (<= 800), source_ids: list[str], confidence: 0..1, abstain: bool }
Response  { answer: str, intent: Intent, sources: list[Source],
            degraded: bool, escalate: bool, path: str, confidence: float? }

Rules     { min_score: 2.0, top_k: 3, llm_retries: 1,
            max_len: 2000, max_credits: 30, rate_limit_per_min: 30,
            credit_rate_vnd: 450000, retake_multiplier: 1.5 }

ignore: raw student name/phone, UI layout, browser viewport
```

### 1.3. Pseudocode kèm hằng số quy tắc
```text
function handle_query(msg, client_ip):
  if not rate_limiter.allow(client_ip, limit=30/min): return HTTP 429
  if len(msg.text.strip()) < 1 or len(msg.text.strip()) > 2000: return HTTP 422
  intent = route(msg.text, office_names)
  if intent == FEE:
    credits, retake = parse_credits(msg.text)
    if not (1 <= credits <= 30) or retake < 0: return InvalidRequest
    return tuition = credits * 450000 + retake * 450000 * 1.5
  if is_private_request(msg.text):
    return Response(path="abstain", escalate=False, intent=UNKNOWN)

  hits = index.search(msg.text, k=3)
  if empty(hits) or hits[0].score < 2.0:
    return Response(path="abstain", escalate=True, confidence=0.0)

  for attempt in 0..1:                  # retries = 1
    try raw = llm.complete(prompt(msg.text, hits))
        draft = parse_draft(raw, allowed_ids={h.id for h in hits})
        if draft.abstain: return Response(path="abstain", escalate=True)
        return Response(path="llm", sources=draft.source_ids, confidence=draft.confidence)
    except ProviderError: continue
  return Response(path="retrieval", degraded=True, sources=[hits[0]])
```

### 1.4. Trace Table (dữ liệu nhỏ)
| # | Input | Bước xử lý chính | Điều kiện số chạm tới | Output (`path`, `escalate`, `degraded`) |
|---|---|---|---|---|
| 1 | `"Can I register my thesis with 118 credits?"` | `route → RULE`, BM25 `hits[0]=H26#5.3` (`score >= 2.0`) | `score >= 2.0`, `source_ids ⊆ allowed_ids` | `path="llm"`, `sources=[H26#5.3]`, `escalate=False` |
| 2 | `"what is the capital of France"` | `route → RULE`, BM25 `hits = []` (hoặc `score < 2.0`) | `hits[0].score < 2.0` | `path="abstain"`, `escalate=True`, `confidence=0.0` |
| 3 | `"tuition for 31 credits"` | `route → FEE`, `parse_credits → (31, 0)` | `31 > max_credits (30)` | `InvalidRequest("Credits must be between 1 and 30.")` |
| 4 | `"I lost my student card"` + LLM `fail=True` | BM25 `hits[0]=S26#3`, retry 2 lần thất bại | `attempt in 0..1` đều `ProviderError` | `path="retrieval"`, `degraded=True`, `sources=[S26#3]` |

### 1.5. 3 Test mẫu nền tảng (Normal / Boundary / Error)
| Loại | Input | Kỳ vọng | Lỗi bắt được |
|---|---|---|---|
| Normal | `"tuition for 18 credits and 2 retake"` | `9,450,000 VND`, `intent=fee` | Sai công thức `retake_multiplier` |
| Boundary | `hits[0].score == 2.0` vs `1.999` | `2.0` đi tiếp tới LLM; `1.999` abstain | Viết nhầm `<` thành `<=` tại `min_score` |
| Error | `message = ""` hoặc `credits = 31` | 422 `invalid_request` / thông báo giới hạn `1..30` | Crash `ZeroDivision` hoặc chấp nhận input sai |

---

## 2. Kế hoạch phân công song song Lab 08 (7 Thành viên)

Thiết kế sao cho **6 thành viên (TV2–TV7) sở hữu các tập tin hoàn toàn tách biệt**, có thể tách nhánh từ `main` và làm **song song 100% không xung đột**:

| Thành viên | Vai trò / Phần Lab 08 (Page 37) | Issue | Nhánh làm việc | Tệp độc quyền sở hữu |
|---|---|---|---|---|
| **TV1 (`hoanghaiviet100-creator`)** *(Team Lead)* | Open-the-Black-Box Spec, Master Test Plan & RAG Threshold Simulation | [#57](https://github.com/hoanghaiviet100-creator/lab03_maintainable/issues/57) | `main` | `docs/lab8/test_plan.md`, `eval/simulate_threshold.py`, `tests/test_lab8_simulation.py` |
| **TV2 (`Pgkhiem31`)** | **Simulation:** Peak Load, `RateLimiter` & `WeatherClient` Cache What-If Model | [#58](https://github.com/hoanghaiviet100-creator/lab03_maintainable/issues/58) | `lab08/peak-load-simulation` | `scripts/simulate_traffic.py`, `tests/test_simulation_traffic.py`, `docs/lab8/simulation_report.md` |
| **TV3 (`dangquangminhkhtn`)** | **Evaluation:** `Criterion → Metric → Target → Evidence` & Weighted Decision Matrix | [#59](https://github.com/hoanghaiviet100-creator/lab03_maintainable/issues/59) | `lab08/evaluation-matrix` | `eval/evaluate_matrix.py`, `tests/test_eval_matrix.py`, `docs/lab8/evaluation_report.md` |
| **TV4 (`nhmduy2522-prog`)** | **AI Test Set:** Mở rộng `eval/cases.jsonl` lên ≥ 35 câu (`should refuse`) & Run-Twice Consistency | [#60](https://github.com/hoanghaiviet100-creator/lab03_maintainable/issues/60) | `lab08/ai-test-set` | `eval/cases.jsonl`, `eval/ai_consistency_check.py`, `docs/lab8/ai_test_report.md` |
| **TV5 (`hhhvd09-wq`)** | **Black-Box Tests:** Equivalence Classes, Boundary Values & Core Rules Unit Tests | [#61](https://github.com/hoanghaiviet100-creator/lab03_maintainable/issues/61) | `lab08/blackbox-boundary-tests` | `docs/lab8/blackbox_test_cases.md`, `tests/test_blackbox_boundaries.py` |
| **TV6 (`nguyenquangtruong893-a11y`)** | **User Test:** 3 Tasks × 5 Users Think-Aloud, Problem Log & E2E Task Tests | [#62](https://github.com/hoanghaiviet100-creator/lab03_maintainable/issues/62) | `lab08/user-testing` | `docs/lab8/user_test_report.md`, `tests/test_user_tasks_e2e.py` |
| **TV7 (`vien1611`)** | **White-Box, Stress & Security:** Branch Coverage, 1,000+ Req Stress & Appendix Security | [#63](https://github.com/hoanghaiviet100-creator/lab03_maintainable/issues/63) | `lab08/whitebox-stress-security` | `docs/lab8/whitebox_and_stress_report.md`, `tests/test_whitebox_and_stress.py` |

> **Liên kết sang Lab 9 (Page 37):** Toàn bộ các ca kiểm thử từ `tests/test_lab8_simulation.py`, `tests/test_simulation_traffic.py`, `tests/test_eval_matrix.py`, `tests/test_blackbox_boundaries.py`, `tests/test_user_tasks_e2e.py`, và `tests/test_whitebox_and_stress.py` hợp thành bộ hồi quy tự động chạy trực tiếp bằng `pytest` ở Lab 9.

---

## 3. Kết quả phần việc Team Lead — RAG Threshold Tradeoff Simulation (`eval/simulate_threshold.py`)

### 3.1. Mô hình & Giả định
- **Câu hỏi "What if?":** *Nếu thay đổi ngưỡng `retrieval_min_score` hoặc đổi bộ chỉ mục từ `bm25` sang `tfidf`, tỷ lệ **False Reject** (từ chối nhầm câu hợp lệ) và **False Accept** (trả lời bừa câu ngoài phạm vi/mơ hồ) biến thiên như thế nào?*
- **Giả định:** Dùng `StubLLM` tất định trên bộ tri thức `data/kb/*.md` và tập câu hỏi `eval/cases.jsonl` (hiện tại 25 câu: 18 câu cần trả lời, 7 câu cần từ chối). Khi chạy Monte Carlo (`drop_word_prob = 0.25`, `20` lần lặp, `seed = 42`), giả định người dùng có thể gõ thiếu từ khóa hoặc diễn đạt ngắn gọn.

### 3.2. Bảng quét ngưỡng thực nghiệm (Page 19)
Chạy `python eval/simulate_threshold.py`:

| Index | Threshold | Correct | Accuracy | False Rejects | False Accepts |
|---|---:|---:|---:|---:|---:|
| `bm25` | 0.50 | 18/25 | 72.0% | 0/18 (0.0%) | 2/7 (28.6%) |
| `bm25` | 1.00 | 18/25 | 72.0% | 0/18 (0.0%) | 2/7 (28.6%) |
| `bm25` | 1.50 | 18/25 | 72.0% | 0/18 (0.0%) | 2/7 (28.6%) |
| `bm25` | **2.00** *(mặc định)* | **18/25** | **72.0%** | **0/18 (0.0%)** | **2/7 (28.6%)** |
| `bm25` | 2.50 | 18/25 | 72.0% | 1/18 (5.6%) | 2/7 (28.6%) |
| `bm25` | 3.00 | 17/25 | 68.0% | 2/18 (11.1%) | 2/7 (28.6%) |
| `bm25` | 3.50 | 17/25 | 68.0% | 2/18 (11.1%) | 2/7 (28.6%) |
| `tfidf` | 0.05 | 18/25 | 72.0% | 0/18 (0.0%) | 2/7 (28.6%) |
| `tfidf` | **0.15** | **18/25** | **72.0%** | **0/18 (0.0%)** | **2/7 (28.6%)** |
| `tfidf` | 0.20 | 18/25 | 72.0% | 1/18 (5.6%) | 2/7 (28.6%) |
| `tfidf` | 0.50 | 14/25 | 56.0% | 6/18 (33.3%) | 1/7 (14.3%) |
| `tfidf` | 2.00 *(mặc định BM25)* | 9/25 | 36.0% | 12/18 (66.7%) | 0/7 (0.0%) |

**Kết quả Monte Carlo (`runs=20`, `drop_word_prob=0.25`, `bm25 min_score=2.0`):**
- `mean_accuracy`: **60.6%** (`min = 48.0%`, `max = 72.0%`)
- `mean_false_reject_rate`: **10.0%**

### 3.3. Ý nghĩa & Giới hạn của mô phỏng (Page 12)
- **Điều mô phỏng CHỈ RA ĐƯỢC:**
  1. Ngưỡng `min_score = 2.0` của `BM25Index` đang nằm đúng điểm tối ưu trước khi False Reject bắt đầu tăng (từ `2.5` trở lên mất câu hợp lệ).
  2. **Lỗi cấu hình tiềm ẩn:** Nếu chuyển `RETRIEVAL_KIND=tfidf` mà giữ nguyên `RETRIEVAL_MIN_SCORE=2.0`, độ tương đồng cosine nằm trong `[0, 1]` nên **66.7% (12/18)** câu hỏi hợp lệ bị từ chối nhầm! Do đó cần tách ngưỡng riêng cho `tfidf` (~`0.15`) nếu bật TF-IDF.
  3. Khi truy vấn người dùng bị mất ngẫu nhiên 25% từ khóa, độ chính xác dao động mạnh (`48%–72%`), chứng tỏ không thể dựa vào 1 lần chạy đẹp duy nhất.
- **Điều mô phỏng KHÔNG THỂ CHỈ RA:**
  1. Không thay thế được mô hình LLM thật (ví dụ `Ollama`/OpenAI): 2 ca False Accept (`E19`, `E20`) có điểm BM25 cao vì trùng từ khóa `"exam"`, nên chỉ chỉnh ngưỡng số học không lọc được mà cần LLM thật đánh giá ngữ cảnh để `abstain=true`.
  2. Không phản ánh các câu hỏi tiếng Việt hoặc thói quen tương tác thực tế của sinh viên trên UI (cần kết quả User Test của TV6).
