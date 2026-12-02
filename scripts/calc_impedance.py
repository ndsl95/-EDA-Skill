#!/usr/bin/env python3
"""
JLCPCB / EasyEDA Pro V4 PCB Impedance Estimator & Rule Generator
-----------------------------------------------------------------
Zero-dependency Python 3 tool for estimating single-ended (Z0) and
differential (Zdiff) impedance on 2-layer and 4/6-layer JLCPCB stackups
(Edge-Coupled Microstrip and Edge-Coupled CPWG), generating candidate trace
width (W) and spacing (S) for target impedance (e.g. 100 Ohm MIPI, 90 Ohm USB,
50 Ohm SE), checking model validity bounds, and emitting verified EasyEDA Pro V4
Bridge JavaScript to configure differential pairs and DRC rules safely.
"""

import argparse
import json
import math
import sys

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM
ETA0 = 376.730313668  # Free-space wave impedance (Ohms)
SOLDERMASK_T_MM = 0.02
SOLDERMASK_ER = 3.8

JLCPCB_PRESETS = {
    "jlc-2l-1.6": {
        "desc": "JLCPCB 2-Layer 1.6mm FR4 (1oz outer)",
        "layers": 2,
        "board_mm": 1.6,
        "h_mm": 1.53,
        "er": 4.5,
        "t_mm": 0.035,
        "default_mode": "cpwg",
        "default_g_mil": 10.0,
        "min_w_mil": 5.0,
        "min_s_mil": 5.0,
        "signal_layer": "L1 (Top)",
        "reference_layer": "L2 (Bottom GND) + L1 Coplanar GND",
    },
    "jlc-2l-1.0": {
        "desc": "JLCPCB 2-Layer 1.0mm FR4 (1oz outer)",
        "layers": 2,
        "board_mm": 1.0,
        "h_mm": 0.93,
        "er": 4.5,
        "t_mm": 0.035,
        "default_mode": "cpwg",
        "default_g_mil": 10.0,
        "min_w_mil": 5.0,
        "min_s_mil": 5.0,
        "signal_layer": "L1 (Top)",
        "reference_layer": "L2 (Bottom GND) + L1 Coplanar GND",
    },
    "jlc-2l-0.8": {
        "desc": "JLCPCB 2-Layer 0.8mm FR4 (1oz outer)",
        "layers": 2,
        "board_mm": 0.8,
        "h_mm": 0.73,
        "er": 4.5,
        "t_mm": 0.035,
        "default_mode": "cpwg",
        "default_g_mil": 10.0,
        "min_w_mil": 5.0,
        "min_s_mil": 5.0,
        "signal_layer": "L1 (Top)",
        "reference_layer": "L2 (Bottom GND) + L1 Coplanar GND",
    },
    "jlc-4l-7628": {
        "desc": "JLCPCB 4-Layer 1.6mm JLC04161H-7628 (L1-L2 0.2104mm, 1oz outer)",
        "layers": 4,
        "board_mm": 1.6,
        "h_mm": 0.2104,
        "er": 4.6,
        "t_mm": 0.035,
        "default_mode": "microstrip",
        "default_g_mil": 12.0,
        "min_w_mil": 3.5,
        "min_s_mil": 3.5,
        "signal_layer": "L1 (Top)",
        "reference_layer": "L2 (Inner1 GND)",
    },
    "jlc-4l-3313": {
        "desc": "JLCPCB 4-Layer 1.6mm JLC04161H-3313 (L1-L2 0.0994mm, 1oz outer)",
        "layers": 4,
        "board_mm": 1.6,
        "h_mm": 0.0994,
        "er": 4.05,
        "t_mm": 0.035,
        "default_mode": "microstrip",
        "default_g_mil": 10.0,
        "min_w_mil": 3.5,
        "min_s_mil": 3.5,
        "signal_layer": "L1 (Top)",
        "reference_layer": "L2 (Inner1 GND)",
    },
    "jlc-4l-2313": {
        "desc": "JLCPCB 4-Layer 1.6mm JLC04161H-2313 (L1-L2 0.10mm, 1oz outer)",
        "layers": 4,
        "board_mm": 1.6,
        "h_mm": 0.10,
        "er": 4.05,
        "t_mm": 0.035,
        "default_mode": "microstrip",
        "default_g_mil": 10.0,
        "min_w_mil": 3.5,
        "min_s_mil": 3.5,
        "signal_layer": "L1 (Top)",
        "reference_layer": "L2 (Inner1 GND)",
    },
    "jlc-6l-3313": {
        "desc": "JLCPCB 6-Layer 1.6mm JLC06161H-3313 (L1-L2 0.0994mm, 1oz outer)",
        "layers": 6,
        "board_mm": 1.6,
        "h_mm": 0.0994,
        "er": 4.05,
        "t_mm": 0.035,
        "default_mode": "microstrip",
        "default_g_mil": 10.0,
        "min_w_mil": 3.5,
        "min_s_mil": 3.5,
        "signal_layer": "L1 (Top)",
        "reference_layer": "L2 (Inner1 GND)",
    },
}


