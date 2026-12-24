# Mô hình UPPAAL (ô-tô-mát thời gian)

Ba file sinh từ `build_uppaal.py`, cùng một mô hình một giao cắt: hai AGV, máy chủ biên, đường lên và đường xuống có trễ bất kỳ trong [0; 0,3 s] và có thể mất gói, một xe nâng có camera. Thời gian là liên tục (đồng hồ thực của UPPAAL), không chia nhịp như `vericross mc`.

| File | Thiết kế | Máy chủ chừa khoảng khứ hồi | Kỳ vọng |
|---|---|---|---|
| `vericross.xml` | VeriCross (hạn tính từ lúc gửi) | 0,6 s | mọi truy vấn an toàn thỏa |
| `vericross_tight.xml` | VeriCross | 0 (cửa sổ sát) | vẫn thỏa: an toàn không phụ thuộc cách máy chủ cấp |
| `vericross_naive.xml` | Thiết kế N (hạn tính từ lúc nhận) | 0 | truy vấn 1 có phản ví dụ |

## Cách chạy

1. Tải UPPAAL (bản 4.1 trở lên, giấy phép học thuật miễn phí) tại uppaal.org.
2. Mở file `.xml`, sang tab **Verifier**, bấm **Check** từng truy vấn. Hoặc dòng lệnh: `verifyta -q vericross.xml`.
3. Với `vericross_naive.xml`, bật Options → Diagnostic Trace → Shortest rồi chạy lại truy vấn 1 để xem kịch bản va chạm trong Simulator.

Các truy vấn:

| # | Truy vấn | Ý nghĩa |
|---|---|---|
| 1 | `A[] not (incross[0] && incross[1])` | không bao giờ hai AGV cùng trong giao cắt |
| 2 | `A[] not (fork_in && (incross[0] \|\| incross[1]))` | không bao giờ AGV và xe nâng cùng trong giao cắt |
| 3 | `A[] not deadlock` | mô hình không kẹt thời gian |
| 4, 5 | `E<> incross[0]`, `E<> incross[1]` | mỗi AGV đều có thể qua (mô hình không tầm thường) |
| 6 | `E<> A0.Restart` | AGV có thể dừng ở vạch rồi khởi động lại qua giao cắt |

## Kết quả không cần UPPAAL

`python3 uppaal/zone_check.py` (cần `g++`, khoảng 10 giây) đọc cùng các khuôn trên và duyệt hết đồ thị vùng (DBM, ngoại suy ExtraM), thời gian liên tục:

| Mô hình | Vùng | Hai AGV cùng vào | AGV và xe nâng cùng vào | Kẹt thời gian |
|---|---|---|---|---|
| VeriCross, chừa khứ hồi | 10.198 | không | không | không |
| VeriCross, cửa sổ sát | 9.312 | không | không | không |
| Thiết kế N, cửa sổ sát | 12.436 | **có** | không | không |

`--trace` in kịch bản va chạm. Bộ kiểm chứng được tự kiểm bằng giao thức Fischer: bản đúng an toàn, bản cài lỗi bị phát hiện.

## Lưu ý trung thực

- `zone_check.py` là công cụ đội tự viết, **chưa đối chiếu bằng UPPAAL**. Nên chạy lại ba file `.xml` bằng UPPAAL trước bán kết.
- Khi viết công cụ này đội phát hiện và sửa một lỗi trong mô hình cũ: guard so `gS[i]` (chưa được bên gửi ghi) thay vì `dS[i]`.
- Mô hình này đơn giản hóa so với `vericross mc`: máy chủ cấp cửa sổ bắt đầu ngay (S = 0) và chỉ cấp khi AGV kia không còn giữ chỗ; mỗi chiều mạng giữ tối đa một bản tin (bản mới đè bản cũ, tương đương bản cũ bị mất). Bù lệch đồng hồ (ρ) không mô hình ở đây vì UPPAAL chỉ có đồng hồ cùng tốc độ; phần đó đã chứng minh bằng Z3 (Định lý 3) và thử trong `vericross live`.
- Đổi thông số trong `build_uppaal.py` (dict `CONST`) rồi chạy lại `python3 uppaal/build_uppaal.py`.
