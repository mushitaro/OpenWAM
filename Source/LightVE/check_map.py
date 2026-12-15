"""Check proposed VANOS map cells against the stock map: light_ve with the angles the DME would interpolate at each point.

usage: python check_map.py name=<label> in=2200:90,2700:105 ex=2100:128,2400:115 [rows=45,65,85] [rpm=2100,...,5300] [ro=100]
                           [jobs=4] [cache=<file> budget=<seconds>] [any light_ve key=value]
       python check_map.py name=<label> cells=<file.json> [rpm=...] [ro=...] ...

in= / ex= replace the listed breakpoints (rpm:display angle) of the intake / exhaust map in the listed load rows; every other
cell stays stock. cells= gives every changed cell in a file instead, so each load row can have its own values:
{"intake": {"45": {"2200": 90}, "30": {"2200": 90, "3100": 100}}, "exhaust": {...}} (load row -> rpm -> display angle).
The angles at an operating point come from the interpolation the project uses for the DME maps
(app.calibration_maps.vanos_target) at aq_rel = opening x factor(rpm), so points between breakpoints get the angles the
DME would command. rows= are rows of the VANOS maps (aq_rel), ro= are rows of the fill table.
Writes results.csv, map.json (the changed rows, stock and new) and REPORT.md once, at the end, to
active/light_ve_map_check_<label>_<date>; an existing result is never overwritten.
The model runs at the state the ECU table refers to (960.5 mbar, 20 degC) unless p_amb= / T_amb= are given.
With cache= finished cells are kept in a work file, so a run stopped by budget= continues where it left off.
"""
import concurrent.futures as cf, copy, csv, datetime, hashlib, json, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "CSL_Simulator", "backend"))
from app.calibration_maps import load_maps, vanos_target          # noqa: E402
from app.project_storage import data_root, ensure_headroom, project_dir  # noqa: E402
from sweep import exe, ro_factor, run                             # noqa: E402

LIMITS = {"kf_evan1_soll": (70, 130), "kf_avan1_soll": (83, 128)}   # what the DME maps can hold (display angle, 1 degree steps)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def changed(stock, per_row, key):
    """A copy of one map with the listed cells replaced. per_row: {load row of the map: {rpm breakpoint: display angle}}."""
    new = copy.deepcopy(stock)
    lo, hi = LIMITS[key]
    for row, cells in per_row.items():
        for rpm, angle in cells.items():
            if rpm not in new["x_axis"]:
                raise SystemExit(f"{key}: {rpm:g} rpm is not a breakpoint of this map: {new['x_axis']}")
            if angle != round(angle) or not lo <= angle <= hi:
                raise SystemExit(f"{key}: {angle:g} is outside what the map can hold ({lo} to {hi}, whole degrees)")
            new["values"][new["y_axis"].index(row)][new["x_axis"].index(rpm)] = angle
    return new


