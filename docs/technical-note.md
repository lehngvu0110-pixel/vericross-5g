# Ghi chú kỹ thuật VeriCross 5G

Tài liệu này trình bày mô hình, các định lý an toàn và chứng minh của giao thức "quyền đi có thời hạn" (lease). Mọi định lý dưới đây đều được kiểm tra lại bằng máy trong `src/vericross/proofs.py` (lệnh `vericross prove`) và được CI chạy lại mỗi lần đẩy mã.

## 1. Bài toán

Tại một giao cắt khuất tầm nhìn, AGV đi chung lối với xe nâng. Camera cố định quan sát đoạn lối khuất; máy chủ biên (MEC) cấp quyền đi cho AGV qua mạng không dây. Câu hỏi: thiết kế phía AGV thế nào để **không bao giờ** xảy ra va chạm, bất kể mạng trễ bao lâu?

### Giả định

- **A1 (camera bảo thủ).** Tại thời điểm cấp quyền, máy chủ biết một cận dưới $\hat t_h$ của thời điểm sớm nhất xe nâng có thể vào giao cắt: $\hat t_h \le t_h$. Nếu chưa thấy xe nâng thì $\hat t_h = t_{issue} + H$ với $H$ = tầm quan sát chia tốc độ tối đa.
- **A2 (độ trễ không âm, không giới hạn trên).** $D_u, D_e, D_d \ge 0$ tùy ý. Không giả định mạng tốt.
- **A3 (AGV tự biết vị trí).** AGV biết quãng đường của chính nó; dừng được trước vạch nếu bắt đầu phanh tại điểm quyết định.
- **A4 (đồng hồ).** Đồng hồ AGV có nhịp $r \in [1-\rho, 1+\rho]$ so với thời gian thực; không cần đồng bộ với máy chủ.
- **A5 (bản tin).** Bản tin có thể mất, trễ, lặp, đảo thứ tự. Mất bản tin chỉ làm AGV không có quyền và tự dừng.

## 2. Mô hình

Gốc thời gian $t_{req} = 0$ là lúc AGV gửi yêu cầu.

$$t_{issue} = D_u + D_e,\qquad t_{recv} = t_{issue} + D_d,\qquad T_L = \hat t_h - g - t_{issue}$$

$T_{dec}$: lúc AGV tới điểm quyết định; $T_{clear}$: lúc AGV ra khỏi giao cắt. AGV chỉ đi khi đã nhận quyền trước $T_{dec}$ và:

| Thiết kế | Điều kiện đi qua |
|---|---|
| N (tính từ lúc nhận) | $t_{recv} + T_L \ge T_{clear}$ |
| C (tính từ lúc gửi) | $0 + T_L \ge T_{clear}$ |
| C+ (có bù lệch đồng hồ) | $r\,T_{clear} \le (1-\rho)\,T_L$ |

**Va chạm** khi AGV đi qua và $T_{clear} > t_h$.

Thông số dùng trong số liệu: $v = 1{,}5$ m/s, $a = 0{,}75$ m/s², AGV gửi yêu cầu khi cách vạch 3 m, vùng giao cắt cộng thân xe 4 m, $g = 100$ ms. Khi đó $T_{dec} \approx 0{,}767$ s và $T_{clear} \approx 4{,}667$ s.

## 3. Các kết quả

### Định lý 1 (thiết kế C an toàn với mọi độ trễ)

Với mọi $D_u, D_e, D_d \ge 0$ và $g \ge 0$: nếu AGV đi qua theo thiết kế C thì không va chạm.

*Chứng minh.* Đi qua theo C nghĩa là $T_{clear} \le T_L = \hat t_h - g - D_u - D_e \le \hat t_h \le t_h$ (dùng A1). Va chạm cần $T_{clear} > t_h$, mâu thuẫn. ∎

Điểm mấu chốt: lúc gửi luôn sớm hơn lúc máy chủ cấp, nên thời hạn AGV tin luôn kết thúc sớm hơn thời hạn thật. Độ trễ chỉ làm AGV dừng thừa. (Z3: P1c, kết quả "chứng minh".)

### Mệnh đề 2 (thiết kế N phụ thuộc mạng, và ngưỡng chặt)

Theo N, $t_{recv} + T_L = \hat t_h - g + D_d$. Lấy $\hat t_h = t_h$:

- Nếu $D_d \le g$ thì N an toàn (cùng lập luận như Định lý 1). (Z3: P1b.)
- Nếu $D_d > g$ thì tồn tại kịch bản va chạm: chọn $t_h \in [\,T_{clear} - D_d + g,\ T_{clear})$. (Z3: P1a; ngưỡng tìm bằng tối ưu: $D_d > 100$ ms.)

Vậy an toàn của N dựa vào một giả định về mạng ($D_d \le g$) mà Wi-Fi khi chuyển vùng không bảo đảm.

### Định lý 3 (lệch đồng hồ)

**(a)** Thiết kế C không bù lệch có thể va chạm khi và chỉ khi tồn tại $r$ sao cho $(1-r)\,T_{clear} > g + D_u + D_e$. Trường hợp xấu nhất $r = 1-\rho$, $D_u = D_e = 0$ cho ngưỡng

$$\rho > \frac{g}{T_{clear}} = \frac{0{,}1}{4{,}667} \approx 2{,}14\%.$$

*Chứng minh.* C (đo bằng đồng hồ AGV) đi khi $r\,T_{clear} \le \hat t_h - g - D_u - D_e$. Va chạm cần $t_h < T_{clear}$; với $\hat t_h = t_h$ hai điều kiện cùng thỏa khi và chỉ khi $r\,T_{clear} + g + D_u + D_e < T_{clear}$. ∎ (Z3: P2a và ngưỡng 2,14%.)

**(b)** Thiết kế C+ an toàn với mọi $r \in [1-\rho, 1+\rho]$.

*Chứng minh.* $T_{clear} \le \frac{1-\rho}{r}\,T_L \le T_L \le t_h$ vì $r \ge 1-\rho$. ∎ (Z3: P2b, với mọi $\rho \le 5\%$.)

Đồng hồ thạch anh thường lệch cỡ phần triệu nên ít gặp lỗi này; nhưng vi điều khiển dùng dao động RC nội có thể lệch 1 đến 2%, rất gần ngưỡng.

### Định lý 4 (bản tin cũ)

