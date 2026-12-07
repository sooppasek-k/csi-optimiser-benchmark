"""
recheck_shear.py -- as recheck.py, for the runs optimised WITH shear deformation (results/opt_shear); checked with
shear deformation included (program default). Output: results/recheck_shear/.
recheck.py -- check the best design found by each optimiser (results/opt/*.json, best feasible run per frame and
method) in ETABS 21 and SAP2000 25 with exactly the model and design settings of bench_eval.py.
Usage: python recheck.py [etabs|sap] [noshear]      Output: results/recheck/bench_<frame>_<prog>[_noshear].json
"""
import glob, json, os, sys
import bench_eval as B
from frames import FRAMES

HERE = os.path.dirname(os.path.abspath(__file__))
B.OUT = os.path.join(HERE, "results", "recheck_shear")
os.makedirs(B.OUT, exist_ok=True)
B.LOG = os.path.join(B.OUT, "recheck_log.txt")

best = {}
for f in glob.glob(os.path.join(HERE, "results", "opt_shear", "*.json")):
    d = json.load(open(f))
    if d.get("sections") is None or d.get("weight") is None or d["ratio"] > 1 + 1e-9 or (d.get("drift") or 0) > 1 + 1e-9:
        continue
    k = (d["frame"], d["method"])
    if k not in best or d["weight"] < best[k]["weight"]:
        best[k] = d
for key in [k for k in list(FRAMES) if k not in ("D10", "D24")]:
    del FRAMES[key]
for key, F in FRAMES.items():
    F["designs"] = {f"{m} seed {d['seed']}": d["sections"] for (fr, m), d in sorted(best.items()) if fr == key}
    F["published_lb"] = {f"{m} seed {d['seed']}": int(d["weight"]) for (fr, m), d in sorted(best.items()) if fr == key}
    B.log(f"{key}: {len(F['designs'])} best designs: " + ", ".join(f"{n} {w}" for n, w in F["published_lb"].items()))

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "noshear"]
    progs = [a for a in args if a in ("etabs", "sap")] or ["sap", "etabs"]
    for p in progs:
        B.run(p, list(FRAMES))
    B.compare(list(FRAMES))
    sys.stdout.flush()
    os._exit(0)
