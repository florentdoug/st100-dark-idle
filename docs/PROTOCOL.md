# ST100 USB protocol

Notes for firmware 0.4.106. "Seen on hardware" means the command was sent to a real stand. "From code" means it was only read in the firmware.

## Devices

The stand appears as three USB devices, vendor `1B1C`:

| Product | Role |
|---|---|
| `0A34` | LED controller (this document) |
| `0A32` | Audio |
| `0A36` | USB hub |

The LED controller uses 64-byte HID reports without a report ID. Windows adds a leading zero byte, which makes 65. Values are little-endian. Unused bytes are zero.

## Lighting

| Bytes | Effect | Status |
|---|---|---|
| `07 04 01` | Hardware mode: built-in effect | From code |
| `07 04 02` | Software mode: colours sent by the PC | From code |
| `07 22 09 00` + 9 × `RR GG BB` | Set the 9 zones, in software mode | From code |
| `07 05 02 00 NN` | Live brightness, 0 to 3 | Seen on hardware |
| `07 05 02 F0 NN` | Stored brightness, 0 to 3 (factory: 3) | Seen on hardware |

The stored level is read when the stand is plugged in. It is not read again when iCUE hands control back, which is why the rainbow returns at that moment.

## Reading

| Bytes | Reply |
|---|---|
| `0E 01` | Bytes 8-9: revision. 10-11: bootloader version. 12-13: vendor. 14-15: product |
| `0E 05` | Bytes 4-5: build number (106) |

## Persistent storage

The firmware uses three EEPROM bytes: an "initialised" marker, a boot mode, and the brightness level. None of them holds a colour. No command to read the stored brightness was found.

## Firmware update

An update is first copied to a staging area at `0x9000`, 0x7000 bytes long. The active firmware starts at `0x2000`.

| Bytes | Effect |
|---|---|
| `07 0C F0 01` | Erase the staging area |
| `7F II LL 00` + data | Fill the 256-byte RAM buffer. `II` is 1 to 5: four chunks of 60 bytes, then one of 16 |
| `FF II` | Read a chunk of the RAM buffer, from byte 4 |
| `07 0D F0 00 00 00 PP PP` | Write the buffer to staging page `PP`, counted from 1 |
| `0E 0D F0 00 00 01 OO OO` | Copy 256 staging bytes to the buffer. `OO` is the byte offset + 1. No reply: read it with `FF` |
| `0E 0E F0` | Byte 4: 1 ready, 2 busy, FF error |
| `07 02 F0` | **Reboot and install the staged firmware** |

All of these were seen on hardware.

> [!CAUTION]
> - In `0E 0D`, bytes 4-5 are the size. The firmware does not check it against its buffer, so always use `00 01` (256).
> - Do not send `07 02 AA`: it reboots into the bootloader, and the way back is not documented here.
> - Do not send commands at random.