Giả sử yêu cầu 1 gửi lúc $t_1$, yêu cầu 2 gửi lúc $t_2 > t_1$, và bản tin trả lời yêu cầu 1 đến sau $t_2$.

- Không gắn số thứ tự: AGV ghép bản tin 1 với mốc $t_2$, tin rằng hết hạn lúc $t_2 + T_{L1}$. Va chạm xảy ra được khi $t_2 - t_{issue,1} > g$. (Z3: P3a; ngưỡng 100 ms.)
- Gắn số thứ tự và tính từ đúng $t_1$: quay về Định lý 1, an toàn. (Z3: P3b.)

### Định lý 5 (hai AGV, loại trừ tuyệt đối)

Máy chủ cấp cho mỗi AGV một cửa sổ $[S, E]$ tính từ lúc cấp, sao cho cửa sổ của B bắt đầu sau khi cửa sổ của A kết thúc: $t_{issue,A} + E_A \le t_{issue,B} + S_B$. Nếu mỗi AGV vào giao cắt không sớm hơn $t_{recv} + S$ và ra không muộn hơn $t_{req} + E$ thì hai AGV không bao giờ cùng ở trong giao cắt.

*Chứng minh.* Vì $t_{req} \le t_{issue} \le t_{recv}$, khoảng chiếm giao cắt của mỗi AGV nằm trong $[t_{issue} + S,\ t_{issue} + E]$, và hai khoảng này rời nhau theo quy tắc của máy chủ. ∎ (Z3: P4b. Làm ngược lại, bắt đầu từ lúc gửi và kết thúc từ lúc nhận, thì có phản ví dụ P4a.)

Quy tắc dễ nhớ: **bắt đầu tính từ lúc nhận, kết thúc tính từ lúc gửi**; hướng nào cũng nghiêng về phía an toàn.

## 4. Phân tích xác suất ở quy mô đội xe

Cho $t_h \sim U[0, W]$ với $W = 10$ s. Theo Mệnh đề 2, N va chạm khi $t_h$ rơi vào một khoảng dài $(D_d - g)^+$, nên

$$P_{vi\ phạm}(N) \approx \frac{\mathbb E\big[(D_d - g)^+\big]}{W}.$$

Xấp xỉ này bỏ qua điều kiện bản tin phải đến trước $T_{dec}$, vốn gần như luôn thỏa với các mạng đang xét. Monte Carlo trực tiếp cho kết quả khớp trong khoảng sai số thống kê (xem `tests/test_model.py`).

Với thiết kế C, so với hệ lý tưởng không trễ, AGV mất một đoạn $D_u + D_e$ ở cuối thời hạn và phải dừng nếu bản tin đến sau $T_{dec}$:

$$P_{dừng\ thừa}(C) \approx \frac{\mathbb E[D_u + D_e]}{W} + P(D_u + D_e + D_d > T_{dec})\cdot P_{lý\ tưởng}.$$

Độ trễ một chiều được mô hình là lognormal khớp trung vị và phân vị 99,9% của từng mạng. Nguồn: trung vị 5G công cộng suy từ ping khoảng 25 ms (VNNIC i-Speed, 01/2026); p99,9 của Wi-Fi 6 khi chuyển vùng theo đo đạc của Aalborg University; các giá trị còn lại là giả định.

## 5. Kiểm chứng mô hình nhiều tác nhân

Các định lý ở mục 3 xét từng lượt. Để kiểm tra cả hệ, `src/vericross/mc.py` xây một mô hình thời gian rời rạc gồm hai AGV cùng tới một giao cắt, xe nâng xuất hiện ở bất kỳ nhịp nào (lần lượt, không giới hạn số chiếc), máy chủ biên xếp lịch cửa sổ quyền đi, và một mạng không tin cậy: mỗi bản tin trễ 1 đến 3 nhịp, có thể mất, có thể đến hai lần, có thể đảo thứ tự. AGV còn có thể bị dừng, xin lại quyền theo chu kỳ, và khởi động lại từ vạch dừng.

Mọi thời điểm được lưu tương đối so với nhịp hiện tại và số thứ tự bản tin được lưu tương đối (mới hay cũ), nên không gian trạng thái hữu hạn và việc duyệt vét cạn cho kết quả đúng với **mọi thời điểm**, không chỉ trong một khoảng thời gian giới hạn. Lệnh `vericross mc` chạy sáu cấu hình gốc dưới đây, cùng các cấu hình ba AGV, sự cố thiết bị (mục 6.6) và đèn giao cắt (mục 6.7):

| Cấu hình | Kết quả | Ý nghĩa |
|---|---|---|
| VeriCross, máy chủ chừa khoảng khứ hồi | an toàn | không có trạng thái nào có hai AGV, hay AGV và xe nâng, cùng trong giao cắt |
| VeriCross, máy chủ cấp cửa sổ sát | an toàn | an toàn của VeriCross không phụ thuộc cách máy chủ cấp cửa sổ |
| Ngây thơ, cửa sổ sát | có phản ví dụ | B xin quyền khi A còn trong giao cắt, tính bắt đầu từ lúc gửi nên vào sớm |
| Không kiểm tra số thứ tự | có phản ví dụ | A ghép quyền cũ với yêu cầu mới, cửa sổ bị kéo dài, B vào khi A chưa ra |
| Không mất gói, một xe nâng | không chờ mãi | không có vòng lặp; cả hai AGV qua trong tối đa 58 nhịp |
| Chu kỳ gửi lại 3 nhịp < khứ hồi 6 nhịp | có vòng chờ mãi | quyền luôn về sau khi AGV đã gửi yêu cầu mới nên bị bỏ qua |

Mỗi phản ví dụ được lưu cả dạng có cấu trúc (`Result.steps`) và xuất bằng `vericross mc --export`. Duyệt theo chiều rộng nên đây là đường đi ngắn nhất; thứ tự duyệt được cố định nên vòng chờ mãi lặp lại giống hệt giữa các lần chạy. Trang demo vẽ lại đúng các trạng thái này.

Mô hình tổng quát cho $N$ AGV. Vì các AGV giống hệt nhau, hai trạng thái chỉ khác nhau ở tên xe được gộp làm một (rút gọn đối xứng), giảm không gian trạng thái khoảng một nửa với hai xe; phản ví dụ được dựng lại với tên cố định. Với ba AGV (trễ tối đa 1 nhịp, mất và lặp gói, xe nâng không giới hạn): VeriCross an toàn với 58.046 trạng thái, và với máy chủ cấp cửa sổ sát là 324.908 trạng thái; khi không mất gói, cả ba xe qua trong tối đa 56 nhịp; thiết kế ngây thơ có phản ví dụ.

