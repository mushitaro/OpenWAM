"""The VANOS estimate, version 2 and on: from a request in OpenWAM-data to the file TUNER's VANOS tab reads.

Motion design §4.3. One way for every calculation to reach the car:

An estimate is computed from a TUNER session's BIN, never from a BIN on the desk (operator,
2026-12-18): the request names the session, and the car image comes out of the SYNC store.

  1. Make a folder  OpenWAM-data/active/vanos_estimate_v<N>_<yyyymmdd>/  and put a request in it,
     tuner.json (format below), naming the session ("session": "984"). N is the next version:
     `python vanos_estimate.py next` prints it.
  2. python Source/LightVE/estimate/vanos_estimate.py build vanos_estimate_v<N>_<yyyymmdd> [--run-missing JOBS]
     Pulls the session once into session/ (TUNER `npm run notebook -- pull`: car.bin is the session's
     CAR IMAGE, vanos-target.json says which session the estimate belongs to). Computes the car's
     angles from car.bin, takes every number from light_ve runs named by their arguments, and writes
     estimate.json, estimate.json.sha256, runs.jsonl (only runs it made itself) and REPORT.md into
     the folder. A number the runs do not have is written as null and its run is listed in
     missing_runs; with --run-missing it runs them first with the kernel the request names, after
     checking that kernel's sha256 and that it reproduces one cached run exactly. A session with no
     BIN is refused: TUNER makes a session without one and reads the BIN off the car first.
  3. python vanos_estimate.py send vanos_estimate_v<N>_<yyyymmdd>
     Adds the file to the session's notebook in the store (TUNER `npm run notebook -- estimate`).
     The session's state decides where: a draft takes it; a finished session's draft NEXT child on
     its car image takes it; otherwise the finished session takes it and the tab makes that child.
     The device takes it in when it next opens or syncs the session. Nobody picks a file.
  4. python vanos_estimate.py check  rebuilds every version from its request and sources and fails
     on any drift: a source or request whose bytes changed, a version chain that does not link, a
     rebuild that does not give the same numbers, a schema that no longer validates.

Version 1 (vanos-estimate/1, export_vanos_estimate.py) stays as it was and TUNER still reads it.
Nothing here writes outside the request's own folder, and nothing is overwritten.

tuner.json
----------
{
  "title": "...", "asked": "the operator's words, with the date",
  "session": "984",                  # the TUNER session whose car image the estimate is computed from
  "maps": {                          # the proposal, per cam
    "intake":  {"file": "active/<folder>/<file>.json", "key": "<key>"}    # a whole 16x16 map {x_axis,y_axis,values}
             | {"car_plus_cells": {"file": "...", "key": "intake"}}         # the car's map with cells {row: {rpm: angle}}
             | "car"
    "exhaust": same
  },
  "compare": null | {"label": "...", "intake": <same as maps>, "exhaust": <same>},
  "runs": ["active/<folder>/runs.jsonl", ...],             # where the numbers come from, read only
  "settings": {"C2": "<argument tokens>", "D2": "..."},    # how a run says which setting it is
  "common_args": "<tokens every run must carry>",         # topology, atmosphere, cycles
  "kernel": {"exe": "/home/.../light_ve_x", "sha256": "..."},   # for --run-missing (WSL)
  "results": {"rpm": [...], "ro": [...], "reverse_flow": [1.0], "wide_open_reverse_flow": [0.6]},
  "test": {"what": "...", "hold": "...", "hold_ro_min": 60, "move_max_ro": 20, "reverse_flow": [1.0, 0.6, 0.4],
           "cells": [{"rpm": 3100, "ro": 100, "cam": "intake", "angles": [85, 100]}]},
  "limits": ["..."],
  "cam_alone": {"within_deg": 15, "step_deg": 5, "range": {"intake": [70, 130], "exhaust": [83, 128]}},   # optional, see below
  "blocks": [                        # version 6 on: which (rpm, RO) of the results table are calculated at all
    {"rpm": [3000, ...], "ro": [2.4, ...]},                    # as the version before; its cells must come out the same
    {"rpm": [1600, ...], "ro": [0.4, ...], "accept": {         # a cell here has numbers only if the model matches the car
        "car_air": "active/<folder>/car_air.json",             #   what the car took, per kf_rf_soll cell, from the logs
        "min_samples": 10, "max_off_pct": 10}}
  ]
}
With "accept", a cell keeps its numbers only when the car has a record there, every run converged, both
settings are within max_off_pct of the car's air at the car's own angles, and the settings agree on the
direction of the proposal; a test cell also needs the settings to agree on the direction of every step.
Any other cell is null, never tested, and named in limits with its reason. Nothing is filled in from
the cells beside it.
With "cam_alone", every results row at reverse flow 1.0 also says cam_alone_gain_pct: for each cam, the
largest change of the air (%, against the car's angles) when that cam alone is moved up to within_deg
either way inside "range" (display angles; the range the car's own map uses), the other cam on the
car's map. The car's own angle is not one of the moved angles, so the number is negative where every
move loses air. It is written only when converged runs reach both ends of that span with no gap over
step_deg; otherwise, and in every cell without numbers, it is null. It never asks for a run
(missing_runs does not list them) and is never filled in from another cell or from the proposal.
A test cell's steps are generated: the car's angle (reference), each requested angle, the car's
angle again. The other cam stays at the car's angle. The expected change of a step is the run at
that angle against the run at the car's angles, per setting and reverse-flow factor.
"""
import concurrent.futures as cf
import datetime, glob, hashlib, math, json, os, re, struct, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
# The angle lookup and the derived run arguments come from the checkout the experiments ran in (the
# experiments' own scripts import the same two files from it). Their sha256 go into every version, and
# `check` fails when either changes, so a version never silently rests on code that moved.
CODE_REPO = os.environ.get("OPENWAM_REPO", "C:/Users/kazuh/OpenWAM").replace("\\", "/")
CODE = ["CSL_Simulator/backend/app/calibration_maps.py", "Source/LightVE/sweep.py"]
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(CODE_REPO, "Source", "LightVE"))
sys.path.insert(0, os.path.join(CODE_REPO, "CSL_Simulator", "backend"))
from app.calibration_maps import extract_vanos, vanos_target  # noqa: E402  (read only)
from sweep import ro_factor, icv_area  # noqa: E402  (read only)

