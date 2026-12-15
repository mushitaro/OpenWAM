"""Stock-cam comparison: light_ve at every node of the ECU fill table (kf_rf_soll) with the stock VANOS angles.

usage: python compare_stock.py [name=<label>] [rows=100] [rpms=2100,2700] [jobs=4] [out=<folder>] [every=N] [cache=<file> budget=<seconds>] [any light_ve key=value]

Inputs are read from the project data root (active/app_data: csl_ecu_maps.json, uploaded_mss54.bin).
Writes results.csv and REPORT.md once, at the end, to active/light_ve_stock_cam_<label>_<date> in the data root.
An existing result is never overwritten: give each model variant its own name=.
rows= limits the run to the listed relative-opening rows of the table (rows=100 is the wide-open row).
rpms= limits it to the listed rpm columns.
With cache= finished cells are kept in a work file, so a run stopped by budget= continues where it left off.
The ECU table is air through the engine, so it is compared with the model's inlet air; trapped fresh air is listed too.
The model runs at the state the table refers to, 960.5 mbar and 20 degC, where the DME's RF_PT_KORR is exactly 1
(TUNER docs/ecu-logic/10-load-path.md, section 4.5); p_amb= and T_amb= override it.
"""
import concurrent.futures as cf, csv, datetime, hashlib, json, os, statistics as st, sys, threading, time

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
    jobs = int(kv.pop("jobs", os.cpu_count() or 1))
    out, name, only, cols = kv.pop("out", None), kv.pop("name", ""), kv.pop("rows", None), kv.pop("rpms", None)
    every = int(kv.pop("every", 1))                   # every=N: thin the grid for a quick trial
    cache, budget = kv.pop("cache", None), float(kv.pop("budget", "inf"))
    kv.setdefault("p_amb", "96050"); kv.setdefault("T_amb", "293.15")   # the table's reference state (RF_PT_KORR = 1)
    extra = [f"{k}={v}" for k, v in kv.items()]
    ensure_headroom()
    stamp = datetime.datetime.now().strftime("%Y%m%d")
    folder = out or str(project_dir("active", "_".join(x for x in ("light_ve_stock_cam", name, stamp) if x)))
    done = os.path.join(folder, "REPORT.md")          # written last: a folder without it is an unfinished write
    if os.path.exists(done) and os.path.getsize(done) > 0:
        raise SystemExit(f"results already exist in {folder}: pass name=<label> to write a new folder")
    data_dir = os.path.join(str(data_root()), "active", "app_data")
    maps = load_maps(data_dir)
    rf = maps["kf_rf_soll"]
    cells = [(rpm, ro, 100.0 * rf["values"][j][i]) for j, ro in enumerate(rf["y_axis"]) for i, rpm in enumerate(rf["x_axis"])]
    if only:
        want = {min(rf["y_axis"], key=lambda y: abs(y - float(r))) for r in only.split(",")}
        cells = [c for c in cells if c[1] in want]
    if cols:
        want = {min(rf["x_axis"], key=lambda x: abs(x - float(r))) for r in cols.split(",")}
        cells = [c for c in cells if c[0] in want]
    cells = cells[::every]
    t0 = time.time()
    tag = " ".join([sha(os.path.join(HERE, "light_ve.cpp"))[:8], *extra])   # a cache made by another kernel or deck is ignored
    kept, lock = {}, threading.Lock()
    if cache and os.path.exists(cache):
        for line in open(cache, encoding="utf-8"):
            row = json.loads(line)
            if row.get("tag") == tag:
                kept[(row["rpm"], row["ro"])] = row

    def one(c):
        rpm, ro, ecu = c
        if (rpm, ro) in kept:
            return kept[(rpm, ro)]
        if time.time() - t0 > budget:
            return None
        aq = ro * ro_factor(rpm)   # the VANOS maps are looked up with aq_rel, the fill table with the opening on its own axis
        cam_in, cam_ex = vanos_target(maps["kf_evan1_soll"], rpm, aq), vanos_target(maps["kf_avan1_soll"], rpm, aq)
        r = run([f"rpm={rpm}", f"ro={ro}", f"ro_factor={ro_factor(rpm)}", f"in={cam_in}", f"ex={cam_ex}", "cycles=40", *extra])
        row = {"rpm": rpm, "ro": ro, "in_spread": cam_in, "ex_spread": cam_ex, "rf_ecu_pct": ecu, "tag": tag, **r}
        if cache:
            with lock, open(cache, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        return row

    with cf.ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(one, cells))
    if any(r is None for r in rows):
        print(f"stopped by budget: {sum(r is not None for r in rows)}/{len(cells)} cells done; run again to continue")
        sys.exit(3)
    good = [r for r in rows if "error" not in r]
    for r in good:
        r["err_pct"] = (r["inlet_pct"] / r["rf_ecu_pct"] - 1) * 100
    conv = [r for r in good if r["converged"]]

    def med(sel):
        v = [abs(r["err_pct"]) for r in conv if sel(r)]
        return (st.median(v), len(v)) if v else (float("nan"), 0)

    bands = [("all converged cells", lambda r: True),
             ("RO < 1", lambda r: r["ro"] < 1), ("RO 1 to 10", lambda r: 1 <= r["ro"] <= 10.5), ("RO 10 to 50", lambda r: 10.5 < r["ro"] < 50),
             ("RO 50 and above", lambda r: r["ro"] >= 50),
             ("rpm below 1800", lambda r: r["rpm"] < 1800), ("rpm 1800 to 3100", lambda r: 1800 <= r["rpm"] <= 3100),
             ("rpm above 3100", lambda r: r["rpm"] > 3100)]
    lines = [f"cells {len(rows)}  errors {len(rows) - len(good)}  not converged {len(good) - len(conv)}  "
             f"worst mass balance {max(r['mass_bal'] for r in good):.1e}  cpu {sum(r['wall_s'] for r in good):.0f} s", "",
             "median |model inlet / ECU - 1| [%]"]
    lines += [f"  {name:22s} {m:6.1f}   (n = {n})" for name, (m, n) in ((b[0], med(b[1])) for b in bands) if n]
    lines += ["", "model inlet air / ECU fill - 1 [%]   rows: relative opening, columns: rpm   (* = not converged, ! = error)",
              "         " + "".join(f"{x:6.0f}" for x in rf["x_axis"])]
    by = {(r["rpm"], r["ro"]): r for r in rows}
    for ro in sorted({c[1] for c in cells}):
        cellsrow = []
        for rpm in rf["x_axis"]:
            r = by.get((rpm, ro))
            cellsrow.append("      " if r is None else "     !" if "error" in r else f"{r['err_pct']:+5.0f}" + (" " if r["converged"] else "*"))
        lines.append(f"{ro:8.2f} " + "".join(cellsrow))
    summary = "\n".join(lines)
    print(summary)

    os.makedirs(folder, exist_ok=True)
    keys = ["rpm", "ro", "in_spread", "ex_spread", "rf_ecu_pct", "inlet_pct", "fresh_pct", "total_pct", "residual_pct", "runner_p_ratio",
            "backpressure_bar", "airbox_fill_pct", "err_pct", "converged", "cycles", "last_change_pct", "mass_bal", "energy_bal", "wall_s", "error",
            "a_thr_mm2", "a_icv_mm2", "icv_pct", "cyl_spread_pct"]
    report = ("# light_ve と ECU充填効率表の照合（純正VANOS角）\n\n"
                f"- 目的: 軽い計算核 light_ve を、ECUの充填効率表 kf_rf_soll のブレークポイントで純正VANOS角のまま回し、表の値と比べる。"
                f"対象は{'相対開口面積 ' + only + ' の行' if only else '全480点'}{'、回転数 ' + cols + ' の列' if cols else ''}。\n"
                f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
                f"- 実行: `python Source/LightVE/compare_stock.py {' '.join(sys.argv[1:])}`\n"
                f"- 計算核: Source/LightVE/light_ve.cpp sha256 {sha(os.path.join(HERE, 'light_ve.cpp'))[:16]}  実行ファイル {exe()}\n"
                f"- 入力: active/app_data/csl_ecu_maps.json sha256 {sha(os.path.join(data_dir, 'csl_ecu_maps.json'))[:16]}、"
                f"VANOSマップの出所 {maps.get('vanos_provenance', {}).get('source')} sha256 {str(maps.get('vanos_provenance', {}).get('sha256'))[:16]}\n"
                "- 比較量: モデルの流入空気（inlet_pct、ファンネル入口を通った空気）とECU表（rf_ecu_pct）。捕捉新気は fresh_pct。単位はECUの充填効率（%）。\n"
                "- 基準: DME表（補正後）。おおよそRO 0.5以上・2000〜6000rpm（全開を含む）は実走の lambda integrator で補正した値で、実車の値。範囲の外は評価に使わない。\n"
                f"- 等圧管とICV: {'あり（rail=1）。ICVの取り分はDMEの表（KL_LFR_SOLL_MAX_LLS → KF_LLS_TV → KL_AQ_ABS_LLS）から決め、残りの開口をスロットルに置く。ICVを通った空気は icv_pct' if float(kv.get('rail', 0)) else 'なし。開口は全部、各気筒のスロットルに置く'}。\n"
                f"- 大気: 気圧 {float(kv['p_amb']) / 100:.1f} mbar、吸気温 {float(kv['T_amb']) - 273.15:.1f} ℃。表の基準は 960.5 mbar・20 ℃（RF_PT_KORR が 1 になる点。TUNER docs/ecu-logic/10-load-path.md §4.5）。\n\n"
                "```\n" + summary + "\n```\n")
    with open(os.path.join(folder, "results.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    with open(done, "w", encoding="utf-8", newline="\n") as f:
        f.write(report)
    print("\nwritten:", folder)


if __name__ == "__main__":
    main()
