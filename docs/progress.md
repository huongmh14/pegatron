# Tiến độ BangTaiPhanLoai — 2026-12-02

## Trạng thái đã đối chiếu

- [x] Rà kế hoạch V2 với source; dùng firmware hiện tại làm đối chứng, tái sử dụng detector/FIFO/servo gate. Pico SDK/CMake, VL53L4CD ULD, budget 25 ms, tối thiểu 7 mẫu/vật; T1 đẩy S, T2 đẩy L, M đi thẳng (D-26). Chưa nghiệm thu MSW-RG.
- [x] D-20: mất ToF khi queue rỗng không tự mất SYNC; có vé vẫn khóa. DBG-10 sửa đọc ID trước boot; không dùng chẩn đoán nhiễu động cơ cũ làm kết luận.
- [x] D-22: Microsoft Serial Monitor lưu riêng mỗi phiên trong `logs/serial`, đã đọc hai file COM6 `07.57.*` và kiểm hash không đổi; chưa thử đóng/mở lại VS Code.
- [x] D-23: H0 cố định T1=98,00 mm, T2=97,58 mm tại `sorter_core.h::FIXED_H0_MM`, offset 0/0 mm. Boot dùng trực tiếp, `c` chỉ hiển thị, không tự C1. Log H0 có hai chữ số lẻ; trường `C1` chỉ biểu thị cấu hình nền hợp lệ. `o` chỉ kiểm tra, không đổi offset.
- [x] ARM GCC C++17 `-Wall -Wextra -Werror -fsyntax-only` qua test core/servo/FSM/calib. Static assertion mới kiểm vật từ mẫu đầu, hai trạm, phần lẻ và reset. CMake/Ninja build `build/fixed-h0` thành công, tạo ELF/UF2. Cache cũ lệch đường dẫn (ENV-04); native g++ lỗi im lặng, chưa chạy executable test native.
- [x] Đã configure/build lại thư mục chuẩn `build/`, giữ nguyên sáu macro cấu hình cục bộ. Run Project/Flash trong VS Code bắt buộc Compile Project trước. Build exit 0; kiểm cấu trúc UF2, có H0 FIXED, không còn thông báo auto C1; bốn bộ kiểm tra compile-time qua. Hash UF2 ghi tại ENV-04.
- [x] D-24 Kalman từng frame (Q=0,01 g=2 n=2, phím `f`/`r`) + D-25 H0 98,90/100,10, ngưỡng 13/25 và 15/27,5. Live 15 vật: đo 14+13, đúng 27/27, replay khớp firmware 27/27. [~] Sót 1 S do 2 ToF cùng mất frame khoảng 1 s; servo T1 gạt hụt 3/4 vật S; T1 `STUCK status=2` sau lượt chạy.
- [x] D-26 T1 đẩy S, T2 đẩy L. D-28 bỏ SYNC/khóa (thay D-18/D-27): lỗi chỉ ảnh hưởng vật liên quan. Đã nạp 10:4x qua BOOTSEL + `tools/elf2uf2.py` (picotool bị Smart App Control chặn); boot RUNNING, T1 status 0. [~] Chưa chạy lượt vật sau D-28; servo T1 gạt hụt S chưa xử lý.
- [~] Bản D-23 chưa nạp lên Pico; chưa kiểm boot có vật hoặc kết nối mạng trên máy. Thay gá hoặc offset phải đo lại nền trống.

## Bằng chứng log và giới hạn

- [~] Người dùng xác nhận `07.57.*` băng dừng dù FSM=RUNNING (OBS-01): 167 snapshot, trung bình T1/T2=98,25/96,88 mm. Hai phiên chạy ngắn `08.01.55.077`/`08.02.31.106`: 121 snapshot, 97,71/97,12 mm, chưa thấy lỗi.
- [~] Phiên chạy `COM6_2026_12_02.08.06.01.416.txt`: khoảng 204,4 s, 389 trạng thái. T1 n=385, mean=98,00 mm, SD=1,40, khoảng 94–101; T2 n=386, mean=97,58 mm, SD=1,40, khoảng 94–104. Đây là nguồn H0 D-23; firmware ghi log lúc đó còn dùng C1 cũ.
- [~] **P0 máy sẵn sàng KHÔNG ĐẠT:** NO FRAMES T1=6/T2=4; IR_NO_TICKET dòng 67/127 làm mất SYNC hai trạm đến cuối. Q/SV=(0,0), detector IDLE; không có PUSH/ToF ticket. DBG-11 vẫn mở; thay H0 không sửa mất frame hoặc LM không khớp vé. Chưa xác định nguyên nhân gốc.
- [~] Log hiện tại ~500 ms + sự kiện/snapshot `s`; chưa có logger từng frame, dữ liệu nhãn độc lập hoặc benchmark. Chưa chứng minh độ chính xác 98% hoặc ổn định dài hạn.

## Điểm dừng và bước tiếp theo

- Phiên `08.38.45.655` xác nhận Pico chạy C1 cũ (H0=98/88 mm). Sau sửa build, dùng `build/BangTaiPhanLoai.uf2` mới để nạp, không cần bản kiểm riêng `fixed-h0`. Chưa xác nhận vì sao khoảng cách T2 ~88 mm; cần biết vùng đo có vật/thay gá hay không trước nghiệm thu.

1. Khi triển khai: chốt snapshot source/config và hash UF2 thực nạp (HEAD không định danh đủ working tree); kiểm `c` báo H0 cố định. Không mở COM, nạp hay chạy cơ cấu trong lượt sửa D-23.
2. Xử lý DBG-11: đối chiếu LM với vật thật, kiểm đường đọc ToF/nguồn/bus từng giả thuyết; không tăng debounce/timeout để che lỗi. Chạy lại P0 motor-off/on và lượt có nhãn sau sửa. `p` là toggle, không dùng làm STOP tuyệt đối.
3. Khi máy ổn định mới thêm logger frame có bộ đếm mất log, benchmark hiện tại / Median + Calibration / MSW-RG + Calibration; chỉ tích hợp khi dữ liệu độc lập chứng minh lợi ích. Giữ expiry mất SYNC; fusion là P1.

Lịch sử: [trước D-23](progress-archive/2026-12-02-before-fixed-h0.md), [lỗi](conflicts-and-bugs.md), [quyết định](decisions.md), [kế hoạch](IMPLEMENTATION_PLAN_V2_MSW_RG.md).