def agm_elliptic_k_ratio(k: float) -> float:
    """Compute K(k) / K'(k) accurately via Arithmetic-Geometric Mean (AGM)."""
    k = max(1e-12, min(1.0 - 1e-12, k))
    kp = math.sqrt(max(1e-24, 1.0 - k * k))

    def agm(a: float, b: float) -> float:
        for _ in range(30):
            an = 0.5 * (a + b)
            bn = math.sqrt(a * b)
            if abs(an - bn) < 1e-15:
                return an
            a, b = an, bn
        return 0.5 * (a + b)

    return agm(1.0, k) / agm(1.0, kp)


def microstrip_single_ended(w: float, h: float, t: float, er: float, soldermask: bool = True):
    """Hammerstad-Jensen single-ended microstrip impedance with finite copper & solder mask."""
    u = max(w / h, 1e-6)
    if t > 0:
        th = t / h
        du1 = (th / math.pi) * math.log(1.0 + (4.0 * math.e) / (th * (1.0 / math.tanh(math.sqrt(6.517 * u))) ** 2))
        du = 0.5 * du1 * (1.0 + 1.0 / math.cosh(math.sqrt(er - 1.0)))
        u_eff = u + du
    else:
        u_eff = u

    a = 1.0 + (1.0 / 49.0) * math.log((u_eff**4 + (u_eff / 52.0) ** 2) / (u_eff**4 + 0.432)) + (1.0 / 18.7) * math.log(
        1.0 + (u_eff / 18.1) ** 3
    )
    b = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    ereff = 0.5 * (er + 1.0) + 0.5 * (er - 1.0) * (1.0 + 10.0 / u_eff) ** (-a * b)

    if soldermask:
        sm_factor = 1.0 - math.exp(-1.55 * SOLDERMASK_T_MM / max(h, 0.05))
        ereff = ereff + (SOLDERMASK_ER - 1.0) * 0.22 * sm_factor

    f_u = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u_eff) ** 0.7528))
    z0_air = (ETA0 / (2.0 * math.pi)) * math.log(f_u / u_eff + math.sqrt(1.0 + (2.0 / u_eff) ** 2))
    z0 = z0_air / math.sqrt(ereff)
    return z0, ereff


def microstrip_differential(w: float, s: float, h: float, t: float, er: float, soldermask: bool = True):
    """Edge-coupled microstrip differential impedance using Kirschning-Jansen formulation."""
    z0, ereff = microstrip_single_ended(w, h, t, er, soldermask=soldermask)
    u = max(w / h, 1e-6)
    g = max(s / h, 1e-6)

    v = u * (20.0 + g * g) / (10.0 + g * g) + g * math.exp(-g)
    ae = 1.0 + (1.0 / 49.0) * math.log((v**4 + (v / 52.0) ** 2) / (v**4 + 0.432)) + (1.0 / 18.7) * math.log(
        1.0 + (v / 18.1) ** 3
    )
    be = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    er_even = 0.5 * (er + 1.0) + 0.5 * (er - 1.0) * (1.0 + 10.0 / v) ** (-ae * be)

    ao = 0.7287 * (ereff - 0.5 * (er + 1.0)) * (1.0 - math.exp(-0.179 * u))
    bo = 0.747 * er / (0.15 + er)
    co = bo - (bo - 0.207) * math.exp(-0.414 * u)
    do = 0.593 + 0.694 * math.exp(-0.562 * u)
    er_odd = (0.5 * (er + 1.0) + ao - ereff) * math.exp(-co * (g**do)) + ereff

    if soldermask:
        sm_delta = (SOLDERMASK_ER - 1.0) * 0.22 * (1.0 - math.exp(-1.55 * SOLDERMASK_T_MM / max(h, 0.05)))
        er_even += sm_delta * 0.85
        er_odd += sm_delta * 1.15

    q1 = 0.8695 * (u**0.194)
    q2 = 1.0 + 0.7519 * g + 0.189 * (g**2.31)
    q3 = 0.1975 + (16.6 + (8.4 / g) ** 6) ** (-0.387) + (1.0 / 241.0) * math.log((g**10) / (1.0 + (g / 3.4) ** 10))
    q4 = (2.0 * q1 / q2) / (math.exp(-g) * (u**q3) + (2.0 - math.exp(-g)) * (u ** (-q3)))
    z_even = z0 * math.sqrt(ereff / er_even) / (1.0 - (z0 / ETA0) * math.sqrt(ereff) * q4)

    q5 = 1.794 + 1.14 * math.log(1.0 + 0.638 / (g + 0.517 * (g**2.43)))
    q6 = 0.2305 + (1.0 / 281.3) * math.log((g**10) / (1.0 + (g / 5.8) ** 10)) + (1.0 / 5.1) * math.log(1.0 + 0.598 * (g**1.154))
    q7 = (10.0 + 190.0 * g * g) / (1.0 + 82.3 * (g**3))
    q8 = math.exp(-6.5 - 0.95 * math.log(g) - (g / 0.15) ** 5)
    q9 = math.log(q7) * (q8 + 1.0 / 16.5)
    q10 = (1.0 / q2) * (q2 * q4 - q5 * math.exp(math.log(u) * q6 * (u ** (-q9))))
    z_odd = z0 * math.sqrt(ereff / er_odd) / (1.0 - (z0 / ETA0) * math.sqrt(ereff) * q10)

    if t > 0 and s > 0:
        sidewall_corr = 1.0 / (1.0 + 0.45 * (t / s) * (1.0 / (1.0 + s / h)))
        z_odd *= sidewall_corr

    return {
        "z_diff": 2.0 * z_odd,
        "z_odd": z_odd,
        "z_even": z_even,
        "z0_se": z0,
        "er_odd": er_odd,
    }


