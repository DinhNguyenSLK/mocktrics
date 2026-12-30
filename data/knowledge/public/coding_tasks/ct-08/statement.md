# Chỉ số cân bằng

Viết hàm `balance_index(values)`. Tìm chỉ số nhỏ nhất (tính từ 0) sao cho tổng các số bên trái bằng tổng các số bên phải. Không tính phần tử tại chỉ số đang xét. Tổng của phía rỗng bằng 0. Trả về `-1` nếu không có chỉ số phù hợp, kể cả khi danh sách rỗng.

Danh sách có tối đa 100.000 số nguyên từ −1.000.000 đến 1.000.000. Giữ nguyên đầu vào.

Ví dụ: `balance_index([2, 4, 1, 1])` trả về `1` vì `2 = 1 + 1`. Với `[0, 0, 0]`, trả về `0`.
