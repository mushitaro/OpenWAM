#!/usr/bin/env python3
"""light_ve の airbox=3 が読む、エアボックスの格子ファイルを作る。

形は 11月の3D計算（turner_v1）の定義そのもの（airbox_cfd/turner_v1/code/geometry.py の regions）。
セルの大きさ h と、フィルター取付面からファンネルの縁までの距離 gap を選べる。11月に計算したのは
h = 10・8・6 mm（gap 45）と gap = 25・45・65 mm（h 8）。

  python3 airbox_grid.py <h_mm> <gap_mm> <出力.lvbox>

口の順番は light_ve の気筒の順：0〜5 が 1〜6番のファンネルの縁の手前のセル、6 が丸入口のセル。
ファンネルの中の空気は格子に入れない（light_ve の 1D のトランペット管がそれにあたる）。
"""
import importlib.util, json, sys, types
from collections import deque
from pathlib import Path
import numpy as np

def geometry():
    # geometry.py は STL 出力のために scipy と scikit-image を読むが、格子を作るだけなら要らない
    for name in ("scipy", "scipy.ndimage", "skimage", "skimage.measure"):
        if name not in sys.modules:
            try: __import__(name)
            except ImportError:
                m = types.ModuleType(name); m.label = m.marching_cubes = None; sys.modules[name] = m
    path = Path(__file__).resolve().parent / "airbox_cfd" / "turner_v1" / "code" / "geometry.py"
    spec = importlib.util.spec_from_file_location("turner_geometry", path)
    mod = importlib.util.module_from_spec(spec); sys.modules["turner_geometry"] = mod; spec.loader.exec_module(mod)
    return mod

def build(h, gap):
    g = geometry()
    grid = g.Grid.make(h, gap)
    x, y, z = grid.axes
    tags = grid.tags
    air = (tags == 1) | (tags == 2)
    # 11月の network() と同じ口の決め方
    code = np.where(tags == 2, 1, np.where(tags == 1, 2, 0)).astype(np.uint8)
    j = np.flatnonzero(y < gap)[-1]
    for k, cx in enumerate(g.CENTERS):
        disk = ((x[:, None] - cx) ** 2 + (z[None, :] - g.LIP_Z) ** 2 < g.MOUTH_R ** 2)
        cut = air[:, j, :] & (tags[:, j + 1, :] >= 3) & disk
        code[:, j, :][cut] = 16 + k
    code[0][air[0]] = 16 + 6
    # つながっていない空気が無いこと
    seen = np.zeros(air.shape, bool); seed = tuple(np.argwhere(air)[0]); seen[seed] = True; dq = deque([seed]); n = 1
    while dq:
        c = dq.popleft()
        for ax in range(3):
            for s in (-1, 1):
                d = list(c); d[ax] += s
                if 0 <= d[ax] < air.shape[ax] and air[tuple(d)] and not seen[tuple(d)]:
                    seen[tuple(d)] = True; dq.append(tuple(d)); n += 1
    if n != air.sum(): raise SystemExit("空気の領域がつながっていない")
    code = np.pad(code, 1)   # light_ve は外周を壁として読む
    filt = int(((code[:, :-1, :] != 0) & (code[:, 1:, :] != 0) & (np.isin(code[:, :-1, :], (2, 22)) != np.isin(code[:, 1:, :], (2, 22)))).sum())
    info = dict(source="turner_v1 geometry.py", h_mm=h, gap_mm=gap, shape=list(code.shape),
                origin_mm=[float(a[0] - 1.5 * h) for a in grid.axes], lip_plane_mm=float(y[j] + h / 2),
                clean_l=float((np.isin(code, (1, 16, 17, 18, 19, 20, 21))).sum() * h ** 3 / 1e6), dirty_l=float(np.isin(code, (2, 22)).sum() * h ** 3 / 1e6),
                port_area_cm2=[float((code == 16 + k).sum() * h * h / 100) for k in range(7)], filter_area_cm2=filt * h * h / 100)
    return code, info

def write(code, info, out):
    flat = code.ravel()   # 並びは (i * ny + j) * nz + k
    ch = np.flatnonzero(np.diff(flat)) + 1
    with open(out, "w") as f:
        f.write("LVBOX1 %d %d %d %.6f 7\n" % (*code.shape, info["h_mm"] * 1e-3))
        f.write("# " + json.dumps(info) + "\n")
        for a, b in zip(np.r_[0, ch], np.r_[ch, len(flat)]): f.write("%d %d\n" % (flat[a], b - a))   # 連長：コード 個数

if __name__ == "__main__":
    h, gap, out = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
    code, info = build(h, gap)
    write(code, info, out)
    print(json.dumps(info, ensure_ascii=False))
