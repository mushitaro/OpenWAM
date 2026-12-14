"""Crank-angle record at the stock VANOS angles: what one cylinder's valves see, above all during valve overlap.

usage: python trace.py rpm=3100,3900,4600 [name=<label>] [ro=100] [out=<folder>] [any light_ve key=value]

For each rpm the kernel runs to its result, then writes one more cycle of one cylinder (trace_cyl=1) against its
crank angle (0 = gas exchange TDC). Inputs are read from the project data root as in compare_stock.py.
Writes trace_<rpm>.csv, summary.csv, pressures.png and REPORT.md (last) to active/light_ve_trace_<label>_<date>.
An existing result is never overwritten: give each model variant its own name=.
"""
import csv, datetime, hashlib, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "CSL_Simulator", "backend"))
from app.calibration_maps import load_maps, vanos_target          # noqa: E402
from app.project_storage import data_root, ensure_headroom, project_dir  # noqa: E402
from sweep import exe, ro_factor, run                             # noqa: E402


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def read(path):
    return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(open(path, encoding="utf-8"))]


def measure(rows, rpm, m_ref_g):
    """Numbers of one record. Masses are per cycle in % of the reference charge."""
    k = 100.0 / (6 * rpm) / m_ref_g                      # g/s over one degree -> % of the reference charge

    def mass(f, sel=lambda r: True):
        return sum(f(r) for r in rows if sel(r)) * k

    win = [r for r in rows if -180 < r["theta_deg"] < 180]
    ivo = min(r["theta_deg"] for r in win if r["A_in_mm2"] > 0) - 0.5
    evc = max(r["theta_deg"] for r in win if r["A_ex_mm2"] > 0) + 0.5
    ivc = max(r["theta_deg"] for r in rows if r["A_in_mm2"] > 0) + 0.5
    evo = min(r["theta_deg"] for r in rows if r["A_ex_mm2"] > 0) - 0.5
    over = [r for r in rows if ivo < r["theta_deg"] < evc]
    low = min((r for r in rows if evo < r["theta_deg"] < evc), key=lambda r: r["p_ex_port_bar"])
    fill = [r for r in rows if evc < r["theta_deg"] < ivc]
    top = max(fill, key=lambda r: r["p_in_port_bar"])
    last = max((r for r in rows if r["A_in_mm2"] > 0), key=lambda r: r["theta_deg"])
    mean = lambda key: sum(r[key] for r in over) / len(over)
    return {
        "ivo_deg": ivo, "evc_deg": evc, "ivc_deg": ivc, "overlap_deg": evc - ivo,
        "suction_min_bar": low["p_ex_port_bar"], "suction_min_deg": low["theta_deg"] - 0.5,
        "p_ex_overlap_bar": mean("p_ex_port_bar"), "p_in_overlap_bar": mean("p_in_port_bar"),
        "overlap_share_ex_below_in_pct": 100.0 * sum(r["p_ex_port_bar"] < r["p_in_port_bar"] for r in over) / len(over),
        "intake_back_pct": -mass(lambda r: min(r["md_in_gps"], 0)),
        "burned_into_intake_pct": -mass(lambda r: min(r["md_in_burned_gps"], 0)),
        "exhaust_back_pct": -mass(lambda r: min(r["md_ex_gps"], 0)),
        "fresh_through_exhaust_pct": mass(lambda r: max(r["md_ex_gps"] - r["md_ex_burned_gps"], 0)),
        "p_in_peak_bar": top["p_in_port_bar"], "p_in_peak_deg": top["theta_deg"] - 0.5, "p_in_at_ivc_bar": last["p_in_port_bar"],
    }


