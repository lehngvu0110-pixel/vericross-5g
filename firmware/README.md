# Xe AGV nhỏ và đèn giao cắt dùng ESP32

`esp32_agv/` là mã Arduino cho một xe hai bánh chạy theo vạch kẻ, xin quyền ở vạch dừng qua Wi-Fi (điện thoại hoặc bộ phát 5G chia sóng).

**Đã kiểm:** toàn bộ phần quyết định (`vericross_client.h`) chạy trên máy tính, nói chuyện thật với `vericross edge` qua UDP, kể cả khi xe chết máy, bị tắt nóng, sai khóa (`tests/test_firmware.py`). **Chưa kiểm:** phần gắn với phần cứng (`esp32_agv.ino`: động cơ, encoder, dò vạch) mới qua kiểm cú pháp bằng thư viện giả trong `stub/`, chưa biên dịch bằng Arduino IDE và chưa chạy trên xe thật.

## Linh kiện cho một xe

ESP32 DevKit, mạch cầu TB6612FNG, hai động cơ giảm tốc có encoder, khung xe và pin, hai cảm biến dò vạch analog, một cảm biến vạch ngang. Chân nối ghi trong `config.h`.

## Các bước

1. Cài Arduino IDE, thêm gói bảng mạch **esp32** của Espressif (bản 2.x trở lên), mở `esp32_agv/esp32_agv.ino`.
2. Sửa `config.h`: Wi-Fi, IP máy chủ, mã xe (**mỗi xe một mã riêng**), khóa.
3. Kê bánh khỏi mặt đất, nạp mã, mở Serial Monitor 115200. Đẩy xe đúng 1 m, tính lại `PULSES_PER_M`.
4. Đo thật `V`, `A`, `L_CROSS` (bề rộng giao cắt cộng chiều dài xe). Đo quãng phanh 10 lần, lấy lần dài nhất để chỉnh `A` và `MARGIN`.
5. Trên máy chủ: `vericross edge --key-file khoa.txt --state edge.json --forklift-every 0`.
6. Đặt xe ngoài giao cắt, bấm nút BOOT trên xe để xác nhận, thả xe chạy. Đèn LED sáng nghĩa là xe đang được phép ở trong giao cắt.

## Thử trước khi có xe

```bash
gcc -std=gnu99 -O2 -o host_agv c/host_agv.c -lm
vericross edge --port 9700 --forklift-every 0 --budget 0.3 &
./host_agv A 127.0.0.1 9700 60 & ./host_agv B 127.0.0.1 9700 60
```

Xe chết máy hoặc bị bật lại giữa giao cắt thì máy chủ giữ chỗ và không cho xe nào vào, tới khi có người tới tận nơi bấm nút trên xe, hoặc gõ `vericross clear --edge IP --id A`.

## Đèn giao cắt (`esp32_lamp/`)

Một ESP32 thứ hai điều khiển đèn ở góc khuất cho người lái xe nâng. Đèn mặc định đỏ, chỉ xanh khi đang giữ lời hứa còn hạn của máy chủ.

- Linh kiện: ESP32 DevKit, mô-đun rơ-le hai kênh, đèn báo đỏ và xanh, nút nhấn.
- **Đèn đỏ nối qua tiếp điểm thường đóng**: rơ-le nhả (mất điện mạch, chương trình treo, khởi động lại) thì đèn đỏ vẫn sáng.
- `CLEAR_S` trong `config.h` là thời gian từ lúc xe nâng qua vạch tới lúc đuôi xe ra khỏi giao cắt, cộng nửa giây. **Phải đo thật** với xe dài nhất, chạy chậm nhất; đặt nhỏ hơn thực tế là mất bảo đảm.
- Máy chủ: `vericross edge --lamp --key-file khoa.txt --state edge.json`. Chưa có mạch thì mở trang đèn trên điện thoại ở cổng 9780.

Thử trên máy tính trước khi có mạch:

```bash
gcc -std=gnu99 -O2 -o host_lamp c/host_lamp.c -lm
vericross edge --port 9700 --lamp &
./host_lamp L1 127.0.0.1 9700 30
```

Phần quyết định đỏ hay xanh đã chạy liên thông với máy chủ thật trên máy tính (`tests/test_firmware.py`); phần rơ-le, nút nhấn chưa chạy trên mạch.
