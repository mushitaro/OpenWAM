# temporary: cells at and below 2900 rpm for the 15 to 30 % rows, from the coarse cam grids (bilinear surrogate in the two angles).
# The opening factor below 2400 rpm is ignored here (each fill-table row is read as the VANOS row of the same number); the direct check uses the exact lookup.
import itertools, json, os, sys
repo = os.path.expanduser("~/mnt/OpenWAM"); root = os.environ["OPENWAM_DATA_ROOT"]
sys.path.insert(0, os.path.join(repo, "CSL_Simulator", "backend"))
from app.calibration_maps import load_maps
m = load_maps(os.path.join(root, "active", "app_data")); s_in, s_ex = m["kf_evan1_soll"], m["kf_avan1_soll"]
INS, EXS = [70, 80, 90, 100, 110, 120, 130], [83, 94, 105, 116, 128]
def load(name):
    g = {}
    for l in open(os.path.expanduser("~/lv/" + name)):
        r = json.loads(l); g[(r["rpm"], round(r["ro"], 2), r["in_spread"], r["ex_spread"])] = r["fresh_pct"]
    return g
G = {"D": load("g_d.json"), "C": load("g_c.json")}
def surf(g, rpm, ro, i, e):
    i, e = min(max(i, 70), 130), min(max(e, 83), 128)
    a = min(int((i - 70) // 10), 5); b = max(k for k in range(4) if EXS[k] <= e)
    u, v = (i - INS[a]) / 10, (e - EXS[b]) / (EXS[b + 1] - EXS[b])
    f = lambda p, q: g[(rpm, ro, INS[p], EXS[q])]
    return (1 - u) * (1 - v) * f(a, b) + u * (1 - v) * f(a + 1, b) + (1 - u) * v * f(a, b + 1) + u * v * f(a + 1, b + 1)
row = lambda t, y: min(range(len(t["y_axis"])), key=lambda k: abs(t["y_axis"][k] - y))
cell = lambda t, y, rpm: t["values"][row(t, y)][t["x_axis"].index(rpm)]
I_AX, E_AX = list(range(70, 131, 5)), [83, 85, 90, 95, 100, 105, 110, 115, 120, 125, 128]
def angles(y, c):                       # c = (i2200, i2700, i2900, e2100, e2400, e2700, e2900) -> angles at the five fill-table rpm of the valley
    i18 = cell(s_in, y, 1800); i22, i27, i29, e21, e24, e27, e29 = c
    return {2100: (i18 + 0.75 * (i22 - i18), e21), 2200: (i22, e21 + (e24 - e21) / 3), 2400: (i22 + 0.4 * (i27 - i22), e24), 2700: (i27, e27), 2900: (i29, e29)}
def ratios(y, ro, c, nodes=(2100, 2200, 2400, 2700, 2900)):
    a = angles(y, c); out = {}
    for s in G:
        if (2100, ro, 70, 83) not in G[s]: continue
        for rpm in nodes: out[(s, rpm)] = surf(G[s], rpm, ro, *a[rpm]) / max(G[s][(rpm, ro, i, e)] for i in INS for e in EXS)
    return out
key = lambda q: (round(min(q.values()), 3), sum(q.values()))
SAME = (90, 105, 105, 128, 115, 120, 125)
for y, ro in ((30, 30.0), (25, 25.0), (20, 20.0), (15, 14.99)):
    b27 = max(itertools.product(I_AX, E_AX), key=lambda p: key(ratios(y, ro, (90, p[0], 105, 128, 115, p[1], 125), (2700,))))
    b29 = max(itertools.product(I_AX, E_AX), key=lambda p: key(ratios(y, ro, (90, 105, p[0], 128, 115, 120, p[1]), (2900,))))
    b = max(itertools.product(I_AX, E_AX, E_AX), key=lambda p: key(ratios(y, ro, (p[0], b27[0], 105, p[1], p[2], 120, 125), (2100, 2200, 2400))))
    own = (b[0], b27[0], b29[0], b[1], b[2], b27[1], b29[1])
    print(f"row {y} %   stock intake 1800/2200/2700/2900: {[cell(s_in, y, r) for r in (1800, 2200, 2700, 2900)]}  exhaust 2100/2400/2700/2900/3000: {[cell(s_ex, y, r) for r in (2100, 2400, 2700, 2900, 3000)]}", flush=True)
    for tag, c in (("same cells as the 45-85 % rows", SAME), ("best cells for this row", own)):
        q = ratios(y, ro, c)
        print(f"   {tag:31s} in {c[:3]} ex {c[3:]} | worst {min(q.values()):.3f} mean {sum(q.values()) / len(q):.3f} | " +
              "  ".join(s + " " + " ".join(f"{q[(s, r)]:.3f}" for r in (2100, 2200, 2400, 2700, 2900)) for s in ("D", "C") if (s, 2100) in q), flush=True)
