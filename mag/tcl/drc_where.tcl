set project [lindex $argv $argc-1]
load $project
select top cell
drc euclidean on
drc style drc(full)
drc check
drc catchup
set n 0
foreach {why boxes} [drc listall why] {
  puts "DRC: $why ([llength $boxes])"
  foreach b [lrange $boxes 0 3] { puts "   at [lmap v $b {format %.3f [expr {$v*0.005}]}]" }
  incr n [llength $boxes]
}
puts "DRC COUNT: $n"
quit -noprompt
