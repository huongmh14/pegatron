# Kế hoạch: Kalman từng frame cho VL53L4CD (bản đánh giá riêng)

Trạng thái (2026-12-02): bỏ qua bước 0, bước 2 và 4 đã có code (`tof_kalman.h`, `tests/test_tof_kalman.cpp`, target `TestToFKalman`), build OK, **chưa chạy trên phần cứng**. Liên quan D-21 (giữ firmware hiện tại làm đối chứng V1).

## 1. Hiện trạng

| Thành phần | Vị trí | Ghi chú |
|---|---|---|
| Đọc frame | `main.cpp` `tofRead()` | raw + `range_status`; frame lỗi bị loại, không lọc |
| Lọc theo vật | `sorter_core.h` `kalman_of()` | Q=0, x0=median, gate 3σ → thực chất là trung bình có trọng số, chạy 1 lần/vật |
| Phát hiện vật | `ItemDetector` | so raw với `H0 - detect_delta_mm` (5 mm) |
| Thông số sensor | `vl53l4cd.h` | budget 25 ms, sigma ngưỡng 6 mm, có `sigma_mm`, `signal_kcps` mỗi frame |

Chưa có: lọc dòng frame liên tục, R thích nghi theo `sigma_mm`, số liệu nhiễu tách theo nguồn.

## 2. Bước 0: Đo nhiễu trước khi lọc

Kalman chỉ làm giảm nhiễu đo (Gauss), không sửa được mất frame/lỗi I2C do motor/relay (xem conflicts-and-bugs). Vì vậy phải tách hai loại nhiễu trước.

- Log CSV từng frame: `t_ms, raw, status, sigma_mm, signal_kcps`, ở 4 điều kiện: motor tắt / motor chạy × băng trống / khối chuẩn (20, 40, 60 mm).
- Cần có: σ, bias, tỉ lệ status≠0, tỉ lệ spike (|d - median| > 3σ).
- Quyết định:
  - Phần lớn là σ Gauss → làm tiếp bước 1.
  - Phần lớn là spike/mất frame → ưu tiên gate + phần cứng (dây I2C, tụ, tách nguồn motor). Kalman chỉ phụ.
  - Thử rẻ trước: budget 25 → 33/50 ms (σ ~ 1/√budget). Đánh đổi là ít mẫu trên mỗi vật, cần kiểm tra số mẫu còn ≥ `min_valid_samples`.

## 3. Thiết kế bộ lọc (header thuần C++, `tof_kalman.h`)

Mô hình 1D random walk, mỗi trạm một instance:

```
predict: P = P + Q
gate   : v = z - x ; S = P + R ; nếu v² > G²·S → loại (đếm reject)
update : K = P/S ; x += K·v ; P = (1-K)·P
R      = max(sigma_mm², R_min)      // R thích nghi theo sensor
reset  : ≥ N_reset frame liên tiếp bị loại cùng phía → x = z, P = R   // bắt kịp mép vật
status≠0 hoặc mất frame → chỉ predict, không update
```

Tham số khởi đầu (chỉnh lại theo log bước 0): `Q = 0.05 mm²`, `R_min = 1 mm²`, `G = 3`, `N_reset = 2`.

Không cấp phát động, `constexpr`, tự kiểm tra bằng `static_assert` theo kiểu `tests/test_sorter_core.cpp`:
1. Hằng số + nhiễu → σ ra < σ vào.
2. 1 spike +50 mm → bị gate, x không đổi.
3. Bước 100 → 60 mm → bắt kịp trong ≤ N_reset+1 frame.
4. status≠0 → không update.

## 4. Phiên bản đánh giá riêng

Không sửa `main.cpp`/`BangTaiPhanLoai.uf2` trong giai đoạn đánh giá.

