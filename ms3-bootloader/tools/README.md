# ms3boot — downloader / recovery tool

`ms3boot.py` is a host-side tool that talks to the `ms3-bootloader` serial boot
monitor over a serial port to **recover a bricked MS3** — erase the application
and reprogram it from an S19 image, then verify.

It is original code written against [../docs/PROTOCOL.md](../docs/PROTOCOL.md)
and shares no proprietary code.

## When it can (and cannot) help

| Situation | Fix |
|-----------|-----|
| Bad/corrupt **application**, boot monitor still alive, board can enter the loader | ✅ `ms3boot.py write` (this tool) |
| Boot **monitor** itself is gone/corrupt, or the chip is **secured/blank** | ❌ use **BDM** — see [../COMPILE.md](../COMPILE.md) |
| Processor is **physically dead** | ❌ hardware repair / MCU replacement |

The monitor cannot reprogram its *own* block over serial, so this tool recovers
the **application**, not the monitor. A new monitor goes in over BDM.

## Requirements

- Python 3.8+
- [`pyserial`](https://pypi.org/project/pyserial/): `pip install -r requirements.txt`

## Getting the board into the loader

Fit the **boot jumper** (pulls PE3 low) and power up. With the jumper fitted the
monitor always stays in the serial loader instead of launching the (broken) app.

## Usage

```sh
# 1) Confirm the monitor is alive and see its version:
python ms3boot.py -p COM5 probe

# 2) Back up what's there first (always do this before erasing):
python ms3boot.py -p COM5 read --start 0x7C0000 --length 0x40000 --out backup.s19

# 3) Recover: erase the sectors the image covers, program, verify, then reset:
python ms3boot.py -p COM5 write --input ms3-app.s19 --reset
```

Replace `COM5` with your port (`/dev/ttyUSB0` on Linux). Default baud is 115200.

### Commands

| Command | What it does |
|---------|--------------|
| `probe` / `info` | wake the monitor, print its version |
| `read --start A --length N --out F` | dump memory (`.s19` → S-records, else raw `.bin`) |
| `write --input F.s19` | erase + program + verify an image (the recovery flow) |
| `erase --all` / `--page 0x7C` / `--sector 0x7C0400` | erase flash |
| `reset` | reset the target |

### `write` options

- `--erase sectors` *(default)* — erase only the 1 KB sectors the image
  touches. `--erase all` uses the monitor's application-erase; `--erase none`
  assumes the target is already blank.
- `--no-verify` — skip the read-back check (not recommended).
- `--reset` — reset the target after a successful program.

## Notes

- Addresses are 24-bit **global/physical** (e.g. the top flash pages are
  `0x7C0000`–`0x7FEFFF`; the monitor lives at `0x7FF000`–`0x7FFFFF` and is not
  touched).
- `write` never crosses a 64 KB page in a single program command and keeps each
  write ≤256 bytes, matching the monitor's constraints.
- **Always keep a backup** (`read`) before you erase, and keep a BDM pod handy
  as the ultimate recovery path.

---

# ms3highmem — read the monitor's own flash page

The boot monitor **refuses to read its own 4 KB page** over serial
(`0x7FF000–0x7FFFFF`), so no ordinary serial read can download it. `ms3highmem`
does it with a tiny on-chip helper: it installs the clean-room *dumper*
(see [../firmware/dumper/](../firmware/dumper/)), has you run it, the helper
streams the page out, and the tool saves it — then restores the two helper
sectors from a backup it takes first.

**It writes only sectors `0x7FC000` and `0x7FEC00`. It never writes the monitor
page `0x7FF000–0x7FFFFF`.** The helper is this project's own MIT firmware,
embedded in the tool (no separate file to carry).

## Easiest: the prebuilt Windows exe

`ms3highmem.exe` is fully self-contained — **no Python install needed**. Just
run it and follow the on-screen steps. (It's published as a GitHub **Release**
asset; see *Building the exe* below to build your own.)

```
ms3highmem.exe                 # pick the port from a list, then follow prompts
ms3highmem.exe -p COM5         # name the port directly
ms3highmem.exe -p COM5 -o monpage.s19
```

## Or run the script

```sh
pip install pyserial
python ms3highmem.py -p COM5
```

## What it does (and the two jumper moves it asks for)

1. **STEP 1** (board in the loader, boot jumper **fitted**): backs up the two
   helper sectors, then — after you confirm — erases and programs the helper.
2. **STEP 2**: you set the boot jumper **OFF** and power-cycle so the board runs
   the helper; the tool sends `M`, receives the 4 KB page, and saves it.
3. **STEP 3**: you **fit** the boot jumper and power-cycle back into the monitor;
   the tool restores the two sectors from the STEP 1 backup and verifies.

Options: `-o FILE` (output, `.bin` or `.s19`; default `monpage.bin`),
`--backup FILE` (sector backup; default `helper_sectors_backup.bin`),
`--no-restore` (leave the helper installed), `--restore-only BACKUP` (just put
the sectors back, e.g. if a run was interrupted).

## Building the exe

```
pip install pyserial pyinstaller
tools\build_highmem_exe.bat          # -> tools\dist\ms3highmem.exe
```

The helper `.s19` is embedded in `ms3highmem.py` as base64 (regenerate with
`python tools/embed_dumper.py` after rebuilding the firmware), so the exe bundles
no data files — it is a single standalone binary.