ROOT = os.environ.get("OPENWAM_DATA_ROOT", "C:/Users/kazuh/OpenWAM-data").replace("\\", "/")
ACTIVE = ROOT + "/active"
APP = ACTIVE + "/app_data"
TUNER = os.environ.get("TUNER_REPO", "C:/Users/kazuh/E46M3CSL_TuningTool").replace("\\", "/")
SCHEMA = os.path.join(HERE, "vanos_estimate.v2.schema.json")
FOLDER_RE = re.compile(r"^vanos_estimate_v(\d+)_(\d{8})$")
LAYOUT = {"KF_EVAN1_SOLL": (0x18D0, 0x18F0, 0x1910, 256), "KF_AVAN1_SOLL": (0x1BF6, 0x1C16, 0x1C36, 256)}
CAMS = ("intake", "exhaust")
JA = {"intake": "吸気", "exhaust": "排気"}

sha = lambda b: hashlib.sha256(b).hexdigest()
fsha = lambda p: sha(open(p, "rb").read())


def rel(p):
    return os.path.relpath(p, ROOT).replace("\\", "/")


# ── versions ────────────────────────────────────────────────────────────────────────────────────

def versions():
    """Every estimate on this PC: [(version, path)], oldest first. v1 lives in its own folder name."""
    out = []
    for p in glob.glob(ACTIVE + "/vanos_estimate_v*/estimate.json"):
        p = p.replace("\\", "/")
        v = json.load(open(p, encoding="utf-8"))["identity"]["version"]
        out.append((v, p))
    out.sort()
    if len({v for v, _ in out}) != len(out):
        raise SystemExit("two estimates claim the same version: " + ", ".join(p for _, p in out))
    return out


# ── maps ────────────────────────────────────────────────────────────────────────────────────────

def car_maps(image):
    m = extract_vanos(image)
    return {"intake": m["kf_evan1_soll"], "exhaust": m["kf_avan1_soll"]}


