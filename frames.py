"""
frames.py -- literature benchmark steel frames (Degertekin 2008, SMO 35:393-401; data from his Figs 3, 5, 8 and Tables 1-3),
built identically in ETABS 21 and SAP2000 25 through the OAPI.

Step 2b of the review benchmark: before any optimisation, evaluate the PUBLISHED optimum designs (GA, ACO, HS) in both
programs with AISC 360-16 LRFD, Effective Length method, to see whether the commercial code checks confirm them.

Units: kip, ft.  Planar frames in the X-Z plane, out-of-plane DOF restrained at every joint.
"""
import re

# W-shape name -> nominal weight (lb/ft), e.g. W14X90 -> 90
def nominal(sec):
    return float(sec.upper().split("X")[1])


def _w(s):
    return s.replace("×", "X").replace(" ", "").upper()


FRAMES = {
    # ---------------------------------------------------------------- two-bay, three-storey (Fig. 3, Table 1)
    "D3": dict(
        title="Two-bay three-storey frame (Pezeshk et al. 2000; Camp et al. 2005; Degertekin 2008)",
        spans=[36.0, 36.0], heights=[10.0, 10.0, 10.0],
        E=29000.0, Fy=36.0, Fu=58.0,                      # ksi
        drift_limit=None,                                   # no displacement constraint
        beam_lminor=0.167, col_lminor=1.0,
        # groups: 1 = all beams, 2 = all columns
        beam_group=lambda floor, bay, nfl: 1,
        col_group=lambda storey, line, nlines: 2,
        udl=lambda floor, bay, nfl: 2.8,                    # kip/ft on every beam
        lateral=[5.0, 5.0, 2.5],                            # kip at floors 1..3 (left joint)
        designs={"GA (Pezeshk 2000)": ["W24X62", "W10X60"],
                 "ACO (Camp 2005)": ["W24X62", "W10X60"],
                 "HS (Degertekin 2008)": ["W21X62", "W10X54"]},
        published_lb={"GA (Pezeshk 2000)": 18792, "ACO (Camp 2005)": 18792, "HS (Degertekin 2008)": 18292},
    ),
    # ---------------------------------------------------------------- one-bay, ten-storey (Fig. 5, Table 2)
    "D10": dict(
        title="One-bay ten-storey frame (Pezeshk et al. 2000; Camp et al. 2005; Degertekin 2008)",
        spans=[30.0], heights=[15.0] + [12.0] * 9,
        E=29000.0, Fy=36.0, Fu=58.0,
        drift_limit=1 / 300,
        beam_lminor=0.2, col_lminor=1.0,
        # columns: group 1 storeys 1-2, 2: 3-4, 3: 5-6, 4: 7-8, 5: 9-10
        col_group=lambda storey, line, nlines: (storey - 1) // 2 + 1,
        # beams: group 6 floors 1-3, 7: 4-6, 8: 7-9, 9: roof
        beam_group=lambda floor, bay, nfl: 9 if floor == nfl else 6 + (floor - 1) // 3,
        udl=lambda floor, bay, nfl: 3.0 if floor == nfl else 6.0,
        lateral=[10.0] * 9 + [5.0],
        designs={"GA (Pezeshk 2000)": ["W14X233", "W14X176", "W14X159", "W14X99", "W12X79", "W33X118", "W30X90", "W27X84", "W24X55"],
                 "ACO (Camp 2005)": ["W14X233", "W14X176", "W14X145", "W14X99", "W12X65", "W30X108", "W30X90", "W27X84", "W21X44"],
                 "HS (Degertekin 2008)": ["W14X211", "W14X176", "W14X145", "W14X90", "W14X61", "W33X118", "W30X99", "W24X76", "W18X46"]},
        published_lb={"GA (Pezeshk 2000)": 65136, "ACO (Camp 2005)": 62610, "HS (Degertekin 2008)": 61864},
    ),
    # ---------------------------------------------------------------- three-bay, twenty-four-storey (Fig. 8, Table 3)
    "D24": dict(
        title="Three-bay twenty-four-storey frame (Davison & Adams 1974; Camp et al. 2005; Degertekin 2008)",
        spans=[20.0, 12.0, 28.0], heights=[12.0] * 24,
        E=29732.0, Fy=33.4, Fu=58.0,
        drift_limit=1 / 300,
        beam_lminor=1.0, col_lminor=1.0,                    # "all members unbraced along their lengths"
        # beams: 1 = outer bays, floors 1-23; 2 = outer bays, roof; 3 = middle bay, floors 1-23; 4 = middle bay, roof
        beam_group=lambda floor, bay, nfl: (2 if floor == nfl else 1) if bay in (0, 2) else (4 if floor == nfl else 3),
        # columns: exterior lines 0 and 3 -> groups 5..12 (3 storeys each); interior lines 1 and 2 -> 13..20
        col_group=lambda storey, line, nlines: (5 if line in (0, nlines - 1) else 13) + (storey - 1) // 3,
        # w1 roof, w2 left bay, w3 middle bay, w4 right bay (lb/ft -> kip/ft)
        udl=lambda floor, bay, nfl: 0.300 if floor == nfl else (0.436, 0.474, 0.408)[bay],
        lateral=[5.76185] * 24,
        designs={"ACO (Camp 2005)": [_w(s) for s in ["W30×90", "W8×18", "W24×55", "W8×21", "W14×145", "W14×132", "W14×132", "W14×132",
                                                     "W14×68", "W14×53", "W14×43", "W14×43", "W14×145", "W14×145", "W14×120", "W14×90",
                                                     "W14×90", "W14×61", "W14×30", "W14×26"]],
                 "HS (Degertekin 2008)": [_w(s) for s in ["W30×90", "W10×22", "W18×40", "W12×16", "W14×176", "W14×176", "W14×132", "W14×109",
                                                          "W14×82", "W14×74", "W14×34", "W14×22", "W14×145", "W14×132", "W14×109", "W14×82",
                                                          "W14×61", "W14×48", "W14×30", "W14×22"]]},
        published_lb={"ACO (Camp 2005)": 220465, "HS (Degertekin 2008)": 214860},
    ),
}


def group_ids(F):
    """ordered list of group numbers used by the frame (designs list sections in this order)"""
    nfl, nl = len(F["heights"]), len(F["spans"]) + 1
    g = set()
    for s in range(1, nfl + 1):
        for line in range(nl):
            g.add(F["col_group"](s, line, nl))
        for bay in range(len(F["spans"])):
            g.add(F["beam_group"](s, bay, nfl))
    return sorted(g)
