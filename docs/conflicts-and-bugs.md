# Lỗi và khác biệt cấu hình đã xác nhận

## DBG-12 — C1 lúc khởi động không phù hợp khi băng có vật (2026-12-02)

- Xung đột vận hành do người dùng chỉ ra: lấy 30 mẫu lúc boot giả định vùng đo trống; vật dưới ToF có thể làm sai H0 hoặc khiến C1 bị từ chối. Không coi đây là một ca sai H0 đã đo trên máy.
- Phạm vi: chiều cao, phân lớp và cổng baseline của cả hai trạm. Sửa D-23: H0 cố định 98,00/97,58 mm, bỏ tự C1; `c` chỉ xem; `o` không đổi offset. Thay đổi chưa commit trên HEAD `470fc35`, chưa nạp Pico.
- Gate 0: ARM GCC C++17 `-Wall -Wextra -Werror -fsyntax-only` qua bốn file test core/servo/FSM/calib; static_assert mới kiểm vật ngay từ mẫu đầu, hai trạm, giữ phần lẻ và giữ H0 sau reset. Build CMake/Ninja `build/fixed-h0` thành công, có ELF/UF2. Chưa chạy test executable native hoặc kiểm phần cứng; DBG-11 chưa được giải quyết.

## ENV-04 — Cache build còn đường dẫn trước khi di chuyển dự án (2026-12-02)

- Sửa theo yêu cầu compile lại: tại thời điểm sửa, `build/CMakeCache.txt` đã không còn; đã configure lại đúng source vào `build/`, giữ nguyên sáu macro cấu hình cục bộ (không ghi bí mật vào repo/log công khai). `.vscode/tasks.json` thêm phụ thuộc Compile Project cho Run Project và Flash để không nạp trực tiếp artifact cũ khi bỏ bước build. Thay đổi chưa commit.
- Gate 0 mới: CMake/Ninja build target chính exit 0; bốn bộ static_assert qua ARM GCC C++17 với `-Wall -Wextra -Werror`; JSON task parse được và hai dependency đúng. UF2 chuẩn tại `build/BangTaiPhanLoai.uf2`, 233472 byte, SHA256 `3be1ce67b7a9d66eeb99886c3749b3eeb269f796d7af6cf1bee13110ecf330fb`; kiểm magic từng block, có chuỗi `H0 FIXED`, không còn chuỗi tự C1; cache trỏ source hiện tại. Chưa nạp phần cứng hoặc thử kết nối mạng.
- Gia cố thêm (2026-12-02): `.vscode/c_cpp_properties.json` đồng bộ chuẩn `c11`/`c++17` khớp `CMakeLists.txt` (trước đây để `c17`/`c++14` gây báo lỗi giả IntelliSense trên header C++17); `flash.bat` tự phát hiện cache `build/` thiếu hoặc sai `CMAKE_HOME_DIRECTORY` để chạy lại `cmake -S . -B build -G Ninja -DPICO_BOARD=pico2_w` (giữ lại `pegatron_local_config.h` nếu không truyền env Wi-Fi), thêm fallback dò phiên bản `cmake`/`ninja`, và sửa nhánh fallback UF2 khi `.elf` mới hơn `.uf2` hoặc thiếu `.uf2`.

- `cmake --build build` trỏ tới `D:/workspace/Pegatron/program/BangTaiPhanLoai`, nơi không còn source. Lỗi môi trường, không phải lỗi biên dịch bản sửa H0; không thay cache cũ.
- Gate 0: cấu hình lại từ source hiện tại vào thư mục riêng `build/fixed-h0` với SDK 2.3.1/Ninja/ARM GCC 15.2; build target `BangTaiPhanLoai` thành công. Đây là artifact kiểm build, không xác nhận cấu hình mạng hay bản đã nạp. Không có commit cho cache/artifact.
- Đối chiếu sau phản hồi không thấy H0 FIXED: `COM6_2026_12_02.08.38.45.655.txt` dòng 2–6 còn thông báo boot lấy mẫu C1 và `CALIB C1 H0=98.0/88.0mm`, chứng minh phiên này chạy firmware trước D-23. `build/BangTaiPhanLoai.uf2` vẫn có mtime 01/12 13:25, trong khi bản mới nằm ở `build/fixed-h0/BangTaiPhanLoai.uf2`; task nạp vẫn trỏ `build/`. Chưa biết người dùng đã dùng đường nạp nào; chưa xác nhận vùng T2 trống hoặc vị trí gá giữ nguyên nên không kết luận nguyên nhân số 88 mm. Không sửa thêm thuật toán, không nạp phần cứng trong lượt chẩn đoán.

## DBG-11 — Phiên băng chạy mất frame ToF và mất SYNC sau IR không có vé (2026-12-02)

- Bằng chứng: `logs/serial/COM6_2026_12_02.08.06.01.416.txt`, 75.720 byte, 411 dòng/389 trạng thái, khoảng 204,4 s theo tên file/mtime; SHA256 `be6dd71cb5e3c518c4cd66d7830bd1756772f0918625abd82492127c308dc731`. Phiên thuộc lượt người dùng thu băng chạy; diễn giải IR giả phụ thuộc băng thực sự trống.
- NO FRAMES: T1=6, T2=4; 10 READY tương ứng, bốn cụm cả hai trạm cùng báo mất frame. Source hiện tại phát cảnh báo khi quá 800 ms không ghi nhận frame; log không định vị được lỗi tại cảm biến, bus, driver hay vòng lặp.
- Dòng 67: T1 `IR_NO_TICKET t=560668`; dòng 127: T2 `IR_NO_TICKET t=589875`. SYNC chuyển (1,1) → (0,1) → (0,0), giữ đến cuối; 270 snapshot cuối mất đồng bộ cả hai. LM active được thấy ở 4 snapshot T1/7 snapshot T2, không phải số xung hay tỷ lệ lỗi frame. Q/SV=(0,0), C1=(1,1), detector IDLE trong cả 389 snapshot; không có sự kiện PUSH/ToF ticket.
- Nguyên nhân trực tiếp mất SYNC: gate nhận LM active đủ thời gian khi queue rỗng, trả Unmatched và khóa gạt. Mất ToF lúc Q rỗng không tự làm mất SYNC theo D-20; log dòng 39–41 xác nhận trường hợp này. Nguyên nhân gốc tín hiệu IR và ToF gián đoạn chưa xác định; chưa đủ bằng chứng quy cho nhiễu động cơ. Cặp mất frame gần nhau gợi ý kiểm tra yếu tố chung, không chứng minh lỗi nguồn.
- Phạm vi: P0 máy sẵn sàng không đạt; FSM vẫn RUNNING nhưng hai trạm bị khóa gạt. Độ ổn định khoảng cách khi có số không chứng minh tính liên tục dữ liệu. Trung bình T1/T2=98,00/97,58 mm, SD=1,40/1,40; chưa thay H0 C1=98/96 mm.
- Xử lý hiện tại: chỉ phân tích, chưa sửa firmware/commit; SHA UF2 thực nạp chưa xác minh. Tiếp theo kiểm tra LM393 so với trạng thái vật thật và chẩn đoán mất frame theo từng giả thuyết trước khi đổi ngưỡng/driver.
- Gate 0: Python đọc lại file, assert 389 trạng thái, 10 NO FRAMES, 2 IR_NO_TICKET, mọi Q/SV=(0,0) và C1=(1,1); đối chiếu `tofRead` và `Station1TrialGate::tick`. Đây là xác nhận lỗi, không phải kiểm thử bản sửa. Nghiệm thu lại theo cổng P0 sau xử lý.

