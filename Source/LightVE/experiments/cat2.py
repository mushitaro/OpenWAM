"""Catalyst cell density on the current topology (box in section 2, own chambers, res_d=90), setting D.  cat2_cache.jsonl
was: Box in section 2 (owner confirmed it is on the car, 2026-12-16): no box / each pipe its own chamber / chambers open to each other half-way.
Factory topology and the owner's car, bore 60 mm, lengths from the photo.  usage: box.py <budget s>   resumable through ~/lv/cat2_cache.jsonl"""
import concurrent.futures as cf, json, os, sys, threading, time
os.environ.setdefault('OPENWAM_DATA_ROOT', os.path.expanduser('~/mnt/OpenWAM-data')); os.environ['LIGHT_VE_EXE'] = os.path.expanduser('~/lv/light_ve_box')
SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE'); sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, '..', '..', 'CSL_Simulator', 'backend'))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target
from sweep import run, ro_factor
S = {'D': 'port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65', 'C': 'ex_delay=140 curtain_cd=0.65'}
REAR = 'post_cat_len=220 h_offset=50 sec2_d=60 res_d=90 res_offset=590 res_len=270 rear_tail_len=1010'   # H -> box 790, box 270, box -> flange 1010
T = {'F': 'xpipe=0 sec_len=750 sec_len_r=440 mid_len=440 ' + REAR, 'O': REAR}
B = {'empty': 'cat_cpsi=0', 'c200_w050': 'cat_cpsi=200 cat_wall=0.05', 'c400_w050': 'cat_cpsi=400 cat_wall=0.05', 'c400_w165': 'cat_cpsi=400 cat_wall=0.165'}
R = [1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3500, 3900, 4600, 5300]
keys = [(t, b, 'D', float(x)) for t in T for b in B for x in R]
keys.sort(key=lambda q: (q[2] != 'D', -q[3], q))
app = os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'app_data')
maps = load_maps(app); si, se, rf = maps['kf_evan1_soll'], maps['kf_avan1_soll'], maps['kf_rf_soll']
RO = max(rf['y_axis'])
path = os.path.expanduser('~/lv/cat2_cache.jsonl'); kept = {}
if os.path.exists(path):
    for l in open(path):
        r = json.loads(l); kept[tuple(r['key'])] = r
lock, t0, budget = threading.Lock(), time.time(), float(sys.argv[1])
def one(key):
    if key in kept: return key, kept[key]
    if time.time() - t0 > budget: return key, None
    t, b, k, rpm = key
    f = ro_factor(rpm); ci, ce = vanos_target(si, rpm, RO * f), vanos_target(se, rpm, RO * f)
    a = (S[k] + ' ' + T[t] + ' ' + B[b]).split()
    r = run([f'rpm={rpm}', f'ro={RO}', f'ro_factor={f}', f'in={ci}', f'ex={ce}', 'cycles=40', 'p_amb=96050', 'T_amb=293.15', 'rail=1', *a])
    r.update(key=list(key), cam_in=ci, cam_ex=ce, args=' '.join(['rail=1', *a]))
    with lock, open(path, 'a') as fh: fh.write(json.dumps(r) + '\n')
    return key, r
with cf.ThreadPoolExecutor(4) as pool:
    res = dict(pool.map(one, keys))
left = sum(v is None for v in res.values())
print(f'{len(res) - left}/{len(res)} runs done, errors {sum(1 for v in res.values() if v and "error" in v)}')
