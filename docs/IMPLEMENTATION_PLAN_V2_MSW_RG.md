# KẾ HOẠCH TRIỂN KHAI FIRMWARE V2 – MSW-RG

> **Dự án:** Hệ thống phân loại vật phẩm theo chiều cao S/M/L trên băng tải  
> **Nền tảng:** Pico 2 W (`pico2_w`), Pico SDK/CMake, ST ULD VL53L4CD; hai ToF, hai LM393 và hai servo hiện có  
> **Trạng thái:** Đã đối chiếu source ngày 2026-12-02; chưa nghiệm thu phần cứng V2  
> **Thuật toán chính:** Minimum Stable Window with Region Growing (MSW-RG)

**Cập nhật D-23 (2026-12-02):** source dùng H0 cố định T1=98,00 mm, T2=97,58 mm (`sorter_core.h::FIXED_H0_MM`, offset 0/0 mm); bỏ lấy mẫu C1 lúc boot. `C1=1` trong log chỉ nghĩa cấu hình nền hợp lệ, không chứng minh vùng đo trống. Chưa nạp bản này lên Pico. H0 tự thích nghi bên dưới chỉ là phương án thử offline; không bật khi vận hành. Thay gá/offset cần đo lại băng trống. DBG-11 vẫn phải xử lý trước nghiệm thu P0.

## 1. Mục tiêu và phạm vi

- Phân loại S = 20 mm, M = 30 mm, L = 40 mm.
- Xử lý sai lệch hệ thống và mẫu đo tại mép vật phẩm; hạn chế mất frame tại TRAM2.
- Tách nhiệm vụ: ToF đo chiều cao, LM393 xác nhận vị trí vật, servo thực hiện lệnh đẩy.
- Giữ nguyên cảm biến và cơ cấu hiện tại; không bổ sung IR xuyên tia, không thay đổi lớn về cơ khí.
- Giữ estimator hiện tại (có Kalman có điều kiện) làm đối chứng; không bổ sung AI, Bayesian hoặc SPRT trong phiên bản tối thiểu.
- Giữ các chức năng an toàn và giao tiếp IoT hiện có; không để ghi log, MQTT hoặc servo làm block vòng điều khiển.

| Chỉ tiêu | Mục tiêu |
|---|---|
| Độ chính xác phân loại và đẩy thực tế | ≥ 98%, hướng tới 99% |
| Sai số chiều cao | Mục tiêu ±3 mm; báo cáo tỷ lệ nằm trong dung sai |
| Độ lệch chuẩn sai số chiều cao theo lượt đo | ≤ 1,67 mm (mục tiêu thiết kế theo lề 5 mm và giả định sai số gần Gaussian, ít bias) |
| Số mẫu vùng mặt vật | Giữ điều kiện hiện tại ≥7 mẫu hợp lệ cho đối chứng; neo MSW 3 mẫu không thay thế điều kiện chấp nhận vật |
| Điều khiển | Non-blocking, đúng deadline và đúng vật phẩm |
| Kiểm thử cuối | ≥ 100 vật trộn ngẫu nhiên, ưu tiên 300–1000 lượt nếu có điều kiện |

**Cơ sở hiện tại:** giữ D-16: **TRAM1 đẩy L, TRAM2 đẩy S, M đi thẳng** (`sorter_core.h::route_class`). Target chính là `BangTaiPhanLoai` từ `main.cpp`, `USE_SORTER_ENGINE=1`; không lấy hành vi của bản MicroPython hoặc target thử làm chuẩn. Hai ToF dùng bus riêng: i2c0 GP0/1, i2c1 GP6/7. Driver hiện có ST ULD, budget 25 ms continuous, sigma 6 mm, signal 1024 kcps; detector dùng buffer 256 và tối thiểu 7 mẫu hợp lệ trong `conveyor_config`. Đây là cấu hình đối chứng, chưa phải cấu hình tối ưu. Khoảng cách, chiều dài mặt vật, tốc độ và thời gian servo phải đo lại trên máy. Chiều cao S/M/L 20/30/40 mm không thay thế chiều dài vật theo chiều băng.

**Bằng chứng cần giữ:** source đang có thay đổi chưa commit, nên SHA HEAD không đủ định danh firmware. Lưu snapshot source/config, diff và SHA256 UF2 dùng cho mỗi phiên; không đưa mật khẩu vào metadata. Nhật ký DBG-10 ngày 01/12 ghi nhận nạp được UF2 và sửa chờ boot trước khi đọc ID; lỗi TRAM2 còn phải kiểm chứng. Không coi lỗi boot là nhiễu nguồn đã được kết luận. Log S/M/L cộng dồn chưa có nhãn không dùng để chốt bias hoặc độ chính xác.

**Bố trí cần đo lại trên máy:** theo mô tả của kế hoạch, ToF ở trước vùng đẩy, LM393 đặt chéo tại vùng đẩy. Source không xác nhận được vị trí cơ khí. Ghi cạnh LM khi servo chạy để xác định có cần mask hay chỉnh vị trí; không mặc định khóa LM vì có thể bỏ qua vật thật. Đo ảnh hưởng vị trí ngang trước khi quyết định thêm thanh dẫn hướng.

## 2. Kiến trúc xử lý

```mermaid
flowchart TD
    A[VL53L4CD: frame thô] --> B[Quality Gating và Fault Recovery]
    B --> C[Adaptive Baseline và Hysteresis FSM]
    C --> R[Giữ vé FIFO ngay lúc phát hiện vật]
    R --> D[MSW + Region Growing]
    D --> E[Hiệu chuẩn tuyến tính]
    E --> F[Phân loại và đánh giá chất lượng]
    F --> G[Chốt kết quả đúng vé FIFO]
    G --> H[Sensor Fusion nếu có phép đo thứ hai đúng ID]
    H --> I[LM393: xác nhận vị trí và đối chiếu FIFO]
    I --> J{Đủ điều kiện và đúng deadline?}
    J -->|Đúng size mục tiêu| K[Servo FSM: PUSH - HOLD - RETURN]
    J -->|Size khác| L[Đi qua]
    J -->|Lỗi hoặc không khớp| M[Chính sách lỗi: không đẩy mù, báo lỗi hoặc dừng an toàn]
```

Sensor Fusion chỉ khả dụng ở trạm sau cho vật chưa được đẩy ở trạm trước. Quyết định đã thực hiện ở trạm trước không thể được sửa bằng phép đo trạm sau.

## 3. Roadmap và checklist công việc

Ký hiệu ưu tiên: **P0** – bắt buộc; **P1** – quan trọng, có thể trì hoãn nếu thiếu thời gian. Thời lượng là khung phân bổ tham khảo của kế hoạch, không phải cam kết thời gian hoàn thành.

### P0 làm gì và khi nào được đánh dấu đạt?

P0 là mức ưu tiên, không đồng nghĩa “Giai đoạn 0”. Trình tự P0: chốt đối chứng → máy/C1/SYNC ổn định → logger và dữ liệu có nhãn → benchmark → tích hợp nếu có lợi → nghiệm thu. P0 “đánh giá MSW-RG” không có nghĩa bắt buộc thay bộ lọc hiện tại nếu kết quả kém hơn.

| Cổng P0 | Ngưỡng/điều kiện đạt đề xuất | Bằng chứng |
|---|---|---|
| Máy sẵn sàng | Hai trạm C1=1, SYNC=1; mỗi phiên băng trống motor-off/on 3 phút có 0 vé/vật giả, 0 PUSH ngoài lệnh thử, không lỗi ToF chưa giải thích được | Log mục 10.2–10.3 + quan sát băng trống; lỗi tái hiện phải xử lý và chạy lại phiên |
| Phát hiện vật | 30/30 lượt S có nhãn đều tạo đúng một phiên đo; không nhận nền thành vật; thử khoảng cách vận hành không gộp hai vật | Nhãn đầu vào đối chiếu vé và log frame; đây là cổng phát triển, chưa chứng nhận 98% |
| Mẫu đầu vào | Giữ `range_status=0`, tối thiểu 7 mẫu theo cấu hình đối chứng; không overflow, không dùng lại mẫu cũ; mọi phiên thiếu mẫu phải đánh lỗi | Logger frame + kết quả detector; cửa sổ neo 3 mẫu không tự hạ điều kiện 7 mẫu |
| Logger dùng để benchmark | `log_dropped=0`, không reset giữa phiên, đủ header/cấu hình, chuỗi frame đọc không trùng | Log gốc; tỷ lệ mất frame cảm biến chưa đo được thì ghi “chưa đo”, không suy ra 0% |
| Ngưỡng phân loại | Chọn riêng từng trạm trên tập phát triển; khóa cấu hình rồi kiểm trên tập mới. Báo sai số theo size, tỷ lệ trong ±3 mm, nhầm lớp/INVALID | Tối thiểu 30 lượt/size phát triển và 30 lượt/size kiểm độc lập; 25/35 mm chỉ dùng trên chiều cao đã hiệu chuẩn |
| FIFO/LM/servo | 0 đẩy sai vé, 0 đẩy muộn; pending/busy/timeout xử lý đúng. LM bắt đúng 50/50 lượt mỗi size tại từng trạm được thử; vật vào đúng máng | Test logic + log vé + nhãn/video máng thật; muốn thử L tại T2 phải dùng phiên riêng như mục 10.6 |
| Nghiệm thu toàn máy | Phân loại đúng ≥98% **và** vào đúng máng ≥98%; mẫu số gồm mọi vật đưa vào, kể cả bỏ sót/INVALID | Tập trộn độc lập, có số lượt/lỗi. 100 lượt chỉ cho tỷ lệ quan sát; nếu muốn khẳng định ≥98% với mức tin cậy một phía 95%, cần khoảng 150 lượt độc lập, đại diện, không lỗi |

