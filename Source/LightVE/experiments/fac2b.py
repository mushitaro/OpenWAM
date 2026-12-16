"""Factory exhaust (owner's dimensions): colder exhaust walls against BMW's KF_RF_KORR_DRREL.  usage: fac2b.py <budget s>"""
import concurrent.futures as cf, json, os, sys, threading, time
os.environ.setdefault('OPENWAM_DATA_ROOT', os.path.expanduser('~/mnt/OpenWAM-data')); os.environ['LIGHT_VE_EXE'] = os.path.expanduser('~/lv/light_ve_cat')
SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE'); sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, '..', '..', 'CSL_Simulator', 'backend'))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target
from sweep import run, ro_factor
S = {'C': 'ex_delay=140 curtain_cd=0.65', 'N': ''}
BASE = 'xpipe=0 sec_len=750 sec_len_r=440 mid_len=440 post_cat_len=220 h_offset=50 res_d=49.6 rear_tail_len=820 cat_cpsi=300 cat_wall=0.05'
TW = {'Tw_export': 873, 'Tw_prim': 1073, 'Tw_col': 973, 'Tw_sec': 653, 'Tw_cat': 873, 'Tw_rear': 633}
RB = [1600, 1900, 2200, 2350, 3000, 3200, 4000, 5000]
keys = sorted(((k, dT, float(x)) for k in S for dT in (0, -100, -200, -400) for x in RB), key=lambda t: (-t[2], t))
app = os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'app_data')
maps = load_maps(app); si, se, rf = maps['kf_evan1_soll'], maps['kf_avan1_soll'], maps['kf_rf_soll']
RO = max(rf['y_axis'])
path = os.path.expanduser('~/lv/fac2b_cache.jsonl'); kept = {}
if os.path.exists(path):
    for l in open(path):
        r = json.loads(l); kept[tuple(r['key'])] = r
lock, t0, budget = threading.Lock(), time.time(), float(sys.argv[1])
def one(key):
    if key in kept: return key, kept[key]
    if time.time() - t0 > budget: return key, None
    k, dT, rpm = key
    f = ro_factor(rpm); ci, ce = vanos_target(si, rpm, RO * f), vanos_target(se, rpm, RO * f)
    a = (S[k] + ' ' + BASE).split() + ([f'{n}={max(350.0, b + dT)}' for n, b in TW.items()] if dT else [])
    r = run([f'rpm={rpm}', f'ro={RO}', f'ro_factor={f}', f'in={ci}', f'ex={ce}', 'cycles=40', 'p_amb=96050', 'T_amb=293.15', 'rail=1', *a])
    r.update(key=list(key), cam_in=ci, cam_ex=ce, args=' '.join(['rail=1', *a]))
    with lock, open(path, 'a') as fh: fh.write(json.dumps(r) + '\n')
    return key, r
with cf.ThreadPoolExecutor(4) as pool:
    res = dict(pool.map(one, keys))
left = sum(v is None for v in res.values())
print(f'{len(res) - left}/{len(res)} runs done, errors {sum(1 for v in res.values() if v and "error" in v)}')
if not left:
    print('rpm          ' + ''.join(f'{x:8d}' for x in RB))
    for k in S:
        for dT in (-100, -200, -400):
            print(f'{k} dTw{dT:5d}   ' + ''.join(f"{res[(k,dT,float(x))]['fresh_pct']/res[(k,0,float(x))]['fresh_pct']:7.3f}" + (' ' if res[(k,dT,float(x))]['converged'] and res[(k,0,float(x))]['converged'] else '*') for x in RB))
            print('   dT gas     ' + ''.join(f"{res[(k,0,float(x))]['T_primary_K']-res[(k,dT,float(x))]['T_primary_K']:7.0f} " for x in RB))
        print(f'{k} base fresh ' + ''.join(f"{res[(k,0,float(x))]['fresh_pct']:7.1f} " for x in RB)); print(f'{k} base resid ' + ''.join(f"{res[(k,0,float(x))]['residual_pct']:7.1f} " for x in RB))
