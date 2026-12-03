#!/usr/bin/env python3
"""VCO bench: frequency, I/Q phase, supply current and swing vs ctrl, for several views and corners.

Run inside the IIC-OSIC-TOOLS image (tools/osic), from sim/vco/:
    python3 vco_bench.py --view sch --corner typical --ctrl 1.5:3.3:0.1
    python3 vco_bench.py --view sch_sw --en 0 --ctrl 2.5

Views (each wired by port name, so the extracted netlists' own port order doesn't matter):
    sch       xschem netlist of Sylvain's vco, VDD straight from the supply
    pex_vco   magic extraction of the vco cell alone (baseline: the view that matched ttgf0p3 silicon)
    sch_sw    xschem vco + vco_pwr_sw (header switch), enable on `en`
    tile      extraction of the whole tile tt_um_gf_r2r_dac (VCO + switch + DAC), enable on uio_in[2]

Loads (gf180.md, TT GF pin path): each ua output drives ~30 ohm then 7.7 pF; each uo output ~0.2 pF (the TT mux input
and routing). Results append to results/<view>.csv.
"""
import argparse, csv, math, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
PDK = os.path.join(os.environ.get('PDK_ROOT', '/foss/pdks'), os.environ.get('PDK', 'gf180mcuD'))
MODELS = os.path.join(PDK, 'libs.tech', 'ngspice')

NETLIST = {
    'sch': [f'{REPO}/xschem/simulation/vco.spice'],
    'sch_sw': [f'{REPO}/xschem/simulation/vco.spice', f'{REPO}/xschem/simulation/vco_pwr_sw.spice'],
    'pex_vco': [f'{REPO}/mag/pex/vco.pex.spice'],
    'tile': [f'{REPO}/mag/pex/tt_um_gf_r2r_dac.pex.spice'],
}
R_UA, C_UA, C_UO = 30, 7.7e-12, 0.2e-12


def subckt_ports(path, name):
    """Port list of .subckt <name> in a spice file, following + continuation lines."""
    text = open(path).read()
    m = re.search(r'^\.subckt\s+' + re.escape(name) + r'\s+(.*?)\n(?!\+)', text, re.M | re.S | re.I)
    if not m:
        sys.exit(f'no .subckt {name} in {path}')
    return m.group(1).replace('\n+', ' ').split()


def vco_net(p):
    """Map a vco port (including magic's split-rail VDD_uqN / GND_uqN names) to a bench net."""
    base = re.sub(r'_uq\d+$', '', p)
    return {'VDD': 'vdd', 'GND': '0', 'ctrl': 'ctrl', 'out_0': 'o0', 'out_90': 'o90',
            'out_180': 'o180', 'out_270': 'o270'}.get(base) or sys.exit(f'unknown vco port {p}')


def tile_net(p):
    m = re.fullmatch(r'(\w+)\[(\d+)\]', p)
    if p == 'VDPWR':
        return 'vdd'
    if p == 'VGND':
        return '0'
    if m:
        bus, i = m.group(1), int(m.group(2))
        if bus == 'ua':
            return {0: 'o180', 1: 'o90', 2: 'ctrl'}.get(i, f'ua{i}')   # ua[3] = DAC out, left on its pin load
        if bus == 'uo_out':
            return {0: 'o0', 1: 'o270'}.get(i, f'uo{i}')
        if bus == 'uio_in' and i == 2:
            return 'en'
        return '0'                                                    # other inputs low, uio_out/oe are ties
    return '0' if p in ('clk', 'rst_n', 'ena') else f'nc_{p}'