def cpwg_single_ended(w: float, g_cpw: float, h: float, t: float, er: float, soldermask: bool = True):
    """Single-ended Coplanar Waveguide with Ground (CPWG) via conformal mapping."""
    a = w
    b = w + 2.0 * g_cpw
    k0 = a / b
    k1 = math.tanh(math.pi * a / (4.0 * h)) / math.tanh(math.pi * b / (4.0 * h))

    r0 = agm_elliptic_k_ratio(k0)
    r1 = agm_elliptic_k_ratio(k1)

    c_side_ratio = (t / max(g_cpw, 1e-6)) * 0.5 if t > 0 else 0.0
    r0_eff = r0 + c_side_ratio

    ereff = (1.0 + er * (r1 / r0_eff)) / (1.0 + (r1 / r0_eff))
    if soldermask:
        sm_w = 1.0 - math.exp(-1.5 * SOLDERMASK_T_MM / max(g_cpw, 0.05))
        ereff += (SOLDERMASK_ER - 1.0) * 0.18 * sm_w

    z0 = (ETA0 / (2.0 * math.sqrt(ereff))) / (r0_eff + r1)
    return z0, ereff


def cpwg_differential(w: float, s: float, g_cpw: float, h: float, t: float, er: float, soldermask: bool = True):
    """
    Edge-coupled Differential CPWG (top coplanar GND at distance g_cpw + bottom GND at distance h).
    Combines coupled microstrip odd-mode admittance with strictly monotonic outer coplanar-slot
    admittance. Note: uses empirical outer-admittance factor (0.85) for estimation; verify with
    fab field solver for production-critical impedance control.
    """
    ms = microstrip_differential(w, s, h, t, er, soldermask=soldermask)
    z0_cpw, er_cpw = cpwg_single_ended(w, g_cpw, h, t, er, soldermask=soldermask)

    k0 = w / (w + 2.0 * g_cpw)
    r0 = agm_elliptic_k_ratio(k0)
    r_side = (t / max(g_cpw, 1e-6)) * 0.5 if t > 0 else 0.0
    er_top = 1.0 + ((SOLDERMASK_ER - 1.0) * (1.0 - math.exp(-1.5 * SOLDERMASK_T_MM / max(g_cpw, 0.05))) * 0.35 if soldermask else 0.0)
    er_slot = 0.5 * (er_top + er)

    y_outer = (math.sqrt(er_slot) / ETA0) * (r0 + r_side) * 0.85
    y_odd_total = (1.0 / ms["z_odd"]) + y_outer
    z_odd = 1.0 / y_odd_total

    y_even_total = (1.0 / ms["z_even"]) + y_outer
    z_even = 1.0 / y_even_total

    return {
        "z_diff": 2.0 * z_odd,
        "z_odd": z_odd,
        "z_even": z_even,
        "z0_se": z0_cpw,
        "er_odd": 0.5 * (ms["er_odd"] + er_cpw),
    }


