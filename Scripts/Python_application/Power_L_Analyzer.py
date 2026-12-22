#!/usr/bin/env python3
"""
Power-L-Meter Pro — STM32F401 High-Power Inductor Saturation & DCR Analyzer
Single-file PySide6 desktop instrument with:
  - 2-way USB CDC control, configurable warm-up/averaging, 42/21 MHz ADC control
  - Auto-polarity Kelvin DCR with high-DCR & disconnected-cable diagnostics
  - Big, readable MATLAB-inspired UI with Dark (default) / Light mode toggle
  - Per-test timestamped folders (raw CSV, HTML datasheet report, 25-pt LUT, LTspice model, 5 PNG plots)
  - Guided 1-multimeter Calibration Wizard with 10 s thermal safety bar
  - Nonlinear SMPS Calculator (Buck / Boost / Buck-Boost) using real measured L(I) & DCR

Install dependencies once:
    pip install PySide6 pyserial numpy scipy matplotlib

Run:
    python power_l_analyzer.py
"""

import os
import re
import sys
import html
import time
import queue
import webbrowser
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter

import matplotlib
matplotlib.use("QtAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar

import serial
import serial.tools.list_ports

from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox,
    QSlider, QTabWidget, QFrame, QFileDialog, QTextEdit, QProgressBar,
    QMessageBox, QScrollArea, QSizePolicy, QSplitter, QGroupBox
)


# =============================================================================
# 1. THEMES (Minimal Technical / MATLAB-Inspired — Dark Default + Light Mode)
# =============================================================================

THEMES = {
    "dark": {
        "bg":        "#0f141b",
        "surface":   "#161d27",
        "card":      "#1b2431",
        "border":    "#2a3545",
        "text":      "#e8eef6",
        "subtext":   "#95a5bc",
        "accent":    "#38bdf8",
        "accent_hv": "#0ea5e9",
        "gold":      "#facc15",
        "amber":     "#f59e0b",
        "green":     "#34d399",
        "red":       "#f87171",
        "pink":      "#f472b6",
        "purple":    "#c084fc",
        "grid":      "#263244",
        "raw_dot":   "#52647d",
        "zone_lin":  ("#14532d", 0.30, "#4ade80"),
        "zone_soft": ("#713f12", 0.30, "#facc15"),
        "zone_hard": ("#7f1d1d", 0.30, "#f87171"),
    },
    "light": {
        "bg":        "#f3f5f8",
        "surface":   "#ffffff",
        "card":      "#f8fafc",
        "border":    "#d0d8e2",
        "text":      "#141c26",
        "subtext":   "#526277",
        "accent":    "#0072bd",   # Classic MATLAB blue
        "accent_hv": "#005a96",
        "gold":      "#d97706",
        "amber":     "#d97706",
        "green":     "#059669",
        "red":       "#dc2626",
        "pink":      "#db2777",
        "purple":    "#7c3aed",
        "grid":      "#dce3ec",
        "raw_dot":   "#94a3b8",
        "zone_lin":  ("#dcfce7", 0.65, "#15803d"),
        "zone_soft": ("#fef3c7", 0.65, "#b45309"),
        "zone_hard": ("#fee2e2", 0.65, "#b91c1c"),
    },
}


def build_qss(t: dict) -> str:
    return f"""
    QMainWindow, QWidget {{
        background-color: {t['bg']};
        color: {t['text']};
        font-family: "Segoe UI", "Inter", sans-serif;
        font-size: 9.5pt;
    }}
    QFrame#TopBar, QFrame#ControlBar, QFrame#KpiCard, QFrame#CalCard, QGroupBox {{
        background-color: {t['surface']};
        border: 1px solid {t['border']};
        border-radius: 6px;
    }}
    QGroupBox {{
        font-weight: 600;
        padding-top: 16px;
        margin-top: 8px;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 6px;
        color: {t['accent']};
    }}
    QLabel#KpiTitle {{
        color: {t['subtext']};
        font-size: 8.5pt;
        font-weight: 600;
        letter-spacing: 0.4px;
        background: transparent;
    }}
    QLabel#KpiValue {{
        color: {t['text']};
        font-size: 16pt;
        font-weight: 700;
        font-family: "Consolas", "Segoe UI", monospace;
        background: transparent;
    }}
    QLabel#KpiSub {{
        color: {t['subtext']};
        font-size: 8.5pt;
        background: transparent;
    }}
    QPushButton {{
        background-color: {t['card']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 5px;
        padding: 5px 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        border-color: {t['accent']};
    }}
    QPushButton:disabled {{
        color: {t['subtext']};
        opacity: 0.5;
    }}
    QPushButton#PrimaryBtn {{
        background-color: {t['accent']};
        color: #ffffff;
        border: 1px solid {t['accent']};
        padding: 6px 16px;
    }}
    QPushButton#PrimaryBtn:hover {{
        background-color: {t['accent_hv']};
    }}
    QPushButton#DangerBtn {{
        background-color: {t['red']};
        color: #ffffff;
        border: 1px solid {t['red']};
        padding: 6px 14px;
    }}
    QPushButton#ToggleBtn:checked {{
        background-color: {t['accent']};
        color: #ffffff;
        border-color: {t['accent']};
    }}
    QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
        background-color: {t['card']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 4px;
        padding: 4px 8px;
    }}
    QTextEdit {{
        background-color: {t['card']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 4px;
        font-family: "Consolas", monospace;
        font-size: 9pt;
    }}
    QTabWidget::pane {{
        border: 1px solid {t['border']};
        border-radius: 6px;
        background-color: {t['bg']};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: {t['surface']};
        color: {t['subtext']};
        border: 1px solid {t['border']};
        border-bottom: none;
        border-top-left-radius: 5px;
        border-top-right-radius: 5px;
        padding: 7px 16px;
        margin-right: 3px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background-color: {t['card']};
        color: {t['accent']};
        border-bottom: 2px solid {t['accent']};
    }}
    QProgressBar {{
        background-color: {t['card']};
        border: 1px solid {t['border']};
        border-radius: 4px;
        text-align: center;
        color: {t['text']};
        height: 18px;
    }}
    QProgressBar::chunk {{
        background-color: {t['accent']};
        border-radius: 3px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    """


# =============================================================================
# 2. CORE ANALYSIS, DCR DIAGNOSTICS, SMPS CALCULATOR & HTML/LUT EXPORTER
# =============================================================================

DEFAULT_CAL = {
    "vref_mv": 3300.0,
    "vcap_div": 5.90,
    "r_chg": 55.0,
    "r_shunt": 1.0 / 9.0,
    "gain_sp": 21.0,
    "off_sp": 0.0,
    "gain_sm": 21.0,
    "off_sm": 0.0,
    "zero_diff": 0.0,
    "c_bank_uf": 4000.0,
    "r_loop_extra": 0.045,
}


def parse_raw_lines(lines):
    cal = dict(DEFAULT_CAL)
    v_rail = 11.7
    adc_clk = 42
    dcr_rows = []
    pulses = {}

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("CAL,"):
            vals = [float(x) for x in line.split(",")[1:]]
            keys = [
                "vref_mv", "vcap_div", "r_chg", "r_shunt",
                "gain_sp", "off_sp", "gain_sm", "off_sm",
                "zero_diff", "c_bank_uf", "r_loop_extra",
            ]
            for k, val in zip(keys, vals):
                cal[k] = val
        elif line.startswith("ADCCLK,"):
            adc_clk = int(float(line.split(",")[1]))
        elif line.startswith("RAIL,"):
            v_rail = float(line.split(",")[1]) / 1000.0
        elif line.startswith("DCR,"):
            vals = [float(x) for x in line.split(",")[1:]]
            if len(vals) >= 7:
                dcr_rows.append(vals[1:7])
            elif len(vals) == 6:
                dcr_rows.append(vals)
        elif line.startswith("PULSE_HDR,"):
            v = [float(x) for x in line.split(",")[1:]]
            pid = int(v[0])
            pulses[pid] = {
                "id": pid,
                "v_before": v[1] / 1000.0,
                "v_after": v[2] / 1000.0,
                "pre_us": v[3],
                "pulse_us": v[4],
                "dt_us": v[5] / 1000.0,
                "sd_pre": int(v[6]),
                "sd_post": int(v[7]),
                "raw": [],
            }
        elif line.startswith("P") and "," in line and not line.startswith("PULSE_HDR"):
            parts = line.split(",")
            try:
                pid = int(parts[0][1:])
            except ValueError:
                continue
            if pid in pulses:
                pulses[pid]["raw"].extend(int(x) for x in parts[1:] if x)

    return cal, v_rail, adc_clk, dcr_rows, pulses


def analyze_dcr(cal, v_rail, dcr_rows):
    """
    Smart 4-wire Kelvin DCR evaluator:
      - Auto-corrects swapped Sense+/Sense- clips with zero loss of accuracy
      - Distinguishes High DCR (> Kelvin ceiling, ~0.64 ohm) from disconnected Sense or Power clips
      - Never misreports clipped / open states as 0.0 mOhm
    """
    if not dcr_rows:
        return {
            "status": "NO_DATA", "valid": False, "r_dut": 0.0, "r_std": 0.0,
            "r_bound": 0.0, "swapped": False, "v_cap": 0.0, "i_dcr_ma": 0.0,
            "display": "No DCR Data", "detail": "No DCR frames in capture",
        }

    arr = np.array(dcr_rows, dtype=float)
    sp_arr = arr[:, 0]
    sm_arr = arr[:, 1]
    vc_arr = arr[:, 2] / 1000.0
    sh_arr = arr[:, 3]

    sp_med = float(np.median(sp_arr))
    sm_med = float(np.median(sm_arr))
    vc_med = float(np.median(vc_arr))
    sh_med = float(np.median(sh_arr))

    clip_thr = cal["vref_mv"] - 50.0
    sp_clip = sp_med >= clip_thr
    sm_clip = sm_med >= clip_thr
    i_dcr_ma = max((v_rail - 0.15 - vc_med) / cal["r_chg"] * 1000.0, 1.0)

    # 1. Open circuit on main power clips / DUT
    if vc_med > max(2.0, 0.80 * v_rail) and sh_med < 4.0:
        return {
            "status": "OPEN_DUT", "valid": False, "r_dut": 0.0, "r_std": 0.0,
            "r_bound": 0.0, "swapped": False, "v_cap": vc_med, "i_dcr_ma": 0.0,
            "display": "Open Circuit", "detail": "DUT / power clips disconnected (Vcap ≈ Vrail)",
        }

    # 2. Both Sense+ and Sense- clipped at 3.3 V
    if sp_clip and sm_clip:
        if vc_med < 0.18:
            return {
                "status": "SENSE_DISCONNECTED", "valid": False, "r_dut": 0.0, "r_std": 0.0,
                "r_bound": 0.0, "swapped": False, "v_cap": vc_med, "i_dcr_ma": i_dcr_ma,
                "display": "Sense Unplugged", "detail": f"Both Sense clips floating at 3.3V (Vcap={vc_med:.3f}V)",
            }
        v_max_in = (cal["vref_mv"] / cal["gain_sp"]) - cal["off_sp"]
        r_max = max((v_max_in - 28.0) / i_dcr_ma, 0.50)
        return {
            "status": "SENSE_CLIP_BOTH", "valid": False, "r_dut": r_max, "r_std": 0.0,
            "r_bound": r_max, "swapped": False, "v_cap": vc_med, "i_dcr_ma": i_dcr_ma,
            "display": f"> {r_max:.2f} Ω / Unplugged",
            "detail": f"Both Sense channels saturated (Vcap={vc_med:.3f}V)",
        }

    # 3. Exactly ONE Sense channel clipped -> either 1 floating sense clip OR High DCR (> ~0.64 ohm)
    if sp_clip ^ sm_clip:
        swapped = bool(sm_clip)
        if vc_med < 0.13:
            which = "Sense−" if sm_clip else "Sense+"
            return {
                "status": "ONE_SENSE_OPEN", "valid": False, "r_dut": 0.0, "r_std": 0.0,
                "r_bound": 0.0, "swapped": swapped, "v_cap": vc_med, "i_dcr_ma": i_dcr_ma,
                "display": f"{which} Disconnected",
                "detail": f"{which} clipped while Vcap={vc_med*1000:.0f}mV is low",
            }
        if not swapped:
            v_lo_mv = (sm_med / cal["gain_sm"]) - cal["off_sm"]
            v_hi_max = (cal["vref_mv"] / cal["gain_sp"]) - cal["off_sp"]
        else:
            v_lo_mv = (sp_med / cal["gain_sp"]) - cal["off_sp"]
            v_hi_max = (cal["vref_mv"] / cal["gain_sm"]) - cal["off_sm"]

        r_bound = max((v_hi_max - v_lo_mv) / i_dcr_ma, 0.50)
        r_rough = max((vc_med * 1000.0 - v_lo_mv) / i_dcr_ma, r_bound)
        rev_note = " (Sense reversed)" if swapped else ""
        return {
            "status": "HIGH_DCR", "valid": False, "r_dut": r_rough, "r_std": 0.0,
            "r_bound": r_bound, "swapped": swapped, "v_cap": vc_med, "i_dcr_ma": i_dcr_ma,
            "display": f"> {r_bound:.2f} Ω",
            "detail": f"Exceeds 4-wire range; ~{r_rough:.2f} Ω rough via Vcap{rev_note}",
        }

    # 4. Normal 4-Wire Kelvin Measurement (handles reversed Sense+ / Sense- seamlessly)
    r_list = []
    swapped = False
    for sp, sm, vc in zip(sp_arr, sm_arr, vc_arr):
        vp_in = (sp / cal["gain_sp"]) - cal["off_sp"]
        vm_in = (sm / cal["gain_sm"]) - cal["off_sm"]
        dv = (vp_in - vm_in) - cal["zero_diff"]
        if dv < -0.25:
            swapped = True
            dv = -dv
        i_ma = max((v_rail - 0.15 - vc) / cal["r_chg"] * 1000.0, 1.0)
        r_list.append(max(dv / i_ma, 0.0))

    r_mean = float(np.mean(r_list))
    r_std = float(np.std(r_list, ddof=1)) if len(r_list) > 1 else 0.0
    disp = f"{r_mean * 1000:.2f} mΩ" if r_mean < 1.0 else f"{r_mean:.3f} Ω"
    detail = f"±{r_std * 1000:.2f} mΩ ({len(r_list)}× avg @ {i_dcr_ma:.0f} mA)"
    if swapped:
        detail += " · Polarity auto-corrected"

    return {
        "status": "OK", "valid": True, "r_dut": r_mean, "r_std": r_std,
        "r_bound": 0.0, "swapped": swapped, "v_cap": vc_med, "i_dcr_ma": i_dcr_ma,
        "display": disp, "detail": detail,
    }