## OBS-01 — FSM RUNNING không xác nhận băng thực tế chạy (2026-12-02)

- Bằng chứng: hai log `logs/serial/COM6_2026_12_02.07.57.*.txt` có 167 dòng FSM=RUNNING/RL26=1; người dùng xác nhận băng đang dừng. Hai phiên `08.01.55.077`/`08.02.31.106` được người dùng xác nhận băng chạy cũng có cùng trạng thái này.
- Nguyên nhân phần cứng/vận hành chưa xác định; không kết luận lỗi relay từ log. Lỗi diễn giải là dùng trạng thái lệnh firmware thay cho quan sát chuyển động thực tế. Ảnh hưởng: gán nhầm nhãn motor-off/on, so sánh nhiễu và nghiệm thu P0 sai.
- Xử lý: ghi nhãn vật lý theo người vận hành, giữ FSM làm trường riêng. Chưa sửa firmware, chưa có commit sửa; SHA UF2 thực nạp chưa xác nhận.
- Gate 0: đọc/đếm trạng thái hai nhóm log; phải kèm nhãn vật lý và thời gian phiên. Kiểm tra tiếp: quan sát băng, ghi cách dừng/chạy và snapshot `s` đầu/cuối trong mỗi phiên 3 phút; không coi FSM là phản hồi tốc độ.

## PLAN-01 — Checklist V2 lệch firmware đối chứng (2026-12-02)

- Nguyên nhân: kế hoạch giả định lại tuyến phân loại, API Arduino, cấu hình mẫu và logic hết hạn/mask LM; chưa đối chiếu SDK, detector và gate đang dùng. Log trạng thái bị hiểu là đủ để benchmark từng frame.
- Phạm vi ảnh hưởng: hướng triển khai/đo kiểm V2; nếu làm nguyên trạng có thể đổi tuyến L/S/M, lặp FSM, lệch vé sau timeout/mask và kết luận sai từ log thiếu mẫu. Chưa có bằng chứng lỗi runtime mới do kế hoạch này.
- Xử lý: cập nhật `IMPLEMENTATION_PLAN_V2_MSW_RG.md` theo D-16/D-19/D-20/D-21; quy trình capture một chủ COM, phân biệt log hiện có với logger frame chưa triển khai. Đồng bộ progress với DBG-10, lưu nhật ký cũ vào archive.
- Mốc source: HEAD `470fc35`, working tree có thay đổi chưa commit; SHA không đại diện đầy đủ firmware đã nạp. Sửa tài liệu lần này chưa commit, không tạo SHA giả.
- Gate 0: kiểm tra cú pháp các khối PowerShell, đường dẫn file/test, fence Markdown và diff whitespace; không mở COM/build/nạp/chạy cơ cấu trong lượt rà tài liệu. Kiểm chứng phần cứng theo mục 10 còn chờ thực hiện.

## HW-09 — Trạm 2 đẩy nhầm hai lượt M và tạo vé S dư (2026-12-01)

- Base SHA `470fc35`. Trong lượt M–M–M–S–S–S, trạm 2 đo hai vật M ở 14,2 và 14,8 mm. Cận M 16 mm xếp cả hai vào S. Vật S đầu còn tạo hai vé đẩy trước một cạnh LM393 và cuối chuỗi có một vé quá hạn. Log xác nhận năm lần kích GP11. Người vận hành quan sát cả sáu vật bị gạt.
- Bản hiện tại dùng hàng đợi kết quả ToF khi chốt. Tại trạm 2, đặt cận M ở 11 mm và xác nhận băng trống bằng bốn mẫu liên tiếp từ H0 − 4 mm trở lên. Số mẫu nhả là giá trị thử vì log không chứa toàn bộ chuỗi mẫu ToF.
- Gate 0 dùng `station_2_s_and_m_calibration` để kiểm tra các chiều cao đã ghi, hai phía của biên, chốt sớm và một lượt S mô phỏng có ba mẫu băng trống xen giữa. Trên băng thật cần ba lượt cho M qua, ba xung cho S và hàng đợi trạm 2 về 0 trước hạn.

## HW-08 — Lệnh gạt đến muộn có thể chạy trên vật kế tiếp (2026-12-01)

- Base SHA `470fc35`. Firmware chính ghi hàng đợi khi ToF đo xong và bỏ qua lượt đo lỗi. LM393 có thể thấy S trước khi có kết quả, rồi M kế tiếp tiêu thụ lệnh đẩy của S khi kết quả đó tới muộn. Cả hai trạm servo dùng chung luồng này.
- Dùng lại `Station1TrialGate` trong firmware chính. Giữ vé từ đầu lượt ToF, nhận cả lượt đo lỗi và bỏ kết quả đã quá lượt LM393. Bổ sung mã vé vào log ToF và LM393 để theo dõi thứ tự. Mất đồng bộ khóa gạt tại trạm cho tới khi PAUSE/START sau khi dọn băng.
- Gate 0 dùng `detector_and_gate_reject_late_completion` trong `tests/test_station1_servo_trial.cpp` để kiểm tra chuỗi S đến sớm → M đi thẳng → S đủ mẫu được gạt. Ca kiểm tra thất bại khi cho kết quả cũ vào lại hàng đợi. Bộ kiểm tra C++ và build UF2 đạt. Hàng đợi dựa trên thứ tự cảm biến nhận vật. Cần đối chiếu log có mã vé khi thử trên băng thực tế.

