# Vị trí ký tự duy nhất đầu tiên

Viết hàm `first_unique(text)`. Trả về chỉ số nhỏ nhất (tính từ 0) của ký tự xuất hiện đúng một lần trong toàn bộ chuỗi. Trả về `-1` nếu không có ký tự như vậy.

Chuỗi có từ 0 đến 100.000 ký tự. Xét từng ký tự khi duyệt chuỗi Python, phân biệt hoa thường, giữ cả khoảng trắng và không chuẩn hóa Unicode.

Ví dụ: `first_unique("aabc")` trả về `2` vì ký tự `b` đứng trước `c`. Với `"xyxy"`, kết quả là `-1`.
