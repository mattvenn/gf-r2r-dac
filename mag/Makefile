PROJECT_NAME ?= tt_um_gf_r2r_dac
MAGIC_RC := $(PDK_ROOT)/$(PDK)/libs.tech/magic/gf180mcuD.magicrc
TEMPLATE_FILE := tt_analog_1x2.def
#TEMPLATE_FILE := tt_analog_1x2_3v3.def

.PHONY: lvs magic start pex block_lvs drc antenna update_gds clean

magic:
	magic -rcfile $(MAGIC_RC) $(PROJECT_NAME).mag

tt_analog_1x2.def:
	wget https://raw.githubusercontent.com/TinyTapeout/tt-support-tools/refs/heads/main/tech/gf180mcuD/def/analog/tt_analog_1x2.def

tt_analog_1x2_3v3.def:
	wget https://raw.githubusercontent.com/TinyTapeout/tt-support-tools/tt08/def/analog/tt_analog_1x2_3v3.def

start: $(TEMPLATE_FILE)
	magic -rcfile $(MAGIC_RC) -noconsole -dnull tcl/tt-analog-draw.tcl $(TEMPLATE_FILE) $(PROJECT_NAME)

$(PROJECT_NAME).lvs.spice: $(PROJECT_NAME).mag
	magic -rcfile $(MAGIC_RC) -noconsole -dnull tcl/extract_for_lvs.tcl $(PROJECT_NAME)
	rm -f *.ext

antenna:
	magic -rcfile $(MAGIC_RC) -noconsole -dnull tcl/antenna.tcl $(PROJECT_NAME)
	rm -f *.ext

drc:
	magic -rcfile $(MAGIC_RC) -noconsole -dnull tcl/drc.tcl $(PROJECT_NAME)
	
$(PROJECT_NAME).sim.spice: $(PROJECT_NAME).mag
	magic -rcfile $(MAGIC_RC) -noconsole -dnull tcl/extract_for_sim.tcl $(PROJECT_NAME)
	rm -f *.ext

lvs.report: $(PROJECT_NAME).lvs.spice ../src/project.v
	rm -f lvs.report
	netgen -batch eval "set project $(PROJECT_NAME) ; source tcl/lvs_netgen.tcl"

lvs: lvs.report
	@test -s lvs.report || { echo "LVS FAIL: no lvs.report"; exit 1; }; propOk=1; match=0; port=1; \
    if grep -q "match uniquely" lvs.report; then \
        match=1; \
    fi; \
    if grep -q "Property errors were found" lvs.report; then \
        propOk=0; \
    fi; \
    if grep -q "failed pin matching" lvs.report; then \
        match=0; \
    fi; \
    if grep -q "Final result: Netlists do not match" lvs.report; then \
        match=0; \
    fi; \
    if grep -q "port errors" lvs.report; then \
        port=0; \
    fi; \
    if grep -q "Final result: Circuits match uniquely\." lvs.report; then \
        match=1; \
    fi; \
	if [ $$match -eq 1 ] && [ $$propOk -eq 1 ] && [ $$port -eq 1 ]; then \
        echo "LVS OK"; \
	    exit 0; \
    else \
        echo "LVS FAIL: match=$$match properties=$$propOk port=$$port"; \
	    exit 1; \
    fi

update_gds:
	mkdir -p ../gds ../lef
	magic -rcfile $(MAGIC_RC) -noconsole -dnull tcl/update_gds_lef.tcl $(PROJECT_NAME)

clean:
	rm -f lvs.report *.lvs.spice *.nodes

# block LVS: make block_lvs BLOCK=vco  (fails on property errors and pin mismatches)
block_lvs:
	magic -rcfile $(MAGIC_RC) -noconsole -dnull tcl/extract_for_lvs.tcl $(BLOCK)
	rm -f *.ext $(BLOCK).lvs.report
	netgen -batch eval "set block $(BLOCK) ; source tcl/lvs_block.tcl"
	@grep -q "Final result: Circuits match uniquely" $(BLOCK).lvs.report && ! grep -q "Property errors were found\|failed pin matching" $(BLOCK).lvs.report && echo "BLOCK LVS OK: $(BLOCK)" || { echo "BLOCK LVS FAIL: $(BLOCK)"; exit 1; }

# flattened extraction for simulation: make pex CELL=vco MODE=rc [DROP=r2r_dac_control_0]
pex:
	magic -rcfile $(MAGIC_RC) -noconsole -dnull tcl/pex.tcl $(CELL) $(MODE) $(DROP)
	rm -f $(CELL).ext $(CELL).res.ext $(CELL).sim $(CELL).nodes
	@grep -q "^.subckt $(CELL)" pex/$(CELL).pex.spice && echo "PEX OK: pex/$(CELL).pex.spice ($(MODE))"
