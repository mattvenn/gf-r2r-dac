"""All 256 codes in external-data mode, the mean of CH2 for each -> data/<date>/dc_sweep.csv (code, volts).
Codes go up then down, so drift and hysteresis show up as a difference between the two passes."""
import datetime, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench import Board, scope, setup_dc, vavg

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', datetime.date.today().isoformat(), 'dc_sweep.csv')
os.makedirs(os.path.dirname(out), exist_ok=True)
s = scope(); setup_dc(s)
b = Board()
with open(out, 'w') as f:
    f.write('pass,code,volts\n')
    for p, codes in (('up', range(256)), ('down', range(255, -1, -1))):
        for code in codes:
            b.ext(code)
            v = vavg(s, settle=0.15, n=2)
            f.write(f'{p},{code},{v:.6f}\n'); f.flush()
            print(p, code, f'{v:.4f}', flush=True)
b.close()
print('wrote', out)
