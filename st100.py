#!/usr/bin/env python3
"""Make the Corsair ST100 RGB headset stand stay dark when iCUE is not driving it.

Windows only, Python 3.9+, no dependencies. Unofficial, not affiliated with Corsair.
Flashing modified firmware can permanently break the stand's lighting. Read README.md first.
"""
import argparse
import ctypes
import hashlib
import queue
import struct
import subprocess
import sys
import threading
import time
import zipfile

VID, PID = 0x1B1C, 0x0A34
SUPPORTED = (VID, PID, 4, 106)  # vendor, product, revision, build = firmware 0.4.106

OFFICIAL_SHA256 = "51dcbcce3640a02cf4613050a0ea260c0ea162de251909a485b9f607bc56d503"
PATCHED_SHA256 = "7dd2ce1b9d8362708e3bb403734f5a9081b1ee9b93faebd7b881be2a849867bc"

IMAGE_BASE = 0x2000
# (address, original halfword, new halfword)
PATCHES = (
    (0x2590, 0xD01F, 0x46C0),  # nop: do not force zone 5 to a fixed colour
    (0x3AFA, 0x4D10, 0xE017),  # branch: skip the rainbow, keep the cleared buffer
)

PAGE = 256
STAGING_PAGES = 112  # 0x7000 bytes
CHUNKS = (60, 60, 60, 60, 16)


class St100Error(Exception):
    pass


# --- firmware files ---------------------------------------------------------

