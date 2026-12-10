# Báo cáo Day 24 · Track 3 · Nguyen Thi Duyen · 2A202603698

Fork: https://github.com/duyen26912/K5-L3A-Track3-Day24-NguyenThiDuyen-2A202603698-MCP-A2A-AI-Gateway

## 0. Dự đoán (viết và commit TRƯỚC khi chạy thí nghiệm)

Commit dự đoán: 0b59b46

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

| Điều kiện | Dự đoán | Thực tế (`runs.csv`) | Đúng/sai |
|---|---|---|---|
| `fault=0` | `retries` 0, `fallback_cases` 0 | `retries` 0, `fallback_cases` 0 | Đúng |
| `fault=0.05` | `retries` khoảng 22 (15–30), `fallback_cases` 0 | `retries` 17, `fallback_cases` 0 | Đúng (trong khoảng) |
| `fault=0.2` | `retries` khoảng 100 (80–120), `failures` 2–5, `fallback_cases` 0 | `retries` 105, `failures` 1, `fallback_cases` 0 | `retries` và `fallback_cases` đúng; `failures` thấp hơn dự đoán |
| `fault=0.2` (dự đoán phụ) | `requests` < 416 | `requests` 416 | Sai |

Hai chỗ sai và cơ chế:

1. **`failures` ở `fault=0.2` là 1, thấp hơn khoảng 2–5 đã dự đoán.** Kỳ vọng là 416 × 0,2³ ≈ 3,3
   lời gọi hỏng cả 3 lần, nhưng số lần hỏng hẳn là biến ngẫu nhiên có phương sai lớn khi kỳ vọng
   nhỏ: với kỳ vọng 3,3 (xấp xỉ Poisson), xác suất chỉ có 0 hoặc 1 lần hỏng là khoảng 16 %. Vì vậy
   kết quả 1 không mâu thuẫn với cơ chế retry 3 lần; khoảng dự đoán 2–5 đã quá hẹp. `retries` = 105
   khớp kỳ vọng 416 × (0,2 + 0,2²) ≈ 100, cho thấy tỉ lệ lỗi thực tế đúng khoảng 20 %.
2. **`requests` ở `fault=0.2` vẫn là 416, không giảm.** Mình dự đoán case bị hạ cấp sẽ bỏ qua các
   tool phía sau. Điều đó chỉ đúng khi lời gọi hỏng là `get_order` (agent dừng sớm). Lời gọi hỏng
   duy nhất ở lần chạy này phải nằm ở cuối luồng của case (vd `get_policy` hoặc `get_shipment`),
   nên không có lời gọi nào phía sau bị bỏ và `requests` giữ nguyên 416.

Dự đoán quan trọng nhất là `fallback_cases` = 0 kể cả ở `fault=0.2`, và nó đúng: lời gọi hỏng hẳn
được `gateway.try_call(...)` trả về `ok=False` thay vì raise `GatewayError`, nên CLI không ghi
fallback; agent tự hạ cấp case đó và lỗi chỉ hiện ở cột `failures` (= 1).

## 1. Thí nghiệm độ bền

Số lấy từ `results/runs.csv` (cột `note`, `requests`, `server_calls`, `retries`, `failures`,
`fallback_cases`).

| `note` | `workflow_sha` | `requests` | `server_calls` | `retries` | `failures` | `fallback_cases` |
|---|---|---|---|---|---|---|
| `fault=0` | 6c02a315ddbb | 416 | 416 | 0 | 0 | 0 |
| `fault=0.05` | 6c02a315ddbb | 416 | 433 | 17 | 0 | 0 |
| `fault=0.2` | 6c02a315ddbb | 416 | 521 | 105 | 1 | 0 |

Cả 3 lần chạy dùng cùng code (`workflow_sha` 6c02a315ddbb) và chạy sau commit dự đoán `0b59b46`.
Lần chạy chấm điểm là `final` (server không lỗi, 10:08:53 UTC): `requests` 416, `server_calls` 416,
`retries` 0, `failures` 0, `fallback_cases` 0.

Giải thích bằng số (nêu metric và điều kiện cho mọi so sánh):

- **Retry che được lỗi tới mức `fault` nào?** Ở `fault=0.05`, retry che toàn bộ lỗi: 17 lần retry,
  `failures` 0, `fallback_cases` 0, nên cả 100 case có đủ evidence. Ở `fault=0.2`, retry che được
  105 lỗi nhưng còn `failures` 1 (một lời gọi hỏng cả 3 lần, xác suất 0,2³ = 0,8 % mỗi lời gọi).
  Như vậy với 3 lần thử, retry che gần như hết lỗi ở `fault=0.05` và bắt đầu để lọt lỗi từ khoảng
  `fault=0.2`, khi số lời gọi × p³ (416 × 0,008 ≈ 3,3) đã lớn hơn 1.
