# Gộp các khoảng giao nhau

Viết hàm `merge_intervals(intervals)`. Mỗi cặp `[a, b]` mô tả một khoảng đóng trên trục số thực. Gộp các khoảng có điểm chung, kể cả khi chỉ chung một đầu mút. Tiếp tục cho đến khi không còn giao nhau. Trả về danh sách các cặp theo thứ tự tăng dần của đầu trái. Giữ nguyên đầu vào.

Có từ 0 đến 2.500 khoảng chưa sắp xếp, với hai đầu mút nguyên thỏa mãn −1.000.000 ≤ a ≤ b ≤ 1.000.000. Danh sách rỗng cho kết quả rỗng.

Ví dụ: `merge_intervals([[4, 7], [1, 4], [8, 9]])` trả về `[[1, 7], [8, 9]]`. Hai khoảng kết thúc ở 7 và bắt đầu ở 8 không có điểm chung.