### Ba ràng buộc để AGV không chờ mãi

Bộ kiểm chứng tìm ra ba điều kiện cần cho tính sống (liveness), bổ sung cho các định lý an toàn:

1. **Chu kỳ gửi lại dài hơn khứ hồi tối đa** ($T_{retry} > RTT_{max}$). Nếu không, quyền cho yêu cầu cũ luôn về sau khi AGV đã gửi yêu cầu mới, và quy tắc số thứ tự (vốn cần cho an toàn) khiến AGV bỏ qua nó mãi.
2. **Cửa sổ xin từ vạch dừng đủ cho một vòng khứ hồi cộng thời gian qua giao cắt**, và khi phải xếp sau xe khác, máy chủ chừa thêm một khoảng khứ hồi. Lý do: AGV tính hạn bảo thủ từ lúc gửi nên mất đúng một đoạn bằng độ trễ.
3. **Tầm quan sát của camera bao được cửa sổ đó**: $H \ge RTT_{max} + T_{qua\ giao\ cắt}$. Với thông số mẫu, $H = 5{,}6$ s, khởi động từ vạch dừng qua 4 m với gia tốc 0,75 m/s² mất khoảng 3,3 s, và $RTT_{max}$ cỡ 0,6 s trên Wi-Fi chuyển vùng: điều kiện thỏa.

An toàn và tính sống kéo theo hai chiều ngược nhau: quy tắc bảo thủ làm hệ an toàn với mọi độ trễ, còn ba ràng buộc trên bảo đảm sự bảo thủ đó không biến thành chờ mãi.

## 6. Bộ giám sát quyền đi và đo trễ thật

- `src/vericross/monitor.py` và `c/vericross_lease.h` cài đúng ba quy tắc. Cửa sổ theo đồng hồ cục bộ là $[\,t_{recv} + (1+\rho)S,\ t_{req} + (1-\rho)E\,]$. Bản C chỉ dùng số nguyên micro giây, làm tròn theo hướng an toàn, chạy được trên ESP32. `c/test_lease.c` thử ngẫu nhiên 2 triệu lượt với độ lệch đồng hồ đến 5% và độ trễ đến 500 ms mỗi chiều: không vi phạm; nhánh đối chứng bỏ bù lệch đồng hồ lộ ra hơn 2.000 vi phạm, chứng tỏ phép thử đủ nhạy.
- `vericross measure` đo khứ hồi bằng UDP có dấu thời gian; `vericross fit` chuyển số đo thành hồ sơ mạng (trung vị, p99,9, tỷ lệ mất gói, kèm toàn bộ mẫu); `vericross simulate --profile` dùng chính các mẫu đó (lấy mẫu lại) thay cho phân bố giả định. Không đồng bộ đồng hồ thì trễ một chiều được ước lượng bằng RTT/2.

### 6.1 Hệ thống chạy thật (software-in-the-loop)

`src/vericross/live.py` chạy đúng giao thức trên socket UDP. Máy chủ biên giữ hai bất biến:

1. Cửa sổ của các AGV khác nhau và cửa sổ xe nâng không chồng nhau (cách nhau ít nhất $g$).
2. Mọi cửa sổ cấp lúc $t$ kết thúc trước $t + H$, với $H$ là tầm camera. Xe nâng vào giao cắt lúc $T$ thì camera đã thấy từ $T - H$, nên mọi cửa sổ cấp sau lúc đó đều biết đến nó, còn mọi cửa sổ cấp trước lúc đó đều kết thúc trước $T$.

AGV dùng `LeaseMonitor` và chỉ ở trong giao cắt khi cả khoảng chiếm chỗ nằm trong cửa sổ đã quy đổi về đồng hồ của mình. Theo Định lý 1, 3, 4, cửa sổ đó nằm trong khoảng máy chủ đã giữ, nên hai bất biến trên kéo theo không có va chạm, bất kể trễ, mất gói, lặp gói, đảo thứ tự hay bộ lập lịch của hệ điều hành chạy trễ. Động học xe được tính theo công thức đóng (không tích phân từng bước), nên độ trễ của vòng lặp sự kiện không làm sai thời điểm xe vào và ra.

Trọng tài ghi khoảng chiếm giao cắt của mọi xe theo một đồng hồ chung và đếm cặp chồng nhau. Kết quả một lần chạy kịch bản khắc nghiệt (máy chủ chỉ chừa 0,1 s, gói hay kẹt 0,45 đến 0,9 s, xe nâng dày): VeriCross 0 va chạm sau 60 lượt và 236 xe nâng; thiết kế N có va chạm. Kiểm thử `test_live.py` lặp lại phép so sánh này mỗi lần CI chạy.

Hệ thống này không thay cho chứng minh: nó cho thấy bản cài đặt thật (socket, bộ đếm thời gian, xử lý bản tin) giữ được tính chất đã chứng minh, và đo được cái giá (số lần dừng, thời gian chờ) trên từng hồ sơ mạng.

### 6.2 Giám sát giả định lệch đồng hồ

Định lý 3 giả định $|\varepsilon| \le \rho$. Giả định này kiểm tra được lúc chạy. Máy chủ gắn dấu thời gian $T$ (đồng hồ máy chủ) vào mỗi bản tin trả lời. Với bản tin gửi lúc $q$ và nhận lúc $r$ (đồng hồ AGV), sự kiện gắn dấu $T$ xảy ra trong $[q, r]$ theo đồng hồ AGV. Với hai quan sát $i < j$ và đồng hồ AGV chạy $(1+\varepsilon)$ lần đồng hồ máy chủ:

$$\frac{q_j - r_i}{T_j - T_i} \;\le\; 1 + \varepsilon \;\le\; \frac{r_j - q_i}{T_j - T_i}.$$

