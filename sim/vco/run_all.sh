#!/bin/bash
# Full VCO verification sweep (inside the tools image, from sim/vco/). Results append to results/<view>.csv.
# The tile view takes ~35 min on 8 cores.
set -u
C=1.5:3.3:0.1
for v in sch pex_vco sch_sw tile; do python3 vco_bench.py --view $v --corner typical,ss,ff --ctrl $C; done
python3 vco_bench.py --view sch_sw --en 0 --corner typical,ss,ff --ctrl 2.0,3.3
python3 vco_bench.py --view tile   --en 0 --corner typical,ss,ff --ctrl 2.0,3.3
python3 vco_bench.py --view sch_sw --en 2 --corner typical,ss,ff --ctrl 1.8,2.5,3.3
python3 vco_bench.py --view tile   --en 2 --corner typical --ctrl 2.0,3.3
