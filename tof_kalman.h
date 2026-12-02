#pragma once
// Kalman 1D tung frame cho VL53L4CD (docs/PLAN_KALMAN_TOF.md muc 3).
// Mo hinh random walk: x_k = x_{k-1} + w (Q), z_k = x_k + v (R = sigma_mm^2 cua sensor).
// - Gate: |z - x| > G*sqrt(P+R) -> spike, khong update.
// - Reset: n_reset frame lien tiep bi gate cung phia -> mep vat (buoc nhay that), x = z.
// - Frame loi (status != 0): chi predict, x giu nguyen.
// ponytail: Q co dinh; neu mat vat cong/nghieng thi can Q lon hon khi dang co vat (Q thich nghi).
#include <cstdint>

namespace tof_kalman {

// Chot 2026-12-02 tu replay 15 vat LLLLLMMMMMSSSSS x 2 tram (docs/PLAN_KALMAN_TOF.md muc 8):
// raw 26/30 dung, cau hinh nay 30/30, idle sigma 1.4 -> 0.35 mm, tre phat hien 11-20 ms.
// Rang buoc: gate*sqrt(P_inf+R) = 2*sqrt(0.2+4) = 4.1 mm < detect_delta 5 mm, de moi vat
// detector raw thay duoc deu kich reset; gate 3 (6.2 mm) se nuot vat S cao 5-6 mm.
// ponytail: R lay tu sigma_mm; neu sensor bao sigma > 2.4 mm thi nguong gate vuot 5 mm.
struct Config {
    double q_mm2 = 0.01;     // nhieu qua trinh: lon -> bam nhanh, it muot
    double r_min_mm2 = 1.0;  // san cho R khi sensor bao sigma 0..1 mm
    double gate = 2.0;       // so sigma cua innovation
    unsigned n_reset = 2;    // so frame gate lien tiep cung phia -> reset
};

struct Filter {
    Config cfg{};
    double x = 0.0, p = 0.0;
    bool ready = false;
    // Chan doan frame vua xu ly (in ra CSV)
    double k = 0.0, v = 0.0;
    bool gated = false, reset = false;
    unsigned rejects = 0;
    int reject_sign = 0;

    constexpr double step(double z, double sigma_mm, bool valid) noexcept {
        k = 0.0; v = 0.0; gated = false; reset = false;
        if (!valid) {
            if (ready) p += cfg.q_mm2;
            return x;
        }
        const double s2 = sigma_mm * sigma_mm;
        const double r = s2 > cfg.r_min_mm2 ? s2 : cfg.r_min_mm2;
        if (!ready) {
            x = z; p = r; ready = true;
            return x;
        }
        p += cfg.q_mm2;
        v = z - x;
        const double s = p + r;
        if (v * v > cfg.gate * cfg.gate * s) {
            const int sign = v > 0.0 ? 1 : -1;
            rejects = sign == reject_sign ? rejects + 1 : 1;
            reject_sign = sign;
            gated = true;
            if (rejects >= cfg.n_reset) {
                x = z; p = r; rejects = 0; reject_sign = 0; reset = true;
            }
            return x;
        }
        rejects = 0; reject_sign = 0;
        k = p / s;
        x += k * v;
        p *= 1.0 - k;
        return x;
    }
};

}  // namespace tof_kalman