Đây là khoảng chắc chắn, chỉ cần $\varepsilon$ không đổi trong khoảng quan sát; độ rộng giảm theo $2\,\mathrm{RTT}/(T_j - T_i)$, nên sau 15 giây hiệu chuẩn với RTT cỡ trăm mili giây đã đủ phân biệt 8 % với 5 %. Khi cả khoảng nằm ngoài $[1-\rho, 1+\rho]$, giả định đã bị vi phạm có bằng chứng. AGV khi đó dùng cận trên chắc chắn $\max(\text{hi} - 1, 1 - \text{lo})$ làm $\rho$ mới (vẫn đúng Định lý 3 vì $\rho$ mới chắc chắn lớn hơn $|\varepsilon|$), hoặc vào chế độ an toàn nếu ngay cả cận dưới đã vượt $\rho_{\max}$. Giới hạn: bộ giám sát không bảo vệ được khoảng thời gian trước khi đủ dữ liệu, nên AGV chưa chạy lượt nào trước khi hiệu chuẩn xong; và nếu độ lệch thay đổi đột ngột giữa chừng, chỉ phát hiện được sau khi có thêm quan sát.

### 6.3 Đường bao vận hành

Với tốc độ $v$ và khoảng cách gửi yêu cầu $s$: khả thi khi $s > s_{dec}(v)$ (kịp phanh) và $(T_{clear} + g)/(1 - \rho) \le H$ với $H$ = tầm camera chia tốc độ xe nâng (cửa sổ nằm trong tầm camera). Xác suất dừng thừa là $P(\mathrm{RTT} > t_{dec})$, tính từ phân bố trễ (giả định hoặc đo thật). Giao cắt bị giữ chỗ $(T_{clear} + g)/(1-\rho)$ mỗi lượt nên công suất tối đa là nghịch đảo của đại lượng này. `vericross envelope` chọn điểm khả thi có dừng thừa không vượt mục tiêu và thời gian giữ chỗ ngắn nhất. Đây là đường bao vận hành mà Mẫu 02 nêu ở mục "Điểm mới".

### 6.4 Từ khung hình tới cửa sổ quyền đi

Gọi $d$ là khoảng cách đo được từ vật gần nhất tới mép giao cắt ở khung hình chụp lúc $t_0$, $\delta(d) = 0{,}4 + 0{,}04\,d$ (m) là cận sai số, $R$ là tầm đã kiểm tra (không thấy gì thì lấy $d = R$). Máy chủ dùng

$$T_{cam} = t_0 + \frac{\max(0,\ d - \delta(d))}{v_{max}}$$

thay cho $t + H$ trong bất biến 2 của mục 6.1.

**Mệnh đề 8.** Giả sử (i) mọi vật trong tầm $R$ được phát hiện, (ii) khoảng cách thật không nhỏ hơn $d - \delta(d)$, (iii) không vật nào nhanh hơn $v_{max}$. Khi đó không vật nào ở trong giao cắt trước $T_{cam}$, nên mọi quyền kết thúc trước $T_{cam}$ đều không chồng với vật.

*Chứng minh.* Vật trong tầm cách mép giao cắt ít nhất $d - \delta(d)$ theo (i), (ii) và cách chọn $d$ nhỏ nhất. Vật ngoài tầm cách ít nhất $R \ge d$. Theo (iii), quãng đó cần ít nhất $(d - \delta(d))/v_{max}$ giây kể từ $t_0$. $\square$

Mệnh đề không cần biết vật đang đi hướng nào hay nhanh chậm ra sao. Cái giá là năng suất: với $R = 14$ m, $v_{max} = 2$ m/s, một lối trống chỉ cho cửa sổ tối đa 6,5 giây, vừa đủ một lượt AGV (khoảng 6 giây); có vật bất kỳ trong tầm là phải chờ. Giả thiết (i) và (ii) thuộc về cảm biến, chỉ kiểm được bằng đo: `vericross camera eval` đếm số khung vi phạm trên cảnh dựng sẵn có đáp án. Tuổi khung hình được trừ thêm (`delay`), khung quá 0,5 giây bị coi là mất camera.

Cảnh dựng sẵn từng cho thấy hai lỗi trong bản đầu: so sánh trên ảnh xám làm mất vật màu cam trên sàn xám khi thiếu sáng, và góc camera không phủ chính giao cắt nên vật đã vào trong thì không còn thấy. Bản hiện tại so từng kênh màu và bắt buộc camera thấy cả giao cắt.

Video quay thật cho thấy lỗi thứ ba mà cảnh dựng không có: camera xê dịch vài pixel làm hoa văn sàn thành "vật". Bộ phát hiện ước lượng phép dời, xoay, co giãn từ các điểm mốc trên nền (Lucas-Kanade, RANSAC), đưa khung hình về vị trí nền, rồi chỉ tính phần vượt ra ngoài khoảng [min, max] của nền trong lân cận 1 px. Lệch quá 2 % bề rộng ảnh thì khóa. Kết quả trên sáu clip ở README: 286 khung có vật, 0 bỏ sót; báo giả giảm từ 60 xuống 27 trên 118 khung trống, thêm 10 khung bị khóa vì xê dịch.

### 6.5 Ký gói tin

Định lý 1 đến 5 giả định bản tin nhận được là do máy chủ gửi. Gói giả mang $E$ lớn sẽ phá giả định này. Với khóa chung, mỗi gói mang HMAC-SHA256 cắt còn 128 bit. Chống phát lại dựa vào Định lý 4 (quyền gắn với số thứ tự yêu cầu): số thứ tự bắt đầu từ đồng hồ máy tính bằng mili giây, nên không trùng với lần chạy trước nếu đồng hồ không bị chỉnh lùi.

### 6.6 Sự cố thiết bị

Định lý 1 đến 5 giả định máy chủ không quên quyền đã cấp và AGV ra khỏi giao cắt trước khi quyền hết hạn. Cả hai giả định sai khi máy chủ khởi động lại hoặc AGV chết máy.

**Mệnh đề 9 (khởi động lại).** Gọi $W$ là độ dài tối đa của cửa sổ tính từ lúc cấp ($W = H$, hoặc $R / v_{max}$ khi dùng camera). Máy chủ tắt lúc $t_c$, chạy lại lúc $t_b \ge t_c$ và không cấp quyền bắt đầu trước $t_b + W$. Khi đó không cửa sổ mới nào chồng cửa sổ cũ.

*Chứng minh.* Mọi cửa sổ cũ cấp lúc $t \le t_c$ nên kết thúc không muộn hơn $t_c + W \le t_b + W$. $\square$

Bản cài đặt cộng thêm thời gian xe nâng chiếm giao cắt, để cả xe nâng đã báo trước lúc tắt cũng đã ra. Bộ kiểm chứng (thời gian rời rạc, khởi động lại ở bất kỳ nhịp nào, không giới hạn số lần) tìm ra va chạm khi khoảng chờ từ 7 nhịp trở xuống và xác nhận an toàn từ 8 nhịp; bản thiết kế dùng $W = 13$ nhịp.

