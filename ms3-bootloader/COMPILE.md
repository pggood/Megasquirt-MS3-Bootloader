# Building and flashing `ms3-bootloader`

This guide covers:

1. [The compiler you need and where to get it](#1-the-compiler)
2. [Building the monitor](#2-building)
3. [Flashing it with a USBDM BDM pod](#3-flashing-with-usbdm)
4. [Debugging over BDM](#4-debugging-over-bdm)
5. [Recovery](#5-recovery)

> ⚠️ Replacing a boot monitor is risky. Do this on a **sacrificial /
> BDM-recoverable board first**, keep a backup of the original monitor, and keep
> BDM available as your recovery path. See the safety notes in the
> [README](README.md).

---

## 1. The compiler

The monitor is built with the **GNU `m68hc11-elf-gcc`** cross-compiler — the
"GNU Development Chain for 68HC11 & 68HC12", based on **GCC 3.3.6**, **with the
S12X / XGATE extensions** that add the `-m9s12x` option. This is the same
compiler family used to build the MS3 application firmware. A modern
`arm-none-eabi`-style GCC will **not** work; you specifically need the old
m68hc11/m68hc12 port with S12X support.

Key facts:

- Program name: `m68hc11-elf-gcc` (also `m68hc11-elf-as`, `-ld`, `-objcopy`,
  `-objdump`).
- Must accept `-m9s12x -mshort`. Verify with:
  ```sh
  m68hc11-elf-gcc -v              # should report a 3.3.x "9s12x"/HC12 build
  echo 'int main(){return 0;}' | m68hc11-elf-gcc -m9s12x -mshort -S -o- -xc -
  ```

### Where to get it

- **Prebuilt (easiest).** The MegaSquirt / MSExtra and LibreEMS communities
  distribute a prebuilt S12X-capable toolchain:
  - MSExtra tools: <http://www.msextra.com/tools/>
  - LibreEMS (open firmware fork that uses the same toolchain):
    <https://github.com/seank/LibreEMS>
- **Build from source.** The GNU m68hc11 project has the base sources and build
  instructions; the S12X/XGATE support was added on top of the m68hc11 binutils
  and gcc:
  - <https://www.gnu.org/software/m68hc11/>
  - Build order is binutils, then gcc 3.3.6 (newer host compilers may fail to
    build the old gcc — a 32-bit build host or container is the usual fix).

### Windows

The toolchain is a Cygwin program. Install [Cygwin](https://www.cygwin.com/),
then put **both** the toolchain's `bin` and Cygwin's `bin` (for `cygwin1.dll`)
and GNU `make` on your `PATH`. For example, in a Cygwin / Git-Bash shell:

```sh
export PATH="/path/to/m68hc11-elf/bin:/path/to/cygwin/bin:$PATH"
m68hc11-elf-gcc -v
```

### Linux / macOS

Install or build the toolchain so `m68hc11-elf-gcc` is on your `PATH`, plus
`make`. Everything else in the build is standard POSIX.

---

## 2. Building

From the repository root:

```sh
make
```

Output:

| File | What it is |
|------|------------|
| `bootldr.s19` | the monitor image, S-records for local `0xF000-0xFFFF` (reset vector `0xFFFE = 0xF000`) |
| `bootldr.dmp` | full disassembly, for review |
| `bootldr.map` | link map |

`make clean` removes all of the above.

If `make` can't find the compiler, re-check your `PATH` (section 1). If it
complains about the linker emulation, confirm your `binutils` is the m68hc12
build (the Makefile passes `-Wl,-m,m68hc12elfb`).

---

## 3. Flashing with USBDM

[USBDM](https://usbdm.sourceforge.io/) is an open-source BDM (Background Debug
Mode) interface for Freescale/NXP microcontrollers, including the S12X family.
A USBDM "pod" (commonly a JS16- or JMxx-based board) plugs into the target's
6-pin BDM header and into your PC over USB. Because BDM talks directly to the
chip, it can program the monitor's own flash block — which the serial loader
cannot — and it is your recovery path if a bad monitor is flashed.

### 3.1 Install the USBDM software

1. Download the latest release from the project page:
   - Site: <https://usbdm.sourceforge.io/>
   - Project / files: <https://sourceforge.net/p/usbdm/>
2. Install:
   - **Windows:** run the `USBDM_x_x_x_x_Win.msi` installer. It is unsigned, so
     Windows SmartScreen may warn — allow it. This installs the USBDM DLLs,
     drivers, and the **USBDM Flash Programmer** GUIs.
   - **Linux:** install the provided Debian package; it drops the executables
     in `/usr/bin` and installs a `udev` rule for USB access.
3. Plug in the pod. **Match the pod firmware to the installed software
   version** — if the GUI reports an incompatible version, use the supplied
   *USBDM Bootloader* utility to flash the matching firmware onto the pod first.

### 3.2 Connect the pod to the target

Wire the pod's 6-pin BDM connector to the target's BDM header: **BKGD, RESET,
GND, and VDD/VDD-sense** at minimum. The pod can optionally supply target Vdd;
otherwise power the board separately and let the pod sense Vdd. Consult your
board's schematic and the USBDM docs for the exact header pinout.

### 3.3 Understand the address mapping (important)

This part is easy to get wrong. The build emits `bootldr.s19` with **16-bit
local** addresses `0xF000-0xFFFF`. On the MC9S12XEP100 that top 16 KB page is
**permanently mapped** to the **global / physical** address range
`0x7FC000-0x7FFFFF`, and the monitor occupies the top 4 KB of it:

```
local 0xF000-0xFFFF   ==   global 0x7FF000-0x7FFFFF   (physical flash the BDM writes)
```

A BDM programmer works in the **global/physical** map, so you must place the
image at **`0x7FF000-0x7FFFFF`**, not at `0x0000F000`. Two ways:

- **Rebase the S19** to global addresses before loading — add `0x7F0000` to
  every record address so `0xF000-0xFFFF` becomes `0x7FF000-0x7FFFFF` (24-bit
  S2/S3 records). Then load the rebased file. *(Simplest and least ambiguous.)*
- **Or** use the USBDM Flash Programmer's **"Linear Image (HCS12 only)"** option,
  which converts Motorola files between linear and paged/global addressing; set
  it so the image lands in the top physical page.

Also set the **security byte** so the part stays unsecured and BDM-accessible:

```
FSEC @ global 0x7FFF0F = 0xFE   (unsecured)
```

(`0xFE` keeps the backdoor/unsecured state. A wrong FSEC can lock you out of
BDM.)

### 3.4 Program (GUI)

1. Launch the **HCS12 USBDM Flash Programmer**.
2. Set **Target device = MC9S12XEP100** (or your exact S12XEP100 variant).
3. Set the Vdd/power option to match how the board is powered.
4. **Detect / connect** to the target (it should report the device and its
   `PARTID`).
5. **Load** `bootldr.s19` (rebased to global, per 3.3) as the image to program.
6. Confirm `FSEC` / security will be `0xFE`.
7. **Program**, then **Verify**.
8. **Reset** the target to run.

### 3.5 Program (scripted / command line)

USBDM ships a Tcl scripting interface, which is handy for repeatable flashing.
The exact command set is in the USBDM docs; a typical sequence is:

```tcl
# pseudo-sequence — see the USBDM Tcl reference for exact command names
openbdm
setTarget HCS12
setDevice MC9S12XEP100
connect
massErase                 ;# optional; clears the part
loadImage  bootldr_global.s19   ;# the rebased image (0x7FF000-0x7FFFFF)
verifyImage bootldr_global.s19
reset
closebdm
```

### 3.6 Confirm it works

1. **Read-back over BDM:** read a few bytes at global `0x7FF000` and compare to
   `bootldr.s19` — they should match, and `0x7FFFFE` (reset vector) should read
   `0xF0 0x00`.
2. **Serial wake test:** power-cycle with the **boot jumper fitted** so the
   board stays in the loader, connect your serial tool, send `0x0D`, and expect
   the 3-byte prompt `E0 00 3E`. See [docs/PROTOCOL.md](docs/PROTOCOL.md).

---

## 4. Debugging over BDM

The same USBDM pod is a debug probe. Two common setups:

- **CodeWarrior:** USBDM installs a GDI/connection DLL that lets Freescale/NXP
  CodeWarrior for S12(X) use the USBDM pod as its hardware target — run/halt,
  single-step, breakpoints, and memory/register inspection.
- **GDB / Eclipse:** USBDM also provides a GDB server for supported targets, so
  you can drive it from GDB or an Eclipse CDT debug configuration.

For low-level poking you can also use the USBDM Tcl console directly — halt the
core, read/write memory and registers, set the PC, single-step, and `go`. That
is often the quickest way to watch the monitor's reset/init path or verify a
flash operation.

---

## 5. Recovery

If a flashed monitor misbehaves, BDM is the way back: connect the pod,
**mass-erase** the part, and reprogram a known-good monitor (and then the
application). As long as `FSEC` was left unsecured (`0xFE`) and the BDM header is
wired, the board is recoverable. This is exactly why you develop a new monitor
on a BDM-recoverable board before trusting it.

---

### Sources

- USBDM project and downloads: <https://usbdm.sourceforge.io/> ·
  <https://sourceforge.net/p/usbdm/>
- USBDM Flash Programmers (HCS12 support, linear/paged image option):
  <https://usbdm.sourceforge.io/USBDM_V4.12/USBDM_FlashProgrammers/html/index.html>
- GNU m68hc11/m68hc12 development chain:
  <https://www.gnu.org/software/m68hc11/>
- MSExtra tools: <http://www.msextra.com/tools/> · LibreEMS:
  <https://github.com/seank/LibreEMS>
