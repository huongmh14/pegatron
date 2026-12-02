# Hiệu chỉnh ngưỡng phân loại theo số đo thực tế

Các giá trị dưới đây áp dụng cho bản firmware Pico 2 W hiệu chỉnh ngày 01/12/2026. Trạm 1 đẩy vật L, trạm 2 đẩy vật S, vật M đi thẳng. [Cấu hình firmware](../main.cpp#L137)

## H0 và chiều cao vật

`H0` là khoảng cách từ ToF đến mặt băng trống, đo riêng cho từng trạm. `d` là khoảng cách từ ToF đến bề mặt vật. Firmware bỏ 20% mẫu ở mỗi đầu phiên đo theo thứ tự thu mẫu, loại mẫu lỗi rồi lấy trung vị `d_med`. Với hệ số mặc định `k = 1` và `c = 0`, bộ lọc Kalman dùng trung vị làm giá trị ban đầu. Chiều cao dùng để phân loại là `h = H0 - d_lọc`. Đọc trực tiếp `h` trên dòng `DO XONG` hoặc `CHOT SOM TAI LM393`. [Thuật toán đo và phân loại](../sorter_core.h)

| Trạm | Dải khoảng cách trong log tham chiếu | H0 trung bình | Độ lệch chuẩn mẫu | H0 trong bản build |
| --- | --- | --- | --- | --- |
| 1 | 103–111 mm | 107,47 mm | 2,72 mm | **107 mm** |
| 2 | 102–108 mm | 105,53 mm | 1,85 mm | **106 mm** |

Mỗi trạm có 15 số đo trong log tham chiếu. Độ lệch chuẩn biểu thị mức dao động của những số đo đó. Một phần log trạm 2 có `LM2=0(V)`. Riêng 9 dòng sau khi `LM2` báo trống có trung bình 105,89 mm, vẫn làm tròn thành 106 mm.

`DEFAULT_H0_MM = 105` là giá trị dự phòng khi chưa có mốc riêng cho trạm. Firmware tự đo H0 lúc khởi động nếu thiếu một trong hai mốc cấu hình.

## Kết quả chạy ba M rồi ba S tại trạm 2

| Thứ tự vật | Chiều cao h khi chốt (mm) | Quyết định trong log cũ | Quyết định theo ngưỡng mới |
| --- | --- | --- | --- |
| M1 | 20,3 | Đi qua | Đi qua |
| M2 | 14,2 | Đẩy | Đi qua |
| M3 | 14,8 | Đẩy | Đi qua |
| S1 | 6,2 và 6,8 | Hai lệnh đẩy cho một vật | Cả hai chiều cao thuộc S. Cần xác nhận chỉ tạo một lệnh |
| S2 | 8,0 | Đẩy | Đẩy |
| S3 | 7,4 | Đẩy | Đẩy |

Mốc thử **11 mm** cách lượt S cao nhất 3,0 mm và lượt M thấp nhất 3,2 mm. Các log trước có mẫu tức thời S ở 92–100 mm và M ở 83–89 mm. Khi chọn biên phân loại, dùng chiều cao đã lọc tại thời điểm chốt từng vật. Tại trạm 1, mẫu L trước đó cho khoảng cách 72–81 mm, tương ứng chiều cao tức thời 26–35 mm với H0 bằng 107 mm.

Người vận hành thấy cả sáu vật bị đẩy. Trong đoạn log này, LM393 trạm 2 ghi một lượt cho qua rồi năm lần kích GP11 (#23–#27). Với vật S đầu tiên, ToF chốt hai lượt S hợp lệ và một lượt thiếu mẫu trước khi LM393 thấy vật. Cuối chuỗi còn một vé quá hạn sau 4 giây. Log chưa giải thích được chuyển động thực tế của M1.

## Thông số firmware

| Thông số | Trạm 1 | Trạm 2 | Ý nghĩa |
| --- | --- | --- | --- |
| H0 trong bản build | 107 mm | 106 mm | Khoảng cách đến mặt băng trống |
| Delta phát hiện | 8 mm | 8 mm | Mở lượt đo khi khoảng cách tức thời nhỏ hơn 99 mm ở trạm 1 hoặc 98 mm ở trạm 2 |
| Delta nhả và số mẫu liên tiếp | 6 mm, 2 mẫu | 4 mm, 4 mẫu | Kết thúc lượt đo hoặc mở lại sau khi chốt sớm. Trạm 1 cần d ≥ 101 mm, trạm 2 cần d ≥ 102 mm |
| `MIN_VALID_SAMPLES` | 5 | 5 | Ít nhất 5 mẫu hợp lệ cho mỗi lượt. Với lượt 5 mẫu, sau khi bỏ hai đầu cần ít nhất 3 mẫu hợp lệ ở giữa |
| Dải S | 5 ≤ h < 16 mm | **5 ≤ h < 11 mm** | Trạm 1 cho qua, trạm 2 đẩy |
| Dải M | 16 ≤ h < 26 mm | **11 ≤ h < 26 mm** | Đi thẳng |
| Dải L | 26 ≤ h ≤ 100 mm | 26 ≤ h ≤ 100 mm | Trạm 1 đẩy, trạm 2 báo bỏ lỡ |

Firmware dùng `use_ranges`. Cận M trên cấu hình là 28 mm, nhưng L được xét trước từ 26 mm. Ngoài các dải trên, firmware báo lỗi đo. `THRESHOLD_SM_MM = 7` và `THRESHOLD_ML_MM = 20` chỉ áp dụng khi tắt chế độ dải. Hai trạm dùng servo kích theo LM393. Các giá trị solenoid 600 ms bật tối đa, 120 ms nghỉ tối thiểu và hệ số 0,25 trong cửa sổ 60 s thuộc nhánh điều khiển solenoid. [Cấu hình mặc định](../main.cpp) · [Biên S/M và điều kiện nhả trạm 2](../sorter_core.h)

## Kiểm tra trên băng tải

1. Sau khi nạp, gửi `s` qua Serial. Với bản build này, dòng trạng thái phải có `H0=(107.0, 106.0)` và `M=[11.0,28.0]`. M trên dòng này là khoảng cấu hình của trạm 2. Nếu dùng dashboard hoặc lệnh `k` để gửi lại cấu hình, đặt M min bằng 11 mm. Lệnh này ghi các dải đã nhập cho cả hai trạm. Nếu thay vị trí cảm biến, gửi `c` khi hai trạm trống để đo lại H0 trong RAM.
2. Chạy lại M–M–M–S–S–S ở tốc độ vận hành. Trạm 2 phải có đúng ba lượt LM393 báo `KHONG DAY (CHO QUA)`, tiếp theo là ba lần `KICH SERVO GP11`. Đối chiếu vị trí tay gạt ở từng lượt. Sau vật cuối, hàng đợi trạm 2 phải về 0 ngay khi LM393 lấy vé, trước khi có vé quá hạn.
3. Chạy xen kẽ S–M–S với khoảng cách vật nhỏ nhất khi vận hành. Mỗi vật phải có đúng một kết quả hợp lệ và một lượt LM393 tương ứng. Điều kiện nhả mới cần bốn mẫu băng trống liên tiếp giữa hai vật. Nếu vẫn dư vé hoặc gộp vật, ghi khoảng cách và thời điểm từng mẫu ToF quanh mép vật cùng các cạnh LM393 để hiệu chỉnh độ nhả.
