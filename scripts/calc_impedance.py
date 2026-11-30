#!/usr/bin/env python3
"""
JLCPCB / EasyEDA Pro V4 PCB Impedance Calculator & Rule Generator
-----------------------------------------------------------------
Zero-dependency Python 3 tool for calculating single-ended (Z0) and
differential (Zdiff) impedance on 2-layer and 4/6-layer JLCPCB stackups
(Edge-Coupled Microstrip and Edge-Coupled CPWG), solving trace width (W)
and spacing (S) for target impedance (e.g. 100 Ohm MIPI, 90 Ohm USB, 50 Ohm SE),
and emitting ready-to-run EasyEDA Pro V4 API JavaScript to configure
differential pairs and DRC rules automatically.
"""

import argparse
import json
import math
import sys

MIL_TO_MM = 0.0254
MM_TO_MIL = 1.0 / MIL_TO_MM
ETA0 = 376.730313668  # Free-space wave impedance (Ohms)

# Standard JLCPCB stackup presets (outer signal layer L1 -> adjacent reference plane)
# Dielectric heights (h_mm), effective Er around ~1 GHz, outer copper thickness (t_mm),
# and JLCPCB fab minimums (min_w_mil, min_s_mil).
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

    # K(k) = pi / (2 * agm(1, kp)), K'(k) = K(kp) = pi / (2 * agm(1, k))
    return agm(1.0, k) / agm(1.0, kp)


def microstrip_single_ended(w: float, h: float, t: float, er: float, soldermask: bool = True):
    """
    Hammerstad-Jensen single-ended microstrip impedance with finite copper
    thickness and optional LPI solder mask (~0.02mm, Er~3.8) loading correction.
    All dimensions in mm. Returns (Z0, ereff).
    """
    u = max(w / h, 1e-6)
    # Effective width increment for finite strip thickness (Hammerstad-Jensen)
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

    # Solder mask loading (typical ~20um LPI mask over copper, Er ~ 3.8)
    if soldermask:
        t_sm = 0.02
        er_sm = 3.8
        sm_factor = 1.0 - math.exp(-1.55 * t_sm / max(h, 0.05))
        ereff = ereff + (er_sm - 1.0) * 0.22 * sm_factor

    f_u = 6.0 + (2.0 * math.pi - 6.0) * math.exp(-((30.666 / u_eff) ** 0.7528))
    z0_air = (ETA0 / (2.0 * math.pi)) * math.log(f_u / u_eff + math.sqrt(1.0 + (2.0 / u_eff) ** 2))
    z0 = z0_air / math.sqrt(ereff)
    return z0, ereff


