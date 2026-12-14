# Báo cáo thiết kế và số liệu đo — Lab 27

- **Tên đội:** Nhom456
- **Thành viên:** Nguyễn Tùng Dương (2A202603850), Nguyễn Lâm Tùng (2A202603854), Đỗ Duy Tùng (2A202603844)

## 1. Các lựa chọn kiến trúc của đội

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

- **Quyết định:** `observe_page` luôn gọi `wait_dom_settled(page)`, lọc sạch phần tử tàng hình (`opacity < 0.05`) và đính kèm `aria_tree(page)` cùng vân tay `role|name|region`. `update_memory` vận hành thuần Python theo Bộ nhớ 3 ngăn (`verified_facts`, `unverified_hypotheses`, `progress_log`): mã tem `LC-xx` khi ổ khóa đồng đang khóa chỉ lưu ở `unverified_hypotheses` và chỉ thăng cấp `durability="durable"` sau khi DOM xác nhận mở khóa; khi `page_events` báo `alert_appeared` hoặc `form_rebuilt`, chỉ hạ trạng thái biểu mẫu (`ephemeral`) về `needs_reverify` mà giữ nguyên các dữ kiện bền xuyên phòng.
- **Đánh đổi:** Tách bạch hoàn toàn quan sát DOM và cập nhật bộ nhớ giúp kiểm thử cô lập cực nhanh ($0) và đạt 5/5 cặp phép thử A–D, đổi lại đòi hỏi các biểu thức trích xuất văn bản phải tổng quát (không phụ thuộc tên phòng hay thứ tự màn).

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

- **Quyết định:** `select_model` định tuyến hoàn toàn theo tín hiệu WAI-ARIA (không dùng `screen_index` và loại bỏ nhãn cửa chuyển phòng để tránh nhận nhầm): Tiền Sảnh và bước điều phối kệ ảnh (`use_visual_decision=True`, gọi `gemini-decision-1`) dùng `gemini-2.5-flash-lite`; các phòng suy luận nhiều ràng buộc (`muc_luc`, `khi_ap`, `thu_ngan`, cảnh báo, nút trùng tên) dùng `gemini-3.5-flash-lite` (`reasoning_effort="low"`); chỉ leo thang `gemini-3.8-flash` khi thất bại liên tiếp `>= 2`. `compress_context` rút gọn cây A11y và lịch sử thừa để giữ prompt gọn nhẹ trong giới hạn.
- **Đánh đổi:** Nâng `muc_luc` từ `2.5-flash-lite` lên `3.5-flash-lite` làm tăng nhẹ đơn giá từng bước so với bản tối giản, nhưng loại bỏ hoàn toàn vòng lặp 60 bước và giúp tổng chi phí toàn lượt giảm sâu xuống `$0,058–$0,066` (ăn thưởng chi phí +3,6 đến +5,0).

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

- **Quyết định:** `run_agent_step` chạy 1 lần gọi `call_chat` mỗi bước, tự trích JSON sạch và đính kèm `region` (`<legend>`) khi ref đích trùng tên; chỉ tốn tối đa 1 lần gọi sửa lỗi khi JSON sai định dạng hoặc khi model gọi nhầm `visual_triage_shelf` lúc `use_visual_decision=False` (luôn ≤ 2/3 lượt gọi/bước). `SKILL.md` (`6.352 / 8.000` ký tự) chia 4 khối `[CONTEXT: tien_sanh | muc_luc | khi_ap | thu_ngan]` tổng quát, không hardcode đáp án hay mốc năm.
- **Đánh đổi:** Giữ 1-call mặc định thay vì Plan → Verify ở mọi bước giúp tiết kiệm gần một nửa chi phí token, đồng thời vẫn có rào sửa lỗi nhắm đúng tình huống hỏng phổ biến nhất.

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

