"""Replay log frame ToF qua ban sao Python cua ItemDetector: raw so voi luoi tham so Kalman.

Ban C++ (sorter_core.h, tof_kalman.h) la chuan; file nay chep lai de chay tren PC vi
Smart App Control chan exe tu build. --selfcheck doi chieu voi cot kf firmware da tinh.

  python tools/kalman_replay.py <log> [--labels1 LLLMMMSSS] [--labels2 MMMSSS] [--show Q,gate,n]
  python tools/kalman_replay.py <log> --selfcheck
Log: dong "F,t,TRAM1,d,status,sigma,kf" (main.cpp phim 'r') hoac CSV cua TestToFKalman.
Nhan: L/M/S theo thu tu vat ma detector raw thay o tram do.
"""
import argparse
import math
import statistics

FIXED_H0_MM = (98.90, 100.10)  # sorter_core.h FIXED_H0_MM
VALID, TOO_FEW, TIMEOUT, BUF_FULL, INVALID_H, AMBIGUOUS = range(6)


class Kalman:  # tof_kalman.h Filter::step
    def __init__(self, q=0.01, r_min=1.0, gate=2.0, n_reset=2):
        self.q, self.r_min, self.gate, self.n_reset = q, r_min, gate, n_reset
        self.x = self.p = 0.0
        self.ready = False
        self.rejects = self.sign = 0
        self.reset = False

    def step(self, z, sigma, valid):
        self.reset = False
        if not valid:
            if self.ready:
                self.p += self.q
            return self.x
        r = max(sigma * sigma, self.r_min)
        if not self.ready:
            self.x, self.p, self.ready = z, r, True
            return self.x
        self.p += self.q
        v = z - self.x
        s = self.p + r
        if v * v > self.gate * self.gate * s:
            sign = 1 if v > 0 else -1
            self.rejects = self.rejects + 1 if sign == self.sign else 1
            self.sign = sign
            if self.rejects >= self.n_reset:
                self.x, self.p, self.rejects, self.sign, self.reset = z, r, 0, 0, True
            return self.x
        self.rejects = self.sign = 0
        k = self.p / s
        self.x += k * v
        self.p *= 1.0 - k
        return self.x


def conveyor_config(station, h0):  # sorter_core.h conveyor_config
    l_min = 27.5 if station == 2 else 25.0
    return dict(h0=h0, detect_delta=5.0, detect_samples=3, clear_delta=4.0 if station == 2 else 3.0,
                clear_samples=4, min_valid=7, s_min=5.0, m_min=15.0 if station == 2 else 13.0,
                m_max=l_min, l_min=l_min, l_max=100.0, r=4.0, max_valid=1300.0, max_session_ms=2000)


def classify(h, c):
    if not math.isfinite(h):
        return '?'
    if c['l_min'] <= h <= c['l_max']:
        return 'L'
    if c['m_min'] <= h <= c['m_max']:
        return 'M'
    return 'S' if c['s_min'] <= h < c['m_min'] else '?'


def kalman_of(samples, median, r):
    x, p = median, r
    for z in samples:
        if (z - median) ** 2 > 9.0 * r:
            continue
        x += (z - x) * p / (p + r)
        p = p * r / (p + r)
    return x


