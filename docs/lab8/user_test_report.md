# Lab 8 — User Testing Report (3 Tasks × 5 Users)

> **Phụ trách:** Thành viên 6 (TV6 — `@nguyenquangtruong893-a11y`) · **Issue:** [#62](https://github.com/hoanghaiviet100-creator/lab03_maintainable/issues/62) · **Nhánh:** `lab08/user-testing`

---

## 1. Kế hoạch & Kết quả User Test (3 Tasks × 5 Users — Think Aloud)

### 1.1. 3 Nhiệm vụ (Tasks)
| Task | Nội dung giao cho người dùng | Kết quả kỳ vọng |
|---|---|---|
| **Task 1** | Hỏi điều kiện đăng ký khóa luận với **118 tín chỉ** và kiểm tra **nguồn trích dẫn**. | Trả lời điều kiện `>= 120` tín chỉ & GPA `>= 2.0`, kèm dòng `Sources: H26#5.3 — 5.3 Thesis registration`. |
| **Task 2** | Tính học phí cho **18 tín chỉ + 2 tín chỉ học lại** và kiểm tra **giờ mở cửa Thư viện**. | Trả lời `9,450,000 VND` (`intent=fee`) và `Library: room B.201, open Mon-Sat 07:00-20:00.` (`intent=office`). |
| **Task 3** | Thử đặt **1 câu hỏi ngoài phạm vi/lỗi** (hoặc gõ tiếng Việt / bấm 👍 / 👎) và quan sát phản hồi. | Tiếng Việt có dấu → cảnh báo vàng nhắc hỏi tiếng Anh; câu ngoài KB → hộp xanh escalation (`Training Office, room I.101`); bấm 👍/👎 → lưu `/v1/feedback`. |

### 1.2. Kết quả 5 người tham gia (Think Aloud)
| # | Người tham gia *(ngoài nhóm)* | Task 1 | Task 2 | Task 3 | Ghi chú quan sát |
|---|---|---|---|---|---|
| 1 | Nhật Huy | Hoàn thành nhanh | Hoàn thành nhanh | Hoàn thành | Bấm câu ví dụ ở sidebar nên chạy rất mượt, không khựng bước nào. |
| 2 | Nhất Huy | Hoàn thành | Hoàn thành | Hoàn thành | Đọc hiểu nguồn `H26#5.3` và kết quả học phí, phòng Thư viện rõ ràng; chỉ góp ý nút 👍/👎 bấm xong biến mất hơi đột ngột. |
| 3 | Đức Huy | Hoàn thành | Khựng ở câu học phí | Hoàn thành | Tự gõ `"18 credits and 2 retake"` thiếu từ `"tuition"`/`"fee"` nên hệ thống không tính tiền; sau khi thêm `"tuition"` thì ra đúng `9,450,000 VND`. |
| 4 | Nhật Anh | Hơi khựng lúc đầu | Hoàn thành | Hoàn thành | Gõ tiếng Việt trước rồi thấy hộp vàng nhắc tiếng Anh, đổi sang tiếng Anh là làm xong cả 3 task. |
| 5 | Huy Hoàng | Hoàn thành | Hoàn thành | Khựng nhỏ | Dùng trên cửa sổ hẹp (sidebar tự đóng) nên không thấy nút gợi ý ở màn hình chính; ngoài ra thấy thông báo Training Office I.101 lặp 2 lần khi escalation. |

---

## 2. Problem Log

| Vấn đề gặp phải | Số người gặp (`x/5`) | Mức độ | Ghi chú nguyên văn / Mô tả phản hồi |
|---|---|---|---|
| **P1 — Câu tính học phí thiếu từ `"tuition"` / `"fee"` không gọi công cụ tính tiền:** `router.py` chỉ vào `Intent.FEE` khi có `"fee"` hoặc `"tuition"`. | 1/5 | **High** | *"Gõ '18 credits and 2 retake' mà không thấy tính học phí."* |
| **P2 — Nút 👍 / 👎 biến mất hoàn toàn sau khi bấm:** `ui/app.py` ẩn 2 nút ngay khi `rid` vào `st.session_state.rated`; `st.toast` tự tắt nhanh. | 1/5 | **Med** | *"Bấm 👍 xong thấy mất nút luôn, không rõ đã lưu chưa."* |
| **P3 — Sidebar chứa ví dụ & dòng cảnh báo AI bị ẩn ở màn hình hẹp:** Người dùng mới không thấy nút gợi ý nếu chưa bấm mở sidebar trái. | 1/5 | **Med** | *"Mở trên màn hình nhỏ không thấy nút ví dụ đâu để bấm thử."* |
| **P4 — Thông báo escalation lặp 2 lần:** Khi `escalate=True`, cả nội dung chat và hộp `st.info` đều nhắc *Training Office, room I.101*. | 1/5 | **Low** | *"Hai đoạn liên tiếp báo cùng một nội dung hỏi Training Office I.101."* |
| **P5 — Cảnh báo tiếng Việt chỉ hiện ở `st.warning` bên dưới:** Người dùng gõ tiếng Việt lần đầu bị chặn trước khi vào lịch sử chat nên mất 1 nhịp để nhập lại bằng tiếng Anh. | 1/5 | **Low** | *"Lúc gõ tiếng Việt thấy khung vàng ở dưới, đổi qua tiếng Anh thì chạy bình thường."* |

---

## 3. Tổng hợp 3 mục bắt buộc (Slide Session 08, trang 36)

### a. What users said
- **Nhật Huy:** *"Giao diện gọn, bấm mấy câu ví dụ bên trái là ra đáp án ngay, không bị rối."*
- **Nhất Huy:** *"Thấy rõ nguồn và giờ mở cửa Thư viện; chỉ có nút 👍/👎 bấm xong mất tiêu hơi khó biết đã gửi chưa."*
- **Đức Huy:** *"Câu tính học phí phải gõ đúng chữ tuition/fee mới tính, gõ mỗi số tín chỉ không ra tiền."*
- **Nhật Anh:** *"Ban đầu gõ tiếng Việt không được nhưng có khung vàng nhắc hỏi tiếng Anh nên đổi lại là dùng được liền."*
- **Huy Hoàng:** *"Thu nhỏ màn hình thì cột ví dụ bên trái bị ẩn; câu không trả lời được báo Training Office tới 2 lần."*

### b. What we changed / propose to fix first
*(PR này chỉ nộp báo cáo và E2E test theo phân công Issue #62, không sửa trực tiếp `ui/app.py`; các đề xuất dưới đây sẽ đưa vào PR cải tiến UI tiếp theo.)*

1. **Ưu tiên 1 (High) — Mở rộng nhận diện câu hỏi học phí trong `router.py`:** Hỗ trợ thêm từ khóa `"retake"` hoặc mẫu `"<số> credits"` để câu như `"18 credits and 2 retake"` vẫn vào `Intent.FEE`.
2. **Ưu tiên 2 (Med) — Giữ nhãn xác nhận sau khi bấm 👍 / 👎 (`ui/app.py`):** Hiển thị `st.caption("✓ Thanks — feedback recorded.")` khi `rid in st.session_state.rated`.
3. **Ưu tiên 3 (Med) — Đưa câu hỏi mẫu ra màn hình chính khi mới mở trang (`ui/app.py`):** Giúp người dùng ở màn hình hẹp vẫn thấy gợi ý nhanh mà không cần mở sidebar.

### c. What we decided NOT to change — and why
1. **Không dịch toàn bộ kho tri thức `data/kb/*.md` sang tiếng Việt:**
   - **Lý do:** Toàn bộ dữ liệu quy chế (`H26`, `S26`, `F26`), bộ đánh giá `eval/cases.jsonl` và từ khóa tất định được chuẩn hóa bằng tiếng Anh; hỗ trợ song ngữ đòi hỏi sửa retriever/tokenizer và bộ test ngoài phạm vi UI.
2. **Không đưa tin nhắn tiếng Việt bị chặn vào lịch sử gửi lên API:**
   - **Lý do:** Chặn sớm ở `validate_input()` tránh tốn lượt rate-limit (`30 req/min`) và tránh ghi nhiễu vào thống kê intent của SQLite.
3. **Không chuyển từ Streamlit sang React/HTML-CSS riêng:**
   - **Lý do:** Kiến trúc đã tách HTTP client (`ui/api_client.py`); Streamlit đáp ứng nhanh cho MVP và hỗ trợ test tự động qua `AppTest`.

---

## 4. Automated E2E Task Verification (`tests/test_user_tasks_e2e.py`)

Bộ test `tests/test_user_tasks_e2e.py` dùng `streamlit.testing.v1.AppTest` kết nối trực tiếp FastAPI (`create_app` + `TestClient` + `AssistantService` + SQLite in-memory) kiểm chứng cả 3 tasks:

- `test_task_1_thesis_credits_and_source_citation`
- `test_task_2_tuition_calculation_and_library_hours`
- `test_task_3_out_of_scope_escalation_validation_and_feedback`

```text
$ .\.venv\Scripts\python.exe -m pytest -q tests/test_user_tasks_e2e.py
3 passed, 1 warning in 0.99s

$ .\.venv\Scripts\python.exe -m ruff check tests/test_user_tasks_e2e.py
All checks passed!
```
