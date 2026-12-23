# Ghép đơn hàng với khách

Viết `order_customers(connection)`, nhận kết nối SQLite có sẵn hai bảng:

- `orders(id INTEGER PRIMARY KEY, customer_id INTEGER)`
- `customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL)`

Dùng SQL để trả danh sách các dòng `(order_id, customer_name)`, tăng dần theo `order_id`. Chỉ lấy đơn có khách khớp theo ID. Mã khách trên đơn có thể thiếu hoặc là `NULL`. Đọc dữ liệu từ kết nối được truyền vào.

Ví dụ: đơn `(10, 1)`, khách `(1, "An")` cho kết quả `[(10, "An")]`.
