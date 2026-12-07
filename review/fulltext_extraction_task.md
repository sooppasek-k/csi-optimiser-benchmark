## The task

Data extraction for a systematic review of studies that couple optimisation with ETABS or SAP2000. Each item is an extract of one paper's full text (title page plus paragraphs that mention the program, API, algorithm, design code, analyses, settings). Answer from the text only; null if the text does not say.
- elig: "include" if the study runs an optimisation (search over design variables) in which ETABS or SAP2000 analyses or code-checks candidates automatically; "exclude" otherwise (e.g. program only used afterwards, manual parametric study, model updating/damage detection, sensor placement).
- why: if exclude, short reason.
- prog: "SAP2000", "ETABS", "both", "other".
- ver: program version as written (e.g. "SAP2000 v20"), else null.
- lang: language/tool driving the program: "MATLAB", "Python", "C#/.NET", "VBA/VB", "Grasshopper/Rhino", "other", "not stated".
- link: "OAPI/API", "text/database files", "other", "not stated".
- alg: algorithms used (short list).
- cls: "metaheuristic", "gradient/mathematical programming", "ML/surrogate-assisted", "rule-based/optimality criteria", "hybrid".
- dcode: design code(s) used for checks (e.g. "AISC 360-16 LRFD", "Eurocode 3"), else "not stated".
- check: who performs member code checks: "program design module", "own code", "none/only analysis", "not stated".
- struct: "steel frame", "RC frame", "truss/space truss", "dome/shell/grid", "bridge", "tall building system", "other".
- var: "member sizing", "topology/layout", "device parameters", "shape/geometry", "other".
- nanal: number of structural analyses (or function evaluations) per run as a number if stated, else null.
- nruns: number of independent runs per algorithm, number or null.
- time: computing time reported (short text) or null.
- shear: shear deformation setting: "included", "neglected", "not stated".
- pdelta: second-order/P-Delta: "considered", "not considered", "not stated".
- bench: "yes" if the study re-uses a published benchmark problem (name it in 'benchname'), else "no".
- benchname: short.
- avail: "yes" if code or models are said to be openly available (repository/supplement), else "no".
Hard cases: if both ETABS/SAP2000 and another solver (OpenSees, own FE) appear, prog is the one used inside the loop; if the loop uses only the other solver, elig "exclude".

## The fields

- "elig": one of "include", "exclude"
- "why": text
- "prog": one of "SAP2000", "ETABS", "both", "other"
- "ver": text
- "lang": one of "MATLAB", "Python", "C#/.NET", "VBA/VB", "Grasshopper/Rhino", "other", "not stated"
- "link": one of "OAPI/API", "text/database files", "other", "not stated"
- "alg": text
- "cls": one of "metaheuristic", "gradient/mathematical programming", "ML/surrogate-assisted", "rule-based/optimality criteria", "hybrid"
- "dcode": text
- "check": one of "program design module", "own code", "none/only analysis", "not stated"
- "struct": one of "steel frame", "RC frame", "truss/space truss", "dome/shell/grid", "bridge", "tall building system", "other"
- "var": one of "member sizing", "topology/layout", "device parameters", "shape/geometry", "other"
- "nanal": a number
- "nruns": a number
- "time": text
- "shear": one of "included", "neglected", "not stated"
- "pdelta": one of "considered", "not considered", "not stated"
- "bench": one of "yes", "no"
- "benchname": text
- "avail": one of "yes", "no"
- "quote": four to ten words in a row, copied from the item, on which the answer rests; null where it rests on something that the item leaves out
