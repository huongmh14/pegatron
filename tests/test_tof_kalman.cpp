// Compile-time verification:
//   g++ -std=c++17 -Wall -Wextra -Werror -fsyntax-only tests/test_tof_kalman.cpp
#include "../tof_kalman.h"

namespace {

using tof_kalman::Filter;

// Nhieu gia lap +-2 mm quanh 100 mm, sigma sensor 2 mm.
constexpr double NOISE[10] = {2, -2, 1, -1, 2, -2, 0, 1, -1, 0};

constexpr bool smooths_noise() {
    Filter f;
    double max_err = 0.0;
    for (int i = 0; i < 40; ++i) {
        const double x = f.step(100.0 + NOISE[i % 10], 2.0, true);
        const double e = x > 100.0 ? x - 100.0 : 100.0 - x;
        if (i >= 20 && e > max_err) max_err = e;
    }
    return max_err < 1.0;   // raw lech toi 2 mm
}

constexpr bool gates_single_spike() {
    Filter f;
    for (int i = 0; i < 20; ++i) f.step(100.0, 2.0, true);
    const double x = f.step(150.0, 2.0, true);
    const bool spike_blocked = f.gated && !f.reset && x == 100.0;
    f.step(100.0, 2.0, true);
    return spike_blocked && f.rejects == 0;
}

constexpr bool follows_item_edge() {
    Filter f;
    for (int i = 0; i < 20; ++i) f.step(100.0, 2.0, true);
    f.step(60.0, 2.0, true);                      // frame 1: gate
    const double x = f.step(60.0, 2.0, true);     // frame 2: reset ve mep vat
    return f.reset && x == 60.0;
}

constexpr bool invalid_frame_holds() {
    Filter f;
    for (int i = 0; i < 5; ++i) f.step(100.0, 2.0, true);
    const double p0 = f.p;
    const double x = f.step(0.0, 0.0, false);
    return x == 100.0 && f.p > p0;
}

constexpr bool alternating_spikes_do_not_reset() {
    Filter f;
    for (int i = 0; i < 20; ++i) f.step(100.0, 2.0, true);
    f.step(150.0, 2.0, true);
    f.step(50.0, 2.0, true);
    return !f.reset && f.x == 100.0;
}

// Vat thap nhat detector con thay (detect_delta 5 mm) phai kich reset, khong bi hap thu dan.
constexpr bool smallest_item_edge_resets() {
    Filter f;
    for (int i = 0; i < 200; ++i) f.step(100.0 + NOISE[i % 10] * 0.5, 2.0, true);
    f.step(95.0, 2.0, true);
    const double x = f.step(95.0, 2.0, true);
    return f.reset && x == 95.0;
}

static_assert(smallest_item_edge_resets());
static_assert(smooths_noise());
static_assert(gates_single_spike());
static_assert(follows_item_edge());
static_assert(invalid_frame_holds());
static_assert(alternating_spikes_do_not_reset());

}  // namespace

int main() { return 0; }
