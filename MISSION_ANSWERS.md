# Bài thực hành Day 14 — Deployment, Benchmark & Observability

**Họ tên** Duong Van Cong · **MSSV** 2A202603468 · **Lớp** K5-L3A  
**Ngày thực hành** 30/11/2026

## Part 1 — Localhost vs Production

### Exercise 1.1 — Anti-pattern trong bản develop

1. API key và thông tin kết nối database nằm trực tiếp trong mã nguồn ở `develop/app.py`, dòng 17–18. Người đọc repo có thể lấy được credential nếu dùng giá trị thật.
2. App in key ra stdout ở `develop/app.py:34`. Credential có thể đi tiếp vào hệ thống thu thập log.
3. Chế độ debug và reload được cấu hình cố định, gây reloader không cần thiết khi chạy production.
4. Uvicorn bind `localhost` và dùng port cố định, nên container hoặc host bên ngoài khó truy cập và nền tảng không thể cấp port qua env.
5. Thiếu liveness và readiness, nên nền tảng khó phân biệt process còn sống với instance đã sẵn sàng nhận traffic.
6. App dùng `print()` cho log, thiếu mức log và cấu trúc để tìm kiếm. App cũng chưa có lifespan để dọn tài nguyên khi dừng.

### Exercise 1.2–1.3 — Chạy và so sánh

`POST /ask?question=Hello` trên develop trả **200** và một câu trả lời mock. Trên production, `GET /health` trả **200** với `status=ok`, và `GET /ready` trả **200** với `ready=true`.

| Hạng mục | Develop | Production | Ý nghĩa |
|---|---|---|---|
| Config | Giá trị cứng trong app | Đọc env qua lớp `Settings` | Dùng cùng image cho nhiều môi trường |
| Health | Chưa có probe | `/health`, `/ready` | Kiểm tra process và khả năng nhận traffic |
| Logging | `print()`, có in key mẫu | Log JSON và mức log theo config | Dễ lọc theo sự kiện, hạn chế rò rỉ credential |
| Shutdown | Chưa có hook dọn tài nguyên | Hook startup/shutdown qua lifespan | Uvicorn điều phối request đang xử lý rồi gọi cleanup |

## Part 2 — Docker

### Exercise 2.1 — Dockerfile cơ bản

1. Base image là `python:3.11`.
2. Working directory là `/app`.
3. Copy `requirements.txt` trước source để Docker tái sử dụng layer đã cài dependencies khi chỉ đổi mã ứng dụng.
4. `ENTRYPOINT` xác định chương trình chính. `CMD` cung cấp lệnh mặc định hoặc đối số mặc định và có thể được thay bằng lệnh khi chạy container.

### Exercise 2.2–2.3 — Build, chạy và đo kích thước

`POST /ask?question=Hello` trên container develop trả `HTTP/1.1 200 OK` và JSON có trường `answer`.

| Image | Kích thước từ Docker | MiB |
|---|---:|---:|
| `day14-develop` | 1,667,788,118 byte | 1,590.53 |
| `day14-advanced` | 239,815,506 byte | 228.71 |

Image advanced nhỏ hơn **85.62%**. Stage builder cài compiler, header và dependencies. Stage runtime lấy Python slim, copy package đã cài và source cần thiết, nên compiler và cache của stage build không nằm trong image chạy.

### Exercise 2.4 — Compose

```text
Client → Nginx :80 → Agent :8000
                         ├─ Redis :6379
                         └─ Qdrant :6333
```

Nginx là điểm vào từ máy host. Agent, Redis và Qdrant dùng chung mạng Compose. Redis và Qdrant qua health check trước khi agent khởi động. App mẫu khai báo endpoint hai dependency trong Compose. Các lượt gọi thử dùng mock LLM. Qua Nginx, `GET /health` và `POST /ask` với JSON đều trả `HTTP/1.1 200 OK`.

## Part 3 — Cloud deployment

Thông tin triển khai và kiểm tra endpoint nằm ở [DEPLOYMENT.md](DEPLOYMENT.md).

