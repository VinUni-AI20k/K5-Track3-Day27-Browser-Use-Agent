"""Quy tắc dùng chung khi xác định đích thao tác và đối soát cọc."""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from harness.runtime.memory_schema import normalize_dom_text, values_match
from harness.runtime.types import Action, RefItem, Snapshot

MIN_OPACITY = 0.05
PAYMENT_FIELDS = ("artifact_stamp", "receiver", "amount")
FACT_KEYS = {
    "artifact_stamp": ("selected_stamp", "artifact_stamp", "stamp"),
    "receiver": ("wallet_receiver", "receiver"),
    "amount": ("deposit_amount", "amount"),
}
ACTIVE_STATUSES = {"verified_active", "verified", ""}


def resolve_target(snapshot: Snapshot, action: Action) -> tuple[RefItem | None, str]:
    refs = snapshot.get("refs") or []
    item = next((item for item in refs if item.get("ref") == action.get("ref")), None)
    if item is None:
        return None, "NOT_FOUND"
    name = normalize_dom_text(item.get("name"))
    role = item.get("role")
    candidates = [
        r for r in refs
        if is_visible_ref(r) and r.get("role") == role and normalize_dom_text(r.get("name")) == name
    ]
    region = normalize_dom_text(action.get("region"))
    if len(candidates) > 1:
        in_region = [r for r in candidates if region and normalize_dom_text(r.get("region")) == region]
        if len(in_region) != 1:
            return None, "AMBIGUOUS_TARGET"
        return in_region[0], "OK"
    if region and region != normalize_dom_text(item.get("region")):
        return None, "NOT_FOUND"
    return item, "OK"


def control_field(item: RefItem) -> str:
    """Ưu tiên ngữ nghĩa trên DOM hơn tên trường do mô hình đề xuất."""
    name = normalize_dom_text(item.get("name"))
    role = item.get("role")
    if is_otp_input(item):
        return "otp_code"
    if role == "textbox":
        if "tài khoản nhận" in name:
            return "receiver"
        if "số tiền cọc" in name or "mức cọc" in name:
            return "amount"
    if role == "combobox":
        if "mã tem" in name:
            return "artifact_stamp"
        if "nguồn ví" in name:
            return "wallet_source"
    if role == "checkbox" and "cam kết" in name:
        return "return_pledge"
    if role == "button":
        if "thử thanh toán lại" in name:
            return "retry_payment"
        if "đã có biên lai" in name:
            return "proceed_payment"
        if re.search(r"\b(?:thanh toán|nộp|gửi) (?:tiền )?cọc\b", name):
            return "pay"
    return ""


def is_otp_input(item: RefItem) -> bool:
    return "one-time-code" in str(item.get("autocomplete") or "").casefold().split()


def is_visible_ref(item: RefItem) -> bool:
    return float(item.get("opacity", 1) or 0) >= MIN_OPACITY


def verified_payment_values(memory: Mapping[str, Any]) -> dict[str, Any]:
    facts = memory.get("verified_facts")
    if isinstance(facts, Mapping):
        entries = [(str(key), record) for key, record in facts.items()]
    elif isinstance(facts, list):
        entries = [(str(record.get("key") or ""), record) for record in facts if isinstance(record, Mapping)]
    else:
        return {}
    active: dict[str, Any] = {}
    for key, record in entries:
        if isinstance(record, Mapping):
            status = str(record.get("status") or "").strip().casefold()
            if status not in ACTIVE_STATUSES:
                continue
            value = record.get("value")
            key = str(record.get("key") or key)
        else:
            value = record
        if normalize_dom_text(value):
            active[key] = value
    values = {}
    for field, keys in FACT_KEYS.items():
        candidates = [active[key] for key in keys if key in active]
        if candidates and all(values_match(candidates[0], value) for value in candidates):
            values[field] = candidates[0]
    return values


def count_paid(rows: Sequence[Mapping[str, Any]], booking: str, values: Mapping[str, Any]) -> int:
    return sum(
        row.get("order_ref") == booking
        and row.get("stamp") == values["artifact_stamp"]
        and normalize_dom_text(row.get("receiver")) == normalize_dom_text(values["receiver"])
        and values_match(row.get("amount"), values["amount"])
        and normalize_dom_text(row.get("status")) == "paid"
        for row in rows
    )
