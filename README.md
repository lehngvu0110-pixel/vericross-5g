# VeriCross 5G

[![CI](https://github.com/lehngvu0110-pixel/vericross-5g/actions/workflows/ci.yml/badge.svg)](https://github.com/lehngvu0110-pixel/vericross-5g/actions/workflows/ci.yml)
[![Demo](https://img.shields.io/badge/demo-GitHub%20Pages-e0115f)](https://lehngvu0110-pixel.github.io/vericross-5g/)
[![License: MIT](https://img.shields.io/badge/license-MIT-0b1f4b)](LICENSE)

**Verified Crossing**: điều phối an toàn có kiểm chứng hình thức cho xe tự hành (AGV/AMR) tại giao cắt khuất tầm nhìn trong nhà xưởng, kho hàng, qua 5G và điện toán biên.

Dự thi WIC-2026 "Đổi mới sáng tạo trong ứng dụng công nghệ 5G" (Hội Vô tuyến - Điện tử Việt Nam). Đội VeriCross, Trường Đại học Bách khoa, ĐHQG-HCM.

**Demo tương tác:** https://lehngvu0110-pixel.github.io/vericross-5g/

![AGV chết máy trong giao cắt, đèn giữ đỏ, xe nâng đứng chờ](docs/figures/den_do_3d.jpg)

*Bản sao số 3D vẽ lại trạng thái lấy từ máy chủ biên đang chạy. Chuyển động của xe là mô phỏng.*

![Kiến trúc](docs/figures/kien_truc.png)

## Tóm tắt kết quả

| Tầng | Công cụ | Kết quả chính |
|---|---|---|
| Một giao cắt, logic thời gian | Z3 (SMT) | 12/12 tính chất; mỗi quy tắc bỏ đi đều có phản ví dụ |
| Số đo 5G thật | `vericross trace` | 121.563 mẫu trễ đo trên xe chạy thật (CICV5G), 24,3 triệu lượt: cách tính từ lúc nhận va 3.419 lần, VeriCross **0** |
| Người lái xe nâng | `edge --lamp`, `firmware/esp32_lamp` | đèn giao cắt mặc định đỏ, chỉ xanh khi giữ một lời hứa còn hạn của máy chủ; camera mù hoàn toàn vẫn 0 va chạm |
| Một giao cắt, 2 đến 3 AGV, mạng mất/lặp/đảo gói | `vericross mc` | 0 trạng thái va chạm (tới 344.948 trạng thái), có cả đèn, chết máy và khởi động lại; ba điều kiện để không xe nào chờ mãi |
| Cả kho nhiều giao cắt | `vericross deadlock` | luật chỉ loại trừ và "không chặn hộp" đều có sơ đồ bế tắc; Banker, Banker+ không bế tắc với mọi sơ đồ (Mệnh đề 7) |
| Một giao cắt, thời gian liên tục | `uppaal/zone_check.py` | VeriCross an toàn, không kẹt; thiết kế N có kịch bản va chạm |
| Phần mềm chạy qua UDP (xe, camera mô phỏng) | `vericross live`, `live-grid` | 0 va chạm trên mọi lần chạy; "không chặn hộp" kẹt cứng thật, Banker chạy hết; luật công bằng giảm khoảng một phần tư thời gian chờ lâu nhất khi đông xe |
| Sự cố thiết bị | `vericross chaos`, `mc` | máy chủ khởi động lại, AGV chết máy trong giao cắt, hai xe trùng mã: 254 va chạm khi không có lớp bảo vệ, 18 khi có lớp chịu lỗi, **0** khi thêm đèn (1.080 lượt mỗi bên); cả lưới chịu được máy chủ mất điện |
| Giả định lúc chạy | `DriftGuard` | đồng hồ lệch 12 % khi chỉ bù 5 %: phát hiện có bằng chứng, tự bù, 0 va chạm |
| Giá trị của mạng | `simulate`, `envelope`, `report` | mạng không quyết định an toàn mà quyết định năng suất: Wi-Fi chuyển vùng mất khoảng 9 % công suất giao cắt so với 5G dùng riêng |
| Camera (cảnh máy tính dựng, có đáp án) | `vericross camera` | 37.016 khung hình, 4 điều kiện sáng: 0 lần báo trống sai; vật gần trùng màu sàn thì hỏng (xem giới hạn) |
| Trình diễn trực tiếp | `vericross dashboard`, trang `/3d` | cắt mạng, rút điện máy chủ, thả xe nâng khi đang chạy; xem dạng bảng hoặc bản sao số 3D; trọng tài đếm va chạm liên tục |
| Xe và đèn thật (ESP32) | `firmware/`, `c/` | cùng một mã C đã chạy liên thông với máy chủ biên trên máy tính; phần động cơ chưa chạy trên xe |
| Vi điều khiển | `c/vericross_lease.h` | 2 triệu lượt thử ngẫu nhiên, 0 vi phạm; đối chứng không bù lệch: 2.099 vi phạm |

## Kiểm tra dự án trong năm phút

```bash
pip install -e ".[camera]"
vericross prove            # 12 tính chất, dưới 1 giây
vericross trace            # 24,3 triệu lượt trên số đo 5G thật, vài giây
vericross dashboard --open # bấm "Rút điện máy chủ", "Làm chết máy một xe", rồi "Xem 3D"
```

## Ý tưởng

Camera cố định tại góc khuất và máy chủ biên (MEC) cấp cho AGV một **quyền đi có thời hạn** `T_L`, kết thúc trước lúc sớm nhất xe nâng có thể tới một khoảng đệm `g`. Đến điểm còn đủ quãng phanh mà chưa có quyền còn hiệu lực tới lúc ra khỏi giao cắt, AGV tự dừng. Ba quy tắc làm giao thức an toàn với **mọi** độ trễ mạng, tất cả đã chứng minh bằng Z3:

1. AGV tính hạn từ lúc **gửi yêu cầu**, không phải lúc nhận bản tin.
2. Thời hạn nhân với `(1 − ρ)` để bù lệch nhịp đồng hồ AGV (ρ = 5%).
3. Bản tin cấp quyền mang **số thứ tự** của đúng yêu cầu; bản tin cũ bị bỏ qua.

Với hai AGV dùng chung giao cắt: **bắt đầu tính từ lúc nhận, kết thúc tính từ lúc gửi**, khi đó hai xe không bao giờ cùng ở trong giao cắt.

![Kịch bản xấu nhất](docs/figures/kich_ban_xau.png)

## Kết quả

### Chứng minh hình thức (Z3)

| ID | Tính chất | Kết quả |
|---|---|---|
| P1a | Tính hạn từ lúc nhận (N) có thể gây va chạm | phản ví dụ |
| P1b | N an toàn nếu trễ chiều xuống ≤ g | chứng minh |
| P1c | Tính hạn từ lúc gửi (C) an toàn với mọi độ trễ, mọi hình học | chứng minh |
| P2a | C không bù lệch đồng hồ có thể gây va chạm | phản ví dụ |
| P2b | C+ (nhân 1 − ρ) an toàn với mọi độ lệch ≤ 5% | chứng minh |
| P3a | Không gắn số thứ tự: bản tin cũ gây va chạm | phản ví dụ |
| P3b | Gắn số thứ tự: an toàn | chứng minh |
| P4a | Hai AGV, cách tính ngây thơ: chồng lấn | phản ví dụ |
| P4b | Hai AGV, cách tính VeriCross: loại trừ tuyệt đối | chứng minh |
| P5a | Đèn giao cắt đếm hạn từ lúc nhận câu trả lời: xe nâng có thể gặp AGV | phản ví dụ |
| P5b | Đèn không bù lệch đồng hồ: xe nâng có thể gặp AGV | phản ví dụ |
| P5c | Đèn đếm từ lúc hỏi, bù (1 − ρ), trừ thời gian xe nâng ra: loại trừ với mọi độ trễ | chứng minh |

Ngưỡng với thông số thực tế (v = 1,5 m/s, g = 100 ms): N va chạm khi trễ chiều xuống **> 100 ms**; C chưa bù lệch va chạm khi đồng hồ lệch **> 2,14%** (= g / T_clear); bản tin cũ trễ **> 100 ms** là đủ gây va chạm. Định lý và chứng minh viết tay: [docs/technical-note.md](docs/technical-note.md).

### Kiểm chứng mô hình nhiều tác nhân (`vericross mc`)

Hai AGV cùng một giao cắt, xe nâng xuất hiện bất kỳ lúc nào, mạng có thể **mất gói, lặp gói, đảo thứ tự**. Thời gian được mã hóa tương đối nên duyệt vét cạn cho kết quả đúng với **mọi thời điểm**.

| Cấu hình | Kết quả |
|---|---|
| VeriCross, máy chủ chừa khoảng khứ hồi | an toàn (47.612 trạng thái) |
| VeriCross, máy chủ cấp cửa sổ sát | an toàn (344.948 trạng thái) |
| Ngây thơ (bắt đầu từ lúc gửi, kết thúc từ lúc nhận) | phản ví dụ: hai AGV cùng trong giao cắt |
| Không kiểm tra số thứ tự bản tin | phản ví dụ: quyền cũ kéo dài cửa sổ |
| Không mất gói, một xe nâng | không có vòng chờ mãi, cả hai AGV qua trong tối đa 58 nhịp |
| Chu kỳ gửi lại 3 nhịp < khứ hồi 6 nhịp | có vòng chờ mãi |
| Đèn giao cắt, camera **mù hoàn toàn**, AGV chết máy, máy chủ khởi động lại | an toàn (18.359 trạng thái; hai AGV: 77.479) |
| Đèn đếm hạn từ lúc nhận câu trả lời | phản ví dụ: xe nâng gặp AGV |

Ba AGV cùng một giao cắt (gộp các trạng thái chỉ khác nhau ở tên xe vì các AGV giống hệt nhau): VeriCross an toàn (58.046 trạng thái; với máy chủ cấp cửa sổ sát, chạy `--all`: 324.908 trạng thái), không chờ mãi (cả ba xe qua trong tối đa 56 nhịp); thiết kế ngây thơ có phản ví dụ.

Phản ví dụ là đường đi ngắn nhất tới trạng thái xấu. `vericross mc --export demo/phan_vi_du.json` ghi chúng ra JSON, và demo có trình phát lại từng nhịp (vị trí hai AGV, bản tin đang truyền, chỗ máy chủ giữ so với cửa sổ AGV tin mình được đi).

Từ đó rút ra **ba ràng buộc để AGV không chờ mãi**: chu kỳ gửi lại dài hơn khứ hồi tối đa; cửa sổ xin từ vạch dừng đủ cho một vòng khứ hồi cộng thời gian qua giao cắt; tầm camera bao được cửa sổ đó. Chi tiết ở mục 5 của ghi chú kỹ thuật.

### Nhiều giao cắt: không bế tắc (`vericross deadlock`)

Một giao cắt an toàn chưa đủ: trong kho có nhiều giao cắt nối tiếp, đội xe có thể kẹt cứng dù không giao cắt nào có va chạm. Mô hình một vòng đường một chiều bốn giao cắt (quanh một cụm kệ), có xe đi vòng và xe cắt ngang. Tầng thời gian đã chứng minh mỗi quyền đi là loại trừ tuyệt đối, nên ở tầng này quyền đi được coi như một khóa trên giao cắt; bộ kiểm chứng duyệt mọi thứ tự di chuyển của cả đội xe.

| Sơ đồ | Chỉ loại trừ | + không chặn hộp | + giữ một chỗ trống trên vòng |
|---|---|---|---|
| 8 xe vòng, mỗi xe qua 2 giao cắt, 2 xe cắt ngang | **bế tắc** | không | không |
| 6 xe vòng, mỗi xe qua 3 giao cắt, 2 xe cắt ngang | không | **bế tắc** | không |
| 80 sơ đồ ngẫu nhiên dày xe | bế tắc ở 22 | bế tắc ở 24 | **0** |

Mỗi luật riêng lẻ đều có sơ đồ làm nó kẹt cứng: chỉ loại trừ thì xe dừng giữa giao cắt chặn lối (chặn hộp); chỉ cấm chặn hộp thì vòng có thể đầy kín, xe nào cũng chờ chỗ của xe phía trước. Máy chủ biên cần **cả hai luật**: chỉ cấp quyền khi đoạn phía sau giao cắt còn chỗ (và giữ chỗ đó), và chỉ cho xe vào vòng khi vòng còn ít nhất một chỗ trống. Chứng minh tổng quát ở mục 7 của ghi chú kỹ thuật. `vericross deadlock --trace` in kịch bản bế tắc từng bước kèm lý do từng xe không đi được.

#### Lưới nhiều vòng chồng nhau: luật Banker

Luật "giữ một chỗ trống" chỉ chứng minh được cho một vòng. Kho thật là lưới đường một chiều với nhiều vòng chồng nhau. Luật tổng quát theo ý tưởng thuật toán Banker của Dijkstra: máy chủ biên biết lộ trình của mọi xe và chỉ cho một xe đi thêm một bước khi trạng thái sau bước đó vẫn **an toàn**, tức là còn một thứ tự để từng xe, lần lượt một mình, chạy hết lộ trình ra ngoài. Kiểm tra này tốn thời gian cỡ (số xe)² × (độ dài lộ trình), đủ nhanh để làm ở mỗi lần cấp quyền.

| Lưới 3 x 3 | Chỉ loại trừ | Không chặn hộp | Banker | Banker + không chặn hộp |
|---|---|---|---|---|
| 8 xe quanh một vòng, mỗi xe qua 3 giao cắt | **bế tắc** | **bế tắc** | không | không |
| 4 xe quanh một vòng, mỗi xe qua 4 giao cắt | không | **bế tắc** | không | không |
| 20 lưới ngẫu nhiên, 4 đến 6 xe quanh hai vòng chung giao cắt | 0 | 3 | **0** | **0** |

Luật Banker không bế tắc với **mọi** sơ đồ và mọi lộ trình không lặp nút (Mệnh đề 7, chứng minh ở mục 7 của ghi chú kỹ thuật); bộ kiểm chứng xác nhận trên các lưới trên. `vericross deadlock --grid-sweep N` thử thêm N lưới ngẫu nhiên.

#### Banker+: bớt thận trọng mà vẫn chứng minh được

Phép kiểm tra của Banker (từng xe lần lượt một mình) là điều kiện đủ, nên đôi khi từ chối cả những bước thật ra vô hại. Banker+ coi một trạng thái là an toàn nếu tìm được **bất kỳ** chuỗi di chuyển hợp lệ nào đưa mọi xe ra hết, các xe được đi xen kẽ (máy chủ tìm trong một ngân sách trạng thái và luôn lưu chuỗi đã tìm được; hết ngân sách thì bước đầu của chuỗi đã lưu vẫn được phép, nên không thể kẹt). Chuỗi tìm được chính là bằng chứng, nên Mệnh đề 7 vẫn đúng. Trên bộ kiểm chứng (`vericross deadlock --plus`): sơ đồ hai vòng, Banker+ cho phép đúng mọi trạng thái mà luật chỉ loại trừ cho phép (301.600, không chặn thừa lần nào); sơ đồ 8 xe dày, chỉ chặn 256 trên 971.328 trạng thái, đúng những trạng thái dẫn tới bế tắc.

#### Chạy thật cả lưới qua UDP, có xe nâng (`vericross live-grid`)

Luật được đưa vào máy chủ biên chạy thật: các AGV đi lộ trình qua nhiều giao cắt, lặp nhiều lượt, xin quyền từng giao cắt bằng gói UDP qua bộ gây nhiễu mạng; xe nâng xuất hiện ngẫu nhiên ở mọi giao cắt, camera thấy trước 8 giây. Máy chủ giữ chỗ theo nút: cấp quyền qua giao cắt X thì xe giữ đoạn đang đứng, X và đoạn phía sau; xe báo "đã qua" (gửi lại đến khi có xác nhận) thì máy chủ mới giải phóng. Giải phóng chỉ xảy ra khi có báo, nên trễ hay mất gói chỉ làm máy chủ thận trọng hơn. Trọng tài đếm mọi lần hai xe (kể cả xe nâng) cùng ở trong một giao cắt, hai AGV chen cùng một đoạn, và báo kẹt cứng khi cả đội đứng im 60 giây.

Một lần chạy `vericross live-grid --compare --stress --forklift-every 30 --laps 5 --speed 30` (mất 5 % gói, 15 % gói bị kẹt tới 1,5 s, mỗi giao cắt trung bình 30 giây có một xe nâng):

| Sơ đồ | Luật | Lượt xong | Kẹt cứng | AGV-AGV / AGV-xe nâng / chen đoạn | Xe nâng |
|---|---|---|---|---|---|
| 8 xe quanh một vòng, mỗi xe qua 3 giao cắt | Không chặn hộp | 0/40 | **kẹt** | 0 / 0 / 0 | 0 |
| | Banker | **40/40** | không | 0 / 0 / 0 | 76 |
| | Banker+ | **40/40** | không | 0 / 0 / 0 | 75 |
| 4 xe quanh một vòng, mỗi xe qua 4 giao cắt | Không chặn hộp | 0/20 | **kẹt** | 0 / 0 / 0 | 0 |
| | Banker | **20/20** | không | 0 / 0 / 0 | 49 |
| | Banker+ | **20/20** | không | 0 / 0 / 0 | 52 |
| 6 xe trên hai vòng chung giao cắt | Không chặn hộp | 30/30 | không | 0 / 0 / 0 | 85 |
| | Banker | 30/30 | không | 0 / 0 / 0 | 85 |
| | Banker+ | 30/30 | không | 0 / 0 / 0 | 79 |

**Công bằng.** Không bế tắc chưa có nghĩa là không xe nào bị chen ngang mãi. Máy chủ còn một luật: trước khi cấp cho xe i, nếu có xe j chờ lâu hơn, tranh cùng giao cắt hoặc cùng đoạn phía sau, và j đi được ngay lúc đó, thì nhường cho j. Chỉ nhường khi j đi được, nên luật này không làm mất tiến triển. Trung bình 4 lần chạy, 8 xe quanh một vòng, mạng xấu: thời gian chờ lâu nhất của một xe giảm khoảng một phần tư (Banker 202 xuống 153 s, Banker+ 180 xuống 135 s), số lượt mỗi giờ giảm khoảng 3 đến 4 %; sơ đồ thưa xe (hai vòng) không được lợi. Tắt bằng `--no-fair`.

Kết quả khớp với bộ kiểm chứng. **Cái giá về công suất** ở sơ đồ hai vòng, trung bình 4 lần chạy (không xe nâng, mạng xấu): không chặn hộp 445, Banker 415, Banker+ 441 lượt/giờ. Banker mất khoảng 7 %, Banker+ gần như không mất.

### Thời gian liên tục (ô-tô-mát thời gian)

`python3 uppaal/zone_check.py` duyệt hết mô hình một giao cắt với thời gian liên tục: VeriCross an toàn và không kẹt ở cả hai cách cấp cửa sổ (10.198 và 9.312 vùng), thiết kế N lộ kịch bản hai AGV cùng trong giao cắt. Công cụ do đội tự viết, tự kiểm bằng giao thức Fischer, **chưa đối chiếu bằng UPPAAL**; ba file `.xml` tương ứng nằm trong `uppaal/`.

### Chạy thật qua UDP, có trọng tài (`vericross live`)

Máy chủ biên và hai AGV là các thành phần mạng thật: mỗi bản tin là một gói UDP gửi qua socket. Chỉ có động học xe và camera là mô phỏng (software-in-the-loop). Một "bộ gây nhiễu" chèn trễ theo hồ sơ mạng, mất gói, lặp gói, kẹt gói như lúc chuyển vùng Wi-Fi; một trọng tài độc lập ghi lại lúc mỗi xe ở trong giao cắt theo đồng hồ chung và đếm va chạm.

Một lần chạy `vericross live --compare --stress --laps 30 --speed 30` (máy chủ cấp cửa sổ sát, gói hay kẹt 0,45 đến 0,9 s, xe nâng 5 giây một chiếc, 1.212 s kịch bản):

| Thiết kế | Lượt | Xe nâng | Va chạm AGV-AGV | AGV-xe nâng | Gói gửi / mất / lặp / kẹt |
|---|---|---|---|---|---|
| VeriCross | 60 | 236 | **0** | **0** | 2.004 / 37 / 31 / 991 |
| Thiết kế N (tính hạn từ lúc nhận) | 60 | 197 | 1 | 0 | 1.176 / 20 / 19 / 574 |

Từ v1.4, thời gian qua giao cắt từ lúc dừng tính đúng giới hạn tốc độ (3,8 s thay vì 3,35 s), nên các bảng chạy thử đã được đo lại.

Chạy qua mạng thật giữa hai máy: `vericross edge --port 9700` trên máy chủ, `vericross agv --edge <ip>:9700 --id A` trên máy dùng 5G/4G/Wi-Fi (hai máy không cần đồng bộ đồng hồ).

### Đường bao vận hành (`vericross envelope`)

VeriCross an toàn với mọi độ trễ, nên mạng quyết định cái giá chứ không quyết định an toàn. Với mỗi cặp (tốc độ AGV, khoảng cách gửi yêu cầu), lệnh này cho biết cặp đó có khả thi không (kịp phanh; cửa sổ nằm trong tầm camera), dừng thừa bao nhiêu, và giao cắt chạy được tối đa bao nhiêu lượt mỗi giờ. Với camera nhìn 8 m, mục tiêu ≤ 1 dừng thừa / 1.000 lượt:

| Mạng | Gửi yêu cầu cách vạch | Lượt/giờ tối đa |
|---|---|---|
| 5G dùng riêng | 3,0 m | 927 |
| 5G SA công cộng | 3,3 m | 912 |
| 4G LTE | 3,5 m | 888 |
| Wi-Fi 6 có chuyển vùng | 3,9 m | 844 |

Mạng có đuôi trễ dài buộc AGV xin quyền sớm hơn, tức giữ chỗ giao cắt lâu hơn: Wi-Fi chuyển vùng mất khoảng 9 % công suất so với 5G dùng riêng. Camera nhìn quá ngắn thì tốc độ thấp trở nên không khả thi, vì xe chậm cần cửa sổ dài hơn tầm camera. Demo có bản tương tác.

![Đường bao vận hành](docs/figures/duong_bao.png)

### Giám sát giả định lúc chạy

Định lý 3 cần độ lệch đồng hồ AGV không vượt ρ. Bộ giám sát (`DriftGuard`) không tin giả định đó: máy chủ gắn dấu thời gian vào mỗi bản tin trả lời, và từ hai bản tin bất kỳ AGV suy ra một khoảng **chắc chắn** chứa độ lệch thật (không phải ước lượng thống kê). Trước lượt đầu AGV hiệu chuẩn 15 giây, sau đó tiếp tục theo dõi khi chạy:

- khoảng đo được nằm trong ±ρ: chạy bình thường;
- chắc chắn vượt ρ nhưng không vượt ρ_max (15 %): tự nâng bù lệch lên cận chắc chắn vừa đo;
- chắc chắn vượt ρ_max: vào chế độ an toàn, dừng hẳn và báo lỗi.

`vericross live --stress --drift -0.12 -0.12`: đồng hồ cả hai AGV chậm 12 % trong khi bộ giám sát mặc định chỉ bù 5 %. Bốn lần chạy (mỗi lần 50 lượt) khi tắt giám sát (`--no-guard`): 3 trong 4 lần có va chạm. Bật giám sát: cả 4 lần không va chạm; AGV đo được độ lệch trong khoảng [−0,1201; −0,1199] và tự nâng bù lên 0,125.

### Số đo 5G thật (`vericross trace`)

![Độ trễ 5G đo trên xe chạy thật](docs/figures/tre_5g_that.png)

Lệnh này thay phân bố trễ giả định bằng **121.563 mẫu khứ hồi đo trên xe chạy thật** ở Thượng Hải, qua mạng 5G công cộng (n78) và 5G riêng (n8): bộ dữ liệu CICV5G, Zhang và cộng sự, *Scientific Data* 13:878 (2026), [doi:10.1038/s41597-026-07239-7](https://doi.org/10.1038/s41597-026-07239-7), CC BY 4.0. Mỗi mẫu ghép với 200 thời điểm xe nâng tới.

| Nơi đo | Khứ hồi: trung vị / p99,9 / lớn nhất | Lượt thử | Va chạm, tính từ lúc nhận | Va chạm, VeriCross | Dừng thừa / 1.000 lượt |
|---|---|---|---|---|---|
| 5G công cộng, đường đô thị | 16 / 209 / 694 ms | 8.931.600 | 48 | **0** | 1,3 |
| 5G riêng, đường đô thị | 18 / 207 / 343 ms | 9.013.200 | 16 | **0** | 1,5 |
| 5G riêng, qua vùng sóng yếu | 19 / 1.563 / 2.480 ms | 3.481.400 | 271 | **0** | 2,8 |
| 5G riêng, rìa vùng phủ | 34 ms / 33 s / 34 s | 2.886.400 | 3.084 | **0** | 128,1 |

Hai điều số đo thật cho thấy mà bản cũ không thấy: đuôi trễ của 5G công cộng nặng hơn mức đội từng giả định (p99,9 khứ hồi 209 ms), nên với đội 200 AGV cách tính từ lúc nhận va khoảng 19 lần mỗi năm chứ không phải 0,1; và trễ đến theo cụm, cả chuỗi gói liền nhau cùng chậm.

`vericross trace --live 60` đưa cùng số đo vào phần mềm chạy qua UDP: 480 lượt mỗi thiết kế, cả hai đều 0 va chạm. Con số này chỉ cho thấy bản cài đặt chạy đúng; 480 lượt quá ít để thiết kế N lộ lỗi (bảng trên: khoảng 1 lần trên 940 đến 560.000 lượt).

Đọc cho đúng: bộ dữ liệu chỉ có khứ hồi nên mỗi chiều được lấy bằng một nửa; các trễ hàng chục giây ở rìa vùng phủ là bản tin chờ kết nối lại; số đo ngoài trời ở Thượng Hải **không thay được** việc đo trong kho ở Việt Nam. `--profile do:n78` (hoặc `do:n8`, `do:n8_yeu`, `do:n8_ria`) đưa chính các mẫu này vào `live`, `simulate`, `envelope`.

### Quy ra đội xe

200 AGV, 40 lượt qua góc khuất/giờ, 16 giờ/ngày, 300 ngày/năm, 10% lượt có xe nâng tiếp cận (3,84 triệu lượt/năm):

| Mạng (trễ một chiều trung vị / p99,9) | N: va chạm/năm | VeriCross: va chạm | VeriCross: dừng thừa/1.000 lượt |
|---|---|---|---|
| 5G dùng riêng (5 / 15 ms, mục tiêu) | 0 | 0 | 1,03 |
| 5G SA công cộng (12 / 60 ms) | ≈ 0,1 | 0 | 1,87 |
| 4G LTE (25 / 150 ms, giả định) | ≈ 75 | 0 | 3,46 |
| Wi-Fi 6 có chuyển vùng (5 / 297 ms) | ≈ 300 | 0 | 1,78 |

![Đội xe](docs/figures/doi_xe.png)

Đọc trung thực: với VeriCross, an toàn không phụ thuộc mạng; mạng chỉ quyết định năng suất. 5G công cộng giảm khoảng 46% số lần dừng thừa so với 4G; Wi-Fi 6 có trung vị thấp nên gần ngang 5G về độ trễ. Giá trị của 5G nằm ở đuôi trễ ngắn và chuyển vùng ổn định, uplink cho camera, và thông tin giám sát QoS. Bảng này dùng hồ sơ trễ giả định và không tính mất gói; số đo thật ở mục trên, mất gói có trong `live` và `chaos`.

![Phân bố trễ](docs/figures/phan_bo_tre.png)

### Bảng điều khiển trực tiếp (`vericross dashboard`)

![Bảng điều khiển](docs/figures/bang_dieu_khien.png)

Chạy `vericross dashboard` rồi mở http://127.0.0.1:8080. Máy chủ biên và các AGV chạy ngay trong chương trình, trao đổi gói UDP. Trong lúc chạy có thể cắt mạng, tăng mất gói, làm kẹt gói, thả xe nâng vào giao cắt bất kỳ, đổi luật cấp quyền và sơ đồ, tải nhật ký CSV. Bốn màn nên trình diễn:

1. Bấm **Cắt mạng**: xe chỉ đi nốt khi quyền còn hạn rồi dừng trước vạch. Nối lại thì chạy tiếp.
2. Bấm **Làm chết máy một xe trong giao cắt**: máy chủ giữ chỗ tới khi xe báo đã ra, các xe khác đợi.
3. Chọn sơ đồ 4 xe, luật "Chỉ cấm dừng giữa giao cắt": cả đội kẹt cứng, có cảnh báo. Đổi sang Banker thì chạy được.
4. Kéo mất gói lên 30 % và thả xe nâng: chậm đi, số va chạm vẫn là 0.

5. Bấm **Rút điện máy chủ 4 giây**: xe dừng trước vạch, đèn về đỏ. Bật lại, máy chủ đọc sổ trên đĩa nên vẫn biết xe nào còn ở trong giao cắt.

**Bản sao số 3D.** Bấm "Xem 3D" (hoặc mở `/3d`) để thấy đúng hệ đang chạy đó trong không gian: xe, xe nâng, đèn, vòng đếm ngược của từng quyền đi. Trang vẽ lại trạng thái lấy từ máy chủ biên thật, không phải phim dựng sẵn, và không cần mạng Internet (three.js đóng gói sẵn, mã nguồn ở `web/`).

![Bản sao số 3D](docs/figures/xem_3d.jpg)

Mặc định chỉ máy đang chạy mở được. `--host 0.0.0.0` cho máy khác cùng mạng xem, nhưng trang **không có mật khẩu**, ai vào được cũng điều khiển được.

### Khối camera (`vericross camera`)

![Nhận diện](docs/figures/camera.jpg)

Camera không đoán tốc độ của vật. Nó đo khoảng cách `d` tới mép giao cắt rồi trả về mốc sớm nhất có thể: `(d - sai số) / v_max`, với `v_max` là tốc độ tối đa cho phép trong kho. Máy chủ chỉ cấp quyền kết thúc trước mốc đó, nên xe nâng phanh, tăng tốc hay dừng giữa chừng đều không làm sai. Hình đứng yên, quá tối, bị che, khung hình cũ, mất kết nối camera: không cấp quyền.

| Điều kiện (30 lượt vật đi qua mỗi hàng) | Khung hình | Bỏ sót trong 14 m | Báo trống sai | Sai số khoảng cách p95 |
|---|---|---|---|---|
| Đủ sáng | 9.254 | 0 | 0 | 0,62 m |
| Tối, còn 40 % sáng | 9.254 | 0 | 0 | 0,52 m |
| Nhiễu mạnh | 9.254 | 0 | 0 | 0,62 m |
| Vật mờ, tương phản 35 % | 9.254 | 0 | 0 | 0,44 m |

Đẩy tới lúc hỏng: tương phản 15 % có 4 khung báo sai trên 1.825; tương phản 8 % có 457. Vì vậy người và xe nâng cần đồ phản quang hoặc màu khác sàn.

Trọn chuỗi 90 giây (`vericross camera demo`: video, phát hiện, máy chủ biên, UDP, hai AGV): 6 lượt AGV, 5 vật đi qua, 0 va chạm. Đối chứng bỏ camera: 5 lần AGV ở trong giao cắt cùng lúc với vật.

### Thử trên video quay thật

![Video thật](docs/figures/camera_video_that.jpg)

Sáu clip camera quay thật, có một clip công nhân trong nhà kho, từ [intel-iot-devkit/sample-videos](https://github.com/intel-iot-devkit/sample-videos) (CC BY 4.0). Nhãn gắn bằng mắt, mỗi giây một khung. Ba clip đầu dùng để sửa bộ phát hiện, ba clip sau chỉ dùng để kiểm tra.

| Nhóm clip | Khung có vật | Bỏ sót | Khung trống | Báo giả, bản trước | Báo giả, bản này | Khóa vì camera xê dịch |
|---|---|---|---|---|---|---|
| Dùng để sửa (nhà kho, phòng, bãi xe) | 110 | 0 | 66 | 43 | 14 | 10 |
| Kiểm tra (phòng, lối kệ hàng, mặt đường) | 176 | 0 | 52 | 17 | 13 | 0 |

Bản trước báo có vật gần như suốt ở clip nhà kho: camera thật xê dịch vài pixel nên vạch kẻ, vết bẩn trên sàn bị coi là vật. Bản này khớp khung hình về vị trí nền rồi mới so; lệch quá 2 % bề rộng ảnh thì báo "camera bị xê dịch" và không cấp quyền, vì hiệu chỉnh khoảng cách không còn đúng.

12 trong 13 lần báo giả của nhóm kiểm tra nằm ở clip mặt đường trơn: quá ít điểm mốc để khớp hình. Khi lắp thật nên dán vài dấu cố định trong khung hình. Các clip này không có hiệu chỉnh nên **không đo được sai số mét**, và không có xe nâng.

```bash
git clone --depth 1 https://github.com/intel-iot-devkit/sample-videos.git
python tools/thu_video_that.py sample-videos
```

Dùng camera thật:

```bash
vericross camera studio --open                         # hiệu chuẩn và đo sai số trên trình duyệt, ghi camera.json
vericross edge --camera 0 --calib camera.json --state edge.json --record nhan_dien.mp4
vericross agv --edge <ip máy chủ>:9700 --id A          # trên máy khác, qua 5G hoặc Wi-Fi
```

![Camera Studio](docs/figures/camera_studio.png)

**Camera Studio** làm bốn việc theo thứ tự: bấm 4 điểm đã đo trên sàn; học nền; nhờ một người đứng vào từng vạch rồi bấm vạch đó để so khoảng cách camera đo với khoảng cách thật; lưu file cho máy chủ. Nó đề xuất phần bù sai số theo chiều nguy hiểm (camera tưởng vật còn xa hơn thật) và cảnh báo khi camera không thấy hết giao cắt. Chưa có camera thì tập trước với `vericross camera studio --demo --open`. Điện thoại làm camera được: dùng ứng dụng phát hình qua mạng rồi thêm `--source http://<ip điện thoại>:8080/video`. Trên cảnh dựng sẵn, camera đo gần hơn thật 0,25 đến 0,65 m ở mọi vạch, tức lệch về phía an toàn.

**Lớp nhận diện thứ hai.** Bên cạnh bộ so nền còn có mạng YOLOX-Nano (Apache 2.0, chạy CPU). Mạng chỉ được thêm vật, không được bác bỏ bộ so nền. Đo trên sáu clip thật: một mình mạng này bỏ sót 24 trong 286 khung, nên không thay được bộ so nền; với vật gần trùng màu sàn nó cũng không bù được. Ích lợi đo được là lúc học nền: khi có người đứng sẵn trong khung hình, bản không có mạng khóa oan 22/22 khung trống và bỏ sót 5 khung, bản có mạng chờ người đi rồi mới học, còn 1/21 và 0.

Lối đi phải trống trong khoảng 1 giây đầu để camera học nền. `y = 0` là mép giao cắt, `y` dương đi vào lối khuất; camera phải thấy cả giao cắt.

### Đèn giao cắt cho người lái xe nâng

![Đèn giao cắt trên điện thoại](docs/figures/den_giao_cat.png)

Xe nâng do người lái, không xin quyền. Vì vậy cái đèn ở góc khuất cũng là một khách của giao thức:

1. Đèn **mặc định đỏ**. Mất mạng, máy chủ tắt, trình duyệt treo đều dẫn tới đỏ.
2. Đèn chỉ xanh khi đang giữ lời hứa của máy chủ: "trong D giây tới không AGV nào được vào". Hạn đếm từ lúc **đèn hỏi**, bù lệch đồng hồ, trừ sẵn thời gian một xe nâng đi qua (Mệnh đề 11, chứng minh ở mục 6.7 của ghi chú kỹ thuật).
3. Camera thấy xe nâng từ xa thì đèn tự xanh trước khi xe tới. Camera bỏ sót thì người lái dừng ở đèn đỏ và bấm nút, nên đèn là lớp bảo vệ **độc lập với camera**.

```bash
vericross edge --lamp            # rồi mở http://<ip máy chủ>:9780 trên điện thoại đặt ở góc khuất
```

Bản cho ESP32 nằm ở `firmware/esp32_lamp`. Đèn cảnh báo góc khuất đã có bán từ lâu; phần của đội là làm cho màu xanh trở thành một lời hứa có thời hạn, kiểm chứng được. Giả thiết yếu nhất: người lái tuân thủ đèn.

### Sự cố thiết bị (`vericross chaos`)

Lệnh này cố tình phá trong lúc hệ đang chạy qua UDP rồi để trọng tài đếm va chạm theo vị trí thật. Số trong ngoặc là lần xe nâng gặp AGV đang nằm chết trong giao cắt.

| Sự cố (180 đến 270 lượt mỗi ô) | Không có lớp bảo vệ | Có lớp chịu lỗi | Thêm đèn giao cắt | AGV chờ mỗi lượt: không / chịu lỗi / thêm đèn |
|---|---|---|---|---|
| Không có | 0 | 0 | 0 | 2,2 / 2,1 / 4,2 s |
| Máy chủ khởi động lại, quên quyền đã cấp | 13 | 0 | **0** | 1,8 / 3,8 / 6,5 s |
| AGV chết máy 20 giây trong giao cắt | 24 (4) | 3 (3) | **0** | 2,0 / 3,2 / 5,6 s |
| Hai xe cài trùng mã | 81 | 0 | **0** | 3,0 / 6,5 / 8,4 s |
| Cả ba cùng lúc | 136 (6) | 15 (15) | **0** | 2,5 / 10,5 / 14,7 s |
| **Tổng** | **254** | **18** | **0** | |
| *Camera mù hoàn toàn* (riêng, 360 lượt) | 100 | 74 | **0** | |

An toàn có giá: thêm đèn thì AGV chờ thêm khoảng 2 giây mỗi lượt lúc bình thường, vì máy chủ dành chỗ cho xe nâng.

Ba quy tắc của lớp chịu lỗi, đều đã qua `vericross mc` (bỏ quy tắc nào cũng có phản ví dụ hoặc va chạm ở bảng trên):

1. **Chờ sau khi khởi động:** máy chủ không cấp quyền cho tới khi mọi quyền có thể đã cấp trước đó chắc chắn hết hạn.
2. **Chờ báo đã ra:** quyền hết hạn không có nghĩa là giao cắt trống. Xe phải báo đã ra thì xe khác mới được cấp. Danh sách xe chưa báo ra được ghi xuống đĩa trước khi gửi quyền (`--state FILE`).
3. **Số phiên:** mỗi lần bật, xe mang một số phiên mới. Cùng mã nhưng khác số phiên (trùng mã, hoặc xe bị bật lại giữa giao cắt) thì máy chủ từ chối và báo động, tới khi có người kiểm tra tận nơi rồi bấm nút trên xe hoặc gõ `vericross clear`.

Lớp chịu lỗi bật sẵn ở `vericross edge`; đèn bật bằng `--lamp`.

**Máy chủ cả lưới mất điện.** Máy chủ lưới cũng ghi chỗ giữ của từng xe xuống đĩa trước mỗi bản tin. Mỗi hàng dưới đây là 6 lần chạy mạng xấu, máy chủ mất điện trung bình 20 giây một lần:

| Sơ đồ | Ghi sổ | Lượt xong | Lần mất điện | Hai xe trong một giao cắt | Chen cùng một đoạn |
|---|---|---|---|---|---|
| Hai vòng, 6 xe | có | 216/216 | 71 | **0** | **0** |
| | không | 216/216 | 67 | 4 | 10 |
| Một vòng dày, 8 xe | có | 288/288 | 136 | **0** | **0** |
| | không | 288/288 | 120 | 22 | 116 |

Thử lại: `vericross live-grid --restart-every 20` và thêm `--no-journal` để đối chứng.

### Ký gói tin

`vericross edge` và `vericross agv` nhận `--key-file khoa.txt` (từ 16 ký tự). Mỗi gói mang mã HMAC-SHA256 cắt còn 128 bit; gói giả hoặc bị sửa bị bỏ và AGV dừng trước vạch. Số thứ tự bắt đầu theo giờ máy nên gói ghi lại từ lần chạy trước không dùng lại được. Chữ ký không mã hóa nội dung và không chống được việc gây nhiễu làm mất mạng (khi đó xe dừng).

## Cài đặt và chạy

Cách nhanh nhất: Windows bấm đúp `chay-demo.bat`, macOS và Linux chạy `sh chay-demo.sh`, rồi chọn số trong danh sách. Cài tay:

```bash
pip install -e ".[dev,camera]"

vericross chaos           # thử phá: máy chủ khởi động lại, AGV chết máy, trùng mã xe, ba mức bảo vệ (khoảng 5 phút)
vericross chaos --camera-blind 1 --faults none breakdown   # camera không thấy gì
vericross dashboard       # bảng điều khiển trực tiếp, mở http://127.0.0.1:8080 (bản 3D ở /3d)
vericross camera demo     # trọn chuỗi camera, máy chủ biên, AGV
vericross prove           # 12 tính chất Z3 + ngưỡng thực tế (< 1 giây)
vericross trace           # chạy lại trên 121.563 mẫu trễ 5G đo thật
vericross live --lamp     # một giao cắt, có đèn cho xe nâng
vericross mc --trace      # kiểm chứng mô hình nhiều tác nhân, in phản ví dụ (khoảng 40 giây)
vericross deadlock --trace # nhiều giao cắt: kiểm chứng không bế tắc với ba luật
vericross live --compare  # chạy thật giao thức qua UDP, có gây nhiễu mạng và trọng tài
vericross live-grid --compare --forklift-every 30  # chạy thật cả lưới, có xe nâng, ba luật
vericross envelope --out duong_bao.png   # đường bao vận hành theo từng mạng
vericross simulate --mc 3 # quy ra đội xe, có Monte Carlo đối chiếu
vericross grid            # kiểm tra vét cạn 40,4 triệu trạng thái
vericross figures         # vẽ lại hình trong docs/figures
pytest -q                 # 123 kiểm thử
```

### Đo trễ mạng thật rồi đưa vào mô phỏng

```bash
# máy chủ (laptop nối dây, đóng vai máy chủ biên)
vericross measure server --port 9999
# máy khách (laptop dùng modem 5G, hoặc điện thoại chạy Python qua Termux)
vericross measure client --host <ip máy chủ> --count 20000 --rate 50 --out do_5g.csv
# chuyển thành hồ sơ mạng và mô phỏng bằng chính các mẫu đo được
vericross fit do_5g.csv --name "5G SA, HCMUT" --out 5g_hcmut.json
vericross simulate --profile 5g_hcmut.json
```

Không đồng bộ đồng hồ thì chỉ đo được khứ hồi; trễ một chiều được ước lượng bằng RTT/2. Nếu hai máy đồng bộ PTP hoặc GPS, thêm `--synced` khi chạy `fit`.

### Đo ngoài thực địa

`tools/do_tre.py` là bản đo không cần cài gì thêm (chỉ Python 3), chạy được trên điện thoại Android qua Termux, ghi cùng định dạng CSV. `docs/KICH-BAN-DO.md` hướng dẫn đặt máy chủ ở đâu, đo ở vị trí nào, ghi chép gì. Gộp các file đo thành báo cáo so sánh:

```bash
vericross report do_5g.csv do_4g.csv do_wifi.csv --names "5G SA" "4G" "Wi-Fi" --out bao_cao
```

Thư mục `bao_cao/` có bảng (trung vị, p99, p99,9, mất gói, xác suất trễ vượt g, quy ra đội xe cho cả hai thiết kế), nhận xét tự động và hai hình dùng thẳng cho slide.

### Chạy trên vi điều khiển

`c/vericross_lease.h` là bộ giám sát quyền đi viết bằng C99, header-only, chỉ dùng số nguyên, chạy được trên ESP32. `c/vericross_client.h` thêm bản tin, chữ ký, giám sát đồng hồ và bộ điều khiển đi hay dừng; mã này dùng chung cho xe ESP32 (`firmware/`, có hướng dẫn riêng) và chương trình `c/host_agv.c` trên máy tính. Bộ này cài đúng ba quy tắc đã chứng minh. `c/test_lease.c` thử ngẫu nhiên 2 triệu lượt (đồng hồ lệch đến 5%, trễ đến 500 ms mỗi chiều): không vi phạm, còn nhánh đối chứng bỏ bù lệch đồng hồ lộ ra hơn 2.000 vi phạm.

```bash
gcc -std=c99 -O2 -Wall -Wextra -Werror -o test_lease c/test_lease.c -lm && ./test_lease
```

Đổi thông số, ví dụ kho 500 AGV, khoảng đệm 150 ms, xuất JSON:

```bash
vericross simulate --agv 500 --per-hour 60 --hours 24 --g 150 --json
```

Demo chạy được ngay bằng cách mở `demo/index.html` trong trình duyệt: so sánh song song hai thiết kế, kể chuyện 5 bước, tua thời gian, biểu đồ phân bố trễ, thống kê 200.000 lượt, ước tính đội xe. Phím tắt: Space, B, N, 1 đến 4, S, mũi tên.

## Cấu trúc

```
src/vericross/   model.py (mô hình, giải tích, Monte Carlo, vét cạn)
                 proofs.py (chứng minh Z3), mc.py (kiểm chứng mô hình nhiều tác nhân), deadlock.py (vòng nhiều giao cắt), grid.py (lưới, luật Banker)
                 monitor.py (bộ giám sát quyền đi + giám sát lệch đồng hồ), envelope.py (đường bao), live.py (máy chủ biên + AGV qua UDP, trọng tài), live_grid.py (cả lưới)
                 trace.py, data/ (số đo 5G thật), lamp.py, den.html (đèn giao cắt), chaos.py (tiêm sự cố thiết bị), dashboard.py, dashboard.html (bảng điều khiển), xem3d.html, xem3d.js (bản 3D), camera.py (phát hiện vật, đường bao an toàn của camera), studio.py, studio.html (Camera Studio), models/ (YOLOX-Nano)
                 measure.py (đo trễ thật), report.py (báo cáo đo thực địa), figures.py, cli.py
tools/           do_tre.py (đo trễ không cần cài gì, chạy trên điện thoại), thu_video_that.py (thử bộ phát hiện trên video quay thật)
uppaal/          mô hình ô-tô-mát thời gian cho UPPAAL (sinh tự động) và hướng dẫn chạy
c/               vericross_lease.h (bộ giám sát C), vericross_client.h (toàn bộ phần AGV và đèn), host_agv.c, host_lamp.c (bản chạy trên máy tính), test_lease.c
firmware/        mã Arduino cho xe và đèn ESP32, hướng dẫn lắp
web/             mã nguồn trang 3D (three.js), đóng gói bằng esbuild
tests/           kiểm thử chứng minh, mô hình, dòng lệnh
demo/            index.html (GitHub Pages)
docs/            technical-note.md, figures/
.github/         ci.yml (kiểm thử, chứng minh Z3, kiểm chứng mô hình, bộ giám sát C), pages.yml (demo lên Pages)
```

## Giả định và giới hạn

- Thông số mạng: trung vị 5G công cộng suy từ ping khoảng 25 ms (VNNIC i-Speed, 01/2026); p99,9 của Wi-Fi 6 khi chuyển vùng theo đo đạc của Aalborg University; còn lại là giả định. Công cụ đo thực địa đã có (`tools/do_tre.py`, `docs/KICH-BAN-DO.md`) nhưng **đội chưa có số đo của mình ở Việt Nam**; số đo CICV5G là của nhóm khác, ngoài trời.
- Chứng minh giả định camera phát hiện đúng xe nâng trong tầm quan sát. Khối camera được đo khoảng cách trên **cảnh do máy tính dựng** và thử phát hiện vật trên sáu clip quay thật (286 khung có vật, 0 bỏ sót), chưa lắp ở kho thật, chưa thử với xe nâng thật; bộ phát hiện dễ bỏ sót vật gần trùng màu sàn, coi bóng đổ là vật, và chưa thử với đèn nháy. YOLOX không có lớp xe nâng. VeriCross là lớp an toàn bổ sung, không thay cảm biến an toàn gốc của AGV và chưa phải chức năng an toàn được chứng nhận.
- Kiểm chứng mô hình dùng thời gian rời rạc và bộ tham số nhỏ (tối đa 3 AGV một giao cắt; lưới 3 x 3). Kết quả thời gian liên tục đến từ công cụ đội tự viết, **chưa đối chiếu bằng UPPAAL**.
- Mệnh đề 7 (không bế tắc) cần lộ trình không đi lặp qua cùng một nút và mỗi xe vào từ nhánh riêng. Luật công bằng mới được đo, chưa có chứng minh về thời gian chờ tối đa.
- Hệ chạy thật dùng động học xe mô phỏng (software-in-the-loop). Giai đoạn tiếp theo: chạy qua 5G thật giữa hai máy (`vericross edge`, `vericross agv`), mô phỏng ROS 2/Gazebo với netem, nguyên mẫu ESP32. Phần `esp32_agv.ino`, `esp32_lamp.ino` chưa biên dịch bằng Arduino IDE, chưa chạy trên mạch thật.
- Đèn giao cắt chỉ bảo vệ khi người lái xe nâng tuân thủ. Đội chưa thử với người lái thật. Trang đèn trên điện thoại chỉ để thử; lắp thật cần đèn công nghiệp có mạch giám sát.

## Khai báo sử dụng AI

Đội dùng trợ lý AI (Claude) để tìm tài liệu, soạn thảo và viết phần lớn mã nguồn. Đội chịu trách nhiệm về nội dung.

## Giấy phép

MIT, xem [LICENSE](LICENSE). Trích dẫn: [CITATION.cff](CITATION.cff).
