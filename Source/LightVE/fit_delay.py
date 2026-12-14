"""Fit of the exhaust wave delay correction (ex_delay) to nodes of the ECU fill table at the stock VANOS angles.

usage: python fit_delay.py [rpm=3900,4600] [ro=100] [values=0,10,...,240] [name=<label>] [jobs=4] [out=<folder>] [any light_ve key=value]

Runs every value at every node and picks the value with the smallest sum of squared relative errors of the inlet air.
Inputs are read from the project data root as in compare_stock.py.
Writes scan.csv and REPORT.md (last) to active/light_ve_delay_fit_<label>_<date>. An existing result is never overwritten.
"""
import concurrent.futures as cf, csv, datetime, hashlib, os, sys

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
    rpms = [float(x) for x in kv.pop("rpm", "3900,4600").split(",")]
    values = [float(x) for x in kv.pop("values", ",".join(str(v) for v in range(0, 241, 10))).split(",")]
    out, name, ro, jobs = kv.pop("out", None), kv.pop("name", ""), float(kv.pop("ro", 100)), int(kv.pop("jobs", os.cpu_count() or 1))
    extra = [f"{k}={v}" for k, v in kv.items()]
    ensure_headroom()
    stamp = datetime.datetime.now().strftime("%Y%m%d")
    folder = out or str(project_dir("active", "_".join(x for x in ("light_ve_delay_fit", name, stamp) if x)))
    done = os.path.join(folder, "REPORT.md")          # written last: a folder without it is an unfinished write
    if os.path.exists(done) and os.path.getsize(done) > 0:
        raise SystemExit(f"results already exist in {folder}: pass name=<label> to write a new folder")
    data_dir = os.path.join(str(data_root()), "active", "app_data")
    maps = load_maps(data_dir)
    rf = maps["kf_rf_soll"]
    ro_node = min(rf["y_axis"], key=lambda y: abs(y - ro))
    ecu = {rpm: 100.0 * rf["values"][rf["y_axis"].index(ro_node)][rf["x_axis"].index(rpm)] for rpm in rpms}

    def one(job):
        rpm, v = job
        cam_in, cam_ex = vanos_target(maps["kf_evan1_soll"], rpm, ro_node), vanos_target(maps["kf_avan1_soll"], rpm, ro_node)
        r = run([f"rpm={rpm}", f"ro={ro_node}", f"ro_factor={ro_factor(rpm)}", f"in={cam_in}", f"ex={cam_ex}", "cycles=40", *extra, f"ex_delay={v}"])
        if "error" in r:
            raise SystemExit(f"{rpm:.0f} rpm, ex_delay {v:g}: {r['error']}")
        return {"ex_delay": v, "rpm": rpm, "rf_ecu_pct": ecu[rpm], "err_pct": (r["inlet_pct"] / ecu[rpm] - 1) * 100, **r}

    with cf.ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(one, [(rpm, v) for v in values for rpm in rpms]))
    by = {(r["ex_delay"], r["rpm"]): r for r in rows}
    cost = {v: sum(by[(v, rpm)]["err_pct"] ** 2 for rpm in rpms) for v in values}
    best = min(values, key=lambda v: cost[v])
    lines = ["| ex_delay [mm] | " + " | ".join(f"{rpm:.0f} rpm（ECU表 {ecu[rpm]:.1f}）" for rpm in rpms) + " | 誤差の二乗和 |", "|" + "---|" * (len(rpms) + 2)]
    for v in values:
        cells = [f"{by[(v, rpm)]['inlet_pct']:.1f}{'' if by[(v, rpm)]['converged'] else '*'}（{by[(v, rpm)]['err_pct']:+.1f}%）" for rpm in rpms]
        lines.append(f"| {'**' if v == best else ''}{v:g}{'**' if v == best else ''} | " + " | ".join(cells) + f" | {cost[v]:.1f} |")
    table = "\n".join(lines)
    print(table)
    print(f"\nbest ex_delay: {best:g} mm")

    os.makedirs(folder, exist_ok=True)
    keys = ["ex_delay", "rpm", "rf_ecu_pct", "inlet_pct", "fresh_pct", "residual_pct", "err_pct", "converged", "cycles", "mass_bal", "energy_bal"]
    report = ("# light_ve の排気の波の遅れ補正（ex_delay）の合わせ込み\n\n"
              "- 目的: 排気の波が届く時刻の補正値 ex_delay を、ECU充填効率表のブレークポイント（純正VANOS角）の流入空気に合わせる。\n"
              f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
              f"- 実行: `python Source/LightVE/fit_delay.py {' '.join(sys.argv[1:])}`\n"
              f"- 計算核: Source/LightVE/light_ve.cpp sha256 {sha(os.path.join(HERE, 'light_ve.cpp'))[:16]}  実行ファイル {exe()}\n"
              f"- 入力: active/app_data/csl_ecu_maps.json sha256 {sha(os.path.join(data_dir, 'csl_ecu_maps.json'))[:16]}、"
              f"VANOSマップの出所 {maps.get('vanos_provenance', {}).get('source')} sha256 {str(maps.get('vanos_provenance', {}).get('sha256'))[:16]}\n"
              f"- 条件: 相対開口面積 {ro_node:g}。ex_delay は集合部からクロスパイプまでに足す長さ（mm）で、寸法ではなく補正値。\n"
              f"- 結果: 誤差（モデルの流入空気 ÷ ECU表 − 1）の二乗和が最小になるのは **ex_delay = {best:g} mm**。\\* は未収束。\n\n" + table + "\n")
    with open(os.path.join(folder, "scan.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    with open(done, "w", encoding="utf-8", newline="\n") as f:
        f.write(report)
    print("\nwritten:", folder)


if __name__ == "__main__":
    main()