def main():
    kv = dict(a.split("=", 1) for a in sys.argv[1:])
    name, jobs = kv.pop("name", ""), int(kv.pop("jobs", os.cpu_count() or 1))
    cells_in = {float(k): float(v) for k, v in (c.split(":") for c in kv.pop("in", "").split(",") if c)}
    cells_ex = {float(k): float(v) for k, v in (c.split(":") for c in kv.pop("ex", "").split(",") if c)}
    rows_want, cells_file = [float(x) for x in kv.pop("rows", "45,65,85").split(",")], kv.pop("cells", None)
    rpms = [float(x) for x in kv.pop("rpm", "2100,2200,2400,2700,2900,3100,3900,4600,5300").split(",")]
    ro_want = [float(x) for x in kv.pop("ro", "100").split(",")]
    cache, budget = kv.pop("cache", None), float(kv.pop("budget", "inf"))
    kv.setdefault("p_amb", "96050"); kv.setdefault("T_amb", "293.15")   # the table's reference state (RF_PT_KORR = 1)
    extra = [f"{k}={v}" for k, v in kv.items()]
    ensure_headroom()
    stamp = datetime.datetime.now().strftime("%Y%m%d")
    folder = str(project_dir("active", "_".join(x for x in ("light_ve_map_check", name, stamp) if x)))
    done = os.path.join(folder, "REPORT.md")
    if os.path.exists(done) and os.path.getsize(done) > 0:
        raise SystemExit(f"results already exist in {folder}: pass name=<label> to write a new folder")
    data_dir = os.path.join(str(data_root()), "active", "app_data")
    maps = load_maps(data_dir)
    rf, stock_in, stock_ex = maps["kf_rf_soll"], maps["kf_evan1_soll"], maps["kf_avan1_soll"]
    near = lambda r: min(stock_in["y_axis"], key=lambda y: abs(y - float(r)))      # the load row of the maps nearest to a number
    if cells_file:
        spec = json.load(open(cells_file, encoding="utf-8"))
        per_in, per_ex = ({near(y): {float(r): float(a) for r, a in c.items()} for y, c in spec.get(k, {}).items()} for k in ("intake", "exhaust"))
    else:
        per_in, per_ex = {near(r): cells_in for r in rows_want}, {near(r): cells_ex for r in rows_want}
    rows = sorted(set(per_in) | set(per_ex))
    new_in, new_ex = changed(stock_in, per_in, "kf_evan1_soll"), changed(stock_ex, per_ex, "kf_avan1_soll")
    ros = [min(rf["y_axis"], key=lambda y: abs(y - r)) for r in ro_want]
    points = [(rpm, ro) for ro in ros for rpm in rpms]
    aq = lambda p: (p[0], p[1] * ro_factor(p[0]))   # the VANOS maps are looked up with aq_rel, the fill table with its own opening
    angles = {p: {"stock": (vanos_target(stock_in, *aq(p)), vanos_target(stock_ex, *aq(p))),
                  "new": (vanos_target(new_in, *aq(p)), vanos_target(new_ex, *aq(p)))} for p in points}
    cells = sorted({(p, *angles[p][kind]) for p in points for kind in ("stock", "new")})
    t0 = time.time()
    tag = lambda ro: " ".join([sha(os.path.join(HERE, "light_ve.cpp"))[:8], f"ro={ro}", *extra])
    kept, lock = {}, threading.Lock()
    if cache and os.path.exists(cache):
        for line in open(cache, encoding="utf-8"):
            row = json.loads(line)
            if row.get("tag") == tag(row.get("ro")):
                kept[(row["rpm"], row["ro"], row["in_spread"], row["ex_spread"])] = row

    def one(c):
        (rpm, ro), ci, ce = c
        if (rpm, ro, ci, ce) in kept:
            return c, kept[(rpm, ro, ci, ce)]
        if time.time() - t0 > budget:
            return c, None
        r = run([f"rpm={rpm}", f"ro={ro}", f"ro_factor={ro_factor(rpm)}", f"in={ci}", f"ex={ce}", "cycles=40", *extra])
        row = {"rpm": rpm, "ro": ro, "in_spread": ci, "ex_spread": ce, "tag": tag(ro), **r}
        if cache:
            with lock, open(cache, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        return c, row

    with cf.ThreadPoolExecutor(jobs) as pool:
        res = dict(pool.map(one, cells))
    if any(r is None for r in res.values()):
        print(f"stopped by budget: {sum(r is not None for r in res.values())}/{len(cells)} cells done; run again to continue")
        sys.exit(3)

    out = []
    for p in points:
        s, n = res[(p, *angles[p]["stock"])], res[(p, *angles[p]["new"])]
        row = {"rpm": p[0], "ro": p[1], "table_pct": 100.0 * vanos_target(rf, *p),
               "stock_in": angles[p]["stock"][0], "stock_ex": angles[p]["stock"][1], "new_in": angles[p]["new"][0], "new_ex": angles[p]["new"][1]}
        for kind, r in (("stock", s), ("new", n)):
            for k in ("inlet_pct", "fresh_pct", "residual_pct", "converged"):
                row[f"{kind}_{k}"] = r.get(k, float("nan"))
        row["fresh_gain_pct"] = (row["new_fresh_pct"] / row["stock_fresh_pct"] - 1) * 100
        row["table_scaled_pct"] = row["table_pct"] * row["new_inlet_pct"] / row["stock_inlet_pct"]
        out.append(row)
    good = [r for r in res.values() if "error" not in r]
    lines = [f"cells {len(res)}  errors {len(res) - len(good)}  not converged {sum(not r['converged'] for r in good)}  "
             f"worst mass balance {max(r['mass_bal'] for r in good):.1e}  cpu {sum(r['wall_s'] for r in good):.0f} s", "",
             "changed cells (load row: rpm -> display angle):",
             *[f"  {r:5.1f} %  intake  " + (", ".join(f"{k:g} -> {v:g}" for k, v in sorted(per_in.get(r, {}).items())) or "none") +
               "   exhaust " + (", ".join(f"{k:g} -> {v:g}" for k, v in sorted(per_ex.get(r, {}).items())) or "none") for r in rows], "",
             "trapped fresh air and inlet air [% rf] with the stock map and with the changed map   (* = not converged)",
             "   rpm     RO  table | stock in/ex   inlet  fresh | new in/ex     inlet  fresh   gain | table x"]
    star = lambda v: " " if v else "*"
    lines += [f"{r['rpm']:6.0f} {r['ro']:6.1f} {r['table_pct']:6.1f} | {r['stock_in']:5.1f}/{r['stock_ex']:5.1f} {r['stock_inlet_pct']:6.1f} {r['stock_fresh_pct']:6.1f}{star(r['stock_converged'])}"
              f"| {r['new_in']:5.1f}/{r['new_ex']:5.1f} {r['new_inlet_pct']:6.1f} {r['new_fresh_pct']:6.1f}{star(r['new_converged'])}{r['fresh_gain_pct']:+6.1f}% | {r['table_scaled_pct']:6.1f}"
              for r in out]
    summary = "\n".join(lines)
    print(summary)

    os.makedirs(folder, exist_ok=True)
    report = ("# light_ve VANOSマップの変更案の確認\n\n"
              "- 目的: VANOSマップのセルの値を変えた案を、DMEと同じ補間で各運転点の角度に直し、同じモデルで純正の表と比べる。\n"
              f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
              f"- 実行: `python Source/LightVE/check_map.py {' '.join(sys.argv[1:])}`\n"
              f"- 計算核: Source/LightVE/light_ve.cpp sha256 {sha(os.path.join(HERE, 'light_ve.cpp'))[:16]}  実行ファイル {exe()}\n"
              f"- 入力: active/app_data/csl_ecu_maps.json sha256 {sha(os.path.join(data_dir, 'csl_ecu_maps.json'))[:16]}、"
              f"VANOSマップの出所 {maps.get('vanos_provenance', {}).get('source')} sha256 {str(maps.get('vanos_provenance', {}).get('sha256'))[:16]}\n"
              f"- 等圧管とICV: {'あり（rail=1。ICVの取り分はDMEの表から決め、残りの開口をスロットルに置く）' if float(kv.get('rail', 0)) else 'なし（開口は全部、各気筒のスロットルに置く）'}。\n"
              f"- 大気: 気圧 {float(kv['p_amb']) / 100:.1f} mbar、吸気温 {float(kv['T_amb']) - 273.15:.1f} ℃（表の基準は 960.5 mbar・20 ℃）。\n"
              "- table x は、表の値にモデルの流入空気の比（変更後 ÷ 純正）を掛けた見込み。実車で確かめた値ではない。DMEには書いていない。\n\n"
              "```\n" + summary + "\n```\n")
    with open(os.path.join(folder, "results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    with open(os.path.join(folder, "map.json"), "w", encoding="utf-8") as f:
        json.dump({"rows_load_pct": rows,
                   "intake": {"x_axis": stock_in["x_axis"], "changed": {f"{r:g}": {f"{k:g}": v for k, v in sorted(c.items())} for r, c in sorted(per_in.items())},
                              "stock": {f"{r:g}": stock_in["values"][stock_in["y_axis"].index(r)] for r in rows},
                              "new": {f"{r:g}": new_in["values"][new_in["y_axis"].index(r)] for r in rows}},
                   "exhaust": {"x_axis": stock_ex["x_axis"], "changed": {f"{r:g}": {f"{k:g}": v for k, v in sorted(c.items())} for r, c in sorted(per_ex.items())},
                               "stock": {f"{r:g}": stock_ex["values"][stock_ex["y_axis"].index(r)] for r in rows},
                               "new": {f"{r:g}": new_ex["values"][new_ex["y_axis"].index(r)] for r in rows}}}, f, ensure_ascii=False, indent=1)
    with open(done, "w", encoding="utf-8", newline="\n") as f:
        f.write(report)
    print("\nwritten:", folder)


if __name__ == "__main__":
    main()