def figure(path, cases):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    import logging
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "Yu Gothic", "Meiryo", "IPAexGothic", "sans-serif"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(len(cases), 1, figsize=(9, 2.7 * len(cases) + 0.6), sharex=True, squeeze=False)
    for ax, c in zip(axes[:, 0], cases):
        rows, m = c["rows"], c["m"]
        x = [r["theta_deg"] for r in rows]
        ax.axvspan(m["ivo_deg"], m["evc_deg"], color="0.90", lw=0)
        ax.axhline(c["p_amb_bar"], color="0.6", lw=0.8, ls=(0, (4, 3)))
        ax.plot(x, [r["p_cyl_bar"] for r in rows], color="0.55", lw=1.0, label="筒内")
        ax.plot(x, [r["p_in_port_bar"] for r in rows], color="#2c6fbb", lw=1.6, label="吸気ポート")
        ax.plot(x, [r["p_ex_port_bar"] for r in rows], color="#c8452f", lw=1.6, label="排気ポート")
        ax.axvline(m["ivc_deg"], color="0.6", lw=0.8, ls=":")
        ax.set_ylim(0.4, 1.6)
        ax.set_xlim(-240, 240)
        ax.set_ylabel("圧力 [bar]")
        ecu = f"、ECU表 {c['ecu']:.0f}%" if c["ecu"] is not None else ""
        ax.set_title(f"{c['rpm']:.0f} rpm　流入空気 {c['res']['inlet_pct']:.0f}%{ecu}" + ("" if c["res"]["converged"] else "（未収束）"),
                     loc="left", fontsize=11)
        ax.text((m["ivo_deg"] + m["evc_deg"]) / 2, 1.52, "弁の重なり", ha="center", va="center", fontsize=9, color="0.35")
        ax.text(m["ivc_deg"] - 4, 0.46, "吸気弁閉", ha="right", fontsize=8, color="0.35")
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0, 0].legend(loc="lower right", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(1.0, 1.0))
    axes[-1, 0].set_xlabel("クランク角 [°]（0 = 排気上死点）")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return True


