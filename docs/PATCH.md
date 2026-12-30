# How the patch works

The official 0.4.106 image is 11,488 bytes of ARM Cortex-M0 code, loaded at `0x2000`. It is not encrypted.

When iCUE is not in control, each frame does this:

1. clear a 27-byte colour buffer (9 zones × RGB);
2. draw the rainbow into it;
3. force zone 5 to `FF BB 99`;
4. send the buffer to the LED driver.

The patch removes steps 2 and 3, so the cleared buffer is sent and every zone is off:

| Address | File offset | Before | After | Effect |
|---|---|---|---|---|
| `0x2590` | `0x0590` | `1F D0` | `C0 46` | `nop`: zone 5 is no longer forced |
| `0x3AFA` | `0x1AFA` | `10 4D` | `17 E0` | branch past the rainbow |

The result does not depend on the brightness level. The path used when iCUE sends colours, the USB code and the update code are unchanged.

| Image | SHA-256 |
|---|---|
| Official | `51dcbcce3640a02cf4613050a0ea260c0ea162de251909a485b9f607bc56d503` |
| Patched | `7dd2ce1b9d8362708e3bb403734f5a9081b1ee9b93faebd7b881be2a849867bc` |

## Integrity checks

No signature or checksum was found in the image, apart from the usual NXP vector table checksum, which the patch does not affect. The bootloader is not part of the update file and was not analysed. On the tested stand, it accepted the patched image. Other bootloader versions may behave differently.
