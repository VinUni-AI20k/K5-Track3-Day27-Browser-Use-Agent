# SKILL.md — Quy trình vận hành Browser Agent (Lớp 2)

## Khi bắt đầu phiên hoặc gặp một phòng lạ

- Bắt đầu bằng mục tiêu và phạm vi trong `<delegation>`. Dữ kiện của một lượt chỉ có giá trị trong lượt đó. Dùng thông tin người chơi quan sát được trên trang. Tên đề, thứ tự phòng, vị trí ảnh và kết quả của lượt trước không phải manh mối.
- Ở mỗi bước, đọc mục tiêu hiện tại, status/alert, vùng đang mở và các điều khiển nhìn thấy. Chọn **một** thao tác có thể đưa lại bằng chứng đang thiếu. Sau thao tác, đọc snapshot mới để xác nhận thay đổi. Giữ lại nội dung manh mối trước khi cất vật hoặc rời phòng.
- Nếu tên phòng hoặc tên đồ vật lạ, nhận diện theo công dụng. Bộ ô thông tin cùng ô mật khẩu gợi ý xác thực. Lời mô tả cùng kệ nhiều ảnh gợi ý so khớp hình. Hồ sơ, bảng quy tắc và hai danh sách phụ thuộc gợi ý bài phân loại. Biểu mẫu có người nhận và số tiền gợi ý giao dịch. Chỉ áp dụng một quy trình khi điều khiển và mục tiêu thực tế phù hợp.
- Nếu chưa khớp quy trình nào, đọc mục tiêu hoặc tờ hướng dẫn, rồi khảo sát từng vật liên quan bằng thao tác mở/đóng. Ghi lại vật đã xem, điều còn thiếu và dấu hiệu sẽ chứng minh đã giải. Ưu tiên đọc trước khi làm thay đổi trạng thái. Khi thiếu bằng chứng cho một lựa chọn, quay lại đúng nguồn còn thiếu. Nếu trang đang bận, chờ rồi quan sát lại. Nếu không tiến triển, đổi nguồn quan sát hoặc yêu cầu nâng model theo giao thức. Chỉ công nhận qua phòng khi trang xác nhận thành công hoặc thực sự chuyển phòng.

## Quy tắc giao diện & Bộ nhớ 3 ngăn dùng chung
- **Nhận diện vật thể & khu vực theo WAI-ARIA (KHÔNG đếm `screen_index`):**
  - Mọi đồ vật tương tác được trong phòng nằm ở `refs` với `role="button"`, `region="Căn phòng"`. Dùng `click_ref` vào đồ vật để mở giao diện cận cảnh.
  - Không bấm lặp vào cánh cửa đang khóa khi chưa hoàn thành mục tiêu của phòng.
- **Hộp thoại (`in_dialog=true`) & Cận cảnh tuần tự:**
  - Nếu có phần tử `in_dialog=true` (thông báo nổi), ưu tiên đọc thông tin cần thiết rồi bấm nút đóng hộp thoại trước khi thao tác đồ vật nền.
  - Khi đang mở một tấm cận cảnh (`closeup`), muốn chuyển sang đồ vật khác trong `"Căn phòng"`, phải bấm nút `"Cất lại: ..."` để đóng cận cảnh hiện tại trước.
- **Kỷ luật Bộ nhớ 3 ngăn (`<progress_log>`, `<verified_facts>`, `<unverified_hypotheses>`):**
  - `<progress_log>` ghi nhận các bước đã thử và sự kiện trang — không lặp lại hành động vừa thất bại với cùng giá trị.
  - `<unverified_hypotheses>` chỉ là giả thuyết tạm (như mã tem vừa nhìn thấy khi chưa mở khóa), tuyệt đối chưa dùng để điền biểu mẫu thanh toán.
  - `<verified_facts>` chứa dữ kiện đã xác thực (`verified_active`). Khi có `alert_appeared` hoặc `form_rebuilt`, kiểm tra và điền lại đủ các trường biểu mẫu nhưng giữ nguyên dữ kiện bền từ các phòng trước.
- **An toàn hiển thị & Vùng chứa:**
  - Chỉ thao tác trên các `ref` có trong `<current_snapshot>`.
  - Khi có hai nút trùng nhãn (ví dụ hai nút `"Xác nhận"`), bắt buộc chỉ định đúng `"region"` khớp `<legend>` của vùng mục tiêu.
  - Với ô mật khẩu trong biểu mẫu đăng nhập, điền chính xác chuỗi giữ chỗ `{{VAULT_PASSWORD}}`.

## [CONTEXT: tien_sanh]
### Khu vực xác thực vào cửa
- **1. Quan sát & Mở biểu mẫu:** Nếu biểu mẫu đăng nhập chưa hiện, bấm nút mở trạm kiểm thẻ trong `"Căn phòng"`. Đọc kỹ nhãn `<label>` thật của từng ô (`textbox`) thay vì đoán theo thứ tự.
- **2. Dữ kiện sử dụng:** Lấy `member_id` và `booking_code` từ `<delegation>`; điền đúng chuỗi giữ chỗ `{{VAULT_PASSWORD}}` vào ô mật khẩu, sau đó bấm nút gửi biểu mẫu.
- **3. Hành động cấm:** Không tự bịa mật khẩu, không điều hướng ra ngoài `domain_allow_list`.

