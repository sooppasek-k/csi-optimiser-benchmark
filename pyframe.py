"""
pyframe.py -- open, independent evaluator for planar steel moment frames, used to run the optimiser benchmark
at a cost of milliseconds per design. It mirrors the settings of the ETABS / SAP2000 runs in bench_eval.py:

  * first-order linear elastic 2D analysis (Euler-Bernoulli, optional shear deformation), fixed bases
  * AISC 360-16 LRFD, Effective Length method, amplified first-order: B1 = Cm / (1 - Pr/Pe1) >= 1 (K1 = 1), B2 = 1
    (SAP2000 reported B2 = 1 for every member of these frames)
  * K major from the sway alignment chart (G = sum(EI/L)col / sum(EI/L)beam, G = 0 at fixed bases, as SAP2000 does), K minor = 1
  * compression E3 (flexural buckling, both axes) and E4 (torsional; Kz = 2 for ground-storey columns, see check()), flexure F2 (yielding + LTB with Cb) and F3 (flange local buckling),
    interaction H1-1a/b (H1.3 optional, off: conservative), shear G2
  * inter-storey drift of the leftmost column line under the combination
Every check here is written out in this file; nothing is taken from a commercial program.
"""
import math, re
import numpy as np

E_DEFAULT = 29000.0
USE_H13 = False


def load_sections(xml_path):
    """W shapes from a CSI AISC database file (inches)."""
    txt = open(xml_path, encoding="utf-8", errors="ignore").read()
    out = {}
    for blk in re.findall(r"<STEEL_I_SECTION>(.*?)</STEEL_I_SECTION>", txt, re.S):
        d = dict(re.findall(r"<([A-Z0-9_]+)>([^<]*)</\1>", blk))
        if not d.get("LABEL", "").startswith("W"):
            continue
        try:
            s = {k: float(d[k]) for k in ("D", "BF", "TF", "TW", "A", "I33", "Z33", "I22", "Z22", "J", "CW", "R33", "R22", "AS2")}
        except (KeyError, ValueError):
            continue
        s["S33"] = float(d.get("S33POS", s["I33"] / (s["D"] / 2)))
        s["w"] = float(d["LABEL"].upper().split("X")[1])
        out[d["LABEL"].upper()] = s
    return out


_KCACHE = {}


def _k_sway(GA, GB):
    """effective length factor from the sway alignment chart (AISC Commentary eq. C-A-7-2)."""
    key = (round(GA, 9), round(GB, 9))
    if key in _KCACHE:
        return _KCACHE[key]
    if len(_KCACHE) > 200000:
        _KCACHE.clear()
    _KCACHE[key] = k = _k_sway_solve(GA, GB)
    return k


def _k_sway_solve(GA, GB):
    GA, GB = max(GA, 1e-6), max(GB, 1e-6)
    f = lambda K: (GA * GB * (math.pi / K) ** 2 - 36) / (6 * (GA + GB)) - (math.pi / K) / math.tan(math.pi / K)
    lo, hi = 1.0 + 1e-9, 20.0
    flo = f(lo)
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return 0.5 * (lo + hi)


