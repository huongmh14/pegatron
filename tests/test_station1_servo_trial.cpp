// Compile-time check (works where EXE is blocked):
//   g++ -std=c++17 -Wall -Wextra -Werror -fsyntax-only tests/test_station1_servo_trial.cpp
#include "../station1_servo_trial_logic.h"
#include "../sorter_core.h"

namespace {
using E = TrialEvent;
using S = TrialStage;

// Runs the gate from t0 to t1 (1 ms steps) with LM393 active in [on, off). Counts events.
struct Run {
    int push = 0, passed = 0, timed_out = 0, unmatched = 0, ready = 0;
};
constexpr void run(Station1TrialGate& g, Run& r, std::uint32_t t0, std::uint32_t t1,
                   std::uint32_t on, std::uint32_t off) {
    for (std::uint32_t t = t0; t < t1; ++t) {
        switch (g.tick(t, true, t >= on && t < off)) {
        case E::Push: ++r.push; break;
        case E::Passed: ++r.passed; break;
        case E::TimedOut: ++r.timed_out; break;
        case E::Unmatched: ++r.unmatched; break;
        case E::Ready: ++r.ready; break;
        default: break;
        }
    }
}

// Fixed timings so the scenarios below don't change when the firmware defaults are retuned.
constexpr Station1TrialGate base() {
    Station1TrialGate g;
    g.position_stable_ms = 20;
    g.wait_limit_ms = 1500;
    g.push_ms = 250;
    g.recover_ms = 200;
    g.clear_ms = 60;
    return g;
}

constexpr bool l_pushes_once_with_set_timings() {
    Station1TrialGate g = base();
    Run r;
    g.enqueue(true, 0);
    run(g, r, 0, 119, 100, 400);
    if (r.push != 0) return false;  // LM393 active 19 ms < 20 ms
    if (g.tick(120, true, true) != E::Push || g.stage != S::Extended) return false;
    if (g.tick(369, true, true) != E::None) return false;
    if (g.tick(370, true, true) != E::Returned) return false;  // 250 ms hold
    if (g.tick(569, true, true) != E::None) return false;
    if (g.tick(570, true, true) != E::Ready || g.stage != S::Idle) return false;  // 200 ms retract
    run(g, r, 571, 2000, 100, 400);
    return r.push == 0 && r.unmatched == 0 && g.q_count == 0;
}

constexpr bool early_lm393_retires_pending_ticket() {
    auto g = base();
    const auto early = g.reserve(0);
    const auto next = g.reserve(10);
    g.tick(100, true, true);
    if (g.tick(120, true, true) != E::NotReady || g.q_count != 1) return false;
    if (g.complete(early, true) || !g.complete(next, false)) return false;
    if (g.complete(next, true)) return false; // a decision is immutable
    g.tick(200, true, false);
    g.tick(260, true, false);
    g.tick(300, true, true);
    return g.tick(320, true, true) == E::Passed && g.q_count == 0;
}

constexpr bool s_m_pass_without_push() {
    Station1TrialGate g = base();
    Run r;
    g.enqueue(false, 0);
    run(g, r, 0, 1000, 100, 400);
    return r.push == 0 && r.passed == 1 && g.stage == S::Idle;
}

constexpr bool queue_keeps_order_l_m_l() {  // three items in flight before the first arrives
    Station1TrialGate g = base();
    Run r;
    g.enqueue(true, 0);
    g.enqueue(false, 10);
    g.enqueue(true, 20);
    run(g, r, 0, 700, 100, 400);
    if (r.push != 1 || r.passed != 0) return false;
    run(g, r, 700, 1100, 700, 900);
    if (r.passed != 1) return false;
    run(g, r, 1100, 2000, 1100, 1300);
    return r.push == 2 && r.timed_out == 0 && g.q_count == 0;
}

constexpr bool two_stations_keep_separate_queues() {
    Station1TrialGate first = base(), second = base();
    Run r1, r2;
    first.enqueue(true, 0);    // L at station 1
    second.enqueue(false, 0);  // L missed station 1, must pass station 2
    second.enqueue(true, 10);  // S must push at station 2
    run(first, r1, 0, 800, 100, 250);
    run(second, r2, 0, 400, 100, 200);
    run(second, r2, 400, 1000, 500, 600);
    return r1.push == 1 && r1.passed == 0 && first.q_count == 0 &&
           r2.push == 1 && r2.passed == 1 && r2.timed_out == 0 && second.q_count == 0;
}

constexpr bool lm393_never_arrives_times_out() {
    Station1TrialGate g = base();
    Run r;
    g.enqueue(true, 0);
    run(g, r, 0, 1499, 9999, 9999);
    if (r.timed_out != 0) return false;
    run(g, r, 1499, 1600, 9999, 9999);
    return r.timed_out == 1 && r.push == 0 && g.q_count == 0;
}

constexpr bool lm393_noise_is_ignored() {
    Station1TrialGate g = base();
    Run r;
    g.enqueue(true, 0);
    run(g, r, 0, 100, 10, 29);   // 19 ms glitch
    run(g, r, 100, 200, 130, 149);
    return r.push == 0 && r.unmatched == 0 && g.q_count == 1;
}

constexpr bool item_without_tof_decision_is_unmatched() {
    Station1TrialGate g = base();
    Run r;
    run(g, r, 0, 500, 100, 300);
    return r.unmatched == 1 && r.push == 0;
}

constexpr bool stuck_active_lm393_consumes_only_one_item() {
    Station1TrialGate g = base();
    Run r;
    g.enqueue(true, 0);
    g.enqueue(true, 0);
    run(g, r, 0, 1400, 0, 5000);  // LM393 never clears
    return r.push == 1 && g.q_count == 1;
}

// D-28: ToF lost mid-measurement -> that ticket never completes; its item passes, the next is served.
constexpr bool aborted_measurement_passes_next_item_pushes() {
    Station1TrialGate g = base();
    g.reserve(0);              // measurement aborted by ToF loss: never completed
    g.enqueue(true, 100);      // next item measured normally
    Run r;
    run(g, r, 200, 400, 250, 300);
    if (r.push != 0 || g.q_count != 1) return false;
    run(g, r, 400, 700, 450, 500);
    return r.push == 1 && g.q_count == 0;
}


constexpr bool disable_during_push_returns_idle() {
    Station1TrialGate g = base();
    Run r;
    g.enqueue(true, 0);
    run(g, r, 0, 30, 0, 999);
    if (r.push != 1 || g.stage != S::Extended) return false;
    g.tick(50, false, true);  // pause / E-stop mid push
    return g.stage == S::Idle && g.q_count == 0;
}

// D-28: overflow drops the oldest ticket and reports it once; the station keeps working.
constexpr bool queue_full_drops_oldest() {
    Station1TrialGate g = base();
    const auto first = g.reserve(0);
    for (std::size_t i = 1; i < Station1TrialGate::QUEUE_MAX; ++i) g.reserve(0);
    const auto extra = g.reserve(0);
    if (extra == 0 || g.q_count != Station1TrialGate::QUEUE_MAX) return false;
    if (g.complete(first, true) || !g.complete(extra, true)) return false;
    if (g.tick(1, true, false) != E::TimedOut) return false;
    return g.tick(2, true, false) == E::None;
}

constexpr bool manual_push_only_from_idle() {
    Station1TrialGate g = base();
    if (!g.force_push(0) || g.force_push(1)) return false;
    return g.tick(250, true, false) == E::Returned;
}

constexpr bool arrivals_during_push_and_recovery_are_consumed() {
    auto g = base(); g.position_stable_ms = 0; g.clear_ms = 0;
    g.enqueue(true, 0); g.enqueue(true, 0); g.enqueue(false, 0); g.enqueue(true, 0);
    if (g.tick(0, true, true) != E::Push) return false;
    g.tick(10, true, false);
    if (g.tick(11, true, true) != E::Busy || g.q_count != 2) return false;
    g.tick(12, true, false);
    if (g.tick(13, true, true) != E::Passed || g.q_count != 1) return false;
    if (g.tick(250, true, true) != E::Returned) return false;
    g.tick(251, true, false);
    if (g.tick(252, true, true) != E::Busy || g.q_count != 0) return false;
    return g.tick(450, true, false) == E::Ready && g.stage == S::Idle;
}

// D-28: timeout and unmatched arrivals are reported but never block the next item.
constexpr bool faults_never_lock_station() {
    auto g = base();
    const auto old = g.reserve(0);
    if (g.tick(1500, true, false) != E::TimedOut || g.q_count != 0 || g.complete(old, true)) return false;
    Run r;
    run(g, r, 1501, 1700, 1550, 1600);   // item without ticket
    if (r.unmatched != 1 || r.push != 0) return false;
    const auto fresh = g.reserve(1700);
    if (fresh == old || !g.complete(fresh, true)) return false;
    run(g, r, 1700, 2300, 1750, 1800);
    return r.push == 1 && g.q_count == 0 && g.force_push(2300);
}

constexpr bool gate_clock_wrap_is_safe() {
    auto g = base();
    const std::uint32_t start = 0xfffffff0U;
    g.enqueue(true, start);
    g.tick(start, true, true);
    if (g.tick(start + 20, true, true) != E::Push) return false;
    return g.tick(start + 270, true, true) == E::Returned;
}

constexpr bool detector_and_gate_reject_late_completion() {
    sorter_core::StationConfig c;
    c.station = 1;
    c.h0_mm = 106;
    c.detect_delta_mm = 5.5;
    c.use_ranges = true;
    c.s_min_mm = 6;
    c.m_min_mm = 16;
    c.m_max_mm = c.l_min_mm = 25;
    c.min_valid_samples = 5;
    sorter_core::ItemDetector d(c);
    auto g = base();
    const auto start = d.feed(96, 0);
    if (!start.started) return false;
    const auto ticket = g.reserve(start.t0_ms);
    g.tick(10, true, true);
    if (g.tick(30, true, true) != E::NotReady || d.state() != sorter_core::ItemDetector::State::Collecting) return false;
    for (std::uint32_t t = 40; t <= 70; t += 10) d.feed(96, t);
    d.feed(106, 80);
    const auto late_s = d.feed(106, 90);
    if (!late_s.ready || late_s.action != sorter_core::Action::Push ||
        g.complete(ticket, true) || g.q_count != 0) return false;
    Run r;
    run(g, r, 31, 151, 10, 60);

    const auto next = d.feed(89, 160);
    if (!next.started) return false;
    const auto m_ticket = g.reserve(next.t0_ms);
    for (std::uint32_t t = 170; t <= 200; t += 10) d.feed(89, t);
    d.feed(106, 210);
    const auto m = d.feed(106, 220);
    if (!m.ready || m.size != sorter_core::Size::M || m.action != sorter_core::Action::Pass ||
        !g.complete(m_ticket, false)) return false;
    run(g, r, 221, 350, 230, 270);
    if (r.passed != 1 || r.push != 0 || g.stage != S::Idle) return false;

    const auto last = d.feed(96, 350);
    if (!last.started) return false;
    const auto s_ticket = g.reserve(last.t0_ms);
    for (std::uint32_t t = 360; t <= 390; t += 10) d.feed(96, t);
    d.feed(106, 400);
    const auto s = d.feed(106, 410);
    if (!s.ready || s.action != sorter_core::Action::Push || !g.complete(s_ticket, true)) return false;
    run(g, r, 411, 460, 420, 460);
    return r.push == 1 && g.q_count == 0;
}

// Synthetic full passages at a new H0; isolated belt spikes, one bad frame per
// item and a failed station 1 must not advance or suppress station 2's tickets.
constexpr bool three_m_then_three_s() {
    sorter_core::ItemDetector detector(sorter_core::conveyor_config(1, 99));
    Station1TrialGate gate, station1;
    if (station1.tick(0, true, false) != E::None) return false;
    Run events;
    for (unsigned item = 0; item < 6; ++item) {
        const bool small = item >= 3;
        const auto start = item * 900U;
        std::uint32_t ticket = 0;
        for (unsigned frame = 0; frame < 24; ++frame) {
            const auto now = start + frame * 15;
            double d = 99;
            if (frame == 0 || frame == 1) d = 91;  // interrupted by an empty frame
            if (frame >= 4 && frame < 20)
                d = frame == 12 ? -1 : (small ? 91 : 81) + static_cast<int>(frame % 3) - 1;
            const auto r = detector.feed(d, now);
            if (r.started != (frame == 6) || r.ready != (frame == 23)) return false;
            if (r.started) {
                ticket = gate.reserve(r.t0_ms);
                if (ticket != item + 1 || r.t0_ms != start + 60) return false;
            }
            if (r.ready && (r.status != sorter_core::MeasurementStatus::Valid ||
                r.size != (small ? sorter_core::Size::S : sorter_core::Size::M) ||
                !gate.complete(ticket, r.action == sorter_core::Action::Push))) return false;
        }
        run(gate, events, start + 346, start + 900, start + 395, start + 455);
        if (events.push != (item < 3 ? 0 : static_cast<int>(item - 2)) ||
            events.passed != (item < 3 ? static_cast<int>(item + 1) : 3) ||
            gate.q_count != 0 || station1.q_count != 0) return false;
    }
    return true;
}

// D-28 ponytail: ToF misses item A while B (S, push) is measured: A takes B's decision,
// B then arrives with no ticket and passes, and item C is handled correctly again.
constexpr bool missed_item_with_two_in_flight_self_heals() {
    auto g = base();
    g.enqueue(true, 0);
    Run r;
    run(g, r, 0, 400, 100, 150);      // A arrives -> takes B's push
    if (r.push != 1) return false;
    run(g, r, 400, 900, 700, 750);    // B arrives -> no ticket, passes
    if (r.unmatched != 1) return false;
    g.enqueue(false, 900);            // C: M, pass
    run(g, r, 900, 1300, 1000, 1050);
    return r.passed == 1 && r.push == 1 && g.q_count == 0;
}

static_assert(missed_item_with_two_in_flight_self_heals());
static_assert(three_m_then_three_s());
static_assert(arrivals_during_push_and_recovery_are_consumed());
static_assert(faults_never_lock_station());
static_assert(gate_clock_wrap_is_safe());
static_assert(detector_and_gate_reject_late_completion());
static_assert(l_pushes_once_with_set_timings());
static_assert(early_lm393_retires_pending_ticket());
static_assert(s_m_pass_without_push());
static_assert(queue_keeps_order_l_m_l());
static_assert(two_stations_keep_separate_queues());
static_assert(lm393_never_arrives_times_out());
static_assert(lm393_noise_is_ignored());
static_assert(item_without_tof_decision_is_unmatched());
static_assert(stuck_active_lm393_consumes_only_one_item());
static_assert(aborted_measurement_passes_next_item_pushes());
static_assert(disable_during_push_returns_idle());
static_assert(queue_full_drops_oldest());
static_assert(manual_push_only_from_idle());
}  // namespace

int main() { return 0; }
