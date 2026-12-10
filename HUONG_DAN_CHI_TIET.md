# Hướng dẫn chi tiết từng bước · Day 24 · Track 3 (Windows PowerShell)

Tài liệu này tổng hợp từ `README.md`, `docs/GUIDE.md`, `CHECKPOINTS.md`, `RUBRIC.md`, `RULES.md`,
`SUBMISSION.md`, `docs/mock-server.md`, `docs/resilience.md` và `report/individual/`, sắp lại theo
**đúng thứ tự bạn cần làm**. Mỗi bước có: việc cần làm → lệnh → kết quả mong đợi → lỗi hay gặp.

Thông tin của bạn (dùng xuyên suốt):

| Mục | Giá trị |
|---|---|
| MSSV | `2A202603698` |
| Họ tên (không dấu, viết liền) | `NguyenThiDuyen` |
| Lớp | `L3A` |
| Tên repo | `K5-L3A-Track3-Day24-NguyenThiDuyen-2A202603698-MCP-A2A-AI-Gateway` |
| Tên báo cáo | `report/individual/2A202603698_NguyenThiDuyen.md` |
| Hạn nộp | **23:59 ngày 10/12/2026 (GMT+7)** |

---

## Tổng quan: bạn phải làm gì?

1. Cài môi trường, tải dữ liệu, bật MCP mock-server.
2. Viết **một hàm** `solve_case()` trong `src/student_agent/workflow.py`: một hệ multi-agent
   (coordinator → các agent chuyên trách → verifier) điều tra 100 khiếu nại, **chỉ kết luận khi có
   evidence lấy qua MCP**.
3. Chạy thí nghiệm độ bền với `fault-rate` 0 / 0,05 / 0,2 (**commit dự đoán trước**).
4. Điền `ARCHITECTURE.md` và báo cáo cá nhân.
5. Chạy lần cuối không lỗi → `day24 package` → `day24 verify` → push → nộp link LMS.

Thang điểm (RUBRIC): scorer tự động 50 · thí nghiệm độ bền 20 · thiết kế 10 · báo cáo 20 · bonus +10.

> [!CAUTION]
> **Những điều làm bài bị giới hạn ở 60 điểm** — nhớ kỹ trước khi bắt đầu:
> 1. Số trong báo cáo không khớp `results/runs.csv` / `submission.zip`.
> 2. Code đọc `mock-data/world.json`, `audit.jsonl` hay file của server.
> 3. `evidence_ref` bịa/chép, hoặc sửa tay `outputs/`, `traces/`, `audit.jsonl`, `runs.csv`, `submission.zip`.
> 4. Sửa/xoá `tests/`, `contracts/`, `src/evidence_mock/`, `verify.py`, `submission.py`, `results.py`, `cli.py`, `scripts/`.
> 5. Commit dự đoán **sau** lần chạy `--note "fault=..."` đầu tiên.

Được sửa: `workflow.py` (và module mới trong `src/student_agent/`), trong `resilience.py` chỉ
`TRANSIENT_MARKERS` / `NOT_FOUND_MARKERS` / `RetryPolicy`, `ARCHITECTURE.md`, báo cáo, `.env` (không commit).

---

## Bước 0 · Cài đặt và tải dữ liệu (0:00–0:15)

### 0.1 Tạo môi trường ảo và cài gói

Mở PowerShell tại thư mục gốc repo:

```powershell
py -3 -m venv .venv
```

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
python -m pip install -e ".[dev]"
```

- Cần Python ≥ 3.11 (`python --version`). Không có lệnh `py` thì dùng `python -m venv .venv`.
- Nếu muốn dùng LLM để đọc lời khách (không bắt buộc): `python -m pip install -e ".[dev,llm]"`.
- **Mỗi terminal mới** (kể cả terminal chạy mock-server) đều phải chạy lại `Set-ExecutionPolicy` và
  `Activate.ps1`. Nếu vẫn bị chặn, gọi thẳng `.\.venv\Scripts\day24.exe` và `.\.venv\Scripts\pytest.exe`.

### 0.2 Tạo `.env`

```powershell
Copy-Item .env.example .env
```

Mở `.env`, sửa dòng key. Phần sau `sk-team-` phải **bắt đầu bằng MSSV** và dài ≥ 16 ký tự:

```dotenv
MCP_API_KEY=sk-team-2A202603698_<chuoi_ngau_nhien_cua_ban>
MCP_ENDPOINT=http://127.0.0.1:8001/mcp
```

Không đổi key giữa chừng: ref cũ trong audit gắn với key cũ, đổi key thì phải chạy lại `day24 run`.

### 0.3 Tải dữ liệu (bộ case + Olist từ Kaggle)

Lấy Kaggle API token (một lần): đăng nhập kaggle.com → Settings → API → **Generate New Token** → Copy.
Rồi chạy:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\download_data.ps1
```

Khi hỏi `Token:` thì dán token (không hiện ký tự), chọn `y` để lưu. Có thể Enter bỏ qua vì bộ Olist
hiện tải được không cần token. **Không** dán token vào code, `.env`, báo cáo hay chat.

Kết quả mong đợi: in `OK: l3a / olist-v2 / 100 cases`, và có các file:

```text
data/olist/*.csv
case-set.json
inputs/L3A_MOCK_001.json ... L3A_MOCK_100.json
mock-data/supplement.json
mock-data/world.json
```