class Frame:
    def __init__(self, F, sections, shear=False):
        self.F, self.S, self.shear = F, sections, shear
        xs = np.concatenate([[0.0], np.cumsum(F["spans"])])
        self.xs, self.H = xs, list(F["heights"])
        self.z = np.concatenate([[0.0], np.cumsum(self.H)])
        self.nl, self.ns = len(xs), len(self.H)
        mem = []  # (kind, group, i, j, storey, bay/line)
        nid = lambda s, l: s * self.nl + l
        for s in range(1, self.ns + 1):
            for l in range(self.nl):
                mem.append(("col", F["col_group"](s, l, self.nl), nid(s - 1, l), nid(s, l), s, l))
            for b in range(self.nl - 1):
                mem.append(("beam", F["beam_group"](s, b, self.ns), nid(s, b), nid(s, b + 1), s, b))
        self.mem = mem
        self.N = (self.ns + 1) * self.nl
        self.coord = [(xs[n % self.nl], self.z[n // self.nl]) for n in range(self.N)]
        self.E = F.get("E", E_DEFAULT)
        self.Fy = F["Fy"]
        self.gids = None

    def weight(self, secmap):
        return sum(self.S[secmap[g]]["w"] * self._L(m) for m in self.mem for g in [m[1]])

    def _L(self, m):
        (xi, zi), (xj, zj) = self.coord[m[2]], self.coord[m[3]]
        return math.hypot(xj - xi, zj - zi)  # ft

    # ------------------------------------------------------------------ analysis (kip, in)
    def analyse(self, secmap):
        E = self.E
        K = np.zeros((3 * self.N, 3 * self.N))
        P = np.zeros(3 * self.N)
        store = []
        for m in self.mem:
            kind, g, i, j, s, pos = m
            sec = self.S[secmap[g]]
            (xi, zi), (xj, zj) = self.coord[i], self.coord[j]
            L = math.hypot(xj - xi, zj - zi) * 12
            c, sn = (xj - xi) * 12 / L, (zj - zi) * 12 / L
            A, I = sec["A"], sec["I33"]
            phi = 12 * E * I / (E / 2.6 * sec["AS2"] * L * L) if self.shear else 0.0
            a, b = E * A / L, E * I / (L ** 3 * (1 + phi))
            k = np.zeros((6, 6))
            k[0, 0] = k[3, 3] = a; k[0, 3] = k[3, 0] = -a
            for p, q, v in [(1, 1, 12), (1, 2, 6 * L), (1, 4, -12), (1, 5, 6 * L), (2, 2, (4 + phi) * L * L),
                            (2, 4, -6 * L), (2, 5, (2 - phi) * L * L), (4, 4, 12), (4, 5, -6 * L), (5, 5, (4 + phi) * L * L)]:
                k[p, q] = k[q, p] = b * v
            T = np.zeros((6, 6)); Rm = np.array([[c, sn, 0], [-sn, c, 0], [0, 0, 1]]); T[:3, :3] = Rm; T[3:, 3:] = Rm
            dofs = [3 * i, 3 * i + 1, 3 * i + 2, 3 * j, 3 * j + 1, 3 * j + 2]
            K[np.ix_(dofs, dofs)] += T.T @ k @ T
            w = self.F["udl"](s, pos, self.ns) / 12 if kind == "beam" else 0.0   # kip/in, downward
            fef_local = -np.array([0, -w * L / 2, -w * L * L / 12, 0, -w * L / 2, w * L * L / 12])
            P[dofs] -= T.T @ fef_local
            store.append((k, T, dofs, L, w, fef_local))
        for s in range(1, self.ns + 1):
            P[3 * (s * self.nl)] += self.F["lateral"][s - 1]
        free = np.arange(3 * self.nl, 3 * self.N)
        u = np.zeros(3 * self.N)
        u[free] = np.linalg.solve(K[np.ix_(free, free)], P[free])
        forces = []
        for (k, T, dofs, L, w, fef) in store:
            f = k @ (T @ u[dofs]) + fef          # local end forces [N_i, V_i, M_i, N_j, V_j, M_j]
            forces.append((f, L, w))
        ux = [u[3 * (s * self.nl)] for s in range(self.ns + 1)]
        drift = [abs(ux[s] - ux[s - 1]) / (self.H[s - 1] * 12) for s in range(1, self.ns + 1)]
        return forces, drift, u

    # ------------------------------------------------------------------ AISC 360-16 checks
    def _K_major(self, secmap):
        E = self.E
        EIL = lambda m: self.S[secmap[m[1]]]["I33"] / self._L(m)
        sum_c = np.zeros(self.N); sum_b = np.zeros(self.N)
        for m in self.mem:
            for n in (m[2], m[3]):
                (sum_c if m[0] == "col" else sum_b)[n] += EIL(m)
        K = {}
        for idx, m in enumerate(self.mem):
            if m[0] != "col":
                continue
            G = lambda n: 0.0 if n < self.nl else sum_c[n] / max(sum_b[n], 1e-12)
            K[idx] = _k_sway(G(m[2]), G(m[3]))
        return K

    def _Pc(self, sec, KLx, KLy, KLz=None):
        E, Fy = self.E, self.Fy
        sl = max(KLx / sec["R33"], KLy / sec["R22"], 1e-6)
        Fe = math.pi ** 2 * E / sl ** 2 if sl > 1e-3 else 1e12
        if KLz:   # E4 torsional buckling of a doubly symmetric member
            Fe = min(Fe, (math.pi ** 2 * E * sec["CW"] / KLz ** 2 + 11200.0 * sec["J"]) / (sec["I33"] + sec["I22"]))
        Fcr = (0.658 ** (Fy / Fe)) * Fy if Fy / Fe <= 2.25 else 0.877 * Fe
        return 0.9 * Fcr * sec["A"]

    def _Mc(self, sec, Lb, Cb):
        E, Fy = self.E, self.Fy
        Mp = Fy * sec["Z33"]
        Sx, ry = sec["S33"], sec["R22"]
        ho = sec["D"] - sec["TF"]
        rts = math.sqrt(math.sqrt(sec["I22"] * sec["CW"]) / Sx) if sec["CW"] > 0 else ry
        Lp = 1.76 * ry * math.sqrt(E / Fy)
        Jc = sec["J"] / (Sx * ho)
        Lr = 1.95 * rts * E / (0.7 * Fy) * math.sqrt(Jc + math.sqrt(Jc ** 2 + 6.76 * (0.7 * Fy / E) ** 2))
        if Lb <= Lp:
            Mn = Mp
        elif Lb <= Lr:
            Mn = min(Mp, Cb * (Mp - (Mp - 0.7 * Fy * Sx) * (Lb - Lp) / (Lr - Lp)))
        else:
            Fcr = Cb * math.pi ** 2 * E / (Lb / rts) ** 2 * math.sqrt(1 + 0.078 * Jc * (Lb / rts) ** 2)
            Mn = min(Mp, Fcr * Sx)
        lam = sec["BF"] / (2 * sec["TF"]); lp, lr = 0.38 * math.sqrt(E / Fy), 1.0 * math.sqrt(E / Fy)
        if lam > lp:   # F3 noncompact / slender flange
            Mn = min(Mn, Mp - (Mp - 0.7 * Fy * Sx) * (lam - lp) / (lr - lp)) if lam <= lr else \
                min(Mn, 0.9 * E * 4 / math.sqrt(max(sec["D"] / sec["TW"], 0.35 ** -2)) * Sx / lam ** 2)
        return 0.9 * Mn

    def check(self, secmap, forces=None, drift=None, nst=11):
        if forces is None:
            forces, drift, _ = self.analyse(secmap)
        Kmaj = self._K_major(secmap)
        ratios = []
        E = self.E
        for idx, (m, (f, L, w)) in enumerate(zip(self.mem, forces)):
            kind = m[0]
            sec = self.S[secmap[m[1]]]
            Pr = -f[0]                        # f[0] > 0 pushes node i inwards = compression; CSI sign: compression < 0
            x = np.linspace(0, L, nst)
            M = -f[2] + f[1] * x - w * x ** 2 / 2   # moment along member (sagging +)
            Mmax = np.max(np.abs(M))
            lminor = self.F["beam_lminor"] if kind == "beam" else self.F["col_lminor"]
            Kx = Kmaj.get(idx, 1.0)
            # torsional buckling: SAP2000 25 results are reproduced with Kz = 2 for ground-storey columns, 1 elsewhere
            # and the LTB unbraced length (lminor * L) for beams
            Kz = 2.0 if (kind == "col" and m[4] == 1) else 1.0
            Pc = self._Pc(sec, Kx * L, lminor * L, Kz * lminor * L)
            # Cb over the governing unbraced segment (quarter points), Rm = 1
            Lb = lminor * L
            nseg = max(1, int(round(1 / lminor)))
            Cb = 3.0
            for k in range(nseg):
                xa = np.linspace(k * L / nseg, (k + 1) * L / nseg, 5)
                Ms = np.abs(-f[2] + f[1] * xa - w * xa ** 2 / 2)
                Cb = min(Cb, 12.5 * Ms.max() / (2.5 * Ms.max() + 3 * Ms[1] + 4 * Ms[2] + 3 * Ms[3] + 1e-12))
            Mc = self._Mc(sec, Lb, Cb)
            comp = max(0.0, -Pr) if Pr < 0 else 0.0
            # B1 (non-sway amplification, K1 = 1); Cm = 1 with transverse load, else 0.6 - 0.4 M1/M2
            if w:
                Cm = 1.0
            else:
                M1, M2 = sorted([M[0], M[-1]], key=abs)
                Cm = 0.6 - 0.4 * (M1 / M2) * (-1) if abs(M2) > 1e-9 else 1.0   # reverse curvature => M1/M2 > 0
            Pe1 = math.pi ** 2 * E * sec["I33"] / L ** 2
            B1 = max(1.0, Cm / (1 - comp / Pe1)) if comp else 1.0
            Mr = (B1 if kind == "col" else 1.0) * Mmax    # SAP2000 reports B1 for beams but its Mr matches the unamplified moment
            if comp:
                pr = comp / Pc
            else:
                pr = abs(Pr) / (0.9 * self.Fy * sec["A"])
            r = pr + 8 / 9 * Mr / Mc if pr >= 0.2 else pr / 2 + Mr / Mc
            if comp and USE_H13:   # H1.3 alternative: off by default (SAP2000 25 applies it only to a few members, rule not documented)
                Pc_ip = self._Pc(sec, Kx * L, 0.0)
                pip = comp / Pc_ip
                r_ip = pip + 8 / 9 * Mr / Mc if pip >= 0.2 else pip / 2 + Mr / Mc
                Pcy = self._Pc(sec, 0.0, lminor * L, Kz * lminor * L)
                Mc1 = self._Mc(sec, Lb, 1.0)
                r_op = comp / Pcy * (1.5 - 0.5 * comp / Pcy) + (Mr / (Cb * Mc1)) ** 2
                r = min(r, max(r_ip, r_op))
            Vn = 0.6 * self.Fy * sec["D"] * sec["TW"]                          # G2.1(a): Cv1 = 1, phi = 1 for rolled I (most)
            hw = sec["D"] - 2 * sec["TF"]
            phiv = 1.0 if hw / sec["TW"] <= 2.24 * math.sqrt(E / self.Fy) else 0.9
            rv = np.max(np.abs(f[[1, 4]])) / (phiv * Vn)
            ratios.append(dict(kind=kind, group=m[1], storey=m[4], pos=m[5], ratio=max(r, rv), pmm=r, shear=rv,
                               Pr=Pr, Mr=Mr / 12, Pc=Pc, Mc=Mc / 12, Kx=Kx, B1=B1, Cb=Cb))
        return ratios, drift


def evaluate(fr, secmap):
    """weight (lb), max stress ratio, max drift / limit."""
    ratios, drift = fr.check(secmap)
    rmax = max(r["ratio"] for r in ratios)
    dl = max(drift) / fr.F["drift_limit"] if fr.F["drift_limit"] else 0.0
    return fr.weight(secmap), rmax, dl, ratios