| Thành phần | File | Vai trò |
|---|---|---|
| Bộ lọc | `tof_kalman.h` | header dùng chung, sau này `main.cpp` include lại |
| Firmware đánh giá | `tof_kalman_eval.cpp` → target `TestToFKalman` trong `CMakeLists.txt` | 1–2 trạm, in CSV `t_ms,st,raw,status,sigma,signal,kf,P,K,v,gated,reset`; lệnh serial `q/r/g/n` đổi tham số khi đang chạy |
| Test | `tests/test_tof_kalman.cpp` | static_assert như mục 3 |
| Replay offline | `tools/kalman_replay.py` | đọc CSV raw, chạy lại bộ lọc với lưới Q/R/G/N, xuất bảng metric; dùng chung log cho V1/median/MSW-RG (D-21) |

Branch riêng: `feat/tof-kalman-eval`, tạo sau khi commit/stash cây làm việc hiện tại.

## 5. Kịch bản đo và tiêu chí đạt

| # | Kịch bản | Metric | Đạt khi |
|---|---|---|---|
| E1 | Tĩnh, băng trống + 3 khối chuẩn, motor chạy | σ_kf / σ_raw, bias | σ giảm ≥ 50%, \|bias\| ≤ 1 mm |
| E2 | Đặt/nhấc khối (bước) | số frame để \|x - z\| ≤ 1 mm | ≤ 3 frame (≈ 75 ms @ 25 ms) |
| E3 | Spike/motor bật-tắt relay | tỉ lệ spike lọt qua | 0 spike > 5 mm lọt vào x |
| E4 | Băng chạy, mỗi loại L/M/S 10 lượt | độ lệch chuẩn h mỗi vật, tỉ lệ phân loại đúng | độ lệch chuẩn h giảm, độ chính xác ≥ V1 |
| E5 | Như E4 | trễ t0 phát hiện so với raw | ≤ 1 frame. Nếu lớn hơn thì detector vẫn dùng raw |
| E6 | Như E4 | `loop_max_us` | không tăng đáng kể (< 50 µs) |

E4–E6 so sánh 3 phương án trên cùng log: **V1 hiện tại**, **V1 + Kalman frame cho h**, **Kalman frame cho cả phát hiện**.

## 6. Tích hợp (chỉ khi E1–E6 đạt)

- Thêm cờ `USE_FRAME_KALMAN` (mặc định 0) trong `main.cpp`. `tofRead()` gọi `kf.step(z, sigma, status)`.
- Phương án an toàn: detector vẫn dùng raw (không trễ timing servo), chỉ thay mẫu đưa vào ước lượng h. `kalman_of()` theo vật giữ nguyên hoặc bỏ nếu thừa.
- Thêm `d_kf` vào dòng `DO XONG` (khoảng trống log đã biết).
- Ghi D-xx vào `docs/decisions.md`, kết quả vào `docs/progress.md`.

## 7. Thứ tự

1. Bước 0: viết firmware CSV raw (target đánh giá chạy ở chế độ Kalman tắt) + log 4 điều kiện.
2. `tof_kalman.h` + test static_assert.
3. `tools/kalman_replay.py`, dò Q/R/G/N offline.
4. Bật Kalman trong `TestToFKalman`, chạy E1–E6 trên phần cứng.
5. Quyết định tích hợp theo mục 6.

## 8. Kết quả (2026-12-02)

**Dữ liệu:** firmware chính, băng chạy, detector raw, log từng frame (`r`), 15 vật `LLLLLMMMMMSSSSS` đi qua cả 2 trạm (khoảng 14.700 frame/trạm). Replay bằng `tools/kalman_replay.py`. Bản Python của detector khớp từng `DO XONG` firmware (T2 15/15, T1 5/5 trước khi mất SYNC). Kalman Python khớp cột `kf` của firmware ±0,005 mm, trừ đầu log và 2 khoảng hở log.

| Cấu hình | T1 đúng | T2 đúng | Ambiguous | Trễ t0 T1/T2 | σ băng trống T1/T2 |
|---|---|---|---|---|---|
| raw (V1) | 15/15 | 11/15 | 4 (vật L ở T2, h 27,6–29,0 sát `l_min`=28) | 0 | 1,40 / 1,11 mm |
| Q=0,05 g=3 n=2 (mặc định cũ) | 15/15 | 13/15 | 2 | 32 / 17 ms | 0,43 / 0,42 |
| **Q=0,01 g=2 n=2 (chọn)** | **15/15** | **15/15** | **0** | **11 / 20 ms** | **0,34 / 0,39** |

