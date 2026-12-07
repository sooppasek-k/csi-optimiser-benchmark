"""
sens.py -- sensitivity of the published optimum designs to analysis/design settings that papers rarely report.

For each frame and published design, in ETABS 21 and SAP2000 25 (same model as bench_eval.py), evaluate under:
  V0 base        shear deformation neglected, no end offsets, linear analysis, Effective Length method (= papers)
  V1 shear       shear deformation included (program default)
  V2 rz05        automatic end offsets, rigid-zone factor 0.5
  V3 rz10        automatic end offsets, rigid-zone factor 1.0
  V4 pdelta      P-Delta nonlinear static case (G + W), Effective Length method
  V5 shear+pd    shear deformation included + P-Delta
  V6 dam         Direct Analysis Method (general 2nd order, tau-b) on the P-Delta case
Output: results/sens_<prog>.json, results/sens_table.csv, log in results/sens_log.txt
Usage:  python sens.py [etabs|sap] [D3 D10 D24]
"""
import csv, json, os, sys, time, traceback
import bench_eval as B
from frames import FRAMES, group_ids, nominal

OUT = B.OUT
B.LOG = os.path.join(OUT, "sens_log.txt")
log = B.log

VARIANTS = [
    ("V0_base",    dict(shear=False, rz=None, pd=False, dam=False)),
    ("V1_shear",   dict(shear=True,  rz=None, pd=False, dam=False)),
    ("V2_rz05",    dict(shear=False, rz=0.5,  pd=False, dam=False)),
    ("V3_rz10",    dict(shear=False, rz=1.0,  pd=False, dam=False)),
    ("V4_pdelta",  dict(shear=False, rz=None, pd=True,  dam=False)),
    ("V5_shear_pd", dict(shear=True, rz=None, pd=True,  dam=False)),
    ("V6_dam",     dict(shear=False, rz=None, pd=True,  dam=True)),
]


def add_pdelta_case(prog, m):
    """Nonlinear static case UPD = G + W with P-Delta, and combo UP = UPD."""
    try:
        NL = m.LoadCases.StaticNonlinear
        r1 = NL.SetCase("UPD")
        r2 = NL.SetLoads("UPD", 2, ["Load", "Load"], ["G", "W"], [1.0, 1.0])
        r3 = NL.SetGeometricNonlinearity("UPD", 1)
        m.RespCombo.Add("UP", 0)
        r4 = m.RespCombo.SetCaseList("UP", 0, "UPD", 1.0)
        log(f"  P-Delta case UPD: SetCase {r1}, SetLoads {r2 if isinstance(r2, int) else r2[-1]}, "
            f"GeomNL {r3}, combo {r4 if isinstance(r4, int) else r4[-1]}")
        return True
    except Exception as e:  # noqa
        log(f"  P-Delta case could not be created: {e!r}")
        return False


def apply_variant(prog, m, members, v):
    m.SetModelIsLocked(False)
    mod = [1, 1, 1, 1, 1, 1, 1, 1] if v["shear"] else [1, 0, 0, 1, 1, 1, 1, 1]
    for nm, *_ in members:
        m.FrameObj.SetModifiers(nm, mod, 0)
        m.FrameObj.SetEndLengthOffset(nm, False, 0.0, 0.0, 0.0)   # explicit offsets are set per design in evaluate()
    combo = "UP" if v["pd"] else "U"
    for c in ("U", "UP"):
        try:
            m.DesignSteel.SetComboStrength(c, c == combo)
        except Exception:
            pass
    if prog == "sap":
        P = m.DesignSteel.AISC360_16
        if v["dam"]:
            prefs = ((27, 1), (28, 1), (29, 1))   # Direct Analysis, general 2nd order, tau-b variable
        else:
            prefs = ((27, 2), (28, 2), (29, 3))   # Effective Length, amplified 1st order, no modification
        for item, val in prefs:
            B.first_ok(f"pref {item}", [lambda item=item, val=val: P.SetPreference(item, val)], quiet=True)
        got = {i: P.GetPreference(i, 0)[0] for i in (27, 28, 29)}
    else:
        if v["dam"]:
            u = {"AnalMethod": "Direct Analysis", "SOM": "General 2nd Order", "SRedMethod": "Tau-b Variable"}
        else:
            u = {"AnalMethod": "Effective Length", "SOM": "Amplified 1st Order", "SRedMethod": "No Modification"}
        B.edit_table(m, "Steel Frame Design Preferences - AISC 360-16", None, {"*": u}, "prefs")
        got = u
    off = m.FrameObj.GetEndLengthOffset(members[0][0], False, 0, 0, 0)
    log(f"   variant applied: modifiers {list(m.FrameObj.GetModifiers(members[0][0], [])[0])[:3]}, "
        f"offset auto={off[0]} rz={off[3]}, combo {combo}, prefs {got}")
    return combo


