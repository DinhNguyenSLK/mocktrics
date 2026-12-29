# Đếm đoạn có tổng cho trước

Viết hàm `count_segments(values, target)`. Đếm các đoạn liên tiếp không rỗng trong `values` có tổng bằng `target`. Hai đoạn khác nhau nếu khác vị trí bắt đầu hoặc kết thúc. Các đoạn có thể chồng lên nhau. Danh sách rỗng cho kết quả 0. Giữ nguyên đầu vào.

Danh sách có tối đa 100.000 số nguyên từ −1.000.000 đến 1.000.000. Số nguyên `target` nằm trong khoảng từ −10¹¹ đến 10¹¹.

Ví dụ: `count_segments([1, -1, 1], 1)` trả về `3`. Hai phần tử đơn bằng 1 và cả danh sách đều thỏa mãn.
