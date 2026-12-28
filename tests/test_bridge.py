import importlib.machinery
import importlib.util
import pathlib
import unittest
import argparse
import contextlib
import io
import math
import sys
from types import SimpleNamespace
from unittest.mock import patch, Mock

path = pathlib.Path(__file__).resolve().parents[1] / "rtl_433_cc1101"
loader = importlib.machinery.SourceFileLoader("bridge", str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
bridge = importlib.util.module_from_spec(spec)
loader.exec_module(bridge)


class PulseTests(unittest.TestCase):
    def test_live_timeout_emits_final_pulse(self):
        g = bridge.PulseGrouper()
        for us, rising in [(0, True), (500, False), (1000, True),
                           (1500, False), (2500, True), (3000, False)]:
            self.assertEqual(g.edge(us * 1000, rising), [])
        self.assertEqual(g.timeout(13000 * 1000), [(500, 500), (500, 1000), (500, 10000)])
        self.assertEqual(g.timeout(20000 * 1000), [])

    def test_next_burst_starts_without_losing_edge(self):
        g = bridge.PulseGrouper()
        g.edge(0, True)
        g.edge(500000, False)
        self.assertEqual(g.edge(20_000_000, True), [(500, 19500)])
        g.edge(20_500_000, False)
        self.assertEqual(g.timeout(31_000_000), [(500, 10500)])

    def test_reset_drops_partial_frame(self):
        g = bridge.PulseGrouper()
        g.edge(0, True)
        g.edge(500000, False)
        g.reset()
        self.assertEqual(g.timeout(30_000_000), [])

    def test_buffer_bound(self):
        g = bridge.PulseGrouper(max_pulses=2)
        for us, rising in [(0, True), (500, False), (1000, True),
                           (1500, False), (2000, True), (2500, False)]:
            g.edge(us * 1000, rising)
        self.assertEqual(g.timeout(20_000_000), [])
        self.assertEqual(g.pairs, [])

    def test_serialization(self):
        self.assertEqual(bridge.block([(500, 500), (500, 1000)]),
                         ";ook pulses\n500 500\n500 1000\n;end\n")


class CLITests(unittest.TestCase):
    def test_ook_cli(self):
        a = bridge.parse_args(["-R", "12", "-R", "230", "-F", "json", "-A"])
        cmd = bridge.rtl_decode_command(a)
        self.assertIn("ook:-", cmd)
        self.assertIn("time:iso", cmd)
        self.assertEqual(cmd.count("-R"), 2)
        self.assertIn("-A", cmd)

    def test_fsk_cli(self):
        a = bridge.parse_args(["--fsk", "-F", "json", "-R", "190"])
        self.assertEqual(a.mode, "fsk")
        self.assertEqual(a.output, ["json"])

    def test_bits_and_rssi(self):
        # Synthetic bytes, not personal sensor data.
        data = bytes.fromhex("570000000000000000")
        self.assertEqual(bridge.packet_bits(data), "{136}aaaaaaaaaaaa2dd4570000000000000000")
        self.assertEqual(bridge.rssi_dbm(49), -49.5)
        self.assertEqual(bridge.rssi_dbm(216), -94)

    @patch.object(bridge.subprocess, "run")
    def test_fsk_returns_only_decoder_output(self, run):
        run.return_value.stdout = 'invalid\n{"model":"Other"}\n{"model":"FineOffset-WH31L","mic":"CRC"}\n'
        self.assertEqual(list(bridge.decode_wh31l(bytes(9))),
                         [{"model": "FineOffset-WH31L", "mic": "CRC"}])
        self.assertIn("190", run.call_args.args[0])



class TuningTests(unittest.TestCase):
    def test_frequency_parser(self):
        for s in ("868.3M", "868.3MHz", "868300kHz", "868300000", "868300000Hz"):
            self.assertEqual(bridge.parse_frequency(s), 868300000)

    def test_invalid_frequency(self):
        for s in ("868.3", "500M", "2.4G", "NaN", "300000000.5Hz", "-433M", "9000000000"):
            with self.subTest(s=s), self.assertRaises(argparse.ArgumentTypeError):
                bridge.parse_frequency(s)

    def test_all_bands(self):
        for hz, expected, switch in [
            (315000000, 0x0c1d8a, (0, 1)),
            (433920000, 0x10b071, (1, 0)),
            (868300000, 0x21656a, (1, 1)),
            (915000000, 0x23313b, (1, 1)),
        ]:
            with self.subTest(hz=hz):
                regs = bridge.frequency_registers(hz)
                word = (regs[0x0D] << 16) | (regs[0x0E] << 8) | regs[0x0F]
                self.assertEqual(word, expected)
                self.assertLessEqual(abs(word * 26000000 / 65536 - hz), 199)
                self.assertEqual(bridge.rf_switches(hz), switch)
                config = bridge.tuned_config(bridge.OOK, hz)
                self.assertEqual(config[0x00], 0x6F if switch[1] else 0x2F)

    def test_exact_original_profiles_at_default(self):
        self.assertEqual(bridge.tuned_config(bridge.OOK, 433920000), bridge.OOK)
        self.assertEqual(bridge.tuned_config(bridge.FSK, 433920000), bridge.FSK)

    def test_rtl_frequency_passthrough(self):
        args = bridge.parse_args(["-f", "868.3M", "-A", "-R", "0"])
        cmd = bridge.rtl_decode_command(args)
        self.assertEqual(cmd[cmd.index("-f") + 1], "868300000")

    def test_no_frequency_hopping(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            bridge.parse_args(["-f", "433.92M", "-f", "868.3M"])

    @patch.object(bridge.subprocess, "run")
    def test_pin_readback(self, run):
        run.return_value.stdout = "14: op -- -- | hi // GPIO14 = output\n"
        self.assertEqual(bridge.pinctrl_sw0(), 1)
        run.return_value.stdout = "14: op -- -- | lo // GPIO14 = output\n"
        self.assertEqual(bridge.pinctrl_sw0(), 0)
        run.return_value.stdout = "14: a5 -- | hi // GPIO14 = TXD1\n"
        with self.assertRaises(RuntimeError):
            bridge.pinctrl_sw0()

    def test_radio_setup_and_restore(self):
        radio = bridge.Radio.__new__(bridge.Radio)
        radio.spi = Mock()
        state = [1]
        radio.pins = Mock()
        radio.pins.read_sw0.side_effect = lambda: state[0]
        radio.pins.write_sw0.side_effect = lambda level: state.__setitem__(0, level)
        radio.saved = {}
        radio.saved_sw0 = None
        regs = {r: 0 for r in bridge.OOK}
        radio.read = lambda r: regs[r]
        radio.write = lambda r, v: regs.__setitem__(r, v)
        radio.status = lambda r: {0x30: 0, 0x31: 0x14}[r]
        radio.idle = Mock()
        radio.state = lambda: 0x0D
        radio.restart = Mock()
        radio.strobe = Mock()
        with contextlib.redirect_stderr(io.StringIO()):
            radio.setup(bridge.OOK, 315000000)
        self.assertEqual(regs[0x00], 0x6F)
        self.assertEqual(regs[0x0D], 0x0c)
        radio.pins.write_sw0.assert_called_once_with(0)
        # The original snapshot must survive switching modem profiles.
        radio.apply(bridge.RSSI, 315000000)
        self.assertEqual(regs[0x12], bridge.RSSI[0x12])
        radio.apply(bridge.OOK, 315000000)
        self.assertEqual(regs[0x12], bridge.OOK[0x12])
        radio.close()
        self.assertTrue(all(v == 0 for v in regs.values()))
        self.assertEqual(radio.pins.write_sw0.call_args.args, (1,))
        radio.spi.close.assert_called_once()

    def test_rssi_report(self):
        args = bridge.parse_args(["--rssi", "-f", "868.3M", "-F", "json"])
        self.assertEqual(args.mode, "rssi")
        report = bridge.rssi_report([-96, -94, -60], args.frequency)
        self.assertEqual(report["rssi_median_dBm"], -94)
        self.assertEqual(report["rssi_peak_dBm"], -60)
        self.assertEqual(report["sample_count"], 3)
        self.assertEqual(report["frequency_Hz"], 868300000)



class FskPulseTests(unittest.TestCase):
    def test_default_profile_is_verified_modem_settings(self):
        cfg = bridge.fsk_profile(bridge.parse_args(["--fsk-pulse"]))
        self.assertEqual(cfg, bridge.RSSI)
        rate, bw, dev = bridge.profile_values(cfg)
        self.assertAlmostEqual(rate, 17242.9, delta=30)
        self.assertAlmostEqual(bw, 270833.3, delta=1)
        self.assertAlmostEqual(dev, 41259.8, delta=1)

    def test_configurable_modem_fields(self):
        args = bridge.parse_args(["--fsk-pulse", "--fsk-rate", "10000",
                                 "--fsk-bandwidth", "200000", "--fsk-deviation", "25000"])
        rate, bw, dev = bridge.profile_values(bridge.fsk_profile(args))
        self.assertAlmostEqual(rate, 10000, delta=50)
        self.assertAlmostEqual(bw, 203125, delta=1)
        self.assertAlmostEqual(dev, 25000, delta=3000)
        self.assertEqual(args.fsk_threshold, -85)

    def test_pulse_stream_rate(self):
        args = bridge.parse_args(["--fsk-pulse", "-R", "190", "-F", "json"])
        cmd = bridge.rtl_decode_command(args)
        self.assertEqual(cmd[cmd.index("-s")+1], "1000000")
        self.assertIn("cu8:-", cmd)
        self.assertIn("190", cmd)

    def test_fsk_pair_conversion(self):
        edges = [(0, True), (58_000, False), (116_000, True),
                 (232_000, False), (290_000, True), (348_000, False)]
        self.assertEqual(bridge.fsk_pairs(edges), [(58, 58), (116, 58), (58, 0)])

    def test_fsk_file_format(self):
        result = bridge.fsk_block([(58, 58), (116, 0)], 433920000, 41260)
        self.assertEqual(result, ";fsk 2 pulses\n;freq1 433878740\n;freq2 433961260\n;centerfreq 433920000 Hz\n58 58\n116 0\n;end\n")

    def test_rssi_gate_and_preroll(self):
        gate = bridge.FskBurst(-85)
        # Noise just outside pretrigger, and packet starts just before RSSI threshold.
        self.assertIsNone(gate.feed([(0, True), (2_200_000, True)], 2_500_000, -100))
        self.assertIsNone(gate.feed([(3_000_000, False), (3_100_000, True)], 4_000_000, -70))
        self.assertIsNone(gate.feed([(4_500_000, False)], 5_000_000, -72))
        self.assertIsNone(gate.feed([(5_500_000, True)], 6_000_000, -100))
        result = gate.feed([(6_500_000, False)], 8_000_000, -100)
        edges, peak = result
        self.assertEqual(peak, -70)
        self.assertEqual(edges, [(2_200_000, True), (3_000_000, False),
                                 (3_100_000, True), (4_500_000, False), (5_500_000, True)])
        self.assertIsNone(gate.active)

    def test_rssi_gate_overrun_is_bounded(self):
        gate = bridge.FskBurst(-85)
        gate.feed([], 0, -60)
        gate.feed([(i, i % 2 == 1) for i in range(2400)], 4000, -60)
        self.assertIsNone(gate.active)
        self.assertTrue(gate.blocked)
        self.assertEqual(gate.dropped, 1)
        gate.feed([], 5000, -100)
        self.assertFalse(gate.blocked)

    def test_invalid_options(self):
        for argv in (["--fsk", "--fsk-rate", "10000"],
                     ["--fsk-pulse", "--fsk-threshold", "nan"],
                     ["--fsk-pulse", "--fsk-bandwidth", "900000"],
                     ["--fsk-pulse", "-M", "level"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                bridge.parse_args(argv)



class SyntheticIQTests(unittest.TestCase):
    def test_encoder_matches_slow_reference(self):
        pairs = [(56, 56), (112, 168), (56, 0)]
        phase = 0.0
        expected = bytearray([128, 128]) * bridge.IQ_GUARD_SAMPLES
        for mark, space in pairs:
            for direction, n in ((1, mark), (-1, space)):
                for _ in range(n):
                    phase += direction * 2 * math.pi * 40000 / 1000000
                    expected.extend((round(128 + 80 * math.cos(phase)),
                                     round(128 + 80 * math.sin(phase))))
        expected.extend(bytearray([128, 128]) * bridge.IQ_GUARD_SAMPLES)
        self.assertEqual(bridge.fsk_iq(pairs, pad_block=False), bytes(expected))

    def test_single_burst_fills_rtl_input_block(self):
        pairs = [(56, 56)] * 68
        bare = bridge.fsk_iq(pairs, pad_block=False)
        padded = bridge.fsk_iq(pairs)
        self.assertEqual(len(padded), 262144)
        self.assertEqual(padded[:len(bare)], bare)
        self.assertEqual(set(padded[len(bare):]), {128})

    def test_long_burst_is_multiple_blocks(self):
        result = bridge.fsk_iq([(400, 400)] * 500)
        self.assertEqual(len(result) % bridge.IQ_BLOCK_BYTES, 0)
        self.assertGreater(len(result), bridge.IQ_BLOCK_BYTES)

    def test_duration_bound(self):
        with self.assertRaises(ValueError):
            bridge.fsk_iq([(503000, 4000)])
        with self.assertRaises(ValueError):
            bridge.fsk_iq([(-1, 56)])


class PinSetupTests(unittest.TestCase):
    @patch.object(bridge, "pin_consumers", return_value={})
    @patch.object(bridge, "pin_modes", return_value={14: ("op", "hi"), 15: ("ip", "lo")})
    @patch.object(bridge.subprocess, "run")
    def test_prepared_pins_not_modified(self, run, modes, used):
        setup = bridge.PinSetup()
        setup.prepare()
        setup.restore()
        run.assert_not_called()

    @patch.object(bridge, "pin_consumers", return_value={})
    @patch.object(bridge, "pin_modes", side_effect=[
        {14: ("a5", "hi"), 15: ("a5", "lo")},
        {14: ("op", "hi"), 15: ("ip", "lo")},
        {14: ("op", "hi"), 15: ("ip", "lo")}])
    @patch.object(bridge, "uart_is_in_use", return_value=False)
    @patch.object(bridge.subprocess, "run")
    def test_auto_setup_and_restoration(self, run, uart, modes, used):
        setup = bridge.PinSetup()
        with contextlib.redirect_stderr(io.StringIO()):
            setup.prepare()
            setup.restore()
        commands = [c.args[0] for c in run.call_args_list]
        self.assertEqual(commands, [["pinctrl", "set", "15", "ip"],
                                   ["pinctrl", "set", "14", "op", "dh"],
                                   ["pinctrl", "set", "14", "a5"],
                                   ["pinctrl", "set", "15", "a5"]])

    @patch.object(bridge, "pin_consumers", return_value={15: "other"})
    @patch.object(bridge, "pin_modes", return_value={14: ("op", "hi"), 15: ("ip", "lo")})
    def test_busy_gpio_refused(self, modes, used):
        with self.assertRaises(RuntimeError):
            bridge.PinSetup().prepare()

    @patch.object(bridge, "pin_consumers", return_value={})
    @patch.object(bridge, "pin_modes", return_value={14: ("a5", "hi"), 15: ("a5", "lo")})
    @patch.object(bridge, "uart_is_in_use", return_value=True)
    def test_uart_in_use_refused(self, uart, modes, used):
        with self.assertRaises(RuntimeError):
            bridge.PinSetup().prepare()

    @patch.object(bridge, "pin_consumers", return_value={})
    @patch.object(bridge, "pin_modes", return_value={14: ("a5", "hi"), 15: ("a5", "lo")})
    def test_manual_mode_refused_unprepared(self, modes, used):
        with self.assertRaises(RuntimeError):
            bridge.PinSetup().prepare(automatic=False)


    @patch.object(bridge, "pin_consumers", return_value={})
    @patch.object(bridge, "pin_modes", return_value={14: ("op", "hi"), 15: ("ip", "lo")})
    @patch.object(bridge, "pinctrl_sw0", return_value=1)
    def test_both_lines_reserved_then_released(self, sw, modes, used):
        setup = bridge.PinSetup()
        line = SimpleNamespace(Direction=SimpleNamespace(INPUT="input", OUTPUT="output"),
                               Edge=SimpleNamespace(BOTH="both", NONE="none"),
                               Clock=SimpleNamespace(MONOTONIC="monotonic"),
                               Value=SimpleNamespace(ACTIVE=1, INACTIVE=0))
        gpio = SimpleNamespace(LineSettings=lambda **kw: kw, request_lines=Mock())
        with patch.dict(sys.modules, {"gpiod": gpio, "gpiod.line": line}), contextlib.redirect_stderr(io.StringIO()):
            setup.prepare()
            setup.reserve(True)
            settings = gpio.request_lines.call_args.kwargs
            self.assertEqual(set(settings["config"]), {14, 15})
            self.assertEqual(settings["config"][14]["direction"], "output")
            self.assertEqual(settings["config"][15]["edge_detection"], "both")
            req = setup.request
            req.get_value.return_value = 1
            self.assertEqual(setup.read_sw0(), 1)
            setup.write_sw0(0)
            req.set_value.assert_called_once_with(14, 0)
            setup.restore()
            setup.restore()
            req.release.assert_called_once()
            self.assertIsNone(setup.request)


class MixedTests(unittest.TestCase):
    def test_defaults_and_child_commands(self):
        a = bridge.parse_args(["--mixed", "-F", "json", "--fsk-threshold", "-75"])
        self.assertEqual((a.ook_dwell, a.fsk_dwell), (4, 4))
        self.assertEqual(a.fsk_threshold, -75)
        ook, fsk = bridge.copy(a), bridge.copy(a)
        ook.mode, fsk.mode = "ook", "fsk-pulse"
        self.assertIn("ook:-", bridge.rtl_decode_command(ook))
        self.assertIn("cu8:-", bridge.rtl_decode_command(fsk))

    def test_invalid_mixed_args(self):
        for cmd in (["--mixed", "--fsk-dwell", "0"],
                    ["--mixed", "--ook-dwell", "nan"],
                    ["--ook-dwell", "1"],
                    ["--mixed", "-F", "mqtt"]):
            with self.subTest(cmd=cmd), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                bridge.parse_args(cmd)

    def test_jitter_bounds(self):
        for _ in range(100):
            self.assertGreaterEqual(bridge.slot_end_time(4, 0), 3.6)
            self.assertLessEqual(bridge.slot_end_time(4, 0), 4.4)

    @patch.object(bridge, "discard_pending_edges")
    @patch.object(bridge, "FskCapture")
    @patch.object(bridge, "OokCapture")
    @patch.object(bridge, "slot_end_time", side_effect=lambda d, n: n+0.5)
    def test_mixed_switch_and_cleanup(self, slot, ook_type, fsk_type, drain):
        args = bridge.parse_args(["--mixed", "--ook-dwell", "0.5", "--fsk-dwell", "0.5"])
        radio = Mock()
        ook, fsk = ook_type.return_value, fsk_type.return_value
        fsk.config = bridge.RSSI
        now = [0.0]
        for cap in (ook, fsk):
            cap.busy.return_value = False
            cap.step.side_effect = lambda *_: now.__setitem__(0, now[0]+0.1)
        with patch.object(bridge.time, "monotonic", side_effect=lambda: now[0]), contextlib.redirect_stderr(io.StringIO()):
            bridge.receive_mixed(radio, args, lambda: now[0] >= 1.2)
        radio.setup.assert_called_once_with(bridge.OOK, args.frequency)
        self.assertEqual([c.args[0] for c in radio.apply.call_args_list], [bridge.RSSI, bridge.OOK])
        for cap in (ook, fsk):
            cap.open.assert_called_once()
            cap.close.assert_called_once()
            self.assertGreater(cap.step.call_count, 0)



if __name__ == "__main__":
    unittest.main()