class Detector:  # sorter_core.h ItemDetector::feed / finish_
    def __init__(self, cfg):
        self.c = cfg
        self.clear()

    def clear(self):
        self.state, self.t0, self.samples, self.clear_count = 'idle', 0, [], 0

    def feed(self, d, t):
        c = self.c
        valid = math.isfinite(d) and 0.0 < d <= c['max_valid']
        is_clear = valid and d >= c['h0'] - c['clear_delta']
        if self.state == 'wait':
            self.clear_count = self.clear_count + 1 if is_clear else 0
            if self.clear_count >= c['clear_samples']:
                self.clear()
            return None
        if self.state == 'idle':
            if not valid or d >= c['h0'] - c['detect_delta']:
                self.samples = []
                return None
            if not self.samples:
                self.t0 = t
            self.samples.append(d)
            if len(self.samples) >= c['detect_samples']:
                self.state = 'collect'
            return None
        if t - self.t0 >= c['max_session_ms']:
            return self.finish(TIMEOUT, False)
        self.clear_count = self.clear_count + 1 if is_clear else 0
        if self.clear_count >= c['clear_samples']:
            del self.samples[len(self.samples) - (self.clear_count - 1):]
            return self.finish(VALID, True)
        if len(self.samples) == 256:
            return self.finish(BUF_FULL, False)
        self.samples.append(d if valid else 0.0)
        return None

    def finish(self, status, cleared):
        c, s = self.c, self.samples
        res = dict(t0=self.t0, n=len(s), status=status, h=math.nan, size='?')
        if status == VALID:
            trim = len(s) // 5
            valid_count = sum(1 for x in s if x > 0.0)
            kept = sorted(x for x in s[trim:len(s) - trim] if x > 0.0)
            min_kept = c['min_valid'] - 2 * (c['min_valid'] // 5)
            if valid_count < c['min_valid'] or len(kept) < min_kept or len(kept) * 2 < len(s) - 2 * trim:
                res['status'] = TOO_FEW
            else:
                med = statistics.median(kept)
                h = c['h0'] - kalman_of(kept, med, c['r'])
                tail = len(kept) // 4
                low, high = c['h0'] - kept[len(kept) - 1 - tail], c['h0'] - kept[tail]
                size = classify(h, c)
                res.update(h=h, d_med=med)
                if size == '?':
                    res['status'] = INVALID_H
                elif classify(low, c) != size or classify(high, c) != size:
                    res['status'] = AMBIGUOUS
                else:
                    res['size'] = size
        self.clear()
        if not cleared:
            self.state = 'wait'
        return res


def parse(path):
    frames = ([], [])
    for line in open(path, encoding='utf-8-sig', errors='replace'):
        f = line.strip().split(',')
        if f and f[0] == 'F':
            f = f[1:]
        if len(f) < 5 or not f[0].isdigit() or not f[1].startswith('T'):
            continue
        try:
            kf = f[6] if len(f) >= 12 else f[5] if len(f) > 5 else 'nan'  # TestToFKalman co cot signal
            fr = (int(f[0]), float(f[2]), int(f[3]), int(f[4]), float(kf))
        except ValueError:
            continue
        frames['2' in f[1]].append(fr)
    return frames


def run(frames, st, kf_params):
    h0 = FIXED_H0_MM[st]
    det, kf = Detector(conveyor_config(st + 1, h0)), Kalman(*(kf_params or ()))
    items, idle = [], []
    for t, d, status, sigma, _ in frames:
        valid = status == 0 and 0.0 < d <= 1300.0
        x = kf.step(d, sigma, valid)
        val = x if kf_params else d
        if det.state == 'idle' and valid and abs(d - h0) < 4.0:
            idle.append(val)
        r = det.feed(val if valid else -1.0, t)
        if r:
            items.append(r)
    return items, (statistics.pstdev(idle) if len(idle) > 1 else math.nan)


def match(base, t0):
    return next((i for i, it in enumerate(base) if abs(it['t0'] - t0) <= 300), None)


def score(base, items, labels):
    ok = lab = extra = 0
    dts, groups = [], {}
    for it in items:
        j = match(base, it['t0'])
        if j is None:
            extra += 1
            continue
        dts.append(it['t0'] - base[j]['t0'])
        if j < len(labels):
            lab += 1
            ok += it['status'] == VALID and it['size'] == labels[j]
            if it['status'] == VALID:
                groups.setdefault(labels[j], []).append(it['h'])
    sds = [statistics.pstdev(v) for v in groups.values() if len(v) > 1]
    return dict(ok=ok, lab=lab, valid=sum(it['status'] == VALID for it in items),
                amb=sum(it['status'] == AMBIGUOUS for it in items), extra=extra,
                missing=len(base) - len({match(base, it['t0']) for it in items} - {None}),
                h_sd=statistics.mean(sds) if sds else math.nan,
                dt=statistics.mean(dts) if dts else 0.0)


def fmt_items(items):
    return ' '.join(f"{it['size']}{it['h']:.1f}/{it['status']}" for it in items)


def selfcheck(frames):
    worst = 0.0
    for st in (0, 1):
        kf = Kalman()
        for t, d, status, sigma, fw in frames[st]:
            x = kf.step(d, sigma, status == 0 and 0.0 < d <= 1300.0)
            if math.isfinite(fw):
                worst = max(worst, abs(x - fw))
    print(f"selfcheck: max |kf_python - kf_firmware| = {worst:.3f} mm (in %.2f -> <= 0.005 la khop)")
    return worst <= 0.006


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('log')
    ap.add_argument('--labels1', default='')
    ap.add_argument('--labels2', default='')
    ap.add_argument('--show', help='Q,gate,n: in tung vat cho cau hinh nay')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args()
    frames = parse(a.log)
    if a.selfcheck:
        raise SystemExit(0 if selfcheck(frames) else 1)
    grid = [(q, 1.0, g, n) for q in (0.01, 0.05, 0.2, 1.0) for g in (2.0, 2.5, 3.0, 4.0) for n in (1, 2, 3)]
    for st, labels in ((0, a.labels1), (1, a.labels2)):
        if not frames[st]:
            continue
        base, base_sd = run(frames[st], st, None)
        print(f"== T{st + 1} frames={len(frames[st])} items={len(base)} H0={FIXED_H0_MM[st]}")
        print("   cfg              ok/lab valid amb extra miss  h_sd   dt_ms idle_sd")
        rows = [('raw', score(base, base, labels), base_sd)]
        for p in grid:
            items, sd = run(frames[st], st, p)
            rows.append((f"Q={p[0]:<4} g={p[2]:<3} n={p[3]}", score(base, items, labels), sd))
        for name, s, sd in rows:
            print(f"   {name:<16} {s['ok']:>2}/{s['lab']:<3} {s['valid']:>5} {s['amb']:>3} {s['extra']:>5} "
                  f"{s['missing']:>4} {s['h_sd']:>5.2f} {s['dt']:>7.1f} {sd:>6.2f}")
        print('   raw:', fmt_items(base))
        if a.show:
            q, g, n = a.show.split(',')
            print('   kf :', fmt_items(run(frames[st], st, (float(q), 1.0, float(g), int(n)))[0]))


if __name__ == '__main__':
    main()
