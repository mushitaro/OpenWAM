"""Measured-cell comparison: light_ve at the frozen scoring cells of the real-car VE ledger.

usage: python compare_measured.py [name=<label>] [jobs=4] [out=<folder>] [cache=<file> budget=<seconds>] [any light_ve key=value]

Cells and measured air come from active/build/ve_accuracy_20261110/scored_cells.json in the data root:
29 scored cells (relative opening 1 and above) and 16 reference cells (below 1), each seen in two or more sessions on two or more days.
Inputs follow its PREREG.md: rpm and opening at the table node (opening x factor(rpm)), VANOS from the table,
the cell's own ambient pressure and temperature. The measured air is air through the engine, so it is compared with the inlet air.
Writes results.csv and REPORT.md (last) to active/light_ve_measured_<label>_<date>. An existing result is never overwritten.
With cache= finished cells are kept in a work file, so a run stopped by budget= continues where it left off.
"""
import concurrent.futures as cf, csv, datetime, hashlib, json, os, statistics as st, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "CSL_Simulator", "backend"))
from app.project_storage import data_root, ensure_headroom, project_dir  # noqa: E402
from sweep import exe, ro_factor, run                             # noqa: E402


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def main():
    kv = dict(a.split("=", 1) for a in sys.argv[1:])
    out, name, jobs = kv.pop("out", None), kv.pop("name", ""), int(kv.pop("jobs", os.cpu_count() or 1))
    cache, budget = kv.pop("cache", None), float(kv.pop("budget", "inf"))
    extra = [f"{k}={v}" for k, v in kv.items()]
    ensure_headroom()
    stamp = datetime.datetime.now().strftime("%Y%m%d")
    folder = out or str(project_dir("active", "_".join(x for x in ("light_ve_measured", name, stamp) if x)))
    done = os.path.join(folder, "REPORT.md")          # written last: a folder without it is an unfinished write
    if os.path.exists(done) and os.path.getsize(done) > 0:
        raise SystemExit(f"results already exist in {folder}: pass name=<label> to write a new folder")
    src = os.path.join(str(data_root()), "active", "build", "ve_accuracy_20261110", "scored_cells.json")
    doc = json.load(open(src, encoding="utf-8"))
    cells = [("scored", c) for c in doc["scored"]] + [("reference", c) for c in doc["reference_ro_below_1"]]
    t0 = time.time()
    tag = " ".join([sha(os.path.join(HERE, "light_ve.cpp"))[:8], *extra])   # a cache made by another kernel or deck is ignored
    kept, lock = {}, threading.Lock()
    if cache and os.path.exists(cache):
        for ln in open(cache, encoding="utf-8"):
            row = json.loads(ln)
            if row.get("tag") == tag:
                kept[(row["rpm"], row["ro"])] = row

    def one(item):
        group, c = item
        if (c["rpm"], c["ro"]) in kept:
            return kept[(c["rpm"], c["ro"])]
        if time.time() - t0 > budget:
            return None
        r = run([f"rpm={c['rpm']}", f"ro={c['ro']}", f"ro_factor={ro_factor(c['rpm'])}", f"in={c['evan_map_display']}", f"ex={c['avan_map_display']}",
                 f"p_amb={c['pamb_med'] * 100}", f"T_amb={c['tamb_med'] + 273.15}", "cycles=40", *extra])
        row = {"group": group, "rpm": c["rpm"], "ro": c["ro"], "in_spread": c["evan_map_display"], "ex_spread": c["avan_map_display"],
               "p_amb_hpa": c["pamb_med"], "t_amb_c": c["tamb_med"], "measured_pct": c["air"], "measured_cv_pct": c["cv_pct"],
               "measured_p_ratio": c["map_ratio"], "tag": tag, **r}
        if "error" not in r:
            row["err_points"] = r["inlet_pct"] - c["air"]
            row["err_pct"] = (r["inlet_pct"] / c["air"] - 1) * 100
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

    def line(label, sel):
        v = [r["err_pct"] for r in good if sel(r)]
        if not v:
            return f"  {label:24s} no cells"
        a = [abs(x) for x in v]
        return (f"  {label:24s} n {len(v):2d}   median {st.median(v):+5.1f}   median |err| {st.median(a):4.1f}   max |err| {max(a):4.1f}   "
                f"within 10 %: {sum(x <= 10 for x in a)}/{len(v)}")

    lines = [f"cells {len(rows)}  errors {len(rows) - len(good)}  not converged {sum(not r['converged'] for r in good)}  "
             f"worst mass balance {max(r['mass_bal'] for r in good):.1e}  cpu {sum(r['wall_s'] for r in good):.0f} s", "",
             "model inlet air / measured air - 1 [%]",
             line("scored (RO >= 1)", lambda r: r["group"] == "scored"), line("reference (RO < 1)", lambda r: r["group"] == "reference"),
             line("all", lambda r: True), "",
             f"measured repeatability between sessions, median: {st.median(r['measured_cv_pct'] for r in rows if r['measured_cv_pct'] is not None):.1f} %",
             "", "model inlet air / measured air - 1 [%]   rows: relative opening, columns: rpm   (* = not converged, ! = error)"]
    xs, ys = sorted({r["rpm"] for r in rows}), sorted({r["ro"] for r in rows})
    by = {(r["rpm"], r["ro"]): r for r in rows}
    lines.append("         " + "".join(f"{x:6.0f}" for x in xs))
    for y in ys:
        cs = []
        for x in xs:
            r = by.get((x, y))
            cs.append("      " if r is None else "     !" if "error" in r else f"{r['err_pct']:+5.0f}" + (" " if r["converged"] else "*"))
        lines.append(f"{y:8.3f} " + "".join(cs))
    summary = "\n".join(lines)
    print(summary)

    os.makedirs(folder, exist_ok=True)
    keys = ["group", "rpm", "ro", "in_spread", "ex_spread", "p_amb_hpa", "t_amb_c", "measured_pct", "measured_cv_pct", "inlet_pct", "fresh_pct",
            "residual_pct", "err_points", "err_pct", "measured_p_ratio", "runner_p_ratio", "converged", "cycles", "last_change_pct",
            "mass_bal", "energy_bal", "wall_s", "error"]
    report = ("# light_ve と実測セルの照合\n\n"
              "- 目的: 軽い計算核 light_ve を、実車VE台帳の凍結した採点セルで回し、実測の空気量と比べる。\n"
              f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
              f"- 実行: `python Source/LightVE/compare_measured.py {' '.join(sys.argv[1:])}`\n"
              f"- 計算核: Source/LightVE/light_ve.cpp sha256 {sha(os.path.join(HERE, 'light_ve.cpp'))[:16]}  実行ファイル {exe()}\n"
              f"- 入力: active/build/ve_accuracy_20261110/scored_cells.json sha256 {sha(src)[:16]}（採点 {len(doc['scored'])} セル、参考 {len(doc['reference_ro_below_1'])} セル）\n"
              "- 条件: 同フォルダの PREREG.md に合わせ、回転と開度は表のブレークポイント（開度 × 補正係数）、VANOSは表の値、大気圧と外気温はそのセルの中央値。\n"
              "- 比較量: モデルの流入空気（inlet_pct）と実測の空気量（measured_pct）。単位はECUの充填効率（%）。\n\n"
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
