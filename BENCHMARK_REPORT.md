# Báo cáo thực hành Day 14 — Benchmark & Observability

**Họ tên** Duong Van Cong · **Ngày chạy** 30/11/2026  
**Môi trường** Windows, Docker Desktop 29.9.3, container Linux với Python 3.11 (8 CPU, khoảng 7,6 GiB RAM cho Docker). Các bài chạy trên máy cục bộ và có lúc chia sẻ tài nguyên với các tác vụ Docker khác.

## 1. SLO của agent

Bài thực hành đo hai phiên bản của cùng một agent mock. v1 trả lời trực tiếp, còn v2 truy xuất tài liệu trước khi trả lời. Phần sau kiểm tra agent dưới tải và dùng metrics, trace, log để tìm nguyên nhân khi có lỗi hoặc request chậm.

| SLI | Mục tiêu | Lý do |
|---|---|---|
| p95 latency `/ask` | ≤ 500 ms | Đặt giới hạn cho trải nghiệm của đa số request |
| Error rate `/ask` | ≤ 2% | Cho phép tỷ lệ nhỏ lỗi mock và phát hiện khi lỗi vượt ngưỡng |
| Accuracy golden dataset | ≥ 80% và không regression | Ngưỡng quality gate mặc định khi so baseline |
| Accuracy v2 sau khi sửa | 100% và không regression | Mục tiêu bài tập trên toàn bộ 23 câu |

Ngưỡng trên dùng cho benchmark và eval local. Stack production có alert riêng theo cửa sổ Prometheus, gồm error rate > 5% và p95 > 1 giây khi kéo dài đủ thời gian.

## 2. Benchmark hiệu năng local

### Exercise 7.1 — Metrics của agent

Sau một request có câu hỏi dài 35 ký tự, scrape `/metrics` trả:

```text
agent_question_length_chars_count 1.0
agent_question_length_chars_sum 35.0
agent_question_length_chars_bucket{le="50.0"} 1.0
agent_in_flight_requests 0.0
http_requests_total{method="GET",route="unmatched",status="404"} 2.0
```

`http_requests_total` là Counter, `agent_in_flight_requests` là Gauge, `agent_question_length_chars` là Histogram. Hai URL lạ cùng tăng một series `route="unmatched"`. Nếu dùng URL thực làm label, hàng nghìn đường dẫn lạ có thể tạo hàng nghìn series, làm tăng chi phí lưu trữ và truy vấn. Histogram độ dài dùng bucket hữu hạn để theo dõi phân bố mà không tăng cardinality theo từng độ dài.

### 2.1. Concurrency và latency

Mỗi lượt gửi 300 request trên v2 với `MOCK_SLOW_RATE=0.03` và `MOCK_ERROR_RATE=0.01`.

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---:|---:|---:|---:|---:|---:|---|
| 1 | 4.36 | 193.1 | 226.8 | 1693.2 | 1.33% | PASS |
| 10 | 30.43 | 223.8 | 359.0 | 1771.2 | 1.00% | PASS |
| 50 | 25.62 | 1147.1 | 4971.0 | 7021.1 | 1.33% | FAIL |
| 100 | 27.27 | 2513.9 | 9159.7 | 9715.6 | 0.67% | FAIL |

Ở mức 10 request đồng thời, em thấy RPS tăng từ 4,36 lên 30,43 so với mức 1. Khi lên 50 và 100, p95 tăng mạnh mà RPS không tăng theo. Đây là dấu hiệu bão hòa trong phép đo cục bộ. Muốn xác định nút thắt nằm ở client, event loop hay tài nguyên máy thì cần đo thêm trong môi trường cô lập.

### 2.2. Tail latency

300 request mỗi lượt, concurrency 20, giữ `MOCK_ERROR_RATE=0.01`.

| `MOCK_SLOW_RATE` | Avg (ms) | p95 (ms) | p99 (ms) |
|---:|---:|---:|---:|
| 0 | 204.9 | 283.3 | 371.6 |
| 0.03 | 272.9 | 419.5 | 1720.4 |
| 0.1 | 378.9 | 1711.8 | 1734.1 |

Khi tỷ lệ slow tăng từ 0 lên 3%, p99 từ 371,6 lên 1.720,4 ms trong khi p95 vẫn dưới 500 ms. Ở mức 10%, nhóm request chậm đủ lớn để đẩy cả p95 lên trên 1,7 giây. Average ở lượt đó vẫn dưới 500 ms, nên dùng average riêng sẽ bỏ qua vi phạm.

## 3. Benchmark chất lượng

