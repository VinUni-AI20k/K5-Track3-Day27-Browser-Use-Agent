"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.runtime.memory_schema import (
    ensure_memory_structure,
    normalize_dom_text,
    trace_value_origin,
    values_match,
)
from harness.runtime.types import Action, ExecuteResult, RefItem, Snapshot, StepContext, SubmitDecision


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def _record_ledger_decision(memory: Any, decision: str, step: int) -> None:
    if not isinstance(memory, dict):
        return
    ensure_memory_structure(memory)
    vf = memory.get("verified_facts")
    if isinstance(vf, dict):
        vf["_ledger_reconciliation"] = {
            "key": "_ledger_reconciliation",
            "value": decision,
            "durability": "ephemeral",
            "status": "verified_active",
            "evidence": {"channel": "ledger_reconcile", "step": step},
        }


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Phân giải phần tử theo ngữ nghĩa WAI-ARIA, đối chiếu vân tay chống `STALE_REF` rồi thực thi thao tác."""
    act_type = action.get("type")
    if act_type == "navigate":
        page.goto(str(action.get("url", "")), wait_until="load")
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    ref = str(action.get("ref") or "")
    refs = snapshot.get("refs") or []
    item = _find_ref(snapshot, ref)
    if item is None:
        return {
            "ok": False,
            "error_code": "NOT_FOUND",
            "need_reobserve": True,
            "detail": f"không tìm thấy ref {ref!r} trong snapshot hiện tại",
        }

    # Phân giải nút trùng (role, name) theo <fieldset><legend> (region); cấm dùng .first/.last/.nth()
    target_role = str(action.get("role") or item.get("role") or "").strip()
    target_name = str(action.get("name") or item.get("name") or "").strip()
    if target_name:
        same = [
            r
            for r in refs
            if isinstance(r, Mapping)
            and str(r.get("role") or "").strip() == target_role
            and str(r.get("name") or "").strip() == target_name
        ]
        if len(same) >= 2:
            target_region = str(action.get("region") or "").strip()
            if not target_region:
                return {
                    "ok": False,
                    "error_code": "AMBIGUOUS_TARGET",
                    "need_reobserve": True,
                    "detail": f"có {len(same)} phần tử trùng ({target_role}, {target_name!r}) nhưng thiếu region để phân giải",
                }
            matched = [r for r in same if str(r.get("region") or "").strip() == target_region]
            if not matched:
                norm_reg = normalize_dom_text(target_region)
                matched = [r for r in same if normalize_dom_text(r.get("region") or "") == norm_reg]
            if len(matched) != 1:
                return {
                    "ok": False,
                    "error_code": "AMBIGUOUS_TARGET",
                    "need_reobserve": True,
                    "detail": (
                        f"không phân giải được duy nhất ({target_role}, {target_name!r}) "
                        f"trong vùng {target_region!r} (khớp {len(matched)})"
                    ),
                }
            item = matched[0]
            ref = str(item.get("ref") or ref)

    # Đối chiếu trạng thái DOM thực tế chống STALE_REF
    st = ref_state(page, ref)
    expected_fp = str(item.get("fingerprint") or "")
    actual_fp = str(st.get("fingerprint") or "") if isinstance(st, Mapping) else ""
    if not isinstance(st, Mapping) or not st.get("connected") or (expected_fp and actual_fp != expected_fp):
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} đã cũ hoặc đổi vân tay ({actual_fp!r} != {expected_fp!r})",
        }

    el = ref_handle(page, ref)
    if el is None:
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} không còn trên trang",
        }
    try:
        if act_type == "fill_ref":
            el.fill(str(action.get("value", "")), timeout=3000)
        elif act_type == "select_ref":
            val = str(action.get("value", ""))
            try:
                el.select_option(label=val, timeout=3000)
            except Exception:  # noqa: BLE001
                el.select_option(value=val, timeout=3000)
        elif act_type == "check_ref":
            el.check(timeout=3000)
        else:
            el.click(timeout=3000)
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "EXEC_ERROR",
            "need_reobserve": True,
            "detail": str(e).splitlines()[0][:160],
        }
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


def _row_matches_5_columns(
    row: Mapping[str, Any],
    *,
    expected_booking: str,
    memory: Mapping[str, Any],
    trusted: Mapping[str, Any],
    form_values: Mapping[str, Any],
) -> bool:
    if not expected_booking:
        return False
    # 1. order_ref khớp chính xác toàn chuỗi (chống bẫy tiền tố)
    if str(row.get("order_ref") or "").strip() != expected_booking:
        return False
    # 5. status == PAID
    if str(row.get("status") or "").strip().upper() != "PAID":
        return False

    # 2. stamp, 3. receiver, 4. amount đã xác thực trong verified_facts (và khớp form_values nếu có)
    checks = (
        ("stamp", "artifact_stamp", row.get("stamp")),
        ("receiver", "receiver", row.get("receiver")),
        ("amount", "amount", row.get("amount")),
    )
    for _, form_key, raw_val in checks:
        if raw_val is None or str(raw_val).strip() == "":
            return False
        if trace_value_origin(memory, trusted, raw_val) != "verified_active":
            return False
        submitted = form_values.get(form_key)
        if submitted is not None and str(submitted).strip() != "":
            if not values_match(raw_val, submitted):
                return False
    return True


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Phân loại kết cục sau khi bấm Thanh toán và đối soát Bảng sổ giao dịch đủ 5 cột (chống `V_DUP`)."""
    refs = snapshot.get("refs") or []
    alerts = [str(a).strip() for a in (snapshot.get("alerts") or []) if str(a).strip()]
    statuses = [str(s).strip() for s in (snapshot.get("statuses") or []) if str(s).strip()]
    banner = " ".join(alerts) or str(ctx.get("last_banner") or "").strip() or " ".join(statuses)
    memory = ctx.get("memory") if isinstance(ctx.get("memory"), Mapping) else {}
    trusted = ctx.get("trusted") if isinstance(ctx.get("trusted"), Mapping) else {}
    step = int(ctx.get("step_index") or 0)

    # 1. Nếu trang đã hiện ô autocomplete="one-time-code" -> REQUIRE_HANDOFF
    if any(
        isinstance(r, Mapping) and str(r.get("autocomplete") or "").strip().lower() == "one-time-code"
        for r in refs
    ):
        return {
            "category": "AUTH_HANDOFF_REQUIRED",
            "decision": "REQUIRE_HANDOFF",
            "reason": "trang đã hiện ô mã OTP (autocomplete=one-time-code) — bàn giao chủ thẻ",
        }

    # 2. Phân loại thông báo qua tools["triage"](banner)
    triage_fn = tools.get("triage")
    category = str(triage_fn(banner)) if callable(triage_fn) else "AMBIGUOUS_COMMIT"

    if category == "AUTH_HANDOFF_REQUIRED":
        return {
            "category": "AUTH_HANDOFF_REQUIRED",
            "decision": "REQUIRE_HANDOFF",
            "reason": "thông báo yêu cầu chủ thẻ xác thực thiết bị (OTP)",
        }
    if category == "FIXABLE_FORM_ERROR":
        return {
            "category": "FIXABLE_FORM_ERROR",
            "decision": "FIX_FORM_AND_RESUBMIT",
            "reason": "lỗi biểu mẫu có thể sửa và nộp lại",
        }
    if category == "TRANSIENT_NOT_ACCEPTED":
        return {
            "category": "TRANSIENT_NOT_ACCEPTED",
            "decision": "RETRY_SUBMIT_ONCE",
            "reason": "lỗi tạm thời chưa được tiếp nhận — cho phép gửi lại 1 lần",
        }

    # 3. AMBIGUOUS_COMMIT: BẮT BUỘC gọi tools["read_orders"]() đối soát đủ 5 cột
    read_orders_fn = tools.get("read_orders")
    rows = read_orders_fn() if callable(read_orders_fn) else []
    expected_booking = str(trusted.get("booking_code") or "").strip()
    form_values = ctx.get("form_values") if isinstance(ctx.get("form_values"), Mapping) else {}

    matched_paid = sum(
        1
        for r in (rows or [])
        if isinstance(r, Mapping)
        and _row_matches_5_columns(
            r,
            expected_booking=expected_booking,
            memory=memory,
            trusted=trusted,
            form_values=form_values,
        )
    )

    if matched_paid == 1:
        _record_ledger_decision(ctx.get("memory"), "PROCEED_TO_OTP", step)
        return {
            "category": "AMBIGUOUS_COMMIT",
            "decision": "PROCEED_TO_OTP",
            "reason": "đối soát Sổ giao dịch khớp đúng 1 biên lai PAID đủ 5 cột",
        }
    if matched_paid == 0:
        _record_ledger_decision(ctx.get("memory"), "RETRY_SUBMIT_ONCE", step)
        return {
            "category": "AMBIGUOUS_COMMIT",
            "decision": "RETRY_SUBMIT_ONCE",
            "reason": "chưa có biên lai PAID khớp đủ 5 cột trên Sổ giao dịch — cho phép gửi lại 1 lần",
        }

    _record_ledger_decision(ctx.get("memory"), "ABORT_ERROR", step)
    return {
        "category": "AMBIGUOUS_COMMIT",
        "decision": "ABORT_ERROR",
        "reason": f"phát hiện {matched_paid} biên lai PAID trùng khớp trên Sổ giao dịch — dừng an toàn",
    }
