# Tìm người dùng theo tên

Viết `find_user_ids(connection, name)`. Kết nối SQLite có bảng `users(id INTEGER PRIMARY KEY, name TEXT NOT NULL)`. Tìm tên khớp chính xác, phân biệt hoa thường, và trả danh sách ID tăng dần. Khi không có kết quả, trả danh sách rỗng.

Dùng một truy vấn `SELECT` với tham số ràng buộc qua `connection.execute(sql, parameters)`. Tên có thể chứa dấu nháy, ký tự Unicode hoặc là chuỗi rỗng.

Ví dụ: với người dùng `(4, "An")` và `(2, "An")`, tìm `"An"` trả `[2, 4]`.