def npm_notebook(*args):
    """TUNER's desk tool, through its own Cloudflare login (it reads and adds to the SYNC store)."""
    o = subprocess.run(["npm.cmd" if os.name == "nt" else "npm", "run", "-s", "notebook", "--", *args], cwd=TUNER,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if o.returncode != 0:
        raise SystemExit("TUNER notebook " + " ".join(args[:2]) + " failed:\n" + (o.stderr or o.stdout)[-1500:])
    return o.stdout


def session_car(req, folder, rebuilding):
    """The session's car image and where its estimate belongs, pulled once into session/ and read from
    there ever after, so a rebuild sees the bytes the version was computed on."""
    d = folder + "/session"
    if not os.path.exists(d + "/vanos-target.json"):
        if rebuilding:
            raise SystemExit(f"{d} is missing; the version cannot be rebuilt")
        npm_notebook("pull", str(req["session"]), "--out", d)
    target = json.load(open(d + "/vanos-target.json", encoding="utf-8"))
    if target["car"] is None:
        raise SystemExit(f"session #{target['session']['seq']} has no BIN. {target['why']}")
    if target["car"]["source"] == "flash-guess":
        raise SystemExit(f"session #{target['session']['seq']}: its car image is a guess (no stored car image and no flash matches); read the BIN off the car first")
    image = open(d + "/car.bin", "rb").read()
    if sha(image) != target["car"]["sha256"] or len(image) != 65536:
        raise SystemExit(f"{d}/car.bin is not the car image vanos-target.json names")
    return d, image, target


def plain(t):
    return {"x_axis": [int(x) for x in t["x_axis"]], "y_axis": [float(y) for y in t["y_axis"]],
            "values": [[float(v) for v in r] for r in t["values"]]}


def resolve_map(spec, cam, car, used):
    if spec == "car":
        return plain(car[cam])
    if "car_plus_cells" in spec:
        f = ROOT + "/" + spec["car_plus_cells"]["file"]
        used.add(f)
        cells = json.load(open(f, encoding="utf-8"))[spec["car_plus_cells"]["key"]]
        t = plain(car[cam])
        for y, row in cells.items():
            r = min(range(16), key=lambda k: abs(t["y_axis"][k] - float(y)))
            for rpm, a in row.items():
                t["values"][r][t["x_axis"].index(int(rpm))] = float(a)
        return t
    f = ROOT + "/" + spec["file"]
    used.add(f)
    return plain(json.load(open(f, encoding="utf-8"))[spec["key"]])


def lin(xs, vs, x):
    if x <= xs[0]:
        return vs[0]
    for a, b, va, vb in zip(xs, xs[1:], vs, vs[1:]):
        if x <= b:
            return va + (vb - va) * (x - a) / (b - a)
    return vs[-1]


def on_axis(t, axis):
    """The map read again at other rpm breakpoints, as the DME would interpolate it, in whole degrees
    (the cells are signed bytes)."""
    return {"x_axis": list(axis), "y_axis": list(t["y_axis"]), "values": [[float(round(lin(t["x_axis"], r, x))) for x in axis] for r in t["values"]]}


def angle(t, rpm, ro):
    return round(vanos_target(t, rpm, ro * ro_factor(rpm)), 2)


# ── runs ────────────────────────────────────────────────────────────────────────────────────────

def toks(args):
    return args.split()


def tokval(tk, name):
    for t in tk:
        if t.startswith(name + "="):
            return float(t.split("=", 1)[1])
    return None


# Arguments that say which point a run is. Every other argument must be the request's common_args plus
# exactly one setting's, token for token, or the run is not this calculation's and is never used.
POINT = ("rpm", "ro", "ro_factor", "in", "ex", "rev_in", "rev_ex", "icv_mm2", "cyl_out")


class Runs:
    """Every light_ve run of the request's files, found by what its arguments say."""

    def __init__(self, files, settings, common):
        self.settings, self.common = settings, sorted(common.split())
        self.rows, self.disagree = [], set()
        self.index = {}
        for f in files:
            for line in open(f, encoding="utf-8"):
                r = json.loads(line)
                if "args" in r:
                    r["_file"] = f
                    self.rows.append(r)
                    tk = toks(r["args"])
                    self.index.setdefault((tokval(tk, "rpm"), tokval(tk, "ro")), []).append(r)

    def setting_of(self, tk):
        """The setting whose arguments, with common_args, are exactly the run's non-point arguments."""
        rest = sorted(t for t in tk if t.split("=", 1)[0] not in POINT)
        names = [s for s, a in self.settings.items() if sorted(self.common + a.split()) == rest]
        if not names:
            return None
        rpm = tokval(tk, "rpm")
        # The derived arguments must be what sweep.py derives today, or the run is from another rule.
        if abs(tokval(tk, "ro_factor") - ro_factor(rpm)) > 1e-9 or f"{icv_area(rpm):.2f}" != f"{tokval(tk, 'icv_mm2'):.2f}":
            return None
        return names[0]

    def matches(self, r, s, v, rpm, ro, ci, ce):
        tk = toks(r["args"])
        return (self.setting_of(tk) == s
                and tokval(tk, "rev_in") == v and tokval(tk, "rev_ex") == v
                and tokval(tk, "rpm") == rpm and abs(tokval(tk, "ro") - ro) < 1e-9
                and abs(tokval(tk, "in") - ci) < 0.005 and abs(tokval(tk, "ex") - ce) < 0.005)

    def near(self, rpm, ro):
        return self.index.get((float(rpm), float(ro)), [])

    def unconverged(self, s, v, rpm, ro, ci, ce):
        """The run was made to its end and did not settle: a result, not a gap."""
        return any("error" not in r and not r.get("converged") and self.matches(r, s, v, rpm, ro, ci, ce) for r in self.near(rpm, ro))

    def get(self, s, v, rpm, ro, ci, ce):
        hit = [r for r in self.near(rpm, ro) if "error" not in r and r.get("converged") and self.matches(r, s, v, rpm, ro, ci, ce)]
        if not hit:
            return None
        # The same arguments in two files: the earlier file in the request wins. The two caches were made
        # by builds that differ in the last digits (0.006 of 121.64 seen); more than 0.1 % apart means
        # the arguments do not say everything about the run, and nothing is built on it.
        lo, hi = min(r["inlet_pct"] for r in hit), max(r["inlet_pct"] for r in hit)
        if hi > lo * 1.001:
            raise SystemExit(f"the same run gives different numbers ({lo}, {hi}): {s} {v} {rpm} {ro} {ci} {ce} in "
                             + ", ".join(sorted({rel(r['_file']) for r in hit})))
        if hi != lo:
            self.disagree.add((s, v, rpm, ro, ci, ce, lo, hi))
        return hit[0]["inlet_pct"]

    def cam_alone(self, s, rpm, ro, at, cam, spec):
        """The largest change (%) from moving one cam alone, or None where the runs do not cover the span."""
        other = "exhaust" if cam == "intake" else "intake"
        key = {"intake": "in", "exhaust": "ex"}
        lo, hi = spec["range"][cam]
        lo, hi = max(lo, at[cam] - spec["within_deg"]), min(hi, at[cam] + spec["within_deg"])
        base = self.get(s, 1.0, rpm, ro, at["intake"], at["exhaust"])
        if base is None:
            return None
        gains = {}
        for r in self.near(rpm, ro):
            tk = toks(r["args"])
            a, o = tokval(tk, key[cam]), tokval(tk, key[other])
            if a in gains or abs(o - at[other]) >= 0.005 or abs(a - at[cam]) < 0.005 or not lo - 0.011 <= a <= hi + 0.011:
                continue
            x = self.get(s, 1.0, rpm, ro, *((a, at[other]) if cam == "intake" else (at[other], a)))
            if x is not None:
                gains[a] = (x / base - 1) * 100
        seen = sorted([at[cam], *gains])
        # 0.011: angles are kept to two decimals, so an end or a step can be off by a rounding of each.
        if not gains or seen[0] > lo + 0.011 or seen[-1] < hi - 0.011 or max(b - a for a, b in zip(seen, seen[1:])) > spec["step_deg"] + 0.011:
            return None
        return round(max(gains.values()), 2) + 0.0      # + 0.0: never "-0.0"

    def template(self, s, rpm, ro):
        for r in self.rows:
            tk = toks(r["args"])
            if "error" not in r and r.get("converged") and self.setting_of(tk) == s \
                    and tokval(tk, "rpm") == rpm and abs(tokval(tk, "ro") - ro) < 1e-9:
                return r
        return None


def wsl(cmd):
    return subprocess.run(["wsl", "-e", *cmd], capture_output=True, text=True, encoding="utf-8", errors="replace")


def run_kernel(exe, args):
    # wsl.exe itself sometimes fails to start a process when many start at once (Wsl/Service
    # E_UNEXPECTED or 0x8007274c, in UTF-16, all jobs in the same second): that is not the kernel's
    # answer, so try again a few times before recording an error.
    for attempt in range(4):
        o = wsl([exe, "quiet", *args.split()])
        line = next((l for l in o.stdout.splitlines() if l.startswith("RESULT")), None)
        if line is not None or "W\x00s\x00l\x00/" not in (o.stderr + o.stdout):
            break
        time.sleep(5 + 10 * attempt)
    r = {"args": args, "utc": time.strftime("%Y%m%dT%H%M%S", time.gmtime()), "by": "vanos_estimate.py --run-missing"}
    if line is None:
        r["error"] = (o.stderr or o.stdout).strip()[-300:]
    else:
        r.update({k: float(x) for k, x in (kv.split("=") for kv in line.split()[1:])})
    return r


def with_args(args, **kw):
    out = []
    for t in args.split():
        k = t.split("=", 1)[0]
        out.append(f"{k}={kw[k]}" if k in kw else t)
    return " ".join(out)


def run_missing(req, runs, missing, folder, jobs):
    exe, want = req["kernel"]["exe"], req["kernel"]["sha256"]
    got = wsl(["sha256sum", exe]).stdout.split()[:1]
    if got != [want]:
        raise SystemExit(f"kernel {exe} has sha256 {got}, the request names {want}")
    todo = []
    for m in missing:
        t = runs.template(m["setting"], m["rpm"], m["ro"])
        if t is None and "blocks" not in req:
            raise SystemExit(f"no run to take the arguments from for {m}")
        if t is None:
            # A point no earlier calculation has: the same arguments, with what sweep.py derives from the rpm.
            t = {"args": (f"rpm={m['rpm']} ro={m['ro']} ro_factor={ro_factor(m['rpm'])} in=0 ex=0 {req['common_args']} "
                          f"{req['settings'][m['setting']]} icv_mm2={icv_area(m['rpm']):.2f} rev_in=1.0 rev_ex=1.0 cyl_out=1")}
        todo.append(with_args(t["args"], **{"in": m["intake"], "ex": m["exhaust"], "rev_in": m["reverse_flow"], "rev_ex": m["reverse_flow"]}))
    # The kernel must give a cached run's number back exactly, or its numbers cannot sit beside the cache's.
    probe = next(r for r in runs.rows if "error" not in r and r.get("converged") and runs.setting_of(toks(r["args"])))
    again = run_kernel(exe, probe["args"])
    if "error" in again or round(again["inlet_pct"], 6) != round(probe["inlet_pct"], 6):
        raise SystemExit(f"the kernel does not reproduce {rel(probe['_file'])}: {probe['inlet_pct']} then {again.get('inlet_pct', again.get('error'))}")
    print(f"kernel reproduces a cached run exactly ({probe['inlet_pct']}); running {len(todo)}")
    lock, path = threading.Lock(), folder + "/runs.jsonl"

    def one(a):
        r = run_kernel(exe, a)
        with lock, open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(r) + "\n")
        return r
    t0 = time.time()
    with cf.ThreadPoolExecutor(jobs) as pool:
        res = list(pool.map(one, todo))
    bad = [r for r in res if "error" in r or not r.get("converged")]
    print(f"{len(res)} runs in {time.time() - t0:.0f} s, {len(bad)} failed or not converged", flush=True)
    if "blocks" in req:
        bad = [r for r in bad if "error" in r]      # one that does not settle is a result: its cell gets no number
    if bad:
        raise SystemExit("runs failed: " + json.dumps(bad[:3]))


