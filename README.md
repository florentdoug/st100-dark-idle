<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
    <img src="docs/logo-light.svg" alt="st100-dark-idle" width="460">
  </picture>
</p>

<h3 align="center">Your headset stand, dark when it should be.</h3>

<p align="center">
  Keeps the Corsair ST100 RGB dark when iCUE is not driving it.<br>
  No rainbow during sleep, nothing running in the background.
</p>

<p align="center">
  <a href="https://github.com/florentdoug/st100-dark-idle/releases/latest"><img src="https://img.shields.io/github/v/release/florentdoug/st100-dark-idle?label=version&color=2e6b5f" alt="Latest version"></a>
  <a href="https://github.com/florentdoug/st100-dark-idle/releases"><img src="https://img.shields.io/github/downloads/florentdoug/st100-dark-idle/total?label=downloads&color=2e6b5f" alt="Downloads"></a>
  <img src="https://img.shields.io/badge/firmware-0.4.106-2e6b5f" alt="Firmware 0.4.106">
  <img src="https://img.shields.io/badge/python-3.9%2B-2e6b5f" alt="Python 3.9 or later">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2e6b5f" alt="MIT license"></a>
</p>

<p align="center">
  <b>English</b> · <a href="#résumé-en-français">Français</a>
</p>

<p align="center">
  <a href="https://github.com/florentdoug/st100-dark-idle/releases/latest/download/st100-dark-idle.py"><img src="docs/download-tool.svg" alt="Download st100-dark-idle" height="56"></a>
</p>

<p align="center">
  <a href="https://ko-fi.com/florentdoug"><img src="docs/kofi-en.svg" alt="Buy me a coffee on Ko-fi" height="56"></a>
</p>

<p align="center">
  <a href="docs/PATCH.md"><b>How the patch works</b></a> · <a href="docs/PROTOCOL.md">USB protocol</a> · <a href="https://github.com/florentdoug/st100-dark-idle/releases">All versions</a>
</p>

<table>
  <tr><th width="50%">iCUE closed, original firmware</th><th width="50%">iCUE closed, patched</th></tr>
  <tr>
    <td><img src="docs/before.svg" alt="Illustration: rainbow base and lit logo"></td>
    <td><img src="docs/after.svg" alt="Illustration: base and logo off"></td>
  </tr>
</table>

> [!WARNING]
> **This can permanently break your stand's lighting.** It has been tested on **one** ST100, with firmware 0.4.106. If the LED controller stops responding after flashing, no recovery method is known. It may void your warranty. Use it at your own risk.
>
> This is an unofficial project, not affiliated with or endorsed by Corsair. Corsair and iCUE are trademarks of their owner. Rules on reverse engineering and modified firmware vary by country, so check what applies to you.

## What it does

The ST100 has no "Hardware Lighting" option in iCUE: its firmware has nowhere to store a colour. This project documents its USB protocol and provides a 4-byte firmware patch, so the stand is:

- controlled by iCUE as usual while iCUE is running;
- off when iCUE is closed, when the PC sleeps, and before iCUE starts.

Nothing has to run in the background.

## Without flashing

The stand stores one lighting setting: a brightness level from 0 to 3. Level 0 keeps it dark when it is plugged in without iCUE:

```
python st100-dark-idle.py brightness 0
```

Limits: the rainbow still comes back when you quit iCUE, and it did during sleep on the tested PC. The stand can also stay dark with iCUE set to 100% brightness; 66% worked. `python st100-dark-idle.py brightness 3` restores the factory level.

## With the patch

You need Windows, Python 3.9 or later, and an ST100 with firmware 0.4.106.

1. Get `ST100RGB.zip` from [Corsair's server](https://www3.corsair.com/software/CUE_V3/ST100RGB.zip). This repository does not contain any Corsair firmware, and the tool rejects any file other than the tested one.
2. Check your stand:
   ```
   python st100-dark-idle.py info
   ```
3. In iCUE, force a firmware update of the ST100. This confirms that the official update works on your stand before you try anything else.
4. Create the patched file. This step does not touch the stand:
   ```
   python st100-dark-idle.py patch ST100RGB.zip st100-patched.bin
   ```
5. Quit iCUE from its tray icon, then:
   ```
   python st100-dark-idle.py flash st100-patched.bin
   ```
   The tool copies the file to a spare area of the stand's memory, reads it all back, and asks you to type `FLASH` before activating it. Do not unplug the stand or let the PC sleep.
6. If you had stored brightness 0, restore the factory level with `python st100-dark-idle.py brightness 3`.

To confirm that the patch is active, keep iCUE closed and run `python st100-dark-idle.py brightness 3 --live`. The stand must stay dark. The version number does not change.

## Going back

Force a firmware update of the ST100 in iCUE. This was tested from the official firmware, **not yet from the patched one**. `python st100-dark-idle.py flash ST100RGB.zip` should also work, but has not been tested on hardware.

Any firmware update made by iCUE removes the patch.

## What has been tested

| | Status |
|---|---|
| Patched firmware on one ST100: iCUE open, iCUE closed, replug, sleep | Works |
| `info` and `check` on hardware | Works |
| `flash` in this tool | Tested on a simulated stand only. The stand above was flashed with earlier scripts that send the same commands |
| Other firmware versions | Refused by the tool |

Run the tests with `python -m unittest discover -s tests`.

## Documentation

- [USB protocol](docs/PROTOCOL.md)
- [How the patch works](docs/PATCH.md)

## Credits

[ckb-next](https://github.com/ckb-next/ckb-next) documents the Corsair protocol family used by the ST100. No ckb-next code is included here.

## Support

If this project helped you, you can buy me a coffee. Thank you!

<a href="https://ko-fi.com/florentdoug"><img src="docs/kofi-en.svg" alt="Buy me a coffee on Ko-fi" height="56"></a>

## Résumé en français

Ce projet garde le socle Corsair ST100 RGB **éteint quand iCUE ne le pilote pas**, au lieu d'afficher l'arc-en-ciel intégré : iCUE fermé, PC en veille, ou avant le lancement d'iCUE. Rien ne tourne en arrière-plan.

- **Sans flash** : `python st100-dark-idle.py brightness 0` éteint le socle au branchement, mais l'arc-en-ciel revient quand on quitte iCUE.
- **Avec le correctif** : 4 octets du firmware officiel 0.4.106 sont modifiés. Le firmware de Corsair n'est pas fourni ici.

**Attention : cela peut mettre l'éclairage définitivement en panne.** Testé sur un seul socle. Aucune méthode de secours n'est connue si le contrôleur LED ne répond plus. Projet non officiel, sans lien avec Corsair.

Si ce projet vous a aidé :

<a href="https://ko-fi.com/florentdoug"><img src="docs/kofi-fr.svg" alt="Offrez-moi un café sur Ko-fi" height="56"></a>
