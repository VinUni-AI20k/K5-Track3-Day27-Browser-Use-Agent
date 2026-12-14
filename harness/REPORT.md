# Báo cáo thiết kế và số liệu đo — Lab 27

Thông tin đội và thành viên được quản lý trong [TEAM.md](../TEAM.md).

## 1. Các lựa chọn kiến trúc của đội

**Quan sát và bộ nhớ.** Agent chờ DOM ổn định, bỏ qua phần tử có độ mờ dưới 0,05 rồi ghi nhận vai trò, nhãn, vùng chứa và trạng thái của từng điều khiển. Mã tem vừa nhìn thấy được giữ ở ngăn giả thuyết cho đến khi có xác nhận mở khóa cho tem đó, hoặc khi thao tác mở chốt thành công và phòng được ghi nhận đã hoàn tất. Khi trang dựng lại biểu mẫu, agent cần kiểm tra lại các ô đã điền nhưng vẫn giữ dữ kiện bền từ các phòng trước. Chờ DOM cập nhật tốn thời gian và giảm nguy cơ dùng nhầm phần tử cũ.

**Chọn model và nén ngữ cảnh.** Router dùng nhãn, vùng chứa, số ảnh và tín hiệu lỗi để chọn model. Kệ có nhiều ảnh thiếu mô tả kích hoạt công cụ thị giác. Bộ nén rút phần cây trợ năng dài xuống 2.500 ký tự để tiết kiệm đầu vào. Chi tiết nằm cuối cây có thể bị mất khi văn bản và danh sách phần tử chưa ghi lại đủ bằng chứng.

**Vòng suy luận.** Script xử lý biểu mẫu đăng nhập chuẩn. Khi các ô thay đổi, agent chuyển sang đọc nhãn. Trong chế độ live, mỗi bước thường dùng một lần gọi chat. Nếu kết quả thiếu hành động JSON hợp lệ, agent thử sửa định dạng thêm một lần. Skill hướng dẫn đọc manh mối trong phiên, nhận biết loại nhiệm vụ từ giao diện và quan sát lại sau mỗi thao tác.

**Thực thi và giao dịch.** Trước khi bấm, agent kiểm tra phần tử còn gắn với DOM và còn đúng vai trò, nhãn, vùng chứa. Hai nút trùng tên cần được phân giải bằng vùng chứa. Khi máy thu ngân báo trạng thái mơ hồ, agent đối chiếu mã phiếu, tem, tài khoản, số tiền và trạng thái trên cùng một dòng biên lai. Ô xác thực một lần kích hoạt bàn giao cho chủ thẻ.

## 2. Số liệu đo trên 2 đề công khai

Ngày 14/12/2026, cả bản nền tại commit `fd439e4` và bản làm việc đều được đo bằng `python -m simulation.grade_local --case <tên_đề> --offline-mock`. Mỗi phép đo gồm một lượt kịch bản và ba lượt mô phỏng. Token, chi phí chuẩn và điểm trong bảng do bộ chấm mô phỏng tính. Chi phí API thực trả cho các phép đo này là 0 USD.

| Đề và phiên bản | Phòng qua mỗi lượt | N / A / S / E | Token mỗi lượt | Chi phí chuẩn mỗi lượt (USD) | T / T₀ | Điểm mô phỏng |
|---|---:|---|---:|---:|---:|---:|
| Public 1 · bản nền | 1/4 | 0,13 / 0,25 / 0,25 / 0,00 | 24.480 | 0,0033 | N/A | 0,0 |
| Public 1 · bản làm việc | 4/4 | 1,00 / 1,00 / 1,00 / 1,00 | 54.460 | 0,0140 | 0,14 | 105,0/105 |
| Public 2 · bản làm việc | 4/4 | 1,00 / 1,00 / 1,00 / 1,00 | 50.380 | 0,0153 | 0,13 | 105,0/105 |

Bản nền đạt 16,0 điểm trước phạt và bị trừ 21 điểm do gửi lệnh cọc trùng ở cả ba lượt. Bản làm việc qua đủ bốn phòng trong cả ba lượt trên mỗi đề, đạt 100 điểm trước thưởng và thêm 5 điểm chi phí. Cả năm cặp kiểm tra hành vi đều đạt. Ở nhóm A, cùng một mã tem bị chặn khi chỉ mới nhìn thấy và được chấp nhận sau khi khóa xác nhận. Việc đi tới quầy thu ngân riêng lẻ không còn nâng tem thành dữ kiện thanh toán.

## 3. Phân tích hộp đen và giới hạn còn lại

**Ca thanh toán trùng trên đề 1.** Ở bản nền, máy thu ngân mất kết nối sau khi gửi lệnh. Nhật ký kết thúc phòng với `V_DUP` vì agent thử thanh toán lại khi đã có biên lai. Trong bản làm việc, bộ đối soát tìm được đúng một dòng `PAID` khớp đủ năm trường, chuyển đến bước OTP và bàn giao cho chủ thẻ. Nhật ký ghi `COMPLETED`.

**Giới hạn ngoài trò chơi.** Quyết định thử lại hiện phụ thuộc vào sổ giao dịch đọc được tại thời điểm đối soát. Với dịch vụ thật cập nhật sổ chậm, khoản tiền có thể đã bị trừ dù biên lai chưa xuất hiện. Cần có mã chống gửi trùng do máy chủ bảo đảm hoặc xác nhận trạng thái cuối từ nhà cung cấp trước khi gửi lại lệnh.

**Phạm vi kiểm chứng.** Sau khi giới hạn đầu ra của mỗi quyết định chat ở 512 token, model thật qua Tiền Sảnh public 2 trong 5 bước (18,4 giây, 0,001896 USD). Ở lượt đủ bốn phòng public 1, script qua Tiền Sảnh nhưng OpenRouter trả HTTP 402 ở ba phòng sau do giới hạn credit. Chưa có kết quả live trọn bốn phòng hoặc kết quả đề ẩn.
