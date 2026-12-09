"""Analyse dc_sweep.csv: offset, gain, INL / DNL (end-point and against the ideal 3.3 V * code / 256),
bit weights fitted by least squares, and a plot.  Usage: python dc_analyse.py data/<date>/dc_sweep.csv [vdd]"""
import os, sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

path = sys.argv[1]
vdd = float(sys.argv[2]) if len(sys.argv) > 2 else 3.30
d = np.genfromtxt(path, delimiter=',', names=True, dtype=None, encoding=None)
codes = np.arange(256)
up = np.array([d['volts'][(d['pass'] == 'up') & (d['code'] == c)][0] for c in codes])
dn = np.array([d['volts'][(d['pass'] == 'down') & (d['code'] == c)][0] for c in codes])
v = (up + dn) / 2
lsb_ideal = vdd / 256

# end-point fit
lsb_ep = (v[255] - v[0]) / 255
inl_ep = (v - (v[0] + codes * lsb_ep)) / lsb_ep
dnl = np.diff(v) / lsb_ep - 1
inl_ideal = (v - codes * lsb_ideal) / lsb_ideal

# bit weights: v = v0 + sum_i b_i(code) * w_i
A = np.column_stack([np.ones(256)] + [(codes >> i) & 1 for i in range(8)])
w, *_ = np.linalg.lstsq(A, v, rcond=None)
resid = v - A @ w

print(f'vdd {vdd:.3f} V   ideal LSB {lsb_ideal*1e3:.3f} mV')
print(f'offset (code 0) {v[0]*1e3:+.2f} mV   full scale (code 255) {v[255]:.4f} V   ideal {255*lsb_ideal:.4f} V')
print(f'end-point LSB {lsb_ep*1e3:.3f} mV  gain error {(lsb_ep/lsb_ideal-1)*100:+.2f} %')
print(f'INL (end-point) max {np.max(np.abs(inl_ep)):.2f} LSB at code {np.argmax(np.abs(inl_ep))}')
print(f'INL (vs ideal)  max {np.max(np.abs(inl_ideal)):.2f} LSB at code {np.argmax(np.abs(inl_ideal))}')
print(f'DNL min {dnl.min():+.2f} LSB at {np.argmin(dnl)}->{np.argmin(dnl)+1}   max {dnl.max():+.2f} LSB at {np.argmax(dnl)}->{np.argmax(dnl)+1}')
print(f'monotonic: {bool(np.all(np.diff(v) > 0))}   non-monotonic steps: {[(int(c), int(c)+1) for c in np.where(np.diff(v) <= 0)[0]]}')
print(f'up/down pass difference: max {np.max(np.abs(up-dn))*1e3:.2f} mV')
print('bit weights (mV, and in ideal LSB):')
for i in range(8):
    print(f'  b{i}: {w[i+1]*1e3:8.2f} mV  {w[i+1]/lsb_ideal:7.2f}  (ideal {2**i})')
print(f'  bit-weight model residual: rms {np.std(resid)*1e3:.2f} mV, max {np.max(np.abs(resid))*1e3:.2f} mV')

fig, ax = plt.subplots(3, 1, figsize=(9, 10), sharex=True)
ax[0].plot(codes, v, '.', ms=3, label='measured'); ax[0].plot(codes, codes * lsb_ideal, label='ideal'); ax[0].set_ylabel('V'); ax[0].legend()
ax[1].plot(codes, inl_ep, label='INL end-point'); ax[1].plot(codes, inl_ideal, label='INL vs ideal'); ax[1].set_ylabel('LSB'); ax[1].legend()
ax[2].bar(codes[:-1] + 0.5, dnl, width=1); ax[2].set_ylabel('DNL (LSB)'); ax[2].set_xlabel('code')
for a in ax: a.grid(alpha=.3)
fig.suptitle(f'R2R DAC ttgf0p3 silicon, {os.path.basename(os.path.dirname(path))}')
png = os.path.splitext(path)[0] + '.png'
fig.savefig(png, dpi=110, bbox_inches='tight')
print('plot', png)
