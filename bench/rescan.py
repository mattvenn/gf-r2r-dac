"""Re-measure the codes in a dc_sweep.csv that hold 9.9e37 (no-measurement) values, in place."""
import csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bench import Board, scope, setup_dc, vavg
path = sys.argv[1]
rows = list(csv.DictReader(open(path)))
bad = [r for r in rows if abs(float(r['volts'])) > 1e30]
s = scope(); setup_dc(s); b = Board()
for r in bad:
    b.ext(int(r['code']) - 1 if r['pass'] == 'up' and int(r['code']) > 0 else min(int(r['code']) + 1, 255))  # approach from the same side
    b.ext(int(r['code'])); r['volts'] = f"{vavg(s, settle=0.15, n=2):.6f}"
    print(r['pass'], r['code'], r['volts'])
b.close()
with open(path, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=['pass', 'code', 'volts']); w.writeheader(); w.writerows(rows)
