# Kịch bản đo trễ mạng thực địa

Mục tiêu: thay phân bố trễ giả định trong mô phỏng bằng số đo thật trên mạng 5G, 4G và Wi-Fi ở TP.HCM, để trả lời câu kỹ thuật bắt buộc của BTC: "chỉ tiêu kết nối đo được là gì, và 5G thêm được gì so với 4G/Wi-Fi?".

Thời gian dự kiến: một buổi chiều cho 3 vị trí × 3 mạng (mỗi lần đo khoảng 7 phút), cộng thời gian di chuyển.

## 1. Chuẩn bị

| Thứ cần có | Ghi chú |
|---|---|
| Máy chủ có địa chỉ gọi tới được | Một trong ba cách ở mục 2 |
| Thiết bị đo | Điện thoại Android có Termux, hoặc laptop cắm modem/điện thoại phát 5G |
| SIM có 5G | Kiểm tra biểu tượng 5G trên điện thoại trước khi đo; ghi rõ là 5G SA hay NSA nếu máy hiển thị |
| `tools/do_tre.py` | Chỉ cần Python 3, không cài thêm gì |
| Bảng ghi chép | Mẫu ở mục 4 |

Cài trên Termux (Android):

```bash
pkg install python
# chép tools/do_tre.py vào điện thoại (Zalo, Google Drive, hoặc curl từ GitHub sau khi đã đưa repo lên)
python do_tre.py --help
```

## 2. Đặt máy chủ ở đâu

Điện thoại dùng mạng di động nằm sau NAT của nhà mạng, nên máy chủ phải có địa chỉ mà điện thoại gọi tới được.

1. **VPS đặt tại Việt Nam** (tốt nhất): gần với hình dung "máy chủ biên" nhất. Mở cổng UDP 9999 trên tường lửa.
2. **Máy trong phòng lab có IP công khai**: hỏi quản trị mạng của trường hoặc lab URA.
3. **VPN dạng mesh** (Tailscale, WireGuard) giữa laptop và điện thoại: miễn phí, dễ làm, nhưng đường đi có thể vòng qua máy chủ trung gian ở nước ngoài nếu không nối thẳng được. Ghi rõ trong báo cáo nếu dùng cách này.

Trước khi đo, chạy một lần từ một máy nối dây tới chính máy chủ đó để biết **trễ nền** của đường Internet tới máy chủ. Phần trễ chênh giữa các mạng mới là phần do mạng truy cập (5G/4G/Wi-Fi).

```bash
# trên máy chủ
python3 do_tre.py server --port 9999
```

## 3. Quy trình đo

Tại mỗi vị trí, với mỗi mạng:

1. Bật đúng mạng cần đo. Với 4G: vào cài đặt mạng di động, chọn chế độ chỉ LTE. Với Wi-Fi: tắt dữ liệu di động.
2. Ghi cường độ tín hiệu (RSRP, SINR với di động; RSSI với Wi-Fi) nếu máy hiển thị được.
3. Chạy:

   ```bash
   python do_tre.py client --host <địa chỉ máy chủ> --count 20000 --rate 50 --out do_<mạng>_<vị trí>_<ngày>.csv
   ```

   20.000 gói ở 50 gói/giây mất khoảng 7 phút, dùng chưa tới 2 MB dữ liệu. Cần ít nhất vài nghìn mẫu thì p99,9 mới có nghĩa.
4. Giữ thiết bị đứng yên, màn hình bật (Android có thể hãm ứng dụng chạy nền khi tắt màn hình).

Ba vị trí gợi ý: ký túc xá, giảng đường hoặc thư viện, và một nơi giống nhà xưởng/kho nhất mà đội vào được (bãi xe nhiều mái tôn, xưởng thực hành).

**Thêm một lần đo khi di chuyển** với Wi-Fi: vừa đo vừa đi qua vùng phủ của hai điểm phát. Đây là lúc chuyển vùng (roaming) tạo ra đuôi trễ dài, đúng tình huống AGV gặp trong kho.

## 4. Bảng ghi chép

| File | Ngày, giờ | Vị trí | Mạng | Nhà mạng | Tín hiệu | Đứng yên / di chuyển | Ghi chú |
|---|---|---|---|---|---|---|---|
| do_5g_ktx_2112.csv | 21/12 14:05 | KTX khu A | 5G | ... | RSRP −95 dBm | đứng yên | |

## 5. Xử lý và đưa vào hồ sơ

```bash
vericross report do_5g_ktx_2112.csv do_4g_ktx_2112.csv do_wifi_ktx_2112.csv \
    --names "5G, KTX" "4G, KTX" "Wi-Fi, KTX" --out bao_cao_ktx
vericross fit do_5g_ktx_2112.csv --name "5G KTX" --out 5g_ktx.json
vericross simulate --profile 5g_ktx.json                 # quy ra đội xe bằng chính mẫu đo
vericross live --profile 5g_ktx.json --laps 40          # chạy giao thức thật trên chính phân bố trễ đo được
```

`bao_cao_ktx/` có bảng so sánh, nhận xét tự động và hai hình (phân bố đuôi trễ, quy ra đội xe) dùng thẳng cho slide và Mẫu 03.

## 6. Báo cáo trung thực

- Không đồng bộ đồng hồ thì chỉ đo được khứ hồi; trễ một chiều được ước lượng bằng RTT/2. Mạng di động thường lệch chiều (uplink chậm hơn), nên ghi rõ đây là ước lượng.
- Đo ở mạng công cộng không có slicing hay QoS bảo đảm. Không suy ra rằng 5G dùng riêng sẽ cho kết quả như vậy; nếu muốn nói về 5G dùng riêng, ghi rõ là mục tiêu, không phải số đo.
- Một buổi đo chỉ là một lát cắt. Nếu kịp, đo lại vào giờ cao điểm (khoảng 20 giờ) để thấy tải mạng ảnh hưởng thế nào.
- Chỉ dùng thiết bị thương mại hợp quy và mạng của nhà mạng; không tự phát sóng.

## 7. Chạy hệ thống VeriCross qua mạng thật

Khi đã có máy chủ gọi tới được, có thể chạy chính giao thức qua 5G thay vì chỉ đo trễ:

```bash
# máy chủ (cài gói vericross)
vericross edge --port 9700
# laptop dùng 5G, hoặc điện thoại Termux đã cài numpy (pkg install python-numpy) và gói vericross (pip install --no-deps .)
vericross agv --edge <địa chỉ máy chủ>:9700 --id A --laps 20
```

AGV in ra số lần dừng, số quyền bị từ chối vì cũ, và độ trễ từ lúc xin tới lúc nhận quyền (p50, p99). Ở chế độ nhiều máy không có trọng tài chung (hai máy không chung đồng hồ), nên kiểm tra va chạm vẫn dựa vào `vericross live` trên một máy.