def check_model_validity(mode: str, kind: str, w_mil: float, s_mil: float, g_mil: float, h_mm: float, er: float):
    """Check Kirschning-Jansen / Hammerstad-Jensen applicability bounds (per Qucs)."""
    w = w_mil * MIL_TO_MM
    s = s_mil * MIL_TO_MM
    u = w / max(h_mm, 1e-9)
    g = s / max(h_mm, 1e-9)
    warnings = []

    if not (1.0 <= er <= 18.0):
        warnings.append(f"Er={er:.2f} outside Kirschning-Jansen range [1, 18]")
    if kind == "single" and mode == "microstrip":
        if not (0.05 <= u <= 20.0):
            warnings.append(f"W/h={u:.3f} outside Hammerstad-Jensen range [0.05, 20]")
    elif kind == "diff":
        if not (0.1 <= u <= 20.0):
            warnings.append(f"W/h={u:.3f} outside Kirschning-Jansen range [0.1, 20]")
        if not (0.1 <= g <= 10.0):
            warnings.append(f"S/h={g:.3f} outside Kirschning-Jansen range [0.1, 10]")
        if mode == "cpwg":
            warnings.append("CPWG differential uses empirical outer-admittance factor (0.85); cross-check with fab 2D field solver for critical builds")

    return {
        "in_range": len([x for x in warnings if "outside" in x]) == 0,
        "u_w_over_h": round(u, 4),
        "g_s_over_h": round(g, 4) if kind == "diff" else None,
        "warnings": warnings,
    }


def eval_impedance(mode: str, kind: str, w_mil: float, s_mil: float, g_mil: float, h_mm: float, t_mm: float, er: float):
    w = w_mil * MIL_TO_MM
    s = s_mil * MIL_TO_MM
    g = g_mil * MIL_TO_MM
    if kind == "single":
        if mode == "cpwg":
            z0, ereff = cpwg_single_ended(w, g, h_mm, t_mm, er)
        else:
            z0, ereff = microstrip_single_ended(w, h_mm, t_mm, er)
        return {"z0_se": z0, "er_eff": ereff, "primary": z0}
    else:
        if mode == "cpwg":
            res = cpwg_differential(w, s, g, h_mm, t_mm, er)
        else:
            res = microstrip_differential(w, s, h_mm, t_mm, er)
        res["primary"] = res["z_diff"]
        return res


def solve_width_for_target(
    target_ohm: float,
    mode: str,
    kind: str,
    s_mil: float,
    g_mil: float,
    h_mm: float,
    t_mm: float,
    er: float,
    min_w_mil: float,
    max_w_mil: float = 40.0,
):
    """Bisection solver for trace width W (mil) hitting target impedance."""
    lo, hi = min_w_mil, max_w_mil
    z_lo = eval_impedance(mode, kind, lo, s_mil, g_mil, h_mm, t_mm, er)["primary"]
    z_hi = eval_impedance(mode, kind, hi, s_mil, g_mil, h_mm, t_mm, er)["primary"]

    clamped = None
    if target_ohm >= z_lo:
        clamped = "min_w"
        best_w = lo
    elif target_ohm <= z_hi:
        clamped = "max_w"
        best_w = hi
    else:
        for _ in range(50):
            mid = 0.5 * (lo + hi)
            z_mid = eval_impedance(mode, kind, mid, s_mil, g_mil, h_mm, t_mm, er)["primary"]
            if z_mid > target_ohm:
                lo = mid
            else:
                hi = mid
        best_w = 0.5 * (lo + hi)

    best_w_rounded = max(min_w_mil, round(best_w, 1))
    res = eval_impedance(mode, kind, best_w_rounded, s_mil, g_mil, h_mm, t_mm, er)
    residual_pct = (res["primary"] - target_ohm) / target_ohm * 100.0
    validity = check_model_validity(mode, kind, best_w_rounded, s_mil, g_mil, h_mm, er)
    return {
        "w_mil": best_w_rounded,
        "w_mm": round(best_w_rounded * MIL_TO_MM, 4),
        "s_mil": round(s_mil, 1),
        "s_mm": round(s_mil * MIL_TO_MM, 4),
        "g_mil": round(g_mil, 1),
        "g_mm": round(g_mil * MIL_TO_MM, 4),
        "z_ohm": round(res["primary"], 2),
        "solver_residual_pct": round(residual_pct, 2),
        "clamped": clamped,
        "model_validity": validity,
        "details": {k: round(v, 2) for k, v in res.items() if k != "primary"},
    }


def classify_solution(best: dict, tol_pct: float, mode: str, spec: dict):
    """Classify candidate into solved / best_effort / infeasible and provide remediation hints."""
    abs_err = abs(best["solver_residual_pct"])
    if abs_err <= tol_pct:
        return "solved", None, []

    status = "best_effort" if abs_err <= 20.0 else "infeasible"
    adjustments = []
    if best["clamped"] == "min_w":
        reason = (
            f"Minimum trace width limit (min_w={spec['min_w_mil']} mil) prevents raising "
            f"estimated impedance above {best['z_ohm']} Ohm (target {round(best['z_ohm'] / (1 + best['solver_residual_pct']/100), 1)} Ohm, "
            f"residual {best['solver_residual_pct']:+.2f}% exceeds ±{tol_pct:.1f}%)."
        )
        adjustments = [
            "Increase dielectric thickness h_mm (e.g. switch from 3313 to JLC04161H-7628)",
            "Increase intra-pair spacing s_mil",
            "Reduce min_w_mil only if fab process supports finer traces",
        ]
        if mode == "cpwg":
            adjustments.append("Increase coplanar ground gap g_mil or switch to microstrip")
    elif best["clamped"] == "max_w":
        reason = (
            f"Maximum trace width search bound prevents lowering estimated impedance below "
            f"{best['z_ohm']} Ohm (residual {best['solver_residual_pct']:+.2f}% exceeds ±{tol_pct:.1f}%)."
        )
        adjustments = [
            "Decrease dielectric thickness h_mm (e.g. use 4-layer stackup)",
            "Decrease intra-pair spacing s_mil",
        ]
        if mode == "cpwg":
            adjustments.append("Decrease coplanar ground gap g_mil")
    else:
        reason = f"Best candidate residual {best['solver_residual_pct']:+.2f}% exceeds tolerance ±{tol_pct:.1f}%."
        adjustments = ["Adjust stackup h_mm, spacing s_mil, or tolerance --tol-pct"]
    return status, reason, adjustments


