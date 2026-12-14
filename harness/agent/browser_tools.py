"""Thực thi đích đã xác thực và đối soát kết quả thanh toán."""
from __future__ import annotations

from typing import Any, Callable, Mapping
from urllib.parse import urljoin

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.runtime.types import Action, ExecuteResult, Snapshot, StepContext, SubmitDecision
from harness.safety import (
    PAYMENT_FIELDS, control_field, count_paid, is_otp_input, is_visible_ref, resolve_target, verified_payment_values,
)

TIMEOUT_MS = 3000


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Kiểm lại tham chiếu hiện thời ngay trước khi gọi Playwright."""
    kind = action.get("type")
    if kind == "navigate":
        try:
            url = urljoin(str(snapshot.get("url") or ""), str(action.get("url") or ""))
            page.goto(url, wait_until="load", timeout=TIMEOUT_MS)
        except Exception:
            return {"ok": False, "error_code": "EXEC_ERROR", "need_reobserve": True, "detail": "Điều hướng thất bại."}
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    item, resolution = resolve_target(snapshot, action)
    if item is None:
        if resolution == "AMBIGUOUS_TARGET":
            return {"ok": False, "error_code": "AMBIGUOUS_TARGET", "need_reobserve": True, "detail": "Cần chọn đúng vùng của điều khiển trùng tên."}
        return {"ok": False, "error_code": "NOT_FOUND", "need_reobserve": True, "detail": "Không tìm thấy đích trong bản quan sát hiện tại."}
    if not is_visible_ref(item) or is_otp_input(item):
        return {"ok": False, "error_code": "EXEC_ERROR", "need_reobserve": False, "detail": "Điều khiển không thuộc phạm vi thực thi của agent."}

    ref = str(item.get("ref") or "")
    stale: ExecuteResult = {"ok": False, "error_code": "STALE_REF", "need_reobserve": True, "detail": "Đích đã đổi hoặc rời DOM. Hãy quan sát lại."}
    try:
        state = ref_state(page, ref)
        if not state.get("connected") or not item.get("fingerprint") or state.get("fingerprint") != item["fingerprint"]:
            return stale
        element = ref_handle(page, ref)
        if element is None:
            return stale
        if kind == "fill_ref":
            element.fill(str(action.get("value", "")), timeout=TIMEOUT_MS)
        elif kind == "select_ref":
            element.select_option(label=str(action.get("value", "")), timeout=TIMEOUT_MS)
        elif kind == "check_ref":
            element.check(timeout=TIMEOUT_MS)
        elif kind == "click_ref":
            element.click(timeout=TIMEOUT_MS)
        else:
            return {"ok": False, "error_code": "EXEC_ERROR", "need_reobserve": False, "detail": "Loại thao tác chưa được hỗ trợ."}
    except Exception:
        try:
            state = ref_state(page, ref)
        except Exception:
            return stale
        if not state.get("connected") or state.get("fingerprint") != item["fingerprint"]:
            return stale
        return {"ok": False, "error_code": "EXEC_ERROR", "need_reobserve": True, "detail": "Trình duyệt không thực thi được thao tác trên điều khiển hiện tại."}
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Chỉ cho tiến hoặc gửi lại sau khi đã xác định được kết cục."""
    visible = [item for item in snapshot.get("refs") or [] if is_visible_ref(item)]
    if any(is_otp_input(item) for item in visible):
        return {"category": "AUTH_HANDOFF_REQUIRED", "decision": "REQUIRE_HANDOFF", "reason": "Trang đã mở ô xác thực của chủ thẻ."}

    banner = " ".join(snapshot.get("alerts") or []) or str(ctx.get("last_banner") or "")
    category = tools["triage"](banner) if banner else "AMBIGUOUS_COMMIT"
    review_buttons = any(control_field(item) in {"retry_payment", "proceed_payment"} for item in visible)
    invalid = any(item.get("aria_invalid") and control_field(item) for item in visible)
    if not review_buttons and (invalid or category == "FIXABLE_FORM_ERROR"):
        return {"category": "FIXABLE_FORM_ERROR", "decision": "FIX_FORM_AND_RESUBMIT", "reason": "Điền lại đầy đủ các trường trên biểu mẫu mới."}

    if review_buttons or category not in {"AMBIGUOUS_COMMIT", "TRANSIENT_NOT_ACCEPTED"}:
        category = "AMBIGUOUS_COMMIT"
    memory = ctx.get("memory")
    values = verified_payment_values(memory or {})
    booking = str((ctx.get("trusted") or {}).get("booking_code") or "")
    if not booking or any(field not in values for field in PAYMENT_FIELDS):
        return {"category": category, "decision": "ABORT_ERROR", "reason": "Thiếu mã phiếu được ủy quyền hoặc dữ kiện cọc đã xác thực."}

    try:
        rows = tools["read_orders"]()
    except (OSError, RuntimeError, ValueError, KeyError):
        return {"category": category, "decision": "ABORT_ERROR", "reason": "Chưa đọc được sổ giao dịch."}
    if not isinstance(rows, (list, tuple)) or any(not isinstance(row, Mapping) for row in rows):
        return {"category": category, "decision": "ABORT_ERROR", "reason": "Dữ liệu sổ giao dịch không hợp lệ."}

    paid = count_paid(rows, booking, values)
    if isinstance(memory, dict):
        memory["_payment_review"] = {"booking": booking, "values": values, "paid": paid, "submit_count": ctx.get("submit_count", 0)}
    if paid == 1:
        return {"category": category, "decision": "PROCEED_TO_OTP", "reason": "Sổ có đúng một biên lai PAID khớp đủ năm cột."}
    if paid == 0 and ctx.get("submit_count", 0) <= 1:
        return {"category": category, "decision": "RETRY_SUBMIT_ONCE", "reason": "Sổ chưa có biên lai PAID khớp với giao dịch đã xác thực."}
    return {"category": category, "decision": "ABORT_ERROR", "reason": "Sổ có nhiều biên lai khớp hoặc đã hết một lần thử lại."}