**Mệnh đề 10 (chết máy).** Máy chủ giữ danh sách $L$ trên đĩa gồm các xe đã được cấp quyền mà chưa báo đã ra, ghi trước khi gửi quyền, và chỉ cấp cho xe $i$ khi $L \setminus \{i\} = \emptyset$. Xe chỉ bị xóa khỏi $L$ khi (a) chính phiên đó báo đã ra với số thứ tự không nhỏ hơn quyền đang giữ, (b) chính phiên đó gửi yêu cầu mới, hoặc (c) có người xác nhận tại chỗ. Khi đó hai AGV không bao giờ cùng ở trong giao cắt, dù một xe nằm lại bao lâu và máy chủ khởi động lại bao nhiêu lần.

*Chứng minh.* Xe $j$ chỉ vào giao cắt khi giữ quyền của yêu cầu mới nhất, mà quyền đó đã được ghi vào $L$ trước khi gửi. Trong lúc $j$ ở bên trong, (a) chưa xảy ra vì xe chỉ báo sau khi ra; bản báo cũ mang số thứ tự nhỏ hơn nên bị bỏ. (b) chưa xảy ra vì xe chỉ gửi yêu cầu khi còn ở ngoài; yêu cầu cũ đến muộn có số thứ tự nhỏ hơn số lớn nhất đã nhận nên bị bỏ. (c) theo giả thiết người xác nhận đúng. Vậy $j \in L$ suốt lúc ở trong, nên không xe nào khác được cấp quyền; quyền đã cấp cho xe khác trước đó cũng không còn vì khi cấp cho $j$ thì $L \setminus \{j\} = \emptyset$. $\square$

Hai xe trùng mã là trường hợp hai phiên khác nhau cùng mang một mã: phiên thứ hai bị từ chối chừng nào phiên thứ nhất còn trong $L$. Mệnh đề 10 thay cho cách xếp hàng theo thời gian giữa các AGV, nhưng không thay được quyền có thời hạn: xe nâng không báo gì cho máy chủ, nên chỉ có thời hạn mới bảo vệ được khỏi xe nâng.

Kiểm chứng mô hình: `stall_confirm` (chết máy lâu tùy ý, khởi động lại bất kỳ lúc nào) an toàn với 9.645 trạng thái; `confirm_forks` (thêm xe nâng) an toàn với 72.625 trạng thái; `confirm_live` không có vòng chờ mãi. Hai cấu hình chưa vá đều có phản ví dụ.

### 6.7 Đèn giao cắt cho xe nâng

Mệnh đề 10 bảo vệ AGV khỏi AGV, nhưng xe nâng do người lái, không xin quyền: nếu một AGV chết máy trong giao cắt thì xe nâng vẫn có thể đâm vào. Cách xử lý là biến cái đèn tại giao cắt thành một khách của giao thức (`lamp.py`).

Đèn hỏi máy chủ liên tục, mỗi câu hỏi có số thứ tự. Máy chủ trả lời $D$: "trong $D$ giây kể từ lúc trả lời, không AGV nào được vào giao cắt", và ghi nhớ mốc $L = t_{\text{trả lời}} + D$: mọi cửa sổ AGV cấp sau đó phải bắt đầu sau $L$. Máy chủ chỉ hứa khi $D$ không chạm cửa sổ AGV nào đã cấp, và không hứa gì khi còn AGV chưa báo đã ra, hoặc trong thời gian chờ sau khi khởi động. Gọi $T_f$ là thời gian một xe nâng cần để ra khỏi giao cắt kể từ lúc qua vạch. Đèn xanh từ lúc nhận trả lời tới khi đồng hồ của đèn đi được $(1-\rho)(D - T_f)$ kể từ lúc **gửi câu hỏi**; ngoài khoảng đó đèn đỏ.

**Mệnh đề 11.** Giả sử đồng hồ đèn lệch không quá $\rho$, người lái chỉ qua vạch khi đèn xanh và ra khỏi giao cắt trong $T_f$ giây, AGV tuân theo Mệnh đề 10. Khi đó xe nâng và AGV không bao giờ cùng ở trong giao cắt, với mọi độ trễ, mất, lặp, đảo thứ tự gói, kể cả khi AGV chết máy, máy chủ khởi động lại, hoặc camera không thấy xe nâng.

*Chứng minh.* Lấy câu hỏi gửi lúc $t_s$, máy chủ trả lời lúc $t_a \ge t_s$ với $D$, xe nâng qua vạch lúc $t_g$ khi đèn xanh nhờ câu trả lời này. Đồng hồ đèn chạy nhanh ít nhất $(1-\rho)$ lần giờ thật, nên $t_g - t_s \le D - T_f$, và xe nâng ở trong giao cắt trong khoảng $[t_g, t_g + T_f]$ với $t_a \le t_g$ (đèn chỉ xanh sau khi nhận trả lời) và $t_g + T_f \le t_s + D \le t_a + D = L$. Trong $[t_a, L]$ không có AGV nào ở trong: AGV đang ở trong lúc $t_a$ thì chưa báo đã ra, nên máy chủ đã không hứa; AGV có cửa sổ cấp trước $t_a$ thì cửa sổ đó bắt đầu sau $L$ theo cách chọn $D$; cửa sổ cấp sau $t_a$ bắt đầu sau $L$. Nếu máy chủ khởi động lại trong khoảng này, nó không cấp quyền trong thời gian chờ, dài hơn $D$ tối đa. $\square$

Ba chi tiết đáng chú ý. (a) Đèn mặc định đỏ nên mọi kiểu hỏng (mất mạng, máy chủ tắt, trình duyệt treo) đều dẫn tới đỏ. (b) Camera thấy xe nâng từ xa thì máy chủ tự bật xanh trước khi xe tới; camera bỏ sót thì người lái dừng ở đèn đỏ và bấm nút, nên đèn là lớp bảo vệ độc lập với camera. (c) Nút bị kẹt không làm AGV chờ mãi: khi camera không thấy ai mà nút vẫn bấm quá 20 giây và có AGV đang đợi, máy chủ nhường AGV một lượt.