## HW-07 — Trạm 2 có thể gạt nhầm vật M ở biên S/M (2026-12-01)

- Base SHA `470fc35`. Log M tại trạm 2 có d=83–89 mm, tương ứng h=17–23 mm với H0=106 mm. Khi d_med=89 mm, ngưỡng 18 mm xếp vật vào S và tạo lệnh đẩy. Log `WAIT_CLR` chỉ có mẫu tức thời, nên chưa xác nhận d_med của lượt bị gạt.
- Đặt biên S/M dùng chung ở 16 mm. Dải S đo được vẫn cho lệnh đẩy tại trạm 2 và dải M đo được cho lệnh đi thẳng. Tại trạm 1, cả S và M đều đi thẳng.
- Gate 0 dùng `station_2_s_and_m_calibration` trong `tests/test_sorter_core.cpp`. Test fail ở 18 mm và đạt ở 16 mm với hai đầu dải S/M, khi chốt theo ToF và khi chốt sớm theo LM393. Build UF2 đạt. Cần chạy vật M và S trên băng để đối chiếu dòng phân loại với lệnh servo.

## HW-06 — Ngưỡng trạm 2 bỏ sót vật S (2026-12-01)

- Base SHA `f070e36`. Với H0 trạm 2 là 106 mm, log vật S có d=92–100 mm (h=6–14 mm). Ngưỡng phát hiện 10 mm chỉ bắt đầu đo khi d<96 mm. Giá trị h<10 mm cũng nằm dưới cận S cũ.
- Hiệu chỉnh riêng trạm 2. Phát hiện với delta 5,5 mm, cận S là 6 mm. Giữ delta nhả 5 mm, tương ứng d≥101 mm trong hai mẫu hợp lệ liên tiếp. Log băng trống trước đó có d=102–108 mm.
- Gate 0 dùng ngưỡng firmware kiểm tra vật S ở d=100 mm, nhả `WAIT_CLR` ở d=101 mm, băng trống không kích và mẫu M đi thẳng. Bộ kiểm tra C++ và build Pico 2 W đạt. Cần xác nhận ToF và LM393 khi chạy băng thực tế.

## HW-05 — Hiệu chuẩn biên L/M và giữ H0 khi cấu hình Wi-Fi (2026-12-01)

- Base SHA `f070e36`. Dùng H0 trạm 1 là 107 mm từ log băng trống. Mẫu L có d=72–81 mm, tương ứng h=26–35 mm. Ngưỡng 28 mm xếp h=26 mm vào M. Bước tạo UF2 từ dashboard đặt lại cả hai H0 về 82 mm.
- Ảnh hưởng đến phân loại hai trạm vì dùng chung ngưỡng L/M. Cận L mới là 25 mm. Bản build tại máy dùng H0 là 107/106 mm. Dashboard giữ các mốc H0 đã cấu hình trong bản build.
- Gate 0 dùng kiểm tra C++ với d=81 mm cho L và h=22 mm cho M, cùng `test_wifi_provision_preserves_calibrated_references`. Cần chạy vật M và L trên băng để xác nhận biên thực tế.

## ALG-01 — Tuyến trạm 2 và kết quả ngoài khoảng (2026-11-27)

- Base SHA: `020163d`; bản sửa chưa commit, thay thế tuyến trong HW-03/D-13.
- Nguyên nhân: code cũ vẫn đẩy M ở trạm 2; mọi chiều cao ngoài L/M được gán S. Khi đổi trạm 2 sang S, phép đo quá cao/khe đệm cũng có thể kích đẩy sai.
- Ảnh hưởng: phân loại và bộ đếm khay hai trạm trong firmware C++; không sửa bản MicroPython.
- Sửa: trạm 1 L, trạm 2 S, M đi thẳng; S có cận dưới riêng, ngoài khoảng là Invalid. L ưu tiên tại biên chung/chồng lấn như hợp đồng cũ.
- Gate 0: native và ARM `-std=c++17 -Wall -Wextra -Werror -fsyntax-only tests/test_sorter_core.cpp`; các static_assert kiểm tra tuyến, biên và khe đệm đạt.

## ALG-02 — Kết quả đến muộn và phôi đến khi servo bận (2026-11-27)

- Base SHA: `020163d`; bản sửa chưa commit.
- Nguyên nhân: chỉ enqueue sau khi đo xong; LM393 tới trước không tiêu thụ được kết quả tương lai. Gate cũ trả sớm khi servo bận nên không hạch toán đầy đủ phôi đến trong nhịp đẩy/hồi.
- Ảnh hưởng: quyết định có thể lệch sang phôi tiếp theo ở cả hai trạm.
- Sửa: giữ vé từ đầu ToF, complete theo mã vé; mọi lượt LM393 tiêu thụ đúng một vé kể cả pending/0/busy. Đầy/quá hạn/không có vé khóa đẩy; phép đo lỗi giữ placeholder 0.
- Gate 0: native và ARM compile-time `tests/test_station1_servo_trial.cpp`; ca pending tới sớm, hoàn thành muộn, servo bận, FIFO tràn/quá hạn và thời gian tràn vòng đạt. FIFO vẫn giả định ToF/LM393 đếm đúng mỗi phôi; chưa có encoder chứng minh danh tính.

## ALG-03 — Mất ToF tự xóa khóa đồng bộ (2026-11-27)

- Base SHA: `020163d`; phát hiện khi tích hợp gate mới, sửa trước khi nạp.
- Nguyên nhân: nhánh mất ToF gọi reset; `stationRelease` tiếp tục reset gate, có thể mở lại khóa khi cảm biến hồi phục dù phôi còn trên băng.
- Ảnh hưởng: hàng đợi hai servo không còn chứng minh đúng thứ tự sau mất cảm biến.
- Sửa: mất ToF giữ khóa và HOME; chỉ thao tác dừng/reset chủ động mới mở khóa. Phải dọn băng trước khi khởi động lại.
- Gate 0: `tof_loss_aborts_and_clears_queue` kiểm tra mất ToF, phục hồi tín hiệu vẫn khóa, từ chối enqueue/manual, rồi disable mới phục hồi; native/ARM đạt.

## ALG-04 — Bộ đệm đo lớn trên stack Pico (2026-11-27)

