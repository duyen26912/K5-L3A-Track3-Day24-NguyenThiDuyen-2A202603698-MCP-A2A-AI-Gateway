# Architecture Record · Day 24 · Track 3

Thiết kế của `solve_case` trong `src/student_agent/workflow.py` (commit có `workflow_sha`
6c02a315ddbb trong `results/runs.csv`). Tài liệu chỉ mô tả quyết định kiểm chứng được qua code,
output và trace; không chứa prompt hay chuỗi suy luận.

## 1. System overview

```text
inputs/<case_id>.json
        │  (CLI ghi case_received)
        ▼
  Coordinator (solve_case)
        │ task_assigned LOOKUP_ORDER
        ▼
  order-agent ── get_order, get_order_items ──┐
        │ handoff ORDER_FOUND / ORDER_NOT_FOUND / ORDER_SOURCE_UNAVAILABLE
        ▼                                     │
  Coordinator chọn nhánh theo evidence + lời khách
   ├─ order không tồn tại / nguồn lỗi ─────────────────────────► insufficient_evidence
   ├─ order_status ∈ {canceled, unavailable}
   │     payment-agent (get_payments) → refund-agent (get_refunds)
   │     → policy-agent (get_policy refund | refund_sla)
   ├─ claim "payment" (regex trên customer_message)
   │     payment-agent (get_payments) → policy-agent (get_policy payments)
   └─ còn lại (giao hàng, khiếu nại khác)
         shipment-agent (get_shipment) → policy-agent (get_policy data_sources, late_delivery)
        │
        ▼                                     │
  Output nháp (make_output) ──► Verifier ──► output cuối      │
        │ verification_completed PASS / DOWNGRADED_*          │
        ▼                                                     ▼
  outputs/<case_id>.json, traces/trace.jsonl          ResilientGateway (idempotency, retry,
  (CLI ghi case_finalized; results/runs.csv)          timeout) ── MCP/HTTP ──► day24 mock-server
```

Mọi dữ liệu đi qua `ResilientGateway` → MCP Evidence Gateway. Code không đọc file nào của server.
Coordinator chỉ đọc `case` (input) để lấy `order_id`, `received_at`, `customer_message`; lời khách
chỉ dùng để chọn nhánh, kết luận luôn dựa trên evidence.

## 2. Agent ownership

| Actor | Input | Trách nhiệm | Output/handoff |
| --- | --- | --- | --- |
| Coordinator (`solve_case`) | `case` (input JSON), kết quả handoff của các agent | Lấy `referenced_order_ids[0]`; giao việc; chọn nhánh theo `order_status` (evidence) rồi theo `classify_claim(customer_message)`; ghép output nháp bằng `make_output`. Không gọi tool. | `task_assigned` cho từng agent; output nháp chuyển cho verifier |
| Order/item (`order-agent`) | `order_id` | Gọi `get_order`; nếu `found = false` thì dừng; nếu có thì gọi `get_order_items` | `handoff` `ORDER_FOUND` / `ORDER_NOT_FOUND` / `ORDER_SOURCE_UNAVAILABLE`; trả `order`, `items` |
| Payment (`payment-agent`) | `order_id` | Gọi `get_payments`; lọc `status = captured`; tính tổng; tìm capture trùng (cùng `authorization_id` và cùng số tiền, giữ lần đầu) | `handoff` `DUPLICATE_CAPTURE_FOUND` / `MULTIPLE_CAPTURES` / `SINGLE_CAPTURE` / `NO_CAPTURE` / `PAYMENT_SOURCE_UNAVAILABLE` |
| Refund (`refund-agent`) | `order_id` | Gọi `get_refunds`; phân loại theo `status` | `handoff` `REFUND_FAILED_FOUND` / `REFUND_PENDING_FOUND` / `REFUND_OTHER_STATUS` / `NO_REFUND` / `REFUND_SOURCE_UNAVAILABLE` |
| Shipment (`shipment-agent`) | `order_id` | Gọi `get_shipment`; báo trạng thái giao | `handoff` `SHIPMENT_DELIVERED` / `SHIPMENT_NOT_DELIVERED` / `SHIPMENT_NOT_FOUND` / `SHIPMENT_SOURCE_UNAVAILABLE` |
| Policy (`policy-agent`) | `topic`, mã luật coordinator định áp | Gọi `get_policy(topic)`; ghi luật được áp | `policy_decided` (mã luật + ref policy), `handoff` cùng mã |
| Verifier (`verifier`) | Output nháp, danh sách ref của case | Kiểm các invariant ở mục 6; không qua thì hạ cấp. Không gọi tool. | `verification_completed` `PASS` hoặc `DOWNGRADED_<lý do>` kèm các ref của output |

