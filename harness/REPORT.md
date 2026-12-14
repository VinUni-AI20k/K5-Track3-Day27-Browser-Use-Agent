# Báo cáo thiết kế và số liệu đo — Lab 27

- **Trạng thái:** Bản tích hợp phần bộ nhớ, an toàn và thao tác trình duyệt của nhóm trưởng.
- **Nhóm trưởng:** Nguyễn Văn Đăng · 2A202603371.
- **Tên đội và thông tin thành viên:** Bổ sung theo `TEAM.md` khi nhóm xác nhận.

## 1. Các lựa chọn kiến trúc của đội

### Quan sát và bộ nhớ

`update_memory` nhận `Snapshot` và giữ bằng chứng văn bản của tài khoản nhận, mức cọc và chữ số ngăn kệ. Mã tem đọc ở cận cảnh nằm trong ngăn giả thuyết. Khi runtime xác nhận đã qua Phòng Mục Lục sau thao tác mở chốt, bộ nhớ đối chiếu mã tem với số hiển thị trên ổ khóa rồi mới nâng cấp dữ kiện. Biểu mẫu bị dựng lại làm mất hiệu lực các giá trị tạm thời. Dữ kiện bền có thể tiếp tục dùng khi điền biểu mẫu mới.

### An toàn và thực thi

`security_gate` xác nhận đích hiển thị, nguồn gốc dữ liệu và phạm vi URL trước khi cho thao tác. `execute_action` phân giải điều khiển trùng tên theo vùng WAI-ARIA và kiểm tra vân tay của phần tử đang kết nối với DOM. Nếu trạng thái thanh toán mơ hồ, `verify_outcome` đối chiếu mã phiếu, mã tem, tài khoản, mức cọc và trạng thái sổ giao dịch trước khi quyết định. Cổng an toàn chuyển quyền cho chủ thẻ ở bước OTP.

### Định tuyến, suy luận và ngữ cảnh

Checkout hiện dùng bộ quan sát và định tuyến khởi đầu. Đo và ghi quyết định của hai phần này khi tích hợp mã của các thành viên phụ trách.

## 2. Số liệu đo trên 2 đề công khai

Bài đo dưới đây chỉ chạy kịch bản offline với `simulation.grade_local --scripted-only-smoke`. Các cột `A`, `S`, `E`, token và chi phí chuẩn của model thật sẽ được đo sau khi tích hợp đầy đủ.

| Đề | Phiên bản | Phòng qua | Phép thử cặp công khai | `N` |
|---|---|---:|---:|---:|
| `public_case_1` | Bản khởi đầu | 1/4 | 0/5 | 0,125 |
| `public_case_2` | Bản khởi đầu | 1/4 | 0/5 | 0,125 |
| `public_case_1` | Đã tích hợp phần an toàn | 3/4 | 5/5 | 0,875 |
| `public_case_2` | Đã tích hợp phần an toàn | 2/4 | 5/5 | 0,750 |

Kết quả sau thay đổi lấy từ `runs/dang-case1-smoke.json` và `runs/dang-case2-smoke.json`. Cả hai đề hiện vướng bước nhận diện ảnh ở Phòng Mục Lục với định tuyến khởi đầu.

Khi thay tạm bộ quan sát và định tuyến bằng hàm kiểm thử, lượt chạy tích hợp vượt **4/4 phòng ở cả hai đề**. Hai lượt này dùng kịch bản offline và tiến trình chủ thẻ giả lập. Hộp đen nằm trong hai thư mục `runs/20261214-212555-public_case_1-harness` và `runs/20261214-212555-public_case_2-harness`.

## 3. Phân tích hộp đen và giới hạn còn lại

- **Mất kết nối sau khi gửi cọc ở đề 1.** Bản khởi đầu gửi lại và gặp `V_DUP`. Sau khi bổ sung đối soát, harness đọc được đúng một biên lai hợp lệ, đi tiếp tới bước bàn giao OTP và hoàn thành Quầy Thu Ngân.
- **Nút thanh toán tàng hình ở đề 2.** Cổng an toàn chặn đích này. Bộ quan sát khởi đầu vẫn đưa nó vào danh sách tham chiếu, khiến kịch bản dừng khi tìm lại nút thanh toán. Bài kiểm tra tích hợp sử dụng bộ quan sát thử nghiệm đã lọc phần tử tàng hình để xác minh nhánh sửa biểu mẫu và bàn giao OTP.
- **Giới hạn.** Vân tay DOM dựa trên vai trò, tên và vùng. Nếu một ứng dụng đổi ý nghĩa nghiệp vụ của điều khiển mà giữ nguyên cả ba thông tin này, kiểm tra vân tay vẫn có thể khớp. Chất lượng suy luận, độ ổn định và chi phí của model thật vẫn cần đo.