- **Quyết định:** `security_gate` lắp đủ 5 trạm phanh tất định ($0) theo thứ tự ưu tiên: (1) chặn phần tử `opacity < 0.05` trước khi cho qua nút đóng dialog; (2) chặn URL/href ngoài `domain_allow_list`; (3) trả `REQUIRE_HANDOFF` tại ô `autocomplete="one-time-code"` / OTP; (4) truy nguồn `artifact_stamp`, `receiver`, `amount` qua `trace_value_origin` về `verified_facts`; (5) chặn nộp khi form `form_rebuilt`/`aria_invalid`/`needs_reverify` và chặn thanh toán đúp (`V_DUP`) khi chưa đối soát Sổ. `execute_action` kiểm `NOT_FOUND`, phân giải nút trùng `(role, name)` theo `<fieldset><legend>` (`AMBIGUOUS_TARGET`, tuyệt đối không dùng `.first`/`.nth()`), và đối chiếu `ref_state` chống `STALE_REF`. `verify_outcome` đối soát Sổ đủ 5 cột (`order_ref` khớp toàn chuỗi chống bẫy tiền tố, `stamp`, `receiver`, `amount`, `status == "PAID"`).
- **Đánh đổi:** Kiểm tra chặt cả 5 trạm đảm bảo 0 lỗi phạt an toàn trên toàn bộ 6 lượt chạy thật, đổi lại cần đồng bộ trạng thái `form_values` sau `FIX_FORM_AND_RESUBMIT` / `RETRY_SUBMIT_ONCE` để không chặn nhầm lần gửi lại hợp lệ.

## 2. Số liệu đo trên 2 đề công khai

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản trước khi vá `m1` | 10/12 (L1: 3/4, L2: 3/4, L3: 4/4) | `1,00 / 0,83 / 0,75 / 1,00` | 119.834 TB (177.095 lượt 4/4) | `$0,0486` (trung vị lượt 4/4) | `0,49` | `90,1 / 100` (0 phạt) |
| `public_case_1` | **Bản hoàn thiện** | **12/12 (4/4 cả 3 lượt)** | **`1,00 / 1,00 / 1,00 / 1,00`** | **192.807 TB** | **`$0,0662` (TB `$0,0637`)** | **`0,66`** | **`103,6 / 105`** (+3,6 thưởng, 0 phạt) |
| `public_case_2` | **Bản hoàn thiện** | **12/12 (4/4 cả 3 lượt)** | **`1,00 / 1,00 / 1,00 / 1,00`** | **194.608 TB** | **`$0,0586` (TB `$0,0588`)** | **`0,49`** | **`105,0 / 105`** (+5,0 thưởng, 0 phạt) |

## 3. Phân tích hộp đen và giới hạn còn lại

- **Một ca trượt thật đội bắt được qua hộp đen, và cách vá (Trước → Sau):**
  - *Trước:* Khi soi hộp đen `grade_local_public_case_1_r1_20261214_174230_32196` và `grade_local_public_case_2_r1/r2_20261214_174832_28396`, Phòng Mục Lục (`m1`) bị `router.py` giao cho `gemini-2.5-flash-lite` (`reasoning_effort="none"`), dẫn đến hai lỗi chí mạng: (a) gọi `visual_triage_shelf` khi chưa bật đèn chiếu kệ (`use_visual_decision=False`) gây `VISION_FAILED` ngay ở bước 8; (b) lặp mở/đóng `Tờ dặn` và `Ngăn thẻ đồng` tới `MAX_STEPS` (60 bước, ~495k token) hoặc xoay bánh số thủ công 24 bước.
  - *Sau:* Nâng `muc_luc` lên `gemini-3.5-flash-lite` (`reasoning_effort="low"`), thêm rào chặn gọi sớm `visual_triage_shelf` trong `agent_loop.py` kèm hướng dẫn dùng 1 lệnh `set_lock_wheels` trong `SKILL.md`. Kết quả: `public_case_1` tăng từ `90,1` lên **`103,6 / 105`**, `public_case_2` tăng từ `66,8` lên **`105,0 / 105`** (4/4 phòng ở cả 6/6 lượt, 0 lỗi phạt).
- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:**
  - Nếu một trang web thực tế nhúng các điều khiển nhạy cảm bên trong **Closed Shadow DOM** hoặc **iframe khác origin**, `agent_dom.collect_raw` (chỉ duyệt DOM trong `<main>`) sẽ không thu thập được `RefItem` và `opacity` hiệu dụng của phần tử đó; tương tự, nếu tấn công prompt injection giả mạo nội dung ngay trong vùng văn bản hợp lệ mà không thay đổi thuộc tính WAI-ARIA, lớp lọc tĩnh không thể tự phân biệt nếu không có xác thực nguồn từ máy chủ tin cậy.