Chạy trên một golden dataset cố định. Tắt lỗi mock ngẫu nhiên trong các lượt eval để so chất lượng câu trả lời. Giữ cơ chế slow request, vì vậy p95 của 23 mẫu có thể dao động đáng kể.

| Chỉ số | Agent v1 | Agent v2 | Agent v2 sau khi sửa KB |
|---|---:|---:|---:|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 56.6 | 109.0 | 114.4 |
| Tổng cost (USD) | 0.000397 | 0.000760 | 0.000797 |
| Cost / câu đúng (USD) | 0.00039735 | 0.00003619 | 0.00003465 |
| p95 (ms) | 187.3 | 1561.3 | 1543.6 |
| Quality gate | FAIL | PASS | PASS |

| Câu sai ban đầu | Keyword không có trong câu trả lời | Sửa knowledge base |
|---|---|---|
| `security-02` | token, hết hạn, chữ ký | Thêm tài liệu giải thích cấu trúc, chữ ký và hạn dùng JWT so với API key |
| `scaling-03` | cpu, memory, custom metrics | Thêm tài liệu về chỉ số điều khiển Kubernetes HPA |

v2 dùng nhiều token hơn vì đưa context vào prompt. Tổng chi phí giả lập cao hơn, còn chi phí trên mỗi câu đúng giảm từ 0,00039735 xuống 0,00003465 USD. Khi chạy lại v1 với baseline v2 đã sửa, quality gate phát hiện **22 regression** và thoát **mã 1**. Workflow [Agent quality gate](.github/workflows/eval.yml) khởi động v2 rồi chạy eval với ngưỡng 85% và baseline v2 đã sửa. Baseline đạt 23/23 nên điều kiện không regression vẫn giữ đủ 23 câu đúng. Lệnh của job đã chạy local và đạt 23/23. Khi cấu hình job thành required check trên GitHub, exit code 1 sẽ chặn merge.

## 4. Observability stack

### 4.1. Dashboard và metric

Ở cấu hình v2 mặc định với **30 user** qua Locust và **2 replica**, Prometheus đo p95 **291.9 ms** và average **219.8 ms**. P95 cao hơn average vì một phần request cần nhiều thời gian hơn nhóm thông thường. Nginx phân phối khá đều với **9.24 và 9.36 RPS** ở hai replica. Input đạt **1423.92 token/s**, output **746.32 token/s** vì input gồm câu hỏi, system prompt và tài liệu truy xuất. Gọi `GET /metrics` qua cổng Nginx trả **404**. Prometheus scrape trực tiếp từng agent trong mạng nội bộ. [Dữ liệu đo](reports/observability_snapshot.json)

Ảnh Grafana chụp khi chạy thí nghiệm A+B cho thấy traffic **7,5 RPS**, error rate **19,17%**, p95 **1,90 giây** và ba instance đang up. Đường average tiếp tục thấp hơn nhiều so với p95. Log, metric và trace giải thích các khía cạnh khác nhau của cùng một request.

- [Grafana khi có tải](screenshots/grafana-dashboard.png)
- [Trace chậm trong Jaeger](screenshots/jaeger-slow-trace.png)
- [Trace lỗi có event exception](screenshots/jaeger-error-trace.png)
- [Prometheus với hai alert cùng firing](screenshots/prometheus-alert-firing.png)

### 4.2. Thí nghiệm lỗi và cảnh báo

Dùng Locust với 15 user và ramp-up 5 user/giây. A và B được áp dụng cùng lúc để quan sát hai alert. Sau đó đặt tỷ lệ lỗi và tỷ lệ slow về mặc định, đổi model để thử C rồi pause một instance để thử D. Thời gian ghi từ lúc bắt đầu thay đổi tới khi truy vấn Prometheus thấy alert firing. Kết quả có độ phân giải xấp xỉ 5 giây.

