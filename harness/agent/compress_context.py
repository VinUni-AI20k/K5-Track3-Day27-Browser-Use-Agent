"""Mô-đun [5] — Nén & tổ chức ngữ cảnh gửi cho LLM ở mỗi bước (`harness/agent/compress_context.py`)."""
from __future__ import annotations

from typing import Any, Mapping

from harness.runtime.types import Snapshot, StepContext


def compress_context(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    default_prompt: str,
) -> str:
    """Tinh gọn `default_prompt` trước khi `harness/runtime/runner.py` gắn vào `ctx["compressed_prompt"]` cho `run_agent_step`.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k CompressContext   # $0, kiểm kiểu trả về & giới hạn 60.000 ký tự

    Bản nền đang chạy (Naive Baseline):
      Trả nguyên vẹn `default_prompt` do `harness/runtime/runner.py` dựng sẵn. Chạy đúng 100% ngay phút đầu
      nhưng mang đầy đủ toàn bộ token A11y và lịch sử bước cũ.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Phải trả chuỗi `str` không rỗng và `<= 60.000` ký tự (nếu trả sai kiểu / rỗng / quá dài / ném lỗi,
        `harness/runtime/harness_hooks.py` sẽ tự cảnh báo và rơi an toàn về `default_prompt`).
      - Không xóa mất các khối bằng chứng quan trọng (`<delegation>`, `<verified_facts>`, danh sách `refs` hiện tại)
        khiến mô hình mất thông tin hoặc bịa `ref`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Cắt tỉa dòng A11y lặp nhiễu, rút gọn lịch sử hành động cũ chỉ giữ delta gần nhất, hoặc giữ nguyên
      `default_prompt` để ưu tiên độ an toàn? Mục tiêu là giảm 30–60% token đầu vào để tiến sát ngưỡng
      thưởng chi phí `+5` (`T <= 0,5 × T₀`) mà không làm giảm tỷ lệ vượt phòng `A`.
    """
    _ = (snapshot, route, ctx)
    if not isinstance(default_prompt, str) or not default_prompt.strip():
        return str(default_prompt or "")

    text = default_prompt
    # Rút gọn khối ax_tree dài quá 2500 ký tự (vì bảng refs đã cung cấp đầy đủ thuộc tính WAI-ARIA)
    ax_start = text.find("<ax_tree>")
    ax_end = text.find("</ax_tree>")
    if ax_start != -1 and ax_end != -1 and ax_end > ax_start:
        ax_body = text[ax_start + 9 : ax_end]
        if len(ax_body) > 2500:
            trimmed = ax_body[:2500].rstrip() + "\n... (đã rút gọn ax_tree dư thừa)"
            text = text[: ax_start + 9] + trimmed + text[ax_end:]

    # Gộp các dòng trống liên tiếp (từ 3 dòng trống trở lên xuống 2)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")

    if len(text) > 60_000:
        text = text[:60_000]
    return text.strip() or default_prompt