def deck(view, corner, ctrl, en, tstop, tstep):
    lines = [f'* vco bench view={view} corner={corner} ctrl={ctrl} en={en}',
             f'.include {MODELS}/design.ngspice', f'.lib {MODELS}/sm141064.ngspice {corner}',
             f'.lib {MODELS}/sm141064.ngspice res_{ {"typical": "typical", "ss": "ss", "ff": "ff"}.get(corner, "typical")}']
    for f in NETLIST[view]:
        lines.append(f'.include {f}')
    if view in ('sch', 'pex_vco', 'sch_sw'):
        ports = subckt_ports(NETLIST[view][0], 'vco')
        if view == 'sch_sw':
            sw = subckt_ports(NETLIST[view][1], 'vco_pwr_sw')
            swmap = {'VDD': 'vdd', 'VSS': '0', 'en': 'en', 'vdd_sw': 'vdd_sw'}
            lines.append('Xsw ' + ' '.join(swmap[p] for p in sw) + ' vco_pwr_sw')
            lines.append('Xdut ' + ' '.join('vdd_sw' if vco_net(p) == 'vdd' else vco_net(p) for p in ports) + ' vco')
        else:
            lines.append('Xdut ' + ' '.join(vco_net(p) for p in ports) + ' vco')
        # the ua pin path for the two analog outputs: switch + routing R, then the pad-side C
        lines += [f'Rp180 o180 p180 {R_UA}', f'Rp90 o90 p90 {R_UA}']
    else:
        ports = subckt_ports(NETLIST[view][0], 'tt_um_gf_r2r_dac')
        lines.append('Xdut ' + ' '.join(tile_net(p) for p in ports) + ' tt_um_gf_r2r_dac')
        lines += [f'Rp180 o180 pad180 {R_UA}', f'Rp90 o90 pad90 {R_UA}', f'Cua3 ua3 0 {C_UA}']
    pad180, pad90 = ('pad180', 'pad90') if view == 'tile' else ('p180', 'p90')
    lines += [f'C180 {pad180} 0 {C_UA}', f'C90 {pad90} 0 {C_UA}', f'C0 o0 0 {C_UO}', f'C270 o270 0 {C_UO}',
              'Vdd vdd 0 3.3',
              f'Vctrl ctrl 0 PWL(0 0 2n {ctrl})',
              (f'Ven en 0 PWL(0 0 {tstop/4:g} 0 {tstop/4 + 1e-9:g} 3.3)' if en == 2 else f'Ven en 0 {3.3 if en else 0}'),
              '.options method=gear reltol=1e-4' + (' rshunt=1e12' if view == 'tile' else ''),
              '.save v(o0) v(o90) v(o180) v(o270) i(Vdd)' + (' v(vdd_sw)' if view == 'sch_sw' else ''),
              f'.tran {tstep} {tstop}',
              '.control', 'set num_threads=1', 'run',
              'wrdata {out} v(o0) v(o90) v(o180) v(o270) i(Vdd)' + (' v(vdd_sw)' if view == 'sch_sw' else ''),
              '.endc', '.end']
    return '\n'.join(lines) + '\n'


def analyse(t, cols, tstop):
    """Frequency from rising mid-swing crossings of out_0 over the second half; phases vs out_0 in degrees."""
    keep = t > tstop / 2
    res = {'iavg_mA': -np.mean(cols['i'][keep]) * 1e3}
    sw = {k: (np.min(cols[k][keep]), np.max(cols[k][keep])) for k in ('o0', 'o90', 'o180', 'o270')}
    for k, (lo, hi) in sw.items():
        res[f'swing_{k}'] = hi - lo
    if 'vsw' in cols:
        res['vdd_sw_min'] = np.min(cols['vsw'][keep])
        res['vdd_sw_avg'] = np.mean(cols['vsw'][keep])

    def rises(k):
        lo, hi = sw[k]
        if hi - lo < 0.3:
            return np.array([])
        y, mid = cols[k], (lo + hi) / 2
        idx = np.where((y[:-1] < mid) & (y[1:] >= mid) & keep[1:])[0]
        return t[idx] + (mid - y[idx]) / (y[idx + 1] - y[idx]) * (t[idx + 1] - t[idx])

    r0 = rises('o0')
    if len(r0) < 4:
        res.update(freq_MHz=0.0)
        return res
    period = np.median(np.diff(r0))
    res['freq_MHz'] = 1e-6 / period
    for k in ('o90', 'o180', 'o270'):
        rk = rises(k)
        if len(rk) < 2:
            res[f'ph_{k}'] = float('nan')
            continue
        d = np.array([((x - r0[r0 <= x][-1]) / period) % 1 for x in rk if np.any(r0 <= x)])
        res[f'ph_{k}'] = float(np.degrees(np.angle(np.mean(np.exp(2j * np.pi * d)))) % 360)
    return res


