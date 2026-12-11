# Lab 9 — Staging Deployment & Rollback Verification (Part F)

> **Thành viên thực hiện:** Thành viên 7 (TV7 — `@vien1611`)  
> **Nhánh làm việc:** `lab09/staging-and-rollback` (tách từ `main` tại commit `1c51a6d`)  
> **Tài liệu tham chiếu:** `CSC10014_2026_Lab09_Docker_CI_Deployment_Tutorial` (Part F, trang 15–18) & `docs/runbook.md`  
> **Môi trường kiểm thử thực tế:** macOS (Apple Silicon) · Docker Engine `29.9.3` · Image base `python:3.12-slim`

---

## 1. Quy trình Build → Release → Run → Rollback (Lab 9 PDF F.2–F.3)

### 1.1. Build & gắn tag bất biến (Immutable Image Tags)
Theo nguyên tắc **Build, release, run** (Twelve-Factor App Factor V), mỗi lần build từ một commit cố định sẽ tạo ra một Docker image bất biến (immutable artifact) được gắn tag theo commit SHA và phiên bản phát hành:

```bash
docker build -t study-assistant-api:0.8 -t study-assistant-api:0.9 -t study-assistant-api:1c51a6d .
```

**Kết quả kiểm tra image và bảo mật (`.dockerignore` & non-root user):**
```text
REPOSITORY            TAG       IMAGE ID       SIZE
study-assistant-api   0.8       243300b764a5   910MB
study-assistant-api   0.9       243300b764a5   910MB
study-assistant-api   1c51a6d   243300b764a5   910MB
```

- Kiểm tra không có tệp `.env` hay secret nào bị đóng gói vào image (`docker run --rm study-assistant-api:0.9 ls -la /app`):
  ```text
  drwxr-xr-x 4 root root 4096 Dec 10 12:57 build
  drwxr-xr-x 3 root root 4096 Nov 19 06:05 data
  -rw-r--r-- 1 root root  714 Dec 10 12:47 pyproject.toml
  -rw-r--r-- 1 root root  159 Dec 10 12:47 requirements.txt
  drwxr-xr-x 4 root root 4096 Dec 10 12:57 src
  ```
- Kiểm tra tiến trình chạy bằng non-root user (`docker exec <container> id`):
  ```text
  uid=1000(appuser) gid=1000(appuser) groups=1000(appuser)
  ```

---

### 1.2. Thực hành Rollback Drill (Mô phỏng Release lỗi & Khôi phục)

| Bước | Hành động | Lệnh / Cấu hình | Kết quả quan sát thực tế |
|---|---|---|---|
| **1. Baseline (`0.8`)** | Khởi chạy bản ổn định `study-assistant-api:0.8` với `staging.env` hợp lệ (`LLM_PROVIDER=stub`) | `docker run -d --name assistant-drill -p 18000:8000 --env-file staging.env study-assistant-api:0.8` | `/health` trả `200`: `{"status":"ok","version":"1.0.0"}`<br>`/v1/chat` trả `200`: `"Your tuition is 9,450,000 VND."` |
| **2. Simulated Bad Release (`0.9`)** | Triển khai `study-assistant-api:0.9` kèm cấu hình `.env` lỗi (`LLM_PROVIDER=openai` nhưng `LLM_API_KEY=` để trống) | `docker run -d --name assistant-drill -p 18000:8000 --env-file bad_release.env study-assistant-api:0.9` | Container dừng ngay lập tức với `Exited (1)`.<br>`/health` thất bại (`HTTP_CODE=000`, Connection refused). |
| **3. Inspect Failure** | Đọc log container để xác định nguyên nhân trước khi rollback | `docker logs assistant-drill` | `assistant_core.errors.ConfigError: LLM_API_KEY is required when LLM_PROVIDER='openai'` |
| **4. Rollback → `0.8`** | Dừng container lỗi, chạy lại đúng image tag bất biến `study-assistant-api:0.8` kèm `staging.env` ổn định | `docker rm -f assistant-drill && docker run -d --name assistant-drill -p 18000:8000 --env-file staging.env study-assistant-api:0.8` | **Thời gian rollback đo thực tế: `0.78 giây`**.<br>`/health` phục hồi `200 OK`; `/v1/chat` trả lời chính xác có trích dẫn nguồn `H26#5.3`. |

**Log thực tế ghi nhận trong quá trình diễn tập:**

