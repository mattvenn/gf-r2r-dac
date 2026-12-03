# VCO verification against GF0p3 silicon

Sylvain Munaut's quadrature VCO ([tt_tnt_gf_vco](https://github.com/smunaut/tt_tnt_gf_vco), commit 897b3ec, measured
on [ttgf0p3](https://tinytapeout.com/chips/ttgf0p3/tt_um_tnt_gf_vco#feedback)) placed in this tile behind a PMOS
header switch (`vco_pwr_sw`, enable on uio[2]).

Tools: hpretl/iic-osic-tools:2026.05, magic 8.3.642, netgen, ngspice-46, PDK gf180mcuD.

## Views
| View | Netlist |
|---|---|
| `sch` | xschem netlist of the vco, VDD straight from 3.3 V |
| `sch_sw` | `sch` + `vco_pwr_sw` schematic |
| `pex_vco` | the original vco cell extracted alone, R+C (`cd mag && make pex CELL=vco MODE=rc`) |
| `tile` | the whole tile extracted, R+C, with the hardened DAC controller removed to keep the deck small (`make pex CELL=tt_um_gf_r2r_dac MODE=rc DROP=r2r_dac_control_0`) |

The loads come from the TT GF pin model: ua pins get 30 Ω + 7.7 pF and uo pins 0.2 pF. VDPWR is 3.3 V.
Run everything with `../../tools/osic bash run_all.sh` from this folder. Results go to `results/<view>.csv`.

## Frequency vs silicon (MHz)
| ctrl | silicon | pex_vco tt | tile tt | tile / silicon | tile ss | tile ff |
|---|---|---|---|---|---|---|
| 1.5 V | (≈30, I/Q check) | 28.6 | 28.2 | | 0 (no osc.) | 99.4 |
| 2.0 V | 120 | 134.3 | 133.1 | 1.11 | 62.8 | 230.3 |
| 2.5 V | 240 | 247.9 | 245.8 | 1.02 | 159.9 | 347.9 |
| 3.3 V | 317 | 322.2 | 316.5 | 1.00 | 239.8 | 403.6 |

- **Extracted tile against silicon:** within ±3 % at 2.5 V and 3.3 V, and +11 % at 2.0 V. The steep low end of the
  curve is the most sensitive to the unknown ctrl source and supply of the measurement. Silicon lies between ss and
  ff at every point.
- **Tile against `pex_vco`:** 0.982 to 0.992 at every ctrl and corner. The header switch and the new wiring cost
  under 2 %.
- **Schematic only:** `sch` without parasitics is far faster (211, 379 and 493 MHz at tt). Only the extracted views
  are meaningful.

## Phase, power, enable
- **I/Q:** out_180 − out_90 (ua[0] against ua[1]) is 90.8° at 28 MHz and 90.3° at 317 MHz.
  - out_270 against out_0 (uo[1] against uo[0]) is 271–273°.
  - The analog pair lags out_0 by a further 12–66°, the delay of its weak driver into the 7.7 pF pad. Measure I/Q
    within a pair.
- **Supply current (tile, tt):** 1.7 mA at 1.5 V ctrl, 2.2 mA at 2.0 V and 2.8 mA at 3.3 V.
- **Analog output swing on ua[1]:** 2.8 V at 28 MHz, 0.76 V at 133 MHz and 0.31 V at 317 MHz.
- **en = 0 (tile):** no oscillation. VDPWR current is 0.7–1.2 nA at all corners, against a 1 µA limit.
- **en 0 → 1 (tile tt, and `sch_sw` at all corners):** it starts and settles to the steady-state frequency.
- **Header switch:** vdd_sw stays ≥ 3.26 V at full current.
- **Supply vias:** every via stack on the VCO's supply path has ≥ 24 cuts. That is about twice the 12.4 cuts the
  worst-case 3.6 mA needs at 0.58 mA per cut.
