"""Cam-angle grid at table nodes: light_ve at every (intake, exhaust) spread pair, kept in the project data root.

usage: python cam_grid.py name=<label> [rpm=2400,2700,3100,3900] [ro=100 or ro=45,65,85,100] [in=70,80,...,130] [ex=83,94,105,116,128]
                          [snap=0] [jobs=4] [cache=<file> budget=<seconds>] [any light_ve key=value]

Writes results.csv, best.csv and REPORT.md once, at the end, to active/light_ve_cam_grid_<label>_<date>; an existing result is never overwritten.
best.csv has one line per node: the stock pair, the pair with the most trapped fresh air, and the table value scaled by the model's
inlet-air ratio best / stock (an estimate of the table at the new angles, not a measured value).
The model runs at the state the ECU table refers to (960.5 mbar, 20 degC) unless p_amb= / T_amb= are given.
The stock angles of each node are run as well, so the gain of the best pair is against the same model.
rpm= is moved to the nearest node of the fill table; with snap=0 the given rpm is run as it is, and the table value and
the stock angles are interpolated the way the DME interpolates its maps.
With cache= finished cells are kept in a work file, so a run stopped by budget= continues where it left off.
"""
import concurrent.futures as cf, csv, datetime, hashlib, json, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "CSL_Simulator", "backend"))
from app.calibration_maps import load_maps, vanos_target          # noqa: E402
from app.project_storage import data_root, ensure_headroom, project_dir  # noqa: E402
from sweep import exe, ro_factor, run                             # noqa: E402


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def main():
    kv = dict(a.split("=", 1) for a in sys.argv[1:])
    name, jobs = kv.pop("name", ""), int(kv.pop("jobs", os.cpu_count() or 1))
    rpms = [float(x) for x in kv.pop("rpm", "2400,2700,3100,3900").split(",")]
    ro_want = [float(x) for x in kv.pop("ro", "100").split(",")]
    ins = [float(x) for x in kv.pop("in", "70,80,90,100,110,120,130").split(",")]
    exs = [float(x) for x in kv.pop("ex", "83,94,105,116,128").split(",")]
    cache, budget, snap = kv.pop("cache", None), float(kv.pop("budget", "inf")), kv.pop("snap", "1") != "0"
    kv.setdefault("p_amb", "96050"); kv.setdefault("T_amb", "293.15")   # the table's reference state (RF_PT_KORR = 1)
    extra = [f"{k}={v}" for k, v in kv.items()]
    ensure_headroom()
    stamp = datetime.datetime.now().strftime("%Y%m%d")
    folder = str(project_dir("active", "_".join(x for x in ("light_ve_cam_grid", name, stamp) if x)))
    done = os.path.join(folder, "REPORT.md")
    if os.path.exists(done) and os.path.getsize(done) > 0:
        raise SystemExit(f"results already exist in {folder}: pass name=<label> to write a new folder")
    data_dir = os.path.join(str(data_root()), "active", "app_data")
    maps = load_maps(data_dir)
    rf = maps["kf_rf_soll"]
    ros = [min(rf["y_axis"], key=lambda y: abs(y - r)) for r in ro_want]
    nodes = [(min(rf["x_axis"], key=lambda x: abs(x - r)) if snap else r, ro) for ro in ros for r in rpms]   # (rpm, relative opening)
    aq = lambda n: (n[0], n[1] * ro_factor(n[0]))   # the VANOS maps are looked up with aq_rel, the fill table with its own opening
    stock = {n: (vanos_target(maps["kf_evan1_soll"], *aq(n)), vanos_target(maps["kf_avan1_soll"], *aq(n))) for n in nodes}
    table = {n: 100.0 * vanos_target(rf, *n) for n in nodes}   # the node value at a node, interpolated between nodes
    cells = [(n, ci, ce, False) for n in nodes for ci in ins for ce in exs] + [(n, *stock[n], True) for n in nodes]
    t0 = time.time()
    tag = lambda ro: " ".join([sha(os.path.join(HERE, "light_ve.cpp"))[:8], f"ro={ro}", *extra])
    kept, lock = {}, threading.Lock()
    if cache and os.path.exists(cache):
        for line in open(cache, encoding="utf-8"):
            row = json.loads(line)
            if row.get("tag") == tag(row.get("ro")):
                kept[(row["rpm"], row["ro"], row["in_spread"], row["ex_spread"])] = row

    def one(c):
        (n, ro), ci, ce, is_stock = c
        if (n, ro, ci, ce) in kept:
            return {**kept[(n, ro, ci, ce)], "stock": is_stock}
        if time.time() - t0 > budget:
            return None
        r = run([f"rpm={n}", f"ro={ro}", f"ro_factor={ro_factor(n)}", f"in={ci}", f"ex={ce}", "cycles=40", *extra])
        row = {"rpm": n, "ro": ro, "in_spread": ci, "ex_spread": ce, "tag": tag(ro), **r}
        if cache:
            with lock, open(cache, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        return {**row, "stock": is_stock}

    with cf.ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(one, cells))
    if any(r is None for r in rows):
        print(f"stopped by budget: {sum(r is not None for r in rows)}/{len(cells)} cells done; run again to continue")
        sys.exit(3)

    lines, best = [], []
    for n in nodes:
        grid = {(r["in_spread"], r["ex_spread"]): r for r in rows if (r["rpm"], r["ro"]) == n and not r["stock"]}
        st = next(r for r in rows if (r["rpm"], r["ro"]) == n and r["stock"])
        lines += [f"rpm {n[0]:.0f}  RO {n[1]:g}   table {table[n]:.1f}   stock angles {stock[n][0]:.1f} / {stock[n][1]:.1f}:"
                  f" inlet {st.get('inlet_pct', float('nan')):.1f}  fresh {st.get('fresh_pct', float('nan')):.1f}"
                  f"{'' if st.get('converged') else ' (not converged)'}"]
        for key, title in (("inlet_pct", "inlet air"), ("fresh_pct", "trapped fresh air")):
            lines += [f"  {title} [% rf]   rows: intake spread, columns: exhaust spread   (* = not converged, ! = error)",
                      "        " + "".join(f"{e:8.0f}" for e in exs)]
            for i in ins:
                lines.append(f"  {i:5.0f} " + "".join("       !" if "error" in grid[(i, e)] else
                                                    f"{grid[(i, e)][key]:7.1f}" + (" " if grid[(i, e)]["converged"] else "*") for e in exs))
            good = {g: r for g, r in grid.items() if "error" not in r and r["converged"]}
            if good:
                (bi, be), br = max(good.items(), key=lambda x: x[1][key])
                lines.append(f"  best converged: intake {bi:.0f} / exhaust {be:.0f} -> {br[key]:.1f}"
                             f"   (stock {st.get(key, float('nan')):.1f}, overlap {260 - bi - be:.0f} deg)")
                if key == "fresh_pct" and "error" not in st:
                    near = sum(r[key] >= 0.98 * br[key] for r in good.values())
                    best.append({"rpm": n[0], "ro": n[1], "table_pct": table[n], "stock_in": stock[n][0], "stock_ex": stock[n][1],
                                 "stock_inlet_pct": st["inlet_pct"], "stock_fresh_pct": st["fresh_pct"], "stock_converged": st["converged"],
                                 "best_in": bi, "best_ex": be, "best_inlet_pct": br["inlet_pct"], "best_fresh_pct": br["fresh_pct"],
                                 "fresh_gain_pct": (br["fresh_pct"] / st["fresh_pct"] - 1) * 100, "pairs_within_2pct": near,
                                 "table_scaled_pct": table[n] * br["inlet_pct"] / st["inlet_pct"]})
        lines.append("")
    top = ["best pair by trapped fresh air   (table x = table value scaled by the model's inlet-air ratio best / stock)",
           "   rpm     RO  table | stock in/ex  inlet  fresh | best in/ex  inlet  fresh   gain  within2% | table x"]
    top += [f"{b['rpm']:6.0f} {b['ro']:6.1f} {b['table_pct']:6.1f} | {b['stock_in']:5.1f}/{b['stock_ex']:5.1f} {b['stock_inlet_pct']:6.1f} {b['stock_fresh_pct']:6.1f}"
            f"{' ' if b['stock_converged'] else '*'}| {b['best_in']:4.0f}/{b['best_ex']:4.0f} {b['best_inlet_pct']:6.1f} {b['best_fresh_pct']:6.1f} {b['fresh_gain_pct']:+6.1f}% {b['pairs_within_2pct']:6d}    | {b['table_scaled_pct']:6.1f}"
            for b in best]
    lines = [*top, "", *lines]
    good = [r for r in rows if "error" not in r]
    head = (f"cells {len(rows)}  errors {len(rows) - len(good)}  not converged {sum(not r['converged'] for r in good)}  "
            f"worst mass balance {max(r['mass_bal'] for r in good):.1e}  cpu {sum(r['wall_s'] for r in good):.0f} s")
    summary = "\n".join([head, "", *lines])
    print(summary)

    os.makedirs(folder, exist_ok=True)
    keys = ["rpm", "ro", "in_spread", "ex_spread", "stock", "inlet_pct", "fresh_pct", "total_pct", "residual_pct", "p_ivc_bar", "T_ivc_K",
            "converged", "cycles", "last_change_pct", "mass_bal", "energy_bal", "wall_s", "error"]
    report = ("# light_ve カム角の総当たり\n\n"
              "- 目的: ECU表のブレークポイントで吸気・排気のスプレッド角を総当たりし、流入空気と捕捉新気が最大になる組を、同じモデルの純正VANOS角の値と並べる。\n"
              f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
              f"- 実行: `python Source/LightVE/cam_grid.py {' '.join(sys.argv[1:])}`\n"
              f"- 計算核: Source/LightVE/light_ve.cpp sha256 {sha(os.path.join(HERE, 'light_ve.cpp'))[:16]}  実行ファイル {exe()}\n"
              f"- 入力: active/app_data/csl_ecu_maps.json sha256 {sha(os.path.join(data_dir, 'csl_ecu_maps.json'))[:16]}、"
              f"VANOSマップの出所 {maps.get('vanos_provenance', {}).get('source')} sha256 {str(maps.get('vanos_provenance', {}).get('sha256'))[:16]}\n"
              f"- 等圧管とICV: {'あり（rail=1。ICVの取り分はDMEの表から決め、残りの開口をスロットルに置く）' if float(kv.get('rail', 0)) else 'なし（開口は全部、各気筒のスロットルに置く）'}。\n"
              f"- 大気: 気圧 {float(kv['p_amb']) / 100:.1f} mbar、吸気温 {float(kv['T_amb']) - 273.15:.1f} ℃（表の基準は 960.5 mbar・20 ℃）。\n"
              "- 角度はDMEのスプレッド角。オーバーラップは 260 − 吸気 − 排気。実車で確かめた値ではない。\n\n"
              "```\n" + summary + "\n```\n")
    with open(os.path.join(folder, "results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    if best:
        with open(os.path.join(folder, "best.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(best[0].keys()))
            w.writeheader()
            w.writerows(best)
    with open(done, "w", encoding="utf-8", newline="\n") as f:
        f.write(report)
    print("\nwritten:", folder)


if __name__ == "__main__":
    main()