### 0.4 Kiểm tra

```powershell
pytest -q
```

```powershell
day24 validate-inputs
```

Mở **terminal thứ 2** (activate venv), bật server và để chạy suốt buổi:

```powershell
day24 mock-server
```

Quay lại terminal 1:

```powershell
day24 mcp-tools
```

Phải thấy 9 tool: `get_order`, `get_order_items`, `get_payments`, `get_shipment`, `get_refunds`,
`get_seller`, `get_customer`, `get_product`, `get_policy`.

Thử `day24 run` → báo `NotImplementedError`: **đúng** với bản đề, chưa phải lỗi.

✅ Checkpoint 0: `pytest -q` PASS · `mcp-tools` ra 9 tool · `.env` có key đúng MSSV.

---

## Bước 1 · Hiểu dữ liệu và MCP (0:15–0:30)

### 1.1 Đầu vào của mỗi case

Mở `inputs/L3A_MOCK_001.json`:

```json
{
  "case_id": "L3A_MOCK_001",
  "referenced_order_ids": ["959f3a51..."],
  "customer_id": "cc667e97...",
  "customer_message": "My order ... was canceled but I was still charged R$ 67.11. Please refund me."
}
```

Lời khách chỉ là **lời khai** — số tiền, số ngày trễ có thể sai. Lấy `order_id` từ
`referenced_order_ids`, không tự cắt từ câu chữ.

### 1.2 Các tool MCP

| Tool | Tham số (ngoài `case_id`) | Agent dùng |
|---|---|---|
| `get_order` | `order_id` | Order |
| `get_order_items` | `order_id` | Order |
| `get_product` / `get_seller` / `get_customer` | `product_id` / `seller_id` / `customer_id` | Order |
| `get_payments` | `order_id` | Payment |
| `get_shipment` | `order_id` | Shipment |
| `get_refunds` | `order_id` | Refund |
| `get_policy` | `topic` ∈ `refund`, `late_delivery`, `refund_sla`, `payments`, `data_sources` | Policy |

Mỗi lần gọi trả về `{"evidence_ref": "ev_...", "data": {...}, ...}`.

Hành vi cần nhớ:

- Entity không tồn tại → vẫn trả evidence với `data.found = false` → đó là **bằng chứng của sự vắng
  mặt**, trích dẫn nó khi kết luận `insufficient_evidence`.
- Gọi entity của case khác → lỗi `outside the scope of case` (không retry).
- `--fault-rate` → lỗi `503 service unavailable` → gateway tự retry.

### 1.3 Gọi thử để xem cấu trúc dữ liệu thật

Tạm thời sửa `solve_case` để in evidence của vài tool ra màn hình, rồi chạy `day24 run --note "dev"`:

```python
import json

async def solve_case(case, gateway, trace):
    cid = case["case_id"]
    oid = case["referenced_order_ids"][0] if case["referenced_order_ids"] else None
    if cid == "L3A_MOCK_001" and oid:
        for tool in ("get_order", "get_order_items", "get_payments", "get_shipment", "get_refunds"):
            ev = await gateway.call(tool, case_id=cid, order_id=oid)
            print(tool, json.dumps(ev, indent=2, ensure_ascii=False)[:1500])
        for topic in ("refund", "late_delivery", "refund_sla", "payments", "data_sources"):
            ev = await gateway.call("get_policy", case_id=cid, topic=topic)
            print(topic, json.dumps(ev["data"], indent=2, ensure_ascii=False)[:1500])
    raise NotImplementedError
```

Ghi lại **tên field thật** (ví dụ `status`, `authorization_id`, `shipping_limit_date`,
`handed_to_carrier_at`, `delivered_at`, `estimated_delivery_date`, các mức hoàn tiền trong policy…).
Toàn bộ luật nghiệp vụ (tiền hoàn, bên chịu trách nhiệm, hành động) phải lấy theo **nội dung
`get_policy`**, không tự đoán.

### 1.4 Đọc schema output

Mở `contracts/schemas/l3a-output-v2.schema.json`. Khung output:

```json
{
  "schema_version": "day24-l3a-output-v2",
  "case_id": "L3A_MOCK_030",
  "assessment": {"primary_issue": "...", "case_status": "action_required | no_action | needs_investigation", "confidence": 0.0},
  "affected_entities": {"order_ids": [], "item_ids": [], "seller_ids": [], "payment_references": [], "shipment_ids": []},
  "root_cause_analysis": {
    "ranked_causes": [{"cause_code": "MA_IN_HOA", "rank": 1}],
    "responsible_parties": [{"party_type": "seller | platform | logistics_provider | payment_provider | customer | unknown", "party_id": null}]
  },
  "evidence_refs": ["ev_..."],
  "data_conflicts": [],
  "financial_resolution": {"currency": "BRL", "recommended_refund_brl": 0.0,
    "refund_lines": [{"reason_code": "MA", "amount_brl": 0.0, "entity_id": "order_id | payment_reference | refund_id"}]},
  "resolution_actions": ["MA_HANH_DONG"]
}
```

Ràng buộc quan trọng: `cause_code` dạng `^[A-Z][A-Z0-9_]{2,79}$`; `confidence` ∈ [0,1];
`evidence_refs` duy nhất, tối đa 30; `data_conflicts` mỗi phần tử cần `field`, `sources` (≥ 2),
`selected_source`, `resolution_code`.