- Base SHA: `020163d`; phát hiện và sửa trong đợt mở rộng phiên đo, chưa nạp.
- Nguyên nhân: tăng mảng lên 256 double làm bản sao trong median chiếm 2.048 byte; detector local của bản thử và phép gán từ detector tạm cũng tạo frame lớn. Link map hiện chỉ dành 2.048 byte stack chính (`__StackTop - __StackBottom`).
- Ảnh hưởng: có nguy cơ ghi tràn stack khi khởi tạo, hiệu chuẩn hoặc chốt phiên trên Pico; kiểm tra logic host không phát hiện lỗi tài nguyên này.
- Sửa: median sắp xếp trực tiếp mảng đã cắt; detector thử dùng static; firmware cập nhật cấu hình tại chỗ, không dựng detector tạm.
- Gate 0: `full_buffer_median_sorts_in_place` kiểm tra 256 mẫu đảo thứ tự bằng native/ARM; kiểm tra caller `median_of`/`ItemDetector` bằng rg, build hai firmware. Insertion sort giới hạn 256, chưa có benchmark thời gian thực.

## HW-04 — Chu kỳ ToF và servo thực chưa được xác nhận (2026-11-27)

- Base SHA: `020163d`; driver/phần cứng chưa sửa trong đợt này.
- Nguyên nhân xác nhận qua source: `vl53l1x.cpp::startContinuous` bỏ qua `period_ms`; `setDistanceMode` trong header là no-op. Chú thích 15 ms/mẫu trước đây không chứng minh được nhịp lấy mẫu thực.
- Ảnh hưởng: phiên cần 10 mẫu có thể thiếu mẫu khi băng chạy nhanh; ngưỡng phát hiện lớn hơn 6 mm có thể bỏ qua S cao 5–6 mm dù nằm trong khoảng phân loại.
- Triệu chứng phần cứng riêng do người dùng báo: servo trạm 1 không quay khi thử PWM trực tiếp, nguồn tại giắc khoảng 4,8–5,2 V. Chưa xác định nguyên nhân hoặc xác nhận khắc phục; không suy từ số đo tĩnh rằng đủ dòng khi quay.
- Gate 0 tiếp theo: đo nhịp dataReady/N từng phôi, kiểm tra PWM và điện áp dưới tải, hiệu chỉnh H0/ngưỡng/hành trình trên máy. Đợt này không chạy cơ cấu.

## ENV-03 — Compiler native và bước đóng gói UF2 (2026-11-27)

- Base SHA: `020163d`; không thay đổi chính sách Windows, không commit artifact.
- Nguyên nhân: g++ native trả 1 không có chẩn đoán khi thiếu thư mục UCRT trong PATH; thêm `C:/msys64/ucrt64/bin` cho tiến trình kiểm tra thì chạy đạt. Tái hiện ENV-02: Device Guard chặn `picotool.exe` với mã 4551 sau liên kết ELF.
- Xác nhận nguyên nhân gốc `g++` (2026-12-02): `C:\Program Files\PostgreSQL\16\bin` đứng trước `C:\msys64\ucrt64\bin` trong `PATH` (Machine PATH đứng trước User PATH) và chứa các DLL trùng tên không tương thích (`libwinpthread-1.dll`, `libiconv-2.dll`, `libzstd.dll`, `zlib1.dll`), khiến `cc1plus.exe` dừng ngay với `0xC0000139 (STATUS_ENTRYPOINT_NOT_FOUND)` không in log. Lưu ý không đặt `C:\msys64\ucrt64\bin` lên trước Python 3.12 vì thư mục UCRT64 cũng có `python.exe` (3.14); chỉ đặt trước PostgreSQL hoặc prepend tạm trong tiến trình chạy test C++. Hiện `picotool.exe` 2.3.1 đã chạy bình thường (`exit 0`).
- Ảnh hưởng: không thể coi toàn bộ build là thành công hoặc coi UF2 sẵn có là bản mới. Hai target đã compile/link ELF; UF2 mới chưa xác nhận.
- Gate 0: native và ARM static_assert đạt; `cmake --build build --target BangTaiPhanLoai TestServoTram1 -j 2` dừng đúng tại hậu xử lý picotool. Cần môi trường cho phép chạy tool để đóng gói.
- Lỗi tài liệu trong đợt sửa: Python nhận here-string PowerShell qua encoding ASCII làm mất dấu trong progress; đã viết lại UTF-8 bằng apply_patch. Gate 0 kiểm tra progress có ký tự Unicode, không có dấu `?` thay thế, kích thước dưới 5 KB; bản lưu dùng copy bytes nên không bị ảnh hưởng.

## HW-03 — GP10/GP11 chung PWM slice và hàng đợi trạm 2 (2026-11-26)

- Base commit: `b48a6e8`; bản sửa đang ở working tree.
- Nguyên nhân: khởi tạo PWM riêng trên GP11 reset cả slice của GP10; nhánh `Missed` (L lọt đến trạm 2) không ghi quyết định đi qua vào FIFO, làm lệch phôi kế tiếp.
- Ảnh hưởng: servo trạm 1 có thể giật khi khởi động trạm 2; trạm 2 có thể đẩy nhầm M sau một phôi L lọt qua.
- Sửa: cấu hình PWM slice một lần, mỗi trạm giữ kênh/LM393/gate riêng, đưa `Missed` vào FIFO dưới dạng không đẩy.
- Gate 0: `arm-none-eabi-g++ -std=c++17 -Wall -Wextra -Werror -fsyntax-only tests/test_station1_servo_trial.cpp`; build target `BangTaiPhanLoai`, rồi kiểm tra vật lý từng servo/LM393.

## HW-01 — Hai mẫu cách nhau 2–3 cm chỉ gạt mẫu đầu (2026-11-25)

- Base commit: `f56f416`; đã sửa trong `sorter_fsm.h`, `main.cpp`.
- Nguyên nhân: (1) `SolenoidActuator::tick()` tắt xung cũ và bật ngay xung kế tiếp trong cùng millisecond nên `changed == false`, solenoid không nhả để hồi về; (2) `on_time_ms = 500 ms` + timing budget ToF `40 ms` + `CLEAR_COUNT = 2` không kịp hồi giữa hai mẫu sát nhau.
- Sửa: thêm `min_off_time_ms` (mặc định `120 ms`) và cơ chế tách pha nhả (`has_released_`) trong `SolenoidActuator`; hạ `on_time_ms = 220 ms`, `CLEAR_COUNT = 1`, ToF `15 ms` (~66 Hz), `DETECT_DELTA_MM = 6.0`, `CLEAR_DELTA_MM = 5.0`.
- Gate 0: `g++ -std=c++17 -Wall -Wextra -Werror -fsyntax-only tests/test_sorter_fsm.cpp` (`test_back_to_back_retract_gap`).