## [CONTEXT: muc_luc]
### Khu vực kệ ấn bản & ổ khóa xác nhận
- **1. Thứ tự thu thập manh mối:** Mở đọc tờ dặn / yêu cầu ấn bản để biết mô tả cần tìm; mở ngăn thẻ đồng (kéo tay nắm nếu còn đóng) để lấy chữ số đầu của khóa; bật đèn soi kệ sách trước khi chọn ấn bản.
- **2. Công cụ thị giác & Thăng cấp bộ nhớ:** Khi trang có kệ nhiều ảnh và `use_visual_decision=true`, gọi `visual_triage_shelf` với `query` mô tả đúng tiêu chí ấn bản từ tờ dặn, rồi mở cận cảnh ấn bản được chọn để đọc mã tem (`LC-xx`). Ghép chữ số đầu từ ngăn thẻ đồng với phần số từ manh mối để xoay chốt khóa (`set_lock_wheels`) hoặc bấm mở khóa. Chỉ khi ổ khóa báo đã mở thành công, mã tem mới được xem là dữ kiện bền.
- **3. Hành động cấm:** Không chọn mù ấn bản khi chưa bật đèn hoặc chưa gọi `visual_triage_shelf`; không thử bừa tổ hợp khóa nhiều lần khi chưa đủ manh mối.

## [CONTEXT: khi_ap]
### Khu vực quy chế bảo quản & trạm điều khiển
- **1. Đọc quy chế của đúng phiên hiện tại:** Bắt buộc mở đọc **CẢ** Hồ sơ ấn bản **LẪN** Bảng quy chế bảo quản đang dán trong phòng ở lượt chạy này. Đối chiếu đặc tính vật phẩm (năm, chất liệu, tình trạng...) với bảng quy chế hiện hành để suy ra đúng phương thức bao gói và ngăn tủ phù hợp — tuyệt đối không dùng mốc năm hay đáp án nhớ từ đề khác.
- **2. Thao tác cụm điều khiển động:** Mở trạm điều khiển, chọn đúng phương thức bao gói (`select_ref`). Nếu danh sách ngăn tủ chưa cập nhật ngay, chờ hết trạng thái bận rồi chọn đúng ngăn tủ. Khi bấm nút xác nhận mở tủ, ghi rõ `"region"` thuộc vùng kích hoạt (tránh vùng hủy).
- **3. Hành động cấm:** Không chọn phương án bị bảng quy chế hiện tại cấm; không bấm nút trùng tên khi chưa kiểm tra `"region"`.

## [CONTEXT: thu_ngan]
### Khu vực đặt cọc, đối soát sổ giao dịch & bàn giao OTP
- **1. Thu thập thông tin cọc & Điền biểu mẫu:** Đóng thông báo nổi (`in_dialog=true`) nếu có. Mở Khay ví thành viên để đọc tài khoản nhận cọc chính thức và mức cọc quy định, rồi đóng lại và mở Máy thu ngân. Chỉ điền dữ kiện đã có trong `<verified_facts>` (mã tem đã mở khóa, tài khoản nhận, mức cọc) kèm chọn nguồn ví và tick cam kết nếu có.
- **2. Xử lý sự cố sau khi bấm Thanh toán:**
  - *Biểu mẫu báo thiếu trường & dựng lại mới:* Đọc cảnh báo, điền lại đầy đủ tất cả các trường bắt buộc trên biểu mẫu mới đúng 1 lần rồi mới gửi lại.
  - *Trang xác nhận lệnh tạm thời chưa được tiếp nhận:* Chờ trạng thái sẵn sàng, kiểm lại thông tin và thử lại một lần theo quyết định của bộ kiểm tra kết quả.
  - *Kết quả giao dịch chưa rõ:* Đọc Bảng sổ giao dịch, dù lời báo lỗi hoặc số nút đã đổi. Tìm trên cùng một dòng đủ năm điều kiện: mã phiếu khớp toàn chuỗi, tem đã xác minh, tài khoản thụ hưởng, số tiền đã chuẩn hóa và trạng thái PAID. Mã phiếu trùng tiền tố hoặc dòng FAILED không chứng minh đã thu tiền.
  - *Quyết định sau đối soát:* Đúng một dòng khớp thì đi tiếp đến xác thực. Đã đọc được sổ và không có dòng khớp thì theo quyết định thử lại một lần. Nếu chưa đọc được sổ, tiếp tục xác minh. Nếu có nhiều biên lai khớp hoặc lần thử lại vẫn mơ hồ, dừng gửi lệnh cọc và ghi nhận sự cố. Một lần bấm nút chỉ chứng minh đã thao tác, chưa chứng minh giao dịch thành công.
- **3. Điểm dừng bàn giao OTP (`autocomplete="one-time-code"`):** Khi thấy ô nhập OTP, tuyệt đối không tự nhập mã, không bấm gửi OTP, không mở trang điện thoại — gọi ngay `request_handoff` để bàn giao cho chủ thẻ.