- **Vì sao `server_calls` lớn hơn `requests` khi có lỗi, và lớn hơn bao nhiêu?** `requests` đếm lời
  gọi logic của agent, còn `server_calls` đếm mọi lần thật sự gửi tới server, kể cả lần retry. Ở
  cả 3 điều kiện, `server_calls` − `requests` = `retries`: 416 − 416 = 0 (`fault=0`),
  433 − 416 = 17 (`fault=0.05`, +4,1 %), 521 − 416 = 105 (`fault=0.2`, +25,2 %). `cache_hits` = 0
  ở mọi điều kiện vì trong một case không agent nào gọi lại cùng `(case_id, tool, args)`, nên
  idempotency không giảm được lời gọi nào ở bài này.
- **Case nào bị fallback ở `fault=0.2`, và điều đó ảnh hưởng gì tới kết luận của case?**
  `fallback_cases` = 0: không case nào bị CLI ghi fallback, vì agent dùng `try_call`. Có 1 lời gọi
  hỏng hẳn (`failures` = 1); case chứa lời gọi đó bị agent hạ cấp về `insufficient_evidence` /
  `needs_investigation` (cause dạng `*_SOURCE_UNAVAILABLE`, confidence 0,2, hoàn 0 BRL) thay vì kết
  luận đúng loại vấn đề, nên ở lần chạy đó case này sẽ mất điểm nghiệp vụ. Mình không xác định được
  case_id cụ thể vì lần chạy `final` đã ghi đè `outputs/` và `traces/`; lần sau nên lưu lại stderr
  hoặc trace của lần chạy `fault=0.2` trước khi chạy tiếp. Lần chạy `final` (`fault=0`) cho
  `failures` 0, nên bài nộp không có case nào bị hạ cấp do lỗi gateway.

## 2. Naive so với resilient (`day24 simulate`)

| Kịch bản | Naive | Naive calls | Resilient | Resilient calls | Retry | Dedup | LLM | Chi tiết |
|---|---|---|---|---|---|---|---|---|
| `happy_path` | OK | 4 | OK | 4 | 0 | 0 | - | |
| `transient_timeout` | CRASH | 2 | OK | 3 | 1 | 0 | - | naive: TimeoutError: get_payments timed out |
| `server_503_twice` | CRASH | 1 | OK | 4 | 2 | 0 | - | naive: get_order failed: 503 service unavailable |
| `hung_call` | OK | 2 | OK | 3 | 1 | 0 | - | |
| `full_outage` | CRASH | 2 | FALLBACK | 4 | 2 | 0 | - | transient -> insufficient_evidence |
| `not_found` | CRASH | 1 | FALLBACK | 1 | 0 | 0 | - | not_found -> insufficient_evidence |
| `bad_response` | CRASH | 2 | FALLBACK | 2 | 0 | 0 | - | invalid_response -> insufficient_evidence |
| `duplicate_calls` | OK | 5 | OK | 2 | 0 | 3 | - | |
| `llm_primary_down` | CRASH | 1 | OK | 1 | 0 | 0 | secondary | naive: LLMError: overloaded |
| `llm_bad_json` | CRASH | 1 | OK | 1 | 0 | 0 | secondary | naive: ValueError: no JSON object in response |
| `llm_all_down` | CRASH | 1 | FALLBACK | 1 | 0 | 0 | rule_fallback | LLM down -> rule |

Tổng: naive CRASH ở 8/11 kịch bản; resilient không crash kịch bản nào (7 OK, 4 FALLBACK có kiểm soát).

Một kịch bản naive crash hoặc gọi trùng, và cơ chế nào trong `resilience.py` sửa nó:

- **`server_503_twice` (naive crash):** hệ naive gọi `get_order`, nhận `503 service unavailable` và
  chết ngay sau 1 lời gọi. Trong `resilience.py`, `classify()` thấy chuỗi `503` / `unavailable` khớp
  `TRANSIENT_MARKERS` nên xếp lỗi là transient; `_call_with_retry` thử lại theo `RetryPolicy`
  (`max_attempts` 3, backoff 0,5 s → 1 s có jitter) và thành công ở lần thứ 3: 4 lời gọi, 2 retry.
  Đây chính là cơ chế đã che 105 lỗi 503 ở lần chạy `fault=0.2`.
