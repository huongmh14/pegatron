#!/usr/bin/env python3
"""Generate an offline interactive HTML visual report comparing Raw vs Kalman filter.

Supports both:
  - 2 Hz status logs (TRAM1: d=... TRAM2: d=...) in logs/serial/*.txt
  - 40 Hz frame logs (F,t,TRAM1,raw,status,sigma,kf) when 'r' frame logging is enabled

Output filename strictly uses DD-MM-YYYY_HH-MM-SS (ngay-thang-nam_gio-phut-giay):
    D:/workspace/Pegatron/BangTaiPhanLoai/logs/serial/visual_DD-MM-YYYY_HH-MM-SS.html
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
from pathlib import Path

FIXED_H0_MM = (98.90, 100.10)  # sorter_core.h D-25

STATUS_RE = re.compile(
    r"TRAM1:\s*d=\s*(\d+|----)mm\s*\[\s*([A-Z_]+)\s*\|\s*#\s*(\d+)\]\s*"
    r"TRAM2:\s*d=\s*(\d+|----)mm\s*\[\s*([A-Z_]+)\s*\|\s*#\s*(\d+)\]\s*\|\s*"
    r"FSM=(\w+).*?RL26=(\d).*?"
    r"LM1=\d\(([-V])\)\s+LM2=\d\(([-V])\).*?"
    r"SV=\((\d+),(\d+)\)\s+Q=\((\d+),(\d+)\)\s+C1=\((\d+),(\d+)\)"
    r"(?:\s+SYNC=\((\d+),(\d+)\))?\s+TRAYS=\((\d+),(\d+),(\d+)\)"
)
H0_RE = re.compile(r"\[(TRAM[12])\].*?H0(?:\s+FIXED)?=([0-9]+(?:\.[0-9]+)?)")
DO_XONG_RE = re.compile(
    r"\[(TRAM[12])\]\s+DO XONG\s+ticket=(\d+)\s+n=(\d+)\s+kept=(\d+)\s+"
    r"d_med=([0-9.\-]+)\s+h=([0-9.\-]+)\s+\[([0-9.\-]+),([0-9.\-]+)\]\s+"
    r"size=(\S+)\s+st=(\d+)\s+(\S+)(?:\s+src=(\S+))?"
)
NAME_TS_RE = re.compile(
    r"^(?P<port>[A-Za-z0-9]+)_(?P<Y>\d{4})_(?P<m>\d{2})_(?P<d>\d{2})\.(?P<H>\d{2})\.(?P<M>\d{2})\.(?P<S>\d{2})"
)


class Kalman1D:
    """Exact mirror of tof_kalman.h Filter::step (Q=0.01, Rmin=1.0, gate=2.0, n_reset=2)."""

    def __init__(self, q: float = 0.01, r_min: float = 1.0, gate: float = 2.0, n_reset: int = 2):
        self.q = q
        self.r_min = r_min
        self.gate = gate
        self.n_reset = n_reset
        self.x = 0.0
        self.p = 0.0
        self.ready = False
        self.rejects = 0
        self.sign = 0

    def step(self, z: float | None, sigma: float = 2.0) -> tuple[float | None, bool, bool]:
        if z is None:
            if self.ready:
                self.p += self.q
            return (round(self.x, 2) if self.ready else None), False, False
        r = max(sigma * sigma, self.r_min)
        if not self.ready:
            self.x, self.p, self.ready = float(z), r, True
            return round(self.x, 2), False, False
        self.p += self.q
        v = z - self.x
        s = self.p + r
        if v * v > self.gate * self.gate * s:
            sign = 1 if v > 0 else -1
            self.rejects = self.rejects + 1 if sign == self.sign else 1
            self.sign = sign
            if self.rejects >= self.n_reset:
                self.x, self.p, self.rejects, self.sign = float(z), r, 0, 0
                return round(self.x, 2), True, True
            return round(self.x, 2), True, False
        self.rejects = 0
        self.sign = 0
        k = self.p / s
        self.x += k * v
        self.p *= 1.0 - k
        return round(self.x, 2), False, False


def parse_file_timestamp(path: Path) -> tuple[str, str]:
    m = NAME_TS_RE.match(path.name)
    if m:
        return f"{m['d']}-{m['m']}-{m['Y']} {m['H']}:{m['M']}:{m['S']}", m["port"]
    ts = dt.datetime.fromtimestamp(path.stat().st_mtime)
    return ts.strftime("%d-%m-%Y %H:%M:%S"), "LOG"


def stats(vals: list[float]) -> dict:
    if not vals:
        return {"n": 0, "mean": None, "sd": None, "min": None, "max": None}
    n = len(vals)
    mean = sum(vals) / n
    var = sum((x - mean) ** 2 for x in vals) / n
    return {
        "n": n,
        "mean": round(mean, 2),
        "sd": round(math.sqrt(var), 2),
        "min": round(min(vals), 2),
        "max": round(max(vals), 2),
    }


def classify_event(line: str) -> tuple[str, str]:
    station = "TRAM1" if "[TRAM1]" in line else ("TRAM2" if "[TRAM2]" in line else "SYS")
    if "NO FRAMES" in line or "STUCK" in line or "LOI" in line or "FAILED" in line:
        kind = "err"
    elif "IR_TIMEOUT" in line or "IR_NO_TICKET" in line or "SYNC_LOST" in line or "REFUSED" in line:
        kind = "warn"
    elif "PUSH" in line or "DO XONG" in line or "TOF ticket" in line:
        kind = "detect"
    elif "H0 FIXED" in line or "CALIB" in line or "AUTO-START" in line or "RELAY" in line:
        kind = "boot"
    else:
        kind = "info"
    return station, kind


def parse_log(path: Path) -> dict:
    label, port = parse_file_timestamp(path)
    samples = []
    frames = [[], []]  # optional 40Hz F,... frames: [t_s, raw, kf, sigma, valid]
    events = []
    items = []
    h0 = [None, None]
    h0_mode = "D-25 mặc định"
    no_frames = [0, 0]
    ir_issues = [0, 0]
    pushes = [0, 0]
    kf1, kf2 = Kalman1D(), Kalman1D()
    gated_cnt = [0, 0]
    reset_cnt = [0, 0]
    t0_frame = None

    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for lineno, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s:
            continue
        if s.startswith("F,"):
            parts = s.split(",")
            if len(parts) >= 7 and parts[2] in ("TRAM1", "TRAM2"):
                try:
                    t_ms = int(parts[1])
                    st_i = 0 if parts[2] == "TRAM1" else 1
                    d_raw = int(parts[3])
                    st_code = int(parts[4])
                    sig = float(parts[5])
                    d_kf = float(parts[6])
                    if t0_frame is None:
                        t0_frame = t_ms
                    frames[st_i].append([
                        round((t_ms - t0_frame) / 1000.0, 3),
                        d_raw if st_code == 0 and d_raw > 0 else None,
                        round(d_kf, 2),
                        sig,
                    ])
                except ValueError:
                    pass
            continue
        sm = STATUS_RE.search(s)
        if sm:
            d1 = None if sm.group(1) == "----" else int(sm.group(1))
            d2 = None if sm.group(4) == "----" else int(sm.group(4))
            k1, g1, r1 = kf1.step(d1)
            k2, g2, r2 = kf2.step(d2)
            if g1:
                gated_cnt[0] += 1
            if r1:
                reset_cnt[0] += 1
            if g2:
                gated_cnt[1] += 1
            if r2:
                reset_cnt[1] += 1
            samples.append({
                "i": len(samples),
                "t": round(len(samples) * 0.5, 1),
                "line": lineno,
                "d1": d1, "k1": k1, "g1": int(g1), "r1": int(r1),
                "st1": sm.group(2), "c1n": int(sm.group(3)),
                "d2": d2, "k2": k2, "g2": int(g2), "r2": int(r2),
                "st2": sm.group(5), "c2n": int(sm.group(6)),
                "fsm": sm.group(7), "rl": int(sm.group(8)),
                "lm1": 1 if sm.group(9) == "V" else 0,
                "lm2": 1 if sm.group(10) == "V" else 0,
                "sv1": int(sm.group(11)), "sv2": int(sm.group(12)),
                "q1": int(sm.group(13)), "q2": int(sm.group(14)),
                "sync1": int(sm.group(17)) if sm.group(17) is not None else 1,
                "sync2": int(sm.group(18)) if sm.group(18) is not None else 1,
                "trays": [int(sm.group(19)), int(sm.group(20)), int(sm.group(21))],
            })
            continue
        if s.startswith("["):
            hm = H0_RE.search(s)
            if hm:
                idx = 0 if hm.group(1) == "TRAM1" else 1
                h0[idx] = float(hm.group(2))
                if "H0 FIXED" in s:
                    h0_mode = "H0 FIXED"
                elif "CALIB C1" in s and h0_mode != "H0 FIXED":
                    h0_mode = "CALIB C1"
            dm = DO_XONG_RE.search(s)
            if dm:
                items.append({
                    "idx": len(samples),
                    "t": round(len(samples) * 0.5, 1),
                    "line": lineno,
                    "station": dm.group(1),
                    "ticket": int(dm.group(2)),
                    "n": int(dm.group(3)),
                    "kept": int(dm.group(4)),
                    "d_med": float(dm.group(5)),
                    "h": float(dm.group(6)),
                    "h_lo": float(dm.group(7)),
                    "h_hi": float(dm.group(8)),
                    "size": dm.group(9),
                    "st": int(dm.group(10)),
                    "action": dm.group(11),
                    "src": dm.group(12) or "raw",
                })
            station, kind = classify_event(s)
            if "NO FRAMES" in s:
                no_frames[0 if station == "TRAM1" else 1] += 1
            if "IR_TIMEOUT" in s or "IR_NO_TICKET" in s or "SYNC_LOST" in s:
                ir_issues[0 if station == "TRAM1" else 1] += 1
            if " PUSH" in s and "IR ticket" in s:
                pushes[0 if station == "TRAM1" else 1] += 1
            events.append({
                "idx": len(samples),
                "line": lineno,
                "station": station,
                "kind": kind,
                "text": s,
            })

    # Fallback H0 to D-25 defaults when log was opened mid-session (no boot banner)
    h0_eff = [h0[0] if h0[0] is not None else FIXED_H0_MM[0],
              h0[1] if h0[1] is not None else FIXED_H0_MM[1]]

    d1_raw = [x["d1"] for x in samples if x["d1"] is not None]
    d2_raw = [x["d2"] for x in samples if x["d2"] is not None]
    d1_kf = [x["k1"] for x in samples if x["k1"] is not None and x["d1"] is not None]
    d2_kf = [x["k2"] for x in samples if x["k2"] is not None and x["d2"] is not None]
    last = samples[-1] if samples else None
    sync_end = [last["sync1"], last["sync2"]] if last else [None, None]
    sv_end = [last["sv1"], last["sv2"]] if last else [None, None]
    trays_end = last["trays"] if last else [0, 0, 0]

    health = "OK"
    if no_frames[0] + no_frames[1] > 0 or 0 in sync_end:
        health = "WARN"

    return {
        "file": path.name,
        "port": port,
        "timestamp": label,
        "size_bytes": path.stat().st_size,
        "duration_s": round(len(samples) * 0.5, 1),
        "h0": h0_eff,
        "h0_from_log": [h0[0] is not None, h0[1] is not None],
        "h0_mode": h0_mode,
        "stats1_raw": stats(d1_raw),
        "stats1_kf": stats(d1_kf),
        "stats2_raw": stats(d2_raw),
        "stats2_kf": stats(d2_kf),
        "gated": gated_cnt,
        "reset": reset_cnt,
        "no_frames": no_frames,
        "ir_issues": ir_issues,
        "pushes": pushes,
        "sync_end": sync_end,
        "sv_end": sv_end,
        "trays_end": trays_end,
        "fsm_end": last["fsm"] if last else "-",
        "rl_end": last["rl"] if last else None,
        "health": health,
        "has_frames": len(frames[0]) + len(frames[1]) > 0,
        "frames": frames,
        "samples": samples,
        "items": items,
        "events": events,
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Đánh giá Filter Kalman — __GENERATED_AT__</title>
<style>
:root{--bg:#0d1117;--panel:#161b22;--panel2:#1c2330;--border:#2b3544;--text:#e6edf3;--muted:#8b9bb0;--t1:#38bdf8;--t2:#f59e0b;--ok:#22c55e;--warn:#f97316;--err:#ef4444;--accent:#a78bfa}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.45 "Segoe UI",system-ui,sans-serif;padding:16px}
.wrap{max-width:1400px;margin:0 auto}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:12px 16px;margin-bottom:12px}
h1{font-size:18px;margin:0}
.sub{color:var(--muted);font-size:12px}
.controls,.kf-bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.kf-bar{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:10px 14px;margin-bottom:12px;font-size:12px}
select,button,input[type=file],input[type=number]{background:#0b0f15;color:var(--text);border:1px solid var(--border);border-radius:6px;padding:5px 8px;font-size:12px}
select{min-width:300px;font-size:13px}
input[type=number]{width:66px;font-family:Consolas,monospace}
button{cursor:pointer}
button:hover{border-color:var(--t1)}
label.chk{display:inline-flex;align-items:center;gap:4px;cursor:pointer;user-select:none}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin-bottom:12px}
.card{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:12px 14px}
.card h2{font-size:12px;text-transform:uppercase;letter-spacing:.5px;color:var(--muted);margin:0 0 8px}
.kpi{font-size:18px;font-weight:700;margin-bottom:6px}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:8px;background:var(--panel2);border-radius:8px;padding:8px;margin-bottom:8px;font-size:12px}
.meta{font-size:12px;color:var(--muted);display:flex;flex-wrap:wrap;gap:8px}
.badge{display:inline-block;padding:2px 7px;border-radius:999px;font-size:11px;font-weight:600}
.b-ok{background:#14532d;color:#86efac}.b-warn{background:#7c2d12;color:#fdba74}.b-err{background:#7f1d1d;color:#fca5a5}.b-info{background:#1e293b;color:#cbd5e1}.b-detect{background:#1e3a8a;color:#93c5fd}
.chart-box{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin-bottom:12px}
.chart-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px}
.legend{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--muted)}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px;vertical-align:middle}
.line-swatch{display:inline-block;width:16px;height:3px;margin-right:4px;vertical-align:middle}
canvas{width:100%;display:block;border-radius:6px;background:#090d13;cursor:crosshair}
.tooltip{font-family:Consolas,monospace;font-size:12px;color:#cbd5e1;margin-top:6px;min-height:18px}
.table-wrap{max-height:260px;overflow:auto;border:1px solid var(--border);border-radius:8px}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{padding:6px 8px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
th{position:sticky;top:0;background:#11161f;color:var(--muted)}
tr:hover td{background:#1d2736}
.mono{font-family:Consolas,monospace}
.filter-row{display:flex;gap:6px;flex-wrap:wrap}
.filter-row button.active{border-color:var(--t1);background:#16283d}
.delta-good{color:#4ade80;font-weight:700}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>BangTaiPhanLoai — Đồ thị Đánh giá Trước &amp; Sau Lọc Kalman</h1>
      <div class="sub">Nguồn: <span class="mono">D:\workspace\Pegatron\BangTaiPhanLoai\logs\serial</span> · Xuất lúc: <b>__GENERATED_AT__</b> · Chuẩn D-24/D-25 (H0: 98.90 / 100.10 mm)</div>
    </div>
    <div class="controls">
      <label for="sessionSel" class="sub">Phiên:</label>
      <select id="sessionSel"></select>
      <input id="filePick" type="file" accept=".txt,.log,.csv" title="Mở thêm file log .txt/.csv bất kỳ">
    </div>
  </header>

  <div class="kf-bar">
    <b>Tham số Kalman (tof_kalman.h):</b>
    <label>Q <input id="inQ" type="number" step="0.005" min="0.001" max="5" value="0.01"></label>
    <label>R_min <input id="inRmin" type="number" step="0.5" min="0.1" max="20" value="1.0"></label>
    <label>Gate(σ) <input id="inGate" type="number" step="0.5" min="0.5" max="10" value="2.0"></label>
    <label>n_reset <input id="inReset" type="number" step="1" min="1" max="10" value="2"></label>
    <label>σ giả định(2Hz) <input id="inSig" type="number" step="0.5" min="0.5" max="6" value="2.0"></label>
    <button id="btnResetKf">Mặc định D-24</button>
    <span style="margin-left:auto;display:flex;gap:10px;flex-wrap:wrap">
      <label class="chk"><input id="chkRaw" type="checkbox" checked> Raw (mờ)</label>
      <label class="chk"><input id="chkKf" type="checkbox" checked> Kalman (đậm)</label>
      <label class="chk"><input id="chkT1" type="checkbox" checked> TRAM 1</label>
      <label class="chk"><input id="chkT2" type="checkbox" checked> TRAM 2</label>
      <label class="chk"><input id="chkMarks" type="checkbox" checked> Điểm Gate / Reset</label>
    </span>
  </div>

  <div class="grid" id="cards"></div>

  <div class="chart-box">
    <div class="chart-head">
      <div><b>1. So sánh Khoảng cách ToF: Raw (trước lọc) vs Kalman (sau lọc)</b> <span class="sub">(nét đứt = H0)</span></div>
      <div class="legend">
        <span><i class="line-swatch" style="background:rgba(56,189,248,.35)"></i>T1 Raw</span>
        <span><i class="line-swatch" style="background:#38bdf8;height:3px"></i><b>T1 Kalman</b></span>
        <span><i class="line-swatch" style="background:rgba(245,158,11,.35)"></i>T2 Raw</span>
        <span><i class="line-swatch" style="background:#f59e0b;height:3px"></i><b>T2 Kalman</b></span>
        <span><i class="dot" style="background:#ef4444"></i>Gated (loại nhiễu)</span>
        <span><i class="dot" style="background:#22c55e"></i>Reset (mép vật)</span>
      </div>
    </div>
    <canvas id="distChart" height="290"></canvas>
    <div class="tooltip" id="distTip">Di chuột lên đồ thị để so sánh giá trị Raw vs Kalman từng thời điểm.</div>
  </div>

  <div class="chart-box">
    <div class="chart-head">
      <div><b>2. Chiều cao h = H0 − d (mm) SAU LỌC &amp; Ngưỡng phân loại S / M / L</b> <span class="sub">(chấm tròn + thanh sai số = kết quả chốt DO XONG)</span></div>
      <div class="legend">
        <span><i class="line-swatch" style="background:#38bdf8"></i>h T1 (S&lt;13 · M 13–25 · L≥25)</span>
        <span><i class="line-swatch" style="background:#f59e0b"></i>h T2 (S&lt;15 · M 15–27.5 · L≥27.5)</span>
        <span><i class="dot" style="background:#22c55e"></i>DO XONG (PUSH)</span>
        <span><i class="dot" style="background:#a78bfa"></i>DO XONG (PASS)</span>
      </div>
    </div>
    <canvas id="heightChart" height="260"></canvas>
    <div class="tooltip" id="heightTip">Ngưỡng T1: S [5,13) PUSH | M [13,25) | L ≥25. Ngưỡng T2: S [5,15) | M [15,27.5) | L ≥27.5 PUSH.</div>
  </div>

  <div class="chart-box">
    <div class="chart-head">
      <div><b>3. Độ lệch lọc (Raw − Kalman, mm) &amp; Trạng thái SYNC / LM393 / Servo PWM</b></div>
      <div class="legend">
        <span><i class="dot" style="background:#38bdf8"></i>T1 (SYNC / LM1 / Residual)</span>
        <span><i class="dot" style="background:#f59e0b"></i>T2 (SYNC / LM2 / Residual)</span>
        <span><i class="dot" style="background:#a78bfa"></i>SV PWM &gt; 0 us</span>
      </div>
    </div>
    <canvas id="resChart" height="120"></canvas>
    <div style="height:8px"></div>
    <canvas id="stateChart" height="135"></canvas>
  </div>

  <div class="chart-box">
    <div class="chart-head"><b>4. Bảng kết quả phân loại vật (DO XONG)</b> <span class="sub" id="itemCount"></span></div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Dòng</th><th>t (s)</th><th>Trạm</th><th>Ticket</th><th>n / kept</th><th>d_med (mm)</th><th>h chốt (mm)</th><th>Tứ phân vị [lo, hi]</th><th>Size</th><th>Trạng thái</th><th>Hành động</th><th>Nguồn</th></tr></thead>
        <tbody id="itemBody"></tbody>
      </table>
    </div>
  </div>

  <div class="chart-box">
    <div class="chart-head">
      <div><b>5. Sự kiện trong phiên</b> <span class="sub" id="evCount"></span></div>
      <div class="filter-row" id="evFilters">
        <button data-f="all" class="active">Tất cả</button>
        <button data-f="err">Lỗi / NO FRAMES / STUCK</button>
        <button data-f="warn">IR / SYNC</button>
        <button data-f="detect">ToF / DO XONG / PUSH</button>
        <button data-f="boot">Boot / H0 / Relay</button>
      </div>
    </div>
    <div class="table-wrap">
      <table><thead><tr><th>Dòng</th><th>Trạm</th><th>Loại</th><th>Nội dung</th></tr></thead><tbody id="evBody"></tbody></table>
    </div>
  </div>

  <div class="chart-box">
    <div class="chart-head"><b>6. So sánh tất cả phiên trong logs/serial (nhấn vào dòng để xem)</b></div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Ngày giờ (DD-MM-YYYY HH:MM:SS)</th><th>File</th><th>Mẫu</th><th>Vật đo</th><th>T1 σ: Raw → KF</th><th>T2 σ: Raw → KF</th><th>SYNC cuối</th><th>SV cuối</th></tr></thead>
        <tbody id="allBody"></tbody>
      </table>
    </div>
  </div>
</div>

<script>
const SESSIONS = __SESSIONS_JSON__;
let currentIdx = 0;
let evFilter = 'all';
let computed = null; // recomputed Kalman series for current session & UI params

const sel = document.getElementById('sessionSel');
function esc(s){ return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function calcStats(arr){
  if (!arr.length) return {n:0, mean:null, sd:null, min:null, max:null};
  const mean = arr.reduce((a,b)=>a+b,0)/arr.length;
  const sd = Math.sqrt(arr.reduce((a,b)=>a+(b-mean)**2,0)/arr.length);
  return {n:arr.length, mean:+mean.toFixed(2), sd:+sd.toFixed(2), min:+Math.min(...arr).toFixed(2), max:+Math.max(...arr).toFixed(2)};
}
function runKalman(values, sigmas, cfg){
  let x=0, p=0, ready=false, rejects=0, sign=0;
  const out=[], gated=[], reset=[];
  for (let i=0;i<values.length;i++){
    const z = values[i];
    const sig = sigmas ? sigmas[i] : cfg.sigma;
    if (z == null){
      if (ready) p += cfg.q;
      out.push(ready ? +x.toFixed(2) : null);
      gated.push(0); reset.push(0);
      continue;
    }
    const r = Math.max(sig*sig, cfg.rmin);
    if (!ready){
      x = z; p = r; ready = true;
      out.push(+x.toFixed(2)); gated.push(0); reset.push(0);
      continue;
    }
    p += cfg.q;
    const v = z - x;
    const s = p + r;
    if (v*v > cfg.gate*cfg.gate*s){
      const sg = v > 0 ? 1 : -1;
      rejects = (sg === sign) ? rejects + 1 : 1;
      sign = sg;
      if (rejects >= cfg.nreset){
        x = z; p = r; rejects = 0; sign = 0;
        out.push(+x.toFixed(2)); gated.push(1); reset.push(1);
      } else {
        out.push(+x.toFixed(2)); gated.push(1); reset.push(0);
      }
      continue;
    }
    rejects = 0; sign = 0;
    const k = p / s;
    x += k * v;
    p *= (1 - k);
    out.push(+x.toFixed(2)); gated.push(0); reset.push(0);
  }
  return {out, gated, reset};
}

function getCfg(){
  return {
    q: Math.max(0.0001, +document.getElementById('inQ').value || 0.01),
    rmin: Math.max(0.01, +document.getElementById('inRmin').value || 1.0),
    gate: Math.max(0.1, +document.getElementById('inGate').value || 2.0),
    nreset: Math.max(1, Math.round(+document.getElementById('inReset').value || 2)),
    sigma: Math.max(0.1, +document.getElementById('inSig').value || 2.0),
    showRaw: document.getElementById('chkRaw').checked,
    showKf: document.getElementById('chkKf').checked,
    showT1: document.getElementById('chkT1').checked,
    showT2: document.getElementById('chkT2').checked,
    showMarks: document.getElementById('chkMarks').checked,
  };
}

function computeSession(s){
  const cfg = getCfg();
  const smp = s.samples;
  const r1 = smp.map(x => x.d1);
  const r2 = smp.map(x => x.d2);
  const k1 = runKalman(r1, null, cfg);
  const k2 = runKalman(r2, null, cfg);
  const s1Raw = calcStats(r1.filter(v=>v!=null));
  const s1Kf = calcStats(k1.out.filter((v,i)=>v!=null && r1[i]!=null));
  const s2Raw = calcStats(r2.filter(v=>v!=null));
  const s2Kf = calcStats(k2.out.filter((v,i)=>v!=null && r2[i]!=null));
  return {
    cfg,
    t: smp.map(x => x.t),
    r1, r2,
    k1: k1.out, g1: k1.gated, rs1: k1.reset,
    k2: k2.out, g2: k2.gated, rs2: k2.reset,
    s1Raw, s1Kf, s2Raw, s2Kf,
    g1Cnt: k1.gated.reduce((a,b)=>a+b,0), rs1Cnt: k1.reset.reduce((a,b)=>a+b,0),
    g2Cnt: k2.gated.reduce((a,b)=>a+b,0), rs2Cnt: k2.reset.reduce((a,b)=>a+b,0),
  };
}

function fmtPct(rawSd, kfSd){
  if (!rawSd || kfSd == null) return '';
  const pct = ((rawSd - kfSd) / rawSd * 100).toFixed(0);
  return `<span class="delta-good">(-${pct}% nhiễu)</span>`;
}

function rebuildSelector(){
  sel.innerHTML = '';
  SESSIONS.forEach((s, i) => {
    const o = document.createElement('option');
    o.value = i;
    o.textContent = `${s.timestamp} | ${s.samples.length} mẫu | ${s.items.length} vật | ${s.h0_mode} | ${s.health}`;
    sel.appendChild(o);
  });
  sel.value = currentIdx;
  const fmtSd = (a, b) => (a && a.n && b && b.n) ? `${a.sd} → <b>${b.sd}</b> mm` : '—';
  document.getElementById('allBody').innerHTML = SESSIONS.map((s, i) => `
    <tr style="cursor:pointer" onclick="selectSession(${i})">
      <td class="mono"><b>${esc(s.timestamp)}</b></td>
      <td class="mono">${esc(s.file)}</td>
      <td>${s.samples.length}</td>
      <td>${s.items.length}</td>
      <td class="mono">${fmtSd(s.stats1_raw, s.stats1_kf)}</td>
      <td class="mono">${fmtSd(s.stats2_raw, s.stats2_kf)}</td>
      <td class="mono">(${s.sync_end.join(',')})</td>
      <td class="mono">(${s.sv_end.join(',')})</td>
    </tr>`).join('');
}

function selectSession(i){ currentIdx = i; sel.value = i; render(); }
sel.addEventListener('change', () => selectSession(Number(sel.value)));
['inQ','inRmin','inGate','inReset','inSig','chkRaw','chkKf','chkT1','chkT2','chkMarks'].forEach(id => {
  document.getElementById(id).addEventListener('input', render);
  document.getElementById(id).addEventListener('change', render);
});
document.getElementById('btnResetKf').addEventListener('click', () => {
  document.getElementById('inQ').value = '0.01';
  document.getElementById('inRmin').value = '1.0';
  document.getElementById('inGate').value = '2.0';
  document.getElementById('inReset').value = '2';
  document.getElementById('inSig').value = '2.0';
  render();
});
document.querySelectorAll('#evFilters button').forEach(btn => {
  btn.addEventListener('click', () => {
    evFilter = btn.dataset.f;
    document.querySelectorAll('#evFilters button').forEach(b => b.classList.toggle('active', b === btn));
    renderEvents(SESSIONS[currentIdx]);
  });
});

function renderCards(s, c){
  const bSync = v => v===1 ? '<span class="badge b-ok">SYNC=1</span>' : (v===0 ? '<span class="badge b-err">SYNC=0</span>' : '<span class="badge b-info">—</span>');
  const box = (stR, stK, gCnt, rCnt, h0, sync, sv, nf, col, title, route) => `
    <div class="card">
      <h2 style="color:${col}">${title} <span style="color:var(--muted);text-transform:none">(${route} · H0=${h0}mm)</span></h2>
      <div class="compare mono">
        <div>
          <div class="sub">TRƯỚC LỌC (Raw)</div>
          <div>Mean: <b>${stR.mean ?? '—'}</b> mm</div>
          <div>σ: <b>${stR.sd ?? '—'}</b> mm</div>
          <div>Range: ${stR.min ?? '—'}–${stR.max ?? '—'}</div>
        </div>
        <div>
          <div class="sub">SAU LỌC (Kalman)</div>
          <div>Mean: <b>${stK.mean ?? '—'}</b> mm</div>
          <div>σ: <b>${stK.sd ?? '—'}</b> mm ${fmtPct(stR.sd, stK.sd)}</div>
          <div>Range: ${stK.min ?? '—'}–${stK.max ?? '—'}</div>
        </div>
      </div>
      <div class="meta">
        ${bSync(sync)}
        <span>SV: <b>${sv ?? '—'} us</b></span>
        <span>Gated: <b>${gCnt}</b></span>
        <span>Reset mép: <b>${rCnt}</b></span>
        <span>NO FRAMES: <b>${nf}</b></span>
      </div>
    </div>`;
  document.getElementById('cards').innerHTML = `
    <div class="card">
      <h2>Phiên đo &amp; Tổng quan</h2>
      <div class="kpi mono">${esc(s.timestamp)}</div>
      <div class="meta" style="margin-bottom:8px">
        <span>File: <b class="mono">${esc(s.file)}</b></span>
        <span>Mẫu: <b>${s.samples.length}</b> (~${s.duration_s}s)</span>
        <span>Vật DO XONG: <b>${s.items.length}</b></span>
        <span>FSM: <b>${esc(s.fsm_end)}</b></span>
        <span>RL26: <b>${s.rl_end ?? '—'}</b></span>
        <span>TRAYS(L/T2,M,S/T1): <b>${s.trays_end.join(',')}</b></span>
      </div>
      <div class="sub">Lưu ý: log 2 Hz chỉ lưu mẫu thô mỗi 0.5s, đồ thị Kalman ở đây chạy đúng thuật toán <span class="mono">tof_kalman.h</span> trên chuỗi mẫu để đánh giá trực quan. Bấm phím <b>r</b> trên Serial để ghi log 40 Hz đầy đủ.</div>
    </div>
    ${box(c.s1Raw, c.s1Kf, c.g1Cnt, c.rs1Cnt, s.h0[0], s.sync_end[0], s.sv_end[0], s.no_frames[0], 'var(--t1)', 'TRAM 1', 'đẩy S')}
    ${box(c.s2Raw, c.s2Kf, c.g2Cnt, c.rs2Cnt, s.h0[1], s.sync_end[1], s.sv_end[1], s.no_frames[1], 'var(--t2)', 'TRAM 2', 'đẩy L')}`;
}

function setupCanvas(id, H){
  const cv = document.getElementById(id);
  const dpr = window.devicePixelRatio || 1;
  const W = cv.clientWidth || 900;
  cv.width = W * dpr; cv.height = H * dpr;
  const ctx = cv.getContext('2d');
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, W, H);
  return {cv, ctx, W, H};
}

function drawLine(ctx, arr, xOf, yOf, color, width, dash){
  ctx.save();
  ctx.strokeStyle = color; ctx.lineWidth = width;
  if (dash) ctx.setLineDash(dash);
  ctx.beginPath();
  let pen = false;
  for (let i=0;i<arr.length;i++){
    if (arr[i] == null){ pen = false; continue; }
    const x = xOf(i), y = yOf(arr[i]);
    if (!pen){ ctx.moveTo(x, y); pen = true; } else ctx.lineTo(x, y);
  }
  ctx.stroke();
  ctx.restore();
}

function drawDistChart(s, c, hoverIdx=-1){
  const {ctx, W, H} = setupCanvas('distChart', 290);
  const pad = {l:50, r:16, t:14, b:28};
  const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
  const n = s.samples.length;
  if (!n){ ctx.fillStyle='#8b9bb0'; ctx.fillText('Không có mẫu trong phiên này.', 20, 40); return; }
  const vals = [];
  if (c.cfg.showT1){ c.r1.forEach(v=>v!=null&&vals.push(v)); c.k1.forEach(v=>v!=null&&vals.push(v)); vals.push(s.h0[0]); }
  if (c.cfg.showT2){ c.r2.forEach(v=>v!=null&&vals.push(v)); c.k2.forEach(v=>v!=null&&vals.push(v)); vals.push(s.h0[1]); }
  if (!vals.length) vals.push(80, 105);
  let yMin = Math.floor((Math.min(...vals) - 3) / 5) * 5;
  let yMax = Math.ceil((Math.max(...vals) + 3) / 5) * 5;
  if (yMax - yMin < 15){ yMin -= 5; yMax += 5; }
  const xOf = i => pad.l + (n > 1 ? (i / (n - 1)) * pw : pw / 2);
  const yOf = v => pad.t + ph - ((v - yMin) / (yMax - yMin)) * ph;

  ctx.strokeStyle = '#1e2736'; ctx.lineWidth = 1;
  ctx.fillStyle = '#8b9bb0'; ctx.font = '11px Consolas,monospace';
  for (let k=0;k<=5;k++){
    const v = yMin + (k/5)*(yMax-yMin), y = yOf(v);
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W-pad.r, y); ctx.stroke();
    ctx.fillText(v.toFixed(0)+'mm', 4, y+4);
  }
  const xt = Math.min(8, n);
  for (let k=0;k<xt;k++){
    const idx = Math.round(k*(n-1)/Math.max(1,xt-1));
    ctx.fillText(c.t[idx].toFixed(0)+'s', xOf(idx)-10, H-8);
  }

  // H0 lines
  if (c.cfg.showT1){
    const y = yOf(s.h0[0]);
    ctx.save(); ctx.setLineDash([5,4]); ctx.strokeStyle='rgba(56,189,248,.45)';
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W-pad.r, y); ctx.stroke(); ctx.restore();
  }
  if (c.cfg.showT2){
    const y = yOf(s.h0[1]);
    ctx.save(); ctx.setLineDash([5,4]); ctx.strokeStyle='rgba(245,158,11,.45)';
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W-pad.r, y); ctx.stroke(); ctx.restore();
  }

  if (c.cfg.showRaw){
    if (c.cfg.showT1) drawLine(ctx, c.r1, xOf, yOf, 'rgba(56,189,248,0.32)', 1.2);
    if (c.cfg.showT2) drawLine(ctx, c.r2, xOf, yOf, 'rgba(245,158,11,0.32)', 1.2);
  }
  if (c.cfg.showKf){
    if (c.cfg.showT1) drawLine(ctx, c.k1, xOf, yOf, '#38bdf8', 2.2);
    if (c.cfg.showT2) drawLine(ctx, c.k2, xOf, yOf, '#f59e0b', 2.2);
  }

  if (c.cfg.showMarks){
    const drawM = (rawArr, gArr, rsArr) => {
      for (let i=0;i<n;i++){
        if (!gArr[i] || rawArr[i]==null) continue;
        ctx.fillStyle = rsArr[i] ? '#22c55e' : '#ef4444';
        ctx.beginPath(); ctx.arc(xOf(i), yOf(rawArr[i]), rsArr[i]?4:2.8, 0, Math.PI*2); ctx.fill();
      }
    };
    if (c.cfg.showT1) drawM(c.r1, c.g1, c.rs1);
    if (c.cfg.showT2) drawM(c.r2, c.g2, c.rs2);
  }

  if (hoverIdx >= 0 && hoverIdx < n){
    const x = xOf(hoverIdx);
    ctx.strokeStyle = 'rgba(255,255,255,.45)';
    ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t+ph); ctx.stroke();
    const pt = s.samples[hoverIdx];
    const f = v => v==null ? '----' : v;
    document.getElementById('distTip').textContent =
      `t=${pt.t}s (dòng ${pt.line}) | T1 Raw=${f(c.r1[hoverIdx])} → KF=${f(c.k1[hoverIdx])} mm ${c.rs1[hoverIdx]?'[RESET]':c.g1[hoverIdx]?'[GATED]':''} | T2 Raw=${f(c.r2[hoverIdx])} → KF=${f(c.k2[hoverIdx])} mm ${c.rs2[hoverIdx]?'[RESET]':c.g2[hoverIdx]?'[GATED]':''}`;
  }
}

function drawHeightChart(s, c, hoverIdx=-1){
  const {ctx, W, H} = setupCanvas('heightChart', 260);
  const pad = {l:50, r:16, t:14, b:28};
  const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
  const n = s.samples.length;
  if (!n) return;
  const h1Raw = c.r1.map(v => v==null ? null : +(s.h0[0] - v).toFixed(2));
  const h1Kf  = c.k1.map((v,i) => (v==null||c.r1[i]==null) ? null : +(s.h0[0] - v).toFixed(2));
  const h2Raw = c.r2.map(v => v==null ? null : +(s.h0[1] - v).toFixed(2));
  const h2Kf  = c.k2.map((v,i) => (v==null||c.r2[i]==null) ? null : +(s.h0[1] - v).toFixed(2));

  const allH = [0, 35];
  if (c.cfg.showT1){ h1Raw.forEach(v=>v!=null&&allH.push(v)); h1Kf.forEach(v=>v!=null&&allH.push(v)); }
  if (c.cfg.showT2){ h2Raw.forEach(v=>v!=null&&allH.push(v)); h2Kf.forEach(v=>v!=null&&allH.push(v)); }
  s.items.forEach(it => allH.push(it.h, it.h_hi));
  const yMin = Math.min(-5, Math.floor((Math.min(...allH)-2)/5)*5);
  const yMax = Math.max(35, Math.ceil((Math.max(...allH)+3)/5)*5);
  const xOf = i => pad.l + (n > 1 ? (i / (n - 1)) * pw : pw / 2);
  const yOf = v => pad.t + ph - ((v - yMin) / (yMax - yMin)) * ph;

  // Threshold bands (detect=5, S/M, M/L)
  const bands = [
    {lo:5, hi:13, col:'rgba(56,189,248,0.06)', lbl:'S'},
    {lo:13, hi:25, col:'rgba(167,139,250,0.06)', lbl:'M'},
    {lo:25, hi:yMax, col:'rgba(245,158,11,0.06)', lbl:'L'},
  ];
  bands.forEach(b => {
    const y1 = yOf(Math.min(b.hi, yMax)), y2 = yOf(Math.max(b.lo, yMin));
    ctx.fillStyle = b.col; ctx.fillRect(pad.l, y1, pw, Math.max(0, y2 - y1));
  });

  ctx.strokeStyle = '#1e2736'; ctx.lineWidth = 1;
  ctx.fillStyle = '#8b9bb0'; ctx.font = '11px Consolas,monospace';
  for (let v=0; v<=yMax; v+=5){
    if (v < yMin) continue;
    const y = yOf(v);
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W-pad.r, y); ctx.stroke();
    ctx.fillText(v+'mm', 6, y+4);
  }
  // Dashed decision boundaries
  const th = [
    {v:5, col:'rgba(255,255,255,.25)', txt:'detect 5mm'},
    ...(c.cfg.showT1 ? [{v:13, col:'rgba(56,189,248,.5)', txt:'T1 S/M 13'}, {v:25, col:'rgba(56,189,248,.5)', txt:'T1 M/L 25'}] : []),
    ...(c.cfg.showT2 ? [{v:15, col:'rgba(245,158,11,.5)', txt:'T2 S/M 15'}, {v:27.5, col:'rgba(245,158,11,.5)', txt:'T2 M/L 27.5'}] : []),
  ];
  th.forEach(t => {
    const y = yOf(t.v);
    ctx.save(); ctx.setLineDash([4,4]); ctx.strokeStyle = t.col;
    ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(W-pad.r, y); ctx.stroke();
    ctx.fillStyle = t.col; ctx.fillText(t.txt, W - pad.r - 78, y - 3);
    ctx.restore();
  });

  if (c.cfg.showRaw){
    if (c.cfg.showT1) drawLine(ctx, h1Raw, xOf, yOf, 'rgba(56,189,248,0.28)', 1.1);
    if (c.cfg.showT2) drawLine(ctx, h2Raw, xOf, yOf, 'rgba(245,158,11,0.28)', 1.1);
  }
  if (c.cfg.showKf){
    if (c.cfg.showT1) drawLine(ctx, h1Kf, xOf, yOf, '#38bdf8', 2.2);
    if (c.cfg.showT2) drawLine(ctx, h2Kf, xOf, yOf, '#f59e0b', 2.2);
  }

  // Plot DO XONG items with IQR error bar
  s.items.forEach(it => {
    const x = xOf(Math.min(it.idx, n - 1));
    const y = yOf(it.h), yLo = yOf(it.h_lo), yHi = yOf(it.h_hi);
    const col = it.st !== 0 ? '#ef4444' : (it.action === 'PUSH' ? '#22c55e' : '#a78bfa');
    ctx.strokeStyle = col; ctx.lineWidth = it.st !== 0 ? 2.6 : 2;
    ctx.beginPath(); ctx.moveTo(x, yLo); ctx.lineTo(x, yHi); ctx.stroke();
    ctx.fillStyle = col;
    ctx.beginPath(); ctx.arc(x, y, it.st !== 0 ? 5.2 : 4.5, 0, Math.PI*2); ctx.fill();
    ctx.fillText(`${it.station==='TRAM1'?'T1':'T2'}:${it.size}(${it.h})${it.st?`[st=${it.st}]`:''}`, x + 6, y - 4);
  });

  if (hoverIdx >= 0 && hoverIdx < n){
    const x = xOf(hoverIdx);
    ctx.strokeStyle = 'rgba(255,255,255,.45)';
    ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, pad.t+ph); ctx.stroke();
    const f = v => v==null ? '—' : v.toFixed(2);
    document.getElementById('heightTip').textContent =
      `t=${c.t[hoverIdx]}s | h_T1 Raw=${f(h1Raw[hoverIdx])} → KF=${f(h1Kf[hoverIdx])} mm | h_T2 Raw=${f(h2Raw[hoverIdx])} → KF=${f(h2Kf[hoverIdx])} mm`;
  }
}

function drawResidualAndState(s, c, hoverIdx=-1){
  // Residual chart: Raw - KF
  {
    const {ctx, W, H} = setupCanvas('resChart', 120);
    const pad = {l:50, r:16, t:10, b:18};
    const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
    const n = s.samples.length;
    if (n){
      const e1 = c.r1.map((v,i) => (v!=null && c.k1[i]!=null) ? +(v - c.k1[i]).toFixed(2) : null);
      const e2 = c.r2.map((v,i) => (v!=null && c.k2[i]!=null) ? +(v - c.k2[i]).toFixed(2) : null);
      const vals = [3, -3];
      if (c.cfg.showT1) e1.forEach(v=>v!=null&&vals.push(v));
      if (c.cfg.showT2) e2.forEach(v=>v!=null&&vals.push(v));
      const mx = Math.max(3, Math.ceil(Math.max(...vals.map(Math.abs))));
      const xOf = i => pad.l + (n > 1 ? (i / (n - 1)) * pw : pw / 2);
      const yOf = v => pad.t + ph/2 - (v / mx) * (ph/2);
      ctx.strokeStyle = '#2b3544'; ctx.beginPath(); ctx.moveTo(pad.l, yOf(0)); ctx.lineTo(W-pad.r, yOf(0)); ctx.stroke();
      ctx.fillStyle = '#8b9bb0'; ctx.font = '10px Consolas,monospace';
      ctx.fillText('+'+mx, 8, pad.t+8); ctx.fillText('0mm', 8, yOf(0)+3); ctx.fillText('-'+mx, 8, H-pad.b);
      if (c.cfg.showT1) drawLine(ctx, e1, xOf, yOf, 'rgba(56,189,248,0.85)', 1.3);
      if (c.cfg.showT2) drawLine(ctx, e2, xOf, yOf, 'rgba(245,158,11,0.85)', 1.3);
      if (hoverIdx >= 0 && hoverIdx < n){
        const x = xOf(hoverIdx);
        ctx.strokeStyle = 'rgba(255,255,255,.45)';
        ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, H-pad.b); ctx.stroke();
      }
    }
  }
  // State bars
  {
    const {ctx, W, H} = setupCanvas('stateChart', 135);
    const pad = {l:72, r:16, t:8, b:12};
    const pw = W - pad.l - pad.r;
    const smp = s.samples;
    if (!smp.length) return;
    const rows = [
      {name:'SYNC T1', fn:x=>x.sync1, col:'#38bdf8', off:'#7f1d1d'},
      {name:'SYNC T2', fn:x=>x.sync2, col:'#f59e0b', off:'#7f1d1d'},
      {name:'LM393 T1', fn:x=>x.lm1, col:'#38bdf8', off:'#16202e'},
      {name:'LM393 T2', fn:x=>x.lm2, col:'#f59e0b', off:'#16202e'},
      {name:'SV PWM', fn:x=>(x.sv1>0||x.sv2>0)?1:0, col:'#a78bfa', off:'#16202e'},
    ];
    const rh = (H - pad.t - pad.b) / rows.length;
    const bw = Math.max(1.5, pw / smp.length);
    ctx.font = '11px Consolas,monospace';
    rows.forEach((r, ri) => {
      const y = pad.t + ri * rh;
      ctx.fillStyle = '#8b9bb0'; ctx.fillText(r.name, 6, y + rh * 0.68);
      smp.forEach((pt, i) => {
        ctx.fillStyle = r.fn(pt) ? r.col : r.off;
        ctx.fillRect(pad.l + (i / smp.length) * pw, y + 3, bw + 0.5, rh - 6);
      });
    });
    if (hoverIdx >= 0 && hoverIdx < smp.length){
      const x = pad.l + (hoverIdx / smp.length) * pw;
      ctx.strokeStyle = 'rgba(255,255,255,.55)';
      ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, H - pad.b); ctx.stroke();
    }
  }
}

function renderItems(s){
  document.getElementById('itemCount').textContent = `(${s.items.length} vật)`;
  document.getElementById('itemBody').innerHTML = s.items.map(it => `
    <tr>
      <td class="mono">${it.line}</td>
      <td class="mono">${it.t}</td>
      <td class="mono"><b>${esc(it.station)}</b></td>
      <td class="mono">#${it.ticket}</td>
      <td class="mono">${it.n}/${it.kept}</td>
      <td class="mono">${it.d_med.toFixed(1)}</td>
      <td class="mono"><b>${it.h.toFixed(1)}</b></td>
      <td class="mono">[${it.h_lo.toFixed(1)}, ${it.h_hi.toFixed(1)}]</td>
      <td><span class="badge b-detect">${esc(it.size)}</span></td>
      <td class="mono">st=${it.st}</td>
      <td><span class="badge ${it.action==='PUSH'?'b-ok':'b-info'}">${esc(it.action)}</span></td>
      <td class="mono">${esc(it.src)}</td>
    </tr>`).join('') || '<tr><td colspan="12" class="sub">Chưa có dòng DO XONG trong phiên này (chỉ có dữ liệu nền / trạng thái).</td></tr>';
}

function renderEvents(s){
  const list = s.events.filter(e => evFilter === 'all' || e.kind === evFilter);
  document.getElementById('evCount').textContent = `(${list.length}/${s.events.length})`;
  const bMap = {err:'b-err', warn:'b-warn', detect:'b-detect', boot:'b-ok', info:'b-info'};
  document.getElementById('evBody').innerHTML = list.map(e => `
    <tr>
      <td class="mono">${e.line}</td>
      <td class="mono">${esc(e.station)}</td>
      <td><span class="badge ${bMap[e.kind] || 'b-info'}">${esc(e.kind.toUpperCase())}</span></td>
      <td class="mono">${esc(e.text)}</td>
    </tr>`).join('') || '<tr><td colspan="4" class="sub">Không có sự kiện khớp bộ lọc.</td></tr>';
}

['distChart','heightChart','resChart','stateChart'].forEach(id => {
  const cv = document.getElementById(id);
  cv.addEventListener('mousemove', e => {
    const s = SESSIONS[currentIdx];
    if (!s || !s.samples.length || !computed) return;
    const rect = cv.getBoundingClientRect();
    const padL = id === 'stateChart' ? 72 : 50, padR = 16;
    const rel = (e.clientX - rect.left - padL) / Math.max(1, rect.width - padL - padR);
    const idx = Math.max(0, Math.min(s.samples.length - 1, Math.round(rel * (s.samples.length - 1))));
    drawDistChart(s, computed, idx);
    drawHeightChart(s, computed, idx);
    drawResidualAndState(s, computed, idx);
  });
});

document.getElementById('filePick').addEventListener('change', async e => {
  const f = e.target.files[0]; if (!f) return;
  const text = await f.text();
  SESSIONS.unshift(parseInBrowser(f.name, text, f.size));
  currentIdx = 0; rebuildSelector(); render();
});

function parseInBrowser(name, text, size){
  const reS = /TRAM1:\s*d=\s*(\d+|----)mm\s*\[\s*([A-Z_]+)\s*\|\s*#\s*(\d+)\]\s*TRAM2:\s*d=\s*(\d+|----)mm\s*\[\s*([A-Z_]+)\s*\|\s*#\s*(\d+)\]\s*\|\s*FSM=(\w+).*?RL26=(\d).*?LM1=\d\(([-V])\)\s+LM2=\d\(([-V])\).*?SV=\((\d+),(\d+)\)\s+Q=\((\d+),(\d+)\)\s+C1=\((\d+),(\d+)\)(?:\s+SYNC=\((\d+),(\d+)\))?\s+TRAYS=\((\d+),(\d+),(\d+)\)/;
  const reH = /\[(TRAM[12])\].*?H0(?:\s+FIXED)?=([0-9]+(?:\.[0-9]+)?)/;
  const reD = /\[(TRAM[12])\]\s+DO XONG\s+ticket=(\d+)\s+n=(\d+)\s+kept=(\d+)\s+d_med=([0-9.\-]+)\s+h=([0-9.\-]+)\s+\[([0-9.\-]+),([0-9.\-]+)\]\s+size=(\S+)\s+st=(\d+)\s+(\S+)(?:\s+src=(\S+))?/;
  const mN = name.match(/^([A-Za-z0-9]+)_(\d{4})_(\d{2})_(\d{2})\.(\d{2})\.(\d{2})\.(\d{2})/);
  const now = new Date(), p2 = n => String(n).padStart(2,'0');
  const ts = mN ? `${mN[4]}-${mN[3]}-${mN[2]} ${mN[5]}:${mN[6]}:${mN[7]}` :
    `${p2(now.getDate())}-${p2(now.getMonth()+1)}-${now.getFullYear()} ${p2(now.getHours())}:${p2(now.getMinutes())}:${p2(now.getSeconds())}`;
  const samples=[], events=[], items=[], h0=[null,null], no_frames=[0,0], ir_issues=[0,0], pushes=[0,0];
  let h0_mode = 'D-25 mặc định';
  text.split(/\r?\n/).forEach((raw, idx) => {
    const s = raw.trim(); if (!s) return;
    const m = s.match(reS);
    if (m){
      samples.push({i:samples.length, t:+(samples.length*0.5).toFixed(1), line:idx+1,
        d1:m[1]==='----'?null:+m[1], st1:m[2], c1n:+m[3], d2:m[4]==='----'?null:+m[4], st2:m[5], c2n:+m[6],
        fsm:m[7], rl:+m[8], lm1:m[9]==='V'?1:0, lm2:m[10]==='V'?1:0, sv1:+m[11], sv2:+m[12],
        q1:+m[13], q2:+m[14], sync1:m[17]!=null?+m[17]:1, sync2:m[18]!=null?+m[18]:1, trays:[+m[19],+m[20],+m[21]]});
    } else if (s.startsWith('[')){
      const hm = s.match(reH);
      if (hm){ h0[hm[1]==='TRAM1'?0:1]=+hm[2]; if (s.includes('H0 FIXED')) h0_mode='H0 FIXED'; else if (s.includes('CALIB C1')) h0_mode='CALIB C1'; }
      const dm = s.match(reD);
      if (dm) items.push({idx:samples.length, t:+(samples.length*0.5).toFixed(1), line:idx+1, station:dm[1], ticket:+dm[2], n:+dm[3], kept:+dm[4], d_med:+dm[5], h:+dm[6], h_lo:+dm[7], h_hi:+dm[8], size:dm[9], st:+dm[10], action:dm[11], src:dm[12]||'raw'});
      const st = s.includes('[TRAM1]')?'TRAM1':(s.includes('[TRAM2]')?'TRAM2':'SYS');
      const kind = /NO FRAMES|STUCK|LOI|FAILED/.test(s)?'err':(/IR_TIMEOUT|IR_NO_TICKET|SYNC_LOST|REFUSED/.test(s)?'warn':(/PUSH|DO XONG|TOF ticket/.test(s)?'detect':(/H0 FIXED|CALIB|AUTO-START|RELAY/.test(s)?'boot':'info')));
      if (s.includes('NO FRAMES')) no_frames[st==='TRAM1'?0:1]++;
      if (/IR_TIMEOUT|IR_NO_TICKET|SYNC_LOST/.test(s)) ir_issues[st==='TRAM1'?0:1]++;
      if (s.includes(' PUSH') && s.includes('IR ticket')) pushes[st==='TRAM1'?0:1]++;
      events.push({idx:samples.length, line:idx+1, station:st, kind, text:s});
    }
  });
  const last = samples[samples.length-1], sync_end = last?[last.sync1,last.sync2]:[null,null];
  const c1 = runKalman(samples.map(x=>x.d1), null, {q:0.01,rmin:1,gate:2,nreset:2,sigma:2});
  const c2 = runKalman(samples.map(x=>x.d2), null, {q:0.01,rmin:1,gate:2,nreset:2,sigma:2});
  return {file:name, port:mN?mN[1]:'LOCAL', timestamp:ts, size_bytes:size, duration_s:+(samples.length*0.5).toFixed(1),
    h0:[h0[0]??98.90, h0[1]??100.10], h0_mode,
    stats1_raw:calcStats(samples.map(x=>x.d1).filter(v=>v!=null)), stats1_kf:calcStats(c1.out.filter((v,i)=>v!=null&&samples[i].d1!=null)),
    stats2_raw:calcStats(samples.map(x=>x.d2).filter(v=>v!=null)), stats2_kf:calcStats(c2.out.filter((v,i)=>v!=null&&samples[i].d2!=null)),
    no_frames, ir_issues, pushes, sync_end, sv_end:last?[last.sv1,last.sv2]:[null,null], trays_end:last?last.trays:[0,0,0],
    fsm_end:last?last.fsm:'-', rl_end:last?last.rl:null, health:(no_frames[0]+no_frames[1]>0||sync_end.includes(0))?'WARN':'OK',
    samples, items, events};
}

function render(){
  const s = SESSIONS[currentIdx];
  if (!s) return;
  computed = computeSession(s);
  renderCards(s, computed);
  drawDistChart(s, computed);
  drawHeightChart(s, computed);
  drawResidualAndState(s, computed);
  renderItems(s);
  renderEvents(s);
}

window.addEventListener('resize', render);
rebuildSelector();
render();
</script>
</body>
</html>
"""