Kiểm chứng: Z3 chứng minh phép tính trên với mọi giá trị thực (P5c) và cho phản ví dụ khi đèn đếm từ lúc nhận (P5a) hoặc không bù lệch đồng hồ (P5b). `vericross mc` với camera **mù hoàn toàn**, xe nâng tới liên tiếp không giới hạn, AGV chết máy lâu tùy ý, máy chủ khởi động lại bất kỳ lúc nào: an toàn, 18.359 trạng thái với một AGV và 77.479 trạng thái với hai AGV (`--all`); trong đó 7.501 trạng thái có xe nâng ở trong giao cắt, tức phép thử không rỗng. Hai cấu hình đối chứng (đếm từ lúc nhận; không chờ báo đã ra) đều có va chạm. Giả thiết yếu nhất là người lái tuân thủ đèn; máy chủ không kiểm soát được điều đó.

### 6.8 Máy chủ cả lưới mất điện

Ở mức cả lưới, chỗ giữ của mỗi xe chỉ được trả khi xe báo đã qua, nên tập chỗ giữ không phụ thuộc thời gian. Máy chủ ghi tập này cùng chuỗi chứng kiến Banker xuống đĩa trước mỗi bản tin cấp quyền và mỗi bản tin xác nhận. Sau khi bật lại, nó đọc đúng trạng thái đó: xe nào đang giữ nút nào vẫn còn nguyên, chuỗi chứng kiến vẫn hợp lệ, nên cả loại trừ lẫn tính không bế tắc được giữ. Xe nâng và lời hứa cho đèn thì không ghi, nên máy chủ chờ hết tầm camera cộng thời gian xe nâng ở trong giao cắt rồi mới cấp.

### 6.9 Số đo 5G thật

`vericross trace` thay phân bố giả định bằng 121.563 mẫu khứ hồi đo trên xe chạy thật qua mạng 5G công cộng (n78) và 5G riêng (n8), lấy từ bộ dữ liệu CICV5G [Zhang và cộng sự, *Scientific Data* 13, 878, 2026, doi:10.1038/s41597-026-07239-7, dữ liệu CC BY 4.0]. Hai điều rút ra:

1. Đuôi trễ thật nặng hơn giả định cũ. Hồ sơ "5G SA công cộng" giả định p99,9 một chiều 60 ms; số đo n78 trên đường đô thị cho p99,9 khứ hồi 209 ms, lớn nhất 694 ms. Vì vậy thiết kế N vi phạm nhiều hơn dự báo cũ: khoảng 19 lần mỗi năm cho đội 200 AGV thay vì 0,1.
2. Trễ đến theo cụm: cả chuỗi gói liên tiếp cùng chậm. Ở rìa vùng phủ, bản tin MQTT chờ kết nối lại nên có gói tới sau 34 giây. Đây là thử thách tự nhiên cho phát biểu "an toàn với mọi độ trễ".

Mỗi mẫu được ghép với 200 thời điểm xe nâng tới (24,3 triệu lượt). Bộ dữ liệu chỉ có khứ hồi nên ta chia đôi cho hai chiều; cách chia chỉ ảnh hưởng số vi phạm của thiết kế N và số lần dừng, không ảnh hưởng tính an toàn của VeriCross. Dữ liệu đo ngoài trời ở Thượng Hải, không phải trong kho ở Việt Nam, nên không thay được việc đo tại chỗ.

## 7. Nhiều giao cắt: không bế tắc

Kiểm chứng tách hai tầng. Tầng thời gian (mục 3 đến 6) cho kết quả: mỗi quyền đi là loại trừ tuyệt đối và AGV chỉ ở trong giao cắt khi đang giữ quyền. Tầng mạng đường coi quyền đi như một khóa loại trừ trên giao cắt và hỏi về bế tắc: một trạng thái mà còn xe chưa ra nhưng không xe nào di chuyển được.

Sơ đồ: vòng một chiều $k$ giao cắt $X_0..X_{k-1}$, đoạn vòng $R_i$ giữa $X_i$ và $X_{i+1}$ chứa được $c$ xe, tổng sức chứa vòng $C = kc$. Xe đi vòng vào từ nhánh trước một giao cắt, qua một số giao cắt rồi rẽ ra; xe cắt ngang chỉ qua một giao cắt. Ba luật cấp quyền: (G) chỉ loại trừ; (X) thêm luật không chặn hộp: chỉ cấp khi nút phía sau giao cắt còn chỗ, và giữ chỗ đó; (A) thêm luật vào vòng: xe từ nhánh chỉ được vào vòng khi số xe đang trên vòng (kể cả xe đang trong giao cắt hướng vào vòng) nhỏ hơn $C - 1$.

`vericross deadlock` cho thấy mỗi luật (G), (X) riêng lẻ đều có sơ đồ bế tắc, còn (A) không bế tắc trên các sơ đồ mẫu và 80 sơ đồ ngẫu nhiên dày xe.

**Mệnh đề 6.** Với luật (A), trên vòng một chiều, không có bế tắc.

*Chứng minh.* Xét một trạng thái còn xe chưa ra. (i) Nếu có xe đang trong giao cắt: chỗ ở nút phía sau đã được giữ cho nó khi cấp quyền, nên nó luôn ra được. (ii) Nếu không có xe nào trong giao cắt và có xe trên vòng: số xe trên vòng không quá $C - 1$, nên có một đoạn $R_j$ còn chỗ. Đi ngược chiều vòng từ $R_j$, gặp đoạn khác rỗng đầu tiên $R_m$; đoạn ngay sau nó ($R_{m+1}$) còn chỗ (rỗng, hoặc chính là $R_j$). Xe đầu $R_m$ hoặc rẽ ra ở $X_{m+1}$ (nút sau là lối ra, luôn còn chỗ), hoặc đi tiếp vào $R_{m+1}$; cả hai trường hợp giao cắt $X_{m+1}$ trống và nút phía sau còn chỗ, nên được cấp quyền. (iii) Nếu vòng rỗng và không xe nào trong giao cắt: mọi xe đang ở nhánh vào; số xe trên vòng là 0, nhỏ hơn $C - 1$ khi $C \ge 2$, giao cắt trống, đoạn phía sau rỗng, nên xe đi được. Xe cắt ngang luôn đi được khi giao cắt trống vì lối ra không giới hạn. Vậy luôn có xe di chuyển được. ∎

Mệnh đề này cần $C \ge 2$ và lộ trình một chiều trên một vòng.

### 7.1 Sơ đồ bất kỳ: luật Banker

