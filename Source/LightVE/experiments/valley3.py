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
G = {"D": load("g_rail_D.jsonl"), "C": load("g_rail_C.jsonl")}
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
SETS = {11: [(100, 110, 120, 128, 105, 115, 115), (100, 100, 120, 128, 105, 115, 115), (100, 105, 115, 128, 105, 115, 115), (100, 110, 120, 128, 105, 115, 120)],
        7.6: [(105, 110, 120, 128, 105, 115, 115), (105, 105, 120, 128, 105, 115, 115), (105, 105, 115, 128, 105, 115, 115), (105, 110, 120, 128, 105, 115, 120)],
        4.8: [(110, 110, 120, 128, 105, 115, 115), (110, 110, 110, 128, 105, 115, 115), (110, 110, 120, 128, 110, 115, 115), (110, 110, 115, 128, 105, 115, 115), (110, 110, 120, 128, 105, 115, 120)],
        2.4: [(110, 110, 120, 128, 110, 115, 115), (115, 115, 120, 128, 110, 115, 115), (115, 115, 115, 128, 110, 115, 115), (115, 115, 120, 128, 115, 115, 115), (115, 115, 120, 128, 115, 115, 120), (115, 115, 120, 128, 105, 115, 115)],
        1.6: [(120, 120, 120, 128, 115, 115, 128), (120, 120, 120, 128, 115, 115, 115), (120, 120, 120, 128, 115, 115, 120), (120, 120, 120, 128, 110, 115, 115), (120, 120, 120, 128, 120, 120, 128)]}
for y, ro in ((11, 10.01), (7.6, 7.5), (4.8, 5.0), (2.4, 3.2), (2.4, 2.39), (1.6, 1.61)):
    st = (cell(s_in, y, 2200), cell(s_in, y, 2700), cell(s_in, y, 2900), cell(s_ex, y, 2100), cell(s_ex, y, 2400), cell(s_ex, y, 2700), cell(s_ex, y, 2900))
    print(f"row {y} % read at RO {ro}", flush=True)
    for tag, c in [("stock", st)] + [("set %d" % k, c) for k, c in enumerate(SETS[y])]:
        q = ratios(y, ro, c)
        print(f"   {tag:7s} in {c[:3]} ex {c[3:]} | worst {min(q.values()):.3f} mean {sum(q.values()) / len(q):.3f} | " +
              "  ".join(s_ + " " + " ".join(f"{q[(s_, r)]:.3f}" for r in (2100, 2200, 2400, 2700, 2900)) for s_ in ("D", "C") if (s_, 2100) in q), flush=True)
print("stock at 3000/3100/3800/4000/4600:")
for y in (15, 11, 7.6, 4.8, 2.4, 1.6, 1.2):
    print(f"  row {y}: intake 2900/3100/4000/5000 {[cell(s_in, y, r) for r in (2900, 3100, 4000, 5000)]}  exhaust 3000/3100/3800/4600/5200 {[cell(s_ex, y, r) for r in (3000, 3100, 3800, 4600, 5200)]}  intake 1400/1600/1800 {[cell(s_in, y, r) for r in (1400, 1600, 1800)]} exhaust 1300 {cell(s_ex, y, 1300)}")
print("load axis", s_in["y_axis"])
