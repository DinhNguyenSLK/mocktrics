# Thêm phần tử vào danh sách

Viết hàm `add_item(value, items=None)`. Khi `items` là `None` hoặc bị bỏ qua, tạo danh sách mới cho lần gọi đó. Khi nhận danh sách, thêm `value` vào cuối chính danh sách đó và trả về cùng đối tượng. Các phần tử là giá trị JSON và được giữ nguyên.

Ví dụ: `add_item(1)` trả `[1]`. Lần gọi độc lập `add_item(2)` tiếp theo trả `[2]`.