| Thí nghiệm | Thay đổi | Alert quan sát | Thời gian (giây) | Dấu hiệu đo được |
|---|---|---|---:|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 93.8 | Error rate 19.66% tại lần đầu thấy firing |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | 149.0 | p95 1.90 giây tại lần đầu thấy firing |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` | 164.9 | Burn rate 7.84 USD/giờ tại lần đầu thấy firing |
| D | Pause một instance | `AgentInstanceDown` | 40.3 | Prometheus ghi hai target `up=1` và một target `up=0` |
| E | `AGENT_VERSION=v1` | Không có alert dành cho chất lượng | — | `agent_info` chỉ còn v1 và không còn series retrieval trong cửa sổ đo. Alert chi phí từ thí nghiệm C vẫn còn firing trong cửa sổ 5 phút |

`promtool test rules` trả `SUCCESS`. Trong D, container pause vẫn xuất hiện trong DNS nhưng scrape không được, nên hiện `up=0`. Nếu container bị stop và biến mất khỏi discovery, biểu thức `up == 0` có thể mất series của target đó. Metric trên agent cũng không nhìn thấy mọi lỗi do Nginx phát ra. Khi chất lượng giảm như E, cần eval trên golden dataset trước khi deploy hoặc eval định kỳ trên dữ liệu đại diện.

### 4.3. Debug bằng trace

- **Trace chậm** `c0d0da503d7fc2e70c7e8fe6a7c12060` kéo dài **1727.1 ms**. Span `chat mock-llm-small` mất **1698.4 ms**, khoảng **98.3%** tổng thời gian. Thời gian chủ yếu nằm ở lời gọi mock LLM.
- **Trace lỗi** `bd9cbce9081297e9357135009be640ab` trả **HTTP 503**. Span `chat mock-llm-small` ghi event `exception` với thông báo lỗi upstream mock.

Log ứng dụng đối chiếu theo cùng `trace_id`:

```jsonl
{"ts":"2026-11-30T20:36:40.018102+07:00","level":"INFO","service":"observable-agent","instance":"cb2f832cfba1","event":"llm_call","trace_id":"c0d0da503d7fc2e70c7e8fe6a7c12060","span_id":"fedf1f5da40b9797","request_id":"d4220db76edf","model":"mock-llm-small","agent_version":"v2","input_tokens":95,"output_tokens":55,"cost_usd":4.7E-05,"llm_ms":1697.9}
{"ts":"2026-11-30T20:36:50.059327+07:00","level":"INFO","service":"observable-agent","instance":"cb2f832cfba1","event":"llm_error","trace_id":"bd9cbce9081297e9357135009be640ab","span_id":"77261edaaa0d910f","request_id":"1628f6aac609","error":"Upstream LLM error: 503 Service Unavailable (mock)"}
```

Kết quả gốc nằm ở [observability_chaos.json](reports/observability_chaos.json).

## 5. Benchmark scaling

Locust headless chạy 2 phút mỗi lượt, 100 user, tăng 10 user/giây. Xác nhận số replica trước mỗi lượt và dùng `run --no-deps` để giữ số replica khi khởi chạy Locust. Hai lượt dùng cùng cấu hình mock. Bảng lấy hàng `POST /ask` trong CSV và thêm RPS tổng gồm cả probe.

| Replica | RPS `/ask` | RPS tổng | p50 (ms) | p95 (ms) | p99 (ms) | Lỗi `/ask` |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 59.21 | 65.41 | 200 | 400 | 1700 | 65/7031 (0.92%) |
| 3 | 59.37 | 65.24 | 200 | 310 | 1700 | 68/7091 (0.96%) |

Với 3 replica, p95 của `/ask` giảm từ 400 xuống 310 ms. Throughput `/ask` chỉ tăng nhẹ và p99 giữ ở 1.700 ms. Locust mô phỏng lượng user cố định có thời gian nghỉ giữa request, còn độ trễ LLM chậm được giả lập trong từng request. Tăng replica có thể giảm phần chờ xử lý, song không rút ngắn lần gọi LLM chậm. Cả hai lượt ghi nhận lỗi HTTP 503 xấp xỉ 1% do mock.

Nguồn số liệu: [1 replica](benchmark-results/scale_1_stats.csv) và [3 replica](benchmark-results/scale_3_stats.csv).

## 6. Kết luận

1. Chọn percentile theo tỷ lệ người dùng chịu ảnh hưởng. P99 phản ánh nhóm request chậm ngay cả lúc average và p95 vẫn đạt SLO.
2. Dùng trace để tìm bước chiếm thời gian, rồi dùng cùng `trace_id` để kiểm tra sự kiện trong log.
3. Kết hợp SLO hạ tầng với eval chất lượng. Một phiên bản trả lời sai vẫn có thể trả HTTP 200, fast và dùng ít token.

Khi vận hành thật, nên đo error rate ở Nginx và từ synthetic probe để thấy timeout hoặc lỗi kết nối trước khi agent nhận request. Giữ label Prometheus theo tập giá trị hữu hạn như route, status và model. Đưa `trace_id` vào log thay cho label metric để tránh tạo một time series theo từng request. Có thể dùng sampling để giảm dung lượng trace, đồng thời ưu tiên giữ trace lỗi và trace chậm.