```text
=== Step 1: Stable release study-assistant-api:0.8 ===
GET /health -> {"status":"ok","version":"1.0.0"}
POST /v1/chat ("tuition for 18 credits and 2 retake") ->
{"answer":"Your tuition is 9,450,000 VND.","intent":"fee","sources":[],"degraded":false,"escalate":false,"path":"deterministic","confidence":null,"request_id":"029e5030dd1b"}

=== Step 2: Failed release study-assistant-api:0.9 (bad .env) ===
NAMES             IMAGE                     STATUS
assistant-drill   study-assistant-api:0.9   Exited (1) 1 second ago

--- docker logs assistant-drill ---
  File "/app/src/assistant_core/config.py", line 93, in load_settings
    raise ConfigError(f"LLM_API_KEY is required when LLM_PROVIDER={s.llm_provider!r}")
assistant_core.errors.ConfigError: LLM_API_KEY is required when LLM_PROVIDER='openai'

--- curl http://127.0.0.1:18000/health ---
curl: (7) Failed to connect to 127.0.0.1 port 18000 after 0 ms: Couldn't connect to server
HTTP_CODE=000

=== Step 3: Rollback to study-assistant-api:0.8 ===
ROLLBACK_ELAPSED_S=0.78s
ROLLBACK_HEALTH={"status":"ok","version":"1.0.0"}
POST /v1/chat ("can I register my thesis with 118 credits") ->
{"answer":"According to 5.3 Thesis registration: Students may register a thesis when they have at least 120 accumulated credits and a cumulative GPA of at least 2.0. Registration opens in week 1 and closes in week 3 of the semester.","intent":"rule","sources":[{"id":"H26#5.3","title":"5.3 Thesis registration"}],"degraded":false,"escalate":false,"path":"llm","confidence":0.7,"request_id":"b79ac2084fe7"}
```

> **Kết luận:** Vì mỗi bản phát hành được đóng gói thành một Docker image bất biến (`0.8`, `0.9`), thao tác rollback không cần cài lại thư viện hay biên dịch lại mã nguồn — hệ thống khôi phục hoàn toàn về trạng thái hoạt động ổn định chỉ trong **0.78 giây**.

---

## 2. Đối chiếu 3 môi trường & Kiểm chứng Dev/Prod Parity (Lab 9 PDF F.1)

### 2.1. Bảng đối chiếu 3 môi trường (`development`, `staging`, `production`)

| Tiêu chí | `development` | `staging` | `production` |
|---|---|---|---|
| **Người sử dụng** | Lập trình viên khi viết code & debug | Cả nhóm phát triển, QA / tester | Sinh viên thực tế của Khoa |
| **Dữ liệu** | Dữ liệu giả lập / seed (`scripts/seed.py`) | Dữ liệu mô phỏng giống thật, không phải PII thật | Dữ liệu thật (có backup định kỳ volume `/data`) |
| **Hạ tầng chạy** | Laptop cá nhân (`docker compose up`) | VM trường hoặc PaaS miễn phí (Render/Railway/Fly.io) | Server của Khoa / Container Service |
| **Docker Image** | `study-assistant-api:0.9` *(cùng 1 digest)* | `study-assistant-api:0.9` *(cùng 1 digest)* | `study-assistant-api:0.9` *(cùng 1 digest)* |
| **`LOG_LEVEL`** | `DEBUG` | `INFO` | `WARNING` |
| **`RATE_LIMIT_PER_MIN`** | Cao (`100`) để dev thử nghiệm thoải mái | Trung bình (`30`) giống tải mô phỏng | Chặt (`5–30`) để chống spam/flood |
| **`LLM_PROVIDER`** | `stub` hoặc `ollama` (offline) | `stub` hoặc `openai` (key test riêng) | `openai` / `ollama` nội bộ (key production riêng) |
| **Quản lý Secret (`API_ADMIN_KEY`, `SESSION_SALT`, `LLM_API_KEY`)** | Tệp `.env` cục bộ (nằm trong `.gitignore` & `.dockerignore`) | Biến môi trường trên PaaS Dashboard hoặc `.env` riêng của staging | Secret manager / biến môi trường server riêng biệt, không dùng chung với dev/staging |

### 2.2. Kết quả kiểm chứng thực tế nguyên tắc Dev/Prod Parity
Khởi chạy đồng thời 3 container `env-dev` (`:18001`), `env-staging` (`:18002`), `env-prod` (`:18003`) từ **cùng một Docker image** `study-assistant-api:0.9`, chỉ thay đổi tệp `--env-file`:

1. **Cùng Image Digest (100% Dev/Prod Parity):**
   ```text
   env-dev     -> sha256:243300b764a58df772f0af8cc08c0d0eac9fc26c6afc643b4813d00d11f6354c
   env-staging -> sha256:243300b764a58df772f0af8cc08c0d0eac9fc26c6afc643b4813d00d11f6354c
   env-prod    -> sha256:243300b764a58df772f0af8cc08c0d0eac9fc26c6afc643b4813d00d11f6354c
   ```
2. **Tách biệt xác thực Admin (`X-API-Key`) giữa 3 môi trường:**
   ```text
   dev     với dev-admin-key-001     -> HTTP 200 | với prod-admin-key-003    -> HTTP 401
   staging với staging-admin-key-002 -> HTTP 200 | với dev-admin-key-001     -> HTTP 401
   prod    với prod-admin-key-003    -> HTTP 200 | với staging-admin-key-002 -> HTTP 401
   ```