✅ Checkpoint 1: giải thích được 11 giá trị `primary_issue` và vì sao `found=false` vẫn là evidence.

---

## Bước 2 · Viết `solve_case` (0:30–2:00) — việc chính

### 2.1 Bảng 11 loại vấn đề (cách phân loại)

| `primary_issue` | Khi nào | Evidence | Policy topic |
|---|---|---|---|
| `canceled_order_paid` | Đơn đã huỷ nhưng đã bị trừ tiền | order (status), payment | `refund` |
| `unavailable_order_paid` | Hết hàng, không giao được, đã trừ tiền | order, item, payment | `refund` |
| `late_delivery_seller` | Trễ vì seller bàn giao muộn | order, item, shipment | `late_delivery` |
| `late_delivery_logistics` | Trễ dù seller bàn giao đúng hạn | order, item, shipment | `late_delivery` |
| `valid_split_payment` | Nhiều lần trừ nhưng hợp lệ (tổng = tiền hàng + ship) | payment, item | `payments` |
| `payment_mismatch` | Tổng trừ > tiền hàng + ship | payment, item | `payments` |
| `duplicate_charge` | 2 capture cùng `authorization_id`, cùng số tiền | payment | `payments` |
| `refund_pending` | Đang hoàn, còn trong hạn SLA | refund | `refund_sla` |
| `refund_failed` | Hoàn lỗi phía cổng thanh toán | refund | `refund_sla` |
| `unsupported_claim` | **Có** evidence và nó nói ngược lời khách | order, shipment | `late_delivery` |
| `insufficient_evidence` | **Không có** evidence để kết luận (vd đơn `found=false`) | evidence `found=false` | — |

Các cặp dễ nhầm:

- **Split / duplicate / mismatch**: so tổng các capture với (tổng giá item + tổng phí ship), rồi xem
  `authorization_id`. Trùng authorization + trùng số tiền → `duplicate_charge`; tổng lớn hơn → `payment_mismatch`;
  khớp → `valid_split_payment`.
- **Seller / logistics** (chỉ xét khi đã trễ): so **thời điểm** `handed_to_carrier_at` với
  `shipping_limit_date` **muộn nhất** của các item, tính cả **ngày và giờ**. Muộn hơn (kể cả cùng
  ngày nhưng muộn giờ) → lỗi seller; ngược lại → lỗi logistics.
- **Có trễ hay không**: so theo **ngày lịch** `delivered_at` với `estimated_delivery_date` (bỏ giờ).
  Khách nói trễ mà giao đúng/sớm → `unsupported_claim`.
- **`unavailable_order_paid`**: thường `items: []` → để `seller_ids` rỗng, **không** gọi `get_seller` với id đoán.

