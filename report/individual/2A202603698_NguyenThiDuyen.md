# Báo cáo Day 24 · Track 3 · Nguyen Thi Duyen · 2A202603698

Fork: https://github.com/duyen26912/K5-L3A-Track3-Day24-NguyenThiDuyen-2A202603698-MCP-A2A-AI-Gateway

## 0. Dự đoán (viết và commit TRƯỚC khi chạy thí nghiệm)

Commit dự đoán: <điền mã commit>

Cơ sở để dự đoán, lấy từ lần chạy `dev` cuối cùng (server không lỗi, `workflow_sha` 6c02a315ddbb):
`requests` = 416, `server_calls` = 416, `retries` = 0, `fallback_cases` = 0. Theo `RetryPolicy`
mặc định, mỗi lời gọi được thử tối đa 3 lần, và chỉ lỗi transient (chuỗi `503`, `unavailable`,
`try again`) mới được retry. Với tỉ lệ lỗi `p`, số lần retry kỳ vọng của một lời gọi là
`p + p²`, và xác suất một lời gọi hỏng cả 3 lần là `p³`.

| Điều kiện | Dự đoán `retries` | Dự đoán `fallback_cases` | Vì sao |
|---|---|---|---|
| `fault=0` | 0 | 0 | Server không tiêm lỗi nên không lời gọi nào cần retry; `server_calls` = `requests` ≈ 416, giống lần chạy `dev`. |
| `fault=0.05` | khoảng 22 (khoảng 15–30) | 0 | Retry kỳ vọng = 416 × (0,05 + 0,05²) ≈ 22. Xác suất một lời gọi hỏng cả 3 lần là 0,05³ = 0,000125, nhân 416 lời gọi ≈ 0,05 lời gọi, nên gần như không case nào mất evidence. `server_calls` ≈ 416 + 22 ≈ 438. |
| `fault=0.2` | khoảng 100 (khoảng 80–120) | 0 | Retry kỳ vọng = 416 × (0,2 + 0,2²) ≈ 100. Xác suất hỏng cả 3 lần là 0,2³ = 0,008, nhân 416 ≈ 3 lời gọi, nên `failures` khoảng 2–5 và khoảng 2–5 case bị hạ cấp. Tuy vậy `fallback_cases` vẫn là 0, vì agent gọi tool bằng `gateway.try_call(...)`: lời gọi hỏng hẳn trả `ToolOutcome(ok=False)` thay vì raise `GatewayError`, agent tự hạ cấp case về `insufficient_evidence` / `needs_investigation` (cause `*_SOURCE_UNAVAILABLE`), nên CLI không ghi fallback. Số case bị ảnh hưởng sẽ thấy ở cột `failures` và trong `outputs/`, không phải ở `fallback_cases`. |

Dự đoán phụ: ở `fault=0.2`, `requests` có thể nhỏ hơn 416 một chút, vì case nào bị hạ cấp sớm
(vd `get_order` hỏng cả 3 lần) thì không gọi tiếp các tool sau. Thời gian chạy dài hơn rõ rệt (khoảng 1–2
phút) vì backoff 0,5 s → 1 s giữa các lần thử.

Sau khi chạy: dự đoán nào sai, sai vì cơ chế gì?

<điền đối chiếu>

## 1. Thí nghiệm độ bền

Số lấy từ `results/runs.csv` (cột `note`, `requests`, `server_calls`, `retries`, `failures`,
`fallback_cases`).

| `note` | `workflow_sha` | `requests` | `server_calls` | `retries` | `failures` | `fallback_cases` |
|---|---|---|---|---|---|---|
| `fault=0` | <điền> | <điền> | <điền> | <điền> | <điền> | <điền> |
| `fault=0.05` | <điền> | <điền> | <điền> | <điền> | <điền> | <điền> |
| `fault=0.2` | <điền> | <điền> | <điền> | <điền> | <điền> | <điền> |

Giải thích bằng số (nêu metric và điều kiện cho mọi so sánh):

- Retry che được lỗi tới mức `fault` nào? <điền>
- Vì sao `server_calls` lớn hơn `requests` khi có lỗi, và lớn hơn bao nhiêu? <điền>
- Case nào bị fallback ở `fault=0.2`, và điều đó ảnh hưởng gì tới kết luận của case? <điền>

## 2. Naive so với resilient (`day24 simulate`)

<điền bảng kết quả `day24 simulate`>

Một kịch bản naive crash hoặc gọi trùng, và cơ chế nào trong `resilience.py` sửa nó: <điền>

## 3. Phân tích 3 case

Mỗi case: lời khách nói gì, agent nào gọi tool nào, `evidence_ref` nào, kết luận và confidence.

### 3.1 Một case `insufficient_evidence`

<điền case_id và phân tích>

### 3.2 Một case có `data_conflicts`

<điền case_id và phân tích>

### 3.3 Một case bạn làm sai hoặc không chắc

<điền case_id, vì sao sai hoặc không chắc, sẽ sửa thế nào>

## 4. Giới hạn

Bài là **mô phỏng**. Với mỗi phần, nêu một hệ quả cụ thể cho kết luận của bạn:

| Phần mô phỏng | Hệ quả cho kết luận |
|---|---|
| Dữ liệu theo cấu trúc Olist, có tình huống được tiêm thêm | <điền> |
| Lời khiếu nại sinh từ mẫu câu | <điền> |
| Gateway chạy local, lỗi tiêm ngẫu nhiên theo `--fault-rate` | <điền> |
| Chấm bằng scorer so với đáp án có sẵn | <điền> |

## 5. Ghi nhận hỗ trợ

AI đã dùng (công cụ, cho phần nào), tài liệu đã đọc, người đã trao đổi:

<điền>

## 6. Bonus (nếu làm)

<điền: bài nào, thư mục `advanced/...`, cách chạy, ảnh chụp hoặc GIF, test>
