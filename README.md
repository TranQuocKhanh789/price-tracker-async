# Price Tracker Async Engine

Hệ thống theo dõi lịch sử giá và cảnh báo biến động giá sản phẩm theo kiến trúc bất đồng bộ, xây dựng bằng **FastAPI**, **Redis Queue**, **Background Worker**, **PostgreSQL**, **Dashboard HTML/Tailwind CSS/Chart.js** và **Docker Compose**.

---

## Kiến trúc & Luồng xử lý

Hệ thống tách biệt pha tiếp nhận request và pha xử lý nền để giữ API phản hồi nhanh khi có nhiều snapshot hoặc đợt đẩy tải (urst):

1. **Ingestion (POST /api/v1/snapshots / Dashboard):** Nhận dữ liệu giá mới, đẩy job vào Redis queue (price_snapshot_jobs) và trả về 202 Accepted ngay lập tức.
2. **Queue (Redis):** Lưu trữ hàng đợi price_snapshot_jobs trung gian giữa API / scraper và background worker.
3. **Worker (queue_consumer.py & price_worker.py):** Đọc job từ queue, ghi snapshot mới vào PostgreSQL, cập nhật/tính toán thống kê (latest / min / max), đánh giá các WatchRule đang bật, áp dụng cooldown_minutes chống spam cảnh báo và ghi AlertLog.
4. **Telemetry & Dashboard (FastAPI + rontend/index.html):** Cung cấp API truy vấn sản phẩm (tìm kiếm, lọc danh mục, phân trang), lịch sử giá, thống kê, quản lý luật theo dõi, lịch sử cảnh báo và giao diện biểu đồ Chart.js.

Sơ đồ luồng dữ liệu:

Client / Scraper
  -> FastAPI (POST /snapshots -> 202 Accepted)
  -> Redis Queue (price_snapshot_jobs)
  -> Background Worker (queue_consumer + price_worker)
  -> PostgreSQL (Product, Snapshot, WatchRule, AlertLog)
  -> REST APIs & Dashboard (Tailwind CSS + Chart.js)

---

## Cấu trúc thư mục dự án

price-tracker/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── db/
│   │   ├── models/
│   │   ├── workers/
│   │   │   ├── queue_consumer.py
│   │   │   ├── price_worker.py
│   │   │   └── scraper_runner.py
│   │   └── main.py
│   ├── tests/
│   │   └── test_price_worker.py
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   └── index.html
├── docker-compose.yml
├── .gitignore
└── README.md

---

## Cách chạy Local

Mở các terminal (hoặc tiến trình riêng) tại thư mục C:\price-tracker\backend:

1. Cài đặt thư viện và cấu hình môi trường:
   pip install -r requirements.txt
   copy .env.example .env

2. Chạy Backend API:
   uvicorn app.main:app --reload

3. Chạy Background Worker:
   python -u -m app.workers.queue_consumer

4. Chạy Scraper giả lập đẩy snapshot vào queue:
   python -m app.workers.scraper_runner --limit 10

5. Chạy kiểm thử tự động:
   python -m pytest -q

---

## Cách chạy bằng Docker Compose

Tại thư mục gốc C:\price-tracker:

docker compose up --build

Docker Compose sẽ khởi tạo đồng bộ các dịch vụ postgres, edis, pi (cổng 8000) và worker kèm healthcheck và volume dữ liệu pgdata.

---

## Mở rộng & Trách nhiệm sau giai đoạn cốt lõi (New Responsibility)

Sau khi hoàn thiện lõi bất đồng bộ, dashboard, bộ kiểm thử và cấu hình Docker Compose, các trách nhiệm mở rộng tiếp theo gồm:

- **Mở rộng luật cảnh báo & kênh thông báo:** Bổ sung thêm các loại điều kiện biến động giá nâng cao và gửi cảnh báo qua kênh ngoài (webhook, email, chat).
- **Tăng độ tin cậy hàng đợi:** Bổ sung cơ chế retry giới hạn số lần thử và hàng đợi công việc lỗi (dead-letter queue) khi xử lý job gặp sự cố.
- **Mở rộng thu thập dữ liệu & giám sát:** Kết nối thêm nguồn dữ liệu thực tế và theo dõi metrics độ trễ queue, thông lượng worker khi mở rộng quy mô.