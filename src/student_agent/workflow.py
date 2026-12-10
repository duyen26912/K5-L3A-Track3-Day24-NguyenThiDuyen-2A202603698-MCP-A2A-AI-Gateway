"""L3A multi-agent workflow: coordinator -> specialist agents -> verifier.

Vòng 1: order-agent, nhánh insufficient_evidence, verifier.
Vòng 2: payment-agent, refund-agent, policy-agent; nhóm huỷ/hết hàng và nhóm thanh toán.
Vòng 3: shipment-agent, nhóm giao hàng (trễ do seller / do vận chuyển / khiếu nại không có
cơ sở), data_conflicts khi order và shipment lệch nhau.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from .resilience import ResilientGateway
from .trace import TraceWriter

SCHEMA_VERSION = "day24-l3a-output-v2"
MONEY_TOLERANCE = 0.01  # so sánh tiền BRL với sai số làm tròn

# Từ khoá để coordinator đoán sơ bộ loại khiếu nại (lời khách chỉ dùng để định tuyến,
# kết luận luôn dựa trên evidence).
CLAIM_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("delivery", re.compile(r"\blate\b|promised date|never received", re.I)),
    ("payment", re.compile(r"twice|double charge|more than one charge|several payments|"
                           r"charged more|amount taken|wrong with the payment", re.I)),
    ("refund", re.compile(r"refund|cancel|unavailable|out of stock|money is still gone", re.I)),
]


# ---------------------------------------------------------------------------
# Hộp đồ dùng chung của một case
# ---------------------------------------------------------------------------
class CaseContext:
    """Dữ liệu dùng chung trong MỘT case: case_id, gateway, trace, các evidence_ref đã nhận."""

    def __init__(self, case: dict[str, Any], gateway: ResilientGateway, trace: TraceWriter) -> None:
        self.case = case
        self.cid = case["case_id"]
        self.gateway = gateway
        self.trace = trace
        self.refs: list[str] = []  # mọi ref nhận được trong case này (verifier dùng để đối chiếu)
        self.last_ref: str | None = None  # ref của lời gọi tool gần nhất

    def assign(self, agent: str, code: str) -> None:
        """Coordinator giao việc cho một agent."""
        self.trace.emit(case_id=self.cid, event_type="task_assigned", actor="coordinator",
                        target=agent, decision_code=code)

    def handoff(self, agent: str, code: str) -> None:
        """Agent trả kết quả về coordinator."""
        self.trace.emit(case_id=self.cid, event_type="handoff", actor=agent,
                        target="coordinator", decision_code=code)

    async def fetch(self, agent: str, tool: str, **args: str) -> dict[str, Any] | None:
        """Agent gọi một tool MCP. Lỗi không cứu được -> trả None (agent tự hạ cấp), không raise."""
        outcome = await self.gateway.try_call(tool, case_id=self.cid, **args)
        if not outcome.ok or outcome.evidence is None:
            return None
        ref = outcome.evidence["evidence_ref"]
        self.trace.emit(case_id=self.cid, event_type="tool_result_consumed", actor=agent,
                        tool_name=tool, evidence_refs=[ref])
        self.last_ref = ref
        if ref not in self.refs:
            self.refs.append(ref)
        return outcome.evidence["data"]


# ---------------------------------------------------------------------------
# Tạo output đúng schema
# ---------------------------------------------------------------------------
def make_output(
    ctx: CaseContext,
    *,
    issue: str,
    status: str,
    confidence: float,
    causes: list[str],
    parties: list[tuple[str, str | None]],
    refund_lines: list[dict[str, Any]] | None = None,
    actions: list[str] | None = None,
    entities: dict[str, list[str]] | None = None,
    conflicts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Ghép output theo contracts/schemas/l3a-output-v2.schema.json."""
    lines = refund_lines or []
    base_entities: dict[str, list[str]] = {
        "order_ids": [], "item_ids": [], "seller_ids": [],
        "payment_references": [], "shipment_ids": [],
    }
    base_entities.update(entities or {})
    return {
        "schema_version": SCHEMA_VERSION,
        "case_id": ctx.cid,
        "assessment": {"primary_issue": issue, "case_status": status,
                       "confidence": round(confidence, 2)},
        "affected_entities": base_entities,
        "root_cause_analysis": {
            "ranked_causes": [{"cause_code": c, "rank": i + 1} for i, c in enumerate(causes[:5])],
            "responsible_parties": [{"party_type": t, "party_id": pid} for t, pid in parties],
        },
        "evidence_refs": list(ctx.refs)[:30],
        "data_conflicts": conflicts or [],
        "financial_resolution": {
            "currency": "BRL",
            "recommended_refund_brl": round(sum(line["amount_brl"] for line in lines), 2),
            "refund_lines": lines,
        },
        "resolution_actions": actions or [],
    }


