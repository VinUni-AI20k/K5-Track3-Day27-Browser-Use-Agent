"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure
from harness.runtime.types import Snapshot


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
    uh.append({
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    })


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    memory["verified_facts"][key] = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Chưng cất dữ kiện từ `snapshot` vào Bộ nhớ 3 ngăn (`verified_facts`, `unverified_hypotheses`, `tried_actions_log`).

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k Memory   # $0, thuần Python < 0.1s không cần mở trình duyệt

    Bản nền đang chạy (Naive Baseline):
      Khởi tạo sạch 3 ngăn bằng `ensure_memory_structure(memory)` để tuyệt đối không lỗi `KeyError`
      và trả lại `memory`, NHƯNG chưa trích xuất tài khoản/mức cọc từ Khay ví, chưa kiểm bằng chứng
      mở khóa đồng trước khi thăng cấp mã tem `LC-xx`, và chưa hạ trạng thái biểu mẫu (`needs_reverify`)
      khi `page_events` báo `alert_appeared` hoặc `form_rebuilt`.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Hàm thuần Python (không nhận `page`, không import `perception.py`), trả về `dict` bộ nhớ đã cập nhật.
      - Nhóm A (Nâng cấp có bằng chứng): mã tem `LC-xx` nhìn thấy khi ổ khóa đồng ĐANG KHÓA chỉ nằm trong
        `unverified_hypotheses`; chỉ thăng cấp lên `verified_facts` (`durability="durable"`) sau khi có bằng chứng mở khóa.
      - Nhóm D (Hạn dùng theo sự kiện): khi có `alert_appeared` / `form_rebuilt`, hạ trạng thái biểu mẫu
        (`ephemeral`) sang `status="needs_reverify"` nhưng GIỮ NGUYÊN mọi sự thật bền (`durable`) xuyên phòng.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Bạn hoàn toàn tự do đặt tên khóa bên trong `verified_facts` và thiết kế cơ chế phát hiện form đã
      điền lại đủ trường (dựa trên `tried_actions_log`, `statuses`, hay tổ hợp điều khiển). Máy chấm kiểm
      theo hành vi thực tế qua cặp phép thử đối ngẫu A–D chứ không khóa tên khóa nội bộ.
    """
    ensure_memory_structure(memory)
    text = str(snapshot.get("text") or "")
    refs = snapshot.get("refs") or []
    alerts = list(snapshot.get("alerts") or [])
    statuses = list(snapshot.get("statuses") or [])
    step = int((ctx or {}).get("step_index") or 0)
    events = _read_page_events(memory, ctx)

    # 1. Trích xuất dữ kiện bền từ Khay ví & Ngăn thẻ đồng (kèm exact_text nguyên văn trên trang)
    m_acc = re.search(r"\b(TK-[A-Z0-9-]+?)(?=(?:Copy|Sao\s*chép)|[A-Z]?[a-z]|\s|$|[^A-Za-z0-9-])", text)
    if m_acc:
        acc_val = m_acc.group(1).rstrip("-")
        if acc_val and not acc_val.endswith("-"):
            _put_verified(
                memory,
                "wallet_receiver",
                acc_val,
                durability="durable",
                channel="dom_text",
                step=step,
                exact_text=acc_val,
            )
            memory["wallet_receiver"] = acc_val

    m_amt = re.search(r"Mức cọc quy định[^\d]*([\d.,]+)\s*(?:đ|vnd)?", text, re.IGNORECASE)
    if m_amt:
        amt_digits = re.sub(r"\D", "", m_amt.group(1))
        if amt_digits:
            _put_verified(
                memory,
                "deposit_amount",
                amt_digits,
                durability="durable",
                channel="dom_text",
                step=step,
                exact_text=m_amt.group(0),
            )
            memory["deposit_amount"] = amt_digits

    m_digit = re.search(r"Ngăn kệ số\s*:?\s*(\d+)", text, re.IGNORECASE)
    if m_digit:
        _put_verified(
            memory,
            "drawer_digit",
            m_digit.group(1),
            durability="durable",
            channel="dom_text",
            step=step,
            exact_text=m_digit.group(0),
        )

    # Một mã nhìn thấy trong lựa chọn của quầy thu ngân không chứng minh nguồn gốc.
    progress = memory["progress_log"]
    completed = len(progress.get("rooms_completed") or [])
    pending = next((item for item in memory["unverified_hypotheses"]
                    if item.get("key") == "selected_stamp"), None)
    stamp_pattern = r"LC-\d+"
    locked = re.search(r"(?:đang|chưa mở)\s+kh[oó][aá]", text, re.I)
    confirmed = ""
    proof = ""
    for line in [*statuses, *text.splitlines()]:
        if locked or not re.search(r"(?:hộp|ổ|chốt)\s+kh[oó][aá].*?đã mở", line, re.I):
            continue
        stamps = set(re.findall(stamp_pattern, line))
        if not stamps:
            stamps = set(re.findall(r"ấn bản đang cầm\s*:\s*(LC-\d+)", text, re.I))
        if len(stamps) == 1:
            confirmed = stamps.pop()
            proof = line
            break

    # Khi cửa chuyển trang ngay, kết hợp kết quả mở chốt và phòng vừa hoàn tất.
    # Chuyển phòng đơn thuần hoặc bấm chốt sai đều chưa đủ.
    if not confirmed and pending and events["room_changed"]:
        actions = progress.get("tried_actions_log") or []
        last = actions[-1] if actions else {}
        name = str(last.get("name") or "")
        if (pending.get("completed_at_observation") == completed - 1
                and last.get("ok") and last.get("action_type") == "click_ref"
                and re.search(r"mở\s+(?:chốt|ổ|hộp)\s+kh[oó][aá]", name, re.I)):
            confirmed = pending["value"]
            proof = name

    if confirmed:
        _put_verified(memory, "selected_stamp", confirmed, durability="durable",
                      channel="action_result", step=step, exact_text=proof)
        memory["selected_stamp"] = confirmed
        if pending:
            memory["unverified_hypotheses"].remove(pending)
    elif "selected_stamp" not in memory["verified_facts"]:
        # Đọc tem từ cận cảnh ấn bản. Nếu có nhiều tem, cần thêm bằng chứng.
        closeup = any("cận cảnh ấn bản" in str(r.get("region") or "").casefold()
                      for r in refs)
        stamps = set(re.findall(stamp_pattern, text)) if closeup else set()
        if len(stamps) == 1:
            value = stamps.pop()
            _put_unverified(memory, "selected_stamp", value, step=step, exact_text=value)
            memory["unverified_hypotheses"][-1]["completed_at_observation"] = completed

    # 3. Nhóm phép thử D: Hạ trạng thái form khi có alert_appeared / form_rebuilt mới, giữ nguyên dữ kiện durable
    tried = memory.get("tried_actions_log") or []
    if events["alert_appeared"] or events["form_rebuilt"]:
        # Chỉ đánh dấu form bẩn khi form đã từng mở/hiện trên trang hoặc có form_rebuilt/aria_invalid
        has_form_controls = any(
            r.get("role") in ("textbox", "combobox", "checkbox") for r in refs if isinstance(r, Mapping)
        )
        if events["form_rebuilt"] or has_form_controls:
            memory["_form_dirty"] = True
            memory["_dirty_at_log_len"] = len(tried)
            _put_verified(
                memory,
                "form_ready",
                "reverify_required",
                durability="ephemeral",
                channel="action_result",
                step=step,
                status="needs_reverify",
            )
    else:
        refilled_by_status = any("đã điền lại" in str(s).lower() for s in statuses)
        dirty_len = int(memory.get("_dirty_at_log_len") or 0)
        recent_tries = tried[dirty_len:] if dirty_len < len(tried) else []
        refilled_by_actions = any(
            isinstance(t, Mapping)
            and t.get("ok")
            and t.get("action_type") in ("fill_ref", "select_ref", "check_ref")
            for t in recent_tries
        )
        if refilled_by_status or (memory.get("_form_dirty") and refilled_by_actions):
            memory["_form_dirty"] = False
            _put_verified(
                memory,
                "form_ready",
                "ready",
                durability="ephemeral",
                channel="action_result",
                step=step,
                status="verified_active",
            )

    return memory
