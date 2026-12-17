# Price Tracker Async Engine

Hệ thống theo dõi lịch sử giá và cảnh báo biến động giá sản phẩm theo kiến trúc bất đồng bộ, xây dựng bằng **FastAPI**, **Redis Queue**, **Background Worker**, **PostgreSQL**, **Dashboard HTML/Tailwind CSS/Chart.js** và **Docker Compose**.

## Kiến trúc & Luồng xử lý

Hệ thống tách biệt pha tiếp nhận request và pha xử lý nền để API phản hồi nhanh khi có nhiều snapshot hoặc đợt đẩy tải (burst):

1. **Ingestion (`POST /api/v1/snapshots` / Dashboard):** Nhận dữ liệu giá mới, đẩy job vào Redis queue (`price_snapshot_jobs`) và trả về `202 Accepted` ngay lập tức.
2. **Queue (`Redis`):** Lưu hàng đợi `price_snapshot_jobs` trung gian giữa API / scraper và worker.
3. **Worker (`queue_consumer.py` & `price_worker.py`):** Đọc job từ queue, ghi snapshot vào PostgreSQL, tính thống kê (`latest / min / max`), đánh giá `WatchRule` đang bật, áp dụng `cooldown_minutes` chống spam cảnh báo và ghi `AlertLog`.
4. **Telemetry & Dashboard (`FastAPI` + `frontend/index.html`):** Cung cấp API truy vấn sản phẩm (tìm kiếm, lọc danh mục, phân trang), lịch sử giá, thống kê, quản lý luật theo dõi, lịch sử cảnh báo và biểu đồ Chart.js.

    Client / Scraper
      -> FastAPI (POST /snapshots -> 202 Accepted)
      -> Redis Queue (price_snapshot_jobs)
      -> Background Worker (queue_consumer + price_worker)
      -> PostgreSQL (Product, Snapshot, WatchRule, AlertLog)
      -> REST APIs & Dashboard (Tailwind CSS + Chart.js)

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

## Cách chạy Local

Mở terminal tại thư mục `backend`:

    pip install -r requirements.txt
    copy .env.example .env
    uvicorn app.main:app --reload

Chạy worker, scraper và kiểm thử ở các terminal tương ứng:

    python -u -m app.workers.queue_consumer
    python -m app.workers.scraper_runner --limit 10
    python -m pytest -q

## Cách chạy bằng Docker Compose

Tại thư mục gốc dự án:

    docker compose up --build

## Mở rộng & Trách nhiệm sau giai đoạn cốt lõi (New Responsibility)

- **Luật & kênh thông báo:** Bổ sung thêm điều kiện biến động giá nâng cao và gửi cảnh báo qua webhook, email hoặc chat.
- **Độ tin cậy hàng đợi:** Thêm cơ chế retry có giới hạn và hàng đợi xử lý job lỗi (`dead-letter queue`).
- **Nguồn dữ liệu & giám sát:** Kết nối thêm nguồn dữ liệu thực tế và theo dõi độ trễ queue, thông lượng worker khi mở rộng quy mô.
