"""
optimisers.py -- discrete sizing optimisers for the literature frames, all run through the same Problem object
with the same analysis budget (number of UNIQUE designs analysed) and the same penalty.

Stochastic: GA, PSO, DE, HS, WOA.   Gradient-based: SLSQP on a continuous relaxation (finite-difference gradients,
each gradient costs n+1 analyses, as it would through the ETABS/SAP2000 API), then rounding up and a discrete
one-step-down local search; restarted from random points until the budget is spent.
"""
import math
import numpy as np
import pyframe
from frames import group_ids


# ---------------------------------------------------------------------------------------------- problem
class Budget(Exception):
    pass


class Problem:
    def __init__(self, F, sections, cand, budget, shear=False):
        """cand: {group: [section names sorted by weight]}"""
        self.F, self.S = F, sections
        self.fr = pyframe.Frame(F, sections, shear=shear)
        self.gids = group_ids(F)
        self.cand = [cand[g] for g in self.gids]
        self.ub = np.array([len(c) - 1 for c in self.cand], float)
        self.n = len(self.gids)
        self.budget = budget
        self.cache = {}
        self.proposals = 0
        self.best = (math.inf, None, None)       # feasible best: (weight, idx, (r, d))
        self.best_pen = (math.inf, None)
        self.history = []                        # (analyses, best feasible weight)

    def secmap(self, idx):
        return {g: self.cand[k][i] for k, (g, i) in enumerate(zip(self.gids, idx))}

    def clip(self, x):
        return np.clip(np.rint(x), 0, self.ub).astype(int)

    def raw(self, idx):
        idx = tuple(int(i) for i in idx)
        self.proposals += 1
        if self.proposals > 5 * self.budget:      # stop rule also counts repeated (cached) proposals
            raise Budget()
        if idx in self.cache:
            return self.cache[idx]
        if len(self.cache) >= self.budget:
            raise Budget()
        w, r, d, rat = pyframe.evaluate(self.fr, self.secmap(idx))
        out = (w, r, d)
        self.cache[idx] = out
        if r <= 1.0 and d <= 1.0 and w < self.best[0]:
            self.best = (w, idx, (r, d))
        n = len(self.cache)
        if n % 50 == 0 or n == 1:
            self.history.append((n, self.best[0]))
        return out

    def f(self, x):
        """penalised weight (same for all methods): W (1 + v)^2, v = sum of constraint violations."""
        idx = self.clip(x)
        w, r, d = self.raw(idx)
        v = max(0.0, r - 1.0) + max(0.0, d - 1.0)
        val = w * (1.0 + v) ** 2 + (1e3 * v if v > 0 else 0.0)
        if val < self.best_pen[0]:
            self.best_pen = (val, tuple(idx))
        return val

    def result(self):
        self.history.append((len(self.cache), self.best[0]))
        w, idx, rd = self.best
        return dict(weight=None if w == math.inf else w, sections=None if idx is None else [self.cand[k][i] for k, i in enumerate(idx)],
                    ratio=None if rd is None else rd[0], drift=None if rd is None else rd[1],
                    analyses=len(self.cache), proposals=self.proposals, history=self.history)


def rand_x(P, rng, n=None):
    return rng.uniform(0, P.ub + 1e-9, size=(n, P.n) if n else P.n)


# ---------------------------------------------------------------------------------------------- GA
def ga(P, rng, pop=50, pc=0.9, pm=None, elite=2):
    pm = pm or 1.0 / P.n
    X = np.array([P.clip(x) for x in rand_x(P, rng, pop)])
    fit = np.array([P.f(x) for x in X])
    while True:
        order = np.argsort(fit)
        new = [X[i].copy() for i in order[:elite]]
        while len(new) < pop:
            a, b = [min(rng.choice(pop, 2, replace=False), key=lambda i: fit[i]) for _ in range(2)]
            c1, c2 = X[a].copy(), X[b].copy()
            if rng.random() < pc:
                m = rng.random(P.n) < 0.5
                c1[m], c2[m] = X[b][m], X[a][m]
            for c in (c1, c2):
                m = rng.random(P.n) < pm
                c[m] = rng.integers(0, P.ub[m] + 1)
                new.append(c)
        X = np.array(new[:pop])
        fit = np.array([P.f(x) for x in X])