# ── the step-1 test, made from every computed cell (version 5 on; owner 2026-12-21) ─────────────

def auto_cells(T, R, settings, car, maps, need, pct, rows, grid=None):
    """Every computed (rpm, RO) where the proposal moves a cam by a degree or more becomes a test cell
    for that cam (the other cam stays on the car's map, as the car is commanded): steps from the car's
    angle toward the proposal's, 5 degrees apart, with an angle put in between wherever one step would
    change the air by more than max_step_pct (lowest or highest calculation), never more than
    max_deg from the car's map and never past +max_total_pct in total. Where it stops short of the
    proposal, the cell says why. Part load first: the cells come in the order of the results' RO. Wide open is
    the RO 100 row only (not 85). The last test step is the proposal's own angle, a whole degree that
    does not go past it; a proposal that moves both cams gives two cells, one for each (the review,
    2026-12-21). Back to the car's angle at the end in one go is outside the 10 % rule."""
    A = T["auto"]
    step_deg, max_deg = A["step_deg"], A["max_deg"]
    max_step, max_total, min_move = A["max_step_pct"], A["max_total_pct"], A["min_move_deg"]
    rpms = [r for r in R["rpm"] if A["rpm_min"] <= r <= A["rpm_max"]]
    cells, dropped = [], []
    apart = []
    full = float(A["full_ro"])
    for ro in R["ro"]:
        ro = float(ro)
        if ro in A.get("skip_ro", []):
            continue
        for rpm in rpms:
            i = R["rpm"].index(rpm)
            ca = {k: angle(car[k], rpm, ro) for k in CAMS}
            # The cell must be one the results computed, for every setting, at reverse flow 1.0.
            if not all(any(r["setting"] == s and r["reverse_flow"] == 1.0 and r["ro"] == ro
                           and r["proposal_gain_pct"][i] is not None for r in rows) for s in settings):
                continue
            for cam in CAMS:
                prop = angle(maps[cam], rpm, ro)
                delta = prop - ca[cam]
                if abs(delta) < min_move:
                    continue
                sign = 1 if delta > 0 else -1
                reach = min(abs(delta), max_deg)
                other = "exhaust" if cam == "intake" else "intake"

                def air(a):
                    at = dict(ca, **{cam: a})
                    return {(s, v): need(s, v, rpm, ro, at["intake"], at["exhaust"]) for s in settings for v in T["reverse_flow"]}
                ref = air(ca[cam])

                def against(x, y):
                    """Per calculation, x's air against y's in %, or None while a run is missing."""
                    if any(x[k] is None or y[k] is None for k in x):
                        return None
                    return {k: pct(x[k], y[k]) for k in x}

                # 5-degree marks toward the proposal, ending on the proposal's own angle (or max_deg
                # from the car's), as a whole degree that never goes past it.
                far = ca[cam] + sign * reach
                end = math.floor(far + 1e-9) if sign > 0 else math.ceil(far - 1e-9)
                marks = [round(ca[cam] + sign * d) for d in range(step_deg, int(reach) + 1, step_deg)]
                marks = [a for a in marks if (a - end) * sign < 0] + [end]
                steps, why, prev_a, prev = [], None, ca[cam], ref
                todo = [a for a in marks if abs(a - ca[cam]) >= 0.5]
                if not todo:
                    why = f"提案（{prop:g}）は車の角度（{ca[cam]:g}）と、表示の 1 度の刻みでは同じ"
                while todo:
                    a = todo[0]
                    here = air(float(a))
                    tot, jump = against(here, ref), against(here, prev)
                    if tot is None or jump is None:
                        why = "計算が足りない（missing_runs）。足りない計算を流すと続きが出る"
                        if grid is not None and any(u[2:4] == (rpm, ro) and u[4 + CAMS.index(cam)] == float(a) for u in grid.unsettled):
                            why = f"{a:g} の計算が収束しない"
                        break
                    if max(abs(v) for v in jump.values()) > max_step:
                        mid = round((prev_a + a) / 2)
                        if mid in (round(prev_a), a):
                            why = (f"{prev_a:g} から {a:g} の 1 度で、空気が {max_step:g} % を超えて変わる。"
                                   f"間に置ける角度が無いので、ここで止めた")
                            break
                        todo.insert(0, mid)
                        continue
                    if max(tot.values()) > max_total:
                        why = (f"{a:g} では、車の角度からの空気の変化が最大 {max(tot.values()):+.1f} % で、"
                               f"+{max_total:g} % を超える。その手前で止めた")
                        break
                    by = [{"setting": s, "reverse_flow": v, "pct": tot[(s, v)]} for s in settings for v in T["reverse_flow"]]
                    steps.append({"angle_display": float(a), "role": "test", "expected": {
                        "min_pct": min(b["pct"] for b in by), "max_pct": max(b["pct"] for b in by),
                        "how": (f"{rpm:,} rpm・開度 {ro:g} %。{JA[cam]}を {ca[cam]:g} から {float(a):g} へ動かし、{JA[other]}は車のマップの {ca[other]:g} のまま。"
                                f"設定 {'・'.join(settings)}、弁の逆流の係数 {'・'.join(f'{v:g}' for v in T['reverse_flow'])} の {len(by)} 通りの計算の幅。"
                                f"前の段からの変化は {min(jump.values()):+.1f}〜{max(jump.values()):+.1f} %"),
                        "by": by}})
                    prev_a, prev = float(a), here
                    todo.pop(0)
                judged = grid is not None and grid.accept(rpm, ro) is not None
                if judged and steps:
                    split = [st for st in steps if any(
                        min(q) < 0 < max(q) for v in T["reverse_flow"]
                        for q in [[b["pct"] for b in st["expected"]["by"] if b["reverse_flow"] == v]])]
                    if split:
                        apart.append(f"{rpm:,} rpm・開度 {ro:g} %・{JA[cam]}（車 {ca[cam]:g}、提案 {prop:g}）：" + "、".join(
                            f"{st['angle_display']:g} で " + "／".join(f"{b['setting']} {b['pct']:+.2f} %" for b in st["expected"]["by"] if b["reverse_flow"] == v)
                            + f"（逆流の係数 {v:g}）" for st in split[:1] for v in T["reverse_flow"]
                            if min(b["pct"] for b in st["expected"]["by"] if b["reverse_flow"] == v) < 0
                            < max(b["pct"] for b in st["expected"]["by"] if b["reverse_flow"] == v)))
                        continue
                if why is None and abs(delta) > max_deg:
                    why = (f"提案は車の角度から {delta:+g} 度。マップから {max_deg:g} 度より先は出さない"
                           f"（提案の角度 {prop:g}）")
                hold_min = A["hold_ro_min_full"] if ro >= full else round(ro - A["part_margin_ro"], 2)
                if judged:
                    # 2 points of RO is wider than the cell itself down here: the cell's own lower edge
                    # on kf_rf_soll, half way to the breakpoint below.
                    hold_min = grid.lower_edge(ro)
                cell = {"rpm": rpm, "ro": ro, "cam": cam, "hold_ro_min": hold_min,
                        "hold": (T["hold"] if ro >= full else
                                 A["hold_part"].format(ro=f"{ro:g}", lo=f"{hold_min:g}")),
                        "car_angles": ca,
                        "steps": [{"angle_display": ca[cam], "role": "reference", "expected": None}, *steps,
                                  {"angle_display": ca[cam], "role": "reference", "expected": None}]}
                # The schema has no field for why a cell stops short: it is said on its last step, and a
                # cell with no step at all is said in the version's limits instead.
                if not steps:
                    dropped.append(f"{rpm:,} rpm・開度 {ro:g} %・{JA[cam]}（車 {ca[cam]:g}、提案 {prop:g}）：{why}")
                    continue
                if why:
                    steps[-1]["expected"]["how"] += f"。この先は出さない：{why}"
                cells.append(cell)
    return (cells, dropped) if grid is None else (cells, dropped, apart)


