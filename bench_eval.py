"""
bench_eval.py -- step 2b of the review benchmark.

Builds the three Degertekin (2008) planar steel frames (frames.py) in ETABS 21 and SAP2000 25 through the OAPI,
assigns each PUBLISHED optimum design (GA, ACO, HS) and checks it with the programs' own AISC 360-16 LRFD design:
  * Effective Length method, amplified first-order analysis (B1/B2), OMF, seismic provisions ignored
  * K major: program-determined (alignment chart, sway) ~ Dumonteil's formula used in the papers
  * minor-axis / LTB unbraced length ratio of beams as in the papers (0.167 or 0.2), columns 1.0
  * steel E and Fy as in each paper; no self weight (the papers give all loads)
  * one load combination U = 1.0 gravity + 1.0 lateral (the papers' loads are already factored)
Reports weight (nominal lb/ft x length), max stress ratio per group, max inter-storey drift ratio.

Usage:  python bench_eval.py                 (all frames, ETABS then SAP2000)
        python bench_eval.py sap D3          (one program, some frames)
Output: results/bench_<frame>_<prog>.json, results/bench_compare.txt, results/bench_log.txt
"""
import json, os, sys, time, traceback
import comtypes.client
from frames import FRAMES, group_ids, nominal

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results")
os.makedirs(OUT, exist_ok=True)
LOG = os.path.join(OUT, "bench_log.txt")
DB_FILES = ["AISC16.xml", "AISC15.xml", "AISC14.xml", "AISC.xml"]
KIP_IN, KIP_FT = 3, 4
PROPS = {}      # program -> section -> {db, A, I33}
PROPNAME = {}   # section -> property name in the current model
NOSHEAR = "noshear" in sys.argv   # ignore shear deformation (shear-area modifiers 0), as in the papers' analyses
SUF = "_noshear" if NOSHEAR else ""


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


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


def first_ok(label, calls, quiet=False):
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
    if not quiet:
        log(f"  {label}: all variants failed ({last})")
    return None


# ------------------------------------------------------------------ editing an interactive database table (ETABS)
def edit_table(m, key, row_field, updates, label):
    """updates: {row_key or '*': {field: value}}; rows whose row_field matches (or all rows for '*') are changed."""
    r = m.DatabaseTables.GetTableForEditingArray(key, "All", 0, [], 0, [])
    ver, fields, nrec, data = r[0], list(r[1]), r[2], list(r[3])
    if r[-1] != 0 or nrec == 0:
        log(f"  {label}: table '{key}' not readable (ret {r[-1]}, {nrec} rows)")
        return False
    nf = len(fields)
    idx = {f: i for i, f in enumerate(fields)}
    log(f"  {label}: {nrec} rows; first row before: " +
        ", ".join(f"{f}={data[idx[f]]}" for f in list(updates.get('*', next(iter(updates.values()))).keys()) if f in idx))
    missing = {f for u in updates.values() for f in u if f not in idx}
    if missing:
        log(f"  {label}: fields not in table: {sorted(missing)}; available {fields}")
    for k in range(nrec):
        rowkey = data[k * nf + idx[row_field]] if row_field else "*"
        u = updates.get(rowkey, updates.get("*"))
        if not u:
            continue
        for f, v in u.items():
            if f in idx:
                data[k * nf + idx[f]] = str(v)
    m.DatabaseTables.SetTableForEditingArray(key, ver, fields, nrec, data)
    a = m.DatabaseTables.ApplyEditedTables(True, 0, 0, 0, 0, "")
    log(f"  {label}: apply ret {a[-1]}, fatal {a[0]}, errors {a[1]}, warnings {a[2]}")
    if a[0] or a[1]:
        log("  import log: " + str(a[4])[:1500])
    r = m.DatabaseTables.GetTableForEditingArray(key, "All", 0, [], 0, [])
    d2 = list(r[3])
    log(f"  {label}: first row after: " +
        ", ".join(f"{f}={d2[idx[f]]}" for f in list(updates.get('*', next(iter(updates.values()))).keys()) if f in idx))
    return a[-1] == 0