# ---------------------------------------------------------------------------------------------- PSO
def pso(P, rng, n=30, c1=1.5, c2=1.5, w0=0.9, w1=0.4, iters_guess=None):
    X = rand_x(P, rng, n); V = np.zeros_like(X)
    fit = np.array([P.f(x) for x in X]); pb, pbf = X.copy(), fit.copy()
    g = pb[np.argmin(pbf)].copy()
    it, T = 0, iters_guess or max(1, P.budget // n)
    vmax = 0.2 * (P.ub + 1)
    while True:
        w = w0 - (w0 - w1) * min(1.0, it / T)
        r1, r2 = rng.random(X.shape), rng.random(X.shape)
        V = np.clip(w * V + c1 * r1 * (pb - X) + c2 * r2 * (g - X), -vmax, vmax)
        X = np.clip(X + V, 0, P.ub)
        for i in range(n):
            fi = P.f(X[i])
            if fi < pbf[i]:
                pb[i], pbf[i] = X[i].copy(), fi
        g = pb[np.argmin(pbf)].copy()
        it += 1


# ---------------------------------------------------------------------------------------------- DE
def de(P, rng, n=30, Fm=0.5, CR=0.9):
    X = rand_x(P, rng, n); fit = np.array([P.f(x) for x in X])
    while True:
        for i in range(n):
            a, b, c = X[rng.choice([j for j in range(n) if j != i], 3, replace=False)]
            v = np.clip(a + Fm * (b - c), 0, P.ub)
            m = rng.random(P.n) < CR
            m[rng.integers(P.n)] = True
            u = np.where(m, v, X[i])
            fu = P.f(u)
            if fu <= fit[i]:
                X[i], fit[i] = u, fu


# ---------------------------------------------------------------------------------------------- HS
def hs(P, rng, hms=30, hmcr=0.9, par=0.45):
    H = np.array([P.clip(x) for x in rand_x(P, rng, hms)]); fit = np.array([P.f(x) for x in H])
    while True:
        new = np.empty(P.n, int)
        for k in range(P.n):
            if rng.random() < hmcr:
                new[k] = H[rng.integers(hms), k]
                if rng.random() < par:
                    new[k] = int(np.clip(new[k] + rng.choice([-1, 1]), 0, P.ub[k]))
            else:
                new[k] = rng.integers(0, P.ub[k] + 1)
        fn = P.f(new)
        worst = np.argmax(fit)
        if fn < fit[worst]:
            H[worst], fit[worst] = new, fn


# ---------------------------------------------------------------------------------------------- WOA
def woa(P, rng, n=30, iters_guess=None):
    X = rand_x(P, rng, n); fit = np.array([P.f(x) for x in X])
    best = X[np.argmin(fit)].copy(); bf = fit.min()
    T = iters_guess or max(1, P.budget // n); t = 0
    while True:
        a = 2 - 2 * min(1.0, t / T)
        for i in range(n):
            r1, r2, p, l = rng.random(), rng.random(), rng.random(), rng.uniform(-1, 1)
            A, C = 2 * a * r1 - a, 2 * r2
            if p < 0.5:
                ref = best if abs(A) < 1 else X[rng.integers(n)]
                X[i] = ref - A * np.abs(C * ref - X[i])
            else:
                X[i] = np.abs(best - X[i]) * math.exp(l) * math.cos(2 * math.pi * l) + best
            X[i] = np.clip(X[i], 0, P.ub)
            fi = P.f(X[i])
            if fi < bf:
                best, bf = X[i].copy(), fi
        t += 1


# ---------------------------------------------------------------------------------------------- gradient (SLSQP)
def _interp_sections(P, x):
    """continuous relaxation: section properties interpolated linearly between neighbouring catalogue sections."""
    out = {}
    for k, (g, xi) in enumerate(zip(P.gids, x)):
        lo = int(math.floor(min(max(xi, 0), P.ub[k]))); hi = min(lo + 1, int(P.ub[k])); t = xi - lo
        a, b = P.S[P.cand[k][lo]], P.S[P.cand[k][hi]]
        name = f"_g{g}"
        out[g] = name
        P.S[name] = {q: (1 - t) * a[q] + t * b[q] for q in a}
    return out


class _StopContinuous(Exception):
    pass


def gradient(P, rng, h=0.5, maxiter=30):
    """SLSQP on the continuous relaxation with finite-difference gradients. Each start may spend at most half of the
    remaining budget in the continuous phase; the best (near-)feasible continuous point is then rounded up to the
    catalogue, repaired upwards if needed and improved by a one-step-down discrete descent."""
    from scipy.optimize import minimize

    state = {}

    def evalc(x):
        if state["used"] >= state["limit"]:
            raise _StopContinuous()
        P.proposals += 1
        if len(P.cache) >= P.budget or P.proposals > 5 * P.budget:
            raise Budget()
        state["used"] += 1
        sm = _interp_sections(P, x)
        ratios, drift = P.fr.check(sm)
        w = P.fr.weight(sm)
        P.cache[("c", len(P.cache))] = None      # each continuous analysis spends one unit of budget
        gmax = {}
        for r in ratios:
            gmax[r["group"]] = max(gmax.get(r["group"], 0.0), r["ratio"])
        cons = [1.0 - gmax[g] for g in P.gids]
        if P.F["drift_limit"]:
            cons.append(1.0 - max(drift) / P.F["drift_limit"])
        cons = np.array(cons)
        if cons.min() >= -1e-3 and w < state["bestw"]:
            state["bestw"], state["bestx"] = w, np.array(x, float)
        state["lastx"] = np.array(x, float)
        return w, cons

    memo = {}

    def both(x):
        key = tuple(np.round(x, 10))
        if key not in memo:
            memo.clear()
            memo[key] = evalc(x)
        return memo[key]

    def fd(fun, x):
        f0 = fun(x); gr = []
        for k in range(P.n):
            e = np.zeros(P.n); step = h if x[k] + h <= P.ub[k] else -h
            e[k] = step
            gr.append((fun(x + e) - f0) / step)
        return np.array(gr).T

    while True:
        x0 = rand_x(P, rng)
        remaining = P.budget - len(P.cache)
        state.update(used=0, limit=max(P.n + 2, remaining // 2), bestw=math.inf, bestx=None, lastx=x0)
        try:
            res = minimize(lambda x: both(x)[0] / 1e4, x0, jac=lambda x: fd(lambda y: both(y)[0] / 1e4, x), method="SLSQP",
                           bounds=[(0, u) for u in P.ub],
                           constraints=[dict(type="ineq", fun=lambda x: both(x)[1], jac=lambda x: fd(lambda y: both(y)[1], x))],
                           options=dict(maxiter=maxiter, ftol=1e-6))
            xc = state["bestx"] if state["bestx"] is not None else res.x
        except _StopContinuous:
            xc = state["bestx"] if state["bestx"] is not None else state["lastx"]
        # round up to the catalogue, repair upwards if infeasible, then one-step-down discrete descent
        idx = np.clip(np.ceil(np.asarray(xc) - 1e-9), 0, P.ub).astype(int)
        for _ in range(int(P.ub.max()) + 1):
            w, r, d = P.raw(idx)
            if r <= 1 and d <= 1:
                break
            idx = np.minimum(idx + 1, P.ub.astype(int))
        improved = True
        while improved:
            improved = False
            for k in rng.permutation(P.n):
                if idx[k] == 0:
                    continue
                t = idx.copy(); t[k] -= 1
                w2, r2, d2 = P.raw(t)
                if r2 <= 1 and d2 <= 1:
                    idx, improved = t, True


METHODS = dict(GA=ga, PSO=pso, DE=de, HS=hs, WOA=woa, SLSQP=gradient)


def run(method, P, seed):
    rng = np.random.default_rng(seed)
    try:
        METHODS[method](P, rng)
    except Budget:
        pass
    return P.result()