Các ngưỡng trên là tiêu chí đề xuất của kế hoạch, **chưa có kết quả đạt trên máy**. Ngưỡng cảm biến, ngưỡng phân loại và ngưỡng nghiệm thu là ba việc khác nhau.

**Ngưỡng hiện tại để đối chiếu:** mặc định `conveyor_config` phát hiện khi `H0-d` đạt 5 mm với 3 mẫu xác nhận; thoát ở 3 mm (T1)/4 mm (T2), xác nhận 4 mẫu. Phân loại theo khoảng đang dùng: T1 S=[5,16), M=[16,26), L=[26,100] mm; T2 S=[5,11), M=[11,26), L=[26,100] mm (biên 26 thuộc L). Đây là số đo theo cấu hình hiện tại, không phải chiều cao chuẩn đã hiệu chỉnh V2. Cấu hình runtime có thể đã đổi: lấy snapshot `s` và bản cấu hình thực nạp làm chuẩn. Không thay trực tiếp bằng 25/35 mm trước hiệu chuẩn.

### Giai đoạn 0 – Ổn định driver ToF và phần cứng (P0, 1–2 giờ)

- [ ] Backup firmware đối chứng, snapshot cả source/config chưa commit và UF2 (SHA256); tạo nhánh V2. Chỉ tạo nhánh không bảo toàn được thay đổi chưa commit.
- [ ] Xác nhận thứ tự size mục tiêu, vị trí ToF/LM393/servo, chiều băng tải và trạng thái logic GPIO.
- [ ] Kiểm tra nguồn Pico, ToF, servo; không cấp động lực servo từ 3V3 Pico; nguồn servo đủ dòng, GND tham chiếu phù hợp.
- [ ] Kiểm tra điện áp DO LM393 trước khi nối GPIO Pico.
- [ ] Kiểm tra dây I²C, pull-up, thử 100 kHz để chẩn đoán.
- [ ] Xác nhận hai bus GP0/1 và GP6/7 đúng dây thực tế; kiểm tra LPN/enable theo module. Không thêm đổi địa chỉ/XSHUT cho sơ đồ hai bus hiện tại; chỉ xét nếu đổi dây sang chung bus.
- [ ] Đọc theo Data Ready, kiểm tra kết quả giao tiếp và thực hiện ClearInterrupt đúng chu trình driver.
- [ ] Kiểm chứng các trường timestamp frame/valid và bộ đếm lỗi đã có trong `tofRead`; bổ sung chỉ phần thiếu. Giữ sửa chờ boot/reset mềm của DBG-10.
- [ ] Không reset chỉ vì `range_status != 0`; không đưa mẫu lỗi hoặc mẫu cũ vào bộ lọc.
- [ ] Sửa lỗi `TOF NO FRAMES` và `TOF STUCK` tại TRAM2; phục hồi có giới hạn, không blocking vô hạn.
- [ ] Đo tỷ lệ mất frame khi motor/servo đứng yên và hoạt động.
- [ ] Kiểm tra E-stop, interlock và hành vi khi cảm biến lỗi.
- [ ] **Time-box 2 giờ cho lỗi TRAM2:** nếu chưa hết, đổi chéo module/dây/cổng giữa hai trạm để khoanh vùng (lỗi theo module → module/crosstalk; lỗi ở lại trạm → dây/nguồn/vị trí), không sửa mù.
- [ ] **Đo hình học từng trạm:** X (trục ToF → điểm tia LM cắt đường đi của vật), x_LM (điểm bắt LM so với trục tay đẩy, dương = phía sau), t_act (lệnh → tay chạm vật, dưới tải), v ở PWM thi đấu.
- [ ] Ước lượng hình học ban đầu: **X ≥ ℓ_max + D_spot/2 + 2·v·TB + 10 mm**; ℓ_max là chiều dài dọc băng đo thật, không phải chiều cao L=40 mm. Công thức chưa bao gồm mọi độ trễ clear-confirm/lịch đọc; chốt bằng log `DO XONG` trước LM với biên thời gian dự phòng. Nếu không đạt, ưu tiên giảm v; quyết định sớm là thay đổi riêng cần test.
- [ ] Kiểm tra điều kiện đẩy trúng: **x_LM ≤ ℓ_đích/2 − v·t_act** (ℓ_đích: chiều dài cỡ mà trạm đó đẩy). Nếu không đạt và lệch > ℓ_đích/4 → xoay giá LM để điểm bắt lùi về phía đầu băng.
- [ ] Kiểm tra độ lệch ngang; chỉnh/lắp thanh dẫn hướng nếu lệch ngang làm mất vùng đo ToF hoặc sai thời điểm LM.
- [ ] Trước benchmark bộ lọc, bổ sung log frame theo mục 10 vào đường đọc hiện có: bộ đệm cố định, đường ghi USB Pico SDK có giới hạn chờ, bộ đếm mất log. Không dùng API Arduino. Thử host ngừng đọc/rút USB: điều khiển vẫn chạy đúng hạn; phiên mất log không dùng tính tỷ lệ mất frame cảm biến.

**Điều kiện hoàn thành:** hai ToF hoạt động ổn định trong điều kiện vận hành; lỗi và phục hồi có thể truy vết; không còn reset lặp lại không rõ nguyên nhân; có đủ số đo X, x_LM, t_act, v và hai điều kiện hình học đạt (hoặc đã chọn phương án thay thế).

### Giai đoạn 1 – Đo dữ liệu và hiệu chuẩn cảm biến (P0, 1–2 giờ)

- [ ] Tạo thư mục/phiên log mới theo mục 10; giữ log cũ nguyên trạng, gắn nhãn từng phiên đo và từng size thật.
- [ ] Ghi từng frame mới, không chỉ in trạng thái hệ thống theo chu kỳ.
- [ ] Đo 500 frame băng trống mỗi trạm; so sánh motor tắt/bật.
- [ ] Đo khoảng 300 frame tĩnh mỗi size S/M/L tại từng trạm, đặt vật ở tâm FoV.
- [ ] Tính mean, median, σ, min/max, bias, tỷ lệ frame hợp lệ theo từng điều kiện.
- [ ] Xác định dấu sai lệch: bias của khoảng cách `d` hay chiều cao `h`; không mặc định cộng/trừ 10 mm.
- [ ] Thử có/không nắp nếu thực hiện được an toàn; kiểm tra offset/crosstalk theo hướng dẫn driver ST.
- [ ] Lưu cấu hình trước mọi thử nghiệm crosstalk; hiệu chuẩn lại nếu thay đổi cấu hình quang học.
- [ ] Xác định H0 và độ nhiễu nền riêng từng trạm.
- [ ] Đo đối chứng budget 25 ms trước; sau đó mới thử 15/20/33 ms, mỗi lần chỉ đổi một tham số và ghi chu kỳ frame thực tế/tỷ lệ hợp lệ.
- [ ] Đo chiều dài mặt vật theo chiều chạy, tốc độ băng và số frame vùng mặt vật.
- [ ] Đo độ dao động của v khi có tải (nhiều vật trên băng); t_delay tỉ lệ 1/v nên ±10% v ≈ ±10% quãng đường đẩy.
- [ ] Đo σ nền từng trạm để đặt `ENTER_HEIGHT` (mục 6).
- [ ] Nếu thiếu mẫu, giảm tốc độ băng trong giới hạn năng suất; không bắt buộc sửa giá đỡ hay thêm cảm biến.

**Điều kiện hoàn thành:** có log độc lập S/M/L, thông số nền và nhiễu mặt vật cho cả hai trạm.

### Giai đoạn 2 – Adaptive Baseline và Hysteresis FSM (P0, 45–60 phút)

- [x] Source khởi tạo H0 cố định 98,00/97,58 mm theo D-23; đã build, chưa kiểm trên máy.
- [ ] Giữ H0 D-23 làm đối chứng. Chỉ thử median/EMA H0 offline nếu log chứng minh nền trôi; cập nhật khi băng trống được xác nhận ổn định.
- [ ] Khóa H0 ngay khi nghi có vật đi vào; không cập nhật trong vùng mép/vật.
- [ ] Giữ hysteresis hiện có và xác nhận ENTER/EXIT 3/4 frame ở đối chứng; chỉ thử 2/2 sau khi đo bỏ sót/cạnh giả và khoảng cách vật.
- [ ] Kiểm tra phát hiện S trên 30 lượt có nhãn. Không suy ra h thô S từ log chưa gắn nhãn; `ENTER = max(5, 3σ_nền + 1)` chỉ là ứng viên cần đối chiếu ngưỡng hiện tại.
- [ ] Lưu `frame_id` hoặc timestamp để nhận biết khoảng trống/mất frame.
- [ ] Mở rộng `ItemDetector` hiện có trong `sorter_core.h` chỉ khi cần; giữ FSM hệ thống `sorter_fsm.h` và các cổng an toàn. Không tạo FSM trạm song song làm hai nơi sở hữu cùng phiên đo.
- [ ] Kiểm chứng object timeout hiện có; chỉ bổ sung deadline còn thiếu từ số đo ToF → LM.
- [ ] Kiểm tra buffer overflow; không âm thầm cắt bỏ mẫu tốt hoặc trộn hai vật.
- [ ] Kiểm tra hai vật đi sát nhau và trường hợp mất frame trong lúc vào/ra.

