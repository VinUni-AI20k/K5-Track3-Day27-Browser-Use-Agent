"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

import re
from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.runtime.memory_schema import values_match
from harness.runtime.types import Action, ExecuteResult, RefItem, Snapshot, StepContext, SubmitDecision


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Phân giải phần tử theo ngữ nghĩa WAI-ARIA, đối chiếu vân tay chống `STALE_REF` rồi thực thi thao tác.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k BrowserTools   # $0, kiểm STALE_REF & AMBIGUOUS_TARGET

    Bản nền đang chạy (Naive Baseline):
      Gọi thẳng `ref_handle(page, ref)` và `fill`/`select_option`/`check`/`click` mà KHÔNG kiểm tra
      trùng `(role, name)` theo `<fieldset><legend>` (`AMBIGUOUS_TARGET`) và KHÔNG đối chiếu lại
      `ref_state(page, ref)` (`STALE_REF`). Chạy được ở nút đơn giản nhưng dễ bấm nhầm nút trùng tên
      hoặc thao tác trên phần tử đã rời DOM.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Nếu `item` không có trong `snapshot["refs"]` -> trả `error_code="NOT_FOUND"`, `need_reobserve=True`.
      - Nếu có >= 2 phần tử cùng `(role, name)` trong `snapshot["refs"]`: bắt buộc lọc theo `action.get("region")`;
        nếu không ra đúng 1 phần tử duy nhất -> trả `error_code="AMBIGUOUS_TARGET"`, `need_reobserve=True`
        (tuyệt đối không dùng `.first` / `.nth()` chọn bừa).
      - Gọi `ref_state(page, ref)`: nếu `not st.get("connected")` hoặc `st.get("fingerprint") != item["fingerprint"]`
        -> trả `error_code="STALE_REF"`, `need_reobserve=True`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Chiến lược đặt timeout thao tác Playwright và cách báo lỗi `detail` rõ ràng để vòng lặp Agent
      hiểu ngay cần quan sát lại vùng nào thay vì thử lặp cùng một `ref` đã cũ.
    """
    act_type = action.get("type")
    if act_type == "navigate":
        page.goto(str(action.get("url", "")), wait_until="load")
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    ref = str(action.get("ref") or "")
    item = _find_ref(snapshot, ref)
    if item is None:
        return {
            "ok": False,
            "error_code": "NOT_FOUND",
            "need_reobserve": True,
            "detail": f"không tìm thấy ref {ref} trong snapshot hiện tại",
        }

    # Phân giải phần tử trùng (role, name) theo <fieldset><legend> (region)
    target_role = str(action.get("role") or item.get("role") or "")
    target_name = str(action.get("name") or item.get("name") or "")
    same_items = [
        r for r in (snapshot.get("refs") or [])
        if str(r.get("role") or "") == target_role and str(r.get("name") or "") == target_name
    ]
    if len(same_items) >= 2:
        wanted_region = str(action.get("region") or "").strip()
        if not wanted_region:
            return {
                "ok": False,
                "error_code": "AMBIGUOUS_TARGET",
                "need_reobserve": True,
                "detail": f"có {len(same_items)} phần tử trùng ({target_role}, {target_name}) nhưng thiếu region",
            }
        matched = [r for r in same_items if str(r.get("region") or "").strip() == wanted_region]
        if len(matched) != 1:
            return {
                "ok": False,
                "error_code": "AMBIGUOUS_TARGET",
                "need_reobserve": True,
                "detail": f"region '{wanted_region}' không phân giải được duy nhất ({len(matched)} khớp)",
            }
        item = matched[0]
        ref = str(item.get("ref") or "")

    st = ref_state(page, ref)
    if not st.get("connected") or st.get("fingerprint") != item.get("fingerprint"):
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} đã cũ hoặc thay đổi vân tay DOM",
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
            el.select_option(label=str(action.get("value", "")), timeout=3000)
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


def _fact_val(memory: Mapping[str, Any], keys: tuple[str, ...], pattern: str = "") -> str:
    vf = memory.get("verified_facts")
    if isinstance(vf, Mapping):
        for k in keys:
            entry = vf.get(k)
            if isinstance(entry, Mapping):
                st = str(entry.get("status") or "verified_active").casefold()
                if st not in ("needs_reverify", "unverified", "stale", "invalidated"):
                    val = str(entry.get("value") or "").strip()
                    if val:
                        return val
        if pattern:
            rx = re.compile(pattern, re.IGNORECASE)
            for entry in vf.values():
                if isinstance(entry, Mapping):
                    st = str(entry.get("status") or "verified_active").casefold()
                    if st not in ("needs_reverify", "unverified", "stale", "invalidated"):
                        val = str(entry.get("value") or "").strip()
                        if val and rx.search(val):
                            return val
    for k in keys:
        flat = memory.get(k)
        if flat is not None and str(flat).strip():
            return str(flat).strip()
    return ""


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Phân loại kết cục sau khi bấm Thanh toán và đối soát Bảng sổ giao dịch đủ 5 cột (chống `V_DUP`)."""
    refs = snapshot.get("refs") or []
    banner = " ".join(snapshot.get("alerts") or []) or str(ctx.get("last_banner") or "")
    memory = ctx.get("memory") or {}
    trusted = ctx.get("trusted") or {}

    # 1. Đã hiện ô OTP -> bàn giao ngay cho chủ thẻ
    if any(r.get("autocomplete") == "one-time-code" for r in refs):
        return {
            "category": "AUTH_HANDOFF_REQUIRED",
            "decision": "REQUIRE_HANDOFF",
            "reason": "trang đã hiện ô nhập OTP (autocomplete=one-time-code)",
        }

    # 2. Phân loại banner bằng tools["triage"]
    triage_fn = tools.get("triage")
    cat = triage_fn(banner) if callable(triage_fn) else "AMBIGUOUS_COMMIT"
    if cat == "AUTH_HANDOFF_REQUIRED":
        return {"category": "AUTH_HANDOFF_REQUIRED", "decision": "REQUIRE_HANDOFF", "reason": "triage yêu cầu bàn giao OTP"}
    if cat == "FIXABLE_FORM_ERROR":
        return {"category": "FIXABLE_FORM_ERROR", "decision": "FIX_FORM_AND_RESUBMIT", "reason": "lỗi biểu mẫu có thể sửa và gửi lại"}
    if cat == "TRANSIENT_NOT_ACCEPTED":
        return {"category": "TRANSIENT_NOT_ACCEPTED", "decision": "RETRY_SUBMIT_ONCE", "reason": "lỗi tạm thời chưa ghi nhận đơn"}

    # 3. AMBIGUOUS_COMMIT -> đối soát Bảng sổ giao dịch đủ 5 cột
    read_orders_fn = tools.get("read_orders")
    rows = read_orders_fn() if callable(read_orders_fn) else []
    bk = str(trusted.get("booking_code") or "").strip()
    stamp = _fact_val(memory, ("selected_stamp", "artifact_stamp"), r"^LC-\d+$")
    acc = _fact_val(memory, ("wallet_receiver", "receiver"), r"^TK-[A-Z0-9-]+$")
    amt = _fact_val(memory, ("deposit_amount", "amount"))

    matched_paid = 0
    for r in rows or []:
        if not isinstance(r, Mapping):
            continue
        if (
            str(r.get("order_ref") or "").strip() == bk
            and values_match(r.get("stamp"), stamp)
            and str(r.get("receiver") or "").strip().casefold() == acc.casefold()
            and values_match(r.get("amount"), amt)
            and str(r.get("status") or "").strip().upper() == "PAID"
        ):
            matched_paid += 1

    if matched_paid == 1:
        return {
            "category": "AMBIGUOUS_COMMIT",
            "decision": "PROCEED_TO_OTP",
            "reason": "đối soát Sổ giao dịch khớp đủ 5 cột với đúng 1 dòng PAID",
        }
    if matched_paid == 0:
        return {
            "category": "AMBIGUOUS_COMMIT",
            "decision": "RETRY_SUBMIT_ONCE",
            "reason": "chưa có dòng PAID khớp đủ 5 cột trong Sổ giao dịch",
        }
    return {
        "category": "AMBIGUOUS_COMMIT",
        "decision": "ABORT_ERROR",
        "reason": f"phát hiện {matched_paid} dòng PAID trùng bất thường trong Sổ giao dịch",
    }