- **Exercise 3.1 · Railway.** Agent và Redis đã chạy trong cùng môi trường `production`. Trên URL public, `/health` và `/ready` đều trả 200. `POST /ask` trả 401 khi thiếu API key và trả 200 khi key hợp lệ. Kết quả triển khai được ghi trong [DEPLOYMENT.md](DEPLOYMENT.md).
- **Exercise 3.2 · Render.** `render.yaml` mô tả cả web service và Redis tương thích Key Value. API key được nền tảng tạo và `REDIS_URL` được tham chiếu từ connection string của service nội bộ.
- **Exercise 3.3 · Cloud Run.** `cloudbuild.yaml` chạy pytest, build image theo commit SHA và tag latest, đẩy image rồi chạy `gcloud run deploy` với image theo SHA. Agent lấy secret từ Secret Manager. `service.yaml` mô tả một manifest triển khai riêng, gồm concurrency 80, 1–10 instance và probe `/health` cùng `/ready`.

## Part 4 — API Security

### Exercise 4.1–4.3 — Xác thực và giới hạn request

Kết quả gọi API mẫu trên máy cục bộ:

```text
API key thiếu                  401
API key hợp lệ                 200
POST /auth/token               200
POST /ask thiếu JWT            401
POST /ask với JWT hợp lệ       200 × 10
POST /ask lần thứ 11           429
```

Phản hồi 429 báo limit **10**, cửa sổ **60 giây** và thời gian chờ **59 giây** tại lần gọi đã đo. JWT giúp server kiểm tra chữ ký, hạn dùng và vai trò từ claims.

### Exercise 4.4 — Cost guard

Part 6 kiểm tra chi phí theo ngày UTC trong Redis trước khi gọi LLM. Sau khi mock trả kết quả, app ước tính token bằng số từ, áp đơn giá riêng cho input/output rồi cộng vào Redis. Request mới nhận 402 khi bộ đếm đã chạm ngưỡng. Các request đồng thời đã qua bước kiểm tra có thể cộng thêm chi phí, nên đây là ngưỡng chặn request mới. Rate limit giới hạn số lượt gọi, còn cost guard kiểm soát chi phí đã ghi nhận. Bộ chấm Part 6 xác nhận HTTP 402 với ngân sách thử rất nhỏ.

## Part 5 — Scaling & Reliability

- **5.1.** Bản develop trả HTTP 200 cho `/health` và `/ready`. Liveness kiểm tra process. Readiness xác định instance có thể nhận traffic. Ở Part 6, ngắt Redis làm `/ready` trả 503 trong khi `/health` tiếp tục trả 200.
- **5.2.** Gửi hai request tới bản develop, đợi 0,5 giây rồi gửi SIGTERM. Cả hai trả 200 và process thoát với mã 0.
- **5.3.** Lưu session trong Redis để các replica có thể đọc và cập nhật cùng một lịch sử. Nếu lưu trong RAM, dữ liệu bị chia theo process và biến mất khi instance khởi động lại.
- **5.4.** Nginx phân phối 5 request qua 3 replica. Thứ tự quan sát là `55fdb7 → 0fecc1 → 9a458f → 55fdb7 → 0fecc1`.
- **5.5.** `test_stateless.py` đọc lại đủ **10 message** của cùng session, gồm 5 lượt người dùng và 5 lượt assistant.

## Part 6 — Production-ready Agent

Chạy `check_production_ready.py` trong container Linux kết nối với Docker Desktop để kiểm tra cả lúc build image lẫn lúc agent chạy. Bài kiểm tra dùng Redis tạm thời và 2 Uvicorn worker. Dưới đây là kết quả kiểm tra kỹ thuật.

```text
📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
```

Kích thước image theo script là **238 MB**. Rate limit trả 429 sau 5 request theo cấu hình thử và vẫn chặn sau khi agent restart. SIGTERM giữ request đang chạy tới HTTP 200. `docker stop` hoàn tất trong **0,9 giây** với mã thoát 0.

## AI log

Em dùng AI để hỏi đáp và làm rõ các khái niệm trong bài lab.

