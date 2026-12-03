# Block LVS: magic-extracted <block>.lvs.spice vs xschem netlist ../xschem/simulation/<block>.spice
# Usage: netgen -batch eval "set block vco ; source tcl/lvs_block.tcl"
set layout [readnet spice $block.lvs.spice]
set source [readnet spice ../xschem/simulation/$block.spice]
lvs "$layout $block" "$source $block" $::env(PDK_ROOT)/$::env(PDK)/libs.tech/netgen/$::env(PDK)_setup.tcl $block.lvs.report