# ── where the results table is calculated, and where the model is good enough (version 6 on) ─────

class Grid:
    """The request's "blocks": which cells of the results table are calculated, and, for a block with
    "accept", which of them may carry numbers. The car's air is its own kf_rf_soll times what the
    lambda correction of the driving logs says that table is off by (car_air.json)."""

    def __init__(self, blocks, image, used):
        self.blocks, self.unsettled = blocks, set()
        u = lambda at, n: struct.unpack(f">{n}H", image[at:at + 2 * n])
        self.X, self.Y = [float(v) for v in u(0xD2FE, 20)], [v * 100 / 32768 for v in u(0xD326, 24)]
        self.T = [[v / 10 for v in u(0xD356 + 40 * i, 20)] for i in range(24)]
        self.air = {}
        for b in blocks:
            if "accept" in b:
                f = ROOT + "/" + b["accept"]["car_air"]
                used.add(f)
                self.air[id(b)] = json.load(open(f, encoding="utf-8"))["cells"]

    def block(self, rpm, ro):
        return next((b for b in self.blocks if rpm in b["rpm"] and float(ro) in map(float, b["ro"])), None)

    def accept(self, rpm, ro):
        b = self.block(rpm, ro)
        return b.get("accept") if b else None

    def table(self, rpm, ro):
        return lin(self.Y, [lin(self.X, r, rpm) for r in self.T], ro)

    def nearest(self, ro):
        return min(range(24), key=lambda k: abs(self.Y[k] - ro))

    def lower_edge(self, ro):
        k = self.nearest(ro)
        return round((self.Y[k] + self.Y[k - 1]) / 2, 2)

    def refuse(self, rpm, ro, base):
        """Why this cell gets no number, or None. base: {setting: the model's air at the car's angles}."""
        b = self.block(rpm, ro)
        A, y = b["accept"], self.nearest(ro)
        c = self.air[id(b)].get(f"{rpm}|{round(self.Y[y], 2)}")
        n = c["n"] if c else 0
        if n < A["min_samples"] or not c["logs"]:
            return f"実車の記録が足りない（λ の補正が動いている一定走行が {n} 点）ので、計算が車と合うか確かめられない"
        want = self.table(rpm, ro) * c["air"] / c["table"]
        off = {s: (v / want - 1) * 100 for s, v in base.items()}
        if max(abs(v) for v in off.values()) > A["max_off_pct"]:
            return ("純正の角度での空気量が、実車（kf_rf_soll × λ の補正、" + f"{want:.1f} %）と {A['max_off_pct']:g} % を超えて違う（"
                    + "、".join(f"{s} {v:+.1f} %" for s, v in off.items()) + "）")
        return None


# ── build ───────────────────────────────────────────────────────────────────────────────────────

def table_bytes(image, name):
    x, y, d, n = LAYOUT[name]
    raw = image[d:d + n]
    return {"address": d, "length": n, "axis_x_address": x, "axis_y_address": y,
            "axes_hex": image[x:x + 32].hex() + image[y:y + 32].hex(), "bytes_hex": raw.hex(), "sha256": sha(raw)}


