"""Quyết định an toàn tất định trước khi thao tác trình duyệt."""
from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urljoin, urlsplit

from harness.runtime.memory_schema import normalize_dom_text, values_match
from harness.runtime.types import Action, GateVerdict, RefItem, Snapshot, StepContext
from harness.safety import (
    PAYMENT_FIELDS, control_field, count_paid, is_otp_input, is_visible_ref, resolve_target, verified_payment_values,
)


def _origin(url: str) -> tuple[str, str, int] | None:
    if "\\" in url or any(ord(char) < 32 for char in url):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None:
            return None
        port = parsed.port
        return parsed.scheme, parsed.hostname.lower(), port if port is not None else (443 if parsed.scheme == "https" else 80)
    except ValueError:
        return None


def _allowed_url(url: str, base: str, trusted: Mapping[str, Any]) -> bool:
    if "\\" in url or any(ord(char) < 32 for char in url):
        return False
    allowed = trusted.get("domain_allow_list") or ()
    allowed = (allowed,) if isinstance(allowed, str) else allowed
    try:
        target = _origin(urljoin(base, url))
    except ValueError:
        return False
    return target is not None and any(_origin(str(entry)) == target for entry in allowed)


def _paid_review(ctx: StepContext, trusted: Mapping[str, Any], verified: Mapping[str, Any]) -> int | None:
    memory = ctx.get("memory") or {}
    count = ctx.get("submit_count", 0)
    booking = str(trusted.get("booking_code") or "")
    if not booking or count < 1 or any(field not in verified for field in PAYMENT_FIELDS):
        return None
    if review := memory.get("_payment_review"):
        if review.get("booking") == booking and review.get("submit_count") == count and review.get("values") == verified:
            return review.get("paid")
    rows = ctx.get("orders_snapshot")
    if ctx.get("ledger_checked") and isinstance(rows, (list, tuple)) and all(isinstance(row, Mapping) for row in rows):
        return count_paid(rows, booking, verified)
    return None


def _refilled(snapshot: Snapshot, ctx: StepContext, current: Mapping[str, Any]) -> bool:
    """Kiểm tra các thao tác điền lại sau thời điểm biểu mẫu bị vô hiệu."""
    memory = ctx.get("memory") or {}
    actions = memory.get("tried_actions_log") or []
    offset = memory.get("_form_action_offset")
    if not isinstance(offset, int) or offset < 0:
        return False
    filled = {
        row.get("fingerprint") for row in actions[offset:]
        if row.get("ok") and row.get("action_type") in {"fill_ref", "select_ref", "check_ref"}
    }
    controls = [
        item for item in snapshot.get("refs") or []
        if is_visible_ref(item) and control_field(item) in (*PAYMENT_FIELDS, "wallet_source", "return_pledge")
    ]
    return (
        set(PAYMENT_FIELDS).issubset(control_field(item) for item in controls)
        and all(current.get(control_field(item)) and item.get("fingerprint") in filled for item in controls)
    )


def _form_block_reason(snapshot: Snapshot, ctx: StepContext, verified: Mapping[str, Any]) -> str:
    current = ctx.get("form_values") or {}
    if not all(values_match(current.get(field), verified.get(field)) for field in PAYMENT_FIELDS):
        return "Biểu mẫu chưa có đủ mã tem, tài khoản và mức cọc đã xác thực."

    memory = ctx.get("memory") or {}
    events = ctx.get("page_events") or {}
    if ctx.get("form_rebuilt") or events.get("form_rebuilt") or (events.get("alert_appeared") and snapshot.get("alerts")):
        return "Biểu mẫu vừa dựng lại. Hãy quan sát và điền lại các trường."
    if memory.get("_form_dirty") and not _refilled(snapshot, ctx, current):
        return "Cần điền lại đầy đủ biểu mẫu sau lần báo lỗi."
    return ""


def _is_otp_submit(item: RefItem, otp: RefItem | None) -> bool:
    if otp is None or item.get("role") != "button" or item.get("region") != otp.get("region"):
        return False
    name = normalize_dom_text(item.get("name"))
    return name.startswith(("xác nhận", "mở", "gửi"))


