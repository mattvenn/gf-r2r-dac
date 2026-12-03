#!/usr/bin/env python3
"""Generate mag/vco_pwr_sw.mag: the VCO's power switch (enable on `en`, active high).

Circuit (xschem/vco_pwr_sw.sch is the LVS / sim source):
    MH   header  pfet_03v3 W=10u x48 fingers L=0.28u   S=VDD  D=vdd_sw G=enb B=VDD
    MPI  inverter pfet_03v3 W=2u  L=0.28u              S=VDD  D=enb    G=en  B=VDD
    MNI  inverter nfet_03v3 W=1u  L=0.28u              S=VSS  D=enb    G=en  B=VSS
    MNK  keeper   nfet_03v3 W=0.22u L=10u              S=VSS  D=en     G=enb B=VSS
The keeper holds `en` low while the VCO is off (enb high) and turns off once `en` is driven high, so it draws no
static current. Its n+ drain on `en` is also the antenna diode for the long route from the uio pin.

Only metal1 / metal2 are used, so top-level metal3 may cross the cell.

Run from mag/ inside the tools image:   python3 gen/vco_pwr_sw.py
It (1) has magic build the four transistors with the PDK generator (gencell, no guard ring, no gate contacts),
(2) parses their geometry, (3) writes vco_pwr_sw.mag with the wiring, taps, wells and ports.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAG = os.path.dirname(HERE)
U = 200  # magic internal units per um (magscale 1 10 on gf180mcuD: 1 unit = 5 nm)

DEVICES = {  # cell name: (gencell type, params)
    'vsw_mh': ('pfet_03v3', 'w 10 l 0.28 nf 48'),
    'vsw_mpi': ('pfet_03v3', 'w 2 l 0.28 nf 1'),
    'vsw_mni': ('nfet_03v3', 'w 1 l 0.28 nf 1'),
    'vsw_mnk': ('nfet_03v3', 'w 0.22 l 10 nf 1'),
}


def u(x):
    return int(round(x * U))


def gen_devices():
    tcl = ['cellname rename (UNNAMED) vsw_tmp']
    for name, (typ, par) in DEVICES.items():
        tcl += [f'set before [cellname list allcells]',
                f'magic::gencell gf180mcu::{typ} {name}_i {par} guard 0 topc 0 botc 0 full_metal 1',
                'foreach c [cellname list allcells] { if {[lsearch $before $c] < 0} { set new $c } }',
                f'cellname rename $new {name}', f'puts "GEN {name} = $new"']
    tcl += [f'foreach c {{{" ".join(DEVICES)}}} {{ load $c ; save $c }}', 'quit -noprompt']
    path = os.path.join(HERE, 'build_devices.tcl')
    open(path, 'w').write('\n'.join(tcl) + '\n')
    rc = os.path.join(os.environ['PDK_ROOT'], os.environ['PDK'], 'libs.tech', 'magic', os.environ['PDK'] + '.magicrc')
    p = subprocess.run(['magic', '-rcfile', rc, '-noconsole', '-dnull', path], cwd=MAG, capture_output=True, text=True)
    os.remove(path)
    for name in DEVICES:
        if not os.path.exists(os.path.join(MAG, name + '.mag')):
            sys.exit(f'gencell failed for {name}:\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}')


def parse(name):
    """Columns (S/D contacts, x centre, y range), gate poly x ranges, well rect, in um."""
    rects, layer = {}, None
    for line in open(os.path.join(MAG, name + '.mag')):
        if line.startswith('<<'):
            layer = line.split()[1]
        elif line.startswith('rect'):
            x1, y1, x2, y2 = (int(v) / U for v in line.split()[1:])
            rects.setdefault(layer, []).append((x1, y1, x2, y2))
    con = rects.get('pdiffc') or rects.get('ndiffc')
    cols = sorted(((a + c) / 2, b, d) for a, b, c, d in con)
    gates = sorted((a, c) for a, b, c, d in (rects.get('pmos') or rects.get('nmos')))
    polys = rects['polysilicon']
    gate_y = (min(r[1] for r in polys), max(r[3] for r in polys))
    return dict(cols=cols, gates=gates, gate_y=gate_y)


class Mag:
    def __init__(self):
        self.paint, self.uses, self.labels = {}, [], []

    def rect(self, layer, x1, y1, x2, y2):
        self.paint.setdefault(layer, []).append((u(min(x1, x2)), u(min(y1, y2)), u(max(x1, x2)), u(max(y1, y2))))

    def use(self, cell, x, y):
        self.uses.append((cell, u(x), u(y)))

    def port(self, layer, x1, y1, x2, y2, name, num, cls):
        self.labels.append((layer, u(x1), u(y1), u(x2), u(y2), name, num, cls))

    def write(self, path):
        out = ['magic', 'tech gf180mcuD', 'magscale 1 10', 'timestamp 0']
        order = ['nwell', 'pwell', 'polysilicon', 'nsubdiff', 'psubdiff', 'polycontact', 'nsubdiffcont',
                 'psubdiffcont', 'metal1', 'via1', 'metal2']
        for layer in order:
            if layer in self.paint:
                out.append(f'<< {layer} >>')
                out += [f'rect {a} {b} {c} {d}' for a, b, c, d in self.paint[layer]]
        for i, (cell, x, y) in enumerate(self.uses):
            out += [f'use {cell}  {cell}_0', 'timestamp 0', f'transform 1 0 {x} 0 1 {y}', 'box 0 0 1 1']
        out.append('<< labels >>')
        for layer, a, b, c, d, name, num, cls in self.labels:
            out += [f'flabel {layer} s {a} {b} {c} {d} 0 FreeSans 400 0 0 0 {name}', f'port {num} nsew {cls}']
        out.append('<< end >>')
        open(path, 'w').write('\n'.join(out) + '\n')


def via1(m, x, y, w=0.38, h=0.38):
    """via1 pad of w x h centred on x, y: the via1 tile is 0.06 um smaller on each side (V1.3 / V1.4)."""
    m.rect('metal1', x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    m.rect('metal2', x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    m.rect('via1', x - w / 2 + 0.06, y - h / 2 + 0.06, x + w / 2 - 0.06, y + h / 2 - 0.06)


def polycon(m, x, y):
    """0.23 um poly contact with 0.065 um poly (CO.3) and 0.055 um metal1 (CO.6) around it."""
    m.rect('polysilicon', x - 0.18, y - 0.18, x + 0.18, y + 0.18)
    m.rect('metal1', x - 0.17, y - 0.17, x + 0.17, y + 0.17)
    m.rect('polycontact', x - 0.115, y - 0.115, x + 0.115, y + 0.115)


def main():
    if '--no-gen' not in sys.argv:
        gen_devices()
    D = {n: parse(n) for n in DEVICES}
    m = Mag()

    # ---------------- header: centre (xh, yh)
    H = D['vsw_mh']
    xh, yh = 16.0 + 20.0, 8.0
    m.use('vsw_mh', xh, yh)
    cols = [(xh + x, yh + y1, yh + y2) for x, y1, y2 in H['cols']]
    gates = [(xh + a, xh + b) for a, b in H['gates']]
    ctop, cbot = cols[0][2], cols[0][1]
    x0, xn = cols[0][0], cols[-1][0]
    y_vdd = (yh + 6.9, yh + 7.9)        # VDD metal2 strap (top)
    y_sw = (yh - 7.9, yh - 6.9)         # vdd_sw metal2 strap (bottom)
    for k, (x, y1, y2) in enumerate(cols):
        if k % 2 == 0:   # source -> up to VDD
            m.rect('metal1', x - 0.115, y2, x + 0.115, y_vdd[1])
            via1(m, x, sum(y_vdd) / 2, 0.38, 0.8)
        else:            # drain -> down to vdd_sw
            m.rect('metal1', x - 0.115, y_sw[0], x + 0.115, y1)
            via1(m, x, sum(y_sw) / 2, 0.38, 0.8)
    # gate bar across the top ends of all gates, contacted at the left end
    gy = (ctop + 0.165 + 0.065, ctop + 0.165 + 0.065 + 0.36)   # 0.1 above the diffusion edge
    xpc = x0 - 1.5
    m.rect('polysilicon', xpc - 0.18, gy[0], gates[-1][1], gy[1])
    polycon(m, xpc, sum(gy) / 2)
    # n-tap strip between the gate bar and the VDD strap: its contacts merge with the source columns
    ty = gy[1] + 0.45
    m.rect('nsubdiff', x0 - 0.4, ty, xn + 0.4, ty + 0.5)
    m.rect('nsubdiffcont', x0 - 0.2, ty + 0.135, xn + 0.2, ty + 0.365)
    m.rect('metal1', x0 - 0.255, ty + 0.08, xn + 0.255, ty + 0.42)
    nw_top = ty + 0.5 + 0.45
    m.rect('nwell', x0 - 2.6, cbot - 0.065 - 0.6, xn + 0.9, nw_top)
    m.rect('metal2', x0 - 13.0, y_vdd[0], xn + 0.5, y_vdd[1])     # VDD strap, extended left over the inverter
    m.rect('metal2', x0 - 0.5, y_sw[0], xn + 0.5, y_sw[1])        # vdd_sw strap
    enb_pad = (xpc, sum(gy) / 2)

    # ---------------- inverter: PMOS above NMOS, gates joined in poly
    P, N = D['vsw_mpi'], D['vsw_mni']
    xp = x0 - 6.0
    yp = yh + 2.0
    m.use('vsw_mpi', xp, yp)
    (ps_x, ps_y1, ps_y2), (pd_x, pd_y1, pd_y2) = [(xp + x, yp + a, yp + b) for x, a, b in P['cols']]
    m.rect('metal1', ps_x - 0.115, ps_y2, ps_x + 0.115, y_vdd[1])                   # S up to VDD
    via1(m, ps_x, sum(y_vdd) / 2, 0.38, 0.8)
    yn = yp - 6.0
    m.use('vsw_mni', xp, yn)
    (ns_x, ns_y1, ns_y2), (nd_x, nd_y1, nd_y2) = [(xp + x, yn + a, yn + b) for x, a, b in N['cols']]
    m.rect('metal1', pd_x - 0.115, nd_y2, pd_x + 0.115, pd_y1)                      # enb: P drain to N drain
    m.rect('polysilicon', xp - 0.14, yn + N['gate_y'][1] - 0.01, xp + 0.14, yp + P['gate_y'][0] + 0.01)
    ymid = (yn + N['gate_y'][1] + yp + P['gate_y'][0]) / 2
    m.rect('polysilicon', xp - 1.6, ymid - 0.18, xp + 0.14, ymid + 0.18)          # en: poly to the left
    polycon(m, xp - 1.6, ymid)
    en_pad = (xp - 1.6, ymid)
    # inverter PMOS well (separate from the header's) with an n-tap on the source column
    m.rect('nwell', ps_x - 2.0, yp + P['gate_y'][0] - 0.2, pd_x + 1.0, nw_top)
    m.rect('nsubdiff', ps_x - 0.4, ty, ps_x + 0.4, ty + 0.5)
    m.rect('nsubdiffcont', ps_x - 0.2, ty + 0.135, ps_x + 0.2, ty + 0.365)
    m.rect('metal1', ps_x - 0.255, ty + 0.08, ps_x + 0.255, ty + 0.42)
    # enb: metal2 run at ye joining the inverter drain, the header gate contact and the keeper gate
    ye = yp + P['gate_y'][1] + 0.6
    m.rect('metal1', pd_x - 0.19, pd_y2, pd_x + 0.19, ye + 0.38)
    via1(m, pd_x, ye + 0.19)
    m.rect('metal1', enb_pad[0] - 0.18, ye, enb_pad[0] + 0.18, enb_pad[1])
    via1(m, enb_pad[0], ye + 0.19)

    # ---------------- keeper: long NMOS left of the inverter NMOS, same row
    K = D['vsw_mnk']
    xk = xp - 9.0
    m.use('vsw_mnk', xk, yn)
    (ks_x, ks_y1, ks_y2), (kd_x, kd_y1, kd_y2) = [(xk + x, yn + a, yn + b) for x, a, b in K['cols']]
    # VSS: both NMOS sources down to a VSS metal2 strap, p-tap strip below them
    y_vss = (yn - 4.4, yn - 3.4)
    for x, y1 in ((ns_x, ns_y1), (ks_x, ks_y1)):
        m.rect('metal1', x - 0.115, y_vss[0], x + 0.115, y1)
        via1(m, x, sum(y_vss) / 2, 0.38, 0.8)
    m.rect('metal2', ks_x - 1.0, y_vss[0], ns_x + 1.0, y_vss[1])
    pty = y_vss[1] + 0.5
    m.rect('psubdiff', ks_x - 0.5, pty, ns_x + 0.5, pty + 0.5)
    m.rect('psubdiffcont', ks_x - 0.3, pty + 0.135, ns_x + 0.3, pty + 0.365)
    m.rect('metal1', ks_x - 0.355, pty + 0.08, ns_x + 0.355, pty + 0.42)
    # keeper gate (enb): poly up from the gate to a contact, metal1 over to the enb wire
    kg = K['gates'][0]
    kgx = xk + (kg[0] + kg[1]) / 2
    m.rect('polysilicon', kgx - 0.18, yn + K['gate_y'][1] - 0.01, kgx + 0.18, yn + K['gate_y'][1] + 0.8)
    polycon(m, kgx, yn + K['gate_y'][1] + 0.6)
    # keeper drain (en) up to the en net; en contact pad of the inverter
    m.rect('metal1', kd_x - 0.115, kd_y2, kd_x + 0.115, ymid + 0.18)
    m.rect('metal1', kd_x - 0.115, ymid - 0.18, en_pad[0] + 0.18, ymid + 0.18)
    # keeper gate to the enb metal2 run
    m.rect('metal1', kgx - 0.18, yn + K['gate_y'][1] + 0.42, kgx + 0.19, ye + 0.38)
    via1(m, kgx, ye + 0.19)
    m.rect('metal2', kgx - 0.19, ye, enb_pad[0] + 0.19, ye + 0.38)
    # LVPWELL under the NMOS row and its tap
    m.rect('pwell', ks_x - 1.2, y_vss[1] + 0.2, nd_x + 0.8, yn + K['gate_y'][1] + 1.4)

    # ---------------- ports
    m.port('metal2', x0 - 13.0, y_vdd[0], xn + 0.5, y_vdd[1], 'VDD', 1, 'power bidirectional')
    m.port('metal2', x0 - 0.5, y_sw[0], xn + 0.5, y_sw[1], 'vdd_sw', 2, 'power bidirectional')
    m.port('metal2', ks_x - 1.0, y_vss[0], ns_x + 1.0, y_vss[1], 'VSS', 3, 'ground bidirectional')
    # en: via1 on the keeper drain wire, metal2 pad
    via1(m, kd_x, ymid - 1.0, 0.38, 0.38)
    m.rect('metal1', kd_x - 0.19, ymid - 1.2, kd_x + 0.19, ymid)
    m.port('metal2', kd_x - 0.19, ymid - 1.19, kd_x + 0.19, ymid - 0.81, 'en', 4, 'signal input')
    m.write(os.path.join(MAG, 'vco_pwr_sw.mag'))
    print('wrote vco_pwr_sw.mag')


if __name__ == '__main__':
    main()