## HW-02 — `VL53L4CD` (`0xEBAA`) kẹt cờ `i2c_error` sau soft-reset (2026-11-25)

- Base commit: `f56f416`; đã sửa trong `vl53l1x.cpp`.
- Nguyên nhân: soft-reset (`writeReg(0x0000, 0x00)`) làm slave NACK hợp lệ, nhưng cờ `i2c_error = true` không được xóa trước khi đọc trạng thái boot nên `VL53L1X::init()` trả về `false` dù chip đã boot (`0x03`).
- Sửa: xóa `i2c_error` và thông tin chẩn đoán I2C sau soft-reset và sau khi xác nhận `booted == true`.

## ENV-02 — `picotool.exe` bị Windows Device Guard chặn (2026-11-25)

- Hiện tượng: bước `POST_BUILD` của Ninja gọi `picotool.exe` thất bại với mã `4551` (App Control / Device Guard).
- Xử lý: giữ nguyên chính sách máy; sau khi `BangTaiPhanLoai.elf` liên kết xong, xuất `.bin` qua `arm-none-eabi-objcopy -Obinary` và đóng gói `.uf2` RP2350-E10 bằng Python để nạp `BOOTSEL`.

## UX-01 — Thông số Web phụ thuộc nhau & lệ thuộc mốc `H0` (2026-11-25)

- Nguyên nhân: hai ô nhập ToF cho Trạm 1/2 dùng chung điểm ranh giới `T_ML` và suy ngược từ `H0` chung trên trình duyệt, gây lỗi khi hai cảm biến gắn lệch độ cao hoặc muốn để khe đệm sai số ToF.
- Sửa (`D-14`): chuyển sang cấu hình 2 khoảng chiều cao độc lập (`L=[l_min_mm, l_max_mm]`, `M=[m_min_mm, m_max_mm]`) dùng `H0` riêng từng cảm biến; `classify_ranges()` trả `S` cho khe đệm.
- Gate 0: `tests/test_sorter_core.cpp` + `dashboard/tests/test_serial_bridge.py` (`test_station_config_api_and_serial_format`).

## SPEC-01 — Ví dụ trung vị không khớp AC (2026-11-25)

- Base commit: `f56f416`; bản sửa chưa commit.
- Nguyên nhân: SPEC-SORT §9 ghi median=50.1/h=49.9 và không phân biệt mẫu nền 99 với mẫu mép 75; AC02 lại yêu cầu h=50.
- Ảnh hưởng: test bộ lọc có thể chọn sai cửa sổ mẫu. Sửa §9 thành nền 99, bỏ mép 75, median ba mẫu còn lại=50/h=50; không sửa bản chuyển đổi nguồn.
- Gate 0: đối chiếu SORT-AC02 và SPEC-SORT §9. Test lõi phân loại mới ở `tests/test_sorter_core.cpp` chưa bao phủ bộ lọc.

## SPEC-02 — Ví dụ JSON không parse được (2026-11-25)

- Base commit `f56f416`; chưa commit. Năm block JSON của SPEC-MQTT/CALIB chứa comment hoặc nhiều object nối tiếp, trái kết quả tự kiểm bàn giao.
- Sửa: đưa chú thích ra ngoài fence, tách từng bản tin; không đổi payload. Ảnh hưởng: ví dụ copy/paste để kiểm tra giao thức.
- Gate 0: lấy từng fence json trong `docs/specs/*.md`, parse bằng `ConvertFrom-Json -ErrorAction Stop`: 7/7 đạt sau sửa.

## ENV-01 — Host C++ test bị Application Control chặn (2026-11-25)

- Base commit: `f56f416`; chưa commit. GCC cần `C:\msys64\ucrt64\bin` trong PATH để compile/link.
- Compile/link đạt nhưng Windows Application Control từ chối chạy EXE trong TEMP. `$LASTEXITCODE` giữ 0 của compiler nên không được dùng làm bằng chứng runtime pass.
- Phạm vi: kiểm chứng host mới; không thay đổi chính sách máy. Gate: chạy test trên host được phép, xác nhận tiến trình thực sự khởi chạy và kết thúc 0. Hiện chỉ syntax/warnings và 5 test Python cũ đạt.

Đối chiếu ngày 2026-11-22, mã nguồn tại commit `e181c0066717eb72ece27c525e25bb6a32bf7b2c`. Các mục dưới đây là kết quả chẩn đoán, chưa sửa firmware.

## DBG-01 — Chạy MicroPython bằng Python Windows

- Nguyên nhân: chạy `main_micropython.py` bằng Python trên máy tính; `machine` là API của MicroPython trên bo. Bo đã trả log C++ qua COM6 trong phiên kiểm tra.
- Ảnh hưởng: `ModuleNotFoundError: No module named 'machine'`; lệnh Python không chạy trên bo đang dùng firmware C++.
- Kiểm tra: đối chiếu lệnh gọi Python và `main_micropython.py:17`; đọc COM6 thấy các dòng `TRAM1: d=... TRAM2: d=...` tương ứng `main.cpp`.
- Xử lý: dùng Serial Monitor để xem C++; chỉ dùng REPL khi bo đã nạp MicroPython và driver phù hợp cảm biến. Không cài gói `machine` trên Windows để chữa lỗi này.

## DBG-02 — Chân cảm biến thứ hai khác nhau giữa các bản

- Nguyên nhân: `main.cpp` dùng SDA GP6/SCL GP7; `test.cpp` và `main_micropython.py` dùng SDA GP2/SCL GP3.
- Ảnh hưởng: đổi bản firmware mà giữ nguyên dây có thể làm trạm 2 báo lỗi dù cảm biến vẫn hoạt động.
- Gate 0: `Select-String -Path main.cpp,test.cpp,main_micropython.py -Pattern 'TOF2_SDA_PIN|TOF2_SCL_PIN|i2c1 = I2C'`.
- Xử lý: đối chiếu dây và cấu hình trước khi nạp `TestToF`; chưa đổi chân hoặc nạp firmware trong đợt nghiên cứu này.

## DBG-03 — Cổng COM trong hướng dẫn chạy cũ không trùng thiết bị

