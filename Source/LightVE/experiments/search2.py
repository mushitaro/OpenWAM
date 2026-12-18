# Search the cells around 3100 rpm of the two VANOS maps (85 % row) for values that never fall below the stock map, in both model settings.
# Surrogate: trapped fresh air from the coarse cam grids (intake 70..130 step 10 x exhaust 83,94,105,116,128), bilinear in the two angles,
# at 3100..4000 rpm in 100 rpm steps and at 4600 rpm. The candidates this finds are then run directly with check_map.py.
import csv, datetime, itertools, json, os, sys
root = os.environ["OPENWAM_DATA_ROOT"]
INS, EXS = [70, 80, 90, 100, 110, 120, 130], [83, 94, 105, 116, 128]
RPM = [3100, 3200, 3300, 3400, 3500, 3600, 3700, 3800, 3900, 4000, 4600]
AX_IN, ST_IN = [2900, 3100, 4000, 5000], [80, 70, 70, 88]          # stock intake cells (85 % row) around the range
AX_EX, ST_EX = [3000, 3100, 3800, 4600], [87, 87, 87, 104]         # stock exhaust cells
CACHE = {"D": os.path.expanduser("~/lv/g_d.json"), "C": os.path.expanduser("~/lv/g_c.json")}   # work files of cam_grid.py (same cells as its results.csv)
def load(path):
    g = {}
    for l in open(path):
        r = json.loads(l)
        if r["ro"] == 100.0: g[(r["rpm"], r["in_spread"], r["ex_spread"])] = r["fresh_pct"]
    return g
def lin(ax, val, x):
    for (a, va), (b, vb) in zip(zip(ax, val), zip(ax[1:], val[1:])):
        if a <= x <= b: return va + (vb - va) * (x - a) / (b - a)
def surf(g, rpm, i, e):
    a = min(int((i - 70) // 10), 5); b = max(k for k in range(4) if EXS[k] <= e)
    u, v = (i - INS[a]) / 10, (e - EXS[b]) / (EXS[b + 1] - EXS[b])
    f = lambda p, q: g[(rpm, INS[p], EXS[q])]
    return (1 - u) * (1 - v) * f(a, b) + u * (1 - v) * f(a + 1, b) + (1 - u) * v * f(a, b + 1) + u * v * f(a + 1, b + 1)
G = {s: load(p) for s, p in CACHE.items()}
stock = {s: {r: surf(G[s], r, lin(AX_IN, ST_IN, r), lin(AX_EX, ST_EX, r)) for r in RPM} for s in G}
near = lambda g, r, i, e: next(v for (rr, ii, ee), v in g.items() if rr == r and abs(ii - i) < 0.05 and abs(ee - e) < 0.05)   # the stock cell as it was run
direct = {s: {r: near(G[s], r, lin(AX_IN, ST_IN, r), lin(AX_EX, ST_EX, r)) for r in RPM} for s in G}
def ratios(d):
    i31, e31, i40, e38 = d
    return {(s, r): surf(G[s], r, lin(AX_IN, [105, i31, i40, 88], r), lin(AX_EX, [125, e31, e38, 104], r)) / stock[s][r] for s in G for r in RPM}
designs = itertools.product(range(70, 131), range(83, 129), range(70, 81, 2), range(83, 92, 2))
res = [(d, ratios(d)) for d in designs]
worst = lambda q, ss="DC": min(v for (s, r), v in q.items() if s in ss)
g31 = lambda q, ss="DC": min(q[(s, 3100)] for s in ss)
mean = lambda q, ss="DC": sum(v for (s, r), v in q.items() if s in ss) / sum(1 for (s, r) in q if s in ss)
out, rows = [], []
out.append("stock map, trapped fresh air: surrogate / direct run")
for s in G: out.append(f"  {s}  " + "  ".join(f"{r}: {stock[s][r]:.1f}/{direct[s][r]:.1f}" for r in RPM))
out += ["", f"designs {len(res)}: intake 3100 rpm 70..130, exhaust 3100 rpm 83..128 (1 degree steps), intake 4000 rpm 70..80, exhaust 3800 rpm 83..91 (2 degree steps)",
        "ratio = changed map / stock map at " + " ".join(str(r) for r in RPM), ""]
def show(tag, d, q):
    rows.append({"case": tag, "in3100": d[0], "ex3100": d[1], "in4000": d[2], "ex3800": d[3], **{f"{s}_{r}": round(q[(s, r)], 4) for s in G for r in RPM}})
    out.append(f"{tag:44s} in3100 {d[0]:3d} ex3100 {d[1]:3d} in4000 {d[2]:2d} ex3800 {d[3]:2d} | 3100: D {q[('D', 3100)]:.3f} C {q[('C', 3100)]:.3f} | worst D {worst(q, 'D'):.3f} C {worst(q, 'C'):.3f} | mean {mean(q):.3f}")
    for s in G: out.append(f"        {s}  " + " ".join(f"{q[(s, r)]:.2f}" for r in RPM))
for ss, name in (("DC", "both settings"), ("D", "setting D only"), ("C", "setting C only")):
    for t in (1.0, 0.99, 0.98, 0.97, 0.95, 0.90):
        ok = [x for x in res if worst(x[1], ss) >= t]
        if ok: show(f"{name}, never below {t:.2f}: most at 3100", *max(ok, key=lambda x: (round(g31(x[1], ss), 3), mean(x[1], ss))))
    ok = [x for x in res if worst(x[1], ss) >= 1.0]
    if ok: show(f"{name}, never below 1.00: best mean", *max(ok, key=lambda x: mean(x[1], ss)))
    out.append("")
show("stock cells with exhaust 3800 rpm at 83", (70, 87, 70, 83), ratios((70, 87, 70, 83)))
show("valley best at 3100 rpm (for comparison)", (105, 125, 70, 87), ratios((105, 125, 70, 87)))
text = "\n".join(out); print(text)
folder = os.path.join(root, "active", "light_ve_map_search_3100_" + datetime.datetime.now().strftime("%Y%m%d"))
if os.path.exists(os.path.join(folder, "REPORT.md")): raise SystemExit("already written: " + folder)
os.makedirs(folder, exist_ok=True)
with open(os.path.join(folder, "cases.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
with open(os.path.join(folder, "REPORT.md"), "w", encoding="utf-8", newline="\n") as f:
    f.write("# 3100rpmまわりのVANOSマップのセルの探索（純正以下にならない値）\n\n"
            "- 目的: 吸気 KF_EVAN1_SOLL の3100・4000rpm、排気 KF_AVAN1_SOLL の3100・3800rpmのセル（85%行）を総当たりし、3100〜4600rpmのどこでも捕捉新気が純正のマップ以下にならない値を探す（運営者の指示）。\n"
            f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
            "- 入力: 総当たりの結果 light_ve_cam_grid_{hi_open,wot,mid,mid100}_*（全開、3100〜4000rpmを100rpm刻みと4600rpm、設定DとC）。吸気2900rpmは105、排気3000rpmは125（変更案の値）、吸気5000rpmと排気4600rpmは純正。\n"
            "- 方法: 各回転数の35組の表を2つの角度で直線補間したシミュレーション。直接回した値ではない。ここで出た候補は check_map.py で直接回して確かめる（light_ve_map_check_*）。\n"
            "- 比は捕捉新気の「変更後 ÷ 純正」。設定の定義は Source/LightVE/README.md。\n\n"
            "```\n" + text + "\n```\n\n## 作り方（この1回のための手順。リポジトリには置いていない）\n\n```python\n" + open(__file__, encoding="utf-8").read() + "```\n")
print("\nwritten:", folder)
