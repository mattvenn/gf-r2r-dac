"""Capture the DAC staircase around the 127 -> 128 major carry and plot it.

The RP2350 loops: code 0 for 1 ms (a big rising edge to trigger on), then codes LO..HI at STEP_US each.
The scope triggers on CH2 rising through 0.8 V and averages 16 acquisitions.
Usage: python staircase.py [lo hi step_us]    -> data/<date>/staircase_<lo>_<hi>.{npz,png}
"""
import datetime, os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench import Board, scope, DAC_CH

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
LO, HI, STEP_US = (int(a) for a in ARGS) if len(ARGS) > 2 else (120, 136, 200)
LEAD = 5                      # lead-in steps at code 0
AVG = 16
VDD = 3.30
HERE = os.path.dirname(os.path.abspath(__file__))
outdir = os.path.join(HERE, 'data', datetime.date.today().isoformat())
os.makedirs(outdir, exist_ok=True)
base = os.path.join(outdir, f'staircase_{LO}_{HI}')

ncodes = HI - LO + 1
span = ncodes * STEP_US * 1e-6
PLOT_ONLY = '--plot' in sys.argv

if PLOT_ONLY:
    d = np.load(base + '.npz'); t, v = d['t'], d['v']
else:
    s = scope()
    c = DAC_CH
    s.write(':STOP')
    s.write(f':CHANnel{c}:DISPlay 1'); s.write(f':CHANnel{c}:COUPling DC')
    s.write(f':CHANnel{c}:SCALe 0.5'); s.write(f':CHANnel{c}:OFFSet 1.65')
    s.write(':TIMebase:REFerence CENTer')
    s.write(f':TIMebase:SCALe {span*1.15/10:.4e}')
    s.write(f':TIMebase:POSition {span/2:.4e}')
    s.write(':TRIGger:MODE EDGE'); s.write(f':TRIGger:EDGE:SOURce CHANnel{c}')
    s.write(':TRIGger:EDGE:SLOPe POSitive'); s.write(f':TRIGger:EDGE:LEVel 0.8,CHANnel{c}')
    s.write(':TRIGger:SWEep NORMal')
    s.write(':ACQuire:TYPE AVERage'); s.write(f':ACQuire:COUNt {AVG}')

    b = Board()
    b.ext(0)
    loop_s = 6
    b.t.exec_raw_no_follow('\n'.join([
        'import gc, time', 'gc.collect()', 'gc.disable()',
        # The SDK's tt.ui_in write takes ~0.9 ms. ui[7:0] = GPIO 17..24, so write the SIO GPIO_OUT_XOR register
        # (0xd0000028): one store flips exactly the bits that change, with no glitch through other codes.
        'from machine import mem32',
        f'seq = [0]*{LEAD} + list(range({LO}, {HI}+1))',
        'xs = [((seq[i-1] ^ seq[i]) << 17) for i in range(len(seq))]',   # i=0 wraps from the last code
        f'tt.ui_in.value = {HI}',
        'nxt = time.ticks_us()',
        f'end = time.ticks_add(nxt, {loop_s*1_000_000})',
        'while time.ticks_diff(end, nxt) > 0:',
        '    for x in xs:',
        '        mem32[0xd0000028] = x',
        f'        nxt = time.ticks_add(nxt, {STEP_US})',
        '        while time.ticks_diff(nxt, time.ticks_us()) > 0: pass',
        'gc.enable()',
    ]))
    time.sleep(0.5)
    s.write(f':DIGitize CHANnel{c}')
    s.query('*OPC?')
    s.write(f':WAVeform:SOURce CHANnel{c}'); s.write(':WAVeform:FORMat WORD'); s.write(':WAVeform:BYTeorder LSBFirst')
    s.write(':WAVeform:POINts:MODE NORMal'); s.write(':WAVeform:POINts 20000')
    pre = [float(x) for x in s.query(':WAVeform:PREamble?').split(',')]
    raw = np.array(s.query_binary_values(':WAVeform:DATA?', datatype='H', is_big_endian=False, container=list), dtype=float)
    xinc, xorg, xref, yinc, yorg, yref = pre[4], pre[5], pre[6], pre[7], pre[8], pre[9]
    t = (np.arange(len(raw)) - xref) * xinc + xorg
    v = (raw - yref) * yinc + yorg
    b.t.follow(timeout=loop_s + 5)
    b.close()
    s.write(':ACQuire:TYPE HRESolution'); s.write(':TRIGger:SWEep AUTO'); s.write(':RUN')
    np.savez(base + '.npz', t=t, v=v, lo=LO, hi=HI, step_us=STEP_US, avg=AVG)
    print('saved', base + '.npz', len(t), 'points')


# ---- plot ----
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

step = STEP_US * 1e-6
lsb = VDD / 256
mid = 128 if LO < 128 <= HI else (LO + HI + 1) // 2
levels = {}
for i, code in enumerate(range(LO, HI + 1)):
    m = (t > i * step + 0.4 * step) & (t < (i + 1) * step - 0.05 * step)   # settled part of the step
    levels[code] = np.mean(v[m])
t0 = (mid - LO) * step
keep = (t > 0.03 * step) & (t < ncodes * step)      # skip the trigger edge from code 0
tm = (t[keep] - t0) * 1e3

fig, ax = plt.subplots(figsize=(13, 6.5))
ax.plot(tm, v[keep] * 1e3, lw=0.8, color='C0', label=f'DAC output (ua[0]), {AVG}x averaged')
for i, code in enumerate(range(LO, HI + 1)):
    x0, x1 = (i * step - t0) * 1e3, ((i + 1) * step - t0) * 1e3
    ax.hlines(levels[code] * 1e3, x0, x1, color='C1', lw=2)
    ax.text((x0 + x1) / 2, levels[code] * 1e3 + 4, str(code), ha='center', va='bottom', fontsize=9)
d = levels[mid] - levels[mid - 1]
ok = d > 0
ax.hlines((levels[mid - 1] + lsb) * 1e3, 0, step * 1e3, colors='green', linestyles='--',
          label=f'expected code {mid} (+1 LSB)')
ax.annotate('', xy=(0.02, levels[mid] * 1e3), xytext=(0.02, levels[mid - 1] * 1e3),
            arrowprops=dict(arrowstyle='->', color='red', lw=2))
ax.annotate(f'{mid-1} → {mid}: {d*1e3:+.1f} mV ({d/lsb:+.2f} LSB)\nshould be +{lsb*1e3:.1f} mV (+1 LSB)',
            xy=(0.03, levels[mid] * 1e3), xytext=(0.52, 0.06), textcoords='axes fraction',
            color='red', fontsize=12, arrowprops=dict(arrowstyle='-', color='red'))
lv = np.array(list(levels.values())) * 1e3
ax.set_ylim(lv.min() - 70, max(lv.max(), (levels[mid - 1] + lsb) * 1e3) + 15)
verdict = 'monotonic' if ok else 'non-monotonic'
ax.set_title(f'R2R DAC major-carry {mid-1} → {mid} is {verdict} (TTGF0p3, measured)')
ax.set_xlabel(f'time relative to code {mid} (ms) — {STEP_US} µs per code')
ax.set_ylabel('mV')
ax.grid(alpha=0.3)
ax.legend(loc='upper left')
fig.savefig(base + '.png', dpi=110, bbox_inches='tight')
print('plot', base + '.png')
for code in range(LO, HI + 1):
    print(code, f'{levels[code]*1e3:.2f} mV')