DEPTH = {}


def depth_ft(m, sec):
    if sec not in DEPTH:
        pn = B.PROPNAME[sec]
        r = m.PropFrame.GetISection(pn, "", "", 0, 0, 0, 0, 0, 0, 0, "", "")
        DEPTH[sec] = float(r[2])
    return DEPTH[sec]


def set_offsets(m, key, members, design, rz):
    """Explicit end offsets = half depth of the connecting member (column face / beam face), rigid-zone factor rz."""
    F = FRAMES[key]
    gids = group_ids(F)
    sec = {nm: design[gids.index(g)] for nm, kind, g, L, st in members}
    col, beam = {}, {}
    for nm, kind, g, L, st in members:
        a, b = nm[1:].split("_")
        (col if kind == "col" else beam)[(int(a), int(b))] = nm
    out = []
    for nm, kind, g, L, st in members:
        a, b = (int(x) for x in nm[1:].split("_"))
        if kind == "col":
            hb = [depth_ft(m, sec[beam[(a, j)]]) / 2 for j in (b - 1, b) if (a, j) in beam]
            hb0 = [depth_ft(m, sec[beam[(a - 1, j)]]) / 2 for j in (b - 1, b) if (a - 1, j) in beam]
            l1, l2 = (max(hb0) if hb0 else 0.0), (max(hb) if hb else 0.0)
        else:
            l1 = depth_ft(m, sec[col[(a, b)]]) / 2
            l2 = depth_ft(m, sec[col[(a, b + 1)]]) / 2
        m.FrameObj.SetEndLengthOffset(nm, False, l1, l2, rz)
        out.append((nm, l1, l2))
    return out


def evaluate(prog, m, key, members, left, design, combo, rz=None):
    F = FRAMES[key]
    gids = group_ids(F)
    m.SetModelIsLocked(False)
    for nm, kind, g, L, st in members:
        m.FrameObj.SetSection(nm, B.PROPNAME[design[gids.index(g)]], 0)
    if rz is not None:
        o = set_offsets(m, key, members, design, rz)
        chk = m.FrameObj.GetEndLengthOffset(o[-1][0], False, 0, 0, 0)
        log(f"    offsets set: {o[-1][0]} L1 {o[-1][1]*12:.2f} in, L2 {o[-1][2]*12:.2f} in; read back {[round(x, 3) if isinstance(x, float) else x for x in chk]}")
    weight = sum(nominal(design[gids.index(g)]) * L for nm, kind, g, L, st in members)
    ret = m.Analyze.RunAnalysis()
    S = m.Results.Setup
    S.DeselectAllCasesAndCombosForOutput()
    S.SetComboSelectedForOutput(combo)
    ux = [0.0]
    for st in range(1, len(F["heights"]) + 1):
        r = m.Results.JointDispl(left[st], 0, 0, [], [], [], [], [], [], [], [], [], [], [])
        ux.append(r[6][0] if r[0] else float("nan"))
    drifts = [abs(ux[i] - ux[i - 1]) / F["heights"][i - 1] for i in range(1, len(ux))]
    m.DesignSteel.StartDesign()
    r = B.first_ok("GetSummaryResults", [
        lambda: m.DesignSteel.GetSummaryResults("All", 0, [], [], [], [], [], [], [], 1),
        lambda: m.DesignSteel.GetSummaryResults("ALL", 0, [], [], [], [], [], [], [], 1)])
    ratios, errs = [], set()
    if r:
        ratios = list(r[2][:r[0]])
        for i in range(r[0]):
            if r[6][i]:
                errs.add(r[6][i])
    dmax = max(drifts)
    res = dict(analysis_ret=ret, weight_lb=weight, ratio_max=max(ratios) if ratios else None,
               drift_max=dmax, drift_ratio_to_limit=(dmax / F["drift_limit"]) if F["drift_limit"] else None,
               roof_ux_in=ux[-1] * 12, messages=sorted(errs)[:5])
    log(f"    ret {ret} | ratio {res['ratio_max'] if res['ratio_max'] is None else round(res['ratio_max'], 3)} | "
        f"drift/limit {res['drift_ratio_to_limit'] if res['drift_ratio_to_limit'] is None else round(res['drift_ratio_to_limit'], 3)}"
        f" | roof {ux[-1] * 12:.3f} in | {sorted(errs)[:2]}")
    return res


