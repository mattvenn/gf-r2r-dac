#!/usr/bin/env python3
"""One-off migration of mag/tt_um_gf_r2r_dac.mag: add Sylvain Munaut's quadrature VCO (tt_tnt_gf_vco, ttgf0p3)
with its power switch, and move the R2R DAC output from ua[0] to ua[3].

    python3 gen/top_add_vco.py <path to tt_um_tnt_gf_vco.mag from smunaut/tt_tnt_gf_vco>

Coordinates are magic internal units (5 nm). What it does:
  * r2r: shifted left by DX (bit-bus ends, VGND hookup and output move with it); output now m3 down + m4 into ua[3].
  * old ua[0] route deleted; saved DRC markers (error_p / error_s) dropped (magic regenerates them).
  * cnt_zero moved from uo_out[0] (x 40010) to uo_out[2] (x 37098); VGND ties removed from uo_out[1], uo_out[2].
  * vco placed exactly where it was on ttgf0p3, with the original wiring to ua[0..2] and the rail via3s;
    out_0 -> uo_out[0] as the original; out_270 -> uo_out[1] rerouted up the right side (x 64700).
  * vco_pwr_sw above the vco: vdd_sw drives the vco's VDD rails through two m4 stripes; VDPWR comes in on an m4 strap
    from the left VDPWR stripe; VGND on an m3 strap from the left VGND stripe; en from uio_in[2] (m2 then m3).
"""
import re
import sys

TOP = 'tt_um_gf_r2r_dac.mag'
DX = -7540                       # r2r shift: its output column (46600..47000) lands over ua[3] (38956..39556)
VCO_T = (55998, 3638)            # vco transform, as on ttgf0p3
SW_ORG = (53896, 6000)           # vco_pwr_sw origin (header centred over the vco)
U = 200                          # units per um


def parse(path):
    """-> header lines, {layer: [rects]}, uses (raw text blocks), labels (raw), properties (raw)."""
    lines = open(path).read().split('\n')
    head, rects, uses, labels, props = [], {}, [], [], []
    sec, i = 'head', 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith('<< labels >>'):
            sec = 'labels'
        elif ln.startswith('<< properties >>'):
            sec = 'props'
        elif ln.startswith('<< end >>'):
            break
        elif ln.startswith('<< '):
            sec = ('paint', ln.split()[1])
        elif ln.startswith('use '):
            blk = [ln]
            while i + 1 < len(lines) and lines[i + 1].split()[0] in ('timestamp', 'transform', 'box', 'array'):
                i += 1
                blk.append(lines[i])
            uses.append(blk)
            i += 1
            continue
        elif sec == 'head':
            head.append(ln)
        elif sec == 'labels':
            labels.append(ln)
        elif sec == 'props':
            props.append(ln)
        elif isinstance(sec, tuple) and ln.startswith('rect'):
            rects.setdefault(sec[1], []).append(list(map(int, ln.split()[1:5])))
        i += 1
    return head, rects, uses, labels, props


def write(path, head, rects, uses, labels, props):
    order = ['nwell', 'pwell', 'metal1', 'via1', 'metal2', 'via2', 'metal3', 'via3', 'metal4']
    out = list(head)
    for layer in order + sorted(set(rects) - set(order)):
        if rects.get(layer):
            out.append(f'<< {layer} >>')
            out += [f'rect {a} {b} {c} {d}' for a, b, c, d in rects[layer]]
    for blk in uses:
        out += blk
    out.append('<< labels >>')
    out += labels
    out.append('<< properties >>')
    out += props
    out.append('<< end >>')
    open(path, 'w').write('\n'.join(out) + '\n')


def inside(r, x1, y1, x2, y2):
    return r[0] >= x1 and r[1] >= y1 and r[2] <= x2 and r[3] <= y2


