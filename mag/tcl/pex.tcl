# Flattened parasitic extraction for simulation: writes pex/<cell>.pex.spice (.subckt <cell>)
# Usage: magic -dnull -noconsole -rcfile <rc> tcl/pex.tcl <cell> <rc|c> [drop_instance ...]
#   rc: R + C (extresist), c: C only. drop_instance: instance names deleted before flattening
#   (e.g. r2r_dac_control_0, the static hardened controller, to keep the tile deck small).
set args [lrange $argv [expr {[lsearch -glob $argv *pex.tcl] + 1}] end]
if {[llength $args] < 2} { set args [lrange $argv end-1 end] }
set cell [lindex $args 0]
set mode [lindex $args 1]
set drop [lrange $args 2 end]
load $cell
foreach inst $drop {
    select cell $inst
    delete
}
flatten ${cell}_flat
load ${cell}_flat
cellname delete $cell
cellname rename ${cell}_flat $cell
select top cell
file mkdir pex
extract do local
extract all
ext2spice lvs
if {$mode eq "rc"} {
    ext2sim labels on
    ext2sim
    extresist tolerance 10
    extresist
    ext2spice extresist on
}
ext2spice cthresh 0
ext2spice -o pex/$cell.pex.spice
puts "PEX DONE $cell $mode"
quit -noprompt
