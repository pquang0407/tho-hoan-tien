Backend của dự án

## Cấu hình bảo mật khi triển khai

- Triển khai lại cả frontend và backend. Các API ví, đơn hàng, chuyển link và rút tiền yêu cầu Firebase ID token từ tài khoản đã xác minh email. Tài khoản dịch vụ cần quyền đọc người dùng Firebase Auth để kiểm tra token đã thu hồi.
- Đặt `POSTBACK_SECRET` bằng khóa ngẫu nhiên riêng của backend, tối thiểu 32 ký tự. Có thể tạo bằng `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Không đưa khóa vào Vite, Git, URL hoặc nhật ký.
- Cấu hình bên gửi AccessTrade và Ecomobi truyền cùng giá trị trong header `X-Postback-Secret` qua HTTPS cho cả GET và POST tới `/api/postback`. Nếu đối tác không hỗ trợ header tùy chỉnh, cần tích hợp phương thức xác thực của đối tác trước khi chuyển hệ thống thật. Thiếu cấu hình máy chủ trả 503, sai khóa trả 403. Dùng GET không kèm dữ liệu đơn và có header để kiểm tra kết nối.
- Mỗi tiến trình giới hạn theo IP và theo tài khoản, tối đa 12 lần tạo link và 3 lần yêu cầu rút tiền mỗi phút. Khi dùng nhiều tiến trình, cấu hình thêm giới hạn dùng chung tại gateway. Chỉ tin header chuyển tiếp IP từ proxy do hệ thống quản lý.
- Đối soát đơn và yêu cầu rút tiền cũ có email viết hoa hoặc bị thay dấu chấm, gạch dưới, gạch ngang trước khi triển khai. Truy vấn ví dùng email viết thường chính xác. Hệ thống không tự gộp các địa chỉ khác nhau. Firestore cần cho phép backend ghi collection `wallet_versions`. Không cấp quyền ghi dữ liệu ví trực tiếp cho trình duyệt.
- Chạy `python -m unittest -v test_security` từ thư mục backend sau khi cài `requirements.txt` và `httpx`. Các bài kiểm thử dùng dữ liệu giả.