Quyền gọi tool (mỗi agent chỉ gọi tool của miền mình):

| Tool | Agent được gọi |
| --- | --- |
| `get_order`, `get_order_items` | order-agent |
| `get_payments` | payment-agent |
| `get_refunds` | refund-agent |
| `get_shipment` | shipment-agent |
| `get_policy` | policy-agent |
| `get_seller`, `get_customer`, `get_product` | không agent nào dùng (thông tin seller lấy từ `get_order_items`; không gọi `get_seller` với id đoán) |

## 3. Giao tiếp giữa các agent

- **Envelope.** Mỗi case có một `CaseContext` gồm `case_id`, `gateway`, `trace`, danh sách
  `refs` (mọi `evidence_ref` nhận được trong case) và `last_ref`. Coordinator truyền cho agent
  `CaseContext` và `order_id` (hoặc `topic` cho policy-agent); agent trả lại dữ liệu đã đọc
  (`order`, `items`, bản tóm tắt payment `{captured, total, duplicates, references}`, danh sách
  refund, shipment, policy) hoặc `None` khi nguồn lỗi.
- **Correlation.** Mọi lời gọi tool và mọi trace event đều mang `case_id` của case đang xử lý.
  `CaseContext` được tạo mới cho mỗi case nên ref không thể lẫn sang case khác; CLI gọi
  `gateway.forget_case(case_id)` sau mỗi case.
- **Điều kiện handoff.** Agent luôn `handoff` về coordinator đúng một lần sau khi xong việc, kể cả
  khi lỗi (mã `*_SOURCE_UNAVAILABLE`). Coordinator chỉ giao việc tiếp khi agent trước đã handoff:
  order-agent → (payment-agent → refund-agent | payment-agent | shipment-agent) → policy-agent →
  verifier.
- **Chọn nhánh.** (1) `get_order` không có dữ liệu → `insufficient_evidence`; (2)
  `order_status` ∈ {`canceled`, `unavailable`} → nhóm huỷ/hết hàng; (3) `classify_claim` = `payment`
  → nhóm thanh toán; (4) còn lại → nhóm giao hàng. Nhánh (2) dựa trên evidence nên đứng trước nhánh
  dựa trên lời khách.
- **Timeout và vòng lặp.** Luồng là chuỗi tuyến tính, không có vòng lặp: mỗi agent được giao việc
  tối đa một lần cho mỗi topic trong một case. Timeout từng lời gọi (60 s) và retry do
  `ResilientGateway` lo; agent không tự retry.
- **Trace.** Chỉ ghi sự kiện quan sát được: `task_assigned`, `tool_result_consumed`, `handoff`,
  `policy_decided`, `verification_completed` với `actor`, `target`, `tool_name`, `decision_code`,
  `evidence_refs`. Không ghi nội dung lời khách, dữ liệu cá nhân hay suy luận.

## 4. Evidence lifecycle

1. Agent gọi `CaseContext.fetch(agent, tool, **args)`, hàm này gọi
   `gateway.try_call(tool, case_id=..., **args)`.
2. `try_call` trả `ToolOutcome`. `ok = False` (hết retry, not found ở mức tool, response sai
   contract) → `fetch` trả `None`, agent handoff `*_SOURCE_UNAVAILABLE`. Response đã được MCP client
   kiểm theo evidence contract (`mcp-evidence-response-v1`) trước khi tới agent.
3. `ok = True` → `fetch` emit **ngay** `tool_result_consumed` (actor = agent, `tool_name`,
   `evidence_refs = [ref]`), thêm ref vào `CaseContext.refs` (không trùng) và trả `evidence["data"]`.
   Vì việc lưu ref và emit trace nằm cùng một chỗ, mọi ref trong output đều có
   `tool_result_consumed` tương ứng.
4. `data.found = false` vẫn là evidence hợp lệ (bằng chứng của sự vắng mặt) và được trích dẫn, vd
   case `insufficient_evidence` trích ref của `get_order`.
5. `make_output` đặt `evidence_refs` = các ref của case (tối đa 30). Policy-agent ghi thêm
   `policy_decided` kèm ref của `get_policy` đã dùng.