**Điều kiện hoàn thành:** mỗi vật tạo một phiên đo; không trộn nền/vật hoặc hai vật; FSM thoát lỗi có kiểm soát.

### Giai đoạn 3 – MSW-RG (P0, 1–2 giờ)

- [ ] Thêm hàm MSW-RG thuần vào `sorter_core.h` và kiểm tra trong `tests/test_sorter_core.cpp`; chỉ tách file nếu kích thước thực tế đòi hỏi. Không cấp phát động trong đường xử lý thời gian thực.
- [ ] Duyệt cửa sổ 3 frame liên tiếp hợp lệ; kiểm tra spread và khoảng cách thời gian.
- [ ] Chọn cửa sổ đạt `R_MAX` có mean nhỏ nhất làm neo.
- [ ] Mở rộng trái/phải theo `REGION_TOL`, giữ neo cố định.
- [ ] Không mở rộng qua frame lỗi, khoảng trống frame hoặc biên vật.
- [ ] Tính mean vùng mở rộng; trả `distance`, `used`, `spread`, `left`, `right`, `valid`.
- [ ] Ghi cả số frame thu được, hợp lệ và thực sự được dùng.
- [ ] Kiểm tra vùng chọn có đủ mẫu, không chứa cụm nhiễu âm kéo dài hoặc tràn sang mép.
- [ ] Viết unit test: tín hiệu sạch, nhiễu mép dương, gai âm, mất frame, thiếu mẫu, buffer đầy và không có cửa sổ đạt chuẩn.
- [ ] Giữ bộ ước lượng hiện tại làm đối chứng; chạy Median + Calibration và MSW-RG + Calibration offline trên cùng log. Lower-k/MSW đơn giản là P1; chưa cần thêm mọi lựa chọn vào firmware.
- [ ] Tích hợp MSW-RG vào FSM trước khi đến deadline.

**Điều kiện hoàn thành:** unit test đạt; thuật toán chạy được trên log thô và tích hợp firmware mà không block điều khiển.

### Giai đoạn 4 – Hiệu chuẩn động và phân loại (P0, 1–2 giờ)

- [ ] Chạy tối thiểu 30 lượt mỗi size để phát triển/hiệu chuẩn; bảo đảm mỗi trạm có dữ liệu của cả ba size.
- [ ] Sử dụng đúng thuật toán, tốc độ băng, TB và cấu hình sẽ dùng khi chạy thật.
- [ ] Khớp `a1, b1` và `a2, b2` riêng từng trạm.
- [ ] So sánh bù offset đơn thuần với hiệu chuẩn tuyến tính; kiểm tra phần dư trên tập độc lập.
- [ ] Fallback nếu phần dư lớn (thường ở S khi chiều dài vật < D_spot, quan hệ không còn tuyến tính): đặt ngưỡng trực tiếp trên `d` thô từng trạm = điểm giữa trung bình hai size kề nhau; a/b chỉ dùng để hiển thị mm.
- [ ] Đặt ngưỡng sau hiệu chuẩn `T_SM = 25 mm`, `T_ML = 35 mm` làm điểm khởi đầu.
- [ ] Phân biệt `VALID`, `LOW_CONFIDENCE`, `INVALID`.
- [ ] Gắn cờ uncertain khi gần ngưỡng, ít mẫu hoặc spread cao; chính sách quyết định theo bảng mục 7.4 và được kiểm thử.
- [ ] Không phân loại từ dữ liệu không hợp lệ hoặc chưa hiệu chuẩn. Vật không bị đẩy về cuối băng (= máng M); INVALID phải được tính là lỗi, không coi là phân loại M.
- [ ] Lưu hệ số theo phiên bản cấu hình cảm biến và thuật toán.

**Điều kiện hoàn thành:** ba size có phân bố tách được; bias giảm trên dữ liệu kiểm thử độc lập.

### Giai đoạn 5 – Object Tracking và Sensor Fusion (Tracking P0; Fusion P1, 1–2 giờ)

- [ ] Tái sử dụng vé/ID trong `Station` và `station1_servo_trial_logic.h` đang được firmware chính sử dụng; giữ vé ngay lúc bắt đầu phát hiện, chốt kết quả đúng ID. ID cục bộ hai trạm không mặc nhiên là cùng một vật.
- [ ] Kiểm chứng **FIFO riêng từng trạm đã có**, nạp từ ToF của chính trạm đó; lưu cả vật đi qua. L đẩy hụt tại trạm 1 phải được ghi nhận lỗi tuyến, không đổi thành S ở trạm 2.
- [ ] Lưu timestamp, chiều cao, chất lượng, size, đích đẩy và trạng thái xử lý.
- [ ] Xác định cửa sổ thời gian đến LM393: `t_LM − t_ToF ≈ X/v ± ARRIVAL_WINDOW_MS`.
- [ ] **Hết hạn bản ghi:** giữ hành vi mất SYNC, khóa đẩy và dọn queue; không chỉ xóa vé rồi tiếp tục. Cửa sổ đến LM bổ sung không được làm yếu quy tắc này. Phục hồi khi đã dừng, dọn băng, ToF/LM trống và cảm biến khỏe; kiểm tra lệnh `a`/`b` bị từ chối khi chưa đủ điều kiện.
- [ ] (P1, chỉ cho fusion) Ghép dữ liệu hai trạm theo thứ tự, ID và cửa sổ thời gian L₁₂/v; kiểm tra sai lệch.
- [ ] Nếu đẩy ở trạm 1, không giả định lệnh servo đồng nghĩa vật đã rời băng; có cơ chế phát hiện/khôi phục mất đồng bộ.
- [ ] (P1) Tính trọng số fusion từ phương sai nhiều lượt; kiểm tra bias/tương quan trước khi bật.
- [ ] (P1) Chỉ dùng dữ liệu hai trạm khi ghép đúng vật; bất đồng lớn thì ghi uncertain, không trung bình mù.
- [ ] Xử lý FIFO trống, overflow, mất vật, vật đến muộn và servo bận.
- [ ] Nếu mất đồng bộ, vô hiệu hóa lệnh đẩy không xác minh được; báo lỗi/dừng an toàn và thiết lập lại tracking.

**Điều kiện hoàn thành:** mỗi sự kiện đẩy khớp đúng vật; không dùng dữ liệu của vật trước/sau. Có thể tắt fusion nếu chưa chứng minh lợi ích.

### Giai đoạn 6 – LM393 và Servo FSM (P0, 1–2 giờ)

- [ ] Xác định mức active của LM393, thử với cả S/M/L.
- [ ] Kiểm chứng debounce và bắt cạnh hiện có; chỉ một sự kiện cho mỗi vật.
- [ ] Chờ xác nhận vật rời vùng phát hiện trước khi re-arm.
- [ ] Chỉ bổ sung mask LM sau khi chứng minh có cạnh giả do tay đẩy. Khi mask, không âm thầm giữ vé của vật thật đã đi qua: nếu không xác minh được tương ứng thì mất SYNC/khóa đẩy. Đo chu kỳ servo + thời gian re-arm để đặt khoảng cách vật tối thiểu; thử vật thứ hai đi vào lúc mask. Giữ kiểm tra tiêu thụ vé khi servo BUSY hiện có.
- [ ] Ở góc HOME, tay servo không che tia LM. Chạy servo trên băng trống và ghi cả cạnh thô/cạnh được chấp nhận; không có sự kiện vật giả gây tiêu thụ vé. Nếu dùng mask, thử cả vật thật đi qua lúc mask.
- [ ] Kiểm tra LM bắt đủ: mỗi size 50 lượt, gồm vật màu tối nhất → đúng 50/50 sự kiện, không đếm đôi.
- [ ] Đối chiếu sự kiện LM393 với FIFO và cửa sổ thời gian.
- [ ] Chỉ kích servo khi đúng vật, đúng size mục tiêu, đúng thời điểm và cơ cấu sẵn sàng.
- [ ] Hiệu chuẩn góc HOME/PUSH riêng từng trạm; giới hạn góc tránh kẹt cơ khí.
- [ ] Đo thời gian từ lệnh đến tiếp xúc vật, thời gian giữ và hồi về dưới tải thực.
- [ ] Tính delay từ LM393 đến lệnh servo theo công thức mục 8 (một hằng số mỗi trạm); hiệu chỉnh thực nghiệm theo tâm vật và debounce.
- [ ] Đo độ trễ servo gồm chu kỳ PWM và tải thực; đưa độ trễ lớn nhất vào dự phòng, không tự coi 20 ms là chấp nhận được.
- [ ] Khởi động: đặt PWM về HOME **trước** khi cấp nguồn servo để tránh giật tay đẩy.
- [ ] Tận dụng servo gate `Idle → Extended → Recovery → Idle` hiện có; chỉ thêm mốc hẹn đẩy hoặc tách pha khi số đo thực tế cần. Không dựng thêm `servo_fsm` song song.
- [ ] Kiểm tra khoảng cách tối thiểu giữa vật và xử lý servo BUSY.
- [ ] Kiểm tra E-stop ưu tiên cao nhất, chặn lệnh mới, xử lý hàng đợi khi dừng/khởi động lại theo thiết kế an toàn.
- [ ] Xác nhận servo không làm mất frame ToF; kiểm thử vật đi qua nhưng không cần đẩy.

