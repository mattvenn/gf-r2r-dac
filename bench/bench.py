"""Bench helpers for the R2R DAC on the ttgf0p3 chip (TT demoboard v3 + Keysight HD304MSO).

ttgf0p3 pinout (repo state 1c5c8dd, before the ttgf26a VCO / pin move):
  ui[7:0]  DAC data          uio[0] ext_data (1 = ui drives the DAC, 0 = sine)
  uio[1]   load divider      uo[0]  sine counter zero
  ua[0]    DAC output        clk    10 MHz expected

Scope: CH2 = DAC output (10x probe, 1 MOhm, DC). CH1 = trigger (uo[0] in sine mode).

Run with the simple-signal-generator venv (pyvisa, mpremote):
  env -u PYTHONHOME -u PYTHONPATH ../../simple-signal-generator/venv/bin/python <script>
"""
import time

import pyvisa
from mpremote.transport_serial import SerialTransport

SCOPE = 'TCPIP0::192.168.50.11::inst0::INSTR'
BOARD = '/dev/serial/by-id/usb-MicroPython_Board_in_FS_mode_1c7ed99f3a9d6b89-if00'
DAC_CH = 2
TRIG_CH = 1
CLK_HZ = 10_000_000


class Board:
    """One raw-REPL session on the RP2350; globals persist between calls."""

    def __init__(self, clk_hz=CLK_HZ):
        self.t = SerialTransport(BOARD)
        self.t.enter_raw_repl(soft_reset=True)
        self.run('\n'.join([
            'import gc', 'gc.threshold(10000)',
            'from ttboard.demoboard import DemoBoard',
            'from ttboard.boot.demoboard_detect import DemoboardDetect',
            'DemoboardDetect.probe()',
            'tt = DemoBoard()',
            'tt.shuttle.tt_um_gf_r2r_dac.enable()',
            'tt.uio_oe_pico.value = 0b11',     # RP drives uio[1:0]
            'tt.uio_in.value = 0',
            'tt.ui_in.value = 0',
            f'tt.clock_project_PWM({clk_hz})',
            'tt.reset_project(True)',
            'import time; time.sleep_ms(10)',
            'tt.reset_project(False)',
        ]))

    def run(self, code):
        out = self.t.exec(code)
        return out.decode(errors='replace') if isinstance(out, bytes) else out

    def ext(self, code):
        """External-data mode, DAC code on ui[7:0]."""
        self.run(f'tt.uio_in.value = 1\ntt.ui_in.value = {int(code)}')

    def sine(self, divider):
        """Load the divider (ui = divider, pulse uio[1]) then run the sine generator."""
        self.run('\n'.join([
            f'tt.ui_in.value = {int(divider)}',
            'tt.uio_in.value = 0b10', 'time.sleep_ms(1)',
            'tt.uio_in.value = 0',
        ]))

    def close(self):
        self.t.exit_raw_repl()
        self.t.close()


def scope():
    rm = pyvisa.ResourceManager('@py')
    s = rm.open_resource(SCOPE)
    s.timeout = 10000
    return s


def setup_dc(s):
    """CH2 over 0..3.3 V, DC coupled, averaged."""
    c = DAC_CH
    s.write(f':CHANnel{c}:DISPlay 1')
    s.write(f':CHANnel{c}:COUPling DC')
    s.write(f':CHANnel{c}:SCALe 0.5')
    s.write(f':CHANnel{c}:OFFSet 1.65')
    s.write(':TIMebase:SCALe 100e-6')
    s.write(':TRIGger:SWEep AUTO')
    s.write(':ACQuire:TYPE HRESolution')
    s.write(':RUN')


def vavg(s, settle=0.3, n=3):
    """Mean of n reads of the on-screen average voltage on the DAC channel."""
    time.sleep(settle)
    vals = []
    tries = 0
    while len(vals) < n:
        s.write(':DIGitize')
        s.query('*OPC?')
        v = float(s.query(f':MEASure:VAVerage? DISPlay,CHANnel{DAC_CH}'))
        if abs(v) < 1e30:          # 9.9e37 = scope had no valid measurement: read again
            vals.append(v)
        tries += 1
        if tries > 5 * n:
            raise RuntimeError('scope keeps returning no measurement')
    s.write(':RUN')
    return sum(vals) / len(vals)
