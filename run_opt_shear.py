"""
run_opt_shear.py -- same as run_opt.py but the open evaluator INCLUDES shear deformation (as the programs' default);
results go to results/opt_shear. Only D10 and D24 (D3 has no drift limit).

run_opt.py -- optimiser benchmark on the literature frames with the open evaluator (pyframe.py).

6 methods x 30 seeds x 3 frames, equal budget of unique analyses per frame:
  D3: 1,000   D10: 10,000   D24: 15,000 (about the average of HS and ACO reported for this frame)
Runs as several independent processes (run_opt.bat starts them with --shard i/N); each run is saved as results/opt/<frame>_<method>_<seed>.json and is
skipped if that file exists, so the script can be stopped and started again.

Usage: python run_opt.py            (everything)
       python run_opt.py D10 GA     (subset)
"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "results", "opt_shear")
os.makedirs(OUT, exist_ok=True)
SECTIONS_XML = r"C:\Program Files\Computers and Structures\SAP2000 25\Property Libraries\Sections\AISC16.xml"
BUDGET = {"D3": 1000, "D10": 10000, "D24": 15000}
COLFAM = {"D3": ("W10",), "D10": ("W14", "W12"), "D24": ("W14",)}   # column lists as in the papers
SEEDS = range(1, 31)


def candidates(key, SEC, F, group_ids):
    W = sorted([n for n in SEC if n.startswith("W")], key=lambda n: (SEC[n]["w"], n))
    cols = [n for n in W if n.split("X")[0] in COLFAM[key]]
    nl, ns = len(F["spans"]) + 1, len(F["heights"])
    colg = {F["col_group"](s, l, nl) for s in range(1, ns + 1) for l in range(nl)}
    return {g: (cols if g in colg else W) for g in group_ids(F)}


def job(args):
    key, method, seed = args
    path = os.path.join(OUT if BUDGET[key] >= 1000 else OUT + "_test", f"{key}_{method}_{seed:02d}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        return path, "skip"
    import pyframe, optimisers
    from frames import FRAMES, group_ids
    SEC = pyframe.load_sections(SECTIONS_XML)
    F = FRAMES[key]
    P = optimisers.Problem(F, SEC, candidates(key, SEC, F, group_ids), BUDGET[key], shear=True)
    t = time.time()
    res = optimisers.run(method, P, seed)
    res.update(frame=key, method=method, seed=seed, shear=True, budget=BUDGET[key], seconds=round(time.time() - t, 1))
    with open(path + ".tmp", "w") as fh:
        json.dump(res, fh)
    os.replace(path + ".tmp", path)
    return path, f"{res['weight']} in {res['seconds']} s"


if __name__ == "__main__":
    # No multiprocessing pool (it failed on the Windows venv with WinError 5): run_opt.bat starts several
    # independent copies, each with "--shard i/N", and each copy runs every N-th job in sequence.
    from optimisers import METHODS
    args = sys.argv[1:]
    shard = next((a.split("=", 1)[1] if "=" in a else args[args.index(a) + 1] for a in args if a.startswith("--shard")), "0/1")
    i, n = (int(v) for v in shard.split("/"))
    keys = [a for a in args if a in BUDGET] or ["D10", "D24"]
    methods = [a for a in args if a in METHODS] or list(METHODS)
    small = "--test" in args
    if small:
        for k in BUDGET:
            BUDGET[k] = 200
    jobs = [(k, m, s) for s in (SEEDS if not small else [1]) for k in keys for m in methods]
    jobs.sort(key=lambda j: (-BUDGET[j[0]], j[2], j[1]))
    mine = jobs[i::n]
    print(f"shard {i}/{n}: {len(mine)} of {len(jobs)} runs", flush=True)
    t0 = time.time()
    for c, jb in enumerate(mine, 1):
        p, msg = job(jb)
        print(f"{c}/{len(mine)} {os.path.basename(p)} {msg}  [{(time.time() - t0) / 60:.1f} min]", flush=True)
    print("done", flush=True)
