"""Factory exhaust topology in the kernel: no crosspipe, unequal front pipes (bank 1 480 mm, bank 2 280 mm from collector to catalyst), H 80 mm after the catalysts.
Part A: wide open at the stock VANOS angles against the factory fill table.  Part B: colder exhaust walls against BMW's KF_RF_KORR_DRREL.
usage: fac.py <budget s>   resumable through ~/lv/fac_cache.jsonl"""
import concurrent.futures as cf, json, os, sys, threading, time
os.environ.setdefault('OPENWAM_DATA_ROOT', os.path.expanduser('~/mnt/OpenWAM-data')); os.environ['LIGHT_VE_EXE'] = os.path.expanduser('~/lv/light_ve_fac')
SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE'); sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, '..', '..', 'CSL_Simulator', 'backend'))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target
from sweep import run, ro_factor
S = {'D': 'port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65', 'C': 'ex_delay=140 curtain_cd=0.65', 'N': ''}
FAC = 'xpipe=0 sec_len=380 sec_len_r=180 mid_len=100 post_cat_len=30 h_offset=50'
TOPO = {'F': FAC, 'F_eq': FAC.replace('sec_len=380 sec_len_r=180', 'sec_len=280'), 'F_noH': FAC + ' h_pipe=0'}
CAM = {'260': '', '268': 'in_dur=268 ex_dur=264'}
TW = {'Tw_export': 873, 'Tw_prim': 1073, 'Tw_col': 973, 'Tw_sec': 653, 'Tw_cat': 873, 'Tw_rear': 633}
RA = [1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3900, 4600, 5300, 6300, 6900, 7300, 7900]
RB = [1600, 1900, 2200, 2350, 3000, 3200, 4000, 5000]
def args(topo, k, cam, dT):
    kv = dict(a.split('=') for a in (S[k] + ' ' + TOPO[topo] + ' ' + CAM[cam]).split())
    if dT:
        for n, base in TW.items(): kv[n] = str(max(350.0, float(kv.get(n, base)) + dT))
    return [f'{a}={b}' for a, b in kv.items()]
keys = set()
for k in S:
    for cam in CAM:
        for x in RA: keys.add(('F', k, cam, 0, float(x)))
for topo in ('F_eq', 'F_noH'):
    for k in ('D', 'N'):
        for x in RA: keys.add((topo, k, '260', 0, float(x)))
for k in ('C', 'N'):
    for dT in (0, -100, -200, -400):
        for x in RB: keys.add(('F', k, '260', dT, float(x)))
keys = sorted(keys, key=lambda t: (-t[4], t))
app = os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'app_data')
maps = load_maps(app); si, se, rf = maps['kf_evan1_soll'], maps['kf_avan1_soll'], maps['kf_rf_soll']
RO = max(rf['y_axis'])
path = os.path.expanduser('~/lv/fac_cache.jsonl'); kept = {}
if os.path.exists(path):
    for l in open(path):
        r = json.loads(l); kept[tuple(r['key'])] = r
lock, t0, budget = threading.Lock(), time.time(), float(sys.argv[1])
def one(key):
    if key in kept: return key, kept[key]
    if time.time() - t0 > budget: return key, None
    topo, k, cam, dT, rpm = key
    f = ro_factor(rpm); ci, ce = vanos_target(si, rpm, RO * f), vanos_target(se, rpm, RO * f)
    t = time.time(); a = args(topo, k, cam, dT)
    r = run([f'rpm={rpm}', f'ro={RO}', f'ro_factor={f}', f'in={ci}', f'ex={ce}', 'cycles=40', 'p_amb=96050', 'T_amb=293.15', 'rail=1', *a])
    r.update(key=list(key), cam_in=ci, cam_ex=ce, secs=round(time.time() - t, 1), args=' '.join(['rail=1', *a]))
    with lock, open(path, 'a') as fh: fh.write(json.dumps(r) + '\n')
    return key, r
with cf.ThreadPoolExecutor(4) as pool:
    res = dict(pool.map(one, keys))
left = sum(v is None for v in res.values())
print(f'{len(res) - left}/{len(res)} runs done, errors {sum(1 for v in res.values() if v and "error" in v)}')
