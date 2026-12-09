# Silicon bring-up

The R2R DAC (digital-to-analogue converter) `tt_um_gf_r2r_dac` was measured on the Tiny Tapeout GF0p3 shuttle (ttgf0p3) on 2026-12-09. The DAC works, but it is not monotonic: the output falls by 103 mV (8.0 LSB, least significant bit) from code 127 to code 128, where it should rise by one LSB.

The ttgf0p3 chip carries the earlier version of this design, from before the VCO (voltage-controlled oscillator) was added for ttgf26a. On it the DAC output is on `ua[0]` and the sine counter zero is on `uo[0]`. No ttgf26a chip was available at the time of writing.

The bench scripts were written and run by Claude (AI), and the measurements below were taken with them.

## Setup

- Tiny Tapeout demoboard v3 with the RP2350 microcontroller, running the Tiny Tapeout MicroPython SDK. The RP2350 provides a 10 MHz project clock and drives the DAC code on `ui[7:0]` in external data mode (`uio[0]` high).
- Keysight HD304MSO oscilloscope on the local network, CH2 on the DAC output through a 10× probe, 1 MΩ input, DC coupled.
- VDPWR measured at 3.30 V with a multimeter, so the ideal LSB is 3.30 V / 256 = 12.89 mV.

The DAC has no output buffer. With 25 kΩ unit resistors the output impedance is about 25 kΩ, so it must not be loaded with a 50 Ω or 1× probe input.

## Results

Each of the 256 codes was set in turn and the mean output read from the scope, counting up and then down. The two passes agree to within 0.95 mV.

Table I. DC (direct current) transfer, all 256 codes.

| Parameter | Measured |
|---|---|
| Offset (code 0) | −13.4 mV (−1.0 LSB) |
| Full scale (code 255) | 3.2585 V (ideal 3.2871 V) |
| Gain error, end-point | −0.46 % |
| INL (integral non-linearity), end-point | 7.8 LSB worst, at code 128 |
| DNL (differential non-linearity) | −9.0 LSB worst, at 127 → 128 |
| Monotonic | no, 9 steps fall |

![DC transfer, INL and DNL](../bench/data/2026-12-09/dc_sweep.png)

Fig. 1. DC transfer, INL and DNL of the ttgf0p3 DAC. The DNL dips at every major carry, with the worst, −9.0 LSB, at 127 → 128.

Table II. Output step at the major carries, should be +12.9 mV (+1 LSB).

| Step | Measured | In LSB |
|---|---|---|
| 31 → 32 | −17.3 mV | −1.35 |
| 63 → 64 | −50.3 mV | −3.92 |
| 127 → 128 | −103.0 mV | −8.02 |
| 191 → 192 | −38.3 mV | −2.99 |

![Staircase around the 127 to 128 carry](../bench/data/2026-12-09/staircase_120_136.png)

Fig. 2. The DAC stepping from code 120 to 136 at 200 µs per code, 16× averaged. The output falls by 102 mV at 127 → 128. Code 120 is still settling from the code 0 lead-in that triggers the scope.

A least-squares fit of one weight per bit shows each bit at about 1.93× the bit below, not 2×. The error builds up towards the top: bit 4 is 17.1 LSB (ideal 16) and bit 7 is 123.0 LSB (ideal 128). A constant ratio error like this points at the R to 2R ratio of the ladder, for example extra series resistance in the rungs from the logic drivers or contacts, rather than random mismatch. This has not been confirmed at the time of writing.

The simulations did not predict it: the DC check (`sim/dac/dac_dc.csv`) gives an ideal ladder for both the schematic and the extracted tile. For comparison, a measured TT08 R2R DAC fell 1.95 LSB at 127 → 128.

## Not yet tested

The step response and settling time, the sine generator and the divider were not measured at the time of writing.

## Running the bench

The scripts are in `bench/` and use the pyvisa and mpremote install from the simple-signal-generator project:

```sh
cd bench
PY="env -u PYTHONHOME -u PYTHONPATH ../../simple-signal-generator/venv/bin/python"
$PY dc_sweep.py                                  # all 256 codes, up then down
$PY rescan.py data/<date>/dc_sweep.csv           # re-read any point the scope missed
$PY dc_analyse.py data/<date>/dc_sweep.csv 3.30  # VDPWR as measured
$PY staircase.py 120 136 200                     # codes 120..136, 200 µs each; --plot redraws from the saved data
```

- The SDK's `tt.ui_in` write takes about 0.9 ms, so `staircase.py` writes the RP2350 GPIO (general-purpose input/output) XOR register directly. `ui[7:0]` are GPIO 17 to 24, so one write changes all 8 bits at once.
- The scope sometimes returns 9.9e37, meaning no measurement. The scripts read the point again.
- The board and scope addresses are at the top of `bench/bench.py`.