def main():
    kv = dict(a.split("=", 1) for a in sys.argv[1:])
    rpms = [float(x) for x in kv.pop("rpm", "3100,3900,4600").split(",")]
    out, name, ro = kv.pop("out", None), kv.pop("name", ""), float(kv.pop("ro", 100))
    m_ref_g, p_amb = float(kv.get("m_ref_g", 0.60606)), float(kv.get("p_amb", 101325))
    extra = [f"{k}={v}" for k, v in kv.items()]
    ensure_headroom()
    stamp = datetime.datetime.now().strftime("%Y%m%d")
    folder = out or str(project_dir("active", "_".join(x for x in ("light_ve_trace", name, stamp) if x)))
    done = os.path.join(folder, "REPORT.md")          # written last: a folder without it is an unfinished write
    if os.path.exists(done) and os.path.getsize(done) > 0:
        raise SystemExit(f"results already exist in {folder}: pass name=<label> to write a new folder")
    os.makedirs(folder, exist_ok=True)
    data_dir = os.path.join(str(data_root()), "active", "app_data")
    maps = load_maps(data_dir)
    rf = maps["kf_rf_soll"]
    ro_node = min(rf["y_axis"], key=lambda y: abs(y - ro))
    cases = []
    for rpm in rpms:
        cam_in, cam_ex = vanos_target(maps["kf_evan1_soll"], rpm, ro_node), vanos_target(maps["kf_avan1_soll"], rpm, ro_node)
        csv_path = os.path.join(folder, f"trace_{rpm:.0f}.csv")
        res = run([f"rpm={rpm}", f"ro={ro_node}", f"ro_factor={ro_factor(rpm)}", f"in={cam_in}", f"ex={cam_ex}", "cycles=40", *extra, f"trace={csv_path}"])
        if "error" in res:
            raise SystemExit(f"{rpm:.0f} rpm: {res['error']}")
        rows = read(csv_path)
        ecu = 100.0 * rf["values"][rf["y_axis"].index(ro_node)][rf["x_axis"].index(rpm)] if rpm in rf["x_axis"] else None
        cases.append({"rpm": rpm, "in": cam_in, "ex": cam_ex, "ecu": ecu, "res": res, "rows": rows, "m": measure(rows, rpm, m_ref_g), "p_amb_bar": p_amb * 1e-5})

    cols = [("rpm", "rpm", "{:.0f}"), ("ECU表", "ecu", "{:.1f}"), ("流入空気", "inlet_pct", "{:.1f}"), ("捕捉新気", "fresh_pct", "{:.1f}"),
            ("残留ガス", "residual_pct", "{:.1f}"), ("重なり[°]", "overlap_deg", "{:.0f}"),
            ("排気ポート最低圧[bar]", "suction_min_bar", "{:.2f}"), ("その角度[°]", "suction_min_deg", "{:.0f}"),
            ("重なり中の排気ポート圧[bar]", "p_ex_overlap_bar", "{:.2f}"), ("同 吸気ポート圧[bar]", "p_in_overlap_bar", "{:.2f}"),
            ("排気が低い割合[%]", "overlap_share_ex_below_in_pct", "{:.0f}"), ("吸気弁の逆流", "intake_back_pct", "{:.1f}"),
            ("うち既燃ガス", "burned_into_intake_pct", "{:.1f}"), ("排気弁の逆流", "exhaust_back_pct", "{:.1f}"),
            ("排気へ抜けた新気", "fresh_through_exhaust_pct", "{:.1f}"), ("吸気ポート圧の山[bar]", "p_in_peak_bar", "{:.2f}"),
            ("その角度[°]", "p_in_peak_deg", "{:.0f}"), ("吸気弁閉の吸気ポート圧[bar]", "p_in_at_ivc_bar", "{:.2f}")]
    flat = [{"rpm": c["rpm"], "ecu": c["ecu"], "in_spread": c["in"], "ex_spread": c["ex"], **c["res"], **c["m"]} for c in cases]
    table = ["| " + " | ".join(h for h, _, _ in cols) + " |", "|" + "---|" * len(cols)]
    for r in flat:
        table.append("| " + " | ".join("-" if r[k] is None else f.format(r[k]) + ("*" if k == "inlet_pct" and not r["converged"] else "") for _, k, f in cols) + " |")
    has_fig = figure(os.path.join(folder, "pressures.png"), cases)
    keys = ["rpm", "ecu", "in_spread", "ex_spread", "inlet_pct", "fresh_pct", "residual_pct", "converged", "cycles", "mass_bal", "energy_bal"] + list(cases[0]["m"])
    with open(os.path.join(folder, "summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(flat)
    report = ("# light_ve のクランク角ごとの記録（純正VANOS角）\n\n"
              "- 目的: 弁の重なり期間に、吸気ポートと排気ポートの圧力と弁を通る流れがどうなっているかを見る。\n"
              f"- 担当: Claude（Cowork）  実行ID: {datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}\n"
              f"- 実行: `python Source/LightVE/trace.py {' '.join(sys.argv[1:])}`\n"
              f"- 計算核: Source/LightVE/light_ve.cpp sha256 {sha(os.path.join(HERE, 'light_ve.cpp'))[:16]}  実行ファイル {exe()}\n"
              f"- 入力: active/app_data/csl_ecu_maps.json sha256 {sha(os.path.join(data_dir, 'csl_ecu_maps.json'))[:16]}、"
              f"VANOSマップの出所 {maps.get('vanos_provenance', {}).get('source')} sha256 {str(maps.get('vanos_provenance', {}).get('sha256'))[:16]}\n"
              f"- 条件: 相対開口面積 {ro_node:g}、1番気筒。結果が出たあとの1周期を1°刻みの時間平均で記録。\n"
              "- 中身: trace_<rpm>.csv（角度は排気上死点が0、弁の流量は吸気が筒内向き・排気が筒外向きを正）、summary.csv"
              + ("、pressures.png" if has_fig else "") + "。\n"
              "- 流入空気・新気・逆流などの量はECUの充填効率（%）。\\* は未収束。\n\n" + "\n".join(table) + "\n")
    with open(done, "w", encoding="utf-8", newline="\n") as f:
        f.write(report)
    print("\n".join(table))
    print("\nwritten:", folder)


if __name__ == "__main__":
    main()