def microstrip_differential(w: float, s: float, h: float, t: float, er: float, soldermask: bool = True):
    """
    Edge-coupled microstrip differential impedance using Kirschning-Jansen
    even/odd-mode coupling formulation (accurate to ~2-4% vs 2D BEM solvers).
    All dimensions in mm. Returns dict with z_diff, z_odd, z_even, z0_se.
    """
    z0, ereff = microstrip_single_ended(w, h, t, er, soldermask=soldermask)
    u = max(w / h, 1e-6)
    g = max(s / h, 1e-6)

    # Kirschning-Jansen even-mode effective permittivity
    v = u * (20.0 + g * g) / (10.0 + g * g) + g * math.exp(-g)
    ae = 1.0 + (1.0 / 49.0) * math.log((v**4 + (v / 52.0) ** 2) / (v**4 + 0.432)) + (1.0 / 18.7) * math.log(
        1.0 + (v / 18.1) ** 3
    )
    be = 0.564 * ((er - 0.9) / (er + 3.0)) ** 0.053
    er_even = 0.5 * (er + 1.0) + 0.5 * (er - 1.0) * (1.0 + 10.0 / v) ** (-ae * be)

    # Kirschning-Jansen odd-mode effective permittivity
    ao = 0.7287 * (ereff - 0.5 * (er + 1.0)) * (1.0 - math.exp(-0.179 * u))
    bo = 0.747 * er / (0.15 + er)
    co = bo - (bo - 0.207) * math.exp(-0.414 * u)
    do = 0.593 + 0.694 * math.exp(-0.562 * u)
    er_odd = (0.5 * (er + 1.0) + ao - ereff) * math.exp(-co * (g**do)) + ereff

    if soldermask:
        t_sm = 0.02
        sm_delta = (3.8 - 1.0) * 0.22 * (1.0 - math.exp(-1.55 * t_sm / max(h, 0.05)))
        er_even += sm_delta * 0.85
        er_odd += sm_delta * 1.15

    # Kirschning-Jansen static even/odd impedance factors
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

    # Extra copper sidewall capacitance between closely spaced odd-mode traces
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
    """
    Single-ended Coplanar Waveguide with Ground (CPWG) via conformal mapping
    (Wadell / Ghione-Naldi elliptic integral model) with copper thickness & solder mask.
    """
    a = w
    b = w + 2.0 * g_cpw
    k0 = a / b
    k1 = math.tanh(math.pi * a / (4.0 * h)) / math.tanh(math.pi * b / (4.0 * h))

    r0 = agm_elliptic_k_ratio(k0)
    r1 = agm_elliptic_k_ratio(k1)

    # Sidewall air/mask capacitance contribution from copper thickness t
    c_side_ratio = (t / max(g_cpw, 1e-6)) * 0.5 if t > 0 else 0.0
    r0_eff = r0 + c_side_ratio

    ereff = (1.0 + er * (r1 / r0_eff)) / (1.0 + (r1 / r0_eff))
    if soldermask:
        t_sm = 0.02
        er_sm = 3.8
        sm_w = 1.0 - math.exp(-1.5 * t_sm / max(g_cpw, 0.05))
        ereff += (er_sm - 1.0) * 0.18 * sm_w

    z0 = (ETA0 / (2.0 * math.sqrt(ereff))) / (r0_eff + r1)
    return z0, ereff


def cpwg_differential(w: float, s: float, g_cpw: float, h: float, t: float, er: float, soldermask: bool = True):
    """
    Edge-coupled Differential CPWG (top coplanar GND at distance g_cpw + bottom GND at distance h).
    Combines coupled microstrip odd-mode admittance with strictly monotonic outer coplanar-slot
    admittance (conformal mapping K(k0)/K'(k0) + copper sidewall capacitance).
    Guarantees strict monotonicity in W, S, G, and H, and exact convergence to microstrip as G -> inf.
    """
    ms = microstrip_differential(w, s, h, t, er, soldermask=soldermask)
    z0_cpw, er_cpw = cpwg_single_ended(w, g_cpw, h, t, er, soldermask=soldermask)

    k0 = w / (w + 2.0 * g_cpw)
    r0 = agm_elliptic_k_ratio(k0)
    r_side = (t / max(g_cpw, 1e-6)) * 0.5 if t > 0 else 0.0
    er_top = 1.0 + (2.8 * (1.0 - math.exp(-1.5 * 0.02 / max(g_cpw, 0.05))) * 0.35 if soldermask else 0.0)
    er_slot = 0.5 * (er_top + er)

    # Outer coplanar-ground shunt admittance on one side of each differential trace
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

    # Impedance decreases monotonically with width W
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

    # Round to practical 0.1 mil resolution
    best_w_rounded = round(best_w, 1)
    best_w_rounded = max(min_w_mil, best_w_rounded)
    res = eval_impedance(mode, kind, best_w_rounded, s_mil, g_mil, h_mm, t_mm, er)
    err_pct = (res["primary"] - target_ohm) / target_ohm * 100.0
    return {
        "w_mil": best_w_rounded,
        "w_mm": round(best_w_rounded * MIL_TO_MM, 4),
        "s_mil": round(s_mil, 1),
        "s_mm": round(s_mil * MIL_TO_MM, 4),
        "g_mil": round(g_mil, 1),
        "g_mm": round(g_mil * MIL_TO_MM, 4),
        "z_ohm": round(res["primary"], 2),
        "err_pct": round(err_pct, 2),
        "clamped": clamped,
        "details": {k: round(v, 2) for k, v in res.items() if k != "primary"},
    }


def parse_easyeda_stackup_json(path: str):
    """
    Extract L1-to-L2 dielectric height (h_mm), outer copper thickness (t_mm),
    and Er from JSON dumped by eda.pcb_Layer.getCurrentPhysicalStackingConfiguration().
    """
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
    }


