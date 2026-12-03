#!/bin/bash
# Tile checks on gds/tt_um_gf_r2r_dac.gds, run inside the tools image (tools/osic tools/check_tile.sh):
#   antenna  magic antennacheck on a flattened copy in its own session (on the hierarchy it misses gates in subcells)
#   klayout  gf180mcu DRC deck, feol + beol on (otherwise it can run zero rules); prints the rule count it ran
# Output: build/check/{antenna.txt,klayout_drc.lyrdb,klayout_drc.log}
# Usage: tools/check_tile.sh [antenna|klayout|all] [gds] [top]
set -u
REPO=$(cd "$(dirname "$0")/.." && pwd)
WHAT=${1:-all}
GDS=$(realpath "${2:-$REPO/gds/tt_um_gf_r2r_dac.gds}")
TOP=${3:-tt_um_gf_r2r_dac}
OUT=$REPO/build/check
mkdir -p "$OUT"
RC=$PDK_ROOT/$PDK/libs.tech/magic/$PDK.magicrc
rc=0

if [ "$WHAT" = all ] || [ "$WHAT" = antenna ]; then
  mkdir -p "$OUT/ant" && cd "$OUT/ant"
  cat > ant.tcl <<EOF
gds read $GDS
load $TOP
flatten ${TOP}_flat
load ${TOP}_flat
select top cell
extract do local
extract all
puts "ANTENNA_BEGIN"
antennacheck debug
antennacheck
puts "FEEDBACK [feedback count]"
puts "ANTENNA_END"
quit -noprompt
EOF
  magic -dnull -noconsole -rcfile "$RC" ant.tcl > ../antenna.log 2>&1
  sed -n '/ANTENNA_BEGIN/,/ANTENNA_END/p' ../antenna.log > ../antenna.txt
  n=$(grep -c 'Antenna violation' ../antenna.txt)
  echo "== antenna: $n violations (feedback $(grep FEEDBACK ../antenna.txt | cut -d' ' -f2))"
  grep -A1 'Antenna violation' ../antenna.txt | head -20
  grep -q ANTENNA_END ../antenna.txt || { echo "antenna: magic did not finish"; rc=1; }
  [ "$n" -eq 0 ] || rc=1
fi

if [ "$WHAT" = all ] || [ "$WHAT" = klayout ]; then
  cd "$OUT"
  klayout -b -rd input="$GDS" -rd topcell="$TOP" -rd report="$OUT/klayout_drc.lyrdb" -rd feol=true -rd beol=true \
    -rd run_mode=deep -r "$PDK_ROOT/$PDK/libs.tech/klayout/tech/drc/gf180mcu.drc" > klayout_drc.log 2>&1
  python3 - "$OUT/klayout_drc.lyrdb" <<'EOF'
import sys, collections, xml.etree.ElementTree as ET
r = ET.parse(sys.argv[1]).getroot()
cats = [c.findtext('name') for c in r.iter('category')]
c = collections.Counter(i.findtext('category').strip("'") for i in r.iter('item'))
print(f'== klayout DRC: {sum(c.values())} violations, {len(cats)} rules in the report')
for k, v in c.most_common(30):
    print(f'   {v:5d}  {k}')
sys.exit(1 if sum(c.values()) else 0)
EOF
  [ $? -eq 0 ] || rc=1
  echo "   rules run: $(grep -c 'Executing rule\|^Rule ' klayout_drc.log) (log: build/check/klayout_drc.log)"
fi
exit $rc
