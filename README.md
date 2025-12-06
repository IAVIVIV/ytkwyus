# YT Keyword Trends (Flask + underthesea + MySQL)

- Lấy **video “nổi bật trong ngày”** theo **VN** bằng YouTube Data API v3 `videos.list(chart=mostPopular, regionCode=VN)`.
- Thu thập bình luận bằng `commentThreads.list(videoId=...)`.
- Tiền xử lý tiếng Việt (underthesea), tạo n-gram, tính **TF-IDF + burst score** theo **time bucket** (12h/24h) để ra **từ/cụm từ khóa nổi bật**.
- Tra cứu keyword trong DB, xem thống kê, video liên quan.
- Khi click keyword: gọi **OpenAI (Responses API)** hoặc **Gemini (generateContent)** để sinh mô tả, có **cache** để giảm chi phí.

---

## 0) Yêu cầu hệ thống

- Windows 10/11
- Python 3.10+ (khuyến nghị 3.10)
- XAMPP (MySQL/MariaDB) hoặc MySQL Server 8+
- Một API key:
  - YouTube Data API v3 (API key)
  - OpenAI API key hoặc Gemini API key (có thể để trống nếu chưa cần LLM)

---

## 1) Cấu trúc dự án

ytkw/
  requirements.txt
  .env.example
  README.md
  run.py
  run_once.py
  src/
    ytkw/
      __init__.py
      config.py
      db.py
      models.py
      youtube_client.py
      preprocess.py
      keywords.py
      scoring.py
      ingest.py
      stats_job.py
      rate_limit.py
      llm/
        __init__.py
        service.py
      web/
        __init__.py
        app.py
        routes.py
        templates/
          base.html
          dashboard.html
          keywords.html
          keyword_detail.html
          video_detail.html
          status.html
  tests/
    test_preprocess.py
    test_scoring.py
    test_bucket.py

## 2) Cài đặt

### 2.1 Tạo virtualenv + cài dependencies
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt

## 3) MySQL (XAMPP) setup
### 3.1 Tạo database trong phpMyAdmin
CREATE DATABASE ytkw CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

### 3.2 Tạo file .env và điền API_KEY

## 4) Khởi tạo DB schema
.\.venv\Scripts\python.exe -m ytkw.cli init-db

## 5) Chạy thử
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe run_once.py
_
## 6) Chạy Website (Local + Scheduler)
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe run.py

## 7) Test
.\.venv\Scripts\pytest.exe -q