**Điều kiện hoàn thành:** servo tác động đúng vật và không làm gián đoạn việc đọc ToF; lỗi đồng bộ không gây đẩy nhầm.

### Giai đoạn 7 – Benchmark và nghiệm thu (P0, 1–3 giờ trở lên tùy số lượt)

- [ ] Phát lại cùng bộ frame thô cho các thuật toán đối chứng.
- [ ] Hiệu chuẩn riêng từng bộ ước lượng trên tập phát triển; dùng tập kiểm thử độc lập.
- [ ] Bắt buộc so sánh: snapshot firmware hiện tại, Median + Calibration, MSW-RG + Calibration. Lower-k, MSW đơn giản và fusion chỉ chạy nếu còn thời gian.
- [ ] Tính MAE, RMSE, bias, σ theo từng size/trạm, tỷ lệ trong dung sai ±3 mm.
- [ ] Lập confusion matrix S/M/L/INVALID; báo cáo tỷ lệ UNCERTAIN riêng.
- [ ] Đo tỷ lệ mất frame, bỏ sót vật, lỗi tracking, đẩy nhầm, servo bận và quá deadline.
- [ ] Chạy ≥ 100 vật trộn ngẫu nhiên; ưu tiên 300–1000 lượt nếu đủ thời gian. Muốn khẳng định tỷ lệ lỗi ≤ 2% với độ tin cậy 95% cần **≈ 150 lượt liên tiếp không lỗi** (quy tắc ba: 3/n); 100 lượt chưa đủ để tuyên bố ≥ 98%.
- [ ] Đối chiếu kết quả phân loại với vật thực sự vào máng; không chỉ đếm lệnh servo.
- [ ] Kiểm tra năng suất băng tải và khoảng cách giữa vật; thử điều kiện motor/servo chạy liên tục.
- [ ] Chốt cấu hình tốt nhất; backup firmware, log, hệ số hiệu chuẩn, báo cáo và phương án rollback.

**Điều kiện hoàn thành:** đạt mục tiêu nghiệm thu hoặc ghi rõ chỉ tiêu chưa đạt và nguyên nhân. Không tuyên bố đạt 98–99% nếu chưa có dữ liệu kiểm chứng.

## 4. Thứ tự thực hiện theo cổng kiểm chứng

1. **A — Chốt đối chứng:** snapshot source/config/UF2; chạy kiểm tra C++; xác nhận routing L/S/M, dây và firmware đang nạp. Không ghi đè bản đang chạy tốt.
2. **B — Chẩn đoán bằng log hiện có:** thực hiện mục 10.2–10.4; xử lý C1/LM/boot/TRAM2 trước. Log trạng thái không đủ để kết luận tỷ lệ mất frame hoặc độ chính xác bộ lọc.
3. **C — Bổ sung và kiểm tra logger frame:** theo mục 10.5; chứng minh không block, sequence đúng, log không mất; giữ nguyên thuật toán đối chứng.
4. **D — Thu dữ liệu có nhãn:** băng trống, vật tĩnh, vật động từng size; lưu riêng phiên phát triển và phiên kiểm thử. Đo hình học/tốc độ và kiểm tra đủ mẫu.
5. **E — Thử thuật toán offline:** đối chứng hiện tại, Median + Calibration, MSW-RG + Calibration; chỉ tích hợp khi kết quả độc lập chứng minh lợi ích, không tăng bỏ sót/quá hạn.
6. **F — Tích hợp tối thiểu và nghiệm thu:** mở rộng detector/gate hiện có; kiểm tra FIFO/servo/an toàn rồi chạy vật trộn và kiểm đếm máng thật. Fusion để P1.

Các khung giờ ở từng giai đoạn chỉ để tham khảo; không chuyển cổng vì đã hết giờ. Nếu lỗi TRAM2 chưa rõ sau hai giờ, đổi chéo có ghi nhãn module/dây/bus rồi lặp lại đúng điều kiện thử.

## 5. Phạm vi file và kiểm tra hồi quy

- `main.cpp`: giữ điều phối hai trạm, lệnh Serial, C1 và cổng an toàn; bổ sung log frame tại `tofRead` ngay sau đọc kết quả và trước khi bỏ mẫu lỗi.
- `vl53l4cd.cpp/.h`, `lib/vl53l4cd/`: giữ ST ULD và sửa boot đã có; chỉ sửa driver nếu log chứng minh lỗi ở đây.
- `sorter_core.h`: tái sử dụng `ItemDetector`, thêm MSW-RG/hiệu chuẩn khi đã qua đối chứng offline.
- `station1_servo_trial_logic.h`: dù tên là trial, được target chính dùng; giữ FIFO, debounce, timeout và tiêu thụ vé pending/busy. Mở rộng tại đây nếu cần cửa sổ đến hoặc mask đã kiểm chứng.
- `sorter_fsm.h`: giữ quyền ưu tiên E-stop/STOP và các trạng thái hệ thống.
- `tests/test_sorter_core.cpp`, `tests/test_station1_servo_trial.cpp`, `tests/test_sorter_fsm.cpp`, `tests/test_calib_math.cpp`: bổ sung kiểm tra nhỏ cho logic thay đổi; không tạo framework mới. Công cụ benchmark offline chỉ thêm sau khi schema frame đã chốt. Log/snapshot thô để ngoài repo.

Chạy từ thư mục `BangTaiPhanLoai`, dùng compiler đã cài (native có thể cần `C:/msys64/ucrt64/bin` trong PATH):

```powershell
g++ -std=c++17 -Wall -Wextra -Werror -fsyntax-only tests/test_sorter_core.cpp tests/test_sorter_fsm.cpp tests/test_station1_servo_trial.cpp tests/test_calib_math.cpp
cmake --build build --target BangTaiPhanLoai -j 2
```

Các test hiện tại dùng `static_assert`; compile thành công là bằng chứng cho các assert đó, không phải kiểm chứng cơ khí. Bổ sung ca MSW-RG: nhiễu mép, cụm nhiễu âm, frame lỗi/đứt chuỗi, thiếu mẫu, tràn buffer; gate: timeout khóa đẩy, dropout khi queue rỗng/có vé, LM đến trước kết quả, servo BUSY, hai vật qua lúc mask. Build lỗi không dùng UF2 cũ thay thế. Smart App Control chặn picotool thì dùng quy trình BOOTSEL đã ghi ở DBG-10 sau khi có UF2 đúng bản; không tắt chính sách hệ thống.

## 6. Cấu hình khởi đầu

| Tham số | Giá trị thử | Ghi chú |
|---|---|---|
| `TIMING_BUDGET_MS` | 25 ms đối chứng | Thử 15/20/33 ms sau khi đo đối chứng |
| `INTER_MEASUREMENT_MS` | 0 | Chế độ liên tục, kiểm tra API driver |
| `I2C_CLOCK` | Giữ cấu hình đã nạp | 100 kHz chỉ là phép thử chẩn đoán riêng, không đổi cùng timing budget |
| `VALID_RANGE_STATUS` | 0 | Theo ULD đã giải mã |
| `SIGMA_MAX` | 6 mm hiện tại | 5 mm là ứng viên; kiểm tra tỷ lệ bị loại, không đồng nhất với σ thực nghiệm |
| `BASELINE_SAMPLES` | 500 | Riêng từng trạm |
| `BASELINE_ALPHA` | 0.02 | Chỉ khi nền ổn định |
| `ENTER_HEIGHT` | Thử max(5, 3σ_nền + 1) mm sau đối chứng | Chốt bằng lượt S có nhãn và băng trống; không suy ra từ log cộng dồn |
| `EXIT_HEIGHT` | 2,5–3 mm | Hysteresis |
| `ENTER_CONFIRM`, `EXIT_CONFIRM` | 3/4 hiện tại; 2/2 là ứng viên | Frame hợp lệ liên tiếp; kiểm tra cả vật sát nhau và cạnh giả |
| `MAX_SAMPLES` | 256 hiện tại | Giữ cho đối chứng; giảm chỉ khi có số đo và test overflow |
| `MSW_WINDOW` | 3 | Cửa sổ neo |
| `MIN_SAMPLES` | 7 hiện tại; neo MSW 3 | Không tự hạ điều kiện chấp nhận vật xuống 3 chỉ vì cửa sổ neo có 3 mẫu |
| `TARGET_SAMPLES` | 7–11 | Tổng mục tiêu; mẫu thực sự dùng có thể ít hơn |
| `R_MAX` | 3–6 mm | Theo nhiễu mặt vật đã đo |
| `REGION_TOL` | 1.5–4 mm | Giới hạn mở rộng |
| `THRESHOLD_SM` | 25 mm | Sau hiệu chuẩn |
| `THRESHOLD_ML` | 35 mm | Sau hiệu chuẩn |
| `UNCERTAIN_MARGIN` | 2 mm | Đánh dấu gần ngưỡng |
| `LM393_DEBOUNCE_MS` | 5–10 ms | Kiểm tra độ trễ và vật đi sát nhau |
| `LM_MASK_AFTER_MS` | Chưa bật | Chỉ chốt sau đo cạnh giả, thời gian re-arm và thử vật thật đi qua lúc mask |
| `X_TOF_TO_LM_MM` | Đo | Điều kiện X ≥ ℓ_max + D_spot/2 + 2·v·TB + 10 mm |
| `X_LM_MM` | Đo | Điểm bắt LM so với trục tay đẩy (dương = phía sau) |
| `SERVO_T_ACT_MS` | Đo dưới tải | Lệnh → tay chạm vật |
| `PUSH_DELAY_MS_1/2` | Tính (mục 8) | Một hằng số mỗi trạm |
| `PUSH_LATE_LIMIT_MS` | (ℓ_đích/4)/v | Trễ ≤ giới hạn → đẩy ngay; trễ hơn → không đẩy, ghi lỗi |
| `FRAME_TIMEOUT_MS` | Hiệu chuẩn | Theo chu kỳ thực và driver |
| `OBJECT_TIMEOUT_MS` | Hiệu chuẩn | Theo chiều dài vật và tốc độ băng |
| `TARGET_SIZE_1/2` | L/S | D-16; M đi thẳng |
| `SERVO_HOME/PUSH_ANGLE` | Hiệu chuẩn | Riêng từng servo |
| `SERVO_MOVE/HOLD/RETURN_MS` | Hiệu chuẩn | Đo thực tế dưới tải |
| `ARRIVAL_WINDOW_MS` | Hiệu chuẩn | Theo vị trí, tốc độ và jitter |