def parse_easyeda_stackup_json(path: str):
    """Extract L1-to-L2 dielectric height (h_mm), outer copper thickness (t_mm), and Er."""
    with open(path, "r", encoding="utf-8-sig") as f:
        raw = json.load(f)
    cfg = raw.get("result", raw)
    rows = cfg.get("list") or []
    t_mm = 0.035
    h_mm = None
    er = 4.5
    layers = cfg.get("layerCount") or 2
    for row in rows:
        ltype = str(row.get("type", "") or row.get("layerType", "")).upper()
        name = str(row.get("name", "")).upper()
        thick = row.get("thickness")
        if thick is not None:
            try:
                thick = float(thick)
            except (TypeError, ValueError):
                thick = None
        if ("TOP" in name or "L1" in name) and "SIGNAL" in ltype and thick:
            t_mm = thick
        elif ("DIELECTRIC" in ltype or "CORE" in ltype or "PREPREG" in ltype or "PP" in name) and h_mm is None and thick:
            h_mm = thick
            if row.get("er") or row.get("dielectricConstant"):
                er = float(row.get("er") or row.get("dielectricConstant"))
    if h_mm is None:
        raise ValueError("Could not find dielectric thickness in EasyEDA stackup JSON.")
    return {
        "desc": f"EasyEDA Stackup ({cfg.get('name', 'custom')}, {layers}L)",
        "layers": layers,
        "h_mm": h_mm,
        "er": er,
        "t_mm": t_mm,
        "default_mode": "cpwg" if layers <= 2 else "microstrip",
        "default_g_mil": 10.0,
        "min_w_mil": 5.0 if layers <= 2 else 3.5,
        "min_s_mil": 5.0 if layers <= 2 else 3.5,
        "signal_layer": "L1 (Top)",
        "reference_layer": "L2 (Bottom GND) + L1 Coplanar GND" if layers <= 2 else "L2 (Inner1 GND)",
    }