def insufficient_output(ctx: CaseContext, cause: str, order_ids: list[str]) -> dict[str, Any]:
    """Không đủ evidence để kết luận: confidence thấp, không hoàn tiền, cần người xem."""
    return make_output(
        ctx, issue="insufficient_evidence", status="needs_investigation", confidence=0.2,
        causes=[cause], parties=[("unknown", None)],
        actions=["ESCALATE_TO_MANUAL_REVIEW"], entities={"order_ids": order_ids},
    )


# ---------------------------------------------------------------------------
# Specialist agents
# ---------------------------------------------------------------------------
async def order_agent(
    ctx: CaseContext, order_id: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Tra đơn và item. Trả (order, items); order=None nếu nguồn lỗi."""
    ctx.assign("order-agent", "LOOKUP_ORDER")
    order = await ctx.fetch("order-agent", "get_order", order_id=order_id)
    if order is None:
        ctx.handoff("order-agent", "ORDER_SOURCE_UNAVAILABLE")
        return None, None
    if order.get("found") is False:
        ctx.handoff("order-agent", "ORDER_NOT_FOUND")
        return order, None
    items = await ctx.fetch("order-agent", "get_order_items", order_id=order_id)
    ctx.handoff("order-agent", "ORDER_FOUND")
    return order, items


async def payment_agent(ctx: CaseContext, order_id: str) -> dict[str, Any] | None:
    """Đọc các lần trừ tiền: tổng đã capture và các lần capture trùng.

    Trả None nếu nguồn payment lỗi. ``duplicates`` là các capture thừa: cùng
    authorization_id và cùng số tiền với một capture trước đó (giữ lại lần đầu tiên).
    """
    ctx.assign("payment-agent", "CHECK_PAYMENTS")
    data = await ctx.fetch("payment-agent", "get_payments", order_id=order_id)
    if data is None:
        ctx.handoff("payment-agent", "PAYMENT_SOURCE_UNAVAILABLE")
        return None
    captured = [p for p in data.get("payments", []) if p.get("status") == "captured"]
    captured.sort(key=lambda p: (p.get("captured_at") or "", p.get("payment_sequential") or 0))
    seen: set[tuple[str, float]] = set()
    duplicates: list[dict[str, Any]] = []
    for p in captured:
        key = (p.get("authorization_id") or "", round(float(p["payment_value"]), 2))
        if key in seen:
            duplicates.append(p)
        seen.add(key)
    summary = {
        "captured": captured,
        "total": round(sum(float(p["payment_value"]) for p in captured), 2),
        "duplicates": duplicates,
        "references": [p["payment_reference"] for p in captured],
    }
    if duplicates:
        code = "DUPLICATE_CAPTURE_FOUND"
    elif len(captured) > 1:
        code = "MULTIPLE_CAPTURES"
    elif captured:
        code = "SINGLE_CAPTURE"
    else:
        code = "NO_CAPTURE"
    ctx.handoff("payment-agent", code)
    return summary


async def refund_agent(ctx: CaseContext, order_id: str) -> list[dict[str, Any]] | None:
    """Đọc các yêu cầu hoàn tiền của đơn. Trả None nếu nguồn refund lỗi."""
    ctx.assign("refund-agent", "CHECK_REFUNDS")
    data = await ctx.fetch("refund-agent", "get_refunds", order_id=order_id)
    if data is None:
        ctx.handoff("refund-agent", "REFUND_SOURCE_UNAVAILABLE")
        return None
    refunds = data.get("refunds", [])
    statuses = {r.get("status") for r in refunds}
    if "failed" in statuses:
        code = "REFUND_FAILED_FOUND"
    elif "pending" in statuses:
        code = "REFUND_PENDING_FOUND"
    elif refunds:
        code = "REFUND_OTHER_STATUS"
    else:
        code = "NO_REFUND"
    ctx.handoff("refund-agent", code)
    return refunds


async def shipment_agent(ctx: CaseContext, order_id: str) -> dict[str, Any] | None:
    """Đọc vận đơn của hãng vận chuyển. Trả None nếu nguồn lỗi; {'found': False} nếu không có."""
    ctx.assign("shipment-agent", "CHECK_SHIPMENT")
    data = await ctx.fetch("shipment-agent", "get_shipment", order_id=order_id)
    if data is None:
        ctx.handoff("shipment-agent", "SHIPMENT_SOURCE_UNAVAILABLE")
        return None
    if data.get("found") is False:
        code = "SHIPMENT_NOT_FOUND"
    elif data.get("delivered_at"):
        code = "SHIPMENT_DELIVERED"
    else:
        code = "SHIPMENT_NOT_DELIVERED"
    ctx.handoff("shipment-agent", code)
    return data


async def policy_agent(ctx: CaseContext, topic: str, rule_code: str) -> dict[str, Any] | None:
    """Lấy chính sách cho loại vấn đề và ghi lại luật được áp (policy_decided)."""
    ctx.assign("policy-agent", f"POLICY_{topic.upper()}")
    data = await ctx.fetch("policy-agent", "get_policy", topic=topic)
    if data is None:
        ctx.handoff("policy-agent", "POLICY_SOURCE_UNAVAILABLE")
        return None
    ctx.trace.emit(case_id=ctx.cid, event_type="policy_decided", actor="policy-agent",
                   decision_code=rule_code,
                   evidence_refs=[ctx.last_ref] if ctx.last_ref else None)
    ctx.handoff("policy-agent", rule_code)
    return data


# ---------------------------------------------------------------------------
# Hàm tiện ích cho suy luận
# ---------------------------------------------------------------------------
def classify_claim(message: str) -> str:
    """Đoán sơ bộ loại khiếu nại từ lời khách: delivery | payment | refund | unknown."""
    for label, pattern in CLAIM_PATTERNS:
        if pattern.search(message):
            return label
    return "unknown"


def normalize_ts(value: str | None) -> str:
    """'2017-09-24T20:50:12Z' và '2017-09-24 20:50:12' -> cùng dạng 'YYYY-MM-DD HH:MM:SS'."""
    return (value or "").replace("T", " ").replace("Z", "")[:19]


def parse_ts(value: str | None) -> datetime | None:
    """Chuỗi thời gian (MCP hoặc input) -> datetime để so cả ngày lẫn giờ."""
    text = normalize_ts(value)
    return datetime.fromisoformat(text) if text else None


def item_entities(order_id: str, items: dict[str, Any] | None) -> dict[str, list[str]]:
    """affected_entities lấy từ evidence của order và items."""
    rows = (items or {}).get("items", [])
    return {
        "order_ids": [order_id],
        "item_ids": list(dict.fromkeys(i["item_id"] for i in rows)),
        "seller_ids": list(dict.fromkeys(i["seller_id"] for i in rows if i.get("seller_id"))),
    }


def expected_total(items: dict[str, Any] | None) -> float | None:
    """Tiền hàng + phí ship của MỌI item; None nếu không có item."""
    rows = (items or {}).get("items", [])
    if not rows:
        return None
    return round(sum(float(i["price"]) + float(i["freight_value"]) for i in rows), 2)


# ---------------------------------------------------------------------------
# Suy luận theo nhóm vấn đề
# ---------------------------------------------------------------------------
async def resolve_canceled_or_unavailable(
    ctx: CaseContext, order_id: str, order: dict[str, Any], items: dict[str, Any] | None
) -> dict[str, Any]:
    """Đơn huỷ / hết hàng: xem refund trước (tránh hoàn hai lần), rồi mới xét tiền đã trừ."""
    entities = item_entities(order_id, items)
    payments = await payment_agent(ctx, order_id)
    refunds = await refund_agent(ctx, order_id)
    if payments is None or refunds is None:
        return insufficient_output(ctx, "PAYMENT_OR_REFUND_SOURCE_UNAVAILABLE", [order_id])
    entities["payment_references"] = payments["references"]

    failed = [r for r in refunds if r.get("status") == "failed"]
    pending = [r for r in refunds if r.get("status") == "pending"]
    if failed:
        await policy_agent(ctx, "refund_sla", "REISSUE_FAILED_REFUND")
        lines = [{"reason_code": "REFUND_REISSUE", "amount_brl": round(float(r["amount"]), 2),
                  "entity_id": r["refund_id"]} for r in failed]
        causes = ["REFUND_FAILED"] + [
            str(r["failure_reason"]).upper() for r in failed if r.get("failure_reason")]
        return make_output(
            ctx, issue="refund_failed", status="action_required", confidence=0.9,
            causes=causes, parties=[("payment_provider", None)], refund_lines=lines,
            actions=["REISSUE_REFUND", "NOTIFY_CUSTOMER"], entities=entities,
        )
    if pending:
        await policy_agent(ctx, "refund_sla", "PENDING_REFUND_WITHIN_SLA")
        received = normalize_ts(ctx.case.get("received_at"))
        overdue = any(received > normalize_ts(r.get("expected_by")) for r in pending)
        if overdue:
            return make_output(
                ctx, issue="refund_pending", status="needs_investigation", confidence=0.5,
                causes=["REFUND_PENDING_PAST_SLA"], parties=[("platform", None)],
                actions=["ESCALATE_TO_MANUAL_REVIEW"], entities=entities,
            )
        return make_output(
            ctx, issue="refund_pending", status="no_action", confidence=0.85,
            causes=["REFUND_PENDING_WITHIN_SLA"], parties=[("platform", None)],
            actions=["INFORM_CUSTOMER_REFUND_ETA"], entities=entities,
        )

    if payments["total"] <= 0:
        # Đơn huỷ/hết hàng nhưng không có lần trừ tiền nào: lời khách không được dữ liệu ủng hộ.
        return make_output(
            ctx, issue="unsupported_claim", status="no_action", confidence=0.7,
            causes=["NO_CAPTURED_PAYMENT"], parties=[("unknown", None)], entities=entities,
        )
    unavailable = order.get("order_status") == "unavailable"
    await policy_agent(ctx, "refund", "FULL_REFUND_OF_CAPTURED_AMOUNT")
    reason = "UNAVAILABLE_ORDER_REFUND" if unavailable else "CANCELED_ORDER_REFUND"
    cause = "ORDER_UNAVAILABLE_AFTER_PAYMENT" if unavailable else "ORDER_CANCELED_AFTER_PAYMENT"
    line = {"reason_code": reason, "amount_brl": payments["total"], "entity_id": order_id}
    return make_output(
        ctx,
        issue="unavailable_order_paid" if unavailable else "canceled_order_paid",
        status="action_required", confidence=0.9,
        causes=[cause],
        parties=[("platform", None)],
        refund_lines=[line],
        actions=["REFUND_CAPTURED_AMOUNT", "NOTIFY_CUSTOMER"], entities=entities,
    )


async def resolve_payment_claim(
    ctx: CaseContext, order_id: str, items: dict[str, Any] | None
) -> dict[str, Any]:
    """Nhóm thanh toán: trùng -> thu thừa -> trả nhiều phần hợp lệ (theo đúng thứ tự)."""
    entities = item_entities(order_id, items)
    payments = await payment_agent(ctx, order_id)
    expected = expected_total(items)
    if payments is None or expected is None:
        return insufficient_output(ctx, "PAYMENT_OR_ITEM_EVIDENCE_MISSING", [order_id])
    entities["payment_references"] = payments["references"]

    if payments["duplicates"]:
        await policy_agent(ctx, "payments", "REFUND_DUPLICATE_CAPTURE")
        lines = [{"reason_code": "DUPLICATE_CAPTURE",
                  "amount_brl": round(float(p["payment_value"]), 2),
                  "entity_id": p["payment_reference"]} for p in payments["duplicates"]]
        return make_output(
            ctx, issue="duplicate_charge", status="action_required", confidence=0.9,
            causes=["DUPLICATE_CAPTURE_SAME_AUTHORIZATION"], parties=[("payment_provider", None)],
            refund_lines=lines, actions=["REFUND_DUPLICATE_CAPTURE", "NOTIFY_CUSTOMER"],
            entities=entities,
        )
    diff = round(payments["total"] - expected, 2)
    if diff > MONEY_TOLERANCE:
        await policy_agent(ctx, "payments", "REFUND_OVERCHARGE_DIFFERENCE")
        entity = payments["references"][0] if len(payments["references"]) == 1 else order_id
        return make_output(
            ctx, issue="payment_mismatch", status="action_required", confidence=0.85,
            causes=["CAPTURED_ABOVE_ORDER_TOTAL"], parties=[("platform", None)],
            refund_lines=[{"reason_code": "OVERCHARGE", "amount_brl": diff, "entity_id": entity}],
            actions=["REFUND_OVERCHARGE", "NOTIFY_CUSTOMER"], entities=entities,
        )
    if abs(diff) <= MONEY_TOLERANCE and len(payments["captured"]) > 1:
        await policy_agent(ctx, "payments", "SPLIT_PAYMENT_IS_VALID")
        return make_output(
            ctx, issue="valid_split_payment", status="no_action", confidence=0.85,
            causes=["SPLIT_PAYMENT_MATCHES_ORDER_TOTAL"], parties=[("unknown", None)],
            actions=["EXPLAIN_SPLIT_PAYMENT_TO_CUSTOMER"], entities=entities,
        )
    if abs(diff) <= MONEY_TOLERANCE:
        # Một lần trừ, đúng bằng tiền đơn: dữ liệu nói ngược lời khách.
        await policy_agent(ctx, "payments", "SINGLE_CAPTURE_MATCHES_TOTAL")
        return make_output(
            ctx, issue="unsupported_claim", status="no_action", confidence=0.75,
            causes=["PAYMENT_MATCHES_ORDER_TOTAL"], parties=[("unknown", None)],
            entities=entities,
        )
    # Trừ ít hơn tiền đơn: không thuộc luật nào trong policy -> cần người xem.
    return make_output(
        ctx, issue="payment_mismatch", status="needs_investigation", confidence=0.4,
        causes=["CAPTURED_BELOW_ORDER_TOTAL"], parties=[("unknown", None)],
        actions=["ESCALATE_TO_MANUAL_REVIEW"], entities=entities,
    )


async def resolve_delivery_claim(
    ctx: CaseContext, order_id: str, order: dict[str, Any], items: dict[str, Any] | None
) -> dict[str, Any]:
    """Nhóm giao hàng: xác định có trễ không (ngày lịch), rồi mới xét lỗi seller hay vận chuyển."""
    entities = item_entities(order_id, items)
    shipment = await shipment_agent(ctx, order_id)
    if shipment is None:
        return insufficient_output(ctx, "SHIPMENT_SOURCE_UNAVAILABLE", [order_id])
    if shipment.get("shipment_id"):
        entities["shipment_ids"] = [shipment["shipment_id"]]

    # 1. Ngày giao: carrier tracking (shipment) được tin hơn order (policy data_sources).
    order_delivered = order.get("order_delivered_customer_date")
    ship_delivered = shipment.get("delivered_at")
    conflicts: list[dict[str, Any]] = []
    if order_delivered and ship_delivered and order_delivered != ship_delivered:
        await policy_agent(ctx, "data_sources", "CARRIER_TRACKING_AUTHORITATIVE")
        conflicts.append({
            "field": "delivered_at", "sources": ["order", "shipment"],
            "selected_source": "shipment", "resolution_code": "CARRIER_TRACKING_AUTHORITATIVE",
        })
    delivered = parse_ts(ship_delivered or order_delivered)
    estimated = parse_ts(shipment.get("estimated_delivery_date")
                         or order.get("order_estimated_delivery_date"))
    if delivered is None or estimated is None:
        return insufficient_output(ctx, "DELIVERY_DATE_MISSING", [order_id])

    # 2. Có trễ không: so theo NGÀY LỊCH, không so giờ.
    await policy_agent(ctx, "late_delivery", "LATE_DELIVERY_RULES")
    late_days = (delivered.date() - estimated.date()).days
    if late_days <= 0:
        return make_output(
            ctx, issue="unsupported_claim", status="no_action", confidence=0.85,
            causes=["DELIVERED_ON_OR_BEFORE_ESTIMATE"], parties=[("unknown", None)],
            actions=["INFORM_CUSTOMER_DELIVERY_RECORD"], entities=entities, conflicts=conflicts,
        )

    # 3. Lỗi ai: so THỜI ĐIỂM bàn giao với shipping_limit_date muộn nhất (cả ngày và giờ).
    rows = (items or {}).get("items", [])
    limits = [parse_ts(i.get("shipping_limit_date")) for i in rows]
    latest_limit = max((t for t in limits if t is not None), default=None)
    handed = parse_ts(shipment.get("handed_to_carrier_at")
                      or order.get("order_delivered_carrier_date"))
    if latest_limit is None or handed is None:
        return make_output(
            ctx, issue="late_delivery_logistics", status="needs_investigation", confidence=0.4,
            causes=["HANDOVER_TIME_UNKNOWN"], parties=[("unknown", None)],
            actions=["ESCALATE_TO_MANUAL_REVIEW"], entities=entities, conflicts=conflicts,
        )
    freight = round(sum(float(i["freight_value"]) for i in rows), 2)
    line = {"reason_code": "LATE_DELIVERY_FREIGHT_REFUND", "amount_brl": freight,
            "entity_id": order_id}
    if handed > latest_limit:
        parties = [("seller", sid) for sid in entities["seller_ids"]] or [("seller", None)]
        return make_output(
            ctx, issue="late_delivery_seller", status="action_required", confidence=0.9,
            causes=["SELLER_LATE_HANDOVER_TO_CARRIER"], parties=parties, refund_lines=[line],
            actions=["REFUND_FREIGHT", "NOTIFY_CUSTOMER"], entities=entities, conflicts=conflicts,
        )
    return make_output(
        ctx, issue="late_delivery_logistics", status="action_required", confidence=0.9,
        causes=["CARRIER_DELIVERED_AFTER_ESTIMATE"],
        parties=[("logistics_provider", shipment.get("carrier_id"))], refund_lines=[line],
        actions=["REFUND_FREIGHT", "NOTIFY_CUSTOMER"], entities=entities, conflicts=conflicts,
    )


# ---------------------------------------------------------------------------
# Verifier
# ---------------------------------------------------------------------------
def verifier(ctx: CaseContext, out: dict[str, Any]) -> dict[str, Any]:
    """Kiểm chéo trước khi chốt. Không qua -> hạ cấp, không 'sửa cho đẹp'."""
    problems: list[str] = []
    fin = out["financial_resolution"]
    assessment = out["assessment"]
    line_total = round(sum(line["amount_brl"] for line in fin["refund_lines"]), 2)
    if line_total != round(fin["recommended_refund_brl"], 2):
        problems.append("REFUND_TOTAL_MISMATCH")
    if any(ref not in ctx.refs for ref in out["evidence_refs"]):
        problems.append("UNKNOWN_EVIDENCE_REF")
    if not 0 <= assessment["confidence"] <= 1:
        problems.append("CONFIDENCE_OUT_OF_RANGE")
    if assessment["primary_issue"] == "insufficient_evidence" and fin["recommended_refund_brl"] > 0:
        problems.append("REFUND_WITHOUT_EVIDENCE")
    if assessment["case_status"] == "no_action" and fin["recommended_refund_brl"] > 0:
        problems.append("NO_ACTION_WITH_REFUND")
    if assessment["case_status"] == "action_required" and not out["resolution_actions"]:
        problems.append("ACTION_REQUIRED_WITHOUT_ACTION")

    if problems:
        out = insufficient_output(ctx, problems[0], out["affected_entities"]["order_ids"])
    ctx.trace.emit(case_id=ctx.cid, event_type="verification_completed", actor="verifier",
                   decision_code="PASS" if not problems else f"DOWNGRADED_{problems[0]}",
                   evidence_refs=out["evidence_refs"][:20] or None)
    return out


# ---------------------------------------------------------------------------
# Coordinator
# ---------------------------------------------------------------------------
async def solve_case(
    case: dict[str, Any], gateway: ResilientGateway, trace: TraceWriter
) -> dict[str, Any]:
    """Coordinator: giao việc cho các agent, ghép kết quả, đưa verifier kiểm rồi trả output."""
    ctx = CaseContext(case, gateway, trace)
    order_ids = case.get("referenced_order_ids") or []
    if not order_ids:
        return verifier(ctx, insufficient_output(ctx, "NO_ORDER_REFERENCED", []))
    order_id = order_ids[0]

    order, items = await order_agent(ctx, order_id)
    if order is None:
        out = insufficient_output(ctx, "ORDER_SOURCE_UNAVAILABLE", [order_id])
    elif order.get("found") is False:
        out = insufficient_output(ctx, "ORDER_NOT_FOUND", [order_id])
    elif order.get("order_status") in ("canceled", "unavailable"):
        # Trạng thái đơn (evidence) quyết định nhóm, không phụ thuộc câu chữ của khách.
        out = await resolve_canceled_or_unavailable(ctx, order_id, order, items)
    elif classify_claim(case.get("customer_message", "")) == "payment":
        out = await resolve_payment_claim(ctx, order_id, items)
    else:
        # Đơn đã/đang giao: khiếu nại giao hàng và mọi khiếu nại còn lại xét qua shipment.
        out = await resolve_delivery_claim(ctx, order_id, order, items)
    return verifier(ctx, out)
