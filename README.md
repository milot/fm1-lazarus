# FM-1 Lazarus

A guided recovery for an M-VAVE FM-1 that stays black after an interrupted firmware update.

**This Python program only guides you through the process.** It is a wrapper around the Flipper Zero app in [`flipper-fm1-recovery/`](flipper-fm1-recovery/) (by [merthsoft](https://github.com/merthsoft/flipper-fm1-recovery)). It builds the app, copies it to your Flipper, and walks you through each step. For the backup and the write, it runs the existing tool [`fm1_rescue.py`](https://github.com/hugelton/felucca-bsp). It does not contain its own recovery method.

> **Unofficial. Use it at your own risk.** Not affiliated with M-VAVE.

## When to use it

Use this script when **all** of these are true:

- The FM-1 shows no screen and no lit keys.
- Your computer sees **no USB device** from it. It does not show `FM-1`, `Felucca Update` or `WL80UBOOT`.
- You tried two or more USB **data** cables, and both positions of the power switch.

Do **not** use it if the computer sees your FM-1 on USB:

| USB shows | Meaning | What to do |
|---|---|---|
| `Felucca Update` (1209:0002) | The update loader waits. | Run your firmware installer again. It finishes the update. |
| `FM-1` (1209:0001) | The unit runs. | Use your installer, or M-Flasher. |
| `WL80UBOOT` (4C4A:8057) | The unit is in ROM mode already. | Run the script. It skips the Flipper steps. |

## What you need

- A **Flipper Zero** with **Momentum** firmware (tested: `mntm-012`)
- One **USB-C to USB-C data cable**
- A computer with **macOS or Linux**, Python 3.9 or newer, and `sudo`
- Internet access (the script downloads its tools)
- A charged FM-1, and a Flipper charged to at least 50%

Windows is not supported by this script. For Windows, use the tools in [merthsoft/flipper-fm1-recovery](https://github.com/merthsoft/flipper-fm1-recovery).

No Flipper? Other hardware sends the same signal:

- Seeed XIAO RP2040 with [FM-1 Transporter](https://github.com/kurogedelic/FM-1-transporter)
- A second working FM-1 or SMK-37 with [M-Unbricker](https://github.com/jvitkauskas/m-unbricker)

## How to run it

Open a normal terminal window. `sudo` must be able to ask for your password.

```sh
python3 fm1_lazarus.py
```

The script guides you through 6 steps:

| # | Step | What happens |
|---|---|---|
| 1 | **Check your set-up** | Checks your system and what the USB bus shows. |
| 2 | **Get the tools** | Downloads 5 files. Each is checked against a fixed SHA-256. A wrong hash stops the script. |
| 3 | **Prepare the Flipper** | Builds the FM1 Recovery app for your Flipper firmware and copies it to the Flipper. |
| 4 | **Send the key** | You follow short steps on the Flipper. It sends the chip's "USB key". This forces the chip's own ROM download mode. It works even when the flash holds bad data. |
| 5 | **Back up and restore** | Saves a full backup of the flash. Then it **asks** before it writes. Type `yes` to write stock firmware. |
| 6 | **Check the result** | A recovery counts only if the FM-1 shows its screen **and** reports its firmware identity. |

Other commands:

```sh
python3 fm1_lazarus.py doctor     # read-only check of your set-up
python3 fm1_lazarus.py verify     # ask a running FM-1 for its identity
python3 fm1_lazarus.py credits    # who made the tools this script uses
python3 fm1_lazarus.py --force    # go on although the FM-1 shows on USB
```

## What it writes

- Only the app area of the FM-1 flash (`0x4000` to `0x93000`).
- Only after a full backup, and only after you type `yes`.
- Only the sectors that differ. Each sector is read back and checked.
- It never writes the boot head (below `0x4000`) or your data area.
- It refuses to write if the chip, the flash type, or the boot head is unknown. Do not try to bypass this.

The firmware it writes is M-VAVE's **stock firmware** (V15 or V16). The script picks the one that matches your boot head. Custom firmware (for example HYP-1 or THEORY-1) is replaced. Install it again afterwards with its own installer.

## Your backup

| Folder | Content |
|---|---|
| `~/fm1-lazarus-backups/` | Your flash backups |
| `~/.fm1-lazarus/` | Work files. Delete this folder to start clean. |

- **Keep** the backup. It holds your projects, sounds and settings.
- **Do not** put it in a public place. Do not upload it to GitHub.
- Stock firmware can show projects from a custom firmware in the wrong way. Do not save new projects until you decide what to do.

## If something goes wrong

| Problem | Action |
|---|---|
| The Flipper says "External USB power detected" | Unplug the Flipper from every cable. It must run on its battery. Make sure `5V on GPIO` is **OFF**. |
| The pin check does not show `H3 L0` | Stop. The pins are not free. Disconnect all cables from the Flipper and try again. |
| The computer finds nothing after the Flipper step | Do the Flipper steps again. Charge the FM-1 first. Try a different cable. The Flipper saves trace files on its SD card in `/ext/apps_data/fm1_boot_key/`. |
| The tool refuses to write | It protects you. Keep the backup and ask for help. Include the full output of the script. |
| A write stopped half-way | The ROM mode is still there. Run the script again. |
| After the write, USB shows `Felucca Update` | The unit is alive. Run your firmware installer to finish the update. |
| The FM-1 stays black | Run the script again. If it still fails, the cause can be hardware (battery, power path). [Contact M-VAVE support](https://www.m-vave.com/contact). |

## Known limits

- The same steps and tools recovered one real FM-1 **by hand** (a Mac, Momentum `mntm-012`, flash type `B36014`). The script itself has **not yet run end to end** on a real unit. Steps 1 to 3 are tested. Steps 4 to 6 use the same commands as the manual recovery.
- Linux and other Flipper firmwares are untested.
- The Flipper app builds on your machine for your Flipper firmware. For a firmware other than Momentum, give the SDK with `--sdk-url`. This is untested.
- The script does not clear an old update record in the flash. In the manual recovery, the unit started the stock firmware without help.

## Repository

```
fm1_lazarus.py             the guided script
flipper-fm1-recovery/      the Flipper Zero app source (unchanged, see SOURCE.txt)
```

## Credits

This script only guides you. Other people made the tools.

| Author | Work | License |
|---|---|---|
| [merthsoft](https://github.com/merthsoft/flipper-fm1-recovery) | FM1 Recovery, the Flipper Zero app. Its source is in `flipper-fm1-recovery/`, unchanged. | Unlicense |
| Charles Vestal, [hugelton](https://github.com/hugelton/felucca-bsp) | `fm1_rescue.py`, the backup and restore tool. Downloaded at run time. | MPL-2.0 |
| [Leo Kuroshita (kurogedelic)](https://github.com/kurogedelic/FM-1-transporter) | FM-1 Transporter: the ROM key, the protocol and the write policy | MIT |
| [Charles Vestal](https://github.com/charlesvestal/fm1-base) | `fm1-base`: the installer used to read the identity. Downloaded at run time. | MPL-2.0 |
| [Andrey Grigoryev (kagaimiq)](https://github.com/kagaimiq/jl-uboot-tool) | `jl-uboot-tool` and the RAM flash loader | MIT |
| M-VAVE | The FM-1 and its stock firmware | n/a |

## License

`fm1_lazarus.py` is released into the public domain under the [Unlicense](LICENSE), like the repository. The files in `flipper-fm1-recovery/` are also under the Unlicense (by merthsoft, with their own `LICENSE` file). The downloaded tools keep their own licenses (MPL-2.0 and MIT, see Credits).

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND. You are responsible for your device.
