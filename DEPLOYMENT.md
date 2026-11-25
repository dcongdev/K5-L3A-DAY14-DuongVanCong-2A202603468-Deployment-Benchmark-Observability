# Báo cáo thực hành Day 14 — Triển khai agent

## Kết quả kiểm tra cục bộ

Agent Part 6 chạy cùng Redis qua Docker Compose. Bảng dưới ghi kết quả kiểm tra health, kết nối Redis và xác thực API trên máy thực hành.

| Kiểm tra | Kết quả local |
|---|---:|
| `GET /health` | 200 |
| `GET /ready` | 200 |
| `POST /ask` thiếu API key | 401 |
| `POST /ask` có API key hợp lệ | 200 |

## Cấu hình

| Biến | Cách đặt |
|---|---|
| `PORT` | Railway tự cấp. Dockerfile đọc từ env, mặc định 8000. |
| `ENVIRONMENT` | `production` trên cloud. |
| `REDIS_URL` | Tham chiếu `${{Redis.REDIS_URL}}` nếu service Redis tên `Redis` và dùng địa chỉ private. Compose dùng `redis://redis:6379/0`. |
| `AGENT_API_KEY` | Tạo giá trị riêng và đặt trong Variables của service agent. |
| `RATE_LIMIT_PER_MINUTE` | Mặc định 10 request mỗi phút cho mỗi key. |
| `DAILY_BUDGET_USD` | Mặc định 1 USD mỗi ngày UTC. |
| `LOG_LEVEL` | Mặc định `INFO`. |

## Railway

Agent đã được triển khai trên Railway trong project `hearty-dream`, môi trường `production`, service `bountiful-sparkle`. [URL public của agent](https://bountiful-sparkle-production-35e97c29.up.railway.app)

| Kiểm tra trên URL public | Kết quả |
|---|---|
| `GET /health` | 200 |
| `GET /ready` | 200 |
| `POST /ask` thiếu API key | 401 |
| `POST /ask` có API key hợp lệ | 200 |

Tạo một project có Redis và một service agent. Đặt các biến cấu hình trên service agent. Liên kết Railway CLI với service agent, upload thư mục Part 6 và cấp domain.

```bash
cd 06-lab-complete
railway link
railway up . --path-as-root
railway domain
```

`railway.toml` chọn Dockerfile và dùng `/health` để kiểm tra tiến trình. Sau khi cấp domain, kiểm tra thêm `/ready` để xác nhận Redis hoạt động. Có thể dùng Blueprint trong `06-lab-complete/render.yaml` nếu triển khai qua Render.

- [Railway CLI deploy](https://docs.railway.com/cli/up)
- [Railway Redis](https://docs.railway.com/databases/redis)

## Lệnh kiểm tra

Trong terminal, đặt `BASE` thành URL service và nạp `AGENT_API_KEY` từ nơi lưu secret. Thay `BASE` bằng `http://127.0.0.1:8000` nếu chạy local với port mặc định.

```bash
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' -d '{"question":"Hello"}'
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" \
  -d '{"question":"Hello"}'
```

Kết quả trên Railway theo thứ tự là 200, 200, 401, 200. [Ảnh kiểm thử có API key](screenshots/test.png)

[Dashboard Railway với agent và Redis cùng Online](screenshots/dashboard.png) · [Tab Deployments hiển thị trạng thái Active và Deployment successful](screenshots/running.png)

