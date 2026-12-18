# Search the cells at 3100 rpm and above of the 15 to 30 % rows of the two VANOS maps for values that never fall below the stock map.
# Surrogate: trapped fresh air from the coarse cam grids of each fill-table row (bilinear in the two angles) at 3100, 3300, 3500, 3700, 3900 and 4600 rpm.
# The opening factor is 1 at these rpm, so a fill-table row is the VANOS row of the same number. Candidates are then run directly with check_map.py.
import csv, datetime, itertools, json, os, sys
repo = os.path.expanduser("~/mnt/OpenWAM"); root = os.environ["OPENWAM_DATA_ROOT"]
sys.path.insert(0, os.path.join(repo, "CSL_Simulator", "backend"))
from app.calibration_maps import load_maps
m = load_maps(os.path.join(root, "active", "app_data")); s_in, s_ex = m["kf_evan1_soll"], m["kf_avan1_soll"]
INS, EXS = [70, 80, 90, 100, 110, 120, 130], [83, 94, 105, 116, 128]
RPM = [3100, 3300, 3500, 3700, 3900, 4600]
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
def angles(y, d, rpm):                  # d = (intake 3100, exhaust 3100, intake 4000, exhaust 3800); the cells at 5000 (intake) and 4600 (exhaust) stay stock
    i31, e31, i40, e38 = d; i50, e46 = cell(s_in, y, 5000), cell(s_ex, y, 4600)
    i = i31 + (i40 - i31) * (rpm - 3100) / 900 if rpm <= 4000 else i40 + (i50 - i40) * (rpm - 4000) / 1000
    e = e31 + (e38 - e31) * (rpm - 3100) / 700 if rpm <= 3800 else e38 + (e46 - e38) * (rpm - 3800) / 800
    return i, e
out, rows = [], []
for y, ro in ((30, 30.0), (25, 25.0), (20, 20.0), (15, 14.99)):
    sets = [s for s in G if (3300, ro, 70, 83) in G[s]]
    st = tuple(cell(t, y, r) for t, r in ((s_in, 3100), (s_ex, 3100), (s_in, 4000), (s_ex, 3800)))
    base = {(s, r): surf(G[s], r, ro, *angles(y, st, r)) for s in sets for r in RPM}
    def ratios(d): return {k: surf(G[k[0]], k[1], ro, *angles(y, d, k[1])) / base[k] for k in base}
    opt = lambda vals, v: sorted(set(vals) | {int(v)})            # the stock value of this row is always one of the choices
    res = [(d, ratios(d)) for d in itertools.product(opt(range(70, 131, 5), st[0]), opt((83, 85, 90, 95, 100, 105, 110, 115, 120, 125, 128), st[1]), opt(range(70, 111, 5), st[2]), opt((83, 85, 87, 90, 93, 95, 100), st[3]))]
    worst = lambda q: min(q.values()); mean = lambda q: sum(q.values()) / len(q); g31 = lambda q: min(q[(s, 3100)] for s in sets)
    out.append(f"row {y} %  settings {'+'.join(sets)}  stock cells: intake 3100 {st[0]:.0f}, exhaust 3100 {st[1]:.0f}, intake 4000 {st[2]:.0f}, exhaust 3800 {st[3]:.0f}   ratio = changed / stock at {RPM}")
    def show(tag, d, q):
        rows.append({"row": y, "case": tag, "in3100": d[0], "ex3100": d[1], "in4000": d[2], "ex3800": d[3], **{f"{s}_{r}": round(q[(s, r)], 4) for s in sets for r in RPM}})
        out.append(f"   {tag:30s} in3100 {d[0]:3d} ex3100 {d[1]:3d} in4000 {d[2]:3d} ex3800 {d[3]:3d} | worst {worst(q):.3f} mean {mean(q):.3f} | " + "  ".join(s + " " + " ".join(f"{q[(s, r)]:.2f}" for r in RPM) for s in sets))
    for t in (1.0, 0.99, 0.97):
        ok = [x for x in res if worst(x[1]) >= t]
        show(f"never below {t:.2f}: best mean", *max(ok, key=lambda x: mean(x[1])))
        show(f"never below {t:.2f}: most at 3100", *max(ok, key=lambda x: (round(g31(x[1]), 3), mean(x[1]))))
    show("no limit: best mean", *max(res, key=lambda x: mean(x[1])))
    out.append("")
text = "\n".join(out); print(text)
folder = os.path.join(root, "active", "light_ve_map_search_part_load_" + datetime.datetime.now().strftime("%Y%m%d"))
if os.path.exists(os.path.join(folder, "REPORT.md")): raise SystemExit("already written: " + folder)
os.makedirs(folder, exist_ok=True)
with open(os.path.join(folder, "cases.csv"), "w", newline="", encoding="utf-8") as f:
    keys = sorted({k for r in rows for k in r}, key=lambda k: (k not in ("row", "case", "in3100", "ex3100", "in4000", "ex3800"), k))
    w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
with open(os.path.join(folder, "REPORT.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("# 15〜30%行の3100rpmから上のセルの探索（純正以下にならない値）\n\n"
            "- 目的: VANOSマップの15・20・25・30%行で、吸気の3100・4000rpm、排気の3100・3800rpmのセルを総当たりし、3100〜4600rpmのどこでも捕捉新気が純正のマップ以下にならない値を探す。\n"
            f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
            "- 入力: 総当たりの結果 light_ve_cam_grid_ro30_25_20_15_*・light_ve_cam_grid_mid_ro30_25_20_15_*（設定D、4行）と light_ve_cam_grid_ro30_15_*・light_ve_cam_grid_mid_ro30_15_*（設定C、30%と15%の2行）。\n"
            "- 方法: 各回転数の35組の表を2つの角度で直線補間したシミュレーション。直接回した値ではない。25%行と20%行は設定Dだけ。候補は check_map.py で直接回して確かめる。\n"
            "- 比は捕捉新気の「変更後 ÷ 純正」。吸気5000rpmと排気4600rpmのセルは純正のまま。\n\n"
            "```\n" + text + "\n```\n\n## 作り方（この1回のための手順。リポジトリには置いていない）\n\n```python\n" + open(__file__, encoding="utf-8").read() + "```\n")
print("written:", folder)
