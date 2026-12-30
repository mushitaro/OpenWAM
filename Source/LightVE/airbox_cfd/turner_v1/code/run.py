"""Reproduce the photo-based Turner bench in a fresh shared-data run (no engine solver)."""
import argparse
from datetime import datetime, timezone
import importlib.metadata
from pathlib import Path
import re
import sys

BACKEND=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BACKEND))
from app.project_storage import ensure_headroom, project_dir
from geometry import Grid, write_stl
from photos import inspect_photos,preview
from acoustics import run_acoustics
from harmonic import export,FREQUENCIES
from mean_flow import setup,run_foam
from transient import run_pair
from report import finalize,save,sha
import numpy as np

def geometry_and_photos(out,photo_dir):
    save(out/"photo_registration.json",inspect_photos(out,photo_dir,45))
    preview(out,45)
    stats={}
    for gap in (25,45,65):
        grid=Grid.make(2.5,gap)
        coarse=Grid.make(8,gap)
        screen=coarse.network()[3]
        stats[str(gap)]={"volumes":grid.volumes(),"STL":write_stl(out/f"turner_air_gap{gap}_mm.stl",grid),
                         "effective_filter_face_m2_at_8mm":int(screen.sum())*.008**2}
        if gap==45:
            np.savez_compressed(out/"labelled_fluid_mm.npz",x_mm=grid.axes[0],y_mm=grid.axes[1],
                                z_mm=grid.axes[2],region=grid.tags)
    save(out/"geometry_results.json",stats)

def mean_cases(out):
    for h,q,free in [(10,.003,False),(8,.003,False),(10,.006,False),(8,.006,False),(8,.003,True)]:
        ensure_headroom()
        case=out/f"RANS_{h}mm_{int(q*1000)}Ls_{'commonP' if free else 'equalQ'}"
        setup(case,Grid.make(h,45),q,40,350,free)
        run_foam(case,"checkMesh",30)
        run_foam(case,timeout=80)

def manifest(out,checks):
    scripts=list(Path(__file__).parent.glob("*.py"))+[BACKEND/"app/simulator/turner_plenum_boundary.py"]
    files=[p for p in out.iterdir() if p.is_file() and p.name!="manifest.json" and p.stat().st_size>0]
    for case in sorted(out.glob("RANS_*"))+sorted(out.glob("transient_*")):
        for sub in ("system","0","constant"):
            files.extend(p for p in (case/sub).rglob("*") if p.is_file())
        files.extend(case.glob("*.log"))
    record={"run_id":out.name,"date_utc":datetime.now(timezone.utc).isoformat(),
            "owner":"OpenWAM / Codex","purpose":"Turner S54 standalone photo geometry, steady and transient pressure transfer",
            "bench_scope":"No full-engine cycle, no ECU, no vehicle VE scoring",
            "units":{"STL":"mm","Q":"m3/s, positive into plenum","p":"Pa, perturbation","frequency":"Hz"},
            "source_sha256":{str(p.relative_to(BACKEND)):sha(p) for p in scripts},
            "environment":{k:importlib.metadata.version(k) for k in
                           ["numpy","scipy","numba","matplotlib","scikit-image","opencv-python","pyamg"]},
            "result_sha256":{p.relative_to(out).as_posix():sha(p) for p in files},"checks":checks}
    save(out/"manifest.json",record)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",required=True,help="New identifier under active/turner_plenum_20261123")
    parser.add_argument("--photos",type=Path,default=Path.home()/"OneDrive/画像/Screenshots")
    args=parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,60}",args.run_id): parser.error("Invalid run id")
    out=project_dir("active","turner_plenum_20261123")/args.run_id
    ensure_headroom()
    out.mkdir(exist_ok=False)
    save(out/"run_info.json",{"run_id":out.name,"owner":"Codex","purpose":"Turner photo-based component bench"})
    geometry_and_photos(out,args.photos)
    save(out/"acoustic_results.json",run_acoustics(out))
    export(out,10,FREQUENCIES)
    export(out,8,(77.5,155,232.5,292.5,330))
    mean_cases(out)
    ensure_headroom()
    save(out/"compressible_results.json",run_pair(out))
    manifest(out,finalize(out))
    print(out/"REPORT.md")

if __name__=="__main__":
    main()