ONLY = None
TAG = ""


def run(prog, keys):
    log(f"===== SENSITIVITY {prog.upper()} =====")
    o = B.connect(prog)
    m = o.SapModel
    R = {}
    try:
        for key in keys:
            F = FRAMES[key]
            log(f"--- {key}")
            try:
                members, left, z = B.build(prog, m, key)
                B.design_settings(prog, m, key, members)
                pd_ok = add_pdelta_case(prog, m)
                m.File.Save(os.path.join(OUT, f"sens_{key}_{prog}" + (".EDB" if prog == "etabs" else ".sdb")))
                R[key] = {}
                for vname, v in VARIANTS:
                    if ONLY and vname not in ONLY:
                        continue
                    if v["pd"] and not pd_ok:
                        continue
                    log(f"  {vname}")
                    try:
                        combo = apply_variant(prog, m, members, v)
                    except Exception:
                        log("   variant ERROR\n" + traceback.format_exc())
                        continue
                    R[key][vname] = {}
                    for dname, d in F["designs"].items():
                        try:
                            R[key][vname][dname] = evaluate(prog, m, key, members, left, d, combo, v["rz"])
                        except Exception:
                            log(f"   {dname} ERROR\n" + traceback.format_exc())
                with open(os.path.join(OUT, f"sens{TAG}_{prog}.json"), "w", encoding="utf-8") as fh:
                    json.dump(R, fh, indent=1)
            except Exception:
                log("  ERROR\n" + traceback.format_exc())
    finally:
        try:
            o.ApplicationExit(False)
        except Exception:
            pass


def table():
    rows = []
    for prog, tag in [(p_, t_) for p_ in ("etabs", "sap") for t_ in ("", "_rz")]:
        p = os.path.join(OUT, f"sens{tag}_{prog}.json")
        if not os.path.exists(p):
            continue
        R = json.load(open(p, encoding="utf-8"))
        for key, V in R.items():
            for vname, D in V.items():
                if tag == "" and vname.startswith(("V2", "V3")):
                    continue   # first run set no rigid zone (superseded by the _rz run)
                for dname, r in D.items():
                    rows.append([prog + tag, key, dname, vname, r.get("weight_lb"), r.get("ratio_max"),
                                 r.get("drift_ratio_to_limit"), r.get("roof_ux_in"), r.get("analysis_ret")])
    with open(os.path.join(OUT, "sens_table.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["program", "frame", "design", "variant", "weight_lb", "ratio_max", "drift_to_limit", "roof_in", "ret"])
        w.writerows(rows)
    log(f"sens_table.csv: {len(rows)} rows")


if __name__ == "__main__":
    args = sys.argv[1:]
    if "rz" in args:
        ONLY, TAG = ("V0_base", "V2_rz05", "V3_rz10"), "_rz"
        B.LOG = os.path.join(OUT, "sens_rz_log.txt")
    progs = [a for a in args if a in ("etabs", "sap")] or ["sap", "etabs"]
    keys = [a for a in args if a in FRAMES] or list(FRAMES)
    for p in progs:
        run(p, keys)
    table()
    sys.stdout.flush()
    os._exit(0)
