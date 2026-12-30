#!/usr/bin/env python3
"""light_ve に組み込んだ箱の計算を、11月の3D計算（turner_v1）の保存波形と比べる。

3番だけが一度吸う試験（最大 1 L/s、0.70 ms）を light_ve の box_check で同じ格子に与え、
airbox_cfd/turner_v1/gap<gap>_h<h>_r<抵抗>_pulse.csv との差（Pa）を出す。

  python3 airbox_check.py <light_ve の実行ファイル> [作業フォルダ]
"""
import subprocess, sys, tempfile
from pathlib import Path
import numpy as np

here = Path(__file__).resolve().parent
exe = sys.argv[1]
work = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.mkdtemp())
work.mkdir(parents=True, exist_ok=True)
worst = 0.0
for gap, h, res in [(45, 8, 40), (45, 10, 40), (45, 6, 40), (25, 8, 40), (65, 8, 40), (45, 8, 0), (45, 8, 80)]:
    grid = here / "airbox_grids" / ("turner_h%d_gap%d.lvbox" % (h, gap))
    out = work / ("check_gap%d_h%d_r%d.csv" % (gap, h, res))
    subprocess.run([exe, "box_grid=%s" % grid, "box_sigma=%d" % res, "box_check=%s" % out], check=True, stdout=subprocess.DEVNULL)
    a = np.loadtxt(out, delimiter=",", skiprows=1)
    b = np.loadtxt(here / "airbox_cfd" / "turner_v1" / ("gap%d_h%d_r%d_pulse.csv" % (gap, h, res)), delimiter=",", skiprows=1)
    d = np.abs(a[:, 2:] - b[:, 2:]).max()
    worst = max(worst, d)
    print("gap %2d mm  h %2d mm  抵抗 %2d  3番の最低 %7.2f Pa（11月 %7.2f）  全時刻・全口の差の最大 %.2e Pa" % (gap, h, res, a[:, 5].min(), b[:, 5].min(), d))
print("差の最大 %.2e Pa" % worst)
sys.exit(0 if worst < 1e-3 else 1)
