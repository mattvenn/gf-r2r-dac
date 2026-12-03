#!/usr/bin/env python3
"""Write xschem/vco_pwr_sw.sch + .sym: the VCO power switch (see mag/gen/vco_pwr_sw.py for the layout).

    MH   header   pfet_03v3 W=10u nf=48 L=0.28u  S=VDD D=vdd_sw G=enb B=VDD
    MPI  inverter pfet_03v3 W=2u  L=0.28u        S=VDD D=enb    G=en  B=VDD
    MNI  inverter nfet_03v3 W=1u  L=0.28u        S=VSS D=enb    G=en  B=VSS
    MNK  keeper   nfet_03v3 W=0.22u L=10u        S=VSS D=en     G=enb B=VSS
Run from the repo root: python3 xschem/gen/vco_pwr_sw_sch.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import xsch

X = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
PINS = ['VDD', 'VSS', 'en', 'vdd_sw']


def fet(sch, kind, x, y, W, L, nf, body, name):
    w_f = W / nf
    props = {'L': f'{L}u', 'W': f'{W}u', 'nf': str(nf), 'm': '1',
             'ad': '"\'int((nf+1)/2) * W/nf * 0.18u\'"', 'pd': '"\'2*int((nf+1)/2) * (W/nf + 0.18u)\'"',
             'as': '"\'int((nf+2)/2) * W/nf * 0.18u\'"', 'ps': '"\'2*int((nf+2)/2) * (W/nf + 0.18u)\'"',
             'nrd': '"\'0.18u / W\'"', 'nrs': '"\'0.18u / W\'"', 'sa': '0', 'sb': '0', 'sd': '0',
             'model': f'{kind}fet_03v3', 'spiceprefix': 'X', 'body': body}
    return sch.place(f'gf180mcu_fd_pr/{kind}fet3_03v3.sym', x, y, name=name, **props)


s = xsch.Sch()
s.pin_order = PINS
mh = fet(s, 'p', 400, 0, 480, 0.28, 48, 'VDD', 'MH')
s.connect(mh, S='VDD', D='vdd_sw', G='enb')
mpi = fet(s, 'p', 100, -60, 2, 0.28, 1, 'VDD', 'MPI')
s.connect(mpi, S='VDD', D='enb', G='en')
mni = fet(s, 'n', 100, 60, 1, 0.28, 1, 'VSS', 'MNI')
s.connect(mni, S='VSS', D='enb', G='en')
mnk = fet(s, 'n', -150, 60, 0.22, 10, 1, 'VSS', 'MNK')
s.connect(mnk, S='VSS', D='en', G='enb')
for i, (p, right) in enumerate([('VDD', 0), ('VSS', 0), ('en', 0), ('vdd_sw', 1)]):
    s.port((-350 if not right else 650, -100 + 40 * i), p, right=bool(right))
s.text(-350, -250, 'VCO power switch: en=1 connects vdd_sw to VDD. Keeper MNK holds en low while off.', 0.3)
s.write(os.path.join(X, 'vco_pwr_sw.sch'))
xsch.write_symbol(os.path.join(X, 'vco_pwr_sw.sym'), left=['VDD', 'VSS', 'en'], right=['vdd_sw'])
print('wrote vco_pwr_sw.sch/.sym')