def _find_sat_pt(L_diff, I_filt, psi_uWb, E_uJ, L0, frac, start_idx):
    rel = np.where(L_diff[start_idx:] < frac * L0)[0]
    if len(rel) == 0:
        return np.nan, np.nan, np.nan
    k = start_idx + int(rel[0])
    return float(I_filt[k]), float(psi_uWb[k]), float(E_uJ[k])


def analyze_capture(raw_lines, smooth_frac=0.06, source_name="Live Capture"):
    cal, v_rail, adc_clk, dcr_rows, pulses = parse_raw_lines(raw_lines)
    if not pulses:
        raise ValueError("No pulse waveform data found in capture.")

    dcr = analyze_dcr(cal, v_rail, dcr_rows)
    r_dut = dcr["r_dut"]
    r_dut_100c = r_dut * (1.0 + 0.00393 * (100.0 - 25.0))

    pids = sorted(pulses.keys())
    if len(pids) == 2 and abs(pulses[pids[0]]["pulse_us"] - pulses[pids[1]]["pulse_us"]) > 5:
        pids = [pids[1]]

    n_shots = len(pids)
    p0 = pulses[pids[0]]
    dt_us = p0["dt_us"]
    dt = dt_us * 1e-6
    pre_us = p0["pre_us"]
    pul_us = p0["pulse_us"]

    t_list, i_list, t_peaks, i_peaks, vb_list, va_list = [], [], [], [], [], []
    for pid in pids:
        p = pulses[pid]
        raw = np.array(p["raw"], dtype=float)
        tk = np.arange(len(raw)) * p["dt_us"] - p["pre_us"]
        ik = (raw * (cal["vref_mv"] / 1000.0 / 4095.0)) / cal["r_shunt"]
        pre_mask = tk < -3.0
        if np.any(pre_mask):
            ik = ik - float(np.median(ik[pre_mask]))

        in_p = np.where((tk >= 2.0) & (tk <= p["pulse_us"] + 5.0))[0]
        if len(in_p) < 6:
            raise ValueError(f"Shot {pid} has too few samples in pulse window.")
        rel_pk = int(np.argmax(ik[in_p]))
        t_peaks.append(float(tk[in_p[rel_pk]]))
        i_peaks.append(float(ik[in_p[rel_pk]]))
        vb_list.append(p["v_before"])
        va_list.append(p["v_after"])
        t_list.append(tk)
        i_list.append(ik)

    vb_avg = float(np.mean(vb_list))
    va_avg = float(np.mean(va_list))

    # --- Guard 1: 12 V supply missing / turned off ---
    if v_rail < 4.5 or vb_avg < 3.0:
        raise ValueError(
            f"12V power supply not detected (Rail = {v_rail:.2f} V, Pulse V_cap = {vb_avg:.2f} V).\n"
            "Turn ON / connect the 12V supply and run again."
        )

    # --- Guard 2: No inductor connected (open circuit) ---
    if max(i_peaks) < 0.25:
        raise ValueError(
            f"No inductor / open circuit detected (Peak current = {max(i_peaks):.2f} A at {vb_avg:.2f} V).\n"
            "Check that DUT+ and DUT- power clips are connected."
        )

    t_start = 2.5
    t_end = min(t_peaks) - max(1.5 * dt_us, 1.0)
    if t_end <= t_start + 6 * dt_us:
        t_start = 1.5
        t_end = min(t_peaks) - dt_us
    t_grid = np.arange(t_start, t_end, dt_us)
    if len(t_grid) < 11:
        raise ValueError("Ramp is too short to filter (< 11 samples). Inductor may be shorted or < 1 µH.")

    I_mat = np.column_stack([np.interp(t_grid, tk, ik) for tk, ik in zip(t_list, i_list)])
    I_avg = np.mean(I_mat, axis=1)
    I_res = I_mat - I_avg[:, None]

    # Median spike removal + 2nd-order Savitzky-Golay smooth & analytical dI/dt
    I_med = median_filter(I_avg, size=5, mode="nearest")
    m = int(np.clip(round(smooth_frac * len(I_med)), 4, 45))
    if 2 * m + 3 >= len(I_med):
        m = max((len(I_med) - 3) // 2, 1)

    x = np.arange(-m, m + 1, dtype=float)
    C = np.linalg.pinv(np.vstack([x**0, x**1, x**2]).T)
    I_filt = np.convolve(I_med, C[0, ::-1], mode="valid")
    dIdt = np.convolve(I_med, C[1, ::-1] / dt, mode="valid")
    t_v = t_grid[m:-m]

    r_loop = cal["r_shunt"] + cal["r_loop_extra"] + r_dut
    c_bank = cal["c_bank_uf"] * 1e-6

    q_pre = 0.5 * max(float(I_med[0]), 0.0) * (t_start * 1e-6)
    q_cum = q_pre + np.concatenate([[0.0], np.cumsum(0.5 * (I_med[:-1] + I_med[1:]) * dt)])
    v_cap_t = vb_avg - q_cum[m:-m] / c_bank
    v_L = v_cap_t - I_filt * r_loop

    L_diff = (v_L / np.maximum(dIdt, 1e3)) * 1e6  # uH

    n_v = len(L_diff)
    early_n = min(max(5, round(0.25 * n_v)), n_v)
    valid_early = L_diff[:early_n][L_diff[:early_n] > 0]
    L0 = float(np.median(valid_early)) if len(valid_early) else float(np.median(L_diff[L_diff > 0]))

    pk_reg = min(max(8, round(0.35 * n_v)), n_v)
    idx_lpk = int(np.argmax(L_diff[:pk_reg]))
    L_peak = float(L_diff[idx_lpk])
    I_lpk = float(I_filt[idx_lpk])
    L_end = float(np.median(L_diff[max(0, n_v - 5):]))

    psi_uWb = L0 * I_filt[0] + np.concatenate([[0.0], np.cumsum(0.5 * (v_L[:-1] + v_L[1:]) * dt)]) * 1e6
    L_sec = psi_uWb / np.maximum(I_filt, 0.1)

    p_mag = v_L * I_filt
    E_uJ = 0.5 * L0 * (I_filt[0] ** 2) + np.concatenate([[0.0], np.cumsum(0.5 * (p_mag[:-1] + p_mag[1:]) * dt)]) * 1e6
    E_lin_uJ = 0.5 * L0 * (I_filt ** 2)

    P_cu_25 = (I_filt ** 2) * r_dut
    P_cu_100 = (I_filt ** 2) * r_dut_100c

    start_sat = max(idx_lpk, early_n // 2)
    s10, p10, e10 = _find_sat_pt(L_diff, I_filt, psi_uWb, E_uJ, L0, 0.90, start_sat)
    s20, p20, e20 = _find_sat_pt(L_diff, I_filt, psi_uWb, E_uJ, L0, 0.80, start_sat)
    s30, p30, e30 = _find_sat_pt(L_diff, I_filt, psi_uWb, E_uJ, L0, 0.70, start_sat)
    s50, p50, e50 = _find_sat_pt(L_diff, I_filt, psi_uWb, E_uJ, L0, 0.50, start_sat)

    if np.isnan(s50) or np.isnan(s20):
        knee_ratio = np.nan
        core_class = "Linear / High-Isat (> 18 A)"
    else:
        knee_ratio = s50 / s20
        if knee_ratio < 1.35:
            core_class = "Sharp Knee (Gapped Ferrite)"
        elif knee_ratio < 1.85:
            core_class = "Moderate Knee (Ferrite / HF)"
        else:
            core_class = "Soft Saturation (Powder Core)"

    if dcr["valid"] and r_dut > 1e-5:
        tau_ms = (L0 * 1e-6 / r_dut) * 1e3
        i_rms_05w = float(np.sqrt(0.5 / r_dut))
        i_rms_10w = float(np.sqrt(1.0 / r_dut))
        i_rms_20w = float(np.sqrt(2.0 / r_dut))
        p_cu_s20 = float((s20 ** 2) * r_dut) if not np.isnan(s20) else np.nan
        bottleneck = "Magnetic (Core-Limited)" if (not np.isnan(s20) and s20 < i_rms_10w) else "Thermal (Copper-Limited)"
    else:
        tau_ms = i_rms_05w = i_rms_10w = i_rms_20w = p_cu_s20 = np.nan
        bottleneck = dcr["display"]

    shot_wn = [float(np.std(np.diff(I_mat[:, k], 2)) / np.sqrt(6) * 1000.0) for k in range(n_shots)]
    noise_raw = float(np.median(shot_wn))
    noise_avg = float(np.std(np.diff(I_avg, 2)) / np.sqrt(6) * 1000.0)
    hw_trip = (float(np.mean(t_peaks)) < pul_us - 4 * dt_us) and (float(np.mean(i_peaks)) > 15.0)

    I_src = np.concatenate([[0.0], I_filt])
    I_sp = np.linspace(0.0, float(I_filt[-1]), 10)
    Psi_sp = np.interp(I_sp, I_src, np.concatenate([[0.0], psi_uWb]))
    ltspice_expr = "flux=table(x, " + ", ".join(f"{iv:.2f},{pv:.1f}u" for iv, pv in zip(I_sp, Psi_sp)) + ")"

    I_lut = np.linspace(0.0, float(I_filt[-1]), 25)
    lut = {
        "I_A": I_lut,
        "L_diff_uH": np.interp(I_lut, I_src, np.concatenate([[L0], L_diff])),
        "L_sec_uH": np.interp(I_lut, I_src, np.concatenate([[L0], L_sec])),
        "Psi_uWb": np.interp(I_lut, I_src, np.concatenate([[0.0], psi_uWb])),
        "Energy_uJ": np.interp(I_lut, I_src, np.concatenate([[0.0], E_uJ])),
        "P_cu_25C_W": (I_lut ** 2) * r_dut,
        "P_cu_100C_W": (I_lut ** 2) * r_dut_100c,
    }

    return {
        "source_name": source_name,
        "raw_lines": list(raw_lines),
        "cal": cal,
        "v_rail": v_rail,
        "adc_clk": adc_clk,
        "dcr": dcr,
        "r_dut": r_dut,
        "r_dut_100c": r_dut_100c,
        "n_shots": n_shots,
        "dt_us": dt_us,
        "pre_us": pre_us,
        "pul_us": pul_us,
        "vb_avg": vb_avg,
        "va_avg": va_avg,
        "t_list": t_list,
        "i_list": i_list,
        "t_peaks": t_peaks,
        "i_peaks": i_peaks,
        "t_grid": t_grid,
        "I_avg": I_avg,
        "I_res": I_res,
        "t_v": t_v,
        "I_filt": I_filt,
        "dIdt": dIdt,
        "v_L": v_L,
        "L_diff": L_diff,
        "L_sec": L_sec,
        "psi_uWb": psi_uWb,
        "E_uJ": E_uJ,
        "E_lin_uJ": E_lin_uJ,
        "P_cu_25": P_cu_25,
        "P_cu_100": P_cu_100,
        "L0": L0,
        "L_peak": L_peak,
        "I_lpk": I_lpk,
        "L_end": L_end,
        "sat": {
            "10": (s10, p10, e10),
            "20": (s20, p20, e20),
            "30": (s30, p30, e30),
            "50": (s50, p50, e50),
        },
        "knee_ratio": knee_ratio,
        "core_class": core_class,
        "tau_ms": tau_ms,
        "i_rms_05w": i_rms_05w,
        "i_rms_10w": i_rms_10w,
        "i_rms_20w": i_rms_20w,
        "p_cu_s20": p_cu_s20,
        "bottleneck": bottleneck,
        "noise_raw": noise_raw,
        "noise_avg": noise_avg,
        "hw_trip": hw_trip,
        "ltspice_expr": ltspice_expr,
        "lut": lut,
        "smooth_frac": smooth_frac,
    }

def smps_calculate(res, topology, v_in, v_out, i_out, f_sw_khz, temp_c=75.0):
    """Nonlinear SMPS operating-point evaluator using real measured L_diff(I) and DCR."""
    if v_in <= 0.1 or v_out <= 0.1 or i_out <= 0.0 or f_sw_khz <= 0.1:
        raise ValueError("All converter inputs must be positive.")

    if topology == "Buck":
        if v_out >= v_in:
            raise ValueError("Buck converter requires V_in > V_out.")
        D = v_out / v_in
        i_avg = i_out
        v_on = v_in - v_out
    elif topology == "Boost":
        if v_out <= v_in:
            raise ValueError("Boost converter requires V_out > V_in.")
        D = 1.0 - (v_in / v_out)
        i_avg = i_out / max(1.0 - D, 0.05)
        v_on = v_in
    else:  # Buck-Boost (inverting magnitude)
        D = v_out / (v_in + v_out)
        i_avg = i_out / max(1.0 - D, 0.05)
        v_on = v_in

    f_hz = f_sw_khz * 1e3
    t_on = D / f_hz

    I_src = np.concatenate([[0.0], res["I_filt"]])
    L_src = np.concatenate([[res["L0"]], res["L_diff"]])
    i_max_meas = float(res["I_filt"][-1])

    L_at_avg = float(np.interp(min(i_avg, i_max_meas), I_src, L_src))
    dI = (v_on * t_on) / max(L_at_avg * 1e-6, 1e-9)
    L_eff = L_at_avg
    for _ in range(4):
        i_pk_tmp = i_avg + 0.5 * dI
        i_min_tmp = max(0.0, i_avg - 0.5 * dI)
        L_eff = float(np.mean(np.interp(
            np.linspace(min(i_min_tmp, i_max_meas), min(i_pk_tmp, i_max_meas), 9),
            I_src, L_src,
        )))
        dI = (v_on * t_on) / max(L_eff * 1e-6, 1e-9)

    i_peak = i_avg + 0.5 * dI
    i_min = i_avg - 0.5 * dI
    ccm = i_min > 0.0
    if not ccm:
        p_out = v_out * i_out
        if topology == "Buck":
            i_peak = float(np.sqrt(max(2.0 * i_out * (v_in - v_out) * v_out / (v_in * max(L_eff * 1e-6, 1e-9) * f_hz), 0.0)))
        else:
            i_peak = float(np.sqrt(max(2.0 * p_out / (max(L_eff * 1e-6, 1e-9) * f_hz), 0.0)))
        i_min = 0.0
        dI = i_peak

    i_rms = float(np.sqrt(i_avg ** 2 + (dI ** 2) / 12.0)) if ccm else float(i_peak * np.sqrt(D / 3.0))
    L_at_peak = float(np.interp(min(i_peak, i_max_meas), I_src, L_src))
    drop_pct = (1.0 - L_at_peak / res["L0"]) * 100.0

    r_25 = res["r_dut"]
    r_hot = r_25 * (1.0 + 0.00393 * (temp_c - 25.0))
    p_cu_25 = (i_rms ** 2) * r_25
    p_cu_hot = (i_rms ** 2) * r_hot

    s20 = res["sat"]["20"][0]
    s30 = res["sat"]["30"][0]
    margin_20 = ((s20 - i_peak) / s20 * 100.0) if not np.isnan(s20) else np.nan
    margin_30 = ((s30 - i_peak) / s30 * 100.0) if not np.isnan(s30) else np.nan

    if i_peak > i_max_meas:
        verdict = "FAIL — Exceeds Tested Range"
        v_level = "fail"
    elif (not np.isnan(s30) and i_peak >= s30) or drop_pct >= 30.0:
        verdict = "FAIL — Core Saturates (>30% L Drop)"
        v_level = "fail"
    elif (not np.isnan(s20) and i_peak >= s20) or drop_pct >= 20.0:
        verdict = "MARGINAL — Enters Soft Saturation (20–30% Drop)"
        v_level = "warn"
    else:
        verdict = "PASS — Operating Safely in Linear Region"
        v_level = "pass"

    return {
        "topology": topology, "v_in": v_in, "v_out": v_out, "i_out": i_out,
        "f_sw_khz": f_sw_khz, "temp_c": temp_c, "D": D, "mode": "CCM" if ccm else "DCM",
        "i_avg": i_avg, "i_min": i_min, "i_peak": i_peak, "i_rms": i_rms,
        "dI": dI, "ripple_pct": (dI / max(i_avg, 1e-6)) * 100.0,
        "L_at_avg": L_at_avg, "L_at_peak": L_at_peak, "drop_pct": drop_pct,
        "p_cu_25": p_cu_25, "p_cu_hot": p_cu_hot, "r_hot": r_hot,
        "margin_20": margin_20, "margin_30": margin_30,
        "verdict": verdict, "v_level": v_level,
    }


# =============================================================================
# 3. PLOTTING HELPERS (Shared Between Live UI & Full-Size Exported PNGs)
# =============================================================================

def _style_axes(ax, t):
    ax.set_facecolor(t["surface"])
    for spine in ax.spines.values():
        spine.set_color(t["border"])
        spine.set_linewidth(0.9)
    ax.tick_params(colors=t["subtext"], labelsize=9)
    ax.xaxis.label.set_color(t["text"])
    ax.yaxis.label.set_color(t["text"])
    ax.title.set_color(t["text"])
    ax.grid(True, color=t["grid"], alpha=0.8, linewidth=0.7)


def _fmt_num(val, fmt, dash="--"):
    return dash if (val is None or np.isnan(val)) else fmt.format(val)


def draw_L_vs_I(ax, res, t, smps_band=None):
    ax.clear()
    _style_axes(ax, t)

    I = res["I_filt"]
    L_diff = res["L_diff"]
    L_sec = res["L_sec"]
    L0 = res["L0"]
    s10 = res["sat"]["10"][0]
    s20 = res["sat"]["20"][0]
    s30 = res["sat"]["30"][0]
    s50 = res["sat"]["50"][0]

    xmax = float(I[-1]) * 1.10
    ymax = max(L0, res["L_peak"]) * 1.24

    z1 = min(xmax, xmax if np.isnan(s10) else s10)
    z2 = min(xmax, xmax if np.isnan(s30) else s30)
    ax.axvspan(0, z1, color=t["zone_lin"][0], alpha=t["zone_lin"][1])
    if z2 > z1:
        ax.axvspan(z1, z2, color=t["zone_soft"][0], alpha=t["zone_soft"][1])
    if xmax > z2:
        ax.axvspan(z2, xmax, color=t["zone_hard"][0], alpha=t["zone_hard"][1])

    if z1 > 0.12 * xmax:
        ax.text(0.5 * z1, 0.03 * ymax, "Linear", color=t["zone_lin"][2],
                fontsize=8.5, ha="center", va="bottom", fontweight="bold")
    if (z2 - z1) > 0.10 * xmax:
        ax.text(0.5 * (z1 + z2), 0.03 * ymax, "Soft", color=t["zone_soft"][2],
                fontsize=8.5, ha="center", va="bottom", fontweight="bold")
    if (xmax - z2) > 0.14 * xmax:
        ax.text(0.5 * (z2 + xmax), 0.03 * ymax, "Hard Sat", color=t["zone_hard"][2],
                fontsize=8.5, ha="center", va="bottom", fontweight="bold")

    if smps_band is not None:
        i_min, i_avg, i_pk = smps_band
        ax.axvspan(i_min, min(i_pk, xmax), color=t["accent"], alpha=0.22, label="SMPS Ripple Band")
        ax.axvline(i_avg, color=t["accent"], ls="-.", lw=1.4, label=f"I_avg={i_avg:.2f}A")
        ax.axvline(min(i_pk, xmax), color=t["pink"], ls="--", lw=1.6, label=f"I_pk={i_pk:.2f}A")

    ax.plot(I, L_diff, color=t["accent"], lw=2.4, label="L_diff(I) = dΨ/dI")
    ax.plot(I, L_sec, color=t["gold"], lw=1.7, ls="--", label="L_sec(I) = Ψ/I")
    ax.axhline(L0, color=t["subtext"], ls=":", lw=1.0)

    markers = [
        (s20, 0.80 * L0, t["amber"], f"{s20:.2f} A (-20%)", (8, 5)),
        (s30, 0.70 * L0, t["red"],   f"{s30:.2f} A (-30%)", (8, -12)),
        (s50, 0.50 * L0, t["red"],   f"{s50:.2f} A (-50%)", (8, 5)),
    ]
    for xv, yv, col, lbl, offset in markers:
        ax.axhline(yv, color=col, ls=":", lw=0.9, alpha=0.7)
        if not np.isnan(xv):
            ax.plot(xv, yv, "o", color=col, ms=6.5, zorder=5)
            dx, dy = offset
            ha = "left"
            if xv > 0.65 * xmax:
                dx = -abs(dx)
                ha = "right"
            ax.annotate(
                lbl, (xv, yv), xytext=(dx, dy), textcoords="offset points",
                color=col, fontsize=8.5, fontweight="bold", ha=ha,
            )

    ax.set_xlim(0, xmax)
    ax.set_ylim(0, ymax)
    ax.set_xlabel("DC Bias Current I (A)", fontsize=10)
    ax.set_ylabel("Inductance (µH)", fontsize=10)
    # 2-row legend when SMPS overlay is shown needs extra title clearance
    title_pad = 42 if smps_band is not None else 26
    ax.set_title("Inductance vs. DC Bias (Differential & Secant)", fontsize=11, fontweight="bold", pad=title_pad)
    ax.legend(
        loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=3 if smps_band else 2,
        frameon=False, fontsize=8.5, labelcolor=t["text"],
    )


def draw_Psi_vs_I(ax, res, t):
    ax.clear()
    _style_axes(ax, t)

    I = res["I_filt"]
    psi = res["psi_uWb"]
    L0 = res["L0"]
    xmax = float(I[-1]) * 1.10
    ymax = max(float(np.max(psi)), L0 * float(I[-1])) * 1.12

    ax.plot(I, psi, color=t["accent"], lw=2.4, label="Measured Ψ(I)")
    ax.plot(I, L0 * I, color=t["subtext"], lw=1.4, ls="--", label=f"Ideal Linear ({L0:.1f} µH)")

    for key, col, off in [("20", t["amber"], (-10, 14)), ("30", t["red"], (10, -16)), ("50", t["red"], (10, -16))]:
        iv, pv, _ = res["sat"][key]
        if not np.isnan(iv):
            ax.plot(iv, pv, "o", color=col, ms=6.5, zorder=5)
            dx, dy = off
            ha = "right" if (dx < 0 or iv > 0.65 * xmax) else "left"
            if iv > 0.65 * xmax:
                dx = -10
            ax.annotate(
                f"-{key}%: {pv:.0f} µWb", (iv, pv), xytext=(dx, dy),
                textcoords="offset points", color=col, fontsize=8.5, fontweight="bold", ha=ha,
            )

    ax.set_xlim(0, xmax)
    ax.set_ylim(0, ymax)
    ax.set_xlabel("Current I (A)", fontsize=10)
    ax.set_ylabel("Flux Linkage Ψ (µV·s = µWb)", fontsize=10)
    ax.set_title("Flux Linkage Ψ(I) — Volt-Second Budget", fontsize=11, fontweight="bold", pad=26)
    ax.legend(
        loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2,
        frameon=False, fontsize=8.5, labelcolor=t["text"],
    )


def draw_Energy_vs_Loss(fig, ax, res, t):
    fig.clear()
    ax = fig.add_subplot(111)
    _style_axes(ax, t)

    I = res["I_filt"]
    E_mJ = res["E_uJ"] / 1000.0
    E_lin_mJ = res["E_lin_uJ"] / 1000.0
    xmax = float(I[-1]) * 1.08

    l1, = ax.plot(I, E_mJ, color=t["green"], lw=2.4, label="Stored Energy E(I) [mJ]")
    l2, = ax.plot(I, E_lin_mJ, color=t["green"], lw=1.3, ls=":", label="Ideal ½L₀I² [mJ]")
    for key, col in [("20", t["amber"]), ("30", t["red"])]:
        iv, _, ev = res["sat"][key]
        if not np.isnan(iv):
            ax.plot(iv, ev / 1000.0, "o", color=col, ms=6.0, zorder=5)

    ax.set_xlim(0, xmax)
    ax.set_ylim(0, max(float(np.max(E_mJ)) * 1.28, 0.05))
    ax.set_xlabel("Current I (A)", fontsize=10)
    ax.set_ylabel("Magnetic Energy (mJ)", color=t["green"], fontsize=10)
    ax.tick_params(axis="y", colors=t["green"])

    ax2 = ax.twinx()
    ax2.set_facecolor("none")
    for name, spine in ax2.spines.items():
        spine.set_color(t["red"] if name == "right" else t["border"])
    l3, = ax2.plot(I, res["P_cu_25"], color=t["red"], lw=1.9, label="P_cu 25°C [W]")
    l4, = ax2.plot(I, res["P_cu_100"], color=t["red"], lw=1.3, ls="--", label="P_cu 100°C [W]")
    ax2.set_ylim(0, max(float(np.max(res["P_cu_100"])) * 1.18, 0.1))
    ax2.set_ylabel("DC Copper Loss P_cu (W)", color=t["red"], fontsize=10)
    ax2.tick_params(axis="y", colors=t["red"])

    ax.set_title("Stored Magnetic Energy E(I) vs. DC Copper Loss", fontsize=11, fontweight="bold", pad=42)
    lines = [l1, l2, l3, l4]
    ax.legend(
        lines, [ln.get_label() for ln in lines],
        loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2,
        frameon=False, fontsize=8.2, labelcolor=t["text"],
    )
    return ax


def draw_Ramp_VL(fig, res, t):
    fig.clear()
    ax = fig.add_subplot(111)
    _style_axes(ax, t)

    for tk, ik in zip(res["t_list"], res["i_list"]):
        ax.plot(tk, ik, ".", color=t["raw_dot"], ms=2.2, alpha=0.45)

    l1, = ax.plot(res["t_v"], res["I_filt"], color=t["accent"], lw=2.2,
                  label=f"{res['n_shots']}× Avg + Filter I(t)")
    ax.axvline(0, color=t["subtext"], ls="--", lw=1.0)
    t_pk_mean = float(np.mean(res["t_peaks"]))
    i_pk_mean = float(np.mean(res["i_peaks"]))
    if res["hw_trip"]:
        l2 = ax.axvline(t_pk_mean, color=t["pink"], ls=":", lw=1.5, label=f"HW Trip ~{i_pk_mean:.1f} A")
    else:
        l2 = ax.axvline(res["pul_us"], color=t["red"], ls="--", lw=1.3, label="CMD OFF")

    ax.set_xlim(-res["pre_us"] * 0.5, t_pk_mean * 1.15)
    ax.set_ylim(0, max(res["i_peaks"]) * 1.10)
    ax.set_xlabel("Time (µs)", fontsize=10)
    ax.set_ylabel("Current I (A)", color=t["accent"], fontsize=10)
    ax.tick_params(axis="y", colors=t["accent"])

    ax2 = ax.twinx()
    ax2.set_facecolor("none")
    for name, spine in ax2.spines.items():
        spine.set_color(t["gold"] if name == "right" else t["border"])
    l3, = ax2.plot(res["t_v"], res["v_L"], color=t["gold"], lw=1.7, ls="--", label="Inductor V_L(t) [V]")
    ax2.set_ylim(0, res["vb_avg"] * 1.15)
    ax2.set_ylabel("Inductor Voltage V_L (V)", color=t["gold"], fontsize=10)
    ax2.tick_params(axis="y", colors=t["gold"])

    ax.set_title(f"Current Ramp I(t) & Live V_L(t) @ {1.0 / res['dt_us']:.2f} MSPS ({res['adc_clk']} MHz)",
                 fontsize=11, fontweight="bold", pad=26)
    lines = [l1, l2, l3]
    ax.legend(
        lines, [ln.get_label() for ln in lines],
        loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=3,
        frameon=False, fontsize=8.3, labelcolor=t["text"],
    )
    return ax


def draw_Residuals(ax, res, t):
    ax.clear()
    _style_axes(ax, t)

    cols = [t["accent"], t["amber"], t["gold"], t["purple"], t["green"], t["pink"], t["red"]]
    for k in range(res["n_shots"]):
        ax.plot(res["t_grid"], res["I_res"][:, k] * 1000.0,
                color=cols[k % len(cols)], lw=1.1, alpha=0.88, label=f"S{k + 1}")
    ax.axhline(0, color=t["subtext"], ls="--", lw=0.9)
    rmax = max(float(np.max(np.abs(res["I_res"]) * 1000.0)), 10.0)
    ax.set_ylim(-rmax * 1.18, rmax * 1.18)
    ax.set_xlabel("Time (µs)", fontsize=10)
    ax.set_ylabel("Residual I_k − I_avg (mA)", fontsize=10)
    title_pad = 42 if res["n_shots"] > 5 else 26
    ax.set_title(f"Shot Repeatability & White Noise ({res['noise_raw']:.1f} → {res['noise_avg']:.1f} mA)",
                 fontsize=11, fontweight="bold", pad=title_pad)
    ax.legend(
        loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=min(res["n_shots"], 5),
        frameon=False, fontsize=8.3, labelcolor=t["text"],
    )


def export_test_folder(res, part_name="Inductor", base_dir="captures", theme_key="dark"):
    """Creates a clean timestamped folder with raw CSV, 25-pt LUT, LTspice model, 5 PNGs & HTML report."""
    safe_name = re.sub(r"[^A-Za-z0-9_\-]+", "_", part_name.strip()) or "Inductor"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = Path(base_dir) / f"{ts}_{safe_name}_{res['L0']:.0f}uH"
    plots_dir = folder / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    # 1. Raw CSV
    (folder / "raw_capture.csv").write_text("\n".join(res["raw_lines"]) + "\n", encoding="utf-8")

    # 2. 25-pt LUT CSV
    lut = res["lut"]
    lut_lines = ["I_A,L_diff_uH,L_sec_uH,Psi_uWb,Energy_uJ,P_cu_25C_W,P_cu_100C_W"]
    for j in range(len(lut["I_A"])):
        lut_lines.append(
            f"{lut['I_A'][j]:.3f},{lut['L_diff_uH'][j]:.2f},{lut['L_sec_uH'][j]:.2f},"
            f"{lut['Psi_uWb'][j]:.2f},{lut['Energy_uJ'][j]:.2f},"
            f"{lut['P_cu_25C_W'][j]:.4f},{lut['P_cu_100C_W'][j]:.4f}"
        )
    (folder / "lut_25pt.csv").write_text("\n".join(lut_lines) + "\n", encoding="utf-8")

    # 3. LTspice Model file
    lt_txt = (
        f"* Power-L-Meter Nonlinear Inductor Model ({safe_name})\n"
        f"* L0 = {res['L0']:.2f} uH | DCR(25C) = {res['r_dut']*1000:.2f} mOhm\n"
        f"* Paste into LTspice inductor Value field:\n"
        f"{res['ltspice_expr']}\n"
        f"* Set Series Resistance (Rser) = {res['r_dut']:.4f}\n"
    )
    (folder / "ltspice_model.txt").write_text(lt_txt, encoding="utf-8")

    # 4. Five Full-Size Individual High-Res PNGs
    t = THEMES[theme_key]
    def _save_fig(fn, fig):
        FigureCanvasAgg(fig)
        fig.patch.set_facecolor(t["bg"])
        fig.tight_layout(pad=1.3)
        fig.savefig(plots_dir / fn, dpi=180, facecolor=t["bg"])

    f1 = Figure(figsize=(8.2, 5.2)); draw_L_vs_I(f1.add_subplot(111), res, t); _save_fig("01_L_vs_I.png", f1)
    f2 = Figure(figsize=(8.2, 5.2)); draw_Psi_vs_I(f2.add_subplot(111), res, t); _save_fig("02_Psi_vs_I.png", f2)
    f3 = Figure(figsize=(8.2, 5.2)); draw_Energy_vs_Loss(f3, None, res, t); _save_fig("03_Energy_vs_Loss.png", f3)
    f4 = Figure(figsize=(8.2, 5.2)); draw_Ramp_VL(f4, res, t); _save_fig("04_Ramp_VL.png", f4)
    f5 = Figure(figsize=(8.2, 5.2)); draw_Residuals(f5.add_subplot(111), res, t); _save_fig("05_Residuals.png", f5)

    # 5. Styled Self-Contained HTML Engineering Datasheet
    s10, p10, e10 = res["sat"]["10"]
    s20, p20, e20 = res["sat"]["20"]
    s30, p30, e30 = res["sat"]["30"]
    s50, p50, e50 = res["sat"]["50"]
    L0 = res["L0"]

    smps_rows_html = ""
    for f_khz in [25, 50, 100, 200]:
        f_hz = f_khz * 1e3
        xl = 2 * np.pi * f_hz * (L0 * 1e-6)
        di12 = 12.0 / (4 * f_hz * L0 * 1e-6)
        di24 = 24.0 / (4 * f_hz * L0 * 1e-6)
        pmax = (e30 * 1e-6) * f_hz if not np.isnan(e30) else np.nan
        smps_rows_html += (
            f"<tr><td>{f_khz} kHz</td><td>{xl:.2f} &Omega;</td>"
            f"<td>{di12:.2f} A</td><td>{di24:.2f} A</td>"
            f"<td>{_fmt_num(pmax, '{:.1f} W')}</td></tr>"
        )

    cal = res["cal"]
    cal_str = (
        f"Vref={cal['vref_mv']:.1f} mV &middot; VcapDiv={cal['vcap_div']:.4f} &middot; "
        f"Rchg={cal['r_chg']:.2f} &Omega; &middot; Rshunt={cal['r_shunt']:.4f} &Omega; &middot; "
        f"G+={cal['gain_sp']:.3f} &middot; G&minus;={cal['gain_sm']:.3f} &middot; "
        f"RloopExt={cal['r_loop_extra']*1000:.1f} m&Omega;"
    )

    report_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Inductor Report — {html.escape(part_name)} ({L0:.1f} uH)</title>
<style>
  :root {{
    --bg: #0f141b; --surface: #161d27; --card: #1b2431;
    --border: #2a3545; --text: #e8eef6; --sub: #95a5bc;
    --accent: #38bdf8; --amber: #f59e0b; --red: #f87171; --green: #34d399;
  }}
  @media print {{
    :root {{ --bg: #ffffff; --surface: #f8fafc; --card: #ffffff; --border: #cbd5e1; --text: #0f172a; --sub: #475569; --accent: #0072bd; }}
    body {{ margin: 0; }}
  }}
  body {{
    background: var(--bg); color: var(--text);
    font-family: "Segoe UI", system-ui, sans-serif;
    max-width: 1280px; margin: 24px auto; padding: 0 20px; line-height: 1.5;
  }}
  h1 {{ margin: 0 0 4px 0; font-size: 22px; }}
  h2 {{ font-size: 15px; color: var(--accent); border-bottom: 1px solid var(--border); padding-bottom: 6px; margin-top: 26px; }}
  .meta {{ color: var(--sub); font-size: 13px; margin-bottom: 18px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 20px; }}
  .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 14px 16px; }}
  .kpi .lbl {{ color: var(--sub); font-size: 11px; text-transform: uppercase; letter-spacing: 0.6px; }}
  .kpi .val {{ font-family: Consolas, monospace; font-size: 22px; font-weight: 700; margin: 4px 0; }}
  .kpi .sub {{ color: var(--sub); font-size: 12px; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 14px 16px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; font-family: Consolas, monospace; }}
  th, td {{ padding: 7px 10px; border-bottom: 1px solid var(--border); text-align: right; }}
  th:first-child, td:first-child {{ text-align: left; font-family: "Segoe UI", sans-serif; }}
  th {{ color: var(--sub); font-weight: 600; }}
  .plot-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  .plot-grid img {{ width: 100%; border-radius: 8px; border: 1px solid var(--border); }}
  pre {{
    background: var(--card); border: 1px solid var(--border); border-radius: 6px;
    padding: 12px; overflow-x: auto; font-family: Consolas, monospace; font-size: 12.5px; color: var(--green);
  }}
</style>
</head>
<body>
  <h1>Power-L-Meter Datasheet &mdash; {html.escape(part_name)}</h1>
  <div class="meta">
    Generated {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} &middot;
    {res['n_shots']}&times; Ensemble Avg @ {res['adc_clk']} MHz ({1.0/res['dt_us']:.2f} MSPS) &middot;
    Rail {res['v_rail']:.3f} V &middot; Noise {res['noise_raw']:.1f} &rarr; {res['noise_avg']:.1f} mA
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="lbl">Initial Inductance L₀</div>
      <div class="val" style="color:var(--accent)">{L0:.2f} &mu;H</div>
      <div class="sub">Peak {res['L_peak']:.2f} &mu;H @ {res['I_lpk']:.1f} A &middot; End {res['L_end']:.1f} &mu;H</div>
    </div>
    <div class="kpi">
      <div class="lbl">Saturation I_sat (-20% / -30%)</div>
      <div class="val" style="color:var(--amber)">{_fmt_num(s20, '{:.2f} A')} / {_fmt_num(s30, '{:.2f} A')}</div>
      <div class="sub">-10%: {_fmt_num(s10, '{:.2f} A')} &middot; -50%: {_fmt_num(s50, '{:.2f} A')}</div>
    </div>
    <div class="kpi">
      <div class="lbl">DC Resistance (25&deg;C)</div>
      <div class="val" style="color:var(--green)">{html.escape(res['dcr']['display'])}</div>
      <div class="sub">{html.escape(res['dcr']['detail'])}</div>
    </div>
    <div class="kpi">
      <div class="lbl">Core Behavior &amp; Limit</div>
      <div class="val" style="font-size:15px; margin-top:8px">{html.escape(res['core_class'])}</div>
      <div class="sub">Bottleneck: {html.escape(res['bottleneck'])}</div>
    </div>
  </div>

  <h2>Primary Magnetic Curves</h2>
  <div class="plot-grid">
    <img src="plots/01_L_vs_I.png" alt="L vs I">
    <img src="plots/02_Psi_vs_I.png" alt="Psi vs I">
    <img src="plots/03_Energy_vs_Loss.png" alt="Energy vs Copper Loss">
    <img src="plots/04_Ramp_VL.png" alt="Current Ramp and VL">
  </div>

  <div class="two-col" style="margin-top:20px">
    <div class="card">
      <h2 style="margin-top:0">Saturation, Volt-Second &amp; Energy Table</h2>
      <table>
        <tr><th>Threshold</th><th>L (&mu;H)</th><th>I_sat (A)</th><th>&Psi; (&mu;Wb)</th><th>Energy (&mu;J)</th></tr>
        <tr><td>-10% L₀</td><td>{0.90*L0:.2f}</td><td>{_fmt_num(s10,'{:.2f}')}</td><td>{_fmt_num(p10,'{:.1f}')}</td><td>{_fmt_num(e10,'{:.1f}')}</td></tr>
        <tr><td>-20% L₀</td><td>{0.80*L0:.2f}</td><td>{_fmt_num(s20,'{:.2f}')}</td><td>{_fmt_num(p20,'{:.1f}')}</td><td>{_fmt_num(e20,'{:.1f}')}</td></tr>
        <tr><td>-30% L₀</td><td>{0.70*L0:.2f}</td><td>{_fmt_num(s30,'{:.2f}')}</td><td>{_fmt_num(p30,'{:.1f}')}</td><td>{_fmt_num(e30,'{:.1f}')}</td></tr>
        <tr><td>-50% L₀</td><td>{0.50*L0:.2f}</td><td>{_fmt_num(s50,'{:.2f}')}</td><td>{_fmt_num(p50,'{:.1f}')}</td><td>{_fmt_num(e50,'{:.1f}')}</td></tr>
        <tr><td>Peak Tested</td><td>{res['L_end']:.2f}</td><td>{res['I_filt'][-1]:.2f}</td><td>{res['psi_uWb'][-1]:.1f}</td><td>{res['E_uJ'][-1]:.1f}</td></tr>
      </table>
    </div>
    <div class="card">
      <h2 style="margin-top:0">SMPS Design Cheat Sheet (D = 0.5 @ L₀)</h2>
      <table>
        <tr><th>f_sw</th><th>X_L</th><th>Buck &Delta;I (12V)</th><th>Buck &Delta;I (24V)</th><th>Max E&middot;f (-30%)</th></tr>
        {smps_rows_html}
      </table>
      <div class="meta" style="margin-top:12px; margin-bottom:0">
        Thermal Copper Limits (25&deg;C DCR):
        0.5 W = {_fmt_num(res['i_rms_05w'], '{:.1f} A')} &middot;
        1.0 W = {_fmt_num(res['i_rms_10w'], '{:.1f} A')} &middot;
        2.0 W = {_fmt_num(res['i_rms_20w'], '{:.1f} A')} &middot;
        &tau;(L/R) = {_fmt_num(res['tau_ms'], '{:.1f} ms')}
      </div>
    </div>
  </div>

  <h2>LTspice Nonlinear Inductor Model (Copy-Paste into Inductor Value)</h2>
  <pre>{html.escape(res['ltspice_expr'])}
* Rser = {res['r_dut']:.4f} ohm  (25-point LUT saved in lut_25pt.csv)</pre>

  <h2>Capture Diagnostics &amp; Calibration Snapshot</h2>
  <div class="two-col">
    <img src="plots/05_Residuals.png" alt="Residuals" style="width:100%; border-radius:8px; border:1px solid var(--border);">
    <div class="card">
      <p><b>Peak Shot Current:</b> {np.mean(res['i_peaks']):.2f} &plusmn; {np.std(res['i_peaks']):.2f} A at {np.mean(res['t_peaks']):.1f} &mu;s ({'LM393 Hardware Trip' if res['hw_trip'] else 'Commanded Turn-Off'})</p>
      <p><b>Pulse Bank Droop:</b> {res['vb_avg']:.3f} V &rarr; {res['va_avg']:.3f} V ({res['vb_avg']-res['va_avg']:.3f} V)</p>
      <p><b>White Noise Floor:</b> {res['noise_raw']:.1f} mA single-shot &rarr; {res['noise_avg']:.1f} mA ({res['n_shots']}&times; averaged)</p>
      <p><b>Calibration Constants:</b><br><span style="font-family:Consolas,monospace; font-size:12px; color:var(--sub)">{cal_str}</span></p>
    </div>
  </div>
</body>
</html>
"""
    (folder / "report.html").write_text(report_html, encoding="utf-8")
    return folder


# =============================================================================
# 4. NON-BLOCKING BACKGROUND SERIAL WORKER
# =============================================================================

class SerialWorker(QThread):
    connected_changed = Signal(bool, str)
    line_received = Signal(str)
    live_telemetry = Signal(dict)
    cal_received = Signal(dict)
    test_progress = Signal(int, str)
    test_completed = Signal(list)
    error_occurred = Signal(str)

    def __init__(self, port, baud=115200):
        super().__init__()
        self.port = port
        self.baud = baud
        self._cmd_q = queue.Queue()
        self._stop_flag = False
        self._ser = None

    def send_command(self, cmd: str):
        self._cmd_q.put(cmd.strip())

    def disconnect_port(self):
        self._stop_flag = True

    def run(self):
        try:
            self._ser = serial.Serial(self.port, self.baud, timeout=0.15)
            self._ser.reset_input_buffer()
            self.connected_changed.emit(True, self.port)
        except Exception as e:
            self.error_occurred.emit(f"Failed to open {self.port}: {e}")
            self.connected_changed.emit(False, "")
            return

        capturing = False
        cap_lines = []
        shots_seen = 0

        try:
            while not self._stop_flag:
                while not self._cmd_q.empty():
                    cmd = self._cmd_q.get_nowait()
                    if cmd.upper().startswith("TEST"):
                        capturing = True
                        cap_lines = []
                        shots_seen = 0
                        self.test_progress.emit(5, "Starting sequence (rail + probe + DCR)...")
                    self._ser.write((cmd + "\r\n").encode("ascii", errors="ignore"))
                    self.line_received.emit(f"> {cmd}")

                raw = self._ser.readline()
                if not raw:
                    continue
                line = raw.decode("ascii", errors="replace").strip()
                if not line:
                    continue

                # Auto-enter capture mode if physical KEY button on Black Pill is pressed
                if not capturing and line == "=== START ===":
                    capturing = True
                    cap_lines = [line]
                    shots_seen = 0
                    self.test_progress.emit(10, "Physical KEY triggered — capturing...")
                    continue

                if capturing:
                    cap_lines.append(line)
                    if line == "=== START ===":
                        self.test_progress.emit(10, "Charging rail & auto-ranging probe...")
                    elif line.startswith("RAIL,"):
                        self.test_progress.emit(22, "Rail measured; running DCR & warm-up pulses...")
                    elif line.startswith("DCR,"):
                        self.test_progress.emit(38, "DCR captured; running saturation shots...")
                    elif line.startswith("PULSE_HDR,"):
                        shots_seen += 1
                        pct = min(40 + shots_seen * 11, 95)
                        self.test_progress.emit(pct, f"Streaming Shot {shots_seen}...")
                    elif line == "=== DONE ===":
                        capturing = False
                        self.test_progress.emit(100, "Capture complete — analyzing...")
                        self.test_completed.emit(cap_lines)
                    elif line.startswith("ERR,"):
                        capturing = False
                        self.line_received.emit(line)
                        self.error_occurred.emit(f"MCU returned: {line}")
                    continue

                self.line_received.emit(line)
                if line.startswith("CAL,"):
                    try:
                        vals = [float(x) for x in line.split(",")[1:]]
                        keys = [
                            "vref_mv", "vcap_div", "r_chg", "r_shunt",
                            "gain_sp", "off_sp", "gain_sm", "off_sm",
                            "zero_diff", "c_bank_uf", "r_loop_extra",
                        ]
                        self.cal_received.emit(dict(zip(keys, vals)))
                    except Exception:
                        pass
                elif line.startswith("LIVE,"):
                    tel = {}
                    for tok in line.split(",")[1:]:
                        if "=" in tok:
                            k, v = tok.split("=", 1)
                            tel[k.strip()] = v.strip()
                    self.live_telemetry.emit(tel)
        except Exception as e:
            self.error_occurred.emit(f"Serial error: {e}")
        finally:
            try:
                if self._ser and self._ser.is_open:
                    self._ser.close()
            except Exception:
                pass
            self.connected_changed.emit(False, "")


# =============================================================================
# 5. MAIN DESKTOP APPLICATION WINDOW
# =============================================================================

class PowerLAnalyzerApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Power-L-Meter Pro — Inductor Saturation & DCR Analyzer")
        self.resize(1380, 840)

        self.theme_key = "dark"
        self.worker = None
        self.current_res = None
        self.current_raw_lines = None
        self.last_folder = None
        self.secondary_mode = "psi"
        self.hold_countdown = 0

        self.hold_timer = QTimer(self)
        self.hold_timer.setInterval(200)
        self.hold_timer.timeout.connect(self._tick_hold_timer)

        self._build_ui()
        self._apply_theme()
        self._refresh_ports()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main_lay = QVBoxLayout(root)
        main_lay.setContentsMargins(10, 10, 10, 10)
        main_lay.setSpacing(8)

        # --- Top Instrument Bar ---
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        tb = QHBoxLayout(top_bar)
        tb.setContentsMargins(10, 7, 10, 7)
        tb.setSpacing(8)

        tb.addWidget(QLabel("Port:"))
        self.cmb_port = QComboBox()
        self.cmb_port.setMinimumWidth(110)
        tb.addWidget(self.cmb_port)

        self.btn_refresh = QPushButton("↻")
        self.btn_refresh.setFixedWidth(32)
        self.btn_refresh.setToolTip("Refresh COM ports")
        self.btn_refresh.clicked.connect(self._refresh_ports)
        tb.addWidget(self.btn_refresh)

        self.btn_connect = QPushButton("Connect")
        self.btn_connect.clicked.connect(self._toggle_connect)
        tb.addWidget(self.btn_connect)

        tb.addSpacing(8)
        tb.addWidget(QLabel("ADC:"))
        self.cmb_adc = QComboBox()
        self.cmb_adc.addItems(["42 MHz (2.80 MSPS)", "21 MHz (1.40 MSPS)"])
        self.cmb_adc.currentIndexChanged.connect(self._on_adc_changed)
        tb.addWidget(self.cmb_adc)

        tb.addSpacing(8)
        tb.addWidget(QLabel("Part Label:"))
        self.txt_part = QLineEdit("SMPS_Choke")
        self.txt_part.setMaximumWidth(160)
        tb.addWidget(self.txt_part)

        tb.addStretch(1)

        self.btn_run = QPushButton("▶  Run Test")
        self.btn_run.setObjectName("PrimaryBtn")
        self.btn_run.setEnabled(False)
        self.btn_run.clicked.connect(self._run_test)
        tb.addWidget(self.btn_run)

        self.btn_load = QPushButton("Load CSV")
        self.btn_load.clicked.connect(self._load_csv_dialog)
        tb.addWidget(self.btn_load)

        self.btn_folder = QPushButton("Open Folder")
        self.btn_folder.setEnabled(False)
        self.btn_folder.clicked.connect(self._open_last_folder)
        tb.addWidget(self.btn_folder)

        self.btn_stop = QPushButton("STOP")
        self.btn_stop.setObjectName("DangerBtn")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._send_stop)
        tb.addWidget(self.btn_stop)

        self.btn_theme = QPushButton("☀ Light")
        self.btn_theme.clicked.connect(self._toggle_theme)
        tb.addWidget(self.btn_theme)

        main_lay.addWidget(top_bar)

        # --- Progress / Status Strip ---
        prog_row = QHBoxLayout()
        self.lbl_status = QLabel("Disconnected — connect board or click Load CSV to analyze a saved capture.")
        self.prog_bar = QProgressBar()
        self.prog_bar.setMaximumWidth(260)
        self.prog_bar.setValue(0)
        prog_row.addWidget(self.lbl_status, 1)
        prog_row.addWidget(self.prog_bar)
        main_lay.addLayout(prog_row)

        # --- Main 4-Tab Workspace ---
        self.tabs = QTabWidget()
        main_lay.addWidget(self.tabs, 1)

        self.tabs.addTab(self._build_tab_analyzer(), "1. Analyzer")
        self.tabs.addTab(self._build_tab_diagnostics(), "2. Diagnostics & Console")
        self.tabs.addTab(self._build_tab_calibration(), "3. Calibration Wizard")
        self.tabs.addTab(self._build_tab_smps(), "4. SMPS Calculator")

    def _make_kpi_card(self, title_str):
        card = QFrame()
        card.setObjectName("KpiCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(2)
        t = QLabel(title_str); t.setObjectName("KpiTitle")
        v = QLabel("--");      v.setObjectName("KpiValue")
        s = QLabel("Waiting for data"); s.setObjectName("KpiSub")
        lay.addWidget(t); lay.addWidget(v); lay.addWidget(s)
        return card, v, s

    def _build_tab_analyzer(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        c1, self.kpi_l0_val, self.kpi_l0_sub = self._make_kpi_card("INITIAL INDUCTANCE L₀")
        c2, self.kpi_sat_val, self.kpi_sat_sub = self._make_kpi_card("SATURATION I_sat (-20% / -30%)")
        c3, self.kpi_dcr_val, self.kpi_dcr_sub = self._make_kpi_card("DC RESISTANCE (25°C)")
        c4, self.kpi_core_val, self.kpi_core_sub = self._make_kpi_card("CORE CLASS & BOTTLENECK")
        for c in (c1, c2, c3, c4):
            kpi_row.addWidget(c, 1)
        lay.addLayout(kpi_row)

        plot_row = QHBoxLayout()
        plot_row.setSpacing(10)

        left_box = QFrame(); left_box.setObjectName("ControlBar")
        ll = QVBoxLayout(left_box); ll.setContentsMargins(6, 6, 6, 6); ll.setSpacing(4)
        self.fig_L = Figure(figsize=(6.5, 4.8))
        self.ax_L = self.fig_L.add_subplot(111)
        self.canvas_L = FigureCanvas(self.fig_L)
        self.tb_L = NavigationToolbar(self.canvas_L, self)
        ll.addWidget(self.tb_L)
        ll.addWidget(self.canvas_L, 1)
        plot_row.addWidget(left_box, 1)

        right_box = QFrame(); right_box.setObjectName("ControlBar")
        rl = QVBoxLayout(right_box); rl.setContentsMargins(6, 6, 6, 6); rl.setSpacing(4)
        sw_row = QHBoxLayout()
        self.btn_show_psi = QPushButton("Flux Linkage Ψ(I)")
        self.btn_show_psi.setObjectName("ToggleBtn")
        self.btn_show_psi.setCheckable(True)
        self.btn_show_psi.setChecked(True)
        self.btn_show_psi.clicked.connect(lambda: self._set_secondary_plot("psi"))

        self.btn_show_eng = QPushButton("Energy E(I) vs. Copper Loss")
        self.btn_show_eng.setObjectName("ToggleBtn")
        self.btn_show_eng.setCheckable(True)
        self.btn_show_eng.clicked.connect(lambda: self._set_secondary_plot("energy"))

        sw_row.addWidget(self.btn_show_psi)
        sw_row.addWidget(self.btn_show_eng)
        sw_row.addStretch(1)

        self.fig_sec = Figure(figsize=(6.5, 4.8))
        self.ax_sec = self.fig_sec.add_subplot(111)
        self.canvas_sec = FigureCanvas(self.fig_sec)
        self.tb_sec = NavigationToolbar(self.canvas_sec, self)
        sw_row.addWidget(self.tb_sec)
        rl.addLayout(sw_row)
        rl.addWidget(self.canvas_sec, 1)
        plot_row.addWidget(right_box, 1)

        lay.addLayout(plot_row, 1)

        ctrl = QFrame(); ctrl.setObjectName("ControlBar")
        cl = QHBoxLayout(ctrl); cl.setContentsMargins(10, 6, 10, 6); cl.setSpacing(12)

        cl.addWidget(QLabel("Pre-tests (Warm-up):"))
        self.spn_warmup = QSpinBox(); self.spn_warmup.setRange(0, 5); self.spn_warmup.setValue(2)
        cl.addWidget(self.spn_warmup)

        cl.addWidget(QLabel("Averaged Shots:"))
        self.spn_shots = QSpinBox(); self.spn_shots.setRange(1, 10); self.spn_shots.setValue(5)
        cl.addWidget(self.spn_shots)

        cl.addWidget(QLabel("SGolay Smoothing:"))
        self.sld_smooth = QSlider(Qt.Horizontal)
        self.sld_smooth.setRange(3, 15); self.sld_smooth.setValue(6); self.sld_smooth.setMaximumWidth(130)
        self.sld_smooth.valueChanged.connect(self._on_smooth_changed)
        self.lbl_smooth = QLabel("6%")
        cl.addWidget(self.sld_smooth); cl.addWidget(self.lbl_smooth)

        cl.addStretch(1)

        self.btn_copy_lt = QPushButton("Copy LTspice Model")
        self.btn_copy_lt.setEnabled(False)
        self.btn_copy_lt.clicked.connect(self._copy_ltspice)
        cl.addWidget(self.btn_copy_lt)

        self.btn_export = QPushButton("Export Report Folder")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self._manual_export)
        cl.addWidget(self.btn_export)

        self.btn_html = QPushButton("Open HTML Report")
        self.btn_html.setObjectName("PrimaryBtn")
        self.btn_html.setEnabled(False)
        self.btn_html.clicked.connect(self._open_html_report)
        cl.addWidget(self.btn_html)

        lay.addWidget(ctrl)
        return tab

    def _build_tab_diagnostics(self):
        tab = QWidget()
        lay = QVBoxLayout(tab)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)

        splitter = QSplitter(Qt.Vertical)

        top_w = QWidget()
        tl = QHBoxLayout(top_w); tl.setContentsMargins(0, 0, 0, 0); tl.setSpacing(10)

        b1 = QFrame(); b1.setObjectName("ControlBar")
        l1 = QVBoxLayout(b1); l1.setContentsMargins(6, 6, 6, 6)
        self.fig_ramp = Figure(figsize=(6.2, 4.0))
        self.canvas_ramp = FigureCanvas(self.fig_ramp)
        l1.addWidget(NavigationToolbar(self.canvas_ramp, self))
        l1.addWidget(self.canvas_ramp, 1)
        tl.addWidget(b1, 1)

        b2 = QFrame(); b2.setObjectName("ControlBar")
        l2 = QVBoxLayout(b2); l2.setContentsMargins(6, 6, 6, 6)
        self.fig_res = Figure(figsize=(6.2, 4.0))
        self.ax_res = self.fig_res.add_subplot(111)
        self.canvas_res = FigureCanvas(self.fig_res)
        l2.addWidget(NavigationToolbar(self.canvas_res, self))
        l2.addWidget(self.canvas_res, 1)
        tl.addWidget(b2, 1)

        splitter.addWidget(top_w)

        con_frame = QFrame(); con_frame.setObjectName("ControlBar")
        cl = QVBoxLayout(con_frame); cl.setContentsMargins(8, 6, 8, 6); cl.setSpacing(6)
        self.txt_console = QTextEdit()
        self.txt_console.setReadOnly(True)
        cl.addWidget(self.txt_console, 1)

        cmd_row = QHBoxLayout()
        self.txt_cmd = QLineEdit()
        self.txt_cmd.setPlaceholderText("Send raw command to STM32 (e.g., INFO, HELP, CAL_ZERO, ADC_CLK 42)...")
        self.txt_cmd.returnPressed.connect(self._send_raw_cmd)
        btn_send = QPushButton("Send")
        btn_send.clicked.connect(self._send_raw_cmd)
        btn_info = QPushButton("INFO")
        btn_info.clicked.connect(lambda: self._send_cmd("INFO"))
        btn_clr = QPushButton("Clear")
        btn_clr.clicked.connect(self.txt_console.clear)
        cmd_row.addWidget(self.txt_cmd, 1)
        cmd_row.addWidget(btn_send)
        cmd_row.addWidget(btn_info)
        cmd_row.addWidget(btn_clr)
        cl.addLayout(cmd_row)

        splitter.addWidget(con_frame)
        splitter.setSizes([520, 210])
        lay.addWidget(splitter, 1)
        return tab

    def _build_tab_calibration(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        live_box = QGroupBox("Live Board Telemetry & Thermal Safety Guard")
        ll = QVBoxLayout(live_box)
        self.lbl_live_tel = QLabel("Live: (Connect and click INFO or HOLD_RAIL / HOLD_DCR)")
        self.lbl_live_tel.setStyleSheet("font-family: Consolas, monospace; font-size: 10pt;")
        self.lbl_cal_summary = QLabel("Flash CAL: --")
        self.lbl_cal_summary.setStyleSheet("font-family: Consolas, monospace; font-size: 9pt;")
        self.prog_hold = QProgressBar()
        self.prog_hold.setFormat("HOLD Timer: Idle")
        self.prog_hold.setValue(0)

        btn_row = QHBoxLayout()
        for label, cmd, style in [
            ("Refresh INFO", "INFO", ""),
            ("HOLD_RAIL (30s)", "HOLD_RAIL", ""),
            ("HOLD_DCR (10s max)", "HOLD_DCR", ""),
            ("STOP All Outputs", "STOP", "DangerBtn"),
            ("SAVE TO FLASH", "SAVE", "PrimaryBtn"),
            ("Load Defaults", "DEFAULTS", ""),
        ]:
            b = QPushButton(label)
            if style:
                b.setObjectName(style)
            b.clicked.connect(lambda _=False, c=cmd: self._cal_action(c))
            btn_row.addWidget(b)
        btn_row.addStretch(1)

        ll.addWidget(self.lbl_live_tel)
        ll.addWidget(self.lbl_cal_summary)
        ll.addWidget(self.prog_hold)
        ll.addLayout(btn_row)
        lay.addWidget(live_box)

        grid = QGridLayout()
        grid.setSpacing(10)

        g1 = QGroupBox("Step 1 — Charging Bank R_chg (Power OFF)")
        l1 = QVBoxLayout(g1)
        l1.addWidget(QLabel("Unplug 12V & USB. Measure 6×330 Ω bank with ohmmeter (subtract probe short)."))
        r1 = QHBoxLayout()
        self.in_rchg = QDoubleSpinBox(); self.in_rchg.setRange(20, 200); self.in_rchg.setDecimals(2); self.in_rchg.setValue(54.4); self.in_rchg.setSuffix(" Ω")
        b1 = QPushButton("Set CAL_RCHG"); b1.clicked.connect(lambda: self._send_cmd(f"CAL_RCHG {self.in_rchg.value():.3f}"))
        r1.addWidget(self.in_rchg); r1.addWidget(b1); l1.addLayout(r1)
        grid.addWidget(g1, 0, 0)

        g2 = QGroupBox("Step 2 — MCU 3.3V Reference (Power ON)")
        l2 = QVBoxLayout(g2)
        l2.addWidget(QLabel("Measure Black Pill 3V3 pin to GND with DMM and enter in millivolts."))
        r2 = QHBoxLayout()
        self.in_vref = QDoubleSpinBox(); self.in_vref.setRange(2900, 3550); self.in_vref.setDecimals(1); self.in_vref.setValue(3309.0); self.in_vref.setSuffix(" mV")
        b2 = QPushButton("Set CAL_VREF"); b2.clicked.connect(lambda: self._send_cmd(f"CAL_VREF {self.in_vref.value():.1f}"))
        r2.addWidget(self.in_vref); r2.addWidget(b2); l2.addLayout(r2)
        grid.addWidget(g2, 0, 1)

        g3 = QGroupBox("Step 3 — Capacitor Bank Divider (V_cap)")
        l3 = QVBoxLayout(g3)
        l3.addWidget(QLabel("Click HOLD_RAIL, measure real V_cap (C4+ to GND) with DMM, send CAL_VCAP, then STOP."))
        r3 = QHBoxLayout()
        self.in_vcap = QDoubleSpinBox(); self.in_vcap.setRange(3.0, 20.0); self.in_vcap.setDecimals(3); self.in_vcap.setValue(11.89); self.in_vcap.setSuffix(" V")
        b3 = QPushButton("Set CAL_VCAP"); b3.clicked.connect(lambda: self._send_cmd(f"CAL_VCAP {self.in_vcap.value():.3f}"))
        r3.addWidget(self.in_vcap); r3.addWidget(b3); l3.addLayout(r3)
        grid.addWidget(g3, 1, 0)

        g4 = QGroupBox("Step 4 — Current Shunt R_shunt (1-Meter Method)")
        l4 = QVBoxLayout(g4)
        l4.addWidget(QLabel("Short DUT+/DUT−. Run HOLD_DCR briefly: read V across 9×1Ω shunt (mV) and V across 6×330Ω bank (V)."))
        r4 = QHBoxLayout()
        self.in_vsh = QDoubleSpinBox(); self.in_vsh.setRange(1.0, 200.0); self.in_vsh.setDecimals(2); self.in_vsh.setValue(23.2); self.in_vsh.setPrefix("Vsh: "); self.in_vsh.setSuffix(" mV")
        self.in_vres = QDoubleSpinBox(); self.in_vres.setRange(2.0, 20.0); self.in_vres.setDecimals(2); self.in_vres.setValue(11.10); self.in_vres.setPrefix("V330: "); self.in_vres.setSuffix(" V")
        b4 = QPushButton("Set CAL_SHUNT"); b4.clicked.connect(lambda: self._send_cmd(f"CAL_SHUNT {self.in_vsh.value():.2f} {self.in_vres.value():.2f}"))
        r4.addWidget(self.in_vsh); r4.addWidget(self.in_vres); r4.addWidget(b4); l4.addLayout(r4)
        grid.addWidget(g4, 1, 1)

        g5 = QGroupBox("Step 5 — LM358 Sense+ / Sense− 2-Point Calibration (Cold Pulse)")
        l5 = QVBoxLayout(g5)
        l5.addWidget(QLabel("Point 1: Short DUT+/DUT−, clip BOTH Sense clips on DUT− jaw, read mV via HOLD_DCR, STOP, then click CAL_S1.\n"
                            "Point 2: Put ~0.5 Ω across DUT, clip BOTH Sense clips on TOP leg, read mV, STOP, then click CAL_S2."))
        r5 = QHBoxLayout()
        self.in_s1 = QDoubleSpinBox(); self.in_s1.setRange(1.0, 150.0); self.in_s1.setDecimals(2); self.in_s1.setValue(26.9); self.in_s1.setPrefix("V1: "); self.in_s1.setSuffix(" mV")
        b5a = QPushButton("Run CAL_S1"); b5a.clicked.connect(lambda: self._send_cmd(f"CAL_S1 {self.in_s1.value():.2f}"))
        self.in_s2 = QDoubleSpinBox(); self.in_s2.setRange(25.0, 160.0); self.in_s2.setDecimals(2); self.in_s2.setValue(134.0); self.in_s2.setPrefix("V2: "); self.in_s2.setSuffix(" mV")
        b5b = QPushButton("Run CAL_S2"); b5b.clicked.connect(lambda: self._send_cmd(f"CAL_S2 {self.in_s2.value():.2f}"))
        r5.addWidget(self.in_s1); r5.addWidget(b5a); r5.addWidget(self.in_s2); r5.addWidget(b5b)
        l5.addLayout(r5)
        grid.addWidget(g5, 2, 0, 1, 2)

        g6 = QGroupBox("Step 6 — Milliohm Fine-Zero & Pulsed Loop ESR (Optional)")
        l6 = QVBoxLayout(g6)
        l6.addWidget(QLabel("CAL_ZERO: Clip Sense+ & Sense− together on shorted DUT− to null residual offset.\n"
                            "CAL_LOOP: Connect a known ~1 Ω power resistor across DUT+/DUT− to measure MOSFET + Cap ESR + clips."))
        r6 = QHBoxLayout()
        b6a = QPushButton("Run CAL_ZERO"); b6a.clicked.connect(lambda: self._send_cmd("CAL_ZERO"))
        self.in_rloop = QDoubleSpinBox(); self.in_rloop.setRange(0.4, 5.0); self.in_rloop.setDecimals(3); self.in_rloop.setValue(1.000); self.in_rloop.setPrefix("Known R: "); self.in_rloop.setSuffix(" Ω")
        b6b = QPushButton("Run CAL_LOOP"); b6b.clicked.connect(lambda: self._send_cmd(f"CAL_LOOP {self.in_rloop.value():.3f}"))
        r6.addWidget(b6a); r6.addSpacing(20); r6.addWidget(self.in_rloop); r6.addWidget(b6b); r6.addStretch(1)
        l6.addLayout(r6)
        grid.addWidget(g6, 3, 0, 1, 2)

        lay.addLayout(grid)
        lay.addStretch(1)
        return scroll

    def _build_tab_smps(self):
        tab = QWidget()
        lay = QHBoxLayout(tab)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(12)

        left = QFrame(); left.setObjectName("ControlBar")
        left.setMaximumWidth(420)
        ll = QVBoxLayout(left); ll.setContentsMargins(12, 12, 12, 12); ll.setSpacing(8)

        hdr = QLabel("Nonlinear SMPS Operating-Point Calculator")
        hdr.setStyleSheet("font-size: 11.5pt; font-weight: 700;")
        ll.addWidget(hdr)
        sub = QLabel("Evaluates real ripple & saturation margin directly on the loaded inductor's measured L_diff(I) and DCR.")
        sub.setWordWrap(True); sub.setObjectName("KpiSub")
        ll.addWidget(sub)

        form = QGridLayout(); form.setSpacing(8)
        self.cmb_topo = QComboBox(); self.cmb_topo.addItems(["Buck", "Boost", "Buck-Boost"])
        self.in_vin = QDoubleSpinBox(); self.in_vin.setRange(1.0, 200.0); self.in_vin.setValue(24.0); self.in_vin.setSuffix(" V")
        self.in_vout = QDoubleSpinBox(); self.in_vout.setRange(1.0, 200.0); self.in_vout.setValue(12.0); self.in_vout.setSuffix(" V")
        self.in_iout = QDoubleSpinBox(); self.in_iout.setRange(0.05, 50.0); self.in_iout.setValue(3.0); self.in_iout.setSuffix(" A")
        self.in_fsw = QDoubleSpinBox(); self.in_fsw.setRange(5.0, 1000.0); self.in_fsw.setValue(50.0); self.in_fsw.setSuffix(" kHz")
        self.in_temp = QDoubleSpinBox(); self.in_temp.setRange(20.0, 150.0); self.in_temp.setValue(75.0); self.in_temp.setSuffix(" °C")

        rows = [
            ("Topology:", self.cmb_topo),
            ("Input Voltage (V_in):", self.in_vin),
            ("Output Voltage (V_out):", self.in_vout),
            ("Output Current (I_out):", self.in_iout),
            ("Switching Freq (f_sw):", self.in_fsw),
            ("Operating Temp:", self.in_temp),
        ]
        for idx, (lbl, w) in enumerate(rows):
            form.addWidget(QLabel(lbl), idx, 0)
            form.addWidget(w, idx, 1)
            if isinstance(w, QComboBox):
                w.currentIndexChanged.connect(self._update_smps)
            else:
                w.valueChanged.connect(self._update_smps)
        ll.addLayout(form)

        self.lbl_smps_verdict = QLabel("Load or test an inductor to evaluate.")
        self.lbl_smps_verdict.setAlignment(Qt.AlignCenter)
        self.lbl_smps_verdict.setStyleSheet("padding: 8px; border-radius: 5px; font-weight: 700;")
        ll.addWidget(self.lbl_smps_verdict)

        self.txt_smps_out = QTextEdit()
        self.txt_smps_out.setReadOnly(True)
        ll.addWidget(self.txt_smps_out, 1)
        lay.addWidget(left)

        right = QFrame(); right.setObjectName("ControlBar")
        rl = QVBoxLayout(right); rl.setContentsMargins(8, 8, 8, 8)
        self.fig_smps = Figure(figsize=(7.5, 5.5))
        self.ax_smps = self.fig_smps.add_subplot(111)
        self.canvas_smps = FigureCanvas(self.fig_smps)
        rl.addWidget(NavigationToolbar(self.canvas_smps, self))
        rl.addWidget(self.canvas_smps, 1)
        lay.addWidget(right, 1)

        return tab

    def _apply_theme(self):
        t = THEMES[self.theme_key]
        self.setStyleSheet(build_qss(t))
        self.btn_theme.setText("☀ Light" if self.theme_key == "dark" else "🌙 Dark")
        for fig in (self.fig_L, self.fig_sec, self.fig_ramp, self.fig_res, self.fig_smps):
            fig.patch.set_facecolor(t["bg"])
        if self.current_res is not None:
            self._redraw_all_plots()
        else:
            for ax, canvas in [
                (self.ax_L, self.canvas_L), (self.ax_sec, self.canvas_sec),
                (self.ax_res, self.canvas_res), (self.ax_smps, self.canvas_smps),
            ]:
                ax.clear(); _style_axes(ax, t)
                ax.text(0.5, 0.5, "Run TEST or Load CSV", transform=ax.transAxes,
                        ha="center", va="center", color=t["subtext"], fontsize=11)
                canvas.draw_idle()

    def _toggle_theme(self):
        self.theme_key = "light" if self.theme_key == "dark" else "dark"
        self._apply_theme()

    def _set_secondary_plot(self, mode):
        self.secondary_mode = mode
        self.btn_show_psi.setChecked(mode == "psi")
        self.btn_show_eng.setChecked(mode == "energy")
        if self.current_res is not None:
            self._draw_secondary_plot()

    def _draw_secondary_plot(self):
        t = THEMES[self.theme_key]
        self.fig_sec.patch.set_facecolor(t["bg"])
        if self.secondary_mode == "psi":
            self.fig_sec.clear()
            self.ax_sec = self.fig_sec.add_subplot(111)
            draw_Psi_vs_I(self.ax_sec, self.current_res, t)
        else:
            self.ax_sec = draw_Energy_vs_Loss(self.fig_sec, self.ax_sec, self.current_res, t)
        self.fig_sec.tight_layout(pad=1.2)
        self.canvas_sec.draw_idle()

    def _redraw_all_plots(self):
        if self.current_res is None:
            return
        res = self.current_res
        t = THEMES[self.theme_key]

        self.kpi_l0_val.setText(f"{res['L0']:.2f} µH")
        self.kpi_l0_val.setStyleSheet(f"color: {t['accent']};")
        self.kpi_l0_sub.setText(f"Peak {res['L_peak']:.1f} µH @ {res['I_lpk']:.1f} A · End {res['L_end']:.1f} µH")

        s20, s30 = res["sat"]["20"][0], res["sat"]["30"][0]
        self.kpi_sat_val.setText(f"{_fmt_num(s20, '{:.2f}')} / {_fmt_num(s30, '{:.2f}')} A")
        self.kpi_sat_val.setStyleSheet(f"color: {t['amber']};")
        self.kpi_sat_sub.setText(
            f"-10%: {_fmt_num(res['sat']['10'][0], '{:.2f} A')} · -50%: {_fmt_num(res['sat']['50'][0], '{:.2f} A')}"
        )

        self.kpi_dcr_val.setText(res["dcr"]["display"])
        dcr_col = t["green"] if res["dcr"]["valid"] else (t["amber"] if res["dcr"]["status"] == "HIGH_DCR" else t["red"])
        self.kpi_dcr_val.setStyleSheet(f"color: {dcr_col};")
        self.kpi_dcr_sub.setText(res["dcr"]["detail"])

        self.kpi_core_val.setText(res["core_class"].split(" (")[0])
        self.kpi_core_val.setStyleSheet(f"color: {t['text']}; font-size: 13pt;")
        self.kpi_core_sub.setText(f"Limit: {res['bottleneck']}")

        self.fig_L.patch.set_facecolor(t["bg"])
        draw_L_vs_I(self.ax_L, res, t)
        self.fig_L.tight_layout(pad=1.2)
        self.canvas_L.draw_idle()

        self._draw_secondary_plot()

        self.fig_ramp.patch.set_facecolor(t["bg"])
        draw_Ramp_VL(self.fig_ramp, res, t)
        self.fig_ramp.tight_layout(pad=1.2)
        self.canvas_ramp.draw_idle()

        self.fig_res.patch.set_facecolor(t["bg"])
        draw_Residuals(self.ax_res, res, t)
        self.fig_res.tight_layout(pad=1.2)
        self.canvas_res.draw_idle()

        self._update_smps()

    def _refresh_ports(self):
        prev = self.cmb_port.currentText()
        self.cmb_port.clear()
        ports = list(serial.tools.list_ports.comports())
        for p in ports:
            self.cmb_port.addItem(f"{p.device} ({p.description[:22]})", p.device)
            if p.device == prev:
                self.cmb_port.setCurrentIndex(self.cmb_port.count() - 1)
        if not ports:
            self.cmb_port.addItem("No COM ports", "")

    def _toggle_connect(self):
        if self.worker is not None and self.worker.isRunning():
            self.worker.disconnect_port()
            self.worker.wait(1000)
            self.worker = None
            return

        port = self.cmb_port.currentData()
        if not port:
            QMessageBox.warning(self, "No Port", "No COM port selected. Plug in the Black Pill and click Refresh.")
            return

        self.worker = SerialWorker(port)
        self.worker.connected_changed.connect(self._on_conn_changed)
        self.worker.line_received.connect(self._append_console)
        self.worker.live_telemetry.connect(self._on_live_telemetry)
        self.worker.cal_received.connect(self._on_cal_received)
        self.worker.test_progress.connect(self._on_test_progress)
        self.worker.test_completed.connect(self._on_test_completed)
        self.worker.error_occurred.connect(self._on_serial_error)
        self.worker.start()

    def _on_conn_changed(self, ok, port):
        self.btn_connect.setText("Disconnect" if ok else "Connect")
        self.btn_run.setEnabled(ok)
        self.btn_stop.setEnabled(ok)
        self.cmb_port.setEnabled(not ok)
        if ok:
            self.lbl_status.setText(f"Connected to {port} — ready.")
            QTimer.singleShot(250, lambda: self._send_cmd("INFO"))
        else:
            self.lbl_status.setText("Disconnected.")
            self.hold_timer.stop()
            self.prog_hold.setValue(0)
            self.prog_hold.setFormat("HOLD Timer: Idle")

    def _send_cmd(self, cmd: str):
        if self.worker is None or not self.worker.isRunning():
            QMessageBox.information(self, "Not Connected", "Connect to your Power-L-Meter COM port first.")
            return
        self.worker.send_command(cmd)

    def _send_stop(self):
        self.hold_timer.stop()
        self.prog_hold.setValue(0)
        self.prog_hold.setFormat("HOLD Timer: Stopped")
        self._send_cmd("STOP")

    def _send_raw_cmd(self):
        cmd = self.txt_cmd.text().strip()
        if not cmd:
            return
        self.txt_cmd.clear()
        self._send_cmd(cmd)

    def _on_adc_changed(self, idx):
        if self.worker is not None and self.worker.isRunning():
            self._send_cmd("ADC_CLK 42" if idx == 0 else "ADC_CLK 21")

    def _cal_action(self, cmd):
        self._send_cmd(cmd)
        if cmd == "HOLD_DCR":
            self.hold_limit_ms = 10000
            self.hold_start_t = time.monotonic()
            self.hold_timer.start()
        elif cmd == "HOLD_RAIL":
            self.hold_limit_ms = 30000
            self.hold_start_t = time.monotonic()
            self.hold_timer.start()
        elif cmd in ("STOP", "SAVE"):
            self.hold_timer.stop()
            self.prog_hold.setValue(0)
            self.prog_hold.setFormat("HOLD Timer: Idle")

    def _tick_hold_timer(self):
        elapsed_ms = int((time.monotonic() - self.hold_start_t) * 1000)
        rem_s = max((self.hold_limit_ms - elapsed_ms) / 1000.0, 0.0)
        pct = min(int(elapsed_ms / self.hold_limit_ms * 100), 100)
        self.prog_hold.setValue(pct)
        self.prog_hold.setFormat(f"HOLD Active — auto-off in {rem_s:.1f} s")
        if elapsed_ms >= self.hold_limit_ms:
            self.hold_timer.stop()
            self.prog_hold.setFormat("HOLD Auto-Stopped (Thermal Guard)")

    def _run_test(self):
        self.btn_run.setEnabled(False)
        w = self.spn_warmup.value()
        n = self.spn_shots.value()
        cmd = "TEST" if (w == 2 and n == 5) else f"TEST {w} {n}"
        self._send_cmd(cmd)

    def _on_test_progress(self, pct, msg):
        self.prog_bar.setValue(pct)
        self.lbl_status.setText(msg)

    def _on_test_completed(self, lines):
        self.btn_run.setEnabled(True)
        self.current_raw_lines = lines
        try:
            smooth = self.sld_smooth.value() / 100.0
            part = self.txt_part.text().strip() or "Inductor"
            self.current_res = analyze_capture(lines, smooth_frac=smooth, source_name=part)
            self._redraw_all_plots()
            folder = export_test_folder(self.current_res, part_name=part, theme_key=self.theme_key)
            self.last_folder = folder
            self.btn_folder.setEnabled(True)
            self.btn_html.setEnabled(True)
            self.btn_export.setEnabled(True)
            self.btn_copy_lt.setEnabled(True)
            self.lbl_status.setText(f"Complete! Saved full report folder: {folder}")
        except Exception as e:
            self.lbl_status.setText(f"Analysis failed: {e}")
            QMessageBox.warning(self, "Analysis Error", str(e))

    def _on_live_telemetry(self, tel):
        parts = [f"{k}={v}" for k, v in tel.items()]
        self.lbl_live_tel.setText("Live:  " + "   |   ".join(parts))
        if tel.get("Hold") == "0" and self.hold_timer.isActive():
            self.hold_timer.stop()
            self.prog_hold.setValue(0)
            self.prog_hold.setFormat("HOLD Timer: Idle")

    def _on_cal_received(self, cal):
        self.lbl_cal_summary.setText(
            f"Flash CAL: Vref={cal['vref_mv']:.1f}mV | VcapDiv={cal['vcap_div']:.4f} | "
            f"Rchg={cal['r_chg']:.2f}Ω | Rshunt={cal['r_shunt']:.4f}Ω | "
            f"G+={cal['gain_sp']:.3f} | G−={cal['gain_sm']:.3f} | "
            f"Zero={cal['zero_diff']:.3f}mV | RloopExt={cal['r_loop_extra']*1000:.1f}mΩ"
        )

    def _on_serial_error(self, msg):
        self.btn_run.setEnabled(self.worker is not None and self.worker.isRunning())
        self.prog_bar.setValue(0)
        self.lbl_status.setText(msg)
        self._append_console(f"[ERROR] {msg}")
        if "NO_12V_SUPPLY" in msg or "NO_INDUCTOR" in msg or "ERR," in msg:
            QMessageBox.warning(self, "Hardware Check Failed", msg)


    def _append_console(self, line):
        self.txt_console.append(line)

    def _load_csv_dialog(self):
        fname, _ = QFileDialog.getOpenFileName(
            self, "Open Power-L-Meter Raw CSV", "", "CSV Files (*.csv);;All Files (*)"
        )
        if not fname:
            return
        try:
            lines = Path(fname).read_text(encoding="utf-8", errors="replace").splitlines()
            self.current_raw_lines = lines
            self.txt_part.setText(Path(fname).stem)
            smooth = self.sld_smooth.value() / 100.0
            self.current_res = analyze_capture(lines, smooth_frac=smooth, source_name=Path(fname).name)
            self._redraw_all_plots()
            self.btn_export.setEnabled(True)
            self.btn_copy_lt.setEnabled(True)
            self.prog_bar.setValue(100)
            self.lbl_status.setText(f"Loaded offline capture: {Path(fname).name}")
        except Exception as e:
            QMessageBox.warning(self, "Load Error", str(e))

    def _on_smooth_changed(self, val):
        self.lbl_smooth.setText(f"{val}%")
        if self.current_raw_lines is not None:
            try:
                name = self.current_res["source_name"] if self.current_res else "Capture"
                self.current_res = analyze_capture(self.current_raw_lines, smooth_frac=val / 100.0, source_name=name)
                self._redraw_all_plots()
            except Exception:
                pass

    def _update_smps(self):
        if self.current_res is None:
            return
        t = THEMES[self.theme_key]
        try:
            calc = smps_calculate(
                self.current_res,
                self.cmb_topo.currentText(),
                self.in_vin.value(),
                self.in_vout.value(),
                self.in_iout.value(),
                self.in_fsw.value(),
                self.in_temp.value(),
            )
        except ValueError as e:
            self.lbl_smps_verdict.setText(str(e))
            self.lbl_smps_verdict.setStyleSheet(f"background:{t['card']}; color:{t['amber']}; padding:8px; border-radius:5px; font-weight:700;")
            return

        bg_map = {"pass": t["green"], "warn": t["amber"], "fail": t["red"]}
        col = bg_map[calc["v_level"]]
        self.lbl_smps_verdict.setText(calc["verdict"])
        self.lbl_smps_verdict.setStyleSheet(f"background:{col}; color:#0f141b; padding:8px; border-radius:5px; font-weight:700;")

        lines = [
            f"Topology / Mode : {calc['topology']} ({calc['mode']})",
            f"Duty Cycle D    : {calc['D']*100:.1f} %",
            f"I_L Average     : {calc['i_avg']:.2f} A",
            f"I_L Ripple (ΔI) : {calc['dI']:.2f} A  ({calc['ripple_pct']:.1f}% of I_avg)",
            f"I_L Min / Peak  : {calc['i_min']:.2f} A  /  {calc['i_peak']:.2f} A",
            f"I_L RMS         : {calc['i_rms']:.2f} A",
            "-" * 38,
            f"L_diff @ I_avg  : {calc['L_at_avg']:.2f} µH",
            f"L_diff @ I_peak : {calc['L_at_peak']:.2f} µH  ({calc['drop_pct']:+.1f}% drop from L₀)",
            f"Margin to -20%  : {_fmt_num(calc['margin_20'], '{:+.1f} %')}",
            f"Margin to -30%  : {_fmt_num(calc['margin_30'], '{:+.1f} %')}",
            "-" * 38,
            f"Copper Loss 25°C: {calc['p_cu_25']:.2f} W",
            f"Copper Loss {calc['temp_c']:.0f}°C: {calc['p_cu_hot']:.2f} W  (DCR = {calc['r_hot']*1000:.2f} mΩ)",
        ]
        self.txt_smps_out.setPlainText("\n".join(lines))

        self.fig_smps.patch.set_facecolor(t["bg"])
        draw_L_vs_I(self.ax_smps, self.current_res, t, smps_band=(calc["i_min"], calc["i_avg"], calc["i_peak"]))
        self.fig_smps.tight_layout(pad=1.2)
        self.canvas_smps.draw_idle()

    def _manual_export(self):
        if self.current_res is None:
            return
        part = self.txt_part.text().strip() or "Inductor"
        folder = export_test_folder(self.current_res, part_name=part, theme_key=self.theme_key)
        self.last_folder = folder
        self.btn_folder.setEnabled(True)
        self.btn_html.setEnabled(True)
        self.lbl_status.setText(f"Exported full report folder: {folder}")

    def _open_last_folder(self):
        if self.last_folder and self.last_folder.exists():
            os.startfile(str(self.last_folder)) if sys.platform.startswith("win") else webbrowser.open(self.last_folder.as_uri())

    def _open_html_report(self):
        if self.last_folder and (self.last_folder / "report.html").exists():
            webbrowser.open((self.last_folder / "report.html").resolve().as_uri())

    def _copy_ltspice(self):
        if self.current_res is None:
            return
        QGuiApplication.clipboard().setText(self.current_res["ltspice_expr"])
        self.lbl_status.setText("Copied LTspice flux=table(...) expression to clipboard!")

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            self.worker.send_command("STOP")
            self.worker.disconnect_port()
            self.worker.wait(1000)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = PowerLAnalyzerApp()
    win.show()
    sys.exit(app.exec())