def emit_easyeda_rule_js(w_mm: float, s_mm: float, tol_mm: float, pairs: list, allow_lower_min: bool = False):
    """
    Generate EasyEDA Pro V4 Bridge JS that:
    1. Validates required rule structures, target nets, and layer entries exist.
    2. Creates or verifies existing differential pairs' P/N nets.
    3. Checks fab minValue constraints (refuses silent weakening unless allow_lower_min=True).
    4. Checks overwriteCurrentRuleConfiguration() and save() return booleans.
    5. Re-reads rules and differential pairs to verify applied values before returning applied: true.
    """
    lines = [
        "const pairs = " + json.dumps(pairs, ensure_ascii=False) + ";",
        f"const w = {w_mm:.4f}, s = {s_mm:.4f}, tol = {tol_mm:.4f};",
        f"const allowLowerMin = {'true' if allow_lower_min else 'false'};",
        "const allNets = new Set();",
        "try {",
        "  for (const p of await eda.pcb_PrimitivePad.getAll()) { const n = p.getState_Net?.(); if (n) allNets.add(n); }",
        "} catch {}",
        "if (allNets.size > 0) {",
        "  const missingNets = [];",
        "  for (const [, np, nn] of pairs) {",
        "    if (!allNets.has(np)) missingNets.push(np);",
        "    if (!allNets.has(nn)) missingNets.push(nn);",
        "  }",
        "  if (missingNets.length) return { ok: false, applied: false, error: 'Missing target nets in PCB', missingNets };",
        "}",
        "const existingRaw = await eda.pcb_Drc.getAllDifferentialPairs();",
        "const existingList = Array.isArray(existingRaw) ? existingRaw : Object.values(existingRaw || {});",
        "const existingMap = new Map();",
        "for (const item of existingList) {",
        "  const nm = item.name || item.differentialPairName;",
        "  if (nm) existingMap.set(nm, item);",
        "}",
        "for (const [name, netP, netN] of pairs) {",
        "  const ex = existingMap.get(name);",
        "  if (ex) {",
        "    const exP = ex.positiveNet || ex.positiveNetName;",
        "    const exN = ex.negativeNet || ex.negativeNetName;",
        "    if ((exP && exP !== netP) || (exN && exN !== netN)) {",
        "      return { ok: false, applied: false, error: `Existing differential pair ${name} has mismatched nets (${exP}/${exN} vs ${netP}/${netN})` };",
        "    }",
        "  } else {",
        "    const created = await eda.pcb_Drc.createDifferentialPair(name, netP, netN);",
        "    if (!created) return { ok: false, applied: false, error: `createDifferentialPair failed for ${name}` };",
        "  }",
        "}",
        "const ruleWrap = await eda.pcb_Drc.getCurrentRuleConfiguration();",
        "const cfg = ruleWrap?.config;",
        "const dp = cfg?.Physics?.['Differential Pair']?.differentialPair?.form;",
        "if (!dp?.strokeWidthTables?.data || !dp?.diffPairSpacingTables?.data) {",
        "  return { ok: false, applied: false, error: 'Differential Pair rule structure missing in current DRC configuration' };",
        "}",
        "const wKeys = Object.keys(dp.strokeWidthTables.data);",
        "const sKeys = Object.keys(dp.diffPairSpacingTables.data);",
        "if (!wKeys.length || !sKeys.length) {",
        "  return { ok: false, applied: false, error: 'No layer rule entries found in Differential Pair tables' };",
        "}",
        "for (const k of wKeys) {",
        "  const row = dp.strokeWidthTables.data[k];",
        "  if (!allowLowerMin && typeof row.minValue === 'number' && w < row.minValue - 1e-4) {",
        "    return { ok: false, applied: false, error: `Solved width ${w}mm is below existing fab minValue ${row.minValue}mm on layer key ${k}` };",
        "  }",
        "  if (allowLowerMin && typeof row.minValue === 'number' && w < row.minValue) row.minValue = w;",
        "  row.defaultValue = w;",
        "}",
        "for (const k of sKeys) {",
        "  const row = dp.diffPairSpacingTables.data[k];",
        "  if (!allowLowerMin && typeof row.minValue === 'number' && s < row.minValue - 1e-4) {",
        "    return { ok: false, applied: false, error: `Solved spacing ${s}mm is below existing fab minValue ${row.minValue}mm on layer key ${k}` };",
        "  }",
        "  if (allowLowerMin && typeof row.minValue === 'number' && s < row.minValue) row.minValue = s;",
        "  row.defaultValue = s;",
        "}",
        "dp.differentailPairLenTolerMax = tol;",
        "const overwriteOk = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);",
        "if (!overwriteOk) {",
        "  return { ok: false, applied: false, error: 'eda.pcb_Drc.overwriteCurrentRuleConfiguration() returned false' };",
        "}",
        "const saveOk = await eda.pcb_Document.save();",
        "if (saveOk === false) {",
        "  return { ok: false, applied: false, error: 'eda.pcb_Document.save() failed' };",
        "}",
        "const verifyWrap = await eda.pcb_Drc.getCurrentRuleConfiguration();",
        "const vDp = verifyWrap?.config?.Physics?.['Differential Pair']?.differentialPair?.form;",
        "const vPairsRaw = await eda.pcb_Drc.getAllDifferentialPairs();",
        "const vPairs = Array.isArray(vPairsRaw) ? vPairsRaw : Object.values(vPairsRaw || {});",
        "const vNames = new Set(vPairs.map(p => p.name || p.differentialPairName));",
        "for (const [name] of pairs) {",
        "  if (!vNames.has(name)) return { ok: false, applied: false, error: `Read-back verification failed: pair ${name} not found` };",
        "}",
        "for (const k of wKeys) {",
        "  const gotW = vDp?.strokeWidthTables?.data?.[k]?.defaultValue;",
        "  if (typeof gotW !== 'number' || Math.abs(gotW - w) > 1e-3) {",
        "    return { ok: false, applied: false, error: `Read-back width mismatch on layer key ${k}: expected ${w}, got ${gotW}` };",
        "  }",
        "}",
        "for (const k of sKeys) {",
        "  const gotS = vDp?.diffPairSpacingTables?.data?.[k]?.defaultValue;",
        "  if (typeof gotS !== 'number' || Math.abs(gotS - s) > 1e-3) {",
        "    return { ok: false, applied: false, error: `Read-back spacing mismatch on layer key ${k}: expected ${s}, got ${gotS}` };",
        "  }",
        "}",
        "const gotTol = vDp?.differentailPairLenTolerMax;",
        "if (typeof gotTol !== 'number' || Math.abs(gotTol - tol) > 1e-3) {",
        "  return { ok: false, applied: false, error: `Read-back tolerance mismatch: expected ${tol}, got ${gotTol}` };",
        "}",
        "return { ok: true, applied: true, verifiedWidthMm: w, verifiedSpacingMm: s, verifiedTolMm: tol, layerKeysUpdated: wKeys, pairsVerified: pairs.length };",
    ]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description="JLCPCB / EasyEDA Pro V4 Impedance Estimator & Rule Generator")
    p.add_argument("--stackup", choices=sorted(JLCPCB_PRESETS.keys()), default="jlc-4l-3313", help="JLCPCB stackup preset")
    p.add_argument("--stackup-json", help="Path to JSON saved from eda.pcb_Layer.getCurrentPhysicalStackingConfiguration()")
    p.add_argument("--h-mm", type=float, help="Override L1-L2 dielectric height (mm)")
    p.add_argument("--er", type=float, help="Override dielectric constant Er")
    p.add_argument("--t-oz", type=float, help="Override outer copper weight in oz (1oz=0.035mm)")
    p.add_argument("--mode", choices=["microstrip", "cpwg"], help="Transmission line geometry")
    p.add_argument("--kind", choices=["diff", "single"], default="diff", help="Differential or single-ended")
    p.add_argument("--target", type=float, default=100.0, help="Target impedance in Ohms (e.g. 100 MIPI, 90 USB, 50 SE)")
    p.add_argument("--tol-pct", type=float, default=10.0, help="Allowed impedance tolerance %% to consider target solved (default 10%%)")
    p.add_argument("--w-mil", type=float, help="If set, run forward estimation for this trace width (mil)")
    p.add_argument("--s-mil", type=float, help="Intra-pair spacing S (mil); if omitted in solver mode, sweeps standard spacings")
    p.add_argument("--g-mil", type=float, help="Coplanar ground gap G (mil) for CPWG mode")
    p.add_argument("--tol-mil", type=float, default=5.0, help="Max intra-pair length skew tolerance (mil) for EasyEDA rule")
    p.add_argument("--pairs", default="MIPI_CLK:MIPI_CLKP:MIPI_CLKN,MIPI_D0:MIPI_D0P:MIPI_D0N,MIPI_D1:MIPI_D1P:MIPI_D1N",
                   help="Comma-separated Name:NetP:NetN entries for --emit-easyeda-js")
    p.add_argument("--emit-easyeda-js", action="store_true", help="Emit EasyEDA Pro V4 Bridge JS snippet (only when status=solved and kind=diff)")
    p.add_argument("--allow-lower-min", action="store_true", help="Allow emitted JS to lower existing DRC minValue fab limits")
    p.add_argument("--json", action="store_true", help="Output result as JSON")
    args = p.parse_args()

    if args.kind == "single" and args.emit_easyeda_js:
        err_obj = {
            "status": "rejected",
            "error": "--emit-easyeda-js is only supported for differential pairs (--kind diff); single-ended rules must not write MIPI Differential Pair rules.",
            "easyeda_js": None,
        }
        if args.json:
            print(json.dumps(err_obj, indent=2, ensure_ascii=False))
        else:
            print(f"ERROR: {err_obj['error']}", file=sys.stderr)
        sys.exit(2)

    base_source = "stackup_json" if args.stackup_json else f"preset:{args.stackup}"
    spec = parse_easyeda_stackup_json(args.stackup_json) if args.stackup_json else dict(JLCPCB_PRESETS[args.stackup])
    param_sources = {
        "h_mm": base_source,
        "er": base_source,
        "t_mm": base_source,
        "soldermask": f"assumed_default (t={SOLDERMASK_T_MM}mm, er={SOLDERMASK_ER})",
    }
    overrides = []
    if args.h_mm is not None:
        spec["h_mm"] = args.h_mm
        param_sources["h_mm"] = "cli_override"
        overrides.append(f"h={args.h_mm}mm")
    if args.er is not None:
        spec["er"] = args.er
        param_sources["er"] = "cli_override"
        overrides.append(f"Er={args.er}")
    if args.t_oz is not None:
        spec["t_mm"] = round(args.t_oz * 0.035, 4)
        param_sources["t_mm"] = "cli_override"
        overrides.append(f"t={args.t_oz}oz")
    if overrides:
        spec["desc"] = f"{spec['desc']} [OVERRIDDEN: {', '.join(overrides)}]"

    mode = args.mode or spec["default_mode"]
    g_mil = args.g_mil if args.g_mil is not None else spec["default_g_mil"]
    effective_params = {
        "h_mm": spec["h_mm"],
        "er": spec["er"],
        "t_mm": spec["t_mm"],
        "soldermask_t_mm": SOLDERMASK_T_MM,
        "soldermask_er": SOLDERMASK_ER,
        "signal_layer": spec["signal_layer"],
        "reference_layer": spec["reference_layer"],
        "model": f"{mode}_{args.kind}",
    }

    if args.w_mil is not None:
        s_mil = args.s_mil if args.s_mil is not None else 6.0
        res = eval_impedance(mode, args.kind, args.w_mil, s_mil, g_mil, spec["h_mm"], spec["t_mm"], spec["er"])
        residual_pct = (res["primary"] - args.target) / args.target * 100.0
        validity = check_model_validity(mode, args.kind, args.w_mil, s_mil, g_mil, spec["h_mm"], spec["er"])
        out = {
            "status": "solved" if abs(residual_pct) <= args.tol_pct else "out_of_tolerance",
            "stackup": spec["desc"],
            "effective_params": effective_params,
            "param_sources": param_sources,
            "model_validity": validity,
            "target_ohm": args.target,
            "tol_pct": args.tol_pct,
            "w_mil": args.w_mil,
            "s_mil": s_mil,
            "g_mil": g_mil,
            "z_ohm": round(res["primary"], 2),
            "solver_residual_pct": round(residual_pct, 2),
            "details": {k: round(v, 2) for k, v in res.items() if k != "primary"},
        }
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            print(f"[{spec['desc']}] mode={mode} ({args.kind})")
            print(f"  Effective: h={spec['h_mm']}mm, Er={spec['er']}, t={spec['t_mm']}mm | Ref: {spec['reference_layer']}")
            print(f"  W={args.w_mil:.2f} mil ({args.w_mil*MIL_TO_MM:.4f} mm), S={s_mil:.2f} mil, G={g_mil:.2f} mil")
            print(f"  Estimated Z = {out['z_ohm']:.2f} Ohm (target {args.target:.1f} Ohm, solver residual {residual_pct:+.2f}%)")
            if validity["warnings"]:
                print(f"  Model warnings: {'; '.join(validity['warnings'])}")
        return

    spacings = [args.s_mil] if args.s_mil is not None else ([5.0, 6.0, 7.0, 8.0] if spec["layers"] >= 4 else [5.0, 6.0, 8.0, 10.0])
    if args.kind == "single":
        spacings = [0.0]

    candidates = []
    for s in spacings:
        if args.kind == "diff" and s < spec["min_s_mil"]:
            continue
        candidates.append(solve_width_for_target(args.target, mode, args.kind, s, g_mil, spec["h_mm"], spec["t_mm"], spec["er"], spec["min_w_mil"]))

    def score(c):
        within_tol = abs(c["solver_residual_pct"]) <= args.tol_pct
        pen = 0.0 if within_tol else 100.0
        w_pen = 0.0 if 4.0 <= c["w_mil"] <= 12.0 else abs(c["w_mil"] - 8.0) * 0.5
        return abs(c["solver_residual_pct"]) + pen + w_pen

    best = min(candidates, key=score)
    status, reason, adjustments = classify_solution(best, args.tol_pct, mode, spec)
    parsed_pairs = [tuple(item.split(":")) for item in args.pairs.split(",") if item.count(":") == 2]

    out = {
        "status": status,
        "stackup": spec["desc"],
        "effective_params": effective_params,
        "param_sources": param_sources,
        "target_ohm": args.target,
        "tol_pct": args.tol_pct,
        "recommended": best,
        "candidates": candidates,
        "reason": reason,
        "suggested_adjustments": adjustments,
        "easyeda_js": None,
    }
    if args.emit_easyeda_js and status == "solved":
        out["easyeda_js"] = emit_easyeda_rule_js(
            best["w_mm"], best["s_mm"], args.tol_mil * MIL_TO_MM, parsed_pairs, allow_lower_min=args.allow_lower_min
        )

    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        print(f"=== {spec['desc']} | mode={mode} | target={args.target:.1f} Ohm ±{args.tol_pct:.1f}% ({args.kind}) | status={status} ===")
        print(f"  Effective: h={spec['h_mm']}mm, Er={spec['er']}, t={spec['t_mm']}mm | Ref: {spec['reference_layer']}")
        for c in candidates:
            mark = " <-- RECOMMENDED" if c is best else ""
            clamp_note = f" [CLAMPED:{c['clamped']}]" if c["clamped"] else ""
            print(
                f"  W={c['w_mil']:5.1f} mil ({c['w_mm']:.4f} mm) | S={c['s_mil']:4.1f} mil ({c['s_mm']:.4f} mm) "
                f"| G={c['g_mil']:4.1f} mil => Z={c['z_ohm']:6.2f} Ohm (residual {c['solver_residual_pct']:+.2f}%){clamp_note}{mark}"
            )
        if reason:
            print(f"  [!] {reason}")
            for adj in adjustments:
                print(f"      - {adj}")
        if out["easyeda_js"]:
            print("\n--- EasyEDA Pro V4 Bridge JS ---")
            print(out["easyeda_js"])

    if args.emit_easyeda_js and status != "solved":
        sys.exit(2)


if __name__ == "__main__":
    main()