Các giá trị là điểm bắt đầu, không phải cấu hình đã được tối ưu hay nghiệm thu.

## 7. Thuật toán chi tiết

### 7.1 Quality Gating và Fault Recovery

```text
Khi data-ready:
    Đọc kết quả và thực hiện handshake ClearInterrupt đúng driver.
    Nếu giao tiếp thành công: cập nhật last_frame.
    Nếu range_status != 0 hoặc frame không đạt quality gate:
        ghi lỗi, đánh dấu khoảng trống, không đưa vào bộ lọc.
    Nếu hợp lệ: cập nhật last_valid và đưa vào FSM.
Theo dõi timeout mất frame, timeout thiếu mẫu hợp lệ và timeout vật riêng.
Phục hồi có giới hạn; nếu không phục hồi được, đưa trạm về FAULT.
```

### 7.2 Adaptive Baseline và phát hiện vật

```text
H0_initial = median(các mẫu băng trống hợp lệ)
H0 = H0 + alpha * (d - H0)   # chỉ khi chắc chắn băng trống
h_raw = H0_frozen - d
ENTER khi h_raw >= ENTER_HEIGHT đủ số frame xác nhận.
EXIT khi h_raw <= EXIT_HEIGHT đủ số frame xác nhận.
```

Khóa baseline từ lúc bắt đầu nghi ngờ có vật. Frame lỗi không được dùng để xác nhận vào/ra và không được nối hai chuỗi rời rạc thành chuỗi liên tiếp.

### 7.3 MSW + Region Growing

```text
function msw_rg(samples, R_MAX, tol):
    tìm cửa sổ K=3 frame hợp lệ liên tiếp có max(d)-min(d) <= R_MAX
    chọn cửa sổ có mean nhỏ nhất làm anchor
    nếu không tìm được: trả INVALID hoặc nhánh fallback đã kiểm thử
    mở rộng sang trái/phải trong cùng vật, không qua frame lỗi:
        |d_i - anchor| <= tol
    giữ anchor cố định trong suốt quá trình mở rộng
    d_hat = mean(vùng được chọn)
    trả d_hat, used_samples, spread, left, right, valid
```

Độ phức tạp O(N) với K cố định. MSW có thể bị bias do chọn cực tiểu và cụm nhiễu âm kéo dài; Region Growing giảm nhưng không bảo đảm loại bỏ bias. Cần benchmark trên dữ liệu thật.

Ngưỡng thích nghi tùy chọn, chỉ bật sau khi có σ mặt vật thực nghiệm:

```c
float sigma_eff = fmaxf(sigma_object_calib, sigma_background);
float r_max = fminf(6.0f, fmaxf(3.0f, 3.0f * sigma_eff));
float tol   = fminf(4.0f, fmaxf(1.5f, 2.0f * sigma_eff));
```

Đây là công thức thử nghiệm; `R_MAX` và `tol` khác ý nghĩa. Không nới ngưỡng vô hạn khi chất lượng giảm.

### 7.4 Hiệu chuẩn tuyến tính và phân loại

Với từng trạm j:

```text
x_j = H0_frozen_j - d_hat_j
h_j = a_j * x_j + b_j
```

Khớp `a_j, b_j` từ các vật chuẩn 20/30/40 mm bằng chính bộ ước lượng sẽ dùng khi chạy thật. Kiểm tra phần dư theo từng size; nếu bù offset đủ tốt thì ưu tiên mô hình đơn giản.

| Chiều cao đã hiệu chuẩn, phép đo hợp lệ | Phân loại sơ bộ |
|---|---|
| h < 25 mm | S |
| 25 ≤ h < 35 mm | M |
| h ≥ 35 mm | L |
| Không có phép đo hợp lệ hoặc ngoài miền vật lý đã xác nhận | INVALID |

Gắn `LOW_CONFIDENCE` khi gần ngưỡng hoặc thiếu mẫu tốt. INVALID không được đẩy theo phỏng đoán.

**Chính sách quyết định** (không đẩy = vật tự về cuối băng = máng M):

| Trạng thái | Trạm 1 (đẩy L) | Trạm 2 (đẩy S) |
|---|---|---|
| VALID | Theo ngưỡng | Theo ngưỡng |
| LOW_CONFIDENCE | Mặc định không đẩy, ghi lỗi chất lượng; chỉ cho phép chính sách khác sau benchmark độc lập và chốt rõ cấu hình | Như trạm 1; không dùng fusion chưa kiểm chứng |
| INVALID | Không đẩy; trạm 2 đo lại, giữ cờ lỗi đo của trạm 1 | Không đẩy; tính lỗi/INVALID, không gán mặc nhiên thành M |
| Mất đồng bộ FIFO | Khóa đẩy ngay; dừng và dọn băng trước khi resync theo điều kiện hiện có | Như trạm 1 |

E-stop, STOP/interlock và FSM lỗi hệ thống luôn giữ ưu tiên hiện tại. Kết quả đo và kết quả vật vào máng là hai chỉ số riêng; L lọt tới trạm 2 là lỗi tuyến, không đổi routing để chữa bằng suy đoán.

Fallback khi hiệu chuẩn tuyến tính có phần dư lớn: đặt ngưỡng trực tiếp trên `d` thô từng trạm (điểm giữa trung bình hai size kề nhau, đo ở tốc độ thi đấu).

### 7.5 Sensor Fusion

Với hai phép đo cùng ID, đã hiệu chuẩn và sai số gần độc lập:

```text
w1 = 1 / variance_station1
w2 = 1 / variance_station2
h_final = (w1*h1 + w2*h2) / (w1+w2)
```

Dùng phương sai sai số theo lượt đo từ tập hiệu chuẩn, có sàn phương sai dương; không lấy trực tiếp sigma một frame hoặc phương sai từ 3 mẫu. Nếu hai trạm tương quan mạnh hoặc fusion không cải thiện tập kiểm thử thì dùng trạm tốt hơn. Phải kiểm tra bất đồng trước khi hợp nhất.

### 7.6 Kiểm tra khả năng thu mẫu

Mô hình hình học xấp xỉ (mm, s):

```text
D_spot ≈ 2 * (H0 - h) * tan(9°)
T_plateau ≈ max(0, length_top - D_spot) / belt_speed
N_raw ≈ T_plateau / actual_frame_period
N_used ≈ N_raw * valid_ratio * plateau_selection_ratio
```

Với nhiễu độc lập, không bias, bộ trung bình lý tưởng:

```text
N_required = ceil((3 * sigma_sample / 5)^2)
```

Đây không phải bảo đảm cho MSW-RG vì chọn mẫu có thể tạo bias và các frame có thể tương quan. Kiểm tra bằng σ của kết quả qua nhiều lượt chạy. Nếu không đủ mẫu, giảm tốc độ hoặc tối ưu TB dựa trên chu kỳ và chất lượng thực tế.

## 8. Logic vận hành, FIFO và servo

Sơ đồ theo D-16: TRAM1 đẩy L, TRAM2 đẩy S, M đi thẳng:

| Sự kiện | Hành động |
|---|---|
| ToF1 phát hiện vật | Giữ vé FIFO ngay lúc bắt đầu, thu frame, tính và chốt kết quả đúng vé; không chờ đo xong mới xếp hàng |
| LM393-1 phát hiện vật (không bị mask) | Tiêu thụ vé tương ứng; nếu L, kết quả sẵn sàng, đồng bộ và đúng hạn thì đẩy; pending/busy không được giữ vé để đẩy muộn |
| ToF2 phát hiện vật | Tạo bản ghi FIFO trạm 2 từ h2; (P1) ghép với bản ghi trạm 1 để fusion nếu khớp cửa sổ L₁₂/v |
| LM393-2 phát hiện vật (không bị mask) | Như trạm 1 với FIFO 2; S thì đẩy, M đi thẳng, L ghi lỗi bỏ sót trạm 1 |
| Bản ghi quá hạn không có LM | Mất SYNC, khóa đẩy và dọn queue; không chỉ pop rồi tiếp tục |
| LM có sự kiện nhưng FIFO trống/không khớp thời gian | Không đẩy, mất SYNC và ghi nguyên nhân |
| INVALID/servo bận | Không đẩy mù, ghi lỗi; xem bảng chính sách mục 7.4 |