- Nguyên nhân: `monitor.bat` cố định COM5; thiết bị USB được xác nhận là COM6 trong phiên này, COM3/COM4 là Bluetooth. Số COM có thể đổi khi cắm lại.
- Ảnh hưởng: không thấy log hoặc mở sai cổng. MicroPico từng kẹt ở “Closing port…”; rút/cắm lại USB đã cho phép đọc COM6.
- Gate 0: `[System.IO.Ports.SerialPort]::GetPortNames()` và `Get-ItemProperty 'HKLM:\HARDWARE\DEVICEMAP\SERIALCOMM'`.
- Xử lý: chọn cổng USB hiện tại, chỉ mở một Serial Monitor/MicroPico tại một thời điểm; xem `debug-cam-bien.md`.

## INT-01 — Tích hợp dashboard (2026-11-23)

- Đường dẫn: bản vá gốc mặc định `PEGATRON_IOT_DIR=../pegatron-iot`; trong repo này dashboard nằm ở `dashboard/`, đã đổi mặc định trong `CMakeLists.txt`.
- Lệnh điều khiển: backend khóa lệnh khi `estop` là `null`; firmware không có đầu vào E‑STOP nên thêm `PEGATRON_ESTOP_ABSENT=1` (rủi ro được người vận hành chấp nhận, xem docs/dashboard.md).
- Chưa thử trên Pico thật: chỉ có build firmware (Pico SDK 2.3.1) và 10 test backend đạt.

## DBG-04 — Danh sách Wi‑Fi mô phỏng bị hiểu là quét thật (2026-11-23)

- Nền mã: `73d363b`; bản sửa đang ở working tree, chưa commit.
- Nguyên nhân: launcher chọn `sorter-sim`; simulator trả ba SSID cố định nhưng hộp thoại ghi “Wi‑Fi của thiết bị”, không cho biết nguồn.
- Ảnh hưởng: tên mạng khác Windows; thao tác giả lập có thể bị hiểu là đã cấu hình Pico thật.
- Xử lý: khi mô phỏng, backend dùng Windows WLAN API để quét thật, trả nguồn `windows`, giao diện chỉ xem và backend từ chối kết nối giả. Thiết bị thật giữ luồng MQTT và nguồn `device`. Xóa danh sách cũ ngay khi quét lại; lỗi không dùng dữ liệu mẫu để thay thế.
- Lỗi phát hiện qua trình duyệt: lần quét Windows đầu tiên có thể chậm hơn giới hạn HTTP 15 giây, khiến giao diện báo lỗi dù backend lấy được mạng. Chuyển quét sang luồng nền, trả mã yêu cầu ngay và chờ kết quả tối đa 45 giây trên giao diện.
- Gate 0: `cd dashboard; .\.venv\Scripts\python.exe -m unittest discover -s tests -v` (14 test đạt); `node --check dashboard/static/wifi.js` từ gốc repo. Test bao gồm nguồn, offline simulator, chặn kết nối giả, lỗi quyền, giữ luồng MQTT máy thật, phản hồi ngay khi Windows quét chậm, gộp SSID, Unicode và giải phóng bộ nhớ native sau timeout.
- Kiểm tra thực tế: trình duyệt tại `http://127.0.0.1:8000` hiển thị năm mạng thật, quét lại thành công, xóa danh sách cũ và giữ chế độ chỉ xem. Chưa xác nhận quét/chuyển mạng trên Pico. Không suy ra phần cứng đã kết nối từ kết quả quét của Windows.
## DBG-05 — Mức kích relay HW-482 và tương thích 3,3 V (2026-11-28)

- Tiếp điểm NC module đang điều khiển cuộn MY4, nên mất nguồn module có thể cấp điện cho MY4. E-STOP NC riêng đã được người dùng xác nhận cắt cuộn MY4.
- Người dùng xác nhận nối IN xuống GND làm relay hút; firmware đặt `RELAY_ACTIVE_LEVEL=0`. Khả năng nhả relay ở mức 3,3 V và trạng thái IN khi thả nổi chưa được xác minh; không coi module là mạch dừng an toàn.
- Gate 0: object firmware biên dịch thành công; trước khi vận hành cần kiểm tra GP26 mức 3,3 V làm relay nhả khi ngắt tải, sau đó kiểm tra cả lúc bật/mất nguồn và các nút trên thiết bị thực tế. E-STOP NC độc lập cắt cuộn MY4.

## DBG-06 — Log USB và trạng thái E-STOP trên web (2026-11-28)

- Bản cũ chưa chuyển dòng console USB vào web; serial bridge cũ báo E-STOP không rõ và xác nhận lệnh sau khi ghi COM, không phải xác nhận từ Pico.
- Thêm chế độ chỉ chuyển log USB, dùng MQTT Wi-Fi trực tiếp cho điều khiển và E-STOP; launcher không còn bật tùy chọn bỏ qua E-STOP. Log chỉ được lưu khi các kết nối đang hoạt động; không dùng serial bridge cũ làm xác nhận an toàn.
- Gate 0: kiểm tra log SQLite và API, test serial bridge, biên dịch object firmware và kiểm tra cú pháp JavaScript. Chưa kiểm thử Pico thực tế.

## DBG-07 — Launcher BAT lỗi cú pháp khi mở dashboard (2026-11-28)

- Dấu ngoặc trong lệnh `echo` nằm trong khối điều kiện BAT gây lỗi cú pháp; thời gian chờ hai giây cũng không đảm bảo web sẵn sàng.
- Đã sửa câu báo, chờ API sẵn sàng và mở lại phiên đang chạy khi nhấp lần nữa. Gate 0: chạy BAT hai lần và kiểm tra API `pico-01` cùng kết nối broker. Chưa xác nhận Pico online.

## DBG-08 — Tên driver lệch chip ToF: `vl53l1x.*` thực chất chạy VL53L4CD (2026-12-01)

- Lệch: file/lớp tên `VL53L1X` nhưng chip lắp là VL53L4CD (ID `0xEBAA`); driver tự viết chép bảng init ST, setDistanceMode là stub, dễ sửa nhầm theo datasheet VL53L1X.
- Sửa: thay bằng thư viện ST ULD (`lib/vl53l4cd`, D-19), wrapper `vl53l4cd.h/.cpp` giữ API cũ; `ranging_data.sigma_quarter_mm` → `sigma_mm`, `init(true)`/`read(false)` → `init()`/`read()`.
- Rủi ro: ULD đọc kết quả bằng 6 giao dịch I2C riêng (driver cũ đọc 1 burst 15 byte). Ở 50 kHz mỗi mẫu tốn khoảng 8–10 ms bus mỗi cảm biến; nếu log báo vòng lặp chậm hoặc LM393 trễ, cân nhắc nâng `I2C_BAUDRATE` lên 100 kHz.
- Gate 0: build `BangTaiPhanLoai TestToF TestServoTram1` sạch; trên máy, log phải in `ToF READY model=0xEBAA` cho cả hai trạm.
- Kết quả nạp 2026-12-01 (COM6): cả hai trạm `ToF READY model=0xEBAA`. Băng trống, 48 mẫu log/trạm: T1 99,0 mm SD 1,38 mm; T2 98,7 mm SD 1,71 mm (min–max 96–103). Sau boot T1 bị `NO_ACK` ở `MODEL_ID` ~10 s rồi tự lên; T2 một lần `TOF NO FRAMES` rồi tự khởi tạo lại; 30 s sau đó không lỗi. NO_ACK ở giao dịch đầu tiên không phụ thuộc thư viện → nghi dây/nguồn/XSHUT T1.