6. Không tạo, sửa hay chép ref; không dùng ref giữa các case. `day24 verify` lần cuối: 416 ref
   được trích dẫn đều có trong `mock-data/audit.jsonl` và thuộc key của mình.

## 5. Failure policy

| Failure | Retry? | Fallback | Trace event/code |
| --- | --- | --- | --- |
| MCP timeout / 5xx / 429 | Có: tối đa 3 lần, exponential backoff + jitter, `call_timeout` 60s (`resilience.py`) | Hết lần retry thì `GatewayError(transient)`, case ra `insufficient_evidence` (`fallback.py`) | `verification_completed`, `FALLBACK_TOOL_TRANSIENT` |
| Not found | Không: cache âm theo idempotency key | `try_call` để agent hạ cấp kết luận, hoặc fallback của CLI | `FALLBACK_TOOL_NOT_FOUND` |
| Response sai evidence contract | Không | Fallback, không dùng dữ liệu đó | `FALLBACK_TOOL_INVALID_RESPONSE` |
| LLM lỗi / timeout / JSON hỏng | Failover qua provider kế tiếp, circuit breaker (`llm_gateway.py`) | Rule fallback bắt buộc | Không trace prompt; ghi `provider` vào attributes nếu cần |
| Source conflict | Không (không phải lỗi gateway) | Hỏi `get_policy(data_sources)`; dùng nguồn được tin (shipment cho ngày giao); ghi `data_conflicts` `{field: delivered_at, sources: [order, shipment], selected_source: shipment, resolution_code: CARRIER_TRACKING_AUTHORITATIVE}` | `policy_decided` `CARRIER_TRACKING_AUTHORITATIVE` |
| Invalid specialist result | Không | Verifier hạ cấp output về `insufficient_evidence`, `needs_investigation`, confidence 0,2, hoàn 0 BRL, `ESCALATE_TO_MANUAL_REVIEW` | `verification_completed` `DOWNGRADED_<lý do>` (vd `DOWNGRADED_REFUND_TOTAL_MISMATCH`) |

Trong code của mình, agent dùng `try_call` chứ không dùng `call`, nên hai dòng đầu xảy ra ở mức
agent: lời gọi hỏng sau 3 lần thử làm agent handoff `*_SOURCE_UNAVAILABLE` và coordinator trả
`insufficient_evidence` với cause tương ứng (vd `ORDER_SOURCE_UNAVAILABLE`,
`PAYMENT_OR_REFUND_SOURCE_UNAVAILABLE`, `SHIPMENT_SOURCE_UNAVAILABLE`), vẫn giữ đủ
`task_assigned` / `handoff` trong trace. Fallback của CLI (`FALLBACK_TOOL_*`) chỉ còn là lưới an
toàn. Chuỗi lỗi tiêm bởi `--fault-rate` là `503 service unavailable, try again`, đã khớp
`TRANSIENT_MARKERS` sẵn có nên không phải sửa `resilience.py`. Kết quả đo: `fault=0.05` có 17
retry, 0 failures; `fault=0.2` có 105 retry, 1 failure, 0 `fallback_cases`.

Kiểm thử offline: `day24 simulate` và `pytest` (xem `docs/resilience.md`).

Retry phải có giới hạn và idempotent. Không chuyển missing evidence thành dữ liệu phỏng đoán.

## 6. Verification invariants

Verifier chạy cho mọi case trước khi trả output; vi phạm đầu tiên quyết định mã hạ cấp.

| Invariant | Kiểm thế nào | Vi phạm → mã |
| --- | --- | --- |
| Schema | Output luôn dựng bằng `make_output` theo `l3a-output-v2`; CLI kiểm lại bằng `contracts.validate_output`, `day24 validate` kiểm toàn bộ | (CLI báo lỗi, không ghi output) |
| Entity scope | `affected_entities` chỉ lấy từ evidence của case: `order_id` từ input, `item_ids` / `seller_ids` từ `get_order_items`, `payment_references` từ `get_payments`, `shipment_ids` từ `get_shipment`. Đơn `items: []` thì `seller_ids` rỗng | (đảm bảo khi dựng output) |
| Evidence ownership | Mọi ref trong `evidence_refs` phải nằm trong `CaseContext.refs` của case này | `UNKNOWN_EVIDENCE_REF` |
| Claim linkage | Mọi ref trong output có `tool_result_consumed` tương ứng (đảm bảo bởi `fetch`); `verification_completed` liệt kê các ref của output | (đảm bảo khi gọi tool) |
| Money totals | `round(Σ refund_lines.amount_brl, 2) == round(recommended_refund_brl, 2)`; mọi số tiền làm tròn 2 chữ số; so tiền với sai số 0,01 BRL | `REFUND_TOTAL_MISMATCH` |
| Responsibility / action consistency | `no_action` thì không có tiền hoàn; `action_required` thì có ít nhất một `resolution_actions`; `insufficient_evidence` thì không có tiền hoàn | `NO_ACTION_WITH_REFUND`, `ACTION_REQUIRED_WITHOUT_ACTION`, `REFUND_WITHOUT_EVIDENCE` |
| Confidence bounds | `0 ≤ confidence ≤ 1`. Mức dùng: 0,85–0,9 khi luật policy khớp rõ; 0,7–0,75 cho `unsupported_claim` từ thanh toán / không có capture; 0,4–0,5 khi phải `needs_investigation`; 0,2 cho `insufficient_evidence` | `CONFIDENCE_OUT_OF_RANGE` |