3. **Tách biệt hành vi Rate Limit chỉ qua `.env`:**
   - Gửi 6 request liên tiếp tới `POST /v1/chat`:
     - `env-prod` (`RATE_LIMIT_PER_MIN=5`): `200 200 200 200 200 429` (request thứ 6 bị chặn đúng ngưỡng).
     - `env-dev` (`RATE_LIMIT_PER_MIN=100`): `200 200 200 200 200 200` (cả 6 request thành công).

---

## 3. Bonus Staging Deployment (Lab 9 PDF F.4)

### 3.1. Trạng thái triển khai hiện tại
- Môi trường máy cục bộ hiện chưa cài CLI và chưa đăng nhập tài khoản PaaS (`render`, `railway`, `flyctl`) hoặc tài khoản SSH VM của trường.
- Đã kiểm chứng đầy đủ bản build `Dockerfile` hoạt động độc lập (cổng `8000`, `HEALTHCHECK` `/health`, non-root `appuser`, đọc toàn bộ cấu hình từ biến môi trường mà không cần file `.env` trong image), sẵn sàng deploy trực tiếp lên **Render** hoặc **VM trường**.

### 3.2. Hướng dẫn triển khai lên Render (Free Web Service từ `Dockerfile`)
1. Đăng nhập [Render Dashboard](https://dashboard.render.com) → **New +** → **Web Service** → kết nối repository GitHub `hoanghaiviet100-creator/lab03_maintainable` (nhánh `main`).
2. Cấu hình dịch vụ:
   - **Runtime:** `Docker` (tự động đọc `Dockerfile` ở thư mục gốc).
   - **Health Check Path:** `/health`.
3. Thêm **Environment Variables** trên Dashboard (tuyệt đối không commit vào Git):
   - `LLM_PROVIDER=stub`
   - `LOG_LEVEL=INFO`
   - `RATE_LIMIT_PER_MIN=30`
   - `DATABASE_URL=sqlite:////data/assistant.db`
   - `API_ADMIN_KEY=<random-staging-secret>`
   - `SESSION_SALT=<random-staging-salt>`
4. Sau khi deploy xong, kiểm tra endpoint công khai và cập nhật vào bảng bên dưới để Team Lead điền vào `lab09/worksheets/deployment_evidence.md`:

| Mục kiểm tra | Giá trị / Kết quả |
|---|---|
| Staging Platform | Render Free Tier / University VM *(chọn khi deploy)* |
| Staging URL | `https://<ten-service>.onrender.com` *(cập nhật sau khi bấm Deploy trên Dashboard)* |
| Health check command | `curl -fs https://<ten-service>.onrender.com/health` |
| Expected response | `{"status":"ok","version":"1.0.0"}` |

### 3.3. Phương án thay thế: Triển khai trên VM trường (SSH + Docker Compose)
```bash
ssh <student>@<staging-vm-host>
git clone https://github.com/hoanghaiviet100-creator/lab03_maintainable.git && cd lab03_maintainable
cp .env.example .env && nano .env        # Điền API_ADMIN_KEY và SESSION_SALT thật trên server
docker compose up -d --build
docker compose ps                        # Xác nhận api = healthy, ui = running
curl -fs http://127.0.0.1:8000/health
```

---

## 4. Chuẩn bị & Hướng dẫn gắn tag `v0.9-deploy` (Lab 9 PDF Team Integration, p.16)

### 4.1. Điều kiện tiên quyết trước khi gắn tag
1. Toàn bộ PR của Lab 9 (`C1`–`C4`, bao gồm `Dockerfile`, `compose.yaml`, `.github/workflows/ci.yml`) đã được merge vào `main`.
2. GitHub Actions CI (cả 2 job `test` và `docker`) đều hiển thị **xanh** trên `main` và đã bật Branch Protection yêu cầu status checks.
3. Thành viên 2 (TV2) đã hoàn tất chạy thử `docker compose up --build` từ bản clone sạch và merge xong `lab09/worksheets/deployment_evidence.md` vào `main`.
4. PR này (`[Lab 9] Staging Deployment & Rollback Verification`) đã được merge vào `main`.

### 4.2. Lệnh gắn tag `v0.9-deploy` cho Team Lead
```bash
# 1. Chuyển về nhánh main và kéo phiên bản mới nhất sau khi đã merge đầy đủ các PR
git checkout main
git pull --ff-only origin main

# 2. Kiểm tra nhanh trạng thái kiểm thử & kiểm định Lab 9 trước khi gắn tag
python scripts/check_lab9.py
pytest -q

# 3. Tạo annotated tag v0.9-deploy và đẩy lên GitHub
git tag -a v0.9-deploy -m "Lab 9 release: Docker Compose, CI green, deployment evidence and rollback verified"
git push origin v0.9-deploy

# 4. Xác nhận tag đã tồn tại trên remote
git ls-remote --tags origin v0.9-deploy
```