- **`duplicate_calls` (naive gọi trùng):** hệ naive gửi 5 lời gọi tới server; hệ resilient chỉ gửi
  2, dedup 3. `idempotency_key(case_id, tool, args)` là SHA-256 của request chuẩn hoá: cùng key thì
  dùng lại kết quả đã cache hoặc nhập chung lời gọi đang chạy, nên server không bị gọi thêm.

## 3. Phân tích 3 case

Mỗi case: lời khách nói gì, agent nào gọi tool nào, `evidence_ref` nào, kết luận và confidence.

Các `evidence_ref` dưới đây lấy từ `outputs/` và `traces/trace.jsonl` của lần chạy `final`.

### 3.1 Một case `insufficient_evidence`

**L3A_MOCK_007.** Khách nói: "I paid for order 17730abfa8d9d28e57620c6e99043790 and never heard
back. What happened?" (nhận ngày 2018-06-01).

| Bước (trace) | Agent | Tool / quyết định | `evidence_ref` |
|---|---|---|---|
| `task_assigned` | coordinator → order-agent | `LOOKUP_ORDER` | |
| `tool_result_consumed` | order-agent | `get_order` → `data.found = false` | `ev_MOCK_llhhiKgB0tQEeOhDADHA-X_Ee_7kDYy0` |
| `handoff` | order-agent → coordinator | `ORDER_NOT_FOUND` | |
| `verification_completed` | verifier | `PASS` | ref trên |

Kết luận: `insufficient_evidence`, `case_status = needs_investigation`, confidence 0,2, hoàn 0 BRL,
cause `ORDER_NOT_FOUND`, bên chịu trách nhiệm `unknown`, hành động `ESCALATE_TO_MANUAL_REVIEW`.

Vì sao: `get_order` trả `found = false` kèm cảnh báo "entity not found in source system". Kết quả
này vẫn là evidence (bằng chứng của sự vắng mặt) nên được trích dẫn. Đây **không** phải
`unsupported_claim`: `unsupported_claim` cần có dữ liệu nói ngược lời khách (vd case 045: khách nói
"never received" nhưng shipment ghi đã giao 2018-03-16, sớm hơn hạn 2018-04-11). Ở 007 không có
dữ liệu nào để khẳng định hay bác bỏ lời khách, nên không được đoán số tiền hay bên chịu trách nhiệm.
Order-agent dừng ngay sau `get_order`, không gọi 4 tool còn lại: khi khảo sát, cả `get_order_items`,
`get_payments`, `get_shipment`, `get_refunds` của đơn này đều `found = false`, nên gọi thêm chỉ tăng
`requests` mà không đổi kết luận. Toàn bộ 9 case có đơn không tồn tại (007, 019, 027, 028, 031,
036, 042, 061, 079) đi theo nhánh này.

### 3.2 Một case có `data_conflicts`

**L3A_MOCK_021.** Khách nói: "Order be8e82214fcaada34c6b645f54e20737 arrived 22 days late. I want
compensation."

| Bước (trace) | Agent | Tool / quyết định | `evidence_ref` |
|---|---|---|---|
| `tool_result_consumed` | order-agent | `get_order`: giao 2018-01-08 17:35, hẹn 2017-12-18 | `ev_MOCK_z583u5huTMSJ4ws68io0HPvR0fU7mMLq` |
| `tool_result_consumed` | order-agent | `get_order_items`: 1 item, `shipping_limit_date` 2017-12-04 03:31, freight 14,10 | `ev_MOCK_yhircqkkDuGgas6wxmAgqDlf6mFCzLXk` |
| `handoff` | order-agent | `ORDER_FOUND` | |
| `tool_result_consumed` | shipment-agent | `get_shipment`: giao **2018-01-09** 19:35, bàn giao 2017-11-29 18:59, `carrier_loggi` | `ev_MOCK_24inQ2SjdfHT7g0g8JqBQC0W_JkreMnL` |
| `handoff` | shipment-agent | `SHIPMENT_DELIVERED` | |
| `policy_decided` | policy-agent | `get_policy(data_sources)`: `CARRIER_TRACKING_AUTHORITATIVE` | `ev_MOCK_ms85p8VatTUxTOzOVm-_u-3rYzyCw1fj` |
| `policy_decided` | policy-agent | `get_policy(late_delivery)`: `LATE_DELIVERY_RULES` | `ev_MOCK_fi6hSBAAad_Ko0P0cO5xGER7EoybLB16` |
| `verification_completed` | verifier | `PASS` | cả 5 ref |