def main():
    head, R, uses, labels, props = parse(TOP)
    R.pop('error_p', None)
    R.pop('error_s', None)
    add = lambda layer, *r: R.setdefault(layer, []).append(list(r))

    # ---------------------------------------------------------------- r2r shift
    for blk in uses:
        if blk[0].split()[1] == 'r2r':
            t = [ln for ln in blk if ln.startswith('transform')][0]
            a, b, c, d, e, f = map(int, t.split()[1:])
            blk[blk.index(t)] = f'transform {a} {b} {c + DX} {d} {e} {f}'
    for layer, rs in R.items():
        keep = []
        for r in rs:
            x1, y1, x2, y2 = r
            # old ua[0] route: m4 from the r2r output to the ua[0] pad
            if layer == 'metal4' and (inside(r, 46600, 200, 65764, 6050) and y2 > 200):
                continue
            # bit buses (m2): right verticals move, horizontals' right end moves
            if layer == 'metal2' and 8000 <= y1 and y2 <= 13900:
                if x1 >= 45000:
                    r = [x1 + DX, y1, x2 + DX, y2]
                elif x2 > 45000:
                    r = [x1, y1, x2 + DX, y2]
            # r2r output column (m2 / via2 / m3 between y 5640 and 13890)
            elif inside(r, 46580, 5630, 47020, 13900):
                r = [x1 + DX, y1, x2 + DX, y2]
            # r2r VGND hookup and the m3 strap to the VGND stripe (y 19360..20880)
            elif 19350 <= y1 and y2 <= 20890:
                if x1 >= 45070:
                    r = [x1 + DX, y1, x2 + DX, y2]
                elif x2 >= 45090:
                    r = [x1, y1, x2 + DX, y2]
            keep.append(r)
        R[layer] = keep
    # r2r output: m4 from its via3 down to the ua[3] pad
    add('metal4', 46600 + DX, 200, 47000 + DX, 6050)

    # ---------------------------------------------------------------- cnt_zero to uo_out[2], untie uo_out[1..2]
    MV = 37098 - 40010
    for layer, rs in R.items():
        keep = []
        for r in rs:
            x1, y1, x2, y2 = r
            if layer == 'metal3' and r == [36180, 43360, 40070, 43420]:
                r = [36180, 43360, 37158, 43420]
            elif x1 >= 40000 and x2 <= 40080 and y1 >= 43420 and y2 <= 65072:
                if y1 >= 64872:          # the pin itself stays
                    keep.append(r)
                    continue
                r = [x1 + MV, y1, x2 + MV, y2]
            elif layer == 'metal4' and r == [5825, 64540, 39450, 64710]:
                r = [5825, 64540, 35850, 64710]          # VGND tie bus now ends after uo_out[3]
            elif layer == 'metal4' and y1 == 64710 and y2 == 65072 and x1 in (37098, 38554):
                continue                                  # tie stubs of uo_out[2], uo_out[1]
            keep.append(r)
        R[layer] = keep
    # cnt_zero m4 stub up to the uo_out[2] pin (old one was on uo_out[0])
    add('metal4', 37098, 64380, 37158, 64872)
    # pin metal for uo_out[0] / uo_out[1] (their old stubs moved or were tie stubs), over the vco's via3s
    add('metal4', 40010, 64630, 40070, 65072)
    add('metal4', 38554, 64415, 38614, 65072)

    # ---------------------------------------------------------------- vco and its original wiring
    uses.append(['use vco  vco_0', 'timestamp 0', f'transform 1 0 {VCO_T[0]} 0 1 {VCO_T[1]}', 'box 1532 -3138 8664 572'])
    _, S, _, _, _ = parse(sys.argv[1])
    stripes = [(57736, 58336), (58536, 59136), (63056, 63656), (63856, 64456)]
    drop = {('metal3', 56766, 3467, 56822, 64413), ('metal3', 38554, 64413, 56822, 64425),
            ('metal3', 38614, 64425, 56822, 64469)}
    for layer, rs in S.items():
        for r in rs:
            x1, y1, x2, y2 = r
            if (y1 == 0 and y2 == 200) or y1 >= 64872:            # pads / pins: ours already
                continue
            if layer == 'metal4' and any(a <= x1 and x2 <= b for a, b in stripes):
                continue                                          # his full-height stripes: redrawn below
            if (layer, *r) in drop:
                continue
            if layer == 'metal4' and y2 > 4000 and not (38554 <= x1 and x2 <= 38614) \
                    and not (40010 <= x1 and x2 <= 40070) and not (47992 <= x1 and x2 <= 57010 and y2 <= 3762):
                continue                                          # his VGND tie-off bus for his unused uo pins
            add(layer, *r)
    # vco rails: VGND m4 stripes up to the VGND link, vdd_sw m4 stripes up to the switch
    for a, b in ((57736, 58336), (63856, 64456)):
        add('metal4', a, 500, b, 5400)
    # out_270: up the left side, across above the switch, up the right side, across the top to uo_out[1]
    # (his jog at y 3407 to x 56766 clears the ctrl via stack at y 3702; kept)
    add('metal3', 56766, 3467, 56822, 10060)
    add('metal3', 56766, 10000, 64760, 10060)
    add('metal3', 64700, 10000, 64760, 64469)
    add('metal3', 38554, 64413, 64760, 64469)

    # ---------------------------------------------------------------- power switch
    uses.append(['use vco_pwr_sw  vco_pwr_sw_0', 'timestamp 0', f'transform 1 0 {SW_ORG[0]} 0 1 {SW_ORG[1]}',
                 'box 0 0 1 1'])
    P = ports('vco_pwr_sw.mag')
    g = lambda n: (P[n][0] + SW_ORG[0], P[n][1] + SW_ORG[1], P[n][2] + SW_ORG[0], P[n][3] + SW_ORG[1])
    # VGND: m3 strap from the VGND stripe (via3 on it), m4 jumper over out_270 onto the left VGND stripe,
    # m3 link between the two VGND stripes
    add('metal3', 510, 4400, 56500, 5400)
    add('via3', 600, 4500, 1600, 5300)
    add('metal4', 55950, 4400, 58336, 5400)
    add('via3', 56050, 4500, 56400, 5300)
    add('metal3', 57736, 4400, 64456, 5400)
    for a, b in ((57736, 58336), (63856, 64456)):
        add('via3', a + 60, 4500, b - 60, 5300)
    y_sw_pad = (g('vdd_sw')[1] - 320, g('vdd_sw')[3])                 # m2 pad under the switch's vdd_sw strap
    for a, b in ((58536, 59136), (63056, 63656)):
        add('metal4', a, 500, b, y_sw_pad[1])
        stack(add, a, y_sw_pad[0], b, y_sw_pad[1], top='metal4')
    # switch VSS (m2 strap, local y -0.4..0.6) down to the VGND m3 strap
    vss_y = (g('VSS')[1], g('VSS')[3])
    add('metal3', 53300, 4400, 54300, vss_y[1])
    add('metal2', 53300, vss_y[0], 54300, vss_y[1])
    add('via2', 53360, vss_y[0] + 40, 54240, vss_y[1] - 40)
    # VDPWR: m4 strap from the VDPWR stripe to a via stack on the switch's VDD strap (local y 14.9..15.9)
    vdd_y = (g('VDD')[1], g('VDD')[3])
    add('metal4', 3820, 8380, 56900, 10380)
    stack(add, 55600, vdd_y[0], 56500, vdd_y[1] + 400, top="metal4")
    # en: uio_in[2] pin (m4, x 48746) -> via3/via2 -> m2 down to y 26000 -> m2 across -> m3 down to the en port
    en_port = g('en')
    ex = (en_port[0] + en_port[2]) // 2
    add('metal4', 48746, 64780, 48806, 64872)
    add('via3', 48746, 64790, 48806, 65060)
    add('metal3', 48736, 64780, 48816, 65072)
    add('via2', 48746, 64790, 48806, 65060)
    add('metal2', 48716, 26000, 48836, 65072)
    add('metal2', 48716, 26000, ex + 60, 26120)
    add('metal2', ex - 60, 25940, ex + 60, 26180)
    add('via2', ex - 40, 25960, ex + 40, 26160)
    add('metal3', ex - 60, en_port[1] - 20, ex + 60, 26180)
    add('metal2', ex - 60, en_port[1] - 20, ex + 60, en_port[3] + 20)
    add('via2', ex - 40, en_port[1], ex + 40, en_port[3])

    write(TOP, head, R, uses, labels, props)
    print('updated', TOP)


def ports(path):
    """{port name: rect} from the flabels of a cell."""
    out = {}
    for ln in open(path):
        m = re.match(r'flabel \S+ s (-?\d+) (-?\d+) (-?\d+) (-?\d+) .* (\S+)$', ln.strip())
        if m:
            out.setdefault(m.group(5), tuple(map(int, m.groups()[:4])))
    return out


def stack(add, x1, y1, x2, y2, top='metal4'):
    """m2 -> m3 (-> m4) via stack over a rectangle, vias inset by 0.06 um."""
    add('metal2', x1, y1, x2, y2)
    add('metal3', x1, y1, x2, y2)
    add('via2', x1 + 20, y1 + 20, x2 - 20, y2 - 20)
    if top == 'metal4':
        add('metal4', x1, y1, x2, y2)
        add('via3', x1 + 20, y1 + 20, x2 - 20, y2 - 20)


if __name__ == '__main__':
    main()