def emit_easyeda_rule_js(w_mm: float, s_mm: float, tol_mm: float, pairs: list):
    """
    Generate ready-to-execute EasyEDA Pro V4 Bridge JS that creates differential
    pairs and updates Physics -> Differential Pair rule width, spacing & skew tolerance.
    """
    lines = [
        "const pairs = " + json.dumps(pairs, ensure_ascii=False) + ";",
        "const existing = await eda.pcb_Drc.getAllDifferentialPairs();",
        "const existingNames = new Set(Array.isArray(existing) ? existing.map(p => p.name || p.differentialPairName) : Object.keys(existing || {}));",
        "for (const [name, netP, netN] of pairs) {",
        "  if (!existingNames.has(name)) await eda.pcb_Drc.createDifferentialPair(name, netP, netN);",
        "}",
        "const ruleWrap = await eda.pcb_Drc.getCurrentRuleConfiguration();",
        "const cfg = ruleWrap.config;",
        "const dp = cfg?.Physics?.['Differential Pair']?.differentialPair?.form;",
        "if (dp) {",
        f"  const w = {w_mm:.4f}, s = {s_mm:.4f}, tol = {tol_mm:.4f};",
        "  if (dp.strokeWidthTables?.data?.['1']) {",
        "    dp.strokeWidthTables.data['1'].defaultValue = w;",
        "    dp.strokeWidthTables.data['1'].minValue = Math.min(dp.strokeWidthTables.data['1'].minValue ?? w, w);",
        "  }",
        "  if (dp.diffPairSpacingTables?.data?.['1']) {",
        "    dp.diffPairSpacingTables.data['1'].defaultValue = s;",
        "    dp.diffPairSpacingTables.data['1'].minValue = Math.min(dp.diffPairSpacingTables.data['1'].minValue ?? s, s);",
        "  }",
        "  dp.differentailPairLenTolerMax = tol;",
        "  await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);",
        "}",
        "await eda.pcb_Document.save();",
        "return { appliedWidthMm: " + f"{w_mm:.4f}" + ", appliedSpacingMm: " + f"{s_mm:.4f}" + ", appliedTolMm: " + f"{tol_mm:.4f}" + ", pairsCount: pairs.length };",
    ]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description="JLCPCB / EasyEDA Pro V4 Impedance Solver & Rule Generator")
    p.add_argument("--stackup", choices=sorted(JLCPCB_PRESETS.keys()), default="jlc-4l-3313", help="JLCPCB stackup preset")
    p.add_argument("--stackup-json", help="Path to JSON saved from eda.pcb_Layer.getCurrentPhysicalStackingConfiguration()")
    p.add_argument("--h-mm", type=float, help="Override L1-L2 dielectric height (mm)")
    p.add_argument("--er", type=float, help="Override dielectric constant Er")
    p.add_argument("--t-oz", type=float, help="Override outer copper weight in oz (1oz=0.035mm)")
    p.add_argument("--mode", choices=["microstrip", "cpwg"], help="Transmission line geometry")
    p.add_argument("--kind", choices=["diff", "single"], default="diff", help="Differential or single-ended")
    p.add_argument("--target", type=float, default=100.0, help="Target impedance in Ohms (e.g. 100 MIPI, 90 USB, 50 SE)")
    p.add_argument("--w-mil", type=float, help="If set, run forward calculation for this trace width (mil)")
    p.add_argument("--s-mil", type=float, help="Intra-pair spacing S (mil); if omitted in solver mode, sweeps standard spacings")
    p.add_argument("--g-mil", type=float, help="Coplanar ground gap G (mil) for CPWG mode")
    p.add_argument("--tol-mil", type=float, default=5.0, help="Max intra-pair length skew tolerance (mil) for EasyEDA rule")
    p.add_argument("--pairs", default="MIPI_CLK:MIPI_CLKP:MIPI_CLKN,MIPI_D0:MIPI_D0P:MIPI_D0N,MIPI_D1:MIPI_D1P:MIPI_D1N",
                   help="Comma-separated Name:NetP:NetN entries for --emit-easyeda-js")
    p.add_argument("--emit-easyeda-js", action="store_true", help="Print ready-to-run EasyEDA Pro V4 Bridge JS snippet")
    p.add_argument("--json", action="store_true", help="Output result as JSON")
    args = p.parse_args()

    spec = parse_easyeda_stackup_json(args.stackup_json) if args.stackup_json else dict(JLCPCB_PRESETS[args.stackup])
    if args.h_mm is not None:
        spec["h_mm"] = args.h_mm
    if args.er is not None:
        spec["er"] = args.er
    if args.t_oz is not None:
        spec["t_mm"] = args.t_oz * 0.035

    mode = args.mode or spec["default_mode"]
    g_mil = args.g_mil if args.g_mil is not None else spec["default_g_mil"]

    if args.w_mil is not None:
        s_mil = args.s_mil if args.s_mil is not None else 6.0
        res = eval_impedance(mode, args.kind, args.w_mil, s_mil, g_mil, spec["h_mm"], spec["t_mm"], spec["er"])
        err_pct = (res["primary"] - args.target) / args.target * 100.0
        out = {
            "stackup": spec["desc"],
            "mode": mode,
            "kind": args.kind,
            "target_ohm": args.target,
            "w_mil": args.w_mil,
            "s_mil": s_mil,
            "g_mil": g_mil,
            "z_ohm": round(res["primary"], 2),
            "err_pct": round(err_pct, 2),
            "details": {k: round(v, 2) for k, v in res.items() if k != "primary"},
        }
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            print(f"[{spec['desc']}] mode={mode} ({args.kind})")
            print(f"  W={args.w_mil:.2f} mil ({args.w_mil*MIL_TO_MM:.4f} mm), S={s_mil:.2f} mil, G={g_mil:.2f} mil")
            print(f"  Calculated Z = {out['z_ohm']:.2f} Ohm (target {args.target:.1f} Ohm, err {err_pct:+.2f}%)")
            print(f"  Details: {out['details']}")
        return

    # Inverse solver: either for a single S or sweep practical S values
    spacings = [args.s_mil] if args.s_mil is not None else ([5.0, 6.0, 7.0, 8.0] if spec["layers"] >= 4 else [5.0, 6.0, 8.0, 10.0])
    if args.kind == "single":
        spacings = [0.0]

    candidates = []
    for s in spacings:
        if args.kind == "diff" and s < spec["min_s_mil"]:
            continue
        c = solve_width_for_target(args.target, mode, args.kind, s, g_mil, spec["h_mm"], spec["t_mm"], spec["er"], spec["min_w_mil"])
        candidates.append(c)

    # Pick best candidate (smallest |err_pct|, preferring unclamped and practical 4.5~10 mil width)
    def score(c):
        pen = 50.0 if c["clamped"] else 0.0
        w_pen = 0.0 if 4.0 <= c["w_mil"] <= 12.0 else abs(c["w_mil"] - 8.0) * 0.5
        return abs(c["err_pct"]) + pen + w_pen

    best = min(candidates, key=score)
    parsed_pairs = [tuple(item.split(":")) for item in args.pairs.split(",") if item.count(":") == 2]

    out = {
        "stackup": spec["desc"],
        "mode": mode,
        "kind": args.kind,
        "target_ohm": args.target,
        "recommended": best,
        "candidates": candidates,
    }
    if args.emit_easyeda_js:
        out["easyeda_js"] = emit_easyeda_rule_js(best["w_mm"], best["s_mm"], args.tol_mil * MIL_TO_MM, parsed_pairs)

    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        print(f"=== {spec['desc']} | mode={mode} | target={args.target:.1f} Ohm ({args.kind}) ===")
        for c in candidates:
            mark = " <-- RECOMMENDED" if c is best else ""
            clamp_note = f" [CLAMPED:{c['clamped']}]" if c["clamped"] else ""
            print(
                f"  W={c['w_mil']:5.1f} mil ({c['w_mm']:.4f} mm) | S={c['s_mil']:4.1f} mil ({c['s_mm']:.4f} mm) "
                f"| G={c['g_mil']:4.1f} mil => Z={c['z_ohm']:6.2f} Ohm ({c['err_pct']:+.2f}%){clamp_note}{mark}"
            )
        if args.emit_easyeda_js:
            print("\n--- EasyEDA Pro V4 Bridge JS ---")
            print(out["easyeda_js"])


if __name__ == "__main__":
    main()
