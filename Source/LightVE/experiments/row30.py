"""Scan of the row-30 cells around 3100 rpm with the rail kernel: fresh gain against the stock map at RO 30, both settings.
usage: row30.py <budget s> <rpm list> <cand;cand;...>  with cand = in3100,ex3100,ex3800   (other cells as in the confirmed cells.json)"""
import concurrent.futures as cf, copy, json, os, sys, threading, time
os.environ.setdefault('OPENWAM_DATA_ROOT', os.path.expanduser('~/mnt/OpenWAM-data')); os.environ.setdefault('LIGHT_VE_EXE', os.path.expanduser('~/lv/light_ve_rail'))
SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE'); sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, '..', '..', 'CSL_Simulator', 'backend'))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target
from sweep import run, ro_factor
from check_map import changed
ROW = float(os.environ.get('ROW', 30)); RO = float(os.environ.get('RO', ROW))
S = {'D': 'port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65', 'C': 'ex_delay=140 curtain_cd=0.65'}
budget, rpms = float(sys.argv[1]), [float(x) for x in sys.argv[2].split(',')]
cands = [tuple(float(v) for v in c.split(',')) for c in sys.argv[3].split(';')]
maps = load_maps(os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'app_data'))
spec = json.load(open(os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'light_ve_map_proposal_20261215', 'cells.json')))
si, se, rf = maps['kf_evan1_soll'], maps['kf_avan1_soll'], maps['kf_rf_soll']
near = lambda r: min(si['y_axis'], key=lambda y: abs(y - float(r)))
ro = min(rf['y_axis'], key=lambda y: abs(y - RO))
def maps_for(c):
    pin = {near(y): {float(r): float(a) for r, a in v.items()} for y, v in spec['intake'].items()}
    pex = {near(y): {float(r): float(a) for r, a in v.items()} for y, v in spec['exhaust'].items()}
    row = near(ROW)
    if c is not None:
        pin[row][3100.0], pex[row][3100.0], pex[row][3800.0] = c
    return changed(si, pin, 'kf_evan1_soll'), changed(se, pex, 'kf_avan1_soll')
def ang(m, rpm):
    return round(vanos_target(m[0], rpm, ro * ro_factor(rpm)), 6), round(vanos_target(m[1], rpm, ro * ro_factor(rpm)), 6)
jobs = {}
for c in [None, *cands]:
    m = (si, se) if c is None else maps_for(c)
    for rpm in rpms:
        for k in S:
            jobs.setdefault((k, rpm, ro, *ang(m, rpm)), []).append(c)
path = os.path.expanduser('~/lv/row30_cache.jsonl'); kept = {}
if os.path.exists(path):
    for l in open(path):
        r = json.loads(l); kept[tuple(r['key'])] = r
lock, t0 = threading.Lock(), time.time()
def one(key):
    if key in kept: return key, kept[key]
    if time.time() - t0 > budget: return key, None
    k, rpm, ro_, ci, ce = key
    r = run([f'rpm={rpm}', f'ro={ro_}', f'ro_factor={ro_factor(rpm)}', f'in={ci}', f'ex={ce}', 'cycles=40', 'p_amb=96050', 'T_amb=293.15', 'rail=1', *S[k].split()])
    r['key'] = list(key)
    with lock, open(path, 'a') as f: f.write(json.dumps(r) + '\n')
    return key, r
with cf.ThreadPoolExecutor(4) as pool:
    res = dict(pool.map(one, sorted(jobs)))
left = sum(v is None for v in res.values())
if left:
    print(f'stopped by budget: {len(res) - left}/{len(res)} runs done'); sys.exit(3)
print(f'row {ROW:g} %, RO {ro:g}: fresh gain [%] against the stock map (rail=1).  cand = intake 3100, exhaust 3100, exhaust 3800   (* not converged)')
for k in S:
    print(f' setting {k}        ' + ''.join(f'{int(x):>7d}' for x in rpms) + '    min    sum')
    for c in cands:
        m = maps_for(c); g = []
        for rpm in rpms:
            s, n = res[(k, rpm, ro, *ang((si, se), rpm))], res[(k, rpm, ro, *ang(m, rpm))]
            g.append(((n['fresh_pct'] / s['fresh_pct'] - 1) * 100, s['converged'] and n['converged']))
        print(f'  {c[0]:3.0f}/{c[1]:3.0f}/{c[2]:3.0f}  ' + ''.join(f'{v:+6.1f}{" " if ok else "*"}' for v, ok in g) + f'  {min(v for v, _ in g):+5.1f}  {sum(v for v, _ in g):+6.1f}')
