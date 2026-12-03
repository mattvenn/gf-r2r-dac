set project [lindex $argv $argc-1]
load $project.mag
select top cell
drc euclidean on
drc style drc(full)
drc check
drc catchup
set drcresult [drc listall why]
set count 0
foreach {why boxes} $drcresult {
    puts "DRC: $why ([llength $boxes])"
    incr count [llength $boxes]
}
puts "DRC COUNT: $count"
quit -noprompt