Kho thật là lưới đường một chiều với nhiều chu trình chồng nhau; luật giữ một chỗ trống không còn đủ vì một đoạn có thể thuộc nhiều chu trình. Luật tổng quát dựa trên thuật toán Banker của Dijkstra. Gọi một trạng thái là **an toàn** nếu có một thứ tự các xe sao cho từng xe, lần lượt và một mình (các xe chưa đến lượt đứng yên), chạy được hết phần lộ trình còn lại ra ngoài. Máy chủ biên chỉ cho một xe đi thêm một bước (vào giao cắt hoặc vào đoạn tiếp theo) khi trạng thái sau bước đó an toàn.

Kiểm tra an toàn làm tham lam: lặp lại việc chọn một xe bất kỳ chạy được một mình rồi bỏ nó ra. Bỏ một xe chỉ giải phóng chỗ, nên nếu có thứ tự hợp lệ thì cách chọn tham lam cũng tìm ra; chi phí $O(N^2 L)$ với $N$ xe và lộ trình dài $L$, đủ nhanh cho mỗi lần cấp quyền.

**Mệnh đề 7.** Với mọi sơ đồ (đồ thị có hướng các giao cắt và đoạn, mỗi nút một sức chứa, giao cắt sức chứa 1), mọi tập lộ trình không lặp nút, mỗi xe vào từ nhánh riêng, luật Banker không có bế tắc.

*Chứng minh.* Trạng thái đầu an toàn: mỗi xe đứng ở nhánh vào riêng, không nằm trên lộ trình xe khác, nên nếu lộ trình của từng xe trống thì xe đó chạy hết một mình; trạng thái đầu chưa có xe nào trên sơ đồ nên đúng. Luật chỉ cho đi tới trạng thái an toàn, nên mọi trạng thái đạt được đều an toàn. Xét trạng thái an toàn còn xe chưa ra, với thứ tự chứng kiến $i_1, i_2, \dots$. Vì $i_1$ chạy được một mình, nút kế tiếp của nó còn chỗ. Sau khi $i_1$ đi một bước, cùng thứ tự đó vẫn chứng kiến an toàn: phần lộ trình còn lại của $i_1$ không đổi chỗ trống (nó chỉ rời một nút), và sau khi $i_1$ ra hết, chỗ chiếm giống hệt như trước. Vậy bước đó được phép, tức luôn có xe di chuyển được. ∎

Bộ kiểm chứng (`grid.py`) xác nhận trên lưới 3 x 3 có hai chu trình chung giao cắt: luật chỉ loại trừ và luật không chặn hộp đều có lưới bế tắc, luật Banker (có hoặc không kèm luật không chặn hộp) không bế tắc trên mọi lưới đã thử. Phần kèm luật không chặn hộp chỉ được kiểm bằng duyệt vét cạn, chưa có chứng minh tổng quát. Mệnh đề 7 bảo đảm không bế tắc, không bảo đảm công bằng: một xe vẫn có thể bị ưu tiên sau mãi nếu máy chủ luôn chọn xe khác; xếp hàng theo thời gian đến (FIFO) là việc của giai đoạn sau.

**Banker+.** Kiểm tra tuần tự là điều kiện đủ của an toàn, không phải điều kiện cần. Banker+ nới ra: trạng thái an toàn nếu tìm được bất kỳ chuỗi di chuyển hợp lệ nào (các xe đi xen kẽ) đưa mọi xe ra hết; tìm theo chiều sâu có nhớ, trong bộ kiểm chứng tìm đến hết, ở máy chủ có ngân sách trạng thái. Chỉ giới hạn ngân sách thì chứng minh hỏng, vì phép tìm có thể bỏ sót và từ chối cả bước hợp lệ. Vì vậy máy chủ lưu chuỗi chứng kiến $w$ của trạng thái hiện tại và cho phép bước đầu của $w$ khi ngân sách hết. Bất biến: $w$ luôn đưa mọi xe ra hết. (a) Bước được cấp theo phép tìm mới thay $w$ bằng chuỗi mới. (b) Bước đầu của $w$ được cấp thì phần còn lại của $w$ là chứng kiến. (c) Xe mới vào nhánh riêng không chặn ai, nên thêm lộ trình của nó vào cuối $w$. (d) Xe bỏ quyền chưa dùng thì chỗ phía sau vừa trả còn trống và đoạn nó đang đứng chưa giao cho ai, nên đặt lại bước đó vào đầu $w$. Do $w$ khác rỗng khi còn xe chưa ra, luôn có một bước được phép, và Mệnh đề 7 đúng cho Banker+ với mọi ngân sách (kiểm thử chạy cả với ngân sách 0). Trên bộ kiểm chứng, Banker+ chỉ chặn đúng các trạng thái dẫn tới bế tắc ở hai sơ đồ đã thử (sơ đồ hai vòng: 301.600 trạng thái, bằng luật chỉ loại trừ; sơ đồ 8 xe dày: 971.072 trên 971.328).

### 7.2 Luật Banker trong hệ chạy thật

`live_grid.py` đưa luật vào máy chủ biên chạy qua UDP. Mỗi xe ứng với một tập nút đang giữ: đoạn đang đứng; khi được cấp quyền qua giao cắt X thì thêm X và nút phía sau. Máy chủ chỉ giải phóng khi nhận báo "đã qua" (xe gửi lại đến khi có xác nhận), hoặc khi chính xe gửi yêu cầu mới, tức xe đã bỏ quyền cũ (số thứ tự bảo đảm quyền cũ đến muộn bị bỏ). Vì vậy tập nút máy chủ ghi nhận luôn chứa vị trí thật của xe, dù gói tin trễ hay mất: an toàn của giao cắt và đoạn không phụ thuộc mạng. Kiểm tra an toàn kiểu Banker chạy trên tập nút đang giữ (mỗi xe không bị chính nút mình giữ chặn). Cửa sổ thời gian của từng quyền vẫn theo VeriCross nên xe chỉ ở trong giao cắt khi quyền còn hiệu lực. Trọng tài đếm chồng lấn trên từng nút; trên ba sơ đồ, mạng xấu, luật Banker 0 va chạm, 0 kẹt cứng, còn luật không chặn hộp kẹt cứng thật ở hai sơ đồ có bế tắc, đúng như bộ kiểm chứng dự báo. Trong phép kiểm tra an toàn ở máy chủ, giao cắt được coi là điểm đi qua tức thời: xe đã có quyền và đã giữ chỗ đoạn phía sau luôn qua được mà không cần ai nhường, nên được coi như đã ở đoạn phía sau. Cách nhìn này bỏ được phần thận trọng thừa của bản trước (v0.9 đo được giảm khoảng 18 % công suất ở sơ đồ hai vòng; nay Banker giảm khoảng 7 %, Banker+ dưới 1 %, trung bình 4 lần chạy).