# ------------------------------------------------------------------ model
def build(prog, m, key):
    F = FRAMES[key]
    H = F["heights"]
    nst, nb = len(H), len(F["spans"])
    m.InitializeNewModel(KIP_FT)
    if prog == "etabs":
        r = m.File.NewGridOnly(nst, H[-1], H[0], nb + 1, 2, F["spans"][0], 30.0)
    else:
        r = m.File.NewBlank()
    log(f"  new model ret {r}")
    first_ok("SetActiveDOF", [lambda: m.Analyze.SetActiveDOF([True, False, True, False, True, False])])

    # material: ASTM A36 from the library, then E, Fy, Fu as in the paper (ksi)
    m.SetPresentUnits(KIP_IN)
    first_ok("AddMaterial", [lambda: m.PropMaterial.AddMaterial("", 1, "United States", "ASTM A36", "Grade 36", "STEEL"),
                             lambda: m.PropMaterial.AddMaterial("STEEL", 1, "United States", "ASTM A36", "Grade 36", "STEEL")])
    first_ok("SetMPIsotropic", [lambda: m.PropMaterial.SetMPIsotropic("STEEL", F["E"], 0.3, 6.5e-6)])
    first_ok("SetOSteel_1", [lambda: m.PropMaterial.SetOSteel_1("STEEL", F["Fy"], F["Fu"], F["Fy"], F["Fu"], 1, 0,
                                                                  0.02, 0.1, 0.2, -0.1)])
    p = m.PropMaterial.GetMPIsotropic("STEEL", 0, 0, 0, 0)
    s = first_ok("GetOSteel_1", [lambda: m.PropMaterial.GetOSteel_1("STEEL", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)], quiet=True)
    log(f"  material STEEL: E {p[0]:.0f} ksi, Fy {s[0] if s else '?'} ksi")
    m.SetPresentUnits(KIP_FT)

    # every section that appears in any published design, imported once and VERIFIED (ETABS can return 0 without
    # creating the property, so each import is checked with GetSectProps)
    secs = sorted({sec for d in F["designs"].values() for sec in d})
    prop = {}
    for sec in secs:
        done = False
        for pname in (sec, "P" + sec):
            for db in DB_FILES:
                try:
                    m.PropFrame.ImportProp(pname, "STEEL", db, sec)
                    sp = m.PropFrame.GetSectProps(pname, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
                    if sp[-1] == 0 and sp[0] > 0:
                        # ETABS 21 may attach its default steel instead of the material passed to ImportProp
                        if m.PropFrame.GetMaterial(pname, "")[0] != "STEEL":
                            first_ok(f"SetMaterial {pname}", [lambda: m.PropFrame.SetMaterial(pname, "STEEL")])
                        prop[sec] = pname
                        PROPS.setdefault(prog, {})[sec] = dict(db=db, A_in2=sp[0] * 144, I33_in4=sp[5] * 20736)
                        done = True
                        break
                except Exception:
                    pass
            if done:
                break
        if not done:
            raise RuntimeError(f"could not import {sec}")
    log(f"  {len(secs)} sections imported and verified: " +
        ", ".join(f"{s}->{prop[s]}({PROPS[prog][s]['db']})" for s in secs[:4]) + (" ..." if len(secs) > 4 else ""))
    PROPNAME.clear(); PROPNAME.update(prop)
    mats = sorted({m.PropFrame.GetMaterial(p, "")[0] for p in prop.values()})
    log(f"  section materials now: {mats}")
    if mats != ["STEEL"]:
        raise RuntimeError(f"sections not on material STEEL: {mats}")

    # geometry
    xs = [0.0]
    for sp in F["spans"]:
        xs.append(xs[-1] + sp)
    z = [0.0]
    for h in H:
        z.append(z[-1] + h)
    nl = nb + 1
    members = []   # (name, kind, group, length_ft, storey/floor)
    first = F["designs"][next(iter(F["designs"]))]
    gids = group_ids(F)
    sec_of = lambda g: PROPNAME[first[gids.index(g)]]
    left, beam_bay = {}, {}
    for st in range(1, nst + 1):
        for line, x in enumerate(xs):
            g = F["col_group"](st, line, nl)
            nm = m.FrameObj.AddByCoord(x, 0, z[st - 1], x, 0, z[st], "", sec_of(g), f"C{st}_{line}", "Global")[0]
            members.append((nm, "col", g, H[st - 1], st))
            if line == 0:
                left[st] = m.FrameObj.GetPoints(nm, "", "")[1]
            if st == 1:
                m.PointObj.SetRestraint(m.FrameObj.GetPoints(nm, "", "")[0], [True] * 6)
        for bay in range(nb):
            g = F["beam_group"](st, bay, nst)
            nm = m.FrameObj.AddByCoord(xs[bay], 0, z[st], xs[bay + 1], 0, z[st], "", sec_of(g), f"B{st}_{bay}", "Global")[0]
            members.append((nm, "beam", g, F["spans"][bay], st))
            beam_bay[nm] = bay
    for nm, *_ in members:
        try:
            m.FrameObj.SetEndLengthOffset(nm, False, 0.0, 0.0, 0.0)
        except Exception:
            pass
        if NOSHEAR:
            first_ok("SetModifiers", [lambda nm=nm: m.FrameObj.SetModifiers(nm, [1, 0, 0, 1, 1, 1, 1, 1], 0)], quiet=True)
    if NOSHEAR:
        log(f"  shear deformation ignored: modifiers of {members[0][0]} = {list(m.FrameObj.GetModifiers(members[0][0], [])[0])}")
    log(f"  {sum(1 for x in members if x[1] == 'col')} columns, {sum(1 for x in members if x[1] == 'beam')} beams, groups {gids}")

    # loads: G (gravity UDL) and W (lateral point loads at the left joint), type Other (8) so no design combos are auto-made
    m.LoadPatterns.Add("G", 8, 0.0, True)
    m.LoadPatterns.Add("W", 8, 0.0, True)
    for pn in list(m.LoadPatterns.GetNameList(0, [])[1]):
        m.LoadPatterns.SetSelfWTMultiplier(pn, 0.0)
    for nm, kind, g, L, st in members:
        if kind == "beam":
            w = F["udl"](st, beam_bay[nm], nst)
            m.FrameObj.SetLoadDistributed(nm, "G", 1, 10, 0, 1, w, w, "Global", True, True)
    for st in range(1, nst + 1):
        m.PointObj.SetLoadForce(left[st], "W", [F["lateral"][st - 1], 0, 0, 0, 0, 0], True, "Global")
    m.RespCombo.Add("U", 0)
    m.RespCombo.SetCaseList("U", 0, "G", 1.0)
    m.RespCombo.SetCaseList("U", 0, "W", 1.0)
    return members, left, z


def design_settings(prog, m, key, members):
    F = FRAMES[key]
    first_ok("SetCode", [lambda: m.DesignSteel.SetCode("AISC 360-16"), lambda: m.DesignSteel.SetCode("AISC360-16")])
    log(f"  code {m.DesignSteel.GetCode('')}")
    if prog == "sap":
        P = m.DesignSteel.AISC360_16
        for item, val, lab in ((1, 3, "OMF"), (3, 1, "LRFD"), (13, 1, "ignore seismic code"), (14, 1, "ignore special seismic load"),
                               (27, 2, "Effective Length"), (28, 2, "Amplified 1st order"), (29, 3, "no stiffness modification")):
            first_ok(f"pref {item} {lab}", [lambda item=item, val=val: P.SetPreference(item, val)])
        for nm, kind, g, L, st in members:
            lmin = F["beam_lminor"] if kind == "beam" else F["col_lminor"]
            for item, val in ((19, lmin), (20, lmin), (22, 1.0), (24, 1.0)):
                first_ok(f"overwrite {item} {nm}", [lambda item=item, val=val: P.SetOverwrite(nm, item, val, 0)], quiet=True)
        log(f"  prefs " + ", ".join(f"{i}={P.GetPreference(i, 0)[0]}" for i in (1, 3, 13, 27, 28, 29)))
        log(f"  overwrite check {members[-1][0]}: LMinor {P.GetOverwrite(members[-1][0], 19, 0, False)[0]}, "
            f"LLTB {P.GetOverwrite(members[-1][0], 20, 0, False)[0]}")
    else:
        edit_table(m, "Steel Frame Design Preferences - AISC 360-16", None,
                   {"*": {"FrameType": "OMF", "DesProv": "LRFD", "SeismicCode": "Yes", "SpSeisLoad": "Yes",
                          "AnalMethod": "Effective Length", "SOM": "Amplified 1st Order", "SRedMethod": "No Modification"}},
                   "preferences")
    # strength combos: only U
    r = first_ok("GetComboStrength", [lambda: m.DesignSteel.GetComboStrength(0, [])], quiet=True)
    for c in (list(r[1]) if r else []):
        m.DesignSteel.SetComboStrength(c, False)
    first_ok("SetComboStrength U", [lambda: m.DesignSteel.SetComboStrength("U", True)])
    first_ok("SetComboAutoGenerate", [lambda: m.DesignSteel.SetComboAutoGenerate(False)], quiet=True)
    if prog == "etabs":
        # the overwrites table only has rows once a design has been run
        m.File.Save(os.path.join(OUT, f"bench_{key}_{prog}.EDB"))
        log(f"  first analysis ret {m.Analyze.RunAnalysis()}, first design ret {m.DesignSteel.StartDesign()}")
        upd = {}
        for nm, kind, g, L, st in members:
            lmin = F["beam_lminor"] if kind == "beam" else F["col_lminor"]
            upd[nm] = {"LMinor": lmin, "LTB": lmin, "K1Minor": 1, "K2Minor": 1}
        edit_table(m, "Steel Frame Design Overwrites - AISC 360-16", "UniqueName", upd, "overwrites")


DETAIL_TABLE = {"etabs": "Steel Frame Design Summary - AISC 360-16", "sap": "Steel Design 2 - PMM Details - AISC 360-16"}


def dump_table(m, tkey, path):
    import csv
    try:
        r = m.DatabaseTables.GetTableForDisplayArray(tkey, [], "All", 0, [], 0, [])
        fields, n, data = list(r[2]), r[3], list(r[4])
        nf = len(fields)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(fields)
            for k in range(n):
                w.writerow(["" if v is None else v for v in data[k * nf:(k + 1) * nf]])
    except Exception as e:  # noqa
        log(f"  table dump {tkey}: {e!r}")


def evaluate(prog, m, key, members, left, z, design, label=""):
    F = FRAMES[key]
    gids = group_ids(F)
    m.SetModelIsLocked(False)
    for nm, kind, g, L, st in members:
        m.FrameObj.SetSection(nm, PROPNAME[design[gids.index(g)]], 0)
    weight = sum(nominal(design[gids.index(g)]) * L for nm, kind, g, L, st in members)
    ret = m.Analyze.RunAnalysis()
    S = m.Results.Setup
    S.DeselectAllCasesAndCombosForOutput()
    S.SetComboSelectedForOutput("U")
    ux = [0.0]
    for st in range(1, len(F["heights"]) + 1):
        r = m.Results.JointDispl(left[st], 0, 0, [], [], [], [], [], [], [], [], [], [], [])
        ux.append(r[6][0])
    drifts = [abs(ux[i] - ux[i - 1]) / F["heights"][i - 1] for i in range(1, len(ux))]
    base = m.Results.BaseReact(0, [], [], [], [], [], [], [], [], [], 0, 0, 0)
    mom = {}
    for nm, kind, g, L, st in members:
        r = m.Results.FrameForce(nm, 0, 0, [], [], [], [], [], [], [], [], [], [], [], [], [])
        mom[nm] = dict(M3max=max(r[13]), M3min=min(r[13]), Pmin=min(r[8]), Pmax=max(r[8]))
    # design
    r = first_ok("GetComboStrength", [lambda: m.DesignSteel.GetComboStrength(0, [])], quiet=True)
    combos = list(r[1]) if r else []
    m.DesignSteel.StartDesign()
    r = first_ok("GetSummaryResults", [
        lambda: m.DesignSteel.GetSummaryResults("All", 0, [], [], [], [], [], [], [], 1),
        lambda: m.DesignSteel.GetSummaryResults("ALL", 0, [], [], [], [], [], [], [], 1)])
    per = {}
    gov_combos, errs = set(), set()
    if r:
        name2g = {nm: g for nm, kind, g, L, st in members}
        for i in range(r[0]):
            g = name2g.get(r[1][i])
            per.setdefault(g, []).append(r[2][i])
            gov_combos.add(r[5][i])
            if r[6][i]:
                errs.add(r[6][i])
            if r[7][i]:
                errs.add("W:" + r[7][i])
    tag = "".join(ch for ch in label.split(" ")[0] if ch.isalnum())
    dump_table(m, DETAIL_TABLE[prog], os.path.join(OUT, f"detail_{key}_{tag}_{prog}{SUF}.csv"))
    if prog == "etabs":
        dump_table(m, "Steel Frame Design Overwrites - AISC 360-16", os.path.join(OUT, f"overwrites_{key}_{prog}.csv"))
    res = dict(analysis_ret=ret, weight_lb=weight, design_combos=combos, governing_combos=sorted(gov_combos),
               messages=sorted(errs)[:10],
               ratio_max=max((max(v) for v in per.values()), default=None),
               ratio_by_group={str(g): max(v) for g, v in sorted(per.items())},
               drift_max=max(drifts), drift_ratio_to_limit=(max(drifts) / F["drift_limit"]) if F["drift_limit"] else None,
               roof_ux_in=ux[-1] * 12, member_forces=mom, base_Fx=base[4][0], base_Fz=base[6][0])
    rm = res['ratio_max'] if res['ratio_max'] is not None else float('nan')
    log(f"    analysis ret {ret} | weight {weight:,.0f} lb | max ratio {rm:.3f} | max drift h/{1 / max(max(drifts), 1e-12):.0f}"
        f" | base Fx {base[4][0]:.2f} Fz {base[6][0]:.1f} | combos {res['governing_combos']}")
    return res


def run(prog, keys):
    log(f"===== {prog.upper()} =====")
    o = connect(prog)
    m = o.SapModel
    try:
        for key in keys:
            F = FRAMES[key]
            log(f"--- {key}: {F['title']}")
            try:
                members, left, z = build(prog, m, key)
                design_settings(prog, m, key, members)
                m.File.Save(os.path.join(OUT, f"bench_{key}_{prog}" + (".EDB" if prog == "etabs" else ".sdb")))
                R = {"frame": key, "program": prog, "designs": {}}
                for name, d in F["designs"].items():
                    log(f"  design {name}: published {F['published_lb'][name]:,} lb")
                    R["designs"][name] = evaluate(prog, m, key, members, left, z, d, name)
                    R["designs"][name]["published_lb"] = F["published_lb"][name]
                R["sections"] = PROPS.get(prog, {})
                with open(os.path.join(OUT, f"bench_{key}_{prog}{SUF}.json"), "w", encoding="utf-8") as fh:
                    json.dump(R, fh, indent=1)
                log(f"  saved bench_{key}_{prog}.json")
            except Exception:
                log("  ERROR\n" + traceback.format_exc())
    finally:
        try:
            o.ApplicationExit(False)
        except Exception:
            pass


def compare(keys):
    lines = ["frame | design | published lb | weight lb | ratio ETABS | ratio SAP | drift/limit ETABS | drift/limit SAP"]
    for key in keys:
        try:
            E = json.load(open(os.path.join(OUT, f"bench_{key}_etabs{SUF}.json"), encoding="utf-8"))
        except FileNotFoundError:
            E = {"designs": {}}
        try:
            S = json.load(open(os.path.join(OUT, f"bench_{key}_sap{SUF}.json"), encoding="utf-8"))
        except FileNotFoundError:
            S = {"designs": {}}
        for name in FRAMES[key]["designs"]:
            e, s = E["designs"].get(name, {}), S["designs"].get(name, {})
            f = lambda v: "-" if v is None else f"{v:.3f}"
            lines.append(f"{key} | {name} | {FRAMES[key]['published_lb'][name]:,} | {(e or s).get('weight_lb', 0):,.0f} | "
                         f"{f(e.get('ratio_max'))} | {f(s.get('ratio_max'))} | {f(e.get('drift_ratio_to_limit'))} | "
                         f"{f(s.get('drift_ratio_to_limit'))}")
    txt = "\n".join(lines)
    open(os.path.join(OUT, f"bench_compare{SUF}.txt"), "w", encoding="utf-8").write(txt)
    log("\n" + txt)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "noshear"]
    progs = [a for a in args if a in ("etabs", "sap")] or ["etabs", "sap"]
    keys = [a for a in args if a in FRAMES] or list(FRAMES)
    for p in progs:
        run(p, keys)
    compare(keys)
    sys.stdout.flush()
    os._exit(0)   # comtypes can hang at interpreter shutdown after ApplicationExit, blocking the next command