def run_one(view, corner, ctrl, en, tstop, tstep):
    with tempfile.TemporaryDirectory(dir=os.path.join(HERE, 'build')) as d:
        out = os.path.join(d, 'out.txt')
        with open(os.path.join(d, 'tb.cir'), 'w') as f:
            f.write(deck(view, corner, ctrl, en, tstop, tstep).replace('{out}', out))
        subprocess.run(['cp', os.path.join(HERE, '.spiceinit'), d])
        p = subprocess.run(['ngspice', '-b', 'tb.cir'], cwd=d, capture_output=True, text=True)
        if not os.path.exists(out):
            return dict(view=view, corner=corner, ctrl=ctrl, en=en, error=(p.stdout + p.stderr)[-800:])
        a = np.loadtxt(out)
        t = a[:, 0]
        cols = {'o0': a[:, 1], 'o90': a[:, 3], 'o180': a[:, 5], 'o270': a[:, 7], 'i': a[:, 9]}
        if a.shape[1] > 11:
            cols['vsw'] = a[:, 11]
        r = analyse(t, cols, tstop)
        r.update(view=view, corner=corner, ctrl=ctrl, en=en, transient_op='Transient op started' in p.stdout)
        return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--view', required=True, choices=NETLIST)
    ap.add_argument('--corner', default='typical', help='comma list: typical,ss,ff,sf,fs')
    ap.add_argument('--ctrl', default='2.0,2.5,3.3', help='comma list or start:stop:step')
    ap.add_argument('--en', type=int, default=1, help='0 off, 1 on, 2 step 0->1 at tstop/4 (start-up)')
    ap.add_argument('--tstop', type=float, default=400e-9)
    ap.add_argument('--tstep', type=float, default=10e-12)
    ap.add_argument('-j', type=int, default=os.cpu_count())
    a = ap.parse_args()
    if ':' in a.ctrl:
        s, e, st = map(float, a.ctrl.split(':'))
        ctrls = [round(x, 3) for x in np.arange(s, e + st / 2, st)]
    else:
        ctrls = [float(x) for x in a.ctrl.split(',')]
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    os.makedirs(os.path.join(HERE, 'results'), exist_ok=True)
    jobs = [(a.view, c, v, a.en, a.tstop, a.tstep) for c in a.corner.split(',') for v in ctrls]
    with ThreadPoolExecutor(a.j) as ex:
        rows = list(ex.map(lambda j: run_one(*j), jobs))
    keys = ['view', 'corner', 'ctrl', 'en', 'freq_MHz', 'ph_o90', 'ph_o180', 'ph_o270', 'iavg_mA',
            'swing_o0', 'swing_o90', 'swing_o180', 'swing_o270', 'vdd_sw_min', 'vdd_sw_avg', 'transient_op', 'error']
    path = os.path.join(HERE, 'results', f'{a.view}.csv')
    new = not os.path.exists(path)
    with open(path, 'a', newline='') as f:
        w = csv.DictWriter(f, keys, extrasaction='ignore')
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({k: (f'{v:.4g}' if isinstance(v, float) else v) for k, v in r.items()})
    for r in rows:
        if 'error' in r:
            print('ERROR', r['view'], r['corner'], r['ctrl'], r['error'])
        else:
            print(f"{r['view']:8} {r['corner']:8} ctrl={r['ctrl']:.2f} en={r['en']} f={r['freq_MHz']:7.1f} MHz "
                  f"ph90={r.get('ph_o90', float('nan')):6.1f} ph180={r.get('ph_o180', float('nan')):6.1f} "
                  f"ph270={r.get('ph_o270', float('nan')):6.1f} I={r['iavg_mA']:.3f} mA "
                  f"sw0={r['swing_o0']:.2f} sw90={r['swing_o90']:.2f}"
                  + (f" vsw_min={r['vdd_sw_min']:.3f}" if 'vdd_sw_min' in r else '')
                  + (' TRANSIENT-OP' if r['transient_op'] else ''))


if __name__ == '__main__':
    main()