Không cấu hình nào sinh vật giả hoặc bỏ sót vật. Lý do chọn gate 2: `gate·√(P∞+R)` = 4,1 mm < `detect_delta` 5 mm, nên vật S cao 5–6 mm vẫn kích reset (test `smallest_item_edge_resets`). Gate 3 = 6,2 mm sẽ hấp thụ dần vật đó.

**Giới hạn:** mỗi nhóm chỉ có 5 vật/trạm. Vật L ở T2 vẫn sát ngưỡng (h = 28,4–32,3 mm, `l_min` = 28). Ngưỡng đề xuất từ dữ liệu có nhãn: M/L ≈ 24,5 mm (M max 21,9, L min 27,6), chưa áp dụng.

**Áp dụng:** `USE_FRAME_KALMAN 1` trong `main.cpp`, tham số mặc định trong `tof_kalman.h`. Phím `f` đổi về raw khi chạy, `r` bật log frame. Dòng `DO XONG` có thêm `src=kf|raw`.

### 8.1 Sửa H0 và ngưỡng (D-25)

Thấy vật L ở T2 bị `Ambiguous` → nguyên nhân gốc không phải nhiễu mà là H0 của T2 sai. Băng chạy, băng trống: T2 = 100,08 mm (khoảng 14.300 frame) và 100,13 mm (log người dùng `09.39.25`), trong khi cố định 97,58. T1 = 98,59 / 99,32 → 98,9. Với H0 mới, cùng một vật T2 đọc cao hơn T1 khoảng 2 mm, nên ngưỡng tách riêng từng trạm: T1 S/M=13, M/L=25; T2 S/M=15, M/L=27,5. Log 3 size của người dùng (`09.43`/`09.44.13`/`09.44.49`, chỉ có dòng trạng thái 2 Hz, `SYNC=(0,0)`) cho trung vị T1 L/M/S 27,9/18,9/7,9, T2 30,6/21,1/10,1, nằm đúng các khoảng này.

Replay 15 vật: raw 30/30, Kalman 30/30, khoảng cách tối thiểu từ vật tới ngưỡng ≥ 2,8 mm (trước 0,4 mm). Với ngưỡng đúng, gần như mọi cấu hình Kalman trong lưới đều đạt 30/30. Giữ Q=0,01 g=2 n=2 vì nhiễu băng trống σ 0,34/0,41 mm, trễ khoảng 17 ms và thỏa ràng buộc gate < 5 mm.

### 8.2 Kiểm chứng live D-24 + D-25 (2026-12-02)

Firmware đã nạp, `SYNC=(1,1)`, detector `kf`, 15 vật `LLLLLMMMMMSSSSS`, log frame `r`.

| | T1 | T2 |
|---|---|---|
| Vật được đo | 14 (5L 5M 4S) | 13 (5L 5M 3S) |
| Phân loại đúng (Kalman, firmware) | **14/14** | **13/13** |
| Raw replay cùng log | 13/14 (S h=5,4 `Ambiguous`) | 13/13 |
| Khoảng h | L 28,7–31,9 · M 17,1–20,3 · S 6,6–9,8 | L 30,9–35,4 · M 20,6–23,4 · S 7,3–13,3 |
| σ băng trống raw → kf | 1,46 → 0,35 mm | 1,39 → 0,50 mm |

Replay Python trùng 27/27 `DO XONG` của firmware (h và status). Biên nhỏ nhất: S ở T2 h=13,3 (ngưỡng 15). Vật này trước đó bị T1 `PUSH` hụt, có thể bị lệch hoặc nghiêng.

Ngoài phạm vi Kalman: vật S thứ 5 bị sót do T1 và T2 **cùng** mất frame khoảng 1 s (t=274,5 s; lần trước ở 221,3 s), sau đó T1 `STUCK status=2`. T1 `PUSH` 4 vật S nhưng 3 vật vẫn tới T2.