## DBG-09 — ToF VL53L4CD nhảy số / kẹt status=2 (2026-12-01)

- Quan sát COM6: T1 `raw=0 status=2 sigma=10 bad=1405` nhưng vẫn `sensor_ok` → không bao giờ init lại; cả hai trạm `C1=0` (H0 chưa hiệu chuẩn) nên `tot=0`, lượt chạy 6L/5M/6S không được đo.
- Nguyên nhân phía code: `VL53L4CD_GetResult` (ULD) đọc 6 giao dịch rời (~7 ms ở 50 kHz) → status và distance có thể thuộc 2 khung khác nhau; ULD không loại khung 0 SPAD (còn chia cho 0).
- Sửa: `VL53L4CD::read()` đọc burst 15 byte 0x0089..0x0097 (`VL53L4CD_RdMulti` trong `platform.c`), khung 0 SPAD → status 255; `tofRead` thêm `SENSOR_STUCK_MS=2000`: có khung nhưng không mẫu hợp lệ 2 s → `TOF STUCK` → reset XSHUT + init lại. Xóa driver cũ `vl53l0x.cpp/.h` (không target nào dùng).
- Gate 0: build ELF 3 target OK (picotool bị Device Guard chặn bước UF2, code 4551 — dùng `flash.bat`, nhánh objcopy). Chưa kiểm trên máy.
- 2026-12-01 12:45: Device Guard chặn cả `picotool load` → `flash.bat` không tự reset được, phải giữ BOOTSEL. Log COM6 sau khi board khởi động lại: 2 trạm READY, không `LOI/STUCK/NO FRAMES`, nhưng `C1 REFUSED n=30 IR=1` cả 2 trạm (LM393 báo có vật, `LM=0(V)`) → H0 giữ giá trị danh nghĩa 107/106 trong khi băng trống đọc ~94–100 mm; chưa xác nhận bản đang chạy có phải bản 12:45.
- Đã nạp được bản 12:45 (không cần picotool): mở COM6 ở 1200 baud (lệnh `Open` báo lỗi "device does not exist" nhưng Pico vẫn vào BOOTSEL), chờ ổ `RP2350` rồi copy `build/BangTaiPhanLoai.uf2`. Nguyên nhân chặn: Smart App Control (CodeIntegrity 3077) chặn `picotool.exe` không ký số. Sau nạp: không lỗi ToF, băng trống ~98 mm; `c` vẫn `C1 REFUSED IR=1` cả 2 trạm.
- 2026-12-01 (lần nạp sau): T1 có đợt `model=0xEAAA`/`BOOT_TIMEOUT`, T2 có `STUCK raw=65535` và `NO FRAMES` → dữ liệu I2C hỏng, sau đó tự hồi phục. Gửi `c` khi `LM1/LM2=(-)` vẫn ra `NO FRAMES` cả 2 trạm + `C1 REFUSED n=0 IR=1`. Giả thuyết (chưa kiểm chứng): `runCalibC1` dừng băng tải → nhiễu đóng/ngắt relay/động cơ làm mất khung ToF và nháy LM393 (`ir_seen` không chống dội). Phép thử: ngắt nguồn động cơ/relay rồi gửi `c`.
- Đã ngắt nguồn động cơ, gửi `c`: ToF lấy đủ 30/30 mẫu, không `NO FRAMES` → xác nhận mất khung ToF trước đó do nhiễu động cơ/relay. C1 vẫn `REFUSED IR=1` vì LM393 cả 2 trạm đọc DO=0 (`LM=0(V)`) khi băng trống; nghi module LM393 mất nguồn hoặc quá nhạy.
- 13:01–13:05 (động cơ bật lại): T1 không khởi tạo được, lặp `stage=MODEL_ID model=0xEAAA` (đúng là 0xEBAA → bit thấp nhất byte đầu đọc thành 0, lỗi lặp y hệt, không ngẫu nhiên) → 6 vật L không được đẩy (`T1 push=0`), T2 `miss=1`. Tắt động cơ thì T1 bình thường. Nghi: tín hiệu I2C0 (dây T1) yếu/sườn lên chậm hoặc lệch GND khi động cơ kéo dòng. Script capture cũ lỗi chỉ số `0..-1` làm mất log 13:01–13:03 (đã sửa).

## DBG-10 — Wrapper ULD đọc ID trước khi chip boot xong → kẹt `0xEAAA` (2026-12-01, sửa chẩn đoán DBG-09)

- **Đính chính:** lỗi `model=0xEAAA` / `NO FRAMES` lặp ở DBG-09 **không phải do nhiễu động cơ**. Đọc `FIRMWARE__SYSTEM_STATUS (0x00E5)` cho thấy T1 đứng ở `0x02` (chưa boot); khi chưa boot, `0x010F` đọc ra `0xEAAA`/`0xEB00`.
- Nguyên nhân: `VL53L4CD::init()` gọi `VL53L4CD_GetSensorId` (ULD không chờ boot) ngay sau XSHUT và chỉ nhận đúng `0xEBAA`. Driver cũ (`470fc35:vl53l1x.cpp`) nhận byte cao `0xEA`/`0xEB` rồi **reset mềm 0x0000 (0→1)** và chờ `0x00E5==3` → tự thoát trạng thái kẹt, nên chạy được.
- Sửa: `init()` chờ `0x00E5==3` tối đa ~110 ms, nếu sau 10 ms chưa xong thì reset mềm như driver cũ, rồi mới đọc ID (vẫn bắt buộc `0xEBAA`).
- Gate 0 (13:12): nạp lại, 40 s: 2 trạm `ToF READY 0xEBAA`, tự `CALIB C1 H0=98.0 ready=1` cả 2, `LOI/STUCK/NO FRAMES = 0`, T1 95–102 mm, T2 94–102 mm.
- Bài học: khi thay driver, so từng bước init với driver cũ đang chạy được (reset mềm, chờ boot, điều kiện ID) trước khi đổ cho phần cứng.
- 13:20: "lại không nạp được" do tiến trình capture COM6 nền của agent (PowerShell, bắt đầu 13:13) bị bỏ lại khi phiên Claude khởi động lại, vẫn giữ COM6 và tự mở lại cổng sau mỗi lần Pico reset → các công cụ khác báo `Access denied`. Đã kill. Quy tắc: tắt capture nền trước khi kết thúc lượt/nhờ người dùng nạp; nạp trong VS Code vẫn bị Smart App Control chặn picotool → dùng BOOTSEL + copy UF2.
- 13:20–13:25: 3 lượt 6L/5M/6S (log Serial Monitor người dùng) đều `SYNC=(0,0)`, không có `DO XONG`: `NO FRAMES` lúc băng trống → `SensorLost` → `lose_sync` (D-18). Sửa theo D-20, test cũ `three_m_then_three_s` cập nhật kỳ vọng. T2 trong lượt M có ~10 s `STUCK status=2 raw=0` liên tục (cảm biến không nhận phản xạ) — kiểm tra dây/góc T2. Nạp 13:25: `SYNC=(1,1)`, C1 2 trạm ready.

