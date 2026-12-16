"""Crosspipe moved rearward: front pipe length (collector to crosspipe, sec_len, measured 750 mm) swept at the stock VANOS angles, wide open, both settings, rail=1.
The pipe from the crosspipe to the catalyst keeps its length (mid_len=440), so everything downstream moves back with the crosspipe.
usage: xpos.py <budget s> [report]   resumable through ~/lv/xpos_cache.jsonl"""
import concurrent.futures as cf, csv, json, os, sys, threading, time
os.environ.setdefault('OPENWAM_DATA_ROOT', os.path.expanduser('~/mnt/OpenWAM-data')); os.environ.setdefault('LIGHT_VE_EXE', os.path.expanduser('~/lv/light_ve_rail'))
SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE'); sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, '..', '..', 'CSL_Simulator', 'backend'))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target
from sweep import run, ro_factor
S = {'D': 'port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65', 'C': 'ex_delay=140 curtain_cd=0.65'}
LENS = [int(x) for x in os.environ.get('LENS', '750,900,1050,1200,1350,1500').split(',')]
RPMS = [float(x) for x in os.environ.get('RPMS', '1600,1800,2100,2200,2400,2700,2900,3100,3300,3500,3700,3900,4600,5300,6300,6900,7300,7900').split(',')]
app = os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'app_data')
maps = load_maps(app); si, se, rf = maps['kf_evan1_soll'], maps['kf_avan1_soll'], maps['kf_rf_soll']
RO = max(rf['y_axis'])
keys = sorted(((k, L, rpm) for k in S for L in LENS for rpm in RPMS), key=lambda t: -t[2])
path = os.path.expanduser('~/lv/xpos_cache.jsonl'); kept = {}
if os.path.exists(path):
    for l in open(path):
        r = json.loads(l); kept[tuple(r['key'])] = r
lock, t0, budget = threading.Lock(), time.time(), float(sys.argv[1])
def one(key):
    if key in kept: return key, kept[key]
    if time.time() - t0 > budget: return key, None
    k, L, rpm = key
    f = ro_factor(rpm); ci, ce = vanos_target(si, rpm, RO * f), vanos_target(se, rpm, RO * f)
    t = time.time()
    r = run([f'rpm={rpm}', f'ro={RO}', f'ro_factor={f}', f'in={ci}', f'ex={ce}', 'cycles=40', 'p_amb=96050', 'T_amb=293.15', 'rail=1', *S[k].split(), f'sec_len={L}'])
    r.update(key=list(key), cam_in=ci, cam_ex=ce, secs=round(time.time() - t, 1))
    with lock, open(path, 'a') as fh: fh.write(json.dumps(r) + '\n')
    return key, r
with cf.ThreadPoolExecutor(4) as pool:
    res = dict(pool.map(one, keys))
left = sum(v is None for v in res.values())
print(f'{len(res) - left}/{len(res)} runs done, errors {sum(1 for v in res.values() if v and "error" in v)}')
if left or len(sys.argv) < 3: sys.exit(3 if left else 0)
j = len(rf['y_axis']) - 1; car = {x: rf['values'][j][n] * 100 for n, x in enumerate(rf['x_axis'])}
for f in ('inlet_pct', 'fresh_pct', 'residual_pct'):
    print(f'{f}, wide open, stock angles (* not converged)')
    print('  rpm        ' + ''.join(f'{int(x):>7d}' for x in RPMS))
    if f == 'inlet_pct': print('  car table  ' + ''.join(f'{car[x]:7.1f}' if x in car else '      -' for x in RPMS))
    for k in S:
        for L in LENS:
            print(f'  {k} {L:5d} mm ' + ''.join(f'{res[(k,L,x)][f]:6.1f}' + (' ' if res[(k,L,x)].get('converged') else '*') if 'error' not in res[(k,L,x)] else '    err' for x in RPMS))
out = os.environ.get('OUT')
if out:
    os.makedirs(out, exist_ok=True)
    cols = ['setting', 'sec_len_mm', 'rpm', 'ro', 'cam_in', 'cam_ex', 'car_table_pct', 'inlet_pct', 'fresh_pct', 'residual_pct', 'backpressure_bar', 'converged', 'cycles', 'last_change_pct', 'mass_bal', 'energy_bal', 'secs', 'args', 'error']
    with open(os.path.join(out, 'runs.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, cols, extrasaction='ignore'); w.writeheader()
        for (k, L, x), r in sorted(res.items()):
            w.writerow({**r, 'setting': k, 'sec_len_mm': L, 'rpm': x, 'ro': RO, 'car_table_pct': car.get(x, ''), 'args': f'rail=1 {S[k]} sec_len={L}'})
    print('wrote', os.path.join(out, 'runs.csv'))
