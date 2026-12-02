#pragma once

#include <cstddef>
#include <cstdint>

// Each ToF passage reserves one FIFO ticket; only that ticket can receive its result.
// A debounced LM393 arrival consumes the head ticket, including pending/pass/busy items.
// D-28: faults never lock the station. An arrival without a ticket passes (Unmatched); an
// expired or overflowed ticket is dropped (TimedOut); a ticket whose ToF measurement was
// aborted stays not-ready and its item passes (NotReady). Only the item involved is affected.
// ponytail: identity is FIFO order, not physical tracking (belt speed is not measured). With
// >= 2 items between ToF and pusher, an item the ToF missed takes the next item's decision:
// <= 2 items wrong, then it self-heals when the queue drains. Upgrade: encoder tracking.
enum class TrialStage { Idle, Extended, Recovery };
enum class TrialEvent { None, Push, Passed, Returned, Ready, TimedOut, Unmatched, NotReady, Busy };

struct Station1TrialGate {
    static constexpr std::size_t QUEUE_MAX = 8;

    // Calibratable timings (ms). Defaults are starting values; tune on the bench.
    std::uint32_t position_stable_ms = 10;  // LM393 must stay active this long (noise filter)
    std::uint32_t wait_limit_ms = 1500;     // max time from ToF start to LM393; expiry drops that ticket
    std::uint32_t push_ms = 160;            // servo held at PUSH (SG90 ~150 ms for 90 deg at 5 V)
    std::uint32_t recover_ms = 150;         // time for the servo to retract to HOME
    std::uint32_t clear_ms = 30;            // LM393 empty continuously before the next item counts

    TrialStage stage = TrialStage::Idle;
    std::uint32_t stage_since = 0;
    std::uint32_t position_since = 0;
    bool position_timing = false;
    bool need_release = false;  // consumed item still in front of the LM393
    std::uint32_t release_since = 0;
    bool release_timing = false;

    bool report_drop = false;   // reserve() dropped the oldest ticket on overflow
    std::uint32_t next_ticket = 0;  // Never reset: late completion cannot match a reused slot.
    bool q_middle[QUEUE_MAX]{};
    bool q_push[QUEUE_MAX]{};
    bool q_ready[QUEUE_MAX]{};
    std::uint32_t q_ticket[QUEUE_MAX]{};
    std::uint32_t q_time[QUEUE_MAX]{};
    std::size_t q_head = 0;
    std::size_t q_count = 0;

    constexpr void reset() {
        stage = TrialStage::Idle;
        position_timing = false;
        need_release = false;
        release_timing = false;
        q_head = 0;
        q_count = 0;
        report_drop = false;
    }

    constexpr std::uint32_t reserve(std::uint32_t now) {
        if (q_count == QUEUE_MAX) {   // LM393 missed many items: drop the oldest, keep going
            pop();
            report_drop = true;
        }
        if (++next_ticket == 0) ++next_ticket;
        const std::size_t i = (q_head + q_count) % QUEUE_MAX;
        q_push[i] = false;
        q_middle[i] = false;
        q_ready[i] = false;
        q_ticket[i] = next_ticket;
        q_time[i] = now;
        ++q_count;
        return next_ticket;
    }

    constexpr bool complete(std::uint32_t ticket, bool push, bool middle = false) {
        if (ticket == 0) return false;
        for (std::size_t n = 0; n < q_count; ++n) {
            const std::size_t i = (q_head + n) % QUEUE_MAX;
            if (q_ticket[i] == ticket && !q_ready[i]) {
                q_push[i] = push;
                q_middle[i] = middle;
                q_ready[i] = true;
                return true;
            }
        }
        return false;  // Already consumed, expired or reset: never enqueue a late result.
    }

    constexpr bool enqueue(bool push, std::uint32_t now) {
        const auto ticket = reserve(now);
        return complete(ticket, push);
    }

    // Bench/manual push: only from Idle, bypasses ToF+LM393. Caller must gate on a safe state.
    constexpr bool force_push(std::uint32_t now) {
        if (stage != TrialStage::Idle) return false;
        stage = TrialStage::Extended;
        stage_since = now;
        return true;
    }

    constexpr TrialEvent tick(std::uint32_t now, bool enabled, bool position_active) {
        if (!enabled) {
            reset();
            return TrialEvent::None;
        }
        TrialEvent transition = TrialEvent::None;
        if (stage == TrialStage::Extended && now - stage_since >= push_ms) {
            stage = TrialStage::Recovery;
            stage_since = now;
            transition = TrialEvent::Returned;
        } else if (stage == TrialStage::Recovery && now - stage_since >= recover_ms) {
            stage = TrialStage::Idle;
            transition = TrialEvent::Ready;
        }
        if (report_drop) {
            report_drop = false;
            return TrialEvent::TimedOut;
        }
        if (q_count > 0 && now - q_time[q_head] >= wait_limit_ms) {
            pop();
            return TrialEvent::TimedOut;
        }
        if (need_release) {
            if (position_active) {
                release_timing = false;
            } else {
                if (!release_timing) {
                    release_timing = true;
                    release_since = now;
                }
                if (now - release_since >= clear_ms) need_release = false;
            }
            return transition;
        }
        if (!position_active) {
            position_timing = false;
            return transition;
        }
        if (!position_timing) {
            position_timing = true;
            position_since = now;
        }
        if (now - position_since < position_stable_ms) return transition;
        position_timing = false;
        need_release = true;
        release_timing = false;
        if (q_count == 0) return TrialEvent::Unmatched;   // ToF missed it: let it pass
        const bool ready = q_ready[q_head];
        const bool push = q_push[q_head];
        pop();
        if (!ready) return TrialEvent::NotReady;
        if (!push) return TrialEvent::Passed;
        if (stage != TrialStage::Idle) return TrialEvent::Busy;
        stage = TrialStage::Extended;
        stage_since = now;
        return TrialEvent::Push;
    }

private:
    constexpr void pop() {
        q_head = (q_head + 1) % QUEUE_MAX;
        --q_count;
    }
};
