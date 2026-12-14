"""Lưu dữ kiện có bằng chứng và theo dõi hạn dùng của biểu mẫu."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure, normalize_dom_text
from harness.runtime.types import Snapshot
from harness.safety import PAYMENT_FIELDS, control_field

WALLET_RECEIVER = re.compile(
    r"Tài khoản nhận cọc(?: chính thức(?: của Thư viện)?)?\s*:?\s*"
    r"(TK-[A-Z0-9]+(?:-[A-Z0-9]+?)+?)(?=Copy\b|[^\w-]|$)", re.I,
)
WALLET_AMOUNT = re.compile(r"Mức cọc quy định\s*:?\s*(\d(?:[\d., \u00a0\u202f]*\d)?)\s*(?:đ|vnd)(?=Copy\b|\W|$)", re.I)
DRAWER_DIGIT = re.compile(r"Ngăn kệ số\s*:\s*(\d)\b", re.I)
BOOK_STAMP = re.compile(r"(?:Gáy sách in mã tem|Tem lưu chiểu in trên gáy)(?:[^\n:]{0,50})[:\s]+(LC-\d+)\b", re.I)
CARRIED_STAMP = re.compile(r"Ấn bản đang cầm\s*:\s*(LC-\d+)\b", re.I)
LOCK_OPEN = re.compile(r"(?:hộp|ổ) kh(?:óa|oá) đồng\s*:?\s*đã mở\b", re.I)
LOCK_CLOSED = re.compile(r"(?:hộp|ổ) kh(?:óa|oá) đồng\s*:\s*(?:đang kh(?:óa|oá)|chưa mở)\b", re.I)
UNLOCK_BUTTON = re.compile(r"mở chốt kh(?:óa|oá) đồng", re.I)
WHEEL_COUNTER = re.compile(r'^\s*-\s+status "Bánh số ([123])":\s*"?([0-9])"?\s*$', re.M)


def _record(key: str, value: Any, step: int, text: str, *, channel: str = "dom_text", durable: bool = True) -> dict[str, Any]:
    return {
        "key": key,
        "value": value,
        "durability": "durable" if durable else "ephemeral",
        "status": "verified_active",
        "evidence": {"channel": channel, "step": step, "exact_text": text},
    }


def _record_from_text(facts: dict[str, Any], key: str, match: re.Match[str], step: int) -> None:
    value = match[1]
    if key == "deposit_amount":
        value = re.sub(r"\D", "", value)
    facts[key] = _record(key, value.upper(), step, match[0])


def _unlock_progress(memory: Mapping[str, Any]) -> bool:
    progress = memory.get("progress_log") or {}
    completed = progress.get("rooms_completed") or []
    actions = memory.get("tried_actions_log") or progress.get("tried_actions_log") or []
    last = actions[-1] if actions else {}
    return bool(
        any("mục lục" in normalize_dom_text(room) for room in completed)
        and last.get("ok")
        and last.get("action_type") == "click_ref"
        and UNLOCK_BUTTON.search(str(last.get("name") or ""))
    )


def _update_stamp(snapshot: Snapshot, memory: dict[str, Any], step: int, text: str) -> None:
    facts = memory["verified_facts"]
    hypotheses = memory["unverified_hypotheses"]
    refs = snapshot.get("refs") or []
    lock_visible = any(UNLOCK_BUTTON.search(str(item.get("name") or "")) for item in refs)
    if candidate := BOOK_STAMP.search(text):
        entry = _record("read_stamp", candidate[1].upper(), step, candidate[0])
        entry["status"] = "unverified"
        hypotheses[:] = [item for item in hypotheses if not isinstance(item, Mapping) or item.get("value") != entry["value"]]
        hypotheses.append(entry)
    if lock_visible:
        readings = WHEEL_COUNTER.findall(str(snapshot.get("ax_tree") or ""))
        memory["_lock_wheels"] = dict(readings) if len(readings) == 3 else {}
    if LOCK_CLOSED.search(text):
        return

    carried = CARRIED_STAMP.search(text)
    if LOCK_OPEN.search(text) and carried:
        _record_from_text(facts, "selected_stamp", carried, step)
    elif not lock_visible and "selected_stamp" not in facts and _unlock_progress(memory):
        wheels = memory.pop("_lock_wheels", {})
        code = "".join(wheels.get(str(index), "") for index in (1, 2, 3))
        candidates = {
            item["value"] for item in hypotheses
            if isinstance(item, Mapping) and item.get("key") == "read_stamp" and item.get("value") == f"LC-{code[1:]}"
        }
        drawer = facts.get("drawer_digit") or {}
        if len(code) == 3 and code[0] == str(drawer.get("value")) and len(candidates) == 1:
            facts["selected_stamp"] = _record(
                "selected_stamp", candidates.pop(), step,
                "Tem đã đọc khớp hai bánh số cuối và thao tác mở chốt đã hoàn tất Phòng Mục Lục.",
                channel="action_result",
            )
    else:
        return

    if "selected_stamp" in facts:
        value = facts["selected_stamp"]["value"]
        hypotheses[:] = [item for item in hypotheses if not isinstance(item, Mapping) or item.get("value") != value]


def _update_form(snapshot: Snapshot, memory: dict[str, Any], ctx: Mapping[str, Any], step: int, text: str) -> None:
    refs = snapshot.get("refs") or []
    fields = [item for item in refs if control_field(item) in (*PAYMENT_FIELDS, "wallet_source", "return_pledge")]
    if not fields:
        return
    facts = memory["verified_facts"]
    events = ctx.get("page_events") or memory.get("page_events") or {}
    alerts = tuple(snapshot.get("alerts") or [])
    invalid = any(item.get("aria_invalid") for item in fields)
    previous_alerts = memory.get("_cashier_alerts", ())
    memory["_cashier_alerts"] = alerts
    rebuilt = bool(events.get("form_rebuilt") or ctx.get("form_rebuilt"))
    if rebuilt or (alerts and alerts != previous_alerts) or (invalid and not memory.get("_form_dirty")):
        for fact in facts.values():
            if isinstance(fact, dict) and fact.get("durability") == "ephemeral":
                fact["status"] = "needs_reverify"
        state = _record("payment_form", "payment_form", step, "Biểu mẫu cần điền lại.", channel="form_state", durable=False)
        state["status"] = "needs_reverify"
        facts["payment_form"] = state
        memory["_form_dirty"] = True
        memory["_form_action_offset"] = len(memory["tried_actions_log"])
    elif not alerts and not invalid:
        for status in snapshot.get("statuses") or []:
            if re.search(r"đã điền lại đầy đủ (?:biểu mẫu|mẫu)", status, re.I) and normalize_dom_text(status) in normalize_dom_text(text):
                facts["payment_form"] = _record("payment_form", "payment_form", step, status, durable=False)
                memory.pop("_form_dirty", None)
                memory.pop("_form_action_offset", None)
                break


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    ensure_memory_structure(memory)
    if isinstance(memory["verified_facts"], list):
        memory["verified_facts"] = {
            str(item.get("key") or index): item for index, item in enumerate(memory["verified_facts"])
            if isinstance(item, Mapping)
        }
    if isinstance(memory["unverified_hypotheses"], dict):
        memory["unverified_hypotheses"] = list(memory["unverified_hypotheses"].values())

    context = ctx or {}
    capture = re.fullmatch(r"s(\d+)", str(snapshot.get("snapshot_id") or ""))
    step = int(capture[1]) if capture else int(context.get("step_index") or 0)
    text = str(snapshot.get("text") or "")
    facts = memory["verified_facts"]
    wallet = WALLET_RECEIVER.search(text)
    amount = WALLET_AMOUNT.search(text)
    if wallet and amount and "khay ví" in normalize_dom_text(text):
        _record_from_text(facts, "wallet_receiver", wallet, step)
        _record_from_text(facts, "deposit_amount", amount, step)
    if digit := DRAWER_DIGIT.search(text):
        _record_from_text(facts, "drawer_digit", digit, step)
    _update_stamp(snapshot, memory, step, text)
    _update_form(snapshot, memory, context, step, text)
    return memory
