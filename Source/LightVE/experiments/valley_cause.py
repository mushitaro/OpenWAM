"""Cause of the wide-open valley: crosspipe (with / without) x intake (as the car is / narrow inlet pipe), stock VANOS angles, both settings, rail=1.
usage: valley_cause.py <budget s> [report]   resumable through ~/lv/vc_cache.jsonl; with 'report' prints the tables and writes runs.csv"""
import concurrent.futures as cf, csv, json, os, sys, threading, time
os.environ.setdefault('OPENWAM_DATA_ROOT', os.path.expanduser('~/mnt/OpenWAM-data')); os.environ.setdefault('LIGHT_VE_EXE', os.path.expanduser('~/lv/light_ve_rail'))
SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE'); sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, '..', '..', 'CSL_Simulator', 'backend'))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target
from sweep import run, ro_factor
S = {'D': 'port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65', 'C': 'ex_delay=140 curtain_cd=0.65'}
INTAKE = {'box0': '', 'box1': 'airbox=1',
          'pipe50x700': 'airbox=1 duct_d=50 duct_len=700 duct_exit_w=44.311 duct_exit_h=44.311',
          'pipe70x900': 'airbox=1 duct_d=70 duct_len=900 duct_exit_w=62.036 duct_exit_h=62.036'}
EXH = {'cross': '', 'nocross': 'xpipe=0'}
RPMS = [float(x) for x in os.environ.get('RPMS', '1800,2100,2200,2400,2700,2900,3100,3900,4600,5300,6300,6900,7300,7900').split(',')]
ONLY = os.environ.get('ONLY')            # e.g. ONLY=D limits the setting
app = os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'app_data')
maps = load_maps(app); si, se, rf = maps['kf_evan1_soll'], maps['kf_avan1_soll'], maps['kf_rf_soll']
RO = max(rf['y_axis'])
keys = [(k, i, e, rpm) for k in S if not ONLY or k in ONLY for e in EXH for i in INTAKE for rpm in RPMS]
keys.sort(key=lambda t: -t[3])           # fast (high rpm) cells first
path = os.path.expanduser('~/lv/vc_cache.jsonl'); kept = {}
if os.path.exists(path):
    for l in open(path):
        r = json.loads(l); kept[tuple(r['key'])] = r
lock, t0, budget = threading.Lock(), time.time(), float(sys.argv[1])
def one(key):
    if key in kept: return key, kept[key]
    if time.time() - t0 > budget: return key, None
    k, i, e, rpm = key
    f = ro_factor(rpm); ci, ce = vanos_target(si, rpm, RO * f), vanos_target(se, rpm, RO * f)
    t = time.time()
    r = run([f'rpm={rpm}', f'ro={RO}', f'ro_factor={f}', f'in={ci}', f'ex={ce}', 'cycles=40', 'p_amb=96050', 'T_amb=293.15', 'rail=1', *S[k].split(), *INTAKE[i].split(), *EXH[e].split()])
    r.update(key=list(key), cam_in=ci, cam_ex=ce, secs=round(time.time() - t, 1))
    with lock, open(path, 'a') as fh: fh.write(json.dumps(r) + '\n')
    return key, r
with cf.ThreadPoolExecutor(4) as pool:
    res = dict(pool.map(one, keys))
left = sum(v is None for v in res.values())
print(f'{len(res) - left}/{len(res)} runs done, errors {sum(1 for v in res.values() if v and "error" in v)}')
if left or len(sys.argv) < 3: sys.exit(3 if left else 0)
def row_at(m, ro):
    j = min(range(len(m['y_axis'])), key=lambda n: abs(m['y_axis'][n] - ro)); return {x: m['values'][j][n] * 100 for n, x in enumerate(m['x_axis'])}
car = row_at(rf, RO)
fac = None
try:
    fm = load_maps(app, ) if False else json.load(open(os.path.join(app, 'csl_ecu_maps.factory.bak.json')))
    fr = fm['kf_rf_soll']; fac = row_at(fr, max(fr['y_axis']))
except Exception as ex: print('factory table not read:', ex)
print('wide open, stock angles, inlet air [%]  (* not converged)')
print('  rpm            ' + ''.join(f'{int(x):>8d}' for x in RPMS))
print('  car table      ' + ''.join(f'{car.get(x, float("nan")):8.1f}' for x in RPMS))
if fac: print('  factory table  ' + ''.join(f'{fac.get(x, float("nan")):8.1f}' for x in RPMS))
for k in S:
    if ONLY and k not in ONLY: continue
    for e in EXH:
        for i in INTAKE:
            print(f'  {k} {e:8s}{i:11s}' [:17].ljust(17) + ''.join((f'{res[(k,i,e,x)]["inlet_pct"]:7.1f}' + (' ' if res[(k,i,e,x)].get('converged') else '*')) if 'error' not in res[(k,i,e,x)] else '     err' for x in RPMS))
out = os.environ.get('OUT')
if out:
    os.makedirs(out, exist_ok=True)
    cols = ['setting', 'intake', 'exhaust', 'rpm', 'ro', 'cam_in', 'cam_ex', 'car_table_pct', 'factory_table_pct', 'inlet_pct', 'fresh_pct', 'residual_pct', 'icv_pct', 'airbox_fill_pct', 'converged', 'cycles', 'last_change_pct', 'mass_bal', 'energy_bal', 'secs', 'args', 'error']
    with open(os.path.join(out, 'runs.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, cols, extrasaction='ignore'); w.writeheader()
        for (k, i, e, x), r in sorted(res.items()):
            w.writerow({**r, 'setting': k, 'intake': i, 'exhaust': e, 'rpm': x, 'ro': RO, 'car_table_pct': car.get(x), 'factory_table_pct': fac.get(x) if fac else '', 'args': ' '.join(['rail=1', S[k], INTAKE[i], EXH[e]]).strip()})
    print('wrote', os.path.join(out, 'runs.csv'))
