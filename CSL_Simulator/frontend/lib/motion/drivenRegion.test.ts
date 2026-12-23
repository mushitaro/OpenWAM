/**
 * Motion step 0 — where the drive went and how the driver drives (drivenRegion.ts).
 *
 * Two parts:
 *  1. Synthetic logs whose answer is known by construction: the cell of a sample, a pass and a
 *     stay, a gap that must break a stay and a pull, a gear change, a hold.
 *  2. The owner's four drives of 2026-07-17/18 (backend/app/data/telemetry). What is checked there
 *     is what the drives themselves show, not a number this file made up: every sample lands in
 *     some cell, the gears the speed clusters say (1st to 4th), and pulls that are rpm rising.
 *
 * Run: npx tsx lib/motion/drivenRegion.test.ts     Exit 0 = all pass.
 */
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { drivenRegion, gearOf, mergeRegions, nearestIndex, REGION_DEFAULTS, slope, type MapAxes, type RegionSample } from './drivenRegion';

let failures = 0;
function check(name: string, cond: boolean, detail = '') {
    if (cond) console.log(`  ok   ${name}`);
    else { failures++; console.log(`  FAIL ${name}${detail ? ': ' + detail : ''}`); }
}
const near = (a: number, b: number, tol: number) => Math.abs(a - b) <= tol;

/** kf_rf_soll's axes in the owner's BIN (backend/app/data/csl_ecu_maps.json). */
const AXES: MapAxes = {
    rpm: [600, 870, 1100, 1300, 1400, 1600, 1800, 2100, 2200, 2400, 2700, 2900, 3100, 3900, 4600, 5300, 6300, 6900, 7300, 7900],
    ro: [0.1, 0.15, 0.2, 0.39, 0.61, 0.81, 1.0, 1.1, 1.2, 1.39, 1.61, 2.39, 3.2, 5.0, 7.5, 10.01, 14.99, 20.0, 25.0, 30.0, 45.0, 64.99, 85.01, 100.0],
};
const col = (rpm: number) => AXES.rpm.indexOf(rpm);
const row = (ro: number) => AXES.ro.indexOf(ro);
const sample = (t: number, rpm: number, ro: number, speed: number, usable = true): RegionSample => ({ t, rpm, ro, speed, usable });
/** km/h that puts `rpm` exactly in `gear` with the default gearing. */
const speedIn = (gear: number, rpm: number) =>
    (rpm / 1000) * REGION_DEFAULTS.gearing.kmhPerKrpmAtRatio1 / REGION_DEFAULTS.gearing.ratios[gear - 1];

console.log('\nnearestIndex and gearOf');
{
    check('exact breakpoint', nearestIndex(AXES.rpm, 3100) === col(3100));
    check('between 3100 and 3900 goes to the nearer', nearestIndex(AXES.rpm, 3400) === col(3100) && nearestIndex(AXES.rpm, 3600) === col(3900));
    check('a tie goes to the lower', nearestIndex([10, 20], 15) === 0);
    check('below and above the axis pin to its ends', nearestIndex(AXES.ro, 0) === 0 && nearestIndex(AXES.ro, 120) === AXES.ro.length - 1);
    check('NaN has no cell', nearestIndex(AXES.rpm, NaN) === -1);
    for (let g = 1; g <= 6; g++) check(`gear ${g} is found from its own speed`, gearOf(3000, speedIn(g, 3000), REGION_DEFAULTS) === g);
    check('standing is no gear', gearOf(900, 0, REGION_DEFAULTS) === null);
    check('a clutch slip between gears is no gear', gearOf(3000, (speedIn(2, 3000) + speedIn(3, 3000)) / 2, REGION_DEFAULTS) === null);
    check('slope of a line', near(slope([0, 1, 2], [100, 500, 900]), 400, 1e-9));
}

console.log('\ncells: samples, passes, stays');
{
    const v = speedIn(4, 2900);
    const s = [
        sample(0.0, 2900, 30, v), sample(0.5, 2900, 30, v), sample(1.0, 2900, 30, v, false), // 1 s stay
        sample(1.5, 3900, 30, v),                                                                // elsewhere
        sample(2.0, 2900, 30, v), sample(2.5, 2900, 30, v),                                     // pass 2, 0.5 s
        sample(10.0, 2900, 30, v), sample(10.5, 2900, 30, v),                                   // after a gap: pass 3
    ];
    const r = drivenRegion(s, AXES);
    const c = r.cells.find(x => x.row === row(30) && x.col === col(2900))!;
    check('every sample in the cell is counted', c.samples === 7, `${c.samples}`);
    check('usable is counted apart', c.usable === 6, `${c.usable}`);
    check('three passes: leaving the cell and a gap both start a new one', c.passes === 3, `${c.passes}`);
    check('the longest stay is the first, 1.0 s', near(c.longestStayS, 1.0, 1e-9), `${c.longestStayS}`);
    check('time in the cell excludes the gap', near(c.totalS, 0.5 + 0.5 + 0.5 + 0.5 + 0.5, 1e-9), `${c.totalS}`);
    check('total samples', r.samples === 8 && r.usable === 7);
}