def render_html(sessions: list[dict], generated_at: str) -> str:
    payload = json.dumps(sessions, ensure_ascii=False).replace("</", "<\\/")
    return (
        HTML_TEMPLATE
        .replace("__GENERATED_AT__", generated_at)
        .replace("__SESSIONS_JSON__", payload)
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Visualize Pico serial logs (Raw vs Kalman) into DD-MM-YYYY_HH-MM-SS HTML.")
    ap.add_argument(
        "log_dir",
        nargs="?",
        default=str(Path(__file__).resolve().parent / "logs" / "serial"),
        help="Thu muc chua log serial (mac dinh: logs/serial)",
    )
    ap.add_argument(
        "--out",
        default=None,
        help="Duong dan file HTML dau ra (mac dinh: visual_DD-MM-YYYY_HH-MM-SS.html trong log_dir)",
    )
    args = ap.parse_args(argv)

    log_dir = Path(args.log_dir)
    if not log_dir.is_dir():
        print(f"Khong tim thay thu muc: {log_dir}", file=sys.stderr)
        return 1

    txt_files = sorted(
        (p for p in log_dir.glob("*.txt") if p.stat().st_size > 0),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not txt_files:
        print(f"Khong co file .txt nao trong: {log_dir}", file=sys.stderr)
        return 1

    sessions = [parse_log(p) for p in txt_files]
    now = dt.datetime.now()
    generated_at = now.strftime("%d-%m-%Y %H:%M:%S")
    out_path = Path(args.out) if args.out else log_dir / f"visual_{now.strftime('%d-%m-%Y_%H-%M-%S')}.html"
    out_path.write_text(render_html(sessions, generated_at), encoding="utf-8")
    print(f"OK: {out_path} ({len(sessions)} phien, {sum(len(s['samples']) for s in sessions)} mau)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
