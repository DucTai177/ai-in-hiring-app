# 🤖 AI in Hiring System — Kho dữ liệu tuyển dụng & AI phân tích pipeline ứng viên

**Học phần:** Tiểu luận môn Lập trình Python  
**Nhóm thực hiện:** Nhóm 11 – AI 9  
**Công nghệ lõi:** Python 3.11+ · Streamlit · Pandas · PostgreSQL / SQLite · SQLAlchemy 2.0 · Plotly · PyMuPDF · Ollama Local LLM (`qwen2.5:3b`) · bcrypt · Pytest

> **Luồng xuyên suốt:** Nhập dữ liệu (`CSV / Excel / API JSON`) → Làm sạch & Chống trùng (`ETL`) → Lưu kho dữ liệu tập trung → Phân tích `Pipeline & Funnel` → Trích xuất & Đánh giá CV bằng **Local LLM (Ollama) + Evidence Grounding / Fallback Regex** → Kiểm duyệt nhân sự (`Human-in-the-loop`) & Kiểm toán phân quyền (`RBAC + Audit Log`).

---

## Mục lục

1. [Tổng quan & Phân công 5 Task cốt lõi](#1-tổng-quan--phân-công-5-task-cốt-lõi)
2. [Kiến trúc hệ thống & Cấu trúc thư mục](#2-kiến-trúc-hệ-thống--cấu-trúc-thư-mục)
3. [Hướng dẫn cài đặt & Khởi chạy](#3-hướng-dẫn-cài-đặt--khởi-chạy)
4. [Tài khoản Demo, Phân quyền RBAC & Bảo mật PII](#4-tài-khoản-demo-phân-quyền-rbac--bảo-mật-pii)
5. [Đặc tả chi tiết 5 Luồng nghiệp vụ & 7 Màn hình](#5-đặc-tả-chi-tiết-5-luồng-nghiệp-vụ--7-màn-hình)
6. [Thiết kế Kho dữ liệu (17 Bảng, ERD & Truy vấn SQL mẫu)](#6-thiết-kế-kho-dữ-liệu-17-bảng-erd--truy-vấn-sql-mẫu)
7. [Kiểm thử tự động (48 Tests) & Dữ liệu mẫu](#7-kiểm-thử-tự-động-48-tests--dữ-liệu-mẫu)
8. [Kịch bản Demo bảo vệ & Xử lý sự cố thường gặp](#8-kịch-bản-demo-bảo-vệ--xử-lý-sự-cố-thường-gặp)

---

## 1. Tổng quan & Phân công 5 Task cốt lõi

### 1.1. Bối cảnh & Mục tiêu
Thông tin ứng viên thường nằm rải rác ở nhiều nguồn (`CSV`, `Excel`, `API`, email rời và file `PDF CV`), gây trùng lặp hồ sơ, khó đo lường tỷ lệ chuyển đổi qua từng vòng tuyển dụng, tốn thời gian đọc CV thủ công và tiềm ẩn rủi ro lộ thông tin cá nhân (`PII`).

Hệ thống giải quyết trọn vẹn bài toán với các nguyên tắc:
- **Kho dữ liệu thống nhất:** Tách biệt thực thể `Candidate` (ứng viên), `Application` (hồ sơ theo từng vị trí) và `ApplicationStageHistory` (lịch sử sự kiện từng vòng).
- **AI chạy cục bộ (Privacy-first) & Giải thích được (Explainable AI):** Dùng Local LLM qua **Ollama** tại `localhost:11434` (tự động fallback về từ điển/regex nếu máy chưa bật Ollama); tuyệt đối không gửi CV chứa PII ra dịch vụ đám mây bên ngoài.
- **Đạo đức AI (Human-in-the-loop):** Không sử dụng tên, tuổi, giới tính, quê quán hay ảnh để chấm điểm; AI chỉ đóng vai trò tham khảo và HR giữ quyền duyệt cuối cùng.

### 1.2. Ánh xạ 5 Task vào mã nguồn thực tế

| Task | Nội dung phụ trách | Module & Màn hình thực tế |
| :--- | :--- | :--- |
| **T1 — ETL & Kiến trúc** | Nhập `CSV / Excel / API JSON`, ánh xạ cột, chuẩn hóa, kiểm tra lỗi từng dòng, chống trùng và ghi log đợt nạp. | [src/etl/](src/etl) (`extract.py`, `transform.py`, `validate.py`, `load.py`), [pages/2_Data_Import.py](pages/2_Data_Import.py) |
| **T2 — Chuẩn hóa & Mô hình kho** | Thiết kế 17 bảng quan hệ, khóa chính/ngoại, `CHECK`/`UNIQUE`/chỉ mục, khử trùng ứng viên, đồng bộ lịch sử vòng & gắn vị trí. | [src/database/](src/database) (`models.py`, `connection.py`, `queries.py`, `seed.py`), [sql/schema.sql](sql/schema.sql), [pages/3_Recruitment_Pipeline.py](pages/3_Recruitment_Pipeline.py), [pages/5_Candidate_Management.py](pages/5_Candidate_Management.py) |
| **T3 — Dashboard Pipeline** | Truy vấn KPI, biểu đồ Funnel theo cohort lịch sử vòng, tách thời gian hoàn tất vs thời gian chờ hiện tại, lọc đa chiều. | [src/analytics/](src/analytics) (`kpi.py`, `funnel.py`), [pages/1_Overview.py](pages/1_Overview.py) |
| **T4 — NLP/AI xử lý CV** | Đọc PDF (`PyMuPDF`), nhận diện `NEEDS_OCR`, trích kỹ năng + **Evidence Grounding**, tóm tắt CV & sinh câu hỏi phỏng vấn bằng **Ollama LLM / Fallback Regex**, tính điểm khớp minh bạch. | [src/cv_analysis/](src/cv_analysis) (`pdf_extractor.py`, `skills_extractor.py`, `ollama_analyzer.py`, `resume_matcher.py`, `question_generator.py`, `service.py`), [pages/4_CV_Analysis.py](pages/4_CV_Analysis.py) |
| **T5 — RBAC, Bảo mật & Audit** | Đăng nhập `bcrypt`, giữ phiên qua `F5` bằng Cookie ký `HMAC-SHA256`, kiểm soát quyền backend, phạm vi vị trí, che PII (kể cả trong văn bản CV) & Audit Log bất biến. | [src/auth/](src/auth) (`authentication.py`, `permissions.py`), [src/audit/audit_logger.py](src/audit/audit_logger.py), [pages/6_User_Management.py](pages/6_User_Management.py), [pages/7_Audit_Logs.py](pages/7_Audit_Logs.py) |

---

## 2. Kiến trúc hệ thống & Cấu trúc thư mục

### 2.1. Ngăn xếp công nghệ

| Thành phần | Công nghệ sử dụng | Mục đích |
| :--- | :--- | :--- |
| **Ngôn ngữ** | Python 3.11+ (đã kiểm thử Python 3.14) | Logic nghiệp vụ, ETL, NLP, kiểm thử |
| **Giao diện Web** | Streamlit `>= 1.38` + Plotly `>= 5.22` | 7 trang nghiệp vụ tương tác, biểu đồ KPI & Funnel |
| **Xử lý dữ liệu** | Pandas `>= 2.2` + openpyxl `>= 3.1` | Đọc/làm sạch CSV, Excel `.xlsx` và tổng hợp analytics |
| **Kho dữ liệu & ORM** | PostgreSQL 14+ / SQLite + SQLAlchemy 2.0 + psycopg 3 | 17 bảng quan hệ chuẩn hóa, tương thích kép Postgres/SQLite |
| **Đọc PDF** | PyMuPDF (`pymupdf` / `fitz`) `>= 1.24` | Bóc tách lớp văn bản PDF tốc độ cao, phát hiện file scan |
| **AI / Local LLM** | Ollama REST API (`qwen2.5:3b`) + `requests` | Đọc hiểu ngữ cảnh CV, tóm tắt & sinh câu hỏi phỏng vấn cục bộ |
| **NLP & Grounding** | `re` + `unicodedata` + Từ điển kỹ năng (`SKILL_ALIASES`) | Chuẩn hóa tiếng Việt, trích kỹ năng & chặn ảo giác LLM |
| **Bảo mật & Phiên** | `bcrypt` + Cookie `HMAC-SHA256` + `st.context.cookies` | Băm mật khẩu 12 rounds, giữ đăng nhập qua `F5`, che PII |
| **Kiểm thử** | `pytest` | 48 unit & integration tests trên SQLite tạm biệt lập |

### 2.2. Sơ đồ luồng kiến trúc tổng thể

```mermaid
flowchart TD
    Src["Nguồn dữ liệu\nCSV / Excel (.xlsx) / API JSON"] --> ETL["Tầng ETL (src/etl/)\nExtract → Transform → Validate → Deduplicate → Load"]
    ETL --> DB[("Kho dữ liệu tập trung (17 bảng)\nPostgreSQL / SQLite")]

    DB --> Dash["Dashboard Pipeline (pages/1_Overview.py)\nKPI, Funnel theo lịch sử vòng, Thời gian chờ"]
    DB --> Pipe["Quản lý Ứng viên & Pipeline\nChuyển vòng, Stage History, Notes"]

    PDF["Tải lên CV PDF\nKiểm tra Magic Bytes, MIME, SHA-256"] --> PyMuPDF["PyMuPDF (pdf_extractor.py)\nBóc tách văn bản & kiểm tra >= 50 ký tự"]
    PyMuPDF -- "< 50 ký tự" --> OCR["Gắn cờ NEEDS_OCR\n(Không chấm điểm sai)"]
    PyMuPDF -- ">= 50 ký tự" --> CheckLLM{"Ollama localhost:11434\nđang bật?"}

    CheckLLM -- "Có" --> Ollama["Ollama Local LLM (qwen2.5:3b)\nJSON Mode: Kỹ năng, Tóm tắt, Câu hỏi riêng"]
    CheckLLM -- "Không / Lỗi" --> Fallback["Fallback Cục bộ\ndictionary-regex-v1 + Heuristic + Bank"]

    Ollama --> Ground["verify_grounded_skills()\nChặn ảo giác kỹ năng không có trong CV"]
    Ground & Fallback --> Matcher["resume_matcher.py\nMatch Score = Matched / Required × 100%"]
    Matcher --> DB

    DB --> Review["HR Kiểm duyệt (PENDING_REVIEW → APPROVED / REJECTED)"]
    Auth["RBAC Backend + Cookie HMAC-SHA256 + Che PII + Audit Logs"] -. "Áp dụng xuyên suốt" .-> ETL & Dash & Pipe & Review
```

### 2.3. Cấu trúc mã nguồn thực tế

```text
AIinHiring-System/
├── app.py                              # Entrypoint, xác thực phiên, điều hướng theo quyền
├── pages/
│   ├── 1_Overview.py                   # Dashboard KPI, Funnel, thời gian vòng & xuất CSV
│   ├── 2_Data_Import.py                # Nhập CSV/Excel/API JSON, map cột, lỗi dòng & lịch sử ETL
│   ├── 3_Recruitment_Pipeline.py       # Theo dõi hồ sơ, chuyển vòng, lịch sử vòng & nhận xét
│   ├── 4_CV_Analysis.py                # Phân tích CV (Ollama/Regex), câu hỏi PV, xem văn bản & duyệt AI
│   ├── 5_Candidate_Management.py       # Quản lý ứng viên, gắn vị trí, che PII & lưu trữ mềm
│   ├── 6_User_Management.py            # Quản trị user, vai trò & phạm vi vị trí Hiring Manager
│   └── 7_Audit_Logs.py                 # Tra cứu & xuất nhật ký kiểm toán bất biến
├── src/
│   ├── config.py                       # Cấu hình biến môi trường, DB, Ollama, Session Secret
│   ├── constants.py                    # Enum vai trò, 17 quyền RBAC, trạng thái & ánh xạ chuẩn hóa
│   ├── auth/
│   │   ├── authentication.py           # bcrypt, xác thực, tạo/kiểm tra/thu hồi token HMAC-SHA256
│   │   └── permissions.py              # RBAC backend, phạm vi Job, mask PII & redact_text_pii
│   ├── audit/
│   │   └── audit_logger.py             # Ghi audit log, lọc SENSITIVE_KEYS & xử lý IP an toàn
│   ├── analytics/
│   │   ├── kpi.py                      # Tải dữ liệu theo scope, KPI tổng quan & xu hướng tháng
│   │   └── funnel.py                   # Funnel cohort theo application_stage_history
│   ├── cv_analysis/
│   │   ├── pdf_extractor.py            # Kiểm tra file PDF, lưu tên UUID, PyMuPDF & NEEDS_OCR
│   │   ├── skills_extractor.py         # Từ điển 65+ kỹ năng, chuẩn hóa tiếng Việt, Grounding & tóm tắt
│   │   ├── ollama_analyzer.py          # Client Ollama REST API (loopback only, JSON mode)
│   │   ├── resume_matcher.py           # Công thức tính điểm khớp & giải thích kỹ năng thiếu
│   │   ├── question_generator.py       # Sinh câu hỏi phỏng vấn (đọc từ LLM hoặc kho mẫu)
│   │   └── service.py                  # Điều phối phân tích Hybrid, lưu DB & kiểm duyệt HR
│   ├── database/
│   │   ├── connection.py               # Engine/Session SQLAlchemy, init_db & auto-migration
│   │   ├── models.py                   # 17 mô hình ORM tương thích PostgreSQL & SQLite
│   │   ├── queries.py                  # Truy vấn scoped, create_application, update_application
│   │   ├── sample_data.py              # Sinh CSV, XLSX và 4 file PDF mẫu
│   │   └── seed.py                     # Nạp dữ liệu demo nhất quán & idempotent
│   ├── etl/
│   │   ├── extract.py                  # Đọc CSV/Excel/API JSON & tự nhận diện cột
│   │   ├── transform.py                # Chuẩn hóa tên, email, SĐT, ngày, vòng & trạng thái
│   │   ├── validate.py                 # Kiểm tra quy tắc hợp lệ từng dòng
│   │   └── load.py                     # Transaction nạp kho, chống trùng & ghi etl_row_errors
│   └── ui/
│       └── common.py                   # Giao diện dùng chung, login/logout, đồng bộ cookie & CSS
├── sql/
│   ├── schema.sql                      # DDL PostgreSQL đầy đủ (17 bảng, trigger, index)
│   └── seed.sql                        # Catalogue vai trò & 6 vòng tuyển dụng chuẩn
├── scripts/
│   ├── init_db.py                      # Khởi tạo/nâng cấp schema và nạp dữ liệu demo
│   ├── generate_sample_data.py         # Tạo lại bộ dữ liệu mẫu trong data/sample/
│   └── generate_flowchart_image.py     # Sinh ảnh sơ đồ lưu đồ NLP cho báo cáo slide
├── tests/                              # 9 file kiểm thử (48 test cases pytest)
├── data/sample/                        # CSV, XLSX & PDF mẫu sẵn dùng
├── .env.example                        # Mẫu cấu hình biến môi trường
├── pytest.ini
├── requirements.txt
└── requirements-dev.txt
```

---

## 3. Hướng dẫn cài đặt & Khởi chạy

### 3.1. Yêu cầu môi trường
- **Python 3.11+** (đã kiểm thử ổn định trên Python 3.14).
- **PostgreSQL 14+** *(tùy chọn — nếu dùng chế độ SQLite demo nhanh thì không cần cài PostgreSQL)*.
- **Ollama** *(tùy chọn — để chạy mô hình AI thật `qwen2.5:3b` hoàn toàn offline; nếu không cài thì hệ thống tự chạy chế độ dự phòng Regex)*.

### 3.2. Chạy nhanh bằng SQLite (Khuyến nghị để demo/chấm bài)

#### Trên Windows (PowerShell / CMD)
```powershell
cd AIinHiring-System

# 1. Tạo và kích hoạt môi trường ảo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
# (Nếu PowerShell báo chặn script, chạy: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass)

# 2. Cài đặt thư viện
pip install -r requirements.txt

# 3. Khởi tạo CSDL SQLite (data/recruitment.db) và nạp dữ liệu mẫu
python scripts/init_db.py

# 4. Chạy ứng dụng (dùng python -m nếu lệnh streamlit chưa nằm trong PATH)
python -m streamlit run app.py
```

#### Trên Linux / macOS
```bash
cd AIinHiring-System
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/init_db.py
streamlit run app.py
```

Sau khi khởi chạy, mở trình duyệt tại **`http://localhost:8501`**. Nếu chưa tạo file `.env`, ứng dụng tự động dùng SQLite tại `data/recruitment.db`.

### 3.3. Bật mô hình AI thật với Ollama Local LLM (Khuyến nghị)

Hệ thống tự động phát hiện Ollama đang chạy tại `http://localhost:11434`. Để bật AI đọc hiểu ngữ cảnh, tóm tắt tiếng Việt và đặt câu hỏi phỏng vấn riêng theo từng CV:

1. **Cài Ollama trên Windows:**
   ```powershell
   winget install Ollama.Ollama
   ```
   *(Hoặc tải bản cài đặt từ [ollama.com](https://ollama.com/download)).*

2. **Tải mô hình `qwen2.5:3b` (~1.9 GB, chạy mượt trên máy 16 GB RAM):**
   ```powershell
   # Nếu vừa cài xong trong cùng cửa sổ PowerShell, nạp lại PATH trước:
   $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

   ollama pull qwen2.5:3b
   ```

3. Đảm bảo ứng dụng Ollama đang chạy ngầm ở khay hệ thống, sau đó tải lại trang web (`F5`). Trang **📄 Phân tích CV** sẽ tự chuyển sang đèn xanh **🟢 Ollama Local LLM (`qwen2.5:3b`)**.

### 3.4. Chạy với PostgreSQL (Cấu hình đầy đủ)

1. Tạo user và database trong PostgreSQL:
   ```sql
   CREATE USER recruitment WITH PASSWORD 'recruitment';
   CREATE DATABASE recruitment_ai OWNER recruitment;
   ```
2. Tạo file `.env` từ mẫu:
   ```powershell
   Copy-Item .env.example .env
   ```
3. Cập nhật `DATABASE_URL` trong `.env`:
   ```dotenv
   DATABASE_URL=postgresql+psycopg://recruitment:recruitment@localhost:5432/recruitment_ai
   ```
4. Tạo schema và nạp dữ liệu demo theo **1 trong 2 cách**:
   - **Cách A (tạo từ SQLAlchemy ORM):**
     ```bash
     python scripts/init_db.py
     python -m streamlit run app.py
     ```
   - **Cách B (nạp DDL PostgreSQL thủ công rồi seed):**
     ```bash
     psql -h localhost -U recruitment -d recruitment_ai -f sql/schema.sql
     psql -h localhost -U recruitment -d recruitment_ai -f sql/seed.sql
     python scripts/init_db.py
     ```

### 3.5. Tham chiếu biến môi trường (`.env`)

| Biến môi trường | Mặc định | Ý nghĩa |
| :--- | :--- | :--- |
| `DATABASE_URL` | *(rỗng → SQLite)* | Chuỗi kết nối SQLAlchemy (ví dụ `postgresql+psycopg://...`) |
| `DATA_DIR` / `UPLOAD_DIR` | `./data` / `./data/uploads` | Thư mục lưu DB demo và kho tệp CV riêng tư |
| `MAX_UPLOAD_MB` | `8` | Giới hạn dung lượng file tải lên (MB) |
| `MIN_PDF_TEXT_CHARS` | `50` | Ngưỡng ký tự tối thiểu để không gắn cờ `NEEDS_OCR` |
| `MAX_ETL_ROWS` | `50000` | Số dòng tối đa mỗi lần chạy ETL |
| `MAX_STORED_ROW_ERRORS` | `500` | Số lỗi dòng tối đa lưu chi tiết vào `etl_row_errors` |
| `SEED_DEMO_DATA` | `true` | Tự nạp dữ liệu mẫu khi CSDL rỗng (đặt `false` ở production) |
| `OLLAMA_ENABLED` | `true` | Bật/tắt gọi Local LLM Ollama |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Địa chỉ Ollama REST API (bắt buộc localhost trừ khi bật remote) |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Tên mô hình LLM mặc định |
| `OLLAMA_TIMEOUT_SECONDS` | `120` | Thời gian chờ tối đa mỗi lần phân tích LLM |
| `OLLAMA_ALLOW_REMOTE` | `false` | Chặn gửi dữ liệu CV ra máy chủ ngoài để bảo vệ PII |
| `SESSION_TTL_SECONDS` | `604800` (7 ngày) | Thời hạn cookie giữ đăng nhập khi bấm `F5` |
| `SESSION_SECRET` | *(tự sinh `data/.session_secret`)* | Khóa bí mật ký token phiên `HMAC-SHA256` |

---

## 4. Tài khoản Demo, Phân quyền RBAC & Bảo mật PII

### 4.1. Danh sách tài khoản mẫu

| Vai trò | Tên đăng nhập | Mật khẩu | Phạm vi truy cập |
| :--- | :--- | :--- | :--- |
| **HR Manager** | `hr` | `Hr@12345` | Toàn bộ ETL, dashboard, ứng viên, hồ sơ, phân tích & duyệt kết quả AI |
| **Hiring Manager** | `hiring` | `Hiring@12345` | Chỉ xem **2 vị trí được giao** (`AI Engineer`, `Data Analyst`); xem CV và thêm nhận xét; không sửa pipeline, không duyệt AI, bị che PII |
| **Quản trị viên** | `admin` | `Admin@12345` | Toàn quyền hệ thống, quản lý tài khoản, gán phạm vi vị trí & xem Audit Log |
| **Kiểm toán viên** | `auditor` | `Auditor@12345` | Chỉ xem và xuất Audit Log; không xem được ứng viên, PII hay dashboard |

### 4.2. Cơ chế bảo mật & Giữ phiên đã triển khai

1. **Kiểm tra quyền hai lớp (Backend-enforced RBAC):**
   - Menu điều hướng trong [app.py](app.py) ẩn các trang không có quyền, đồng thời đầu mỗi trang đều gọi `require_user(permission)` và mọi hàm nghiệp vụ đều gọi `require_permission()` + `can_access_job()`. Mọi truy cập trái phép đều bị chặn bằng `PermissionDenied` và ghi `ACCESS_DENIED` vào `audit_logs`.
2. **Giữ phiên đăng nhập qua `F5` an toàn (`HMAC-SHA256` Cookie):**
   - Mật khẩu lưu bằng `bcrypt` (12 rounds). Khi đăng nhập thành công, server cấp token dạng `{user_id}.{exp}.{jti}.{hmac_sha256}` (ràng buộc với đoạn hash mật khẩu và `SESSION_SECRET`) đồng bộ vào cookie `aihiring_session`.
   - Bấm `F5` sẽ tự khôi phục đúng phiên mà không tạo log đăng nhập trùng. Token lập tức mất hiệu lực khi bấm **Đăng xuất** (`_REVOKED_JTIS`), hết hạn, tài khoản bị khóa hoặc đổi mật khẩu.
3. **Bảo vệ thông tin cá nhân (`PII Masking & Redaction`):**
   - Tài khoản không có quyền `view_pii` (như `Hiring Manager`) sẽ thấy Email (`a********@example.com`) và SĐT (`*******567`) bị che trên cả bảng danh sách lẫn **bên trong văn bản thô CV trích xuất** (`redact_text_pii` trong [src/auth/permissions.py](src/auth/permissions.py)).
4. **Bảo vệ tệp CV & Ollama Loopback:**
   - File PDF tải lên được kiểm tra phần mở rộng, MIME type, magic bytes `%PDF-`, dung lượng $\le 8\text{ MB}$ và lưu trong `data/uploads/YYYY/MM/<uuid>.pdf` (chống Path Traversal, không mở URL công khai).
   - `ollama_analyzer.py` khóa mặc định chỉ cho phép kết nối `localhost` / `127.0.0.1` / `::1` nhằm bảo đảm văn bản CV không bị đẩy ra ngoài máy chủ nội bộ.

---

## 5. Đặc tả chi tiết 5 Luồng nghiệp vụ & 7 Màn hình

### 5.1. Nhập dữ liệu & ETL ([pages/2_Data_Import.py](pages/2_Data_Import.py))
- Hỗ trợ 3 nguồn: file **CSV**, file **Excel (`.xlsx`)** và **API JSON** (nhập URL hoặc dán payload trực tiếp).
- **Extract & Mapping:** Tự động nhận diện tiêu đề cột tiếng Việt/Anh về schema chuẩn và cho phép người dùng chỉnh lại ánh xạ trước khi nạp.
- **Transform & Validate:** Chuẩn hóa email chữ thường, xóa khoảng trắng thừa trong tên, chuẩn hóa SĐT, parse đa định dạng ngày và ánh xạ tên vòng/trạng thái. Dòng thiếu trường bắt buộc (`full_name`, `job_title`), sai định dạng email hoặc ngày không hợp lệ được ghi vào `etl_row_errors`.
- **Load & Chống trùng (Idempotent):** Chạy trong transaction; khử trùng ứng viên theo `email` đã chuẩn hóa (không tự gộp dòng thiếu email), khử trùng hồ sơ theo `(candidate_id, job_id)` và bỏ qua ứng viên đã lưu trữ (`is_archived=True`).

### 5.2. Quản lý Ứng viên & Pipeline ([pages/5_Candidate_Management.py](pages/5_Candidate_Management.py), [pages/3_Recruitment_Pipeline.py](pages/3_Recruitment_Pipeline.py))
- Một ứng viên có thể ứng tuyển nhiều vị trí khác nhau. Hỗ trợ tạo/sửa/lưu trữ mềm ứng viên (`is_archived`) và gắn ứng viên vào vị trí tuyển dụng qua `create_application()` (ngay cả từ thanh bên trái trang `Phân tích CV`).
- **Đồng bộ lịch sử vòng:** Khi HR chuyển vòng hoặc cập nhật trạng thái kết thúc (`HIRED`, `REJECTED`, `WITHDRAWN`, `OFFER_DECLINED`) qua `update_application()`, vòng đang mở trong `application_stage_history` được đóng (`exited_at = now`, ghi kết quả `PASSED`/`FAILED`/`SKIPPED`), đồng thời mở bản ghi mới cho vòng kế tiếp.
- Hỗ trợ thêm nhận xét theo loại (`GENERAL`, `INTERVIEW`, `ASSESSMENT`, `REVIEW`).

### 5.3. Dashboard KPI & Funnel ([pages/1_Overview.py](pages/1_Overview.py))
- **KPI:** Tổng hồ sơ, số hồ sơ đang xử lý, số hồ sơ đã tuyển, tỷ lệ tuyển dụng, thời gian tuyển trung bình và thời gian chờ trung bình của hồ sơ đang mở.
- **Funnel theo lịch sử vòng (`build_funnel`):** Đếm số `application_id` duy nhất từng đi vào mỗi vòng từ bảng `application_stage_history` thay vì chỉ nhìn trạng thái hiện tại:
  $$\text{Tỷ lệ chuyển đổi vòng } N \to N+1 = \frac{\text{Số hồ sơ thuộc cohort đi vào } N+1}{\text{Số hồ sơ thuộc cohort đi vào } N} \times 100\%$$
- Tách bạch **thời gian hoàn tất** (các lượt đã có `exited_at`) và **thời gian chờ hiện tại** (`now - entered_at`), kèm bộ lọc theo ngày, vị trí, phòng ban, nguồn, trạng thái và xuất CSV.

### 5.4. Phân tích CV Hybrid AI & Kiểm duyệt ([pages/4_CV_Analysis.py](pages/4_CV_Analysis.py))
1. **Bóc tách & Lưu trữ:** `PyMuPDF` đọc văn bản từng trang; nếu `< 50` ký tự gắn `NEEDS_OCR` để tránh chấm điểm sai trên PDF scan. Chống bấm trùng lặp bằng kiểm tra mã băm `SHA-256` trên từng hồ sơ (vẫn cho phép bấm nâng cấp lên phân tích Ollama nếu bản cũ chạy bằng Regex).
2. **Trích xuất kỹ năng + Chống ảo giác (Evidence Grounding):**
   - Chạy nền tảng từ điển `SKILL_ALIASES` (hơn 60 kỹ năng IT/Data/Soft-skills với alias Việt–Anh và Regex biên từ tránh bắt nhầm `Java` trong `JavaScript`).
   - Nếu Ollama đang bật: gửi prompt đã tách rõ `[KỸ NĂNG ĐÃ KHỚP]` và `[KỸ NĂNG CÒN THIẾU]` kèm `num_ctx=2048`, `keep_alive="45s"` để LLM nhặt thêm kỹ năng ngoài từ điển, viết tóm tắt kinh nghiệm/dự án tiếng Việt và đặt 6–8 câu hỏi phỏng vấn riêng cho CV.
   - Mọi kỹ năng đầu ra đều đi qua **`verify_grounded_skills()`** đối chiếu ngược lại trên văn bản CV gốc — loại bỏ triệt để tình trạng mô hình nhỏ 3B "ảo giác" copy kỹ năng từ JD sang CV.
3. **Điểm khớp minh bạch:**
   $$\text{skill\_match\_score} = \frac{\text{Số kỹ năng yêu cầu tìm thấy trong CV}}{\text{Tổng số kỹ năng yêu cầu của vị trí}} \times 100\%$$
   *(Vị trí chưa cấu hình kỹ năng yêu cầu trả về `NULL` / `NOT_SCORABLE`, không mặc định 100%).*
   - Hiển thị trực quan bằng thẻ **màu xanh lá** (kỹ năng có trong CV) và thẻ **màu đỏ** (kỹ năng còn thiếu).
4. **Gợi ý câu hỏi phỏng vấn & Xem văn bản gốc:**
   - Tab **💡 Gợi ý câu hỏi phỏng vấn** phân nhóm rõ `MISSING_SKILL`, `MATCHED_SKILL` và `SITUATIONAL` kèm độ khó, mục đích đánh giá và nút tải file `.txt`.
   - Nút gạt **📄 Xem văn bản CV đã trích xuất** hiển thị dạng trang tài liệu dễ đọc: tự động nhận diện đề mục, tô sáng từ khóa/kỹ năng, chế độ copy văn bản thuần, tự động che Email/SĐT theo quyền và ghi audit log `CV_TEXT_VIEWED`.
5. **HR Kiểm duyệt:** Kết quả luôn khởi tạo ở `PENDING_REVIEW`; chỉ `HR_MANAGER` / `ADMIN` mới có thể `APPROVED`, `REJECTED` hoặc `REVISION_REQUESTED` (từ chối/chỉnh sửa bắt buộc có ghi chú lý do).

### 5.5. Quản trị người dùng & Audit Log ([pages/6_User_Management.py](pages/6_User_Management.py), [pages/7_Audit_Logs.py](pages/7_Audit_Logs.py))
- `ADMIN` tạo tài khoản, đặt lại mật khẩu, khóa/mở khóa user, gán vai trò và phân công danh sách vị trí cho từng `Hiring Manager` (`user_job_assignments`).
- `audit_logs` lưu vết bất biến cho các sự kiện: `LOGIN_SUCCESS`, `LOGIN_FAILED`, `LOGOUT`, `ACCESS_DENIED`, `ETL_IMPORT`, `CANDIDATE_CREATE`, `APPLICATION_CREATE`, `STAGE_TRANSITION`, `CV_UPLOAD`, `CV_ANALYZE`, `CV_DOWNLOAD`, `CV_TEXT_VIEWED`, `AI_RESULT_VIEWED`, `AI_ANALYSIS_REVIEW`, `USER_CREATE`, `USER_ROLE_CHANGE`, `AUDIT_EXPORT`... Hàm `_sanitize()` tự động ẩn mọi trường nhạy cảm (`password`, `token`, `cv_text`, `email`, `phone` → `[redacted]`).

---

## 6. Thiết kế Kho dữ liệu (17 Bảng, ERD & Truy vấn SQL mẫu)

### 6.1. Danh sách 17 bảng trong CSDL

| Nhóm | Bảng | Mục đích & Quan hệ chính |
| :--- | :--- | :--- |
| **Danh tính & Quyền** | `roles` | Danh mục 4 vai trò (`HR_MANAGER`, `HIRING_MANAGER`, `ADMIN`, `AUDITOR`) |
| | `users` | Tài khoản nội bộ, `password_hash` (`bcrypt`), trạng thái `is_active` |
| | `user_roles` | Bảng nối N–N giữa `users` và `roles` (`assigned_by <> user_id`) |
| | `user_job_assignments` | Phạm vi vị trí mà từng `Hiring Manager` được phép truy cập |
| **Tuyển dụng cốt lõi** | `candidates` | Thông tin ứng viên (`email` chuẩn hóa `UNIQUE` khi không `NULL`, cờ `is_archived`) |
| | `jobs` | Vị trí tuyển dụng (`job_title`, `department`, `job_description`, `is_active`) |
| | `job_required_skills` | Bộ kỹ năng yêu cầu của từng `job` kèm trọng số `importance` và `is_required` |
| | `stages` | Danh mục 6 vòng chuẩn (`CV Screening` → `Online Test` → `Technical Interview` → `HR Interview` → `Offer` → `Hired`) |
| | `applications` | Hồ sơ ứng tuyển nối `candidate` và `job`, giữ `current_stage_id` & `current_status` |
| | `application_stage_history` | Sự kiện lịch sử ra/vào từng vòng (`entered_at`, `exited_at`, `result`) |
| | `application_notes` | Nhận xét phỏng vấn/đánh giá gắn với `application` và `author_id` |
| **Tài liệu & AI CV** | `candidate_documents` | Metadata tệp CV PDF (`storage_key`, `sha256_hash`, `file_size_bytes`) |
| | `ai_cv_analysis` | Kết quả phân tích (`skills_extracted`, `missing_skills`, `interview_questions`, `experience_summary`, `projects_summary`, `extracted_text`, `skill_match_score`, `processing_status`, `review_status`, `method_version`) |
| | `ai_analysis_reviews` | Lịch sử kiểm duyệt của HR (`APPROVED`, `REJECTED`, `REVISION_REQUESTED`) |
| **ETL & Kiểm toán** | `etl_runs` | Thống kê mỗi lần chạy ETL (`rows_read`, `rows_valid`, `rows_inserted`, `rows_updated`, `rows_duplicate`, `rows_rejected`, `status`) |
| | `etl_row_errors` | Chi tiết lỗi theo từng dòng nguồn (`source_row_number`, `error_code`, `error_message`) |
| | `audit_logs` | Nhật ký hành động hệ thống bất biến (`action`, `resource_type`, `result`, `ip_address`, `metadata`) |

### 6.2. Sơ đồ ERD tổng quát

```mermaid
erDiagram
    users ||--o{ user_roles : has
    roles ||--o{ user_roles : grants
    users ||--o{ user_job_assignments : scoped_to
    jobs ||--o{ user_job_assignments : assigns
    users ||--o{ audit_logs : performs

    candidates ||--o{ applications : submits
    jobs ||--o{ applications : receives
    jobs ||--o{ job_required_skills : requires
    applications ||--o{ application_stage_history : tracks
    stages ||--o{ application_stage_history : defines
    applications ||--o{ application_notes : has

    candidates ||--o{ candidate_documents : owns
    applications ||--o{ ai_cv_analysis : evaluated_by
    candidate_documents ||--o{ ai_cv_analysis : source_of
    ai_cv_analysis ||--o{ ai_analysis_reviews : reviewed_in

    etl_runs ||--o{ etl_row_errors : logs
```

### 6.3. Truy vấn SQL mẫu (PostgreSQL)

```sql
-- 1. Thống kê số hồ sơ theo vị trí tuyển dụng
SELECT j.job_title, COUNT(a.application_id) AS total_applications
FROM jobs AS j
LEFT JOIN applications AS a ON a.job_id = j.job_id
GROUP BY j.job_id, j.job_title
ORDER BY total_applications DESC;

-- 2. Thời gian xử lý trung bình (ngày) cho các lượt đã hoàn tất ở từng vòng
SELECT s.stage_name,
       ROUND(AVG(EXTRACT(EPOCH FROM (h.exited_at - h.entered_at)) / 86400.0)::numeric, 2) AS avg_days
FROM application_stage_history AS h
JOIN stages AS s ON s.stage_id = h.stage_id
WHERE h.exited_at IS NOT NULL
GROUP BY s.stage_id, s.stage_name, s.stage_order
ORDER BY s.stage_order;

-- 3. Funnel số hồ sơ duy nhất đi qua từng vòng
SELECT s.stage_order, s.stage_name, COUNT(DISTINCT h.application_id) AS apps_entered
FROM stages AS s
LEFT JOIN application_stage_history AS h ON h.stage_id = s.stage_id
GROUP BY s.stage_id, s.stage_order, s.stage_name
ORDER BY s.stage_order;
```

---

## 7. Kiểm thử tự động (48 Tests) & Dữ liệu mẫu

### 7.1. Chạy bộ kiểm thử Pytest
```powershell
python -m pytest -v
```

Bộ test sử dụng CSDL SQLite tạm và thư mục upload tạm trong `tests/conftest.py` (mặc định cô lập `OLLAMA_ENABLED=false` để chạy nhanh, không đụng dữ liệu thật):

| File kiểm thử | Số test | Phạm vi bao phủ |
| :--- | :---: | :--- |
| [tests/test_analytics.py](tests/test_analytics.py) | 4 | KPI, funnel từ lịch sử vòng, tách thời gian hoàn tất vs đang chờ, bộ lọc ngày/nguồn |
| [tests/test_audit.py](tests/test_audit.py) | 3 | Ghi audit log, lọc khóa nhạy cảm (`password`, `cv_text`...), xử lý IP sai an toàn |
| [tests/test_auth.py](tests/test_auth.py) | 7 | `bcrypt`, RBAC 4 vai trò, phạm vi vị trí, `redact_text_pii`, vòng đời token `HMAC-SHA256` |
| [tests/test_cv.py](tests/test_cv.py) | 7 | Trích xuất kỹ năng Việt/Anh, `verify_grounded_skills`, công thức điểm, `PyMuPDF`, `NEEDS_OCR`, tóm tắt |
| [tests/test_cv_service.py](tests/test_cv_service.py) | 3 | Luồng upload/phân tích/kiểm duyệt CV, chặn quyền Hiring Manager, bắt PDF scan |
| [tests/test_etl.py](tests/test_etl.py) | 5 | Chuẩn hóa email/ngày/trạng thái, ETL CSV/Excel, chống trùng & `etl_row_errors` |
| [tests/test_ollama.py](tests/test_ollama.py) | 5 | Discovery `/api/tags`, chặn remote URL bảo vệ PII, parse JSON, chống ảo giác & fallback, auto-migrate SQLite |
| [tests/test_queries.py](tests/test_queries.py) | 7 | Chuyển vòng đồng bộ lịch sử, ghi nhận xét, tạo/lưu trữ ứng viên, `create_application` |
| [tests/test_seed.py](tests/test_seed.py) | 7 | Tính toàn vẹn và idempotent của dữ liệu demo khởi tạo |
| **Tổng cộng** | **48** | **Toàn bộ luồng lõi** |

### 7.2. Dữ liệu mẫu có sẵn trong `data/sample/`
- `candidates_sample.csv` & `candidates_sample.xlsx`: 18 dòng gồm cả dòng hợp lệ, trùng email, sai định dạng email, thiếu họ tên, thiếu vị trí và sai ngày.
- `cv_nguyen_van_an.pdf`, `cv_tran_thi_binh.pdf`, `cv_le_minh_cuong.pdf`: CV có lớp văn bản để test phân tích kỹ năng & câu hỏi phỏng vấn.
- `cv_scan_only.pdf`: PDF chỉ có ảnh (0 ký tự văn bản) dùng minh họa trạng thái `NEEDS_OCR`.

Tạo lại toàn bộ tệp mẫu bằng lệnh:
```bash
python scripts/generate_sample_data.py
```

---

## 8. Kịch bản Demo bảo vệ & Xử lý sự cố thường gặp

### 8.1. Kịch bản Demo xuyên suốt 7 bước
1. Đăng nhập `hr` (`Hr@12345`) → mở **📊 Tổng quan** xem KPI, biểu đồ Funnel và thời gian chờ từng vòng.
2. Mở **📥 Nhập dữ liệu ETL**, nạp `data/sample/candidates_sample.csv`, xem ánh xạ cột, thống kê tạo mới/trùng/từ chối và bảng lỗi từng dòng.
3. Mở **🧭 Pipeline tuyển dụng**, chọn một hồ sơ, chuyển vòng mới và thêm nhận xét phỏng vấn.
4. Mở **📄 Phân tích CV**, xác nhận đèn xanh **🟢 Ollama Local LLM (`qwen2.5:3b`)**, tải CV mẫu (hoặc gắn vị trí cho ứng viên mới rồi tải CV PDF) → xem điểm khớp, thẻ kỹ năng xanh/đỏ, tóm tắt LLM, bộ câu hỏi phỏng vấn cá nhân hóa, bật thử **Xem văn bản CV đã trích xuất** và duyệt kết quả ở tab Kiểm duyệt. Thử tiếp `cv_scan_only.pdf` để chứng minh bắt được `NEEDS_OCR`.
5. Bấm **`F5`** trên trình duyệt để chứng minh hệ thống **giữ nguyên phiên đăng nhập** qua Cookie ký HMAC-SHA256.
6. Đăng xuất, đăng nhập `hiring` (`Hiring@12345`) → chứng minh chỉ thấy 2 vị trí được giao, Email/SĐT bị che kể cả bên trong văn bản CV, không thể vào mục duyệt AI hoặc quản lý tài khoản.
7. Đăng nhập `admin` (`Admin@12345`) hoặc `auditor` (`Auditor@12345`) vào **🧾 Audit log** để xem lại toàn bộ vết thao tác không chứa dữ liệu nhạy cảm.

### 8.2. Xử lý sự cố thường gặp

| Hiện tượng | Nguyên nhân & Cách xử lý nhanh |
| :--- | :--- |
| `'streamlit' is not recognized...` | Dùng `python -m streamlit run app.py`. |
| `No module named streamlit` khi đang bật `(.venv)` | `.venv` chưa cài thư viện; chạy `pip install -r requirements.txt` trong `.venv` hoặc chạy `deactivate` để dùng Python hệ thống đã cài sẵn. |
| `'ollama' is not recognized...` ngay sau khi cài | Đóng và mở lại cửa sổ Terminal mới (hoặc chạy `$env:Path = ...` để nạp lại `PATH` Windows). |
| Cổng `8501` đang bận | Chạy `python -m streamlit run app.py --server.port 8502`. |
| Web lag khi lăn chuột hoặc vừa đổi code trong `src/` chưa ăn | Đóng bớt tiến trình ngốn RAM/VRAM; nhấn `Ctrl + C` khởi động lại `python -m streamlit run app.py` để nạp lại các module `src/`. |
| Muốn reset sạch dữ liệu demo | Dừng app, xóa `data/recruitment.db` và các file trong `data/uploads/` (giữ `.gitkeep` và `data/sample/`), rồi chạy lại `python scripts/init_db.py`. |
| PDF báo `NEEDS_OCR` | Đây là hành vi thiết kế đúng khi gặp CV dạng ảnh scan không có lớp văn bản để tránh chấm sai điểm số. |