Công bằng: trước khi cấp cho xe $i$, nếu có xe $j$ chờ lâu hơn, tranh cùng giao cắt hoặc cùng đoạn phía sau, và $j$ thỏa mọi điều kiện cấp quyền ngay lúc đó, máy chủ nhường cho $j$ (xe $i$ thử lại ở chu kỳ sau). Vì chỉ nhường khi $j$ đi được, luôn còn một xe được cấp, nên luật không làm mất tính không bế tắc. Trung bình 4 lần chạy ở sơ đồ 8 xe dày, thời gian chờ lâu nhất giảm khoảng một phần tư (Banker 202 xuống 153 s, Banker+ 180 xuống 135 s), số lượt mỗi giờ giảm 3 đến 4 %.

Xe nâng: mỗi giao cắt trên lộ trình có xe nâng tới ngẫu nhiên, camera thấy trước $H$ giây. Máy chủ chỉ cấp cửa sổ khi nó kết thúc (cộng khoảng đệm) trước $t + H$ và không chạm cửa sổ xe nâng đã thấy ở giao cắt đó, đúng như ở mức một giao cắt (mục 6.1). Trọng tài đếm cả chồng lấn AGV với xe nâng.

## 8. Ánh xạ sang mã

| Kết quả | Mã | Kiểm thử |
|---|---|---|
| Định lý 1, Mệnh đề 2 | `proofs.properties()` P1a, P1b, P1c | `test_proofs.py` |
| Định lý 3 | P2a, P2b, `thresholds()["c_min_clock_drift"]` | `test_thresholds` |
| Định lý 4 | P3a, P3b | `test_proofs.py` |
| Định lý 5 | P4a, P4b | `test_proofs.py` |
| Mục 4 | `model.analytic`, `model.monte_carlo` | `test_analytic_matches_monte_carlo_lte` |
| Kiểm tra vét cạn | `model.grid_check` (40,4 triệu trạng thái) | `test_grid_design_c_never_collides` |
| Mục 5 | `mc.run_suite()` | `test_mc.py` |
| Mục 6 | `monitor.LeaseMonitor`, `c/vericross_lease.h`, `measure` | `test_monitor.py`, `test_measure.py` |
| Mục 6.1 | `live.Edge`, `live.Agv`, `live.referee` | `test_live.py` |
| Mục 6.2 | `monitor.DriftGuard`, `live.Agv._check_guard` | `test_monitor.py`, `test_live.py` |
| Mục 6.3 | `envelope.compute` | `test_cli.py` |
| Mục 6.4, Mệnh đề 8 | `camera.PresenceDetector`, `camera.CameraGate`, `live.Edge._slot` | `test_camera.py` |
| Mục 6.5 | `live.seal`, `live.unseal` | `test_auth.py` |
| Mục 6.6, Mệnh đề 9, 10 | `live.Edge._blocked`, `live.Edge._save`, `chaos.py`, `mc.py` | `test_faults.py` |
| Mục 6.7, Mệnh đề 11 | `lamp.LampClient`, `live.Edge.lamp_promise`, `mc.py` (`lamp`), P5a, P5b, P5c | `test_lamp.py`, `test_proofs.py` |
| Mục 6.8 | `live_grid.GridEdge._save`, `crash`, `reboot` | `test_live_grid.py` |
| Mục 6.9 | `trace.py`, `data/cicv5g.npz` | `test_trace.py` |
| Phần AGV và đèn bằng C | `c/vericross_client.h`, `firmware/` | `test_firmware.py` |
| Mục 7 | `deadlock.check`, `deadlock.sweep` | `test_deadlock.py` |
| Mục 7.1 | `grid.check`, `grid._safe`, `grid.sweep` | `test_grid.py` |
| Mục 7.2 | `live_grid.GridEdge`, `live_grid.GridAgv`, `live_grid.referee` | `test_live_grid.py` |
| Thời gian liên tục | `uppaal/build_uppaal.py`, `uppaal/zone_check.py` | `test_uppaal.py`, `test_zone.py` |

## 9. Giới hạn

- Chứng minh xét logic thời gian của giao thức. Nó dựa trên A1: nếu AI bỏ sót xe nâng trong tầm quan sát thì không có bảo đảm. Vì vậy cảm biến an toàn gốc của AGV vẫn giữ nguyên.
- Kiểm chứng mô hình dùng thời gian rời rạc với bộ tham số nhỏ (tối đa ba AGV ở một giao cắt, lưới 3 x 3). Kết quả thời gian liên tục (`uppaal/zone_check.py`) đến từ công cụ đội tự viết, chưa đối chiếu bằng UPPAAL.
- Mệnh đề 6 cần vòng một chiều và $C \ge 2$; Mệnh đề 7 cần lộ trình không lặp nút và nhánh vào riêng. Phần "Banker kèm không chặn hộp" và luật công bằng mới được kiểm bằng duyệt vét cạn hoặc đo, chưa có chứng minh tổng quát; luật công bằng chưa có cận trên chứng minh được cho thời gian chờ.
- Sai số khoảng cách của khối camera mới đo trên cảnh do máy tính dựng; bỏ sót nhiều khi tương phản với sàn dưới khoảng 15 %. Video quay thật chỉ kiểm được việc có thấy vật hay không, chưa có xe nâng. Sàn trơn ít điểm mốc thì còn báo giả.
- Số đo 5G thật (mục 6.9) lấy ngoài trời ở Thượng Hải; hồ sơ 4G, Wi-Fi vẫn là giả định hoặc trích từ tài liệu. Đội chưa có số đo tại Việt Nam.
- Mệnh đề 11 giả thiết người lái xe nâng tuân thủ đèn và ra khỏi giao cắt trong $T_f$. Trang đèn trên điện thoại chỉ để thử; triển khai thật cần đèn công nghiệp có mạch giám sát, đèn đỏ nối qua tiếp điểm thường đóng.
- Hệ chạy thật dùng động học xe mô phỏng; chưa chạy qua 5G thật, chưa có nguyên mẫu phần cứng.
- VeriCross là lớp an toàn bổ sung, chưa phải chức năng an toàn được chứng nhận theo tiêu chuẩn.