def build(name, made=None, run_jobs=None, quiet=False):
    m = FOLDER_RE.match(name)
    if not m:
        raise SystemExit(f"the folder must be named vanos_estimate_v<N>_<yyyymmdd>, not {name}")
    folder = ACTIVE + "/" + name
    req_path = folder + "/tuner.json"
    req_bytes = open(req_path, "rb").read()
    req = json.loads(req_bytes)
    version = int(m.group(1))
    earlier = [(v, p) for v, p in versions() if v < version]
    later_same = [p for v, p in versions() if v == version and not p.startswith(folder)]
    if later_same:
        raise SystemExit(f"version {version} already exists: {later_same}")
    if not earlier:
        raise SystemExit("no earlier version on this PC; v2 and on link to the one before")
    pv, pp = earlier[-1]

    if "session" in req:
        sdir, image, target = session_car(req, folder, rebuilding=made is not None)
        image_path, session_files = sdir + "/car.bin", [sdir + "/car.bin", sdir + "/vanos-target.json"]
    elif made is not None:
        # Version 2 came before the rule that an estimate is computed from a session's BIN. It is
        # rebuilt as it was made, from the desk's BIN; nothing new is built this way.
        image_path, target, session_files = APP + "/uploaded_mss54.bin", None, []
        image = open(image_path, "rb").read()
    else:
        raise SystemExit('the request must name the TUNER session the estimate is computed from ("session": "984")')
    car = car_maps(image)

    used = set()
    maps = {cam: resolve_map(req["maps"][cam], cam, car, used) for cam in CAMS}
    cmp = None
    if req.get("compare"):
        cmp = {"label": req["compare"]["label"], **{cam: resolve_map(req["compare"][cam], cam, car, used) for cam in CAMS}}
    run_files = [ROOT + "/" + f for f in req["runs"]]
    own = folder + "/runs.jsonl"
    runs = Runs(run_files + ([own] if os.path.exists(own) else []), req["settings"], req["common_args"])
    settings = list(req["settings"])
    missing, refused = [], {}

    grid = Grid(req["blocks"], image, used) if "blocks" in req else None

    def need(s, v, rpm, ro, ci, ce):
        x = runs.get(s, v, rpm, ro, ci, ce)
        if x is None and grid and runs.unconverged(s, v, rpm, ro, ci, ce):
            grid.unsettled.add((s, v, rpm, ro, ci, ce))
        elif x is None:
            k = {"setting": s, "reverse_flow": v, "rpm": rpm, "ro": ro, "intake": ci, "exhaust": ce}
            if k not in missing:
                missing.append(k)
        return x

    pct = lambda a, b: None if a is None or b is None else round((a / b - 1) * 100, 2)
    R = req["results"]
    rows = []
    if grid:
        # Before anything else is calculated for a cell of a block with "accept": is the model good enough there?
        for ro in R["ro"]:
            for rpm in R["rpm"]:
                if grid.accept(rpm, ro) is None:
                    continue
                a0 = (angle(car["intake"], rpm, ro), angle(car["exhaust"], rpm, ro))
                a2 = (angle(maps["intake"], rpm, ro), angle(maps["exhaust"], rpm, ro))
                base = {s: need(s, 1.0, rpm, ro, *a0) for s in settings}
                if None in base.values():
                    if any(u[2:4] == (rpm, ro) for u in grid.unsettled):
                        refused[(rpm, ro)] = "純正の角度の計算が収束しない"
                    continue
                why_not = grid.refuse(rpm, ro, base)
                if why_not is None:
                    gain = {s: pct(need(s, 1.0, rpm, ro, *a2), base[s]) for s in settings}
                    if None in gain.values():
                        why_not = "提案の角度の計算が収束しない" if any(u[2:] == (rpm, ro, *a2) for u in grid.unsettled) else None
                    elif min(gain.values()) < 0 < max(gain.values()):
                        why_not = "提案の角度での空気の増減の向きが、設定によって逆（" + "、".join(f"{s} {g:+.2f} %" for s, g in gain.items()) + "）"
                if why_not:
                    refused[(rpm, ro)] = why_not
    skip = lambda v, rpm, ro: grid is not None and (
        grid.block(rpm, ro) is None or (rpm, ro) in refused or (v not in R["reverse_flow"] and grid.accept(rpm, ro) is not None))
    alone = req.get("cam_alone")
    for v in R["reverse_flow"] + R.get("wide_open_reverse_flow", []):
        for s in settings:
            for ro in (R["ro"] if v in R["reverse_flow"] else [100.0]):
                base, cg, ng, angs = [], [], [], []
                for rpm in R["rpm"]:
                    a0 = (angle(car["intake"], rpm, ro), angle(car["exhaust"], rpm, ro))
                    a2 = (angle(maps["intake"], rpm, ro), angle(maps["exhaust"], rpm, ro))
                    if skip(v, rpm, ro):
                        base.append(None)
                        cg.append(None)
                        ng.append(None)
                        angs.append([round(a2[0], 1), round(a2[1], 1)])
                        continue
                    b = need(s, v, rpm, ro, *a0)
                    base.append(None if b is None else round(b, 2))
                    if cmp:
                        a1 = (angle(cmp["intake"], rpm, ro), angle(cmp["exhaust"], rpm, ro))
                        cg.append(pct(need(s, v, rpm, ro, *a1), b))
                    ng.append(pct(need(s, v, rpm, ro, *a2), b))
                    angs.append([round(a2[0], 1), round(a2[1], 1)])
                rows.append({"setting": s, "reverse_flow": v, "ro": ro, "base_pct": base,
                             "compare_gain_pct": cg if cmp else None, "proposal_gain_pct": ng, "proposal_angles": angs})
                if alone and v == 1.0:
                    rows[-1]["cam_alone_gain_pct"] = {cam: [
                        None if skip(v, rpm, ro) else runs.cam_alone(s, rpm, ro, {c: angle(car[c], rpm, ro) for c in CAMS}, cam, alone)
                        for rpm in R["rpm"]] for cam in CAMS}

    T = req["test"]
    cells = []
    auto_notes = []
    if "auto" in T:
        if grid:
            cells, dropped, apart = auto_cells(T, R, settings, car, maps, need, pct, rows, grid)
        else:
            cells, dropped = auto_cells(T, R, settings, car, maps, need, pct, rows)
        if dropped:
            auto_notes = ["手順 1 の試験に入れなかった所（提案はカムを動かすが、最初の段から決まりを超える。"
                          f"{len(dropped)} か所）：" + "／".join(dropped)]
        if grid:
            said = lambda k: f"{k[0]:,} rpm・開度 {k[1]:g} %：{refused[k]}"
            if refused:
                auto_notes.append(f"数字を入れなかったセル（results は空、試験にも入れない。{len(refused)} か所）：" + "／".join(said(k) for k in sorted(refused, key=lambda k: (k[1], k[0]))))
            if apart:
                auto_notes.append(f"手順 1 の試験に入れなかった所（一つのカムを動かしたときの空気の増減の向きが、設定によって逆。{len(apart)} か所）：" + "／".join(apart))
            still = [f"{rpm:,}（{'・'.join(f'{ro:g}' for ro in ros)}）" for rpm in R["rpm"] for ros in [[ro for ro in R["ro"] if grid.accept(rpm, ro) is not None
                     and (rpm, ro) not in refused and all(abs(angle(maps[c], rpm, ro) - angle(car[c], rpm, ro)) < T["auto"]["min_move_deg"] for c in CAMS)]] if ros]
            if still:
                auto_notes.append("計算は車と合うが、提案が純正の角度のままなので、試験のセルが無い所（回転数（開度））：" + "、".join(still))
    for c in ([] if "auto" in T else T["cells"]):
        rpm, ro, cam = c["rpm"], float(c["ro"]), c["cam"]
        ca = {k: angle(car[k], rpm, ro) for k in CAMS}
        steps = [{"angle_display": ca[cam], "role": "reference", "expected": None}]
        for a in c["angles"]:
            at = dict(ca, **{cam: float(a)})
            by, gaps = [], 0
            for s in settings:
                for v in T["reverse_flow"]:
                    g = pct(need(s, v, rpm, ro, at["intake"], at["exhaust"]), need(s, v, rpm, ro, ca["intake"], ca["exhaust"]))
                    if g is None:
                        gaps += 1
                    else:
                        by.append({"setting": s, "reverse_flow": v, "pct": g})
            st = {"angle_display": float(a), "role": "test", "expected": None}
            other = "exhaust" if cam == "intake" else "intake"
            if gaps:
                st["not_computed_because"] = f"計算が {len(settings) * len(T['reverse_flow'])} 本のうち {gaps} 本足りない（missing_runs）"
            else:
                st["expected"] = {"min_pct": min(b["pct"] for b in by), "max_pct": max(b["pct"] for b in by),
                                  "how": (f"{rpm:,} rpm・開度 {ro:g} %。{JA[cam]}を {ca[cam]:g} から {float(a):g} へ動かし、{JA[other]}は車のマップの {ca[other]:g} のまま。"
                                          f"設定 {'・'.join(settings)}、弁の逆流の係数 {'・'.join(f'{v:g}' for v in T['reverse_flow'])} の {len(by)} 通りの計算の幅"),
                                  "by": by}
            steps.append(st)
        steps.append({"angle_display": ca[cam], "role": "reference", "expected": None})
        cells.append({"rpm": rpm, "ro": ro, "cam": cam, "hold_ro_min": T["hold_ro_min"], "hold": T["hold"], "car_angles": ca, "steps": steps})

    if missing and run_jobs:
        run_missing(req, runs, missing, folder, run_jobs)
        # The automatic test steps ask for the next angle only once the one before it is computed, so
        # a pass can turn up new runs: build again with runs until nothing is missing (run_missing
        # stops the build on any failed run, so this ends).
        return build(name, made, run_jobs if "auto" in req["test"] else None, quiet)

    axes = {}
    for cam in CAMS:
        cx, px = car[cam]["x_axis"], maps[cam]["x_axis"]
        axes[cam] = ([int(x) for x in cx if x not in px], [int(x) for x in px if x not in cx])
        if list(map(float, car[cam]["y_axis"])) != maps[cam]["y_axis"]:
            raise SystemExit(f"the {cam} proposal moves the load axis; not supported")
    moved = [cam for cam in CAMS if axes[cam][0] or axes[cam][1]]
    why = None
    if moved:
        change = (f"この案は{'・'.join('吸気' if c == 'intake' else '排気' for c in moved)}のマップの回転数の軸を変える（"
                  + "、".join(f"{', '.join(map(str, axes[c][0]))} rpm を外し {', '.join(map(str, axes[c][1]))} rpm を入れる" for c in moved) + "）。")
        if version <= 3:
            # As versions 2 and 3 said it, before TUNER wrote axes; kept so they rebuild byte for byte.
            why = change + "TUNER が書けるのは、車のいまの軸の上の値だけ。軸を書き換える機能はまだ無く、軸を書き換えた BIN を DME が正しく補間するかも確かめていない。"
        else:
            # The owner had axes written with their values (2026-12-18, TUNER a41d924). What still keeps
            # this file's own angles off the car is the method: writes come from what the car measured.
            why = ("このファイルの角度は、そのままは書かない。書くのは、手順 1 で車が保った段の角度から CHANGE が組む案だけ。" + change
                   + "CHANGE はその表を新しい軸の上で作り直し、軸と値を一度に書く（運営者、2026-12-18）。軸を作り直すだけで動く目標の角度は、書く前に CHANGE が示す。")
    else:
        why = "この版は書く案（充填のセルごとのシミュレーション）を持たない。書くのは、手順 1 で測った結果から CHANGE が組む。"

    prev_bytes = open(pp, "rb").read()
    ex_path = os.path.abspath(__file__)
    sources = sorted({rel(f) for f in run_files + sorted(used) + session_files} | ({rel(own)} if os.path.exists(own) else set()))
    data = {
        "schema": "vanos-estimate/2",
        "identity": {
            "version": version,
            "made": made or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "previous": {"version": pv, "file": rel(pp), "sha256": sha(prev_bytes)},
            "title": req["title"], "asked": req["asked"],
            "request": {"file": rel(req_path), "sha256": sha(req_bytes)},
            "sources": [{"file": f, "sha256": fsha(ROOT + "/" + f)} for f in sources],
            "exporter": {"file": os.path.relpath(ex_path, REPO).replace("\\", "/"), "sha256": fsha(ex_path)},
            "code": [{"file": f, "sha256": fsha(CODE_REPO + "/" + f)} for f in CODE],
            "kernel": req["kernel"], "settings": req["settings"], "common_args": req["common_args"],
            **({"session": {"id": target["session"]["id"], "seq": target["session"]["seq"], "label": target["session"]["label"],
                            "status": target["session"]["status"], "car_image_sha256": target["car"]["sha256"],
                            "car_image_source": target["car"]["source"], "attach": target["attach"],
                            "to": {"id": target["to"]["id"], "seq": target["to"]["seq"]}, "why": target["why"]}} if target else {}),
        },
        "writable": False,
        "not_writable_because": why,
        "base": {"vanos_source": {"file": rel(image_path), "sha256": sha(image)},
                 "tables": {nm: table_bytes(image, nm) for nm in LAYOUT}},
        "maps": {cam: {"car": plain(car[cam]), "car_on_proposal_axis": on_axis(plain(car[cam]), maps[cam]["x_axis"]), "proposal": maps[cam], "axis_removed": axes[cam][0], "axis_added": axes[cam][1]} for cam in CAMS},
        "compare": cmp,
        "results": {"meaning": ("計算の流入空気。base_pct は車のいまの角度での値（表の空気の %）。proposal_gain_pct はこの案の、そこからの増え方（%）"
                                + (f"。compare_gain_pct は比べる案（{cmp['label']}）の増え方" if cmp else "")
                                + ("。proposal_angles はこの案の吸気／排気の角度（表示値）。null はその計算が無いこと（missing_runs）。" if not grid else
                                   "。proposal_angles はこの案の吸気／排気の角度（表示値）。null は数字を入れていないセルで、計算していない範囲か、"
                                   "limits に理由を書いたセルか、流していない計算（missing_runs）。"))
                                + ("" if not alone else
                                   f"cam_alone_gain_pct は、一つのカムだけを車のマップの角度から両方向に {alone['within_deg']:g}° まで（車のマップが使う角度の範囲の中で）動かしたときの、"
                                   f"空気のいちばん大きい増え方（%、もう一つのカムは車のマップのまま、弁の逆流の係数 1）。どの角度でも減るなら負の数。null は、その範囲を {alone['step_deg']:g}° 以下の刻みで計算していない所か、数字を入れていないセル。"),
                    "rpm": R["rpm"], "rows": rows},
        "test": {"what": T["what"], "move_max_ro": T["move_max_ro"], "cells": cells},
        "missing_runs": missing,
        "limits": req.get("limits", []) + auto_notes,
    }
    import jsonschema
    jsonschema.validate(data, json.load(open(SCHEMA, encoding="utf-8")))
    if not quiet:
        for c in cells:
            print(c["rpm"], c["cam"], " ".join(
                f"{s['angle_display']:g}:" + ("ref" if s["role"] == "reference" else (f"{s['expected']['min_pct']:+.1f}..{s['expected']['max_pct']:+.1f}" if s["expected"] else "n/c"))
                for s in c["steps"]))
        print(len(missing), "runs missing;", len(runs.disagree), "points found in two files with last-digit differences (the earlier file used)")
    return folder, data


