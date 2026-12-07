"""
parity.py -- step 2 of the review benchmark: build the SAME steel frame in ETABS 21 and SAP2000 25 through the OAPI,
run the same load cases and the AISC 360-16 steel design, and compare the results of the two programs.

Nothing is optimised here. The test frame is our own (not a building from Paper 3); it only checks that both
programs, driven by the same script, see the same structure before any optimiser is run.

Usage:  python parity.py            (runs ETABS, then SAP2000)
        python parity.py etabs      (one program only)
Output: results/parity_<program>.json, results/parity_compare.txt, results/parity_log.txt
"""
import json, math, os, sys, time, traceback
import comtypes.client

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results")
os.makedirs(OUT, exist_ok=True)
LOG = os.path.join(OUT, "parity_log.txt")


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


# ---------------------------------------------------------------- test frame (kN, m)
FRAME = dict(ns=3, nx=2, ny=2, span=6.0, h1=4.0, ht=3.5,
             col="W14X90", beam="W18X50",
             dead=15.0, live=7.5,                 # beam UDL, kN/m (in addition to self weight)
             wind=[40.0, 40.0, 20.0])             # total lateral force per floor in +X, kN (floors 1..3)
COMBOS = {"C1": {"DL": 1.4},
          "C2": {"DL": 1.2, "LL": 1.6},
          "C3": {"DL": 1.2, "LL": 1.0, "WX": 1.0},
          "C4": {"DL": 0.9, "WX": 1.0}}
DB_FILES = ["AISC16.xml", "AISC15.xml", "AISC14.xml", "AISC.xml", "AISC13.xml"]


def connect(prog):
    if prog == "etabs":
        h = comtypes.client.CreateObject("ETABSv1.Helper")
        h = h.QueryInterface(comtypes.gen.ETABSv1.cHelper)
        o = h.CreateObjectProgID("CSI.ETABS.API.ETABSObject")
    else:
        h = comtypes.client.CreateObject("SAP2000v1.Helper")
        h = h.QueryInterface(comtypes.gen.SAP2000v1.cHelper)
        o = h.CreateObjectProgID("CSI.SAP2000.API.SapObject")
    o.ApplicationStart()
    time.sleep(5)
    return o


def first_ok(label, calls):
    """Try several call variants (the two APIs differ in a few signatures); return the first result with ret 0."""
    last = None
    for f in calls:
        try:
            r = f()
            ret = r if isinstance(r, int) else (r[-1] if isinstance(r, (list, tuple)) and r else 0)
            if ret == 0:
                return r
            last = f"ret {ret}"
        except Exception as e:  # noqa
            last = repr(e)
    log(f"  {label}: all variants failed ({last})")
    return None