Nếu không có cảm biến xác nhận vật rơi máng, không coi lệnh servo là bằng chứng đẩy thành công. Khi vật bị bỏ sót hoặc đẩy hụt, cần xử lý tracking lỗi thay vì tiếp tục pop FIFO vô điều kiện.

Tái sử dụng cấu trúc vé trong `station1_servo_trial_logic.h`; chỉ bổ sung thời điểm đến/chất lượng cần thiết. Không tạo `Product` thứ hai giữ cùng trạng thái. Servo gate hiện có `Idle → Extended → Recovery → Idle`; phần hẹn đẩy, nếu cần, phải bị hủy khi STOP/E-stop/mất SYNC, không thực thi lệnh cũ sau khởi động lại.

Thời điểm lệnh servo tham khảo:

```text
t_delay = (ℓ_đích / 2 − x_LM) / v − t_act
```

LM bắt **mép trước** của vật; `ℓ_đích` là chiều dài thực theo chiều băng của size mà trạm đó đẩy (trạm 1: L, trạm 2: S), không lấy chiều cao thay chiều dài. Chỉ dùng một hằng số delay/trạm khi chiều dài và tốc độ đủ ổn định qua thử nghiệm. `x_LM` dương về phía sau tay đẩy; đo `t_act` dưới tải. Tính thêm debounce, jitter PWM và dự phòng rồi hiệu chỉnh thực nghiệm.

- `t_delay ≥ 0`: hẹn giờ rồi kích.
- `t_delay < 0` nhưng trễ ≤ `PUSH_LATE_LIMIT_MS = (ℓ_đích/4)/v`: kích ngay (ví dụ S 20 mm, v = 100 mm/s, t_act = 120 ms, x_LM = 0 → trễ 20 ms, lệch 2 mm < 5 mm cho phép).
- Trễ vượt giới hạn: không kích, ghi lỗi, xoay giá LM để điểm bắt lùi về phía đầu băng.

## 9. Benchmark và nghiệm thu

| Phiên bản | Phương pháp | Vai trò |
|---|---|---|
| V1 | Detector hiện tại: cắt mép theo thời gian, median + Kalman có điều kiện, kiểm tra tứ phân vị | Snapshot đối chứng; giữ đúng cấu hình đã nạp |
| Median + Calibration | Median cùng hiệu chuẩn riêng | Đối chứng bắt buộc để tách lợi ích hiệu chuẩn |
| V2-A | Lower-k Mean + Calibration | Đối chứng chọn mẫu thấp |
| V2-B | MSW + Calibration | Đối chứng cửa sổ ổn định |
| V2-B+ | MSW-RG + Calibration | Phương án chính |
| V2-C | MSW-RG + Calibration + Fusion | Phương án nâng cao |

Chạy đối chứng bắt buộc trước; các biến thể P1 có thể bỏ. Dùng cùng log thô và chia tập theo phiên/lượt vật, không chia ngẫu nhiên frame cùng vật giữa tập hiệu chuẩn và kiểm thử. Không sửa ngưỡng dựa trên tập nghiệm thu rồi vẫn gọi đó là tập độc lập.

### Bảng kết quả (điền sau khi chạy)

| Chỉ số | V1 | Median + Cal | V2-A (P1) | V2-B (P1) | V2-B+ | V2-C (P1) |
|---|---|---|---|---|---|---|
| MAE (mm) | — | — | — | — | — | — |
| RMSE (mm) | — | — | — | — | — | — |
| Bias (mm) | — | — | — | — | — | — |
| σ sai số (mm) | — | — | — | — | — | — |
| Tỷ lệ trong ±3 mm | — | — | — | — | — | — |
| Accuracy (%) | — | — | — | — | — | — |
| INVALID (%) | — | — | — | — | — | — |
| UNCERTAIN (%) | — | — | — | — | — | — |
| Latency (ms) | — | — | — | — | — | — |
| Mẫu dùng/vật | — | — | — | — | — | — |

### Confusion Matrix

| Size thật \ Kết quả | S | M | L | INVALID/bỏ sót |
|---|---:|---:|---:|---:|
| S | — | — | — | — |
| M | — | — | — | — |
| L | — | — | — | — |

```text
Accuracy = số vật phân loại đúng / tổng vật thử nghiệm * 100%
Sorting accuracy = số vật thực sự vào đúng máng / tổng vật thử nghiệm * 100%
```

INVALID và bỏ sót phải tính vào mẫu số; UNCERTAIN là cờ chất lượng, báo cáo riêng. Ghi số lượt và khoảng tin cậy nếu đánh giá độ chính xác dài hạn. Không coi 30 lượt/size hoặc 100 lượt là bằng chứng chắc chắn cho tỷ lệ 98–99% dài hạn.

## 10. Quy trình kiểm tra và thu log

### 10.1 Log nào dùng được ngay?

Firmware hiện tại in trạng thái khoảng **500 ms/lần** (có thể bỏ nhịp khi mutex bận), sự kiện `TOF ticket`, `DO XONG`, `IR ticket`. Lệnh `s` in thêm raw/status/sigma/bad/H0/C1; đây là snapshot, không phải từng frame. Không gửi `s` liên tục để giả lập logger frame: có thể đọc lặp mẫu hoặc bỏ mẫu. Log hiện tại dùng tìm lỗi, kiểm tra C1/SYNC và đối chiếu lượt vật; chưa tính được cửa sổ MSW-RG hay tỷ lệ mất frame chính xác.

Các lệnh đã có trong `main.cpp::handleSerialCommands`:

- `s`: xem trạng thái; `?`: trợ giúp. Không làm chuyển động cơ cấu.
- `p`: **đảo RUN/IDLE**, không phải lệnh STOP tuyệt đối. Quy trình dưới dùng nút STOP/START vật lý và kiểm tra `s`, không tự gửi `p`.
- `c`: hiển thị H0 cố định 98,00/97,58 mm và `ready=1` từng trạm; không lấy mẫu, không đổi H0 hoặc trạng thái motor. `C1=(1,1)` nghĩa cấu hình nền hợp lệ.
- `a`/`b`: resync trạm 1/2 sau dừng và dọn băng; yêu cầu cảm biến khỏe, C1 sẵn sàng, ToF/LM trống, servo nghỉ. Không dùng để che lỗi tái diễn.
- `1`/`2`: thử servo tương ứng khi IDLE, còn chịu cổng an toàn; có chuyển động thật. Chỉ thao tác có người quan sát và vùng tay đẩy trống.
- `o <trạm> <khoảng_cách_mm>` + newline: chỉ kiểm tra offset trong IDLE, không ghi giá trị mới; từ chối nếu offset đo khác cấu hình. Muốn đổi offset phải đo lại nền và sửa cùng H0 trong source. Không dùng chiều cao vật làm khoảng cách tham chiếu.

### 10.1.1 Xem trực tiếp và tự lưu từng phiên trong VS Code

Dùng chức năng có sẵn của **Microsoft Serial Monitor**. Trên máy này đã đặt thư mục `D:\workspace\Pegatron\BangTaiPhanLoai\logs\serial` và bật **Toggle File Logging** cho workspace `Pegatron`. Thư mục log được Git bỏ qua.

1. Mở **Serial Monitor → Additional Settings**. Khi chưa monitoring, kiểm tra **Choose Log File Directory** trỏ tới thư mục trên và **Toggle File Logging** đang bật. Chọn đúng COM, baud `115200`; đóng chương trình khác đang giữ COM.
2. Bấm **Start Monitoring**: vừa xem trực tiếp vừa ghi dữ liệu nhận được vào file mới dạng `COM6_YYYY_MM_DD.HH.MM.SS.mmm.txt` (COM thay theo thiết bị). Mỗi lần Start tạo một file mới, không ghi đè phiên trước.
3. Bấm **Stop Monitoring** để đóng file phiên. Nút này chỉ dừng đọc COM, không dừng băng tải.
4. Xem lại bằng **Open the last used log file** hoặc mở thư mục `logs\serial` trong Explorer của VS Code/File Explorer và chọn file theo thời gian. Có thể đóng VS Code rồi mở lại file.

Extension nhớ lựa chọn ghi file; đây là trạng thái extension, không có tùy chọn JSON `logFileEnabled`. Khi đổi workspace/máy/profile, kiểm tra lại nút này; đặt `vscode-serial-monitor.logFileDirectory` riêng chưa đủ bật ghi log. Đường dẫn cấu hình là tuyệt đối; nếu chuyển repo phải chọn lại thư mục tồn tại. Cấu hình đã đặt ở cả workspace cha `Pegatron/.vscode/settings.json` và thư mục dự án để dùng được khi mở trực tiếp dự án.

**Kiểm tra nghiệm thu khi có COM:** Start → chờ dữ liệu → Stop hai lần; phải có hai file tên khác nhau, không rỗng, chứa dữ liệu đã thấy trực tiếp; file phiên đầu không đổi khi ghi phiên sau và vẫn mở được sau khi đóng VS Code. Nếu không có COM hoặc file rỗng thì chưa đạt kiểm tra thu dữ liệu. Ngày 2026-12-02 đã đọc hai file COM6 `07.57.15.633` (16.123 byte, 80 dòng trạng thái) và `07.57.59.140` (16.791 byte, 87 dòng trạng thái); hash từng file không đổi giữa hai lần kiểm tra. Xác nhận đã lưu riêng và đọc lại được; chưa kiểm tra đóng/mở lại VS Code hoặc đối chiếu toàn bộ màn hình trực tiếp. Cả hai phiên báo RUNNING, C1/SYNC=(1,1), chưa có sự kiện vật/đẩy; chưa thay thế hai phiên băng trống motor-off/on 3 phút của P0.

