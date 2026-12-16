"""Catalyst substrate (laminar channels) in the can: factory topology against the factory table, and the owner's topology with its 200 cpsi catalysts.
usage: cat.py <budget s>   resumable through ~/lv/cat_cache.jsonl"""
import concurrent.futures as cf, json, os, sys, threading, time
os.environ.setdefault('OPENWAM_DATA_ROOT', os.path.expanduser('~/mnt/OpenWAM-data')); os.environ['LIGHT_VE_EXE'] = os.path.expanduser('~/lv/light_ve_cat')
SRC = os.path.expanduser('~/mnt/OpenWAM/Source/LightVE'); sys.path.insert(0, SRC); sys.path.insert(0, os.path.join(SRC, '..', '..', 'CSL_Simulator', 'backend'))
sys.dont_write_bytecode = True
from app.calibration_maps import load_maps, vanos_target
from sweep import run, ro_factor
S = {'D': 'port_ex_len=120 Tw_export=673 Tw_prim=773 Tw_col=723 curtain_cd=0.65', 'C': 'ex_delay=140 curtain_cd=0.65', 'N': ''}
TOPO = {'F': 'xpipe=0 sec_len=380 sec_len_r=180 mid_len=100 post_cat_len=30 h_offset=50', 'O': ''}
CAT = {'200': 'cat_cpsi=200 cat_wall=0.05', '400': 'cat_cpsi=400 cat_wall=0.165', '600': 'cat_cpsi=600 cat_wall=0.1'}
RA = [1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3900, 4600, 5300, 6300, 6900, 7300, 7900]
RO_ = [1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3300, 3500, 3700, 3900, 4600, 5300, 6300, 6900, 7300, 7900]
keys = set()
for k in S:
    for c in CAT:
        for x in RA: keys.add(('F', k, c, float(x)))
for k in ('D', 'C'):
    for x in RO_: keys.add(('O', k, '200', float(x)))
keys = sorted(keys, key=lambda t: (-t[3], t))
app = os.path.join(os.environ['OPENWAM_DATA_ROOT'], 'active', 'app_data')
maps = load_maps(app); si, se, rf = maps['kf_evan1_soll'], maps['kf_avan1_soll'], maps['kf_rf_soll']
RO = max(rf['y_axis'])
path = os.path.expanduser('~/lv/cat_cache.jsonl'); kept = {}
if os.path.exists(path):
    for l in open(path):
        r = json.loads(l); kept[tuple(r['key'])] = r
lock, t0, budget = threading.Lock(), time.time(), float(sys.argv[1])
def one(key):
    if key in kept: return key, kept[key]
    if time.time() - t0 > budget: return key, None
    topo, k, c, rpm = key
    f = ro_factor(rpm); ci, ce = vanos_target(si, rpm, RO * f), vanos_target(se, rpm, RO * f)
    t = time.time(); a = (S[k] + ' ' + TOPO[topo] + ' ' + CAT[c]).split()
    r = run([f'rpm={rpm}', f'ro={RO}', f'ro_factor={f}', f'in={ci}', f'ex={ce}', 'cycles=40', 'p_amb=96050', 'T_amb=293.15', 'rail=1', *a])
    r.update(key=list(key), cam_in=ci, cam_ex=ce, secs=round(time.time() - t, 1), args=' '.join(['rail=1', *a]))
    with lock, open(path, 'a') as fh: fh.write(json.dumps(r) + '\n')
    return key, r
with cf.ThreadPoolExecutor(4) as pool:
    res = dict(pool.map(one, keys))
left = sum(v is None for v in res.values())
print(f'{len(res) - left}/{len(res)} runs done, errors {sum(1 for v in res.values() if v and "error" in v)}')