console.log('\npulls, gears and holds');
{
    const s: RegionSample[] = [];
    let t = 0;
    for (let rpm = 2400; rpm <= 4200; rpm += 175) { s.push(sample(t, rpm, 100, speedIn(4, rpm))); t += 0.426; }  // 4th, ~410 rpm/s
    s.push(sample(t, 3000, 20, speedIn(5, 3000))); t += 0.426;                                              // shift to 5th
    for (let k = 0; k < 12; k++) { s.push(sample(t, 3000, 20 + (k % 2), speedIn(5, 3000))); t += 0.426; }   // hold 20 %
    const r = drivenRegion(s, AXES);
    const p4 = r.pulls.filter(p => p.gear === 4);
    const tipIn = drivenRegion([2000, 2100, 2300, 2700, 3100, 3500].map((rpm, k) => sample(k * 0.5, rpm, k < 2 ? 30 : 100, speedIn(3, rpm))), AXES).pulls[0];
    check('a tip-in pull reports its full-load part apart', tipIn?.fullLoad?.startRpm === 2300 && near(tipIn.fullLoad.rpmPerS, 800, 1e-6), JSON.stringify(tipIn));
    check('one pull in 4th', p4.length === 1, JSON.stringify(r.pulls));
    check('its rate is the constructed 175 rpm per 0.426 s', p4.length === 1 && near(p4[0].rpmPerS, 175 / 0.426, 0.5), `${p4[0]?.rpmPerS}`);
    check('it is full load from end to end', p4[0]?.fullLoad?.startRpm === 2400 && p4[0]?.fullLoad?.endRpm === 4150);
    check('it spans 2400 to 4150', p4[0]?.startRpm === 2400 && p4[0]?.endRpm === 4150);
    check('no pull in 5th (rpm flat)', r.pulls.every(p => p.gear !== 5));
    check('4th and 5th were used', r.gears.map(g => g.gear).join() === '4,5');
    const hold = r.holds.find(x => x.gear === 5);
    check('the 20 % stretch in 5th is a hold of ~5 s', !!hold && near(hold.seconds, 12 * 0.426, 1e-6) && near(hold.meanRo, 20.46, 0.1), JSON.stringify(r.holds));
}

console.log('\nmerge');
{
    const a = drivenRegion([sample(0, 2900, 30, 60), sample(0.4, 2900, 30, 60)], AXES);
    const b = drivenRegion([sample(0, 2900, 30, 60)], AXES);
    const m = mergeRegions([a, b])!;
    check('passes add across drives', m.cells[0].passes === 2 && m.cells[0].samples === 3);
    let threw = false;
    try { mergeRegions([a, drivenRegion([sample(0, 2900, 30, 60)], { rpm: [1000, 2900], ro: [30] })]); } catch { threw = true; }
    check('drives on different axes are refused', threw);
    check('nothing to merge is null', mergeRegions([]) === null);
}

console.log('\nthe owner\'s four drives (2026-07-17/18)');
{
    const dir = join(__dirname, '..', '..', '..', 'backend', 'app', 'data', 'telemetry');
    const files = readdirSync(dir).filter(f => /^2026\d{4}_\d{6}\.json$/.test(f)).sort();
    check('four real drives are in the repository', files.length === 4, files.join());
    const regions = files.map(f => {
        const log = JSON.parse(readFileSync(join(dir, f), 'utf8')) as { samples: { t: number; rpm: number; ro: number; speed: number }[] };
        // `usable: true` for all: TUNER's verdict is not carried yet (drivenRegion.ts header).
        const r = drivenRegion(log.samples.map(x => ({ t: x.t, rpm: x.rpm, ro: x.ro, speed: x.speed, usable: true })), AXES);
        check(`${f}: every sample lands in a cell`, r.cells.reduce((a, c) => a + c.samples, 0) === log.samples.length);
        return r;
    });
    const all = mergeRegions(regions)!;
    const used = all.gears.map(g => g.gear);
    check('gears 1 to 4 are found (the speed clusters 7.9 / 13.2 / 20.0 / 27.3 km/h per 1,000 rpm)', [1, 2, 3, 4].every(g => used.includes(g)), used.join());
    check('every pull rises', all.pulls.every(p => p.endRpm - p.startRpm >= REGION_DEFAULTS.minPullRpm && p.rpmPerS > 0));
    check('top speed is the logs\' own (115 km/h)', all.topSpeedKmh === 115, `${all.topSpeedKmh}`);

    // What the drives say, for the reader (not asserted: these are the measurement).
    console.log(`\n  ${all.samples} samples, ${all.seconds.toFixed(0)} s, ${all.cells.length} cells of ${AXES.rpm.length * AXES.ro.length}`);
    for (const g of all.gears) {
        const ps = all.pulls.filter(p => p.gear === g.gear);
        const wot = ps.flatMap(p => p.fullLoad ? [p.fullLoad] : []);
        const med = (xs: number[]) => xs.length ? xs.slice().sort((a, b) => a - b)[Math.floor(xs.length / 2)] : NaN;
        console.log(`  gear ${g.gear}: ${g.rpmMin}-${g.rpmMax} rpm, ${g.seconds.toFixed(0)} s, pulls ${ps.length} (median ${med(ps.map(p => p.rpmPerS)).toFixed(0)} rpm/s), full load ${wot.length}${wot.length ? ` (${wot.map(p => `${p.startRpm}-${p.endRpm} ${p.rpmPerS.toFixed(0)}`).join(', ')} rpm/s)` : ''}`);
    }
    const longHolds = all.holds.slice().sort((a, b) => b.seconds - a.seconds).slice(0, 5);
    console.log(`  longest holds: ${longHolds.map(h => `${h.meanRo.toFixed(1)} % ${h.seconds.toFixed(1)} s`).join(', ')}`);
}

console.log(failures === 0 ? '\nALL PASS' : `\n${failures} FAILED`);
process.exit(failures === 0 ? 0 : 1);
