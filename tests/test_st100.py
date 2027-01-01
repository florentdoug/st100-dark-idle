"""Offline tests against a simulated stand. No hardware and no Corsair file needed.

Set ST100_OFFICIAL_FW to Corsair's ST100RGB.zip to also test the real patch.
"""
import importlib
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
st100 = importlib.import_module("st100-dark-idle")

IMAGE = bytes(range(256)) * 5 + b"tail"  # last page is partial


class FakeStand:
    def __init__(self, build=106):
        self.build, self.ram = build, bytearray(256)
        self.flash = bytearray(b"\x00" * 0x7000)
        self.sent, self.replies, self.corrupt_ram, self.corrupt_flash = [], [], False, False

    def drain(self):
        self.replies.clear()

    def read(self, timeout):
        return self.replies.pop(0) if self.replies else None

    def write(self, report):
        r = report.ljust(64, b"\0")
        assert len(r) == 64
        self.sent.append(r)
        out = bytearray(r)
        if r[0] == 0x0E and r[1] == 0x01:
            out[8:16] = bytes((4, 0, 4, 0, 0x1C, 0x1B, 0x34, 0x0A))
        elif r[0] == 0x0E and r[1] == 0x05:
            out[4:6] = self.build.to_bytes(2, "little")
        elif r[:3] == b"\x0E\x0E\xF0":
            out[4] = 1
        elif r[:3] == b"\x0E\x0D\xF0":
            size, pos = int.from_bytes(r[4:6], "little"), int.from_bytes(r[6:8], "little") - 1
            assert size == 256, "a larger size would overflow the device buffer"
            self.ram[:] = self.flash[pos:pos + 256]
            return
        elif r[0] == 0xFF:
            n, start = (60 if r[1] < 5 else 16), (r[1] - 1) * 60
            out[4:4 + n] = self.ram[start:start + n]
        elif r[0] == 0x7F:
            n, start = (60 if r[1] < 5 else 16), (r[1] - 1) * 60
            self.ram[start:start + n] = r[4:4 + n]
            if self.corrupt_ram:
                self.ram[0] ^= 1
            return
        elif r[:4] == b"\x07\x0C\xF0\x01":
            self.flash[:] = b"\xFF" * 0x7000
            return
        elif r[:3] == b"\x07\x0D\xF0":
            pos = (int.from_bytes(r[6:8], "little") - 1) * 256
            assert self.flash[pos:pos + 256] == b"\xFF" * 256, "page not erased"
            self.flash[pos:pos + 256] = self.ram
            if self.corrupt_flash:
                self.flash[pos] ^= 1
            return
        else:
            return
        self.replies.append(bytes(out))

    def sent_prefix(self, prefix):
        return [r for r in self.sent if r.startswith(prefix)]


class DeviceTests(unittest.TestCase):
    def setUp(self):
        for patch in (mock.patch.object(st100.time, "sleep"),
                      mock.patch.object(st100, "PATCHED_SHA256", st100.sha256(IMAGE))):
            patch.start()
            self.addCleanup(patch.stop)
        self.stand = FakeStand()
        self.dev = st100.St100(self.stand)

    def stage(self):
        self.dev.stage(IMAGE, log=lambda *_: None)

    def test_version(self):
        self.assertEqual(self.dev.version(), st100.SUPPORTED)

    def test_stage_writes_exact_image_and_never_activates(self):
        self.stage()
        self.assertEqual(bytes(self.stand.flash), IMAGE.ljust(0x7000, b"\xFF"))
        self.assertEqual(self.stand.sent_prefix(b"\x07\x02"), [])

    def test_activate_after_stage(self):
        self.stage()
        self.dev.activate(IMAGE)
        self.assertEqual(len(self.stand.sent_prefix(b"\x07\x02\xF0")), 1)

    def test_activate_refused_when_staging_differs(self):
        self.stage()
        self.stand.flash[700] ^= 1
        with self.assertRaises(st100.St100Error):
            self.dev.activate(IMAGE)
        self.assertEqual(self.stand.sent_prefix(b"\x07\x02"), [])

    def test_unknown_image_refused_before_any_write(self):
        for action in (self.dev.stage, self.dev.activate):
            with self.assertRaises(st100.St100Error):
                action(IMAGE + b"x")
        self.assertEqual(self.stand.sent, [])

    def test_other_firmware_version_is_never_written(self):
        self.stand.build = 107
        for action in (self.stage, lambda: self.dev.set_brightness(0, False)):
            with self.assertRaises(st100.St100Error):
                action()
        self.assertEqual(self.stand.sent_prefix(b"\x07"), [])

    def test_transfer_error_stops_before_flash_write(self):
        self.stand.corrupt_ram = True
        with self.assertRaises(st100.St100Error):
            self.stage()
        self.assertEqual(self.stand.sent_prefix(b"\x07\x0D"), [])

    def test_flash_error_is_detected(self):
        self.stand.corrupt_flash = True
        with self.assertRaises(st100.St100Error):
            self.stage()

    def test_brightness_packets(self):
        self.dev.set_brightness(2, live=False)
        self.dev.set_brightness(3, live=True)
        self.assertEqual([r[:5] for r in self.stand.sent_prefix(b"\x07")],
                         [b"\x07\x05\x02\xF0\x02", b"\x07\x05\x02\x00\x03"])

    def flash_command(self, answer):
        with mock.patch.object(st100, "load_firmware", return_value=IMAGE), \
                mock.patch.object(st100, "open_device", return_value=self.dev), \
                mock.patch.object(st100, "require_icue_closed"), \
                mock.patch("builtins.input", return_value=answer), mock.patch("builtins.print"):
            return st100.main(["flash", "x.bin"])

    def test_flash_command_needs_confirmation(self):
        self.assertEqual(self.flash_command("yes"), 1)
        self.assertEqual(self.stand.sent_prefix(b"\x07\x02"), [])

    def test_flash_command_confirmed(self):
        self.assertEqual(self.flash_command("FLASH"), 0)
        self.assertEqual(len(self.stand.sent_prefix(b"\x07\x02\xF0")), 1)


class PatchTests(unittest.TestCase):
    def test_unknown_file_refused(self):
        with self.assertRaises(st100.St100Error):
            st100.apply_patch(b"\0" * 11488)

    @unittest.skipUnless(os.environ.get("ST100_OFFICIAL_FW"), "ST100_OFFICIAL_FW not set")
    def test_real_patch(self):
        official = st100.load_firmware(os.environ["ST100_OFFICIAL_FW"])
        patched = st100.apply_patch(official)
        self.assertEqual(st100.sha256(patched), st100.PATCHED_SHA256)
        self.assertEqual(sum(a != b for a, b in zip(official, patched)), 4)


if __name__ == "__main__":
    unittest.main()