def build(prog, m):
    F = FRAME
    m.InitializeNewModel(6)                                   # kN, m, C
    if prog == "etabs":
        r = m.File.NewGridOnly(F["ns"], F["ht"], F["h1"], F["nx"] + 1, F["ny"] + 1, F["span"], F["span"])
    else:
        r = m.File.NewBlank()
    log(f"  new model ret {r}")
    m.SetPresentUnits(6)

    # material: ASTM A992 Gr 50 from the program's own material library, same call in both programs
    mat = first_ok("AddMaterial", [
        lambda: m.PropMaterial.AddMaterial("", 1, "United States", "ASTM A992", "Grade 50", "PA992"),
        lambda: m.PropMaterial.AddMaterial("PA992", 1, "United States", "ASTM A992", "Grade 50", "PA992")])
    matname = "PA992"
    if mat is None:
        names = list(m.PropMaterial.GetNameList(0, [])[1])
        matname = next((n for n in names if "992" in n), names[0])
    log(f"  steel material {matname}")
    props = m.PropMaterial.GetMPIsotropic(matname, 0, 0, 0, 0)
    log(f"  E, nu, alpha, G = {list(props[:4])}")

    # sections imported from the same AISC database file in both programs, under our own names
    db_used = None
    for sec in (F["col"], F["beam"]):
        for db in DB_FILES:
            try:
                if m.PropFrame.ImportProp("P" + sec, matname, db, sec) == 0:
                    db_used = db
                    break
            except Exception:
                pass
        else:
            raise RuntimeError(f"could not import {sec} from {DB_FILES}")
    log(f"  sections imported from {db_used}")
    for s in ("P" + F["col"], "P" + F["beam"]):
        sp = m.PropFrame.GetSectProps(s, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        log(f"  {s}: A {sp[0]:.6f} As2 {sp[1]:.6f} As3 {sp[2]:.6f} J {sp[3]:.3e} I22 {sp[4]:.3e} I33 {sp[5]:.3e}")

    # geometry
    z = [0.0] + [F["h1"] + F["ht"] * i for i in range(F["ns"])]
    xs = [F["span"] * i for i in range(F["nx"] + 1)]
    ys = [F["span"] * j for j in range(F["ny"] + 1)]
    cols, beams = [], []
    for k in range(1, F["ns"] + 1):
        for x in xs:
            for y in ys:
                f = m.FrameObj.AddByCoord(x, y, z[k - 1], x, y, z[k], "", "P" + F["col"], f"C{k}_{x:g}_{y:g}", "Global")[0]
                cols.append(f)
                if k == 1:
                    m.PointObj.SetRestraint(m.FrameObj.GetPoints(f, "", "")[0], [True] * 6)
        for y in ys:
            for i in range(F["nx"]):
                beams.append(m.FrameObj.AddByCoord(xs[i], y, z[k], xs[i + 1], y, z[k], "", "P" + F["beam"],
                                                   f"BX{k}_{i}_{y:g}", "Global")[0])
        for x in xs:
            for j in range(F["ny"]):
                beams.append(m.FrameObj.AddByCoord(x, ys[j], z[k], x, ys[j + 1], z[k], "", "P" + F["beam"],
                                                   f"BY{k}_{x:g}_{j}", "Global")[0])
    log(f"  {len(cols)} columns, {len(beams)} beams")
    # no rigid end zones in either program (ETABS sets automatic end offsets by default)
    for f in cols + beams:
        try:
            m.FrameObj.SetEndLengthOffset(f, False, 0.0, 0.0, 0.0)
        except Exception:
            pass

    # load patterns: DL with self weight, LL, WX; same names in both programs
    m.LoadPatterns.Add("DL", 1, 1.0, True)
    m.LoadPatterns.Add("LL", 3, 0.0, True)
    m.LoadPatterns.Add("WX", 6, 0.0, True)
    for p in list(m.LoadPatterns.GetNameList(0, [])[1]):     # program defaults must not add self weight twice
        if p not in ("DL", "LL", "WX"):
            m.LoadPatterns.SetSelfWTMultiplier(p, 0.0)
    for f in beams:
        m.FrameObj.SetLoadDistributed(f, "DL", 1, 10, 0, 1, F["dead"], F["dead"], "Global", True, True)
        m.FrameObj.SetLoadDistributed(f, "LL", 1, 10, 0, 1, F["live"], F["live"], "Global", True, True)
    floor_pts = {}
    for f in cols:
        p2 = m.FrameObj.GetPoints(f, "", "")[1]
        zc = round(m.PointObj.GetCoordCartesian(p2, 0, 0, 0)[2], 3)
        floor_pts.setdefault(zc, []).append(p2)
    zs = sorted(floor_pts)
    for zc, Fx in zip(zs, F["wind"]):
        for p in floor_pts[zc]:
            m.PointObj.SetLoadForce(p, "WX", [Fx / len(floor_pts[zc]), 0, 0, 0, 0, 0], True, "Global")
    for c, terms in COMBOS.items():
        m.RespCombo.Add(c, 0)
        for case, sf in terms.items():
            m.RespCombo.SetCaseList(c, 0, case, sf)
    roof = [p for p in floor_pts[zs[-1]]]
    return cols, beams, roof, zs, floor_pts


def results(prog, m, cols, beams, roof, zs, floor_pts):
    R = {"program": prog}
    S = m.Results.Setup
    # base reactions per load case
    R["base"] = {}
    for case in ("DL", "LL", "WX"):
        S.DeselectAllCasesAndCombosForOutput(); S.SetCaseSelectedForOutput(case)
        r = m.Results.BaseReact(0, [], [], [], [], [], [], [], [], [], 0, 0, 0)
        R["base"][case] = {"Fx": r[4][0], "Fz": r[6][0], "My": r[8][0]}
    # roof and floor displacements under WX (mean over the floor's joints)
    S.DeselectAllCasesAndCombosForOutput(); S.SetCaseSelectedForOutput("WX")
    R["ux_WX"] = {}
    for zc in zs:
        vals = [m.Results.JointDispl(p, 0, 0, [], [], [], [], [], [], [], [], [], [], [])[6][0] for p in floor_pts[zc]]
        R["ux_WX"][str(zc)] = sum(vals) / len(vals)
    # end moments of the first-storey corner column and a first-floor beam under C3
    S.DeselectAllCasesAndCombosForOutput(); S.SetComboSelectedForOutput("C3")
    R["forces_C3"] = {}
    for f in (cols[0], beams[0]):
        r = m.Results.FrameForce(f, 0, 0, [], [], [], [], [], [], [], [], [], [], [], [], [])
        R["forces_C3"][f] = {"P": [min(r[8]), max(r[8])], "M3": [min(r[13]), max(r[13])], "V2": [min(r[9]), max(r[9])]}
    return R


def design(prog, m, cols, beams):
    D = {}
    ok = first_ok("SetCode", [lambda: m.DesignSteel.SetCode("AISC 360-16"), lambda: m.DesignSteel.SetCode("AISC360-16")])
    log(f"  design code set: {ok is not None}; code now {m.DesignSteel.GetCode('')}")
    for item, label in ((1, "framing type"),):
        try:
            v = m.DesignSteel.AISC360_16.GetPreference(item, 0)
            log(f"  preference {label}: {list(v)}")
        except Exception as e:
            log(f"  preference {label}: n/a ({e!r})")
    for c in COMBOS:
        first_ok(f"SetComboStrength {c}", [lambda c=c: m.DesignSteel.SetComboStrength(c, True)])
    m.DesignSteel.StartDesign()
    r = first_ok("GetSummaryResults", [
        lambda: m.DesignSteel.GetSummaryResults("All", 0, [], [], [], [], [], [], [], 1),
        lambda: m.DesignSteel.GetSummaryResults("All", 0, [], [], [], [], [], [], [], [], 1),
        lambda: m.DesignSteel.GetSummaryResults("ALL", 0, [], [], [], [], [], [], [], 1)])
    if r is None:
        return D
    n = r[0]
    for i in range(n):
        D[r[1][i]] = {"ratio": r[2][i], "type": r[3][i], "combo": r[5][i]}
    log(f"  design ratios read for {n} members; max {max(v['ratio'] for v in D.values()):.3f}")
    return D


def run(prog):
    log(f"===== {prog.upper()} =====")
    o = connect(prog)
    m = o.SapModel
    try:
        cols, beams, roof, zs, floor_pts = build(prog, m)
        path = os.path.join(OUT, f"parity_{prog}" + (".EDB" if prog == "etabs" else ".sdb"))
        m.File.Save(path)
        ret = m.Analyze.RunAnalysis()
        log(f"  RunAnalysis ret {ret}")
        R = results(prog, m, cols, beams, roof, zs, floor_pts)
        R["design"] = design(prog, m, cols, beams)
        with open(os.path.join(OUT, f"parity_{prog}.json"), "w", encoding="utf-8") as fh:
            json.dump(R, fh, indent=1)
        log(f"  saved parity_{prog}.json")
    except Exception:
        log("  ERROR\n" + traceback.format_exc())
    finally:
        try:
            o.ApplicationExit(False)
        except Exception:
            pass


def compare():
    try:
        E = json.load(open(os.path.join(OUT, "parity_etabs.json"), encoding="utf-8"))
        S = json.load(open(os.path.join(OUT, "parity_sap.json"), encoding="utf-8"))
    except FileNotFoundError:
        log("compare: one of the result files is missing")
        return
    lines = ["quantity | ETABS | SAP2000 | diff %"]
    def row(name, a, b):
        d = (b - a) / abs(a) * 100 if abs(a) > 1e-9 else float("nan")
        lines.append(f"{name} | {a:.5g} | {b:.5g} | {d:+.2f}")
    for case in E["base"]:
        for k in ("Fx", "Fz", "My"):
            row(f"base {k} {case}", E["base"][case][k], S["base"][case][k])
    for z in E["ux_WX"]:
        row(f"ux WX z={z}", E["ux_WX"][z], S["ux_WX"].get(z, float("nan")))
    for f in E["forces_C3"]:
        for k in ("P", "M3", "V2"):
            row(f"{f} {k} max|.|", max(map(abs, E["forces_C3"][f][k])), max(map(abs, S["forces_C3"].get(f, {k: [0]})[k])))
    common = sorted(set(E["design"]) & set(S["design"]))
    diffs = []
    for f in common:
        a, b = E["design"][f]["ratio"], S["design"][f]["ratio"]
        diffs.append((abs(b - a), f, a, b))
        row(f"ratio {f}", a, b)
    if diffs:
        worst = max(diffs)
        lines.append(f"design ratios compared for {len(common)} members; largest difference {worst[0]:.4f} at {worst[1]}")
    txt = "\n".join(lines)
    open(os.path.join(OUT, "parity_compare.txt"), "w", encoding="utf-8").write(txt)
    log("\n" + txt)


if __name__ == "__main__":
    progs = sys.argv[1:] or ["etabs", "sap"]
    for p in progs:
        run(p)
    compare()
