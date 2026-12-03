#!/usr/bin/env python3
"""DAC DC check: all 256 codes, extracted tile (r2r moved to ua[3]) against the r2r schematic.

Run inside the tools image from sim/dac/:   python3 dac_dc.py
The tile extraction (mag/pex/tt_um_gf_r2r_dac.pex.spice, from `make pex CELL=tt_um_gf_r2r_dac MODE=rc
DROP=r2r_dac_control_0`) has the controller removed, so the r2r inputs (internal nets r2r_0.b0..b7) are made ports
of a copy and driven with 3.3 V logic. The output is read at ua[3] through the TT pin path (30 ohm, 7.7 pF; DC).
Checks: every step is +1 LSB (monotonic, |DNL| < 0.5 LSB), and the tile matches the schematic to < 0.1 LSB.
"""
import os, re, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
M = os.path.join(os.environ.get('PDK_ROOT', '/foss/pdks'), os.environ.get('PDK', 'gf180mcuD'), 'libs.tech', 'ngspice')
TILE = f'{REPO}/mag/pex/tt_um_gf_r2r_dac.pex.spice'
SCH = f'{REPO}/xschem/simulation/r2r.spice'
BITS = [f'r2r_0.b{i}' for i in range(8)]


def tile_copy(d):
    """Copy of the tile netlist with the r2r inputs as extra ports; returns (path, port list)."""
    text = open(TILE).read()
    m = re.search(r'^\.subckt\s+tt_um_gf_r2r_dac\s+(.*?)\n(?!\+)', text, re.M | re.S)
    ports = m.group(1).replace('\n+', ' ').split()
    new = '.subckt tt_um_gf_r2r_dac ' + ' '.join(ports + BITS) + '\n'
    text = text[:m.start()] + new + text[m.end():]
    p = os.path.join(d, 'tile.spice')
    open(p, 'w').write(text)
    return p, ports + BITS


def net(p):
    if p in BITS:
        return 'b' + p[-1]
    return {'VDPWR': 'vdd', 'VGND': '0', 'ua[3]': 'out'}.get(p, '0' if not p.startswith('ua') else 'nc_' + p.strip('ua[]'))


def run(view, d):
    lines = [f'* dac dc {view}', f'.include {M}/design.ngspice', f'.lib {M}/sm141064.ngspice typical', f'.lib {M}/sm141064.ngspice res_typical']
    if view == 'tile':
        path, ports = tile_copy(d)
        lines += [f'.include {path}', 'Xdut ' + ' '.join(net(p) for p in ports) + ' tt_um_gf_r2r_dac',
                  '.options rshunt=1e12']
    else:
        ports = re.search(r'^\.subckt\s+r2r\s+(.*)$', open(SCH).read(), re.M | re.I).group(1).split()
        lines += [f'.include {SCH}', 'Xdut ' + ' '.join({'VGND': '0'}.get(p, p) for p in ports) + ' r2r']  # by name
    lines += ['Vdd vdd 0 3.3', 'Rpin out pad 30', 'Cpin pad 0 7.7p']
    lines += [f'Vb{i} b{i} 0 0' for i in range(8)]
    ctl = ['.control', 'set num_threads=1', 'echo > out.txt']
    for code in range(256):
        ctl += [f'alter Vb{i} dc = {3.3 * ((code >> i) & 1)}' for i in range(8)]
        ctl += ['op', f'echo "{code} $&v(out)" >> out.txt']
    ctl += ['.endc', '.end']
    open(os.path.join(d, 'tb.cir'), 'w').write('\n'.join(lines + ctl) + '\n')
    subprocess.run(['cp', os.path.join(REPO, 'sim', 'vco', '.spiceinit'), d])
    p = subprocess.run(['ngspice', '-b', 'tb.cir'], cwd=d, capture_output=True, text=True)
    try:
        a = np.loadtxt(os.path.join(d, 'out.txt'))
    except Exception:
        sys.exit(f'{view}: ngspice failed\n{p.stdout[-1500:]}\n{p.stderr[-1500:]}')
    return a[:, 1]


def main():
    os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
    res = {}
    for view in ('sch', 'tile'):
        with tempfile.TemporaryDirectory(dir=os.path.join(HERE, 'build')) as d:
            res[view] = run(view, d)
    ok = True
    for view, v in res.items():
        lsb = (v[255] - v[0]) / 255
        dnl = np.diff(v) / lsb - 1
        inl = (v - v[0]) / lsb - np.arange(256)
        print(f'{view:5} out(0)={v[0]*1e3:7.2f} mV out(255)={v[255]:.4f} V LSB={lsb*1e3:.3f} mV '
              f'DNL {dnl.min():+.3f}..{dnl.max():+.3f} INL {inl.min():+.3f}..{inl.max():+.3f} LSB')
        ok &= bool(np.all(np.abs(dnl) < 0.5))
    lsb = (res['sch'][255] - res['sch'][0]) / 255
    diff = (res['tile'] - res['sch']) / lsb
    print(f'tile - sch: {np.abs(diff).max():.4f} LSB max (code {int(np.abs(diff).argmax())})')
    ok &= bool(np.abs(diff).max() < 0.1)
    np.savetxt(os.path.join(HERE, 'dac_dc.csv'), np.c_[np.arange(256), res['sch'], res['tile']], delimiter=',',
               header='code,v_sch,v_tile', fmt=['%d', '%.6f', '%.6f'], comments='')
    print('PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