👉 Case mẫu thật cho từng loại, tên field, nội dung policy và thứ tự quyết định: xem
[Phụ lục A](#phụ-lục-a--case-mẫu-và-luật-đã-khảo-sát-qua-mcp) ở cuối file.

### 2.2 Xung đột nguồn dữ liệu

Nếu hai nguồn lệch (vd `order.delivered_at` ≠ `shipment.delivered_at`):

1. gọi `get_policy(topic="data_sources")` xem nguồn nào được tin;
2. dùng nguồn đó để kết luận;
3. ghi vào `data_conflicts`:
   `{"field": "delivered_at", "sources": ["order", "shipment"], "selected_source": "<nguồn được tin>", "resolution_code": "<MÃ>"}`.

### 2.3 Chia agent (gợi ý)

| Agent (actor trong trace) | Được gọi tool | Trả về coordinator |
|---|---|---|
| `coordinator` | không gọi (tuỳ chọn LLM đọc lời khách) | giao việc, ghép output |
| `order-agent` | `get_order`, `get_order_items`, `get_product`, `get_seller`, `get_customer` | đơn có tồn tại, status, items, seller, tổng tiền hàng + ship |
| `payment-agent` | `get_payments` | các capture, tổng đã trả, dấu hiệu trùng/thừa |
| `shipment-agent` | `get_shipment` | ngày giao, ngày bàn giao, trễ bao nhiêu |
| `refund-agent` | `get_refunds` | trạng thái hoàn, hạn, lý do lỗi |
| `policy-agent` | `get_policy(topic)` | luật áp dụng |
| `verifier` | không gọi tool | `PASS` hoặc lý do hạ cấp |

Bạn được gộp/tách khác, miễn ghi lại trong `ARCHITECTURE.md`.

### 2.4 Trace phải ghi

CLI tự ghi `case_received` và `case_finalized`. Bạn ghi phần giữa:

| `event_type` | actor | Khi nào | Field |
|---|---|---|---|
| `task_assigned` | coordinator | giao việc | `target`, `decision_code` |
| `tool_result_consumed` | agent | **dùng** 1 evidence | `tool_name`, `evidence_refs` |
| `handoff` | agent | trả kết quả | `target="coordinator"`, `decision_code` |
| `policy_decided` (tuỳ chọn) | policy-agent | áp 1 luật | `decision_code`, `evidence_refs` |
| `verification_completed` | verifier | kiểm xong | `decision_code` (`PASS`/lý do), `evidence_refs` |

Quy tắc: **mỗi ref trong `output["evidence_refs"]` phải xuất hiện trong một `tool_result_consumed`**.
Không ghi prompt, suy luận hay dữ liệu cá nhân vào trace.

### 2.5 Khung code (để tự hoàn thiện — không phải lời giải)

```python
from __future__ import annotations
from typing import Any
from .resilience import ResilientGateway
from .trace import TraceWriter


async def solve_case(case: dict[str, Any], gateway: ResilientGateway, trace: TraceWriter) -> dict[str, Any]:
    cid = case["case_id"]
    oid = case["referenced_order_ids"][0] if case.get("referenced_order_ids") else None
    refs: list[str] = []          # ref đã dùng trong case này

    def assign(agent: str, code: str) -> None:
        trace.emit(case_id=cid, event_type="task_assigned", actor="coordinator",
                   target=agent, decision_code=code)

    def consumed(agent: str, tool: str, ev: dict) -> None:
        trace.emit(case_id=cid, event_type="tool_result_consumed", actor=agent,
                   tool_name=tool, evidence_refs=[ev["evidence_ref"]])
        if ev["evidence_ref"] not in refs:
            refs.append(ev["evidence_ref"])

    def handoff(agent: str, code: str) -> None:
        trace.emit(case_id=cid, event_type="handoff", actor=agent,
                   target="coordinator", decision_code=code)

    # 1) Coordinator đọc lời khách -> đoán loại claim (regex/từ khoá; LLM là tuỳ chọn)
    claim = classify_claim(case["customer_message"])   # bạn tự viết

    # 2) Order agent
    assign("order-agent", "LOOKUP_ORDER")
    order = await gateway.call("get_order", case_id=cid, order_id=oid)
    consumed("order-agent", "get_order", order)
    if not order["data"].get("found", True):
        handoff("order-agent", "ORDER_NOT_FOUND")
        return finalize_insufficient(cid, oid, refs, trace)   # bạn tự viết
    items = await gateway.call("get_order_items", case_id=cid, order_id=oid)
    consumed("order-agent", "get_order_items", items)
    handoff("order-agent", "ORDER_FOUND")

    # 3) Giao cho agent chuyên trách theo claim (payment / shipment / refund)
    #    Dùng gateway.try_call(...) nếu muốn tự hạ cấp khi lỗi:
    #    outcome = await gateway.try_call("get_payments", case_id=cid, order_id=oid)
    #    if not outcome.ok: -> needs_investigation, confidence thấp
    # 4) Policy agent: get_policy(topic) đúng loại vấn đề; tính tiền/bên chịu trách nhiệm theo policy
    # 5) Ghép output nháp
    # 6) Verifier kiểm (mục 2.6) -> emit verification_completed -> trả output
    ...
```

Hai cách gọi gateway:

- `await gateway.call(...)`: lỗi không cứu được → raise `GatewayError` → CLI ghi fallback
  `insufficient_evidence` cho **cả case** (trace thiếu `task_assigned`/`handoff` → điểm workflow thấp).
- `await gateway.try_call(...)`: trả `ToolOutcome(ok, evidence, error_kind, message, ...)` → agent
  tự hạ cấp (`needs_investigation`, confidence thấp), giữ lại evidence đã có. **Nên dùng cách này.**

Gateway đã lo sẵn idempotency (cùng `(case_id, tool, args)` chỉ gọi server 1 lần), retry tối đa 3 lần
cho lỗi transient, timeout 60s. **Đừng tự viết retry trong agent.**

### 2.6 Verifier — kiểm trước khi chốt

- tổng `refund_lines[].amount_brl` == `recommended_refund_brl` (làm tròn 2 chữ số);
- `no_action` → không có tiền hoàn; `action_required` → có `resolution_actions`;
- mọi `evidence_ref` trong output là ref thật nhận trong **case này** (nằm trong `refs`);
- `affected_entities` khớp evidence (đúng order, đúng payment reference);
- `insufficient_evidence` → confidence thấp, không hoàn tiền;
- `confidence` ∈ [0,1] và phản ánh mức chắc chắn thật.

Không qua → **hạ cấp** kết luận (vd `needs_investigation`), không “sửa cho đẹp”. Rồi:

```python
trace.emit(case_id=cid, event_type="verification_completed", actor="verifier",
           decision_code="PASS", evidence_refs=refs)
```

### 2.7 Làm theo từng vòng (chạy lại sau mỗi vòng)

| Vòng | Việc | Mốc giờ |
|---|---|---|
| 1 | Order agent + nhánh `insufficient_evidence`; output đúng schema cho mọi case | 0:30 |
| 2 | Payment agent: `duplicate_charge`, `payment_mismatch`, `valid_split_payment`, `canceled_order_paid`, `unavailable_order_paid` | 0:30–1:15 |
| 3 | Shipment, refund, policy: `late_delivery_*`, `refund_*`, `unsupported_claim`; thêm `data_conflicts` | 1:15–2:00 |
| 4 | Verifier + `verification_completed`; mở vài file `outputs/`, `traces/` so với lời khách | 1:15–2:00 |

Sau mỗi vòng:

```powershell
day24 run --note "dev"
```

```powershell
day24 validate
```

Đọc dòng cuối:

```text
MCP stats: {"requests": ..., "server_calls": ..., "cache_hits": ..., "retries": ..., "failures": {...}}
Fallback cases: N [...]
```

- `server_calls` < `requests` → idempotency đang hoạt động.
- `Fallback cases` > 0 → xem dòng `FALLBACK <case_id>: ...` trong stderr và sửa.
- 100 case chạy khoảng 5–20 giây khi server không lỗi.

> [!WARNING]
> Khi đang code **chỉ dùng `--note "dev"`**. Tuyệt đối chưa dùng `--note "fault=..."` cho tới khi đã
> commit dự đoán (Bước 3).

Lỗi hay gặp khi viết `solve_case`:

| Hiện tượng | Nguyên nhân |
|---|---|
| Nhiều `FALLBACK ... outside the scope of case` | dùng `case_id`/id của case khác hoặc id lấy sai từ câu chữ → dùng `referenced_order_ids` |
| Output có ref nhưng trace không có `tool_result_consumed` cho ref đó | quên emit → điểm workflow thấp |
| Kết luận theo lời khách nhưng sai | tin số liệu khách thay vì evidence |
| Trùng/thu thừa bị nhầm thành trả nhiều phần | không so tổng capture với tiền hàng + ship |

✅ Checkpoint 2: `day24 validate` PASS · trace có đủ 4 loại event · `day24 run --note "dev"` **0 fallback**.

Nên commit code ở đây:

```powershell
git add src/student_agent/workflow.py
```

```powershell
git commit -m "Implement solve_case multi-agent workflow"
```

---

## Bước 3 · Thí nghiệm độ bền (2:00–2:30)

### 3.1 Tạo báo cáo và ghi dự đoán — COMMIT TRƯỚC

```powershell
Copy-Item report\individual\TEMPLATE.md report\individual\2A202603698_NguyenThiDuyen.md
```

Điền phần đầu (họ tên, MSSV, URL fork) và **mục 0 – Dự đoán**: với mỗi `fault` ∈ {0; 0,05; 0,2}
đoán `retries`, `fallback_cases` và **giải thích cơ chế** (vì sao). Gợi ý suy luận:

- `fault=0`: không lỗi → retries ≈ 0, fallback = 0.
- `fault=0.05`: mỗi lời gọi lỗi 5% → retries ≈ 5% × số server_calls; xác suất 1 lời gọi lỗi cả 3
  lần ≈ 0,05³ = 0,000125 → gần như không có fallback.
- `fault=0.2`: retries ≈ 20–25% số lời gọi; xác suất hỏng cả 3 lần ≈ 0,2³ = 0,008/lời gọi → với
  vài trăm lời gọi, có thể vài case fallback.

Commit **trước** lần chạy `fault=...` đầu tiên (coach đối chiếu giờ commit với cột `at` trong `runs.csv`):

```powershell
git add report/individual/2A202603698_NguyenThiDuyen.md
```

```powershell
git commit -m "Du doan thi nghiem"
```

Ghi mã commit vào dòng `Commit dự đoán:` của báo cáo (`git log -1 --format=%h`).

### 3.2 Chạy 3 điều kiện

Với mỗi F, ở **terminal server** dừng server (Ctrl+C) rồi khởi động lại với F mới; ở **terminal 1** chạy:

| Terminal server | Terminal 1 |
|---|---|
| `day24 mock-server` | `day24 run --note "fault=0"` |
| `day24 mock-server --fault-rate 0.05` | `day24 run --note "fault=0.05"` |
| `day24 mock-server --fault-rate 0.2` | `day24 run --note "fault=0.2"` |

`fault=0.2` mất khoảng 1,5 phút vì backoff — bình thường, không phải treo.

Nếu thấy lỗi lạ không được retry, xem chuỗi lỗi trong stderr, có thể bổ sung `TRANSIENT_MARKERS` /
`NOT_FOUND_MARKERS` trong `resilience.py` và ghi lại vào mục 5 của `ARCHITECTURE.md`.

### 3.3 Chạy giả lập naive vs resilient

```powershell
day24 simulate
```

Chép bảng vào mục 2 của báo cáo; chọn một kịch bản naive **CRASH** hoặc **gọi trùng** (vd
`server_503_twice` → retry; `duplicate_calls` → idempotency cache) và nêu cơ chế nào trong
`resilience.py` sửa nó.

### 3.4 ⚠️ Chạy lần cuối KHÔNG lỗi

Bài chấm theo `outputs/` của **lần chạy cuối**. Sau thí nghiệm phải:

```powershell
day24 mock-server
```

(server không `--fault-rate`), rồi:

```powershell
day24 run --note "final"
```

✅ Checkpoint 3: `results/runs.csv` có 3 dòng `fault=0`, `fault=0.05`, `fault=0.2` + 1 dòng `final`;
dự đoán commit trước; bảng simulate đã chép.

---

## Bước 4 · Báo cáo và ARCHITECTURE (2:30–3:00)

### 4.1 Báo cáo `report/individual/2A202603698_NguyenThiDuyen.md`

| Mục | Điểm | Cần viết |
|---|---|---|
| 0. Dự đoán | 4 | đã commit; sau khi chạy: dự đoán nào sai, sai vì cơ chế gì |
| 1. Thí nghiệm | 8 + 4 | bảng `requests`, `server_calls`, `retries`, `failures`, `fallback_cases`, `workflow_sha` **chép đúng từ `runs.csv`**; giải thích bằng số: retry che lỗi tới mức nào, khi nào bắt đầu fallback, vì sao `server_calls` > `requests` khi có lỗi (mỗi retry là 1 lời gọi server thêm) |
| 2. Simulate | 4 | bảng + 1 kịch bản + cơ chế sửa |
| 3. Ba case khó | 8 | 1 case `insufficient_evidence`, 1 case có `data_conflicts`, 1 case làm sai/không chắc: lời khách, agent gọi tool nào, `evidence_ref` nào, kết luận, confidence |
| 4. Giới hạn | 6 | 4 phần **mô phỏng** (dữ liệu, lời khiếu nại, gateway + lỗi tiêm, cách chấm), mỗi phần 1 hệ quả cụ thể |
| 5. Ghi nhận hỗ trợ | 2 | AI đã dùng (cho phần nào), tài liệu, người trao đổi |

Toàn bài: **mọi so sánh phải có metric + điều kiện**, vd “fault=0.2: 3 fallback, 41 retries”, không
viết “ổn định hơn” (thiếu mỗi câu trừ 1 điểm, tối đa −4).

`day24 verify` yêu cầu báo cáo: đúng 1 file `2A202603698_*.md`, không còn `<điền ...>`, ≥ 8 con số,
có chữ “mô phỏng” và mục “Ghi nhận hỗ trợ”.

Tìm case cho mục 3:

```powershell
Select-String -Path outputs\*.json -Pattern '"insufficient_evidence"' -List | Select-Object -First 5 Path
```

```powershell
Select-String -Path outputs\*.json -Pattern '"selected_source"' -List | Select-Object -First 5 Path
```

### 4.2 `ARCHITECTURE.md` (10 điểm)

Thay **mọi `TODO`** và đoạn hướng dẫn bằng thiết kế của bạn, đủ 7 mục:

1. **System overview** — sơ đồ luồng input → coordinator → specialists → verifier → output/trace.
2. **Agent ownership** — bảng 6 actor: input, trách nhiệm, output/handoff, **tool nào được gọi**.
3. **Giao tiếp giữa agent** — dữ liệu giao/nhận, correlation theo `case_id`, điều kiện handoff,
   decision code, cách tránh vòng lặp.
4. **Evidence lifecycle** — validate response, lưu ref, map ref vào kết luận, emit `tool_result_consumed`,
   không dùng chéo case.
5. **Failure policy** — điền 2 dòng còn `TODO`: *Source conflict* (hỏi `data_sources`, chọn nguồn,
   ghi `data_conflicts`) và *Invalid specialist result* (verifier hạ cấp → `needs_investigation`).
6. **Verification invariants** — schema, entity scope, evidence ownership, claim linkage, tổng tiền,
   nhất quán trách nhiệm/hành động, giới hạn confidence.
7. **Reproducibility** — Python version, lệnh chạy, có/không dùng LLM (model nào), concurrency, seed.
   Không ghi API key.

---

## Bước 5 · Đóng gói, kiểm tra, nộp

### 5.1 Kiểm tra cuối (server phải đang chạy không `--fault-rate`)

```powershell
pytest -q
```

Nếu đã sửa `workflow.py` sau lần `final` thì chạy lại:

```powershell
day24 run --note "final"
```

```powershell
day24 package
```

```powershell
day24 verify --mssv 2A202603698
```

`verify` in `[PASS]`/`[FAIL]` cho 9 mục: key, dữ liệu, output & trace, provenance evidence, không đọc
file server, số lần chạy thí nghiệm, ZIP, báo cáo, ARCHITECTURE. **Sửa hết FAIL** trước khi nộp.

### 5.2 Commit và push

```powershell
git add -- src/student_agent/ ARCHITECTURE.md results/runs.csv submission/submission.zip
```

```powershell
git add -- report/individual/2A202603698_NguyenThiDuyen.md
```

```powershell
git diff --cached --name-only
```

(kiểm tra **không có `.env`**), rồi:

```powershell
git commit -m "Nop bai Day 24 Track 3"
```

```powershell
git push
```

Không commit: `.env`, `.venv/`, `inputs/`, `outputs/`, `traces/`, `mock-data/`, `case-set.json`
(`.gitignore` đã chặn).

### 5.3 Nộp LMS

1. Mở trang fork trong **cửa sổ ẩn danh** → phải xem được (repo **Public**).
2. Nộp URL `https://github.com/<TAI_KHOAN>/K5-L3A-Track3-Day24-NguyenThiDuyen-2A202603698-MCP-A2A-AI-Gateway`
   lên bài Day 24 trên LMS **trước 23:59 ngày 10/12/2026**.

### Checklist cuối

- [ ] `pytest -q` PASS
- [ ] Dự đoán đã commit **trước** lần chạy `fault=...` đầu tiên
- [ ] `runs.csv` có `fault=0`, `fault=0.05`, `fault=0.2` và lần `final` (server không lỗi) chạy cuối cùng
- [ ] `day24 package` + `day24 verify --mssv 2A202603698` → mọi mục `[PASS]`
- [ ] `ARCHITECTURE.md` không còn `TODO`; báo cáo không còn `<điền ...>`; số khớp `runs.csv`
- [ ] `git diff --cached --name-only` không có `.env`
- [ ] Fork Public, mở được ở cửa sổ ẩn danh; đã nộp link LMS

---

## Chuẩn bị câu hỏi của coach

Bạn phải giải thích được mọi dòng trong `workflow.py`. Ví dụ câu hỏi:

- “Chỉ vào dòng quyết định `primary_issue` trong `solve_case`.”
- “Case này vì sao là `insufficient_evidence` mà không phải `unsupported_claim`?”
  → `insufficient_evidence`: **không có** evidence (vd `found=false`); `unsupported_claim`: **có**
  evidence và nó **nói ngược** lời khách.
- “Lỗi 503 đi qua những lớp nào trước khi thành fallback?”
  → server trả 503 → `ResilientGateway.classify` = transient → retry tối đa 3 lần (backoff + jitter)
  → vẫn lỗi → `GatewayError` → (`try_call`: agent hạ cấp) hoặc (`call`: CLI ghi fallback
  `insufficient_evidence`, confidence 0.2, hoàn 0, `verification_completed` với `FALLBACK_TOOL_TRANSIENT`).

---

## Lỗi thường gặp

| Triệu chứng | Cách gỡ |
|---|---|
| `MCP_API_KEY must look like sk-team-...` | sửa `.env`: `sk-team-2A202603698_<chuỗi>`, phần sau `sk-team-` ≥ 16 ký tự |
| `case-set.json` / `world.json not found` | chạy lại `scripts\download_data.ps1` |
| `world.json does not match the course data` | xoá `data/olist/`, chạy lại script |
| `address already in use` | `day24 mock-server --port 8011` và sửa `MCP_ENDPOINT` cho khớp |
| `ConnectError` / `Connection refused` / `MCPError: Not Found` | server chưa chạy hoặc `MCP_ENDPOINT` sai cổng |
| `Server returned an error response` | key `.env` khác lúc bật server → sửa `.env` rồi **khởi động lại server** |
| `cited evidence refs are not in mock-data/audit.jsonl` | đã xoá audit / đổi key → chạy lại `day24 run` rồi `day24 package` |
| `verify`: `workflow.py changed after the last run` | `day24 run --note "final"` rồi `day24 package` lại |
| PowerShell chặn `Activate.ps1` | dùng `.\.venv\Scripts\day24.exe` |

---

## Bonus (tuỳ chọn, +10, làm sau buổi)

Cài thêm `python -m pip install -e ".[dev,advanced]"`. Code để trong `advanced/`, có README cách chạy.

- **MCP Apps (+5)** — `docs/advanced/01-mcp-apps.md`: server `case-review` chỉ đọc `outputs/`,
  `traces/`; tool `review_case(case_id)` có UI `ui://case-review/review.html`; tool `flag_case`
  idempotent; test client in-process; ảnh/GIF trong báo cáo.
- **AG-UI (+5)** — `docs/advanced/02-ag-ui.md`: web app 2 khung (timeline stream SSE `TOOL_CALL_*`,
  `STEP_*`, `STATE_DELTA` từ chính `solve_case`; chat trả lời từ output); test thứ tự sự kiện; ảnh/GIF.

---

## Phụ lục A · Case mẫu và luật (đã khảo sát qua MCP)

Dữ liệu dưới đây lấy bằng cách gọi MCP (không đọc `world.json`). Đây là **ghi chú tra cứu khi code**,
không phải đáp án chính thức: code của bạn vẫn phải tự lấy evidence và tự suy luận cho từng case.

### A.1 Nội dung `get_policy`

| Topic | Luật |
|---|---|
| `refund` | Đơn huỷ/hết hàng đã trả tiền → hoàn **toàn bộ tiền đã capture**; refund line dùng `order_id` (`refund_line_entity`) |
| `late_delivery` | Trễ khi **ngày lịch** giao > `order_estimated_delivery_date`. Bồi thường = **tổng `freight_value`** của đơn. **Seller** chịu nếu bàn giao cho hãng **sau** `shipping_limit_date` muộn nhất của các item; ngược lại **logistics provider** |
| `refund_sla` | `processing_days = 15`. Pending trong hạn → **không hoàn thêm**, báo ngày dự kiến. Refund failed → **hoàn lại toàn bộ**, lỗi do payment provider |
| `payments` | Split: nhiều capture có tổng = tiền hàng + ship là hợp lệ. Duplicate: 2 capture cùng `authorization_id` và cùng số tiền → hoàn lần trùng. Overcharge: tổng capture > tiền hàng + ship → hoàn phần chênh |
| `data_sources` | Ngày giao: **shipment (carrier tracking)** được tin hơn bản ghi order |

### A.2 Tên field

| Tool | Field quan trọng |
|---|---|
| `get_order` | `order_status` (`canceled`, `unavailable`, `delivered`…), `order_delivered_customer_date`, `order_estimated_delivery_date`; không tồn tại → chỉ có `found: false` |
| `get_order_items` | `items[]`: `item_id`, `seller_id`, `shipping_limit_date`, `price`, `freight_value` |
| `get_payments` | `payments[]`: `payment_reference`, `authorization_id`, `payment_sequential`, `payment_type`, `payment_value`, `status`, `captured_at` |
| `get_shipment` | `shipment_id`, `carrier_id`, `handed_to_carrier_at`, `shipping_limit_date`, `estimated_delivery_date`, `delivered_at`, `status`; không có → `found: false` |
| `get_refunds` | `refunds[]`: `refund_id`, `payment_reference`, `amount`, `requested_at`, `expected_by`, `status` (`pending`/`failed`), `failure_reason` |
| input case | `received_at` dạng `2017-09-24T20:50:12Z` (MCP dạng `2017-09-24 20:50:12`, cần chuẩn hoá khi so) |

### A.3 Case mẫu cho 11 loại

| `primary_issue` | Case | Evidence then chốt | Tiền hoàn (BRL) | Ghi chú |
|---|---|---|---|---|
| `canceled_order_paid` | 001, 003 | `canceled`, capture 56.47 / 187.67, `refunds: []` | 56.47 / 187.67 | `entity_id = order_id` |
| `unavailable_order_paid` | 010 | `unavailable`, `items: []`, capture 1528.99 | 1528.99 | `seller_ids = []`, tiền lấy từ payments (không có items) |
| `late_delivery_seller` | 015, 020, 039 | trễ; bàn giao **sau** hạn seller | tổng freight (015: 15.10) | 020: cùng ngày nhưng muộn **giờ** vẫn là seller |
| `late_delivery_logistics` | 002, 032, 038, 048 | trễ; bàn giao **trước** hạn seller | tổng freight | 032: giao 01:56 ngày hôm sau vẫn là trễ (ngày lịch) |
| `valid_split_payment` | 006 | 83.80 + 100.00 = 183.80 = 149.00 + 34.80, khác authorization | 0 | `no_action`; khách nói "charged twice" nhưng sai |
| `payment_mismatch` | 009 | 1 capture 87.95 > 58.80 + 18.29 = 77.09 | 10.86 | chỉ 1 lần trừ vẫn có thể thu thừa |
| `duplicate_charge` | 030 | 2 × 45.54, **cùng** `auth_ffcf8c16a144`; đơn 2 item = 45.54 | 45.54 | hoàn lần trùng (`pay_5f1c60ea59b90e2e`, sequential 2) |
| `refund_pending` | 004 (+014, 023, 040, 052, 056) | refund `pending`, khiếu nại 09-24 < `expected_by` 10-02 | 0 | **không** xếp `canceled_order_paid` (sẽ hoàn 2 lần) |
| `refund_failed` | 047, 062 | refund `failed`, `failure_reason: account_closed`, 517.64 | 517.64 | dù còn trong SLA; `entity_id = refund_id` |
| `unsupported_claim` | 045, 033, 041, 050 | đã giao **sớm** hơn hẹn | 0 | 045: khách nói "never received" nhưng `delivered` |
| `insufficient_evidence` | 007, 042 | mọi tool `found: false` | 0 | confidence thấp, trích ref của `get_order` |

Case có `data_conflicts` (hợp cho báo cáo mục 3.2):

| Case | Order ghi | Shipment ghi | Chọn | Kết luận |
|---|---|---|---|---|
| 021 | 2018-01-08 | 2018-01-09 | shipment | `late_delivery_logistics`, trễ 22 ngày (khớp lời khách) |
| 022 | 2017-05-17 | 2017-05-18 | shipment | `late_delivery_seller`, trễ 6 ngày (khách nói 11, phóng đại) |

Điểm còn phải tự quyết và ghi lý do (hợp cho mục 3.3 "case không chắc"):

- `refund_pending`: `case_status` là `no_action` (không tiền) hay `action_required` (báo khách ngày dự kiến)?
- `payment_mismatch`: `entity_id` là `order_id` hay `payment_reference`? (policy `payments` không nói rõ)
- Refund `pending` nhưng **đã quá** `expected_by`: chưa gặp case; xử lý thế nào (vd `needs_investigation`)?

### A.4 Thứ tự quyết định gợi ý

```text
1. get_order found=false                                   → insufficient_evidence (dừng sớm)

Nhóm refund / huỷ / hết hàng (order_status canceled | unavailable, hoặc khách nhắc refund):
2. có refund status=failed                                 → refund_failed (hoàn amount, entity=refund_id)
3. có refund status=pending, received_at ≤ expected_by     → refund_pending (hoàn 0)
4. không refund, canceled + đã capture                     → canceled_order_paid (hoàn tổng capture)
5. không refund, unavailable + đã capture                  → unavailable_order_paid (hoàn tổng capture)

Nhóm thanh toán:
   expected = Σ(price + freight_value) của MỌI item ; captured = Σ payment_value (status captured)
6. 2 capture cùng authorization_id và cùng số tiền         → duplicate_charge (hoàn 1 lần trùng)
7. captured > expected                                     → payment_mismatch (hoàn captured − expected)
8. ≥ 2 capture và captured == expected                     → valid_split_payment (hoàn 0)

Nhóm giao hàng:
   delivered = shipment.delivered_at (data_sources); lệch order → ghi data_conflicts
9.  delivered[:10] ≤ estimated[:10]                        → unsupported_claim (hoàn 0)
10. handed_to_carrier_at > max(shipping_limit_date)        → late_delivery_seller (hoàn Σ freight)
11. ngược lại                                              → late_delivery_logistics (hoàn Σ freight)
```

Lưu ý khi code: tiền dùng `round(x, 2)` (vd `58.8 + 18.29 = 77.08999…`); so ngày giao chỉ lấy phần
ngày, so bàn giao lấy cả giờ; kiểm "có trễ không" **trước** khi xét lỗi ai (case 033: seller bàn giao
muộn nhưng đơn vẫn giao sớm → `unsupported_claim`).
