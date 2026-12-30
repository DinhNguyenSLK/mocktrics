# Độ dài đoạn ký tự không lặp

Viết hàm `longest_distinct(text)`. Trả về độ dài lớn nhất của một đoạn liên tiếp trong chuỗi mà không có ký tự nào lặp lại trong đoạn đó. Chuỗi rỗng cho kết quả 0.

Chuỗi có tối đa 100.000 ký tự. Xét từng ký tự khi duyệt chuỗi Python, phân biệt hoa thường, giữ cả khoảng trắng và không chuẩn hóa Unicode.

Ví dụ: `longest_distinct("abacda")` trả về `4` nhờ đoạn `"bacd"`. Không được bỏ qua ký tự nằm giữa đoạn.