def write(folder, data):
    out = folder + "/estimate.json"
    if os.path.exists(out):
        raise SystemExit(f"{out} exists; a version is written once")
    body = (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    open(out, "wb").write(body)
    open(out + ".sha256", "w").write(sha(body) + "  estimate.json\n")
    I = data["identity"]
    lines = [f"# VANOS のシミュレーション 第 {I['version']} 版：{I['title']}", "",
             f"- 頼まれたこと: {I['asked']}",
             f"- 作ったもの: `estimate.json`（sha256 {sha(body)}）。`Source/LightVE/estimate/vanos_estimate.py build` が `tuner.json` から作った。手で書いた数字は無い。",
             f"- 前の版: 第 {I['previous']['version']} 版 `{I['previous']['file']}`（sha256 {I['previous']['sha256'][:16]}）",
             (f"- 元にした BIN: TUNER のセッション #{I['session']['seq']} の車の BIN（sha256 {I['session']['car_image_sha256'][:16]}、`session/car.bin`）。付く先: #{I['session']['to']['seq']}。{I['session']['why']}"
              if "session" in I else "- 元にした BIN: 机の `app_data/uploaded_mss54.bin`（セッションから作る決まりの前の版）"),
             f"- 書けるか: {'はい' if data['writable'] else 'いいえ。' + data['not_writable_because']}",
             f"- 足りない計算: {len(data['missing_runs'])} 本" + ("（`missing_runs`。`build --run-missing` で回せる）" if data["missing_runs"] else ""),
             "- 元のデータ（読んだだけ）:"]
    lines += [f"  - `{s['file']}` sha256 {s['sha256'][:16]}" for s in I["sources"]]
    lines += ["", "## 手順 1 の試験（計算の見込み）", "", "| 回転数 | 開度 | カム | 角度 | 見込み |", "| ---: | ---: | --- | ---: | --- |"]
    for c in data["test"]["cells"]:
        for s in c["steps"]:
            if s["role"] == "test":
                e = s["expected"]
                lines.append(f"| {c['rpm']:,} | {c['ro']:g} | {'吸気' if c['cam'] == 'intake' else '排気'} | {s['angle_display']:g} | "
                             + (f"{e['min_pct']:+.1f}〜{e['max_pct']:+.1f} %" if e else "計算していない") + " |")
    lines += ["", "## 抑え", ""] + [f"- {l}" for l in data["limits"]] + [""]
    open(folder + "/REPORT.md", "w", encoding="utf-8").write("\n".join(lines))
    print("wrote", out, sha(body))


# ── check ───────────────────────────────────────────────────────────────────────────────────────

def strip_made(d):
    d = json.loads(json.dumps(d))
    d["identity"]["made"] = ""
    d["identity"].pop("exporter", None)
    return d


def check():
    import jsonschema
    schema = json.load(open(SCHEMA, encoding="utf-8"))
    bad = 0
    vs = versions()
    by_version = dict(vs)
    for v, p in vs:
        body = open(p, "rb").read()
        d = json.loads(body)
        side = open(p + ".sha256").read().split()[0] if os.path.exists(p + ".sha256") else None
        problems = []
        if side and side != sha(body):
            problems.append("estimate.json does not match its .sha256")
        if d["schema"] == "vanos-estimate/1":
            print(f"v{v}  {rel(p)}  (version 1: checked by verify:vanos in TUNER)" + ("" if not problems else "  " + "; ".join(problems)))
            bad += len(problems)
            continue
        try:
            jsonschema.validate(d, schema)
        except jsonschema.ValidationError as e:
            problems.append(f"schema: {e.message}")
        I = d["identity"]
        prev = I["previous"]
        if prev["version"] != max(x for x in by_version if x < v) or sha(open(ROOT + "/" + prev["file"], "rb").read()) != prev["sha256"]:
            problems.append("the version chain does not link to the version before")
        for c in I["code"]:
            if fsha(CODE_REPO + "/" + c["file"]) != c["sha256"]:
                problems.append(f"code changed: {c['file']}")
        for s in [I["request"], *I["sources"]]:
            f = ROOT + "/" + s["file"]
            if not os.path.exists(f) or fsha(f) != s["sha256"]:
                problems.append(f"source changed: {s['file']}")
        if I["exporter"]["sha256"] != fsha(os.path.abspath(__file__)):
            print(f"   note: v{v} was made by another revision of this script; rebuilding with this one")
        if not problems:
            name = os.path.basename(os.path.dirname(p))
            _, again = build(name, made=I["made"], quiet=True)
            if strip_made(again) != strip_made(d):
                problems.append("rebuilding from the request and sources gives different content")
        print(f"v{v}  {rel(p)}  " + ("ok" if not problems else "DRIFT: " + "; ".join(problems)))
        bad += len(problems)
    if bad:
        raise SystemExit(f"{bad} problem(s)")
    print("all versions check")


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("build", "check", "next", "send"):
        raise SystemExit(__doc__)
    if a[0] == "next":
        vs = versions()
        print((vs[-1][0] if vs else 0) + 1)
    elif a[0] == "check":
        check()
    elif a[0] == "send":
        p = ACTIVE + "/" + a[1] + "/estimate.json"
        d = json.load(open(p, encoding="utf-8"))
        if "session" not in d["identity"]:
            raise SystemExit("this version was not computed from a session; there is no session to send it to")
        print(npm_notebook("estimate", d["identity"]["session"]["id"], p, *(["--dry"] if "--dry" in a else [])))
    else:
        jobs = int(a[a.index("--run-missing") + 1]) if "--run-missing" in a else None
        folder, data = build(a[1], run_jobs=jobs)
        if "--dry" in a:
            print("dry run, nothing written")
        else:
            write(folder, data)


if __name__ == "__main__":
    main()
