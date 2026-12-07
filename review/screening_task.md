## The task

Screening for a systematic review of studies that couple an OPTIMISATION ALGORITHM with ETABS or SAP2000 to design structures.
Read title, keywords and abstract. Answer:
- inc: "yes" if the study runs an optimisation algorithm (metaheuristic, gradient/mathematical programming, surrogate- or ML-driven search, exhaustive/enumerative search done by a program) whose candidate designs are analysed or code-checked in ETABS or SAP2000 automatically (API/OAPI, script, MATLAB/Python/C#/VBA link, plug-in, or clearly automated loop). "maybe" if an algorithm and ETABS/SAP2000 are both used but the abstract does not make clear that they are coupled, or that the algorithm searches design variables. "no" if ETABS/SAP2000 is only used for analysis/comparison, if "optimum/optimal" is used loosely (e.g. comparing a few manual cases, parametric study by hand), or if neither ETABS nor SAP2000 is used.
- prog: which program is used: "ETABS", "SAP2000", "both", "neither/unclear".
- var: the design variables optimised: "member sizing", "topology/layout", "damper/isolator/device", "geometry/shape", "other", "none".
- alg: the algorithm(s) named, short (e.g. "GA", "TLBO", "PSO+SLSQP"); "none" if none.
- link: how the program is driven: "OAPI/API", "script/other automation", "manual", "unclear".
Hard cases: SAP2000/ETABS used only to verify an optimum found with another solver -> inc "maybe". Retracted or conference review -> inc "no". Damper or isolator parameter optimisation with ETABS/SAP2000 in the loop -> inc "yes", var "damper/isolator/device".

## The fields

- "inc": one of "yes", "maybe", "no"
- "prog": one of "ETABS", "SAP2000", "both", "neither/unclear"
- "var": one of "member sizing", "topology/layout", "damper/isolator/device", "geometry/shape", "other", "none"
- "alg": text
- "link": one of "OAPI/API", "script/other automation", "manual", "unclear"
- "quote": four to ten words in a row, copied from the item, on which the answer rests; null where it rests on something that the item leaves out