Log này chứa dữ liệu firmware đang phát, không bổ sung dữ liệu từng frame hay metadata thí nghiệm. Với phiên P0 cần ghi thêm nhãn vật, điều kiện motor/servo và bản firmware tương ứng; dùng quy trình 10.2 nếu cần metadata riêng. Không chạy đồng thời hai công cụ thu trên cùng COM.

### 10.2 Thu một phiên chẩn đoán bằng PowerShell hiện có

1. Dừng băng, lấy hết vật, xác nhận firmware/cấu hình đối chứng. Đóng USB Console, Serial Monitor, Thonny và tiến trình `serial_bridge.py` đang giữ cổng. Chỉ một chương trình được mở COM.
2. Mở **Windows PowerShell 5.1** (`powershell.exe`); liệt kê COM bằng `[System.IO.Ports.SerialPort]::GetPortNames()`. COM6 là tên từng dùng, phải chọn lại theo thiết bị thực tế.
3. Chọn nhãn phiên và điều kiện; chạy đoạn dưới. Mặc định chỉ gửi `s`, không tự chạy motor/servo. Có thể dùng `$initialCommand = 'c'` để xem H0 cố định trên bản D-23; không tự thêm lệnh chuyển động.

```powershell
$port = 'COM6'
$label = 'empty-motor-off'
$durationSeconds = 180
$initialCommand = 's'
if ($initialCommand -notin @('s', 'c')) { throw 'Only s or c is supported here' }
$captureRoot = Join-Path $env:LOCALAPPDATA 'Pegatron-captures'
$session = Join-Path $captureRoot ('{0}-{1}' -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'), $label)
New-Item -ItemType Directory -Path $session -ErrorAction Stop | Out-Null
@{
    session = Split-Path $session -Leaf
    started_at = (Get-Date).ToString('o')
    port = $port; baud = 115200; label = $label
    firmware_id = 'UNVERIFIED'; initial_command = $initialCommand
    note = 'Fill verified UF2 hash, source snapshot, PWM, load, geometry and true-size labels before benchmark'
} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $session 'metadata.json') -Encoding UTF8
$log = Join-Path $session 'serial.log'
$serial = [System.IO.Ports.SerialPort]::new($port, 115200, 'None', 8, 'One')
$serial.Handshake = 'None'
$serial.DtrEnable = $true
$serial.RtsEnable = $false
$serial.WriteTimeout = 1000
$writer = $null
try {
    $writer = [System.IO.StreamWriter]::new([System.IO.File]::Open(
        $log, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write))
    $writer.AutoFlush = $true
    $serial.Open()
    $serial.Write($initialCommand)
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt $durationSeconds) {
        $chunk = $serial.ReadExisting()
        $writer.Write($chunk)
        if ($chunk.Length) { Write-Host -NoNewline $chunk }
        Start-Sleep -Milliseconds 50
    }
    $writer.Write($serial.ReadExisting())
} finally {
    try { $serial.Dispose() }
    finally { if ($null -ne $writer) { $writer.Dispose() } }
}
Write-Host "Log: $log"
```

Kết thúc sau 180 s hoặc Ctrl+C, `finally` đóng COM; không để capture chạy nền. Mất USB/COM phải kết thúc phiên, kiểm tra thiết bị rồi tạo phiên mới; không nối hai lần boot dưới cùng ID. File rỗng chưa chứng minh hỏng ToF: kiểm tra COM, DTR và firmware. Metadata `UNVERIFIED` chỉ phù hợp chẩn đoán, không dùng so sánh phiên bản; bổ sung SHA256 UF2 đã xác nhận nạp, snapshot source/config và các thông số thực đo. Không ghi mật khẩu Wi-Fi/MQTT.

### 10.3 Các phiên kiểm tra đầu tiên

Các mốc 3 phút/10 lượt dưới đây là cổng chẩn đoán ban đầu, không phải chứng nhận độ tin cậy dài hạn.

1. **`empty-motor-off` — 3 phút:** nguồn động lực ngắt, Pico/ToF/LM có nguồn đúng. Băng trống; đọc LM phải không báo vật. Ghi lỗi boot/init, NO FRAMES/STUCK và H0; nếu LM báo vật khi băng trống thì xử lý nguồn/căn chỉnh trước nghiệm thu.
2. **`fixed-h0` — một phiên riêng:** trên bản D-23, gọi `c`; phải thấy T1=98,00/T2=97,58 mm và ready=1. Dùng `s` xác nhận H0/C1; đối chiếu khoảng cách băng trống với mốc đã chốt, không tự học lại. Nếu vẫn thấy `CALIB C1`/`C1 REFUSED` thì đang chạy firmware cũ, cần xác định đúng bản đã nạp.
3. **`empty-motor-on` — 3 phút:** đóng phiên trước, chuẩn bị cơ cấu, mở capture rồi START bằng nút vật lý. Không có vật; không được tự sinh `TOF ticket` hoặc lệnh PUSH. So với motor-off để khoanh vùng, chưa kết luận nhiễu là nguyên nhân nếu chưa lặp lại có kiểm soát.
4. **`servo-empty-t1/t2` — 10 chu kỳ/trạm:** dùng Serial Monitor có lưu log, cùng một chủ sở hữu COM; IDLE, điều kiện an toàn thỏa, gửi `1`/`2` từng lượt sau khi servo về nghỉ. Theo dõi LM/cạnh giả, lỗi ToF và thời gian hồi. Script trên không gửi các lệnh này. Nếu công cụ không lưu được phiên thì chưa đánh dấu đạt.
5. **`single-L`, `single-S`, `single-M` — 10 vật/size:** capture theo phiên riêng, START vật lý; đưa từng vật cách nhau đủ để servo về nghỉ và vật trước ra khỏi vùng hai trạm. Ghi thứ tự vật và máng thực tế. L phải vào máng trạm 1, S vào máng trạm 2, M về cuối; kiểm tra chuỗi TOF → DO XONG → IR theo vé. L đã đẩy đúng ở trạm 1 không cần có vé trạm 2.
6. **STOP/E-stop:** thử trước không tải, sau đó điều kiện vận hành có kiểm soát; ghi trạng thái trước/sau và quan sát động lực, không chỉ dựa vào log. Phải chặn lệnh mới, hủy lệnh chờ và không tự đẩy lệnh cũ khi chạy lại. Không rút dây cảm biến đang chạy để tạo lỗi; dùng test logic và phép thử phần cứng có chuẩn bị.

Cổng B đạt khi hai trạm C1/SYNC sẵn sàng; phiên băng trống không có lỗi ToF lặp, vé/vật giả hoặc PUSH ngoài lệnh thử; các lượt từng vật không lệch vé. Nếu không đạt, ghi rõ phiên, thời điểm và thao tác tái hiện rồi xử lý trước MSW-RG. Chưa có per-frame log thì tỷ lệ mất frame vẫn là **chưa đo**, không ghi 0%.

### 10.4 Đọc kết quả và ghi nhãn thật

```powershell
Select-String -LiteralPath $log -Pattern 'NO FRAMES|STUCK|NO_ACK|BOOT_TIMEOUT|REFUSED|IR_TIMEOUT|IR_NO_TICKET|TOF_LOST|SYNC_LOST|SERVO_BUSY' | Select-Object -First 30
Select-String -LiteralPath $log -Pattern 'TOF ticket|DO XONG|IR ticket|C1|SYNC=' | Select-Object -Last 30
```

Đây là lọc để tìm vị trí lỗi, không phải bộ tính tỷ lệ. Mở toàn bộ file khi phân tích; không dùng 30 dòng lọc làm tập dữ liệu. Ghi `labels.csv` trong cùng thư mục phiên với `run_id,sequence,true_size,length_mm,true_height_mm,actual_bin,observation`; một dòng cho **mọi** vật đưa vào, kể cả không có vé. `actual_bin` là `T1`, `T2`, `END`, `MISSED` hoặc `UNKNOWN`, lấy từ quan sát. Với lượt đơn, liên kết thứ tự với ticket từng trạm; khi đông vật không chắc liên kết thì đánh UNKNOWN, không ghép theo dự đoán size. Lưu log gốc và nhãn, không xóa log cũ, không commit dữ liệu đo/screenshot.

### 10.5 Log frame cần bổ sung trước khi đánh giá MSW-RG

**Chưa có trong firmware hiện tại.** Bổ sung tối thiểu tại `main.cpp::tofRead`, ngay sau `read()` và trước lọc mẫu: ghi cả frame hợp lệ và lỗi; dùng timestamp thiết bị, sequence tăng theo mỗi frame mới đọc thành công ở từng trạm. I²C thất bại ghi event riêng, không tạo mẫu khoảng cách giả. H0, khoảng cách raw và sau offset phải tách riêng để tránh bù hai lần. ID của frame được lấy nhất quán từ detector sau cập nhật; frame nền có ID rỗng.