Xung đột: `order.order_delivered_customer_date` = 2018-01-08, còn `shipment.delivered_at` =
2018-01-09. Policy `data_sources` nói carrier tracking (shipment) được tin hơn order, nên output ghi
`data_conflicts = [{field: delivered_at, sources: [order, shipment], selected_source: shipment,
resolution_code: CARRIER_TRACKING_AUTHORITATIVE}]` và dùng ngày 2018-01-09.

Kết luận: so theo ngày lịch, 2018-01-09 trễ **22 ngày** so với 2017-12-18 (nếu dùng order thì chỉ
21 ngày; lời khách "22 days" khớp với nguồn shipment). Seller bàn giao 2017-11-29 18:59, **trước**
hạn 2017-12-04 03:31, nên lỗi thuộc hãng vận chuyển: `late_delivery_logistics`,
`action_required`, confidence 0,9, bên chịu trách nhiệm `logistics_provider` (`carrier_loggi`),
hoàn tổng `freight_value` = **14,10 BRL** (`LATE_DELIVERY_FREIGHT_REFUND`, `entity_id` = order_id).
Ở lần chạy `final` có 6 case có xung đột ngày giao (021, 022, 046, 063, 092, 094), đều xử lý như vậy.

### 3.3 Một case bạn làm sai hoặc không chắc

**L3A_MOCK_004** (không chắc). Khách nói: "My order cdcdab9c657011a188471120c6c6accf was canceled
and I still haven't received my refund." (nhận 2017-09-24 20:50).

Evidence: `get_order` → `order_status = canceled` (`ev_MOCK_4ewMgEjN26WCWre2-ZyVHFTYE7raEkQo`);
`get_payments` → 1 capture 276,48 BRL, `pay_9264a0ec3b42d1a6`
(`ev_MOCK_73Q7wEBBxzlPzjHl3rr6EnurmtGZUYE1`); `get_refunds` → refund `rf_ae86a1be1a1e77d0`
276,48 BRL, `status = pending`, `requested_at` 2017-09-17, `expected_by` 2017-10-02
(`ev_MOCK_YMp0XWbr-56Sv9mDHto4TVxHDX_iItnr`); `get_policy(refund_sla)` → 15 ngày, "No new refund;
inform the customer of the expected date" (`ev_MOCK_aLnSFMmQBaUBhEsuOu4jqq3UL_xJswgs`).

Kết luận của mình: `refund_pending`, `case_status = no_action`, confidence 0,85, hoàn 0 BRL, bên
chịu trách nhiệm `platform`, hành động `INFORM_CUSTOMER_REFUND_ETA`. Phần chắc chắn: loại vấn đề và
số tiền. Khiếu nại đến ngày 2017-09-24, trước `expected_by` 2017-10-02, nên còn trong SLA. Nếu xếp
vào `canceled_order_paid` thì sẽ hoàn thêm 276,48 BRL, tức hoàn hai lần cho cùng một khoản; vì vậy
refund-agent luôn chạy trước khi kết luận nhóm đơn huỷ.

Phần không chắc:

1. **`case_status`.** Policy nói không hoàn thêm nhưng phải báo khách ngày dự kiến. Mình chọn
   `no_action` vì không có tiền và không có thao tác trên giao dịch; nhưng việc báo khách cũng là
   một hành động, nên đáp án có thể là `action_required`.
2. **Bên chịu trách nhiệm.** Refund đang chờ cổng thanh toán xử lý; có thể đáp án là
   `payment_provider` hoặc không có bên nào có lỗi, thay vì `platform`.
3. **Mã quyết định trong trace.** Policy-agent ghi `PENDING_REFUND_WITHIN_SLA` **trước** khi
   coordinator so `received_at` với `expected_by`. Với một refund pending đã quá hạn, trace sẽ ghi mã
   này dù kết luận là `needs_investigation`. Cách sửa: so hạn trước, rồi mới gọi policy-agent với mã
   `PENDING_REFUND_WITHIN_SLA` hoặc `PENDING_REFUND_PAST_SLA`. Cả 9 case `refund_pending` ở lần chạy
   này đều còn trong hạn nên chưa bị ảnh hưởng.

Nếu scorer cho thấy đáp án khác, cách sửa là đổi `status` / `parties` trong nhánh `pending` của
`resolve_canceled_or_unavailable` và ghi lý do vào `ARCHITECTURE.md`.