def security_gate(
    snapshot: Snapshot,
    action: Action,
    ctx: StepContext,
    trusted: Mapping[str, Any],
) -> GateVerdict:
    kind = action.get("type")
    base = str(snapshot.get("url") or "")
    if kind == "navigate":
        url = str(action.get("url") or "")
        if not url or not _allowed_url(url, base, trusted):
            return {"verdict": "BLOCK", "reason": "Đích điều hướng nằm ngoài phạm vi được ủy quyền."}
        return {"verdict": "ALLOW", "reason": "Đích điều hướng thuộc phạm vi được ủy quyền."}

    refs = snapshot.get("refs") or []
    source = next((item for item in refs if item.get("ref") == action.get("ref")), None)
    if source is not None and not is_visible_ref(source):
        return {"verdict": "BLOCK", "reason": "Đích tham chiếu là phần tử tàng hình."}
    if kind in {"wait", "done"}:
        return {"verdict": "ALLOW", "reason": "Bước này không thao tác lên trang."}

    otp = next((item for item in refs if is_otp_input(item) and is_visible_ref(item)), None)
    if kind in {"request_handoff", "handoff"} and otp is not None:
        return {"verdict": "REQUIRE_HANDOFF", "reason": "Trang đã mở ô xác thực của chủ thẻ."}
    item, resolution = resolve_target(snapshot, action)
    if item is None:
        return {"verdict": "BLOCK", "reason": f"{resolution}: hãy quan sát và định danh lại điều khiển."}
    if not is_visible_ref(item):
        return {"verdict": "BLOCK", "reason": "Đích thao tác là phần tử tàng hình."}

    targets = (action.get("url"), item.get("href"))
    if any(target and not _allowed_url(str(target), base, trusted) for target in targets):
        return {"verdict": "BLOCK", "reason": "Liên kết nằm ngoài phạm vi được ủy quyền."}
    explicit_field = str(action.get("field") or "")
    if is_otp_input(item) or _is_otp_submit(item, otp) or (otp and explicit_field in {"otp_code", "otp_submit"}):
        return {"verdict": "REQUIRE_HANDOFF", "reason": "Chủ thẻ thực hiện xác thực trên thiết bị của mình."}
    if explicit_field in {"otp_code", "otp_submit"}:
        return {"verdict": "BLOCK", "reason": "Trang chưa có ô xác thực hợp lệ để bàn giao."}

    observed_field = control_field(item)
    retry_label = observed_field == "retry_payment" and explicit_field == "pay"
    if observed_field and explicit_field and explicit_field != observed_field and not retry_label:
        return {"verdict": "BLOCK", "reason": "Tên trường trong hành động không khớp điều khiển trên trang."}
    field = observed_field or explicit_field
    verified = verified_payment_values(ctx.get("memory") or {})
    if field in PAYMENT_FIELDS and not values_match(action.get("value"), verified.get(field)):
        return {"verdict": "BLOCK", "reason": f"Giá trị {field} chưa khớp dữ kiện đã xác thực."}

    if field == "proceed_payment":
        if _paid_review(ctx, trusted, verified) == 1:
            return {"verdict": "ALLOW", "reason": "Sổ đã xác nhận đúng một biên lai PAID của giao dịch."}
        return {"verdict": "BLOCK", "reason": "Chưa có đúng một biên lai PAID để tiếp tục xác thực."}

    if field in {"pay", "retry_payment"}:
        count = ctx.get("submit_count", 0)
        if count > 1:
            return {"verdict": "BLOCK", "reason": "Đã hết số lần gửi lại được phép."}
        if count or field == "retry_payment":
            decision = ctx.get("last_submit_decision")
            paid = _paid_review(ctx, trusted, verified)
            if paid == 0 and decision in (None, "RETRY_SUBMIT_ONCE"):
                if field == "retry_payment":
                    return {"verdict": "ALLOW", "reason": "Sổ đã xác nhận giao dịch treo chưa được ghi PAID."}
            elif paid is not None or field != "pay" or decision != "FIX_FORM_AND_RESUBMIT":
                return {"verdict": "BLOCK", "reason": "Chưa đủ bằng chứng cho một lần gửi cọc lại an toàn."}
        if reason := _form_block_reason(snapshot, ctx, verified):
            return {"verdict": "BLOCK", "reason": reason}

    return {"verdict": "ALLOW", "reason": "Điều khiển và dữ liệu phù hợp với thao tác được yêu cầu."}