def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_firmware(path):
    """Read a .bin, or the single .bin inside Corsair's .zip."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".bin")]
            if len(names) != 1:
                raise St100Error("expected exactly one .bin in the archive")
            return z.read(names[0])
    with open(path, "rb") as f:
        return f.read()


def apply_patch(official):
    if sha256(official) != OFFICIAL_SHA256:
        raise St100Error("this is not the official ST100 firmware 0.4.106 (SHA-256 mismatch)")
    out = bytearray(official)
    for address, old, new in PATCHES:
        offset = address - IMAGE_BASE
        if struct.unpack_from("<H", out, offset)[0] != old:
            raise St100Error(f"unexpected code at 0x{address:04X}")
        struct.pack_into("<H", out, offset, new)
    if sha256(out) != PATCHED_SHA256:
        raise St100Error("patched image does not match the tested image")
    return bytes(out)


# --- USB transport ----------------------------------------------------------

class WindowsHid:
    """64-byte HID reports through two handles: one to write, one blocked in a reader thread."""

    def __init__(self, path):
        from ctypes import wintypes as w
        self._w = w
        k = self._k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = w.HANDLE
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p,
                                  w.DWORD, w.DWORD, w.HANDLE]
        for f in (k.ReadFile, k.WriteFile):
            f.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD,
                          ctypes.POINTER(w.DWORD), ctypes.c_void_p]
        self._out, self._in = self._open(path), self._open(path)
        self._queue = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()

    def _open(self, path):
        handle = self._k.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)
        if handle in (None, self._w.HANDLE(-1).value):
            raise OSError(ctypes.get_last_error(), "cannot open the ST100 LED controller")
        return handle

    def _reader(self):
        while True:
            buf, n = ctypes.create_string_buffer(65), self._w.DWORD()
            if not self._k.ReadFile(self._in, buf, 65, ctypes.byref(n), None):
                return
            self._queue.put(buf.raw[1:65])

    def write(self, report):
        buf = ctypes.create_string_buffer(b"\0" + report.ljust(64, b"\0"), 65)
        n = self._w.DWORD()
        if not self._k.WriteFile(self._out, buf, 65, ctypes.byref(n), None):
            raise OSError(ctypes.get_last_error(), "write failed")

    def read(self, timeout):
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def drain(self):
        while not self._queue.empty():
            self._queue.get()


def open_device():
    """Try every known instance: the registry also lists ports the stand is no longer on."""
    import winreg
    key_name = rf"SYSTEM\CurrentControlSet\Enum\HID\VID_{VID:04X}&PID_{PID:04X}"
    found = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_name) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                path = (rf"\\?\hid#vid_{VID:04x}&pid_{PID:04x}#{winreg.EnumKey(key, i)}"
                        "#{4d1e55b2-f16f-11cf-88cb-001111000030}")
                try:
                    found.append(WindowsHid(path))
                except OSError:
                    pass
    except FileNotFoundError:
        pass
    if len(found) != 1:
        raise St100Error(f"expected exactly one connected ST100, found {len(found)}")
    return St100(found[0])


# --- device -----------------------------------------------------------------

class St100:
    def __init__(self, hid):
        self.hid = hid

    def _ask(self, *request):
        self.hid.drain()
        self.hid.write(bytes(request))
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            reply = self.hid.read(0.3)
            if reply and reply[:2] == bytes(request[:2]):
                return reply
        raise St100Error("no reply to " + bytes(request[:3]).hex(" "))

    def version(self):
        ident, build = self._ask(0x0E, 0x01), self._ask(0x0E, 0x05)
        vendor, product = struct.unpack_from("<HH", ident, 12)
        return (vendor, product, struct.unpack_from("<H", ident, 8)[0],
                struct.unpack_from("<H", build, 4)[0])

    def require_supported(self):
        v = self.version()
        if v != SUPPORTED:
            raise St100Error(f"unsupported device or firmware {v}, nothing was written")

    def set_brightness(self, level, live):
        self.require_supported()
        if level not in range(4):
            raise St100Error("brightness must be 0 to 3")
        self.hid.write(bytes((0x07, 0x05, 0x02, 0x00 if live else 0xF0, level)))
        time.sleep(0.5)  # the main loop stores the value

    def _wait_ready(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            state = self._ask(0x0E, 0x0E, 0xF0)[4]
            if state == 1:
                return
            if state == 0xFF:
                raise St100Error("the stand reports a flash error")
            time.sleep(0.02)
        raise St100Error("the stand stayed busy")

    def _read_ram_buffer(self):
        return b"".join(self._ask(0xFF, i)[4:4 + n] for i, n in enumerate(CHUNKS, 1))

    def read_staging_page(self, page):
        if page not in range(STAGING_PAGES):
            raise St100Error("page out of range")
        # The size must stay 0x0100: the firmware does not check it against its buffer.
        position = page * PAGE + 1
        self.hid.write(bytes((0x0E, 0x0D, 0xF0, 0, 0x00, 0x01, position & 0xFF, position >> 8)))
        return self._read_ram_buffer()

    def read_staging(self):
        return b"".join(self.read_staging_page(p) for p in range(STAGING_PAGES))

    def stage(self, image, log=print):
        """Copy a known image to the staging area and verify it. The active firmware is untouched."""
        if sha256(image) not in (OFFICIAL_SHA256, PATCHED_SHA256):
            raise St100Error("refusing an unknown image")
        self.require_supported()
        self._wait_ready()
        padded = image + b"\xFF" * (-len(image) % PAGE)
        expected = padded.ljust(STAGING_PAGES * PAGE, b"\xFF")
        log("Erasing the staging area...")
        self.hid.write(bytes((0x07, 0x0C, 0xF0, 0x01)))
        time.sleep(3)
        self._wait_ready()
        log("Writing...")
        for number in range(1, len(padded) // PAGE + 1):
            page = padded[(number - 1) * PAGE:number * PAGE]
            offset = 0
            for i, n in enumerate(CHUNKS, 1):
                self.hid.write(bytes((0x7F, i, n, 0)) + page[offset:offset + n])
                offset += n
            if self._read_ram_buffer() != page:
                raise St100Error(f"page {number}: transfer error, stopped before writing it")
            self.hid.write(bytes((0x07, 0x0D, 0xF0, 0, 0, 0, number & 0xFF, number >> 8)))
            self._wait_ready()
        log("Verifying...")
        if self.read_staging() != expected:
            raise St100Error("verification failed, do not activate")

    def activate(self, image):
        """Point of no return: reboot into the staged image."""
        if sha256(image) not in (OFFICIAL_SHA256, PATCHED_SHA256):
            raise St100Error("refusing an unknown image")
        if self.read_staging()[:len(image)] != image:
            raise St100Error("the staging area does not hold this image, nothing activated")
        self.hid.write(bytes((0x07, 0x02, 0xF0)))


# --- command line -----------------------------------------------------------

def require_icue_closed():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq iCUE.exe", "/NH"],
                         capture_output=True, text=True, errors="replace", check=True).stdout
    if "icue.exe" in out.lower():
        raise St100Error("iCUE is running: quit it from the tray icon first")


def cmd_info(args):
    device = open_device()
    vendor, product, revision, build = version = device.version()
    print(f"ST100 LED controller {vendor:04X}:{product:04X}, firmware 0.{revision}.{build}"
          f" ({'supported' if version == SUPPORTED else 'NOT supported'})")
    print("The patched firmware reports the same version as the official one.")


def cmd_brightness(args):
    open_device().set_brightness(args.level, args.live)
    print(f"Brightness {args.level} sent ({'live only' if args.live else 'stored'}).")


def cmd_patch(args):
    patched = apply_patch(load_firmware(args.official))
    with open(args.output, "xb") as f:
        f.write(patched)
    print(f"Wrote {args.output}\nSHA-256 {PATCHED_SHA256}")


def cmd_check(args):
    image = load_firmware(args.firmware)
    same = open_device().read_staging()[:len(image)] == image
    print("The staging area " + ("holds this image." if same else "does NOT hold this image."))
    return 0 if same else 1


def cmd_flash(args):
    image = load_firmware(args.firmware)
    kind = {OFFICIAL_SHA256: "OFFICIAL", PATCHED_SHA256: "PATCHED"}.get(sha256(image))
    if kind is None:
        raise St100Error("unknown firmware file: only the official and the patched 0.4.106 are accepted")
    require_icue_closed()
    device = open_device()
    device.stage(image)
    print(f"\nThe {kind} firmware is staged and verified. The active firmware has not changed.")
    print("Activating it can permanently break the stand's lighting. No recovery method is known")
    print("if the LED controller stops responding. Do not unplug the stand or let the PC sleep.")
    if input("Type FLASH to activate, anything else to stop: ") != "FLASH":
        print("Stopped. Nothing was activated.")
        return 1
    require_icue_closed()
    device.activate(image)
    time.sleep(2)
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        try:
            if open_device().version() == SUPPORTED:
                print("The stand is back and responding.")
                return 0
        except (OSError, St100Error):
            pass
        time.sleep(1)
    raise St100Error("the stand has not come back yet: wait a minute, replug it, then run 'info'")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("info", help="show the firmware version").set_defaults(run=cmd_info)
    s = sub.add_parser("brightness", help="set the stand's own brightness level (no flashing)")
    s.add_argument("level", type=int, choices=range(4))
    s.add_argument("--live", action="store_true", help="do not store it")
    s.set_defaults(run=cmd_brightness)
    s = sub.add_parser("patch", help="create the patched image from Corsair's file (offline)")
    s.add_argument("official", help="Corsair's ST100RGB.zip, or the .bin inside it")
    s.add_argument("output")
    s.set_defaults(run=cmd_patch)
    s = sub.add_parser("check", help="compare the staging area with a file (read only)")
    s.add_argument("firmware")
    s.set_defaults(run=cmd_check)
    s = sub.add_parser("flash", help="stage, verify, then ask before activating")
    s.add_argument("firmware")
    s.set_defaults(run=cmd_flash)
    args = p.parse_args(argv)
    try:
        return args.run(args) or 0
    except (St100Error, OSError, zipfile.BadZipFile) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