Luật nghiệp vụ được áp (theo nội dung `get_policy`):

- Huỷ / hết hàng: refund `failed` → `refund_failed`, hoàn lại `amount`, `entity_id = refund_id`;
  refund `pending` và `received_at` ≤ `expected_by` → `refund_pending`, hoàn 0; quá hạn →
  `needs_investigation`; không có refund và đã capture → `canceled_order_paid` /
  `unavailable_order_paid`, hoàn toàn bộ tiền đã capture, `entity_id = order_id`.
- Thanh toán (theo thứ tự): capture trùng → `duplicate_charge`, hoàn lần trùng; tổng capture > tiền
  hàng + ship của mọi item → `payment_mismatch`, hoàn phần chênh; nhiều capture có tổng bằng tiền
  đơn → `valid_split_payment`, hoàn 0; một capture đúng tiền đơn → `unsupported_claim`.
- Giao hàng: ngày giao lấy từ shipment; không trễ theo ngày lịch → `unsupported_claim`; trễ và
  `handed_to_carrier_at` > `shipping_limit_date` muộn nhất (so cả giờ) → `late_delivery_seller`;
  trễ và bàn giao đúng hạn → `late_delivery_logistics`; cả hai hoàn tổng `freight_value`.

Quyết định không có trong policy (đã chọn và có thể sai so với đáp án): bên chịu trách nhiệm của
đơn huỷ/hết hàng và thu thừa là `platform`, của trừ trùng và refund lỗi là `payment_provider`, của
giao trễ là seller (mọi seller của đơn) hoặc `logistics_provider` (`carrier_id`);
`refund_pending` trong hạn là `no_action`; `entity_id` của dòng thu thừa là `payment_reference` khi
chỉ có một capture.

## 7. Reproducibility

- **Môi trường:** Python 3.13 (yêu cầu ≥ 3.11), Windows 10, `.venv` cài `pip install -e ".[dev]"`
  theo `pyproject.toml` của repo. Không cài thêm thư viện ngoài.
- **LLM:** không dùng (`LLM_PROVIDER` để trống). Phân loại lời khách bằng regex
  (`CLAIM_PATTERNS`), nên kết quả hoàn toàn xác định, không có random seed.
- **Concurrency:** CLI chạy 100 case tuần tự; trong một case các agent gọi tool tuần tự. Không chạy
  song song.
- **Resilience:** `RetryPolicy` mặc định (`max_attempts` 3, `base_delay` 0,5 s, `max_delay` 8 s,
  `jitter` 0,25, `call_timeout` 60 s); không sửa `TRANSIENT_MARKERS` / `NOT_FOUND_MARKERS`.
- **Dữ liệu:** `day26-cases-v2.zip` (release `data-v2`) + Olist từ Kaggle, ghép bằng
  `day24 build-world`; 100 case `l3a / olist-v2`.
- **Lệnh chạy:**

  ```sh
  day24 mock-server                      # terminal riêng; thí nghiệm thêm --fault-rate 0.05 / 0.2
  day24 run --note "final"
  day24 validate
  day24 package
  day24 verify --mssv <MSSV>
  ```

- **Tài nguyên:** chạy trên CPU; 100 case khoảng 20 giây với server không lỗi, khoảng 1,5 phút với
  `--fault-rate 0.2`. Mỗi lần chạy không lỗi gọi 416 lời gọi MCP.
- Không ghi API key hay token trong tài liệu này; `MCP_API_KEY` chỉ nằm trong `.env` (không commit).