- Buffer cố định, producer không chờ USB; đủ chỗ thì enqueue, đầy thì tăng `log_dropped`. Vì hai trạm chạy trên hai lõi, dùng buffer riêng từng trạm hoặc cơ chế producer/consumer đã kiểm chứng, tránh queue không bảo vệ.
- Đường gửi USB phải có giới hạn chờ thực sự; không chỉ đưa vào ring rồi `printf` chặn trên cùng vòng điều khiển. Kiểm tra cách cấu hình stdio trong SDK đang cài; không dùng API Arduino.
- Bật/tắt capture phải có xác nhận, ID phiên/boot và cấu hình trong header. Logger mặc định tắt sau thử nghiệm. Không phát minh `ambient_rate` nếu driver chưa trả trường đó.
- Kiểm chứng logger: hai trạm sequence tăng, timestamp đơn điệu trong cùng boot, không nhân đôi snapshot; frame lỗi vẫn xuất hiện. Thử host đọc chậm/ngừng đọc, buffer đầy, USB mất/kết nối lại: không treo điều khiển và có dấu vết mất log. So sánh chu kỳ vòng điều khiển/logger tắt-bật.
- Đo `frame_dt` từ timestamp, tỷ lệ invalid từ frame nhận được; sequence phía host giúp tìm mất log. Khoảng trống thời gian chỉ là khoảng trống đọc quan sát được, không chứng minh chính xác số frame cảm biến mất nếu không có bộ đếm phần cứng. Phiên `log_dropped>0` hoặc reset giữa chừng loại khỏi benchmark thuật toán.

### 10.6 Bộ dữ liệu sau khi logger đạt

- Mỗi trạm: ít nhất 500 frame nền cho motor-off và motor-on; mỗi size tối thiểu 300 frame tĩnh. Khi thử tĩnh phải khóa khả năng đẩy, không chỉ gửi `p` rồi đặt tay/vật gần servo.
- Thu động 30 lượt/size để phát triển, sau đó 30 lượt/size mới để kiểm thử độc lập; giữ số đo chiều dài, tốc độ, TB, offset/H0 và nhãn thật. L thường không tới trạm 2 khi trạm 1 đẩy đúng: thu riêng phiên trạm 2 với cơ cấu trạm 1 được vô hiệu hóa an toàn và ghi rõ chế độ; nếu chưa có chế độ thử phù hợp thì bổ sung tối thiểu trước, không đánh dấu đã thu đủ.
- Đo X, x_LM bằng thước; đo v bằng thời gian qua đoạn đã đo, ghi cả không tải/có tải; dùng video/tham chiếu thời gian để đo lệnh→tiếp xúc→về nghỉ của servo. Lặp ít nhất 10 lần, giữ giá trị xấu nhất để kiểm tra deadline/khoảng cách vật. LM chéo phải đo ở các vị trí ngang vật có thể đi qua.
- Replay cùng dữ liệu, cùng cách chia phiên cho ba đối chứng; xuất MAE/bias/σ, invalid, số mẫu dùng/vật và quyết định trước LM. Chỉ chuyển sang thử vật trộn khi MSW-RG cải thiện trên tập độc lập mà không làm xấu đồng bộ/thời hạn.

### 10.7 Schema CSV mục tiêu (chưa phải output hiện tại)

### Frame ToF

```csv
run_id,boot_id,timestamp_ms,station,frame_id,object_id,raw_distance_mm,corrected_distance_mm,range_status,sigma_mm,signal_rate,h0_mm,motor_state,servo_state,fsm,log_dropped
```

### Kết quả thuật toán

```csv
run_id,boot_id,object_id,station,true_size,algorithm,raw_samples,valid_samples,used_samples,anchor_mm,filtered_mm,spread_mm,height_mm,predicted_size,quality,uncertain,decision_ms
```

### Sự kiện điều khiển

```csv
run_id,boot_id,object_id,station,lm393_timestamp_ms,servo_trigger_timestamp_ms,target_size,predicted_size,tracking_status,push_command,actual_sort_result
```

### Sự kiện LM393 và lỗi

```csv
run_id,boot_id,timestamp_ms,station,event,object_id,detail
```

Event giữ tên hiện có (`TOF_PENDING`, `SERVO_BUSY`, `IR_TIMEOUT`, `IR_NO_TICKET`, `TOF_LOST`, `SYNC_LOST`) và chỉ thêm `LM_MASKED`, `PUSH_LATE`, `LOG_DROPPED` khi có logic tương ứng. Đo phân bố `t_LM − t_ToF` theo từng size/trạm để đặt cửa sổ; dao động lớn cần đối chiếu tốc độ/vị trí ngang, không tự kết luận LM bắt nhầm.

Đơn vị `signal_rate` theo wrapper hiện có và ghi rõ trong header. `true_size`/`actual_sort_result` được ghép offline từ nhãn quan sát, không sinh từ dự đoán firmware. Mọi bảng kết quả/event xuất offline phải kèm `run_id` và `boot_id`; không ghép vé trùng số qua lần reset. Đo dung lượng và số dòng thực tế để chọn buffer; collector in màn hình ở mục 10.2 chỉ dùng log chẩn đoán thưa, khi thu frame bỏ `Write-Host` trong vòng đọc để tránh console làm host đọc chậm.

## 11. Minimum Viable Firmware V2 – nếu rất gấp

- [ ] Sửa lỗi rớt frame TRAM2 và kiểm tra nguồn servo, E-stop.
- [ ] Đo X, x_LM, t_act, v; kiểm chứng thời điểm bằng log/video; chỉnh dẫn hướng nếu cần.
- [ ] Thu log chẩn đoán trước, sau đó logger từng frame; đo σ mặt vật, H0 riêng từng trạm.
- [ ] Giữ quality gate, hysteresis, C1 và FIFO hiện có làm đối chứng; chỉ tích hợp MSW-RG nếu benchmark độc lập có lợi.
- [ ] Hiệu chuẩn động a/b, chốt ngưỡng S/M/L và chính sách INVALID.
- [ ] Kiểm chứng FIFO hiện có: hết hạn → mất SYNC/khóa đẩy; pending/busy vẫn tiêu thụ vé. Mask LM chỉ khi có bằng chứng và không làm lệch vé của vật kế tiếp.
- [ ] Hiệu chỉnh servo non-blocking, deadline và khoảng cách giữa vật.
- [ ] Kiểm thử trộn S/M/L, xác nhận vật thực sự vào máng; backup cấu hình.

**Có thể trì hoãn:** fusion nâng cao, ngưỡng tự thích nghi phức tạp, SPRT, tối ưu dashboard và tự động hiệu chuẩn. Không trì hoãn tracking, xử lý mất frame hoặc kiểm tra an toàn.

## 12. Checklist nghiệm thu cuối cùng

- [ ] Hai VL53L4CD hoạt động ổn định khi motor và servo chạy.
- [ ] Frame lỗi được loại và phục hồi driver có kiểm soát.
- [ ] Số mẫu vùng mặt vật đủ theo dữ liệu thực nghiệm.
- [ ] MSW-RG đã qua unit test và benchmark so với firmware hiện tại và Median + Calibration; Lower-k/MSW đơn giản là tùy chọn.
- [ ] Hiệu chuẩn giảm bias trên tập kiểm thử độc lập.
- [ ] S/M/L có khả năng phân tách; báo cáo bias, σ và sai số chiều cao.
- [ ] FIFO và LM393 đồng bộ đúng từng vật, kể cả vật đi qua không đẩy.
- [ ] Servo chạy trên băng trống không tạo sự kiện vật giả; tay HOME không che tia. Nếu dùng mask, đã kiểm tra vật thật đến lúc mask không gây lệch vé/đẩy nhầm.
- [ ] LM bắt đủ 50/50 lượt mỗi size, kể cả vật màu tối nhất.
- [ ] Servo không block, không đẩy muộn hoặc đẩy khi mất đồng bộ.
- [ ] E-stop/interlock và phục hồi sau lỗi được kiểm tra an toàn.
- [ ] Độ chính xác phân loại và đẩy thực tế đạt mục tiêu ≥98% trên tập nghiệm thu (≈ 150 lượt liên tiếp không lỗi để khẳng định với độ tin cậy 95%), hoặc ghi rõ chưa đạt.
- [ ] Năng suất và tỷ lệ bỏ sót/INVALID/UNCERTAIN được báo cáo.
- [ ] Lưu firmware V1/V2, cấu hình, log độc lập, mã test và kết quả benchmark.

## 13. Tài liệu kỹ thuật tham khảo

- [STMicroelectronics – VL53L4CD Datasheet](https://www.st.com/resource/en/datasheet/vl53l4cd.pdf)
- [STMicroelectronics – UM2931 Ultra Lite Driver](https://www.st.com/resource/en/user_manual/um2931-a-guide-to-using-the-vl53l4cd-ultra-lite-driver-uld-stmicroelectronics.pdf)

---

**Thứ tự ưu tiên:** chốt bản đối chứng → log chẩn đoán/C1/SYNC → ổn định lỗi còn tái hiện → logger frame → dữ liệu có nhãn → benchmark/hiệu chuẩn → tích hợp tối thiểu → nghiệm thu FIFO/LM/servo và máng thật. Fusion chỉ bật nếu chứng minh cải thiện trên dữ liệu thật. MSW-RG là tên mô tả tổ hợp thuật toán của dự án, chưa phải tuyên bố thuật toán mới đã được công bố hoặc đã được kiểm chứng trên Pico 2.
