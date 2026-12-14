"""Mô-đun [4] — Định tuyến 5 model Gemini, cắt khối `SKILL.md` & bật thị giác kệ ảnh (`harness/agent/router.py`)."""
from __future__ import annotations

from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    """Chọn model Gemini từ `harness/runtime/config/models_allowed.json`, khối `context_id` và cờ thị giác `use_visual_decision`.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k Router   # $0, kiểm định tuyến model & không đếm screen_index

    Bản nền đang chạy (Naive Baseline):
      Luôn trả về model chat rẻ nhất (`cheapest_chat_model()`) với `reasoning_effort="low"`,
      `use_visual_decision=False`, `send_image=False`, `context_id=None`. Nhờ vậy bản nền chạy `--live`
      rất rẻ (theo đơn giá thấp nhất trong `harness/runtime/config/models_allowed.json`) nhưng sẽ bị "mù chữ" ở Phòng Kệ 6 Ảnh (không bật `gemini-decision-1`) và gửi trọn
      `SKILL.md` ở mọi bước.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Tên `model` PHẢI nằm trong 5 model chat của `harness/runtime/config/models_allowed.json` (tuyệt đối không
        gán `gemini-decision-1` vào khóa `"model"` — công cụ thị giác chỉ bật qua `use_visual_decision=True`).
      - Không rẽ nhánh theo `screen_index` hay `step_index` (thứ tự phòng đảo giữa Đề 1 / Đề 2 / Đề ẩn).
      - Phát hiện kệ ảnh có nhiều `role="img"` thiếu mô tả chi tiết bìa sách để bật `use_visual_decision=True`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Cân bằng giữa chất lượng suy luận (`A`, `S`) và chi phí chuẩn (`E`, thưởng `+5` khi `T <= 0,5 × T₀`):
      chọn bậc model nào cho bước đọc chữ thường vs bước đối soát thu ngân/quy chế phức tạp, mức
      `reasoning_effort`, và có cắt `context_id` trong `harness/SKILL.md` để giảm ~50% token hay không.
    """
    refs = snapshot.get("refs") or []
    text = str(snapshot.get("text") or "")
    img_refs = [r for r in refs if r.get("role") == "img"]
    has_alert = bool(snapshot.get("alerts"))
    has_otp_input = any(r.get("autocomplete") == "one-time-code" for r in refs)
    failures = int(ctx.get("consecutive_failures") or 0)
    upgrade_requested = bool(ctx.get("weak_requested_upgrade"))

    # Gom nhãn WAI-ARIA + văn bản để nhận diện bối cảnh (KHÔNG dùng screen_index hay step_index)
    aria_blob = " ".join(
        f"{r.get('name', '')} {r.get('region', '')}" for r in refs if isinstance(r, dict)
    ).casefold()
    haystack = f"{aria_blob} {text.casefold()}"

    # 1. Phát hiện kệ nhiều ảnh thiếu mô tả chi tiết bìa sách -> bật công cụ thị giác gemini-decision-1
    is_visual_shelf = len(img_refs) >= 3 and not all(
        len(str(r.get("name") or "")) > 35 for r in img_refs
    )

    # 2. Xác định context_id tương ứng với 4 khối trong harness/SKILL.md
    context_id: str | None = None
    if has_otp_input or any(
        kw in haystack
        for kw in ("thu ngân", "đặt cọc", "thanh toán", "sổ giao dịch", "khay ví", "biên lai")
    ):
        context_id = "thu_ngan"
    elif any(
        kw in haystack
        for kw in ("khí áp", "bao gói", "ngăn tủ", "quy chế", "hồ sơ ấn bản")
    ):
        context_id = "khi_ap"
    elif is_visual_shelf or any(
        kw in haystack
        for kw in ("hộp khoá", "hộp khóa", "ngăn thẻ", "mục lục", "bánh số", "giá trưng bày")
    ):
        context_id = "muc_luc"
    elif any(
        kw in haystack
        for kw in ("kiểm thẻ", "đăng nhập", "mã thành viên", "phiếu hẹn")
    ):
        context_id = "tien_sanh"

    # 3. Phân bậc model tối ưu chi phí & độ ổn định
    base_model = cheapest_chat_model()
    effort = "low"
    reason = "mac_dinh: tac vu doc/mo do vat dung model re nhat"

    if failures >= 3 or upgrade_requested:
        model = "gemini-3.8-flash"
        effort = "medium"
        reason = "nang_cap: loi lap hoac yeu cau model manh"
    elif has_alert or failures >= 1:
        model = "gemini-3.5-flash-lite"
        effort = "medium" if context_id == "thu_ngan" or failures >= 2 else "low"
        reason = "canh_bao: co alert hoac loi truoc do -> nang bac 3"
    elif is_visual_shelf:
        model = base_model
        effort = "low"
        reason = "ke_anh: bat gemini-decision-1 doc ke sach nhieu anh"
    elif context_id in ("thu_ngan", "khi_ap"):
        model = "gemini-3.1-flash-lite"
        effort = "low"
        reason = f"suy_luan_{context_id}: dung model bac 2 can bang chi phi/chinh xac"
    else:
        model = base_model
        effort = "low"

    return {
        "model": model,
        "reasoning_effort": effort,
        # Mỗi bước chỉ trả một hành động JSON.
        "max_output_tokens": 512,
        "temperature": None,
        "send_image": bool(is_visual_shelf),
        "use_visual_decision": bool(is_visual_shelf),
        "context_id": context_id,
        "subgoal": context_id or "",
        "reason": reason,
    }