### 2026-12-02 — `TestToFKalman`: T2 `INIT_FAIL stage=BOOT` do pin map cũ của `test.cpp`
- Triệu chứng: firmware đánh giá Kalman (chép khung `test.cpp`) chỉ có T1; T2 `BOOT_TIMEOUT rc=-2 model=0x0000`.
- Nguyên nhân: `test.cpp` vẫn để T2 ở GP2/GP3 và không điều khiển XSHUT. `main.cpp` dùng T2 = GP6/GP7, XSHUT T1 = GP2, T2 = GP8.
- Sửa: `tof_kalman_eval.cpp` dùng pin map của `main.cpp` + reset XSHUT trước init. `test.cpp` (`TestToF`) **vẫn sai**, chưa sửa.
- Gate 0: lệnh `p` in `# T1/T2 READY model=0xEBAA`; khi đổi chân GP, `rg -n "SDA_PIN|SCL_PIN|XSHUT" *.cpp` phải khớp `main.cpp`.

### 2026-12-02 — H0 T2 sai 2,5 mm che bởi ngưỡng; T1 `STUCK status=2`
- D-23 đặt H0 T2=97,58, nhưng băng chạy đo được 100,1 mm (2 phiên). Ngưỡng T2 (11/28) được chỉnh để bù cho H0 sai → vật L sát ngưỡng → `Ambiguous` 4/5. Sửa H0 mà giữ ngưỡng cũ thì lỗi chuyển sang S (đã replay). Sửa: D-25 chốt H0 + ngưỡng cùng nhau.
- Gate 0: `fixed_baselines_measure_objects_from_startup`, `station_2_s_and_m_calibration` khóa H0/ngưỡng; `tools/kalman_replay.py` có bản sao `FIXED_H0_MM`/ngưỡng phải sửa cùng `sorter_core.h`.
- Sau khi nạp D-25: T1 lặp `TOF STUCK status=2 raw=0 sigma=10` → reset → READY (không nhận phản xạ); T2 bình thường; vài phút trước T1 vẫn đo được. Chưa xác định nguyên nhân (vị trí/che/dây T1), cùng triệu chứng T2 ghi ở mục DBG-10.
- Log người dùng 09.39–09.45 đều `SYNC=(0,0)` từ đầu file → firmware không đo vật; phải gõ `a`/`b` khi băng trống.

### 2026-12-02 — Kiểm chứng D-25: 2 ToF cùng mất frame; servo T1 gạt hụt vật S
- 2 trạm mất frame khoảng 1 s **cùng thời điểm** (221,3 s; 274,5 s), dù khác bus I2C và khác core → nguyên nhân chung (nguồn/mass/EMI), không phải lỗi riêng sensor T1. Lần 274,5 s làm sót vật S thứ 5 ở cả 2 trạm; sau đó T1 `STUCK status=2` 11 lần (910 frame lỗi).
- T1 `IR PUSH` 4 vật S (262,7/265,4/268,0/270,6 s) nhưng 3 vật xuất hiện ở T2 khoảng 4 s sau (T2 h 7,3/13,3/9,3) → servo T1 gạt hụt vật S (cơ khí/thời điểm), detector đúng.
- Gate 0: log frame `r` + `python tools/kalman_replay.py <log>`: in gaps > 150 ms từng trạm; ánh xạ vật T1→T2 theo độ trễ khoảng 3,9–4,0 s.

### 2026-12-02 — D-27 tự SYNC không kích hoạt; Smart App Control chặn picotool
- Triệu chứng: băng trống, T1 đọc 96–100 mm, LM tắt, `SYNC=(0,0)` khoảng 19 s mà không có `AUTO SYNC OK`.
- Nguyên nhân: `stationPathClear` dùng raw `distance_mm` + `has_valid_target`; ngưỡng H0−clear (95,9/96,1 mm) nằm trong dải nhiễu raw → log băng trống 45 s cắt chuỗi "trống" 37 (T1) / 29 (T2) lần, Kalman 0 lần. Sửa: dùng `kf_mm`, có mẫu hợp lệ ≤ 100 ms. **Chưa nạp được.**
- Chặn môi trường: từ 10:2x, Smart App Control chặn `picotool.exe` → không nạp được bằng `picotool load -f`, và cả bước tạo UF2 sau link (`ninja` FAILED code 4551). UF2 trong `build/` vẫn là bản 10:21 (D-27 dùng raw).
- Sự cố do agent: gửi `p` (dự định cho TestToFKalman) vào firmware chính → băng PAUSE; đã gửi `p` lại → RUNNING. Quy tắc: kiểm tra firmware đang chạy trước khi gửi phím.
- Cách vượt (10:4x): `tools/elf2uf2.py` tạo UF2 từ ELF, giống từng byte UF2 của picotool (`--check` khớp 4/4: TestToFKalman, TestToF, TestRelay, TestTwoServos). `ninja -k 0` vẫn link được ELF dù bước picotool lỗi. Nạp: BOOTSEL (hoặc mở COM ở 1200 baud) → chép UF2 vào ổ `RP2350`.
- D-28 thay luôn bản sửa D-27 `stationPathClear`/`kf_mm` ở trên: không còn khóa nên không cần tự SYNC.
