"""Scan of the cells around 3100 rpm of the low rows (11, 7.6, 4.8, 2.4, 1.6 %) with the rail kernel: fresh gain against the stock map, both settings.
usage: rows_scan.py <budget s> <rpm list> <RO list> <cand;cand;...>   cand = in3100,ex3100,ex3800 with S = keep the stock value of each row;
       a candidate may give one triple per row as  11:120,95,86|7.6:...  (rows not listed: S,S,S).  Base cells: ~/lv/cells_low_base.json (or $BASE)."""
import concurrent.futures as cf, json, os, sys, threading, time
os.environ.setdefault('OPENWAM_DATA_ROOT', os.path.expanduser('~/mnt/OpenWAM-data')); os.environ.setdefault('LIGHT_VE_EXE', os.path.expanduser('~/lv/light_ve_rail'))
SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE'); sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, '..', '..', 'CSL_Simulator', 'backend'))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target
from sweep import run, ro_factor
from check_map import changed
ROWS = ('11', '7.6', '4.8', '2.4', '1.6')
S = {'D': 'port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65', 'C': 'ex_delay=140 curtain_cd=0.65'}
S = {k: v for k, v in S.items() if k in os.environ.get('SETTINGS', 'DC')}
budget, rpms, ros_want = float(sys.argv[1]), [float(x) for x in sys.argv[2].split(',')], [float(x) for x in sys.argv[3].split(',')]
def parse(c):
    if ':' in c: return {p.split(':')[0]: p.split(':')[1].split(',') for p in c.split('|')}
    return {r: c.split(',') for r in ROWS}
cands = [(c, parse(c)) for c in sys.argv[4].split(';')]
maps = load_maps(os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'app_data'))
spec = json.load(open(os.environ.get('BASE', os.path.expanduser('~/lv/cells_low_base.json'))))
si, se, rf = maps['kf_evan1_soll'], maps['kf_avan1_soll'], maps['kf_rf_soll']
near = lambda r: min(si['y_axis'], key=lambda y: abs(y - float(r)))
ros = [min(rf['y_axis'], key=lambda y: abs(y - r)) for r in ros_want]
def maps_for(c):
    pin = {near(y): {float(r): float(a) for r, a in v.items()} for y, v in spec['intake'].items()}
    pex = {near(y): {float(r): float(a) for r, a in v.items()} for y, v in spec['exhaust'].items()}
    for r, (a, b, d) in (c or {}).items():
        y = near(r)
        if a != 'S': pin.setdefault(y, {})[3100.0] = float(a)
        if b != 'S': pex.setdefault(y, {})[3100.0] = float(b)
        if d != 'S': pex.setdefault(y, {})[3800.0] = float(d)
    return changed(si, pin, 'kf_evan1_soll'), changed(se, pex, 'kf_avan1_soll')
ang = lambda m, rpm, ro: (round(vanos_target(m[0], rpm, ro * ro_factor(rpm)), 6), round(vanos_target(m[1], rpm, ro * ro_factor(rpm)), 6))
M = {name: maps_for(c) for name, c in cands}; M[None] = (si, se)
jobs = sorted({(k, rpm, ro, *ang(m, rpm, ro)) for m in M.values() for rpm in rpms for ro in ros for k in S})
path = os.path.expanduser('~/lv/rows_cache.jsonl'); kept = {}
if os.path.exists(path):
    for l in open(path):
        r = json.loads(l); kept[tuple(r['key'])] = r
lock, t0 = threading.Lock(), time.time()
def one(key):
    if key in kept: return key, kept[key]
    if time.time() - t0 > budget: return key, None
    k, rpm, ro, ci, ce = key
    r = run([f'rpm={rpm}', f'ro={ro}', f'ro_factor={ro_factor(rpm)}', f'in={ci}', f'ex={ce}', 'cycles=40', 'p_amb=96050', 'T_amb=293.15', 'rail=1', *S[k].split()])
    r['key'] = list(key)
    with lock, open(path, 'a') as f: f.write(json.dumps(r) + '\n')
    return key, r
with cf.ThreadPoolExecutor(4) as pool:
    res = dict(pool.map(one, jobs))
left = sum(v is None for v in res.values())
if left:
    print(f'stopped by budget: {len(res) - left}/{len(res)} runs done'); sys.exit(3)
print('fresh gain [%] against the stock map (rail=1).  cand = intake 3100, exhaust 3100, exhaust 3800 (S = stock)   (* not converged)')
tot = {name: [] for name, _ in cands}
for k in S:
    for ro in ros:
        print(f' setting {k}  RO {ro:5.2f}       ' + ''.join(f'{int(x):>7d}' for x in rpms) + '    min    sum')
        for name, _ in cands:
            g = []
            for rpm in rpms:
                s, n = res[(k, rpm, ro, *ang(M[None], rpm, ro))], res[(k, rpm, ro, *ang(M[name], rpm, ro))]
                g.append(((n['fresh_pct'] / s['fresh_pct'] - 1) * 100, s['converged'] and n['converged']))
            tot[name] += [v for v, _ in g]
            print(f'  {name[-24:]:24s}' + ''.join(f'{v:+6.1f}{" " if ok else "*"}' for v, ok in g) + f'  {min(v for v, _ in g):+5.1f}  {sum(v for v, _ in g):+6.1f}')
print(' overall:  ' + '   '.join(f'{name[-24:]}: min {min(v):+.1f} sum {sum(v):+.0f}' for name, v in tot.items()))