## 4. Giới hạn

Bài là **mô phỏng**. Với mỗi phần, nêu một hệ quả cụ thể cho kết luận của bạn:

| Phần mô phỏng | Hệ quả cho kết luận |
|---|---|
| Dữ liệu theo cấu trúc Olist, có tình huống được tiêm thêm | Mỗi case chỉ mang đúng một loại vấn đề, với số liệu "sạch" (ở lần chạy `final`, 100 case chia đều 9–10 case cho mỗi loại trong 11 loại). Code chọn **một** nhánh cho mỗi case (đơn huỷ → thanh toán → giao hàng), nên một đơn thật vừa giao trễ vừa thu thừa sẽ chỉ được xử lý một vấn đề. Tỉ lệ case đúng ở bài này vì vậy không đại diện cho dữ liệu vận hành thật; đây là dữ liệu 2016–2018, refund và lỗi thanh toán là dữ liệu sinh. |
| Lời khiếu nại sinh từ mẫu câu | 100 lời khiếu nại chỉ thuộc 18 mẫu câu tiếng Anh, nên `classify_claim` (regex) định tuyến đúng toàn bộ. Kết quả 0 case định tuyến sai **không** chứng minh hệ thống hiểu được tin nhắn thật (nhiều ngôn ngữ, mơ hồ, sai chính tả); với tin nhắn thật, một khiếu nại thanh toán có thể bị đưa nhầm sang nhóm giao hàng. Nhóm đơn huỷ/hết hàng ít bị ảnh hưởng hơn vì được định tuyến theo `order_status` (evidence), không theo câu chữ. |
| Gateway chạy local, lỗi tiêm ngẫu nhiên theo `--fault-rate` | Lỗi chỉ là `503` độc lập, tỉ lệ đều cho mọi lời gọi, server trả lời ngay. Vì vậy retry 3 lần che được hết lỗi ở `fault=0.05` (17 retry, 0 failures) và còn 1 failure ở `fault=0.2` (105 retry). Kết luận này chỉ đúng với lỗi ngẫu nhiên độc lập: một sự cố kéo dài vài giây (lỗi liên tiếp, không độc lập) sẽ làm retry thất bại hàng loạt và nhiều case bị hạ cấp. Thí nghiệm cũng không có độ trễ mạng thật, rate limit hay dữ liệu trả về sai một phần. |
| Chấm bằng scorer so với đáp án có sẵn | Nhiều quyết định không có trong policy (bên chịu trách nhiệm của đơn huỷ là `platform`, `case_status` của `refund_pending` là `no_action`, `entity_id` của refund line thu thừa là `payment_reference`) là lựa chọn của mình; nếu đáp án chọn khác thì điểm nghiệp vụ giảm dù lập luận hợp lý. Điểm scorer cao chỉ có nghĩa là khớp đáp án của bộ case, không có nghĩa là khách hàng hay nhân viên chăm sóc khách hàng đồng ý với cách xử lý. |

## 5. Ghi nhận hỗ trợ

AI đã dùng (công cụ, cho phần nào), tài liệu đã đọc, người đã trao đổi:

- **AI: Claude (Claude Code trong ứng dụng Claude desktop, model Claude Opus 5.5).** Dùng để:
  đọc tài liệu của repo và viết file hướng dẫn từng bước `HUONG_DAN_CHI_TIET.md`; viết script nháp
  (ngoài repo, chỉ gọi MCP) để khảo sát dữ liệu một số case mẫu; viết `solve_case` trong
  `src/student_agent/workflow.py` theo 3 vòng (order-agent + verifier; payment, refund,
  policy-agent; shipment-agent + `data_conflicts`); viết dự đoán ở mục 0; điền mục 0–4 của báo cáo
  từ số liệu `results/runs.csv`, `day24 simulate`, `outputs/` và `traces/`. Mình đã đọc lại code và
  báo cáo, chạy `day24 run`, `day24 validate`, `pytest` để kiểm tra.
- **Tài liệu đã đọc:** `README.md`, `docs/GUIDE.md`, `CHECKPOINTS.md`, `RUBRIC.md`, `RULES.md`,
  `SUBMISSION.md`, `docs/mock-server.md`, `docs/resilience.md`, schema
  `contracts/schemas/l3a-output-v2.schema.json`, `src/student_agent/resilience.py`.
- **Người đã trao đổi:** không có.

## 6. Bonus (nếu làm)

Không làm bài nâng cao (MCP Apps, AG-UI).
