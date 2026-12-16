# temporary: choose candidate breakpoint values for 3100-4000 rpm from the coarse cam grids (bilinear surrogate); candidates are then run directly
import json, os, itertools, sys
INS, EXS = [70, 80, 90, 100, 110, 120, 130], [83, 94, 105, 116, 128]
RPM = [3100, 3300, 3500, 3700, 3900, 4600]
AX_IN, ST_IN = [2900, 3100, 4000, 5000], [80, 70, 70, 88]
AX_EX, ST_EX = [3000, 3100, 3800, 4600], [87, 87, 87, 104]
def load(name):
    g = {}
    for l in open(os.path.expanduser("~/lv/" + name)):
        r = json.loads(l)
        if r["ro"] == 100.0: g[(r["rpm"], r["in_spread"], r["ex_spread"])] = r["fresh_pct"]
    return g
def lin(ax, val, x):
    for (a, va), (b, vb) in zip(zip(ax, val), zip(ax[1:], val[1:])):
        if a <= x <= b: return va + (vb - va) * (x - a) / (b - a)
def surf(g, rpm, i, e):
    i, e = min(max(i, 70), 130), min(max(e, 83), 128)
    a = max(k for k in range(len(INS) - 1) if INS[k] <= i); b = max(k for k in range(len(EXS) - 1) if EXS[k] <= e)
    u, v = (i - INS[a]) / (INS[a + 1] - INS[a]), (e - EXS[b]) / (EXS[b + 1] - EXS[b])
    f = lambda p, q: g[(rpm, INS[p], EXS[q])]
    return (1 - u) * (1 - v) * f(a, b) + u * (1 - v) * f(a + 1, b) + (1 - u) * v * f(a, b + 1) + u * v * f(a + 1, b + 1)
G = {"D": load("g_d.json"), "C": load("g_c.json")}
stock = {s: {r: surf(G[s], r, lin(AX_IN, ST_IN, r), lin(AX_EX, ST_EX, r)) for r in RPM} for s in G}
exact = {s: {r: G[s].get((r, lin(AX_IN, ST_IN, r), lin(AX_EX, ST_EX, r))) for r in RPM} for s in G}
print("stock: surrogate vs direct run"); [print("  ", s, " ".join(f"{r}:{stock[s][r]:.1f}/{exact[s][r] if exact[s][r] is None else round(exact[s][r],1)}" for r in RPM)) for s in G]
best = {s: {r: max(G[s][(r, i, e)] for i in INS for e in EXS) for r in RPM} for s in G}
def ratios(d, base):
    i31, e31, i40, e38 = d
    out = {}
    for s in G:
        for r in RPM:
            out[(s, r)] = surf(G[s], r, lin(AX_IN, [105, i31, i40, 88], r), lin(AX_EX, [e31, e31, e38, 104], r)) / base[s][r]
    return out
designs = list(itertools.product(range(70, 131, 5), [83, 85, 90, 95, 100, 105, 110, 115, 120, 125, 128], range(70, 111, 5), [83, 87, 90, 95, 100, 105]))
res = [(d, ratios(d, stock)) for d in designs]
mean = lambda q: sum(q.values()) / len(q)
def show(tag, d, q):
    print(f"{tag:26s} in3100 {d[0]:3d} ex3100 {d[1]:3d} in4000 {d[2]:3d} ex3800 {d[3]:3d} | mean {mean(q):.3f} min {min(q.values()):.3f} | " +
          "  ".join(s + " " + " ".join(f"{q[(s, r)]:.2f}" for r in RPM) for s in G))
print("ratio new / stock (surrogate) at", RPM)
for bound in (0, 0.90, 0.93, 0.95, 0.97, 0.99, 1.0):
    ok = [x for x in res if min(x[1].values()) >= bound]
    if ok: show(f"worst >= {bound:.2f}: best mean", *max(ok, key=lambda x: mean(x[1])))
show("max of the worst", *max(res, key=lambda x: (round(min(x[1].values()), 3), mean(x[1]))))
for d in [(105, 125, 70, 87), (105, 125, 70, 83), (70, 87, 70, 87)] + [tuple(int(v) for v in a.split(",")) for a in sys.argv[1:]]:
    show("given", d, ratios(d, stock))
print("best pair on the grid / stock (the limit if every rpm could have its own pair)")
[print("  ", s, " ".join(f"{r}:{best[s][r] / stock[s][r]:.2f}" for r in RPM)) for s in G]
