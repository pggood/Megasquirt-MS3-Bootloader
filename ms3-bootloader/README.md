# ms3-bootloader

A clean-room serial **boot monitor** for **NXP/Freescale MC9S12XEP100 ("S12X")**.

It behaves, over the serial link and toward the application, like the stock
MS3 boot monitor — it speaks the same wire protocol used by common MS3 flashing
tools — but it shares **no code** with that proprietary binary. Every byte here
was written from scratch against a behavioural specification: the observable
serial protocol, the board's boot strap, and the **public** MC9S12XEP100
Reference Manual.

## What it is

A ~1.9 KB monitor that lives in the top flash block of the S12XEP100
(local `0xF000-0xFFFF` = global `0x7FF000-0x7FFFFF`) and owns the hardware
vector table. On reset it brings up the chip, decides whether to run the
application or wait for a serial upload, and — while waiting — implements the
flash read / program / erase protocol a host flasher uses to update firmware.

```
reset ─► init (PLL, flash clock, SCI0, PORTE)
         │
         ├─ boot jumper OFF (PE3=1) and app present ─► jump to application
         │
         └─ boot jumper ON, or no app ─────────────► serial loader
                                                      (read / write / erase)
```

- **Memory**: sits at local `0xF000-0xFFFF`; hardware vectors at `0xFF10-0xFFFF`.
- **Init**: PLL (`SYNR/REFDV/POSTDIV` for a 50 MHz bus from an 8 MHz crystal),
  FTMRK flash clock, polled SCI0, PORTE pull-ups.
- **Boot decision**: reads the boot jumper on **PE3**. Jumper off + an app
  present (app reset vector at `0xEFFE` ≠ `0xFF`) → run the app; otherwise stay
  in the loader.
- **Interrupt forwarding**: every hardware vector funnels through a trampoline
  that dispatches to the application's own handler table at `0xEF10`, so the app
  keeps full control of interrupts while the monitor owns the real vectors.
- **True global flash read**: reads anywhere in the 8 MB global space using
  `GPAGE` + a global-load instruction (`GLDAB`), so it can even read its own
  block — see [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Serial protocol

Polled SCI0. The monitor answers a wake byte with a 3-byte prompt and then
accepts single-byte commands. The full command set, framing, and examples are
documented in **[docs/PROTOCOL.md](docs/PROTOCOL.md)**. In brief:

| Cmd  | Meaning        | Cmd  | Meaning              |
|------|----------------|------|----------------------|
| `0x0D` | wake → prompt | `0xB6` | erase application    |
| `0xC0` | read          | `0xC3` | erase page           |
| `0xC1` | write/program | `0xC4` | erase 1 KB sector    |
| `0xC2` | flash query   | `0xB7` | device info          |
| `0xB4` | reset         | `0xB8`/`0xB9` | query alias / ack |

The erase paths spare the monitor's own block, so the monitor always survives
an erase and stays responsive.

## Repository layout

```
├── Makefile          build rules
├── boot.x            linker script (code 0xF000, vectors 0xFF10, RAM 0x2000)
├── src/
│   ├── boot.c        init, boot decision, serial loop, FTMRK flash, global read
│   ├── crt0.s        reset entry, vector table, interrupt-forwarding trampoline,
│   │                 RAM-resident flash launch, global-load helper
│   ├── softregs.s    gcc m68hc12 "soft registers" (keeps the build libgcc-free)
│   └── regs.h        MC9S12XEP100 register addresses (datasheet facts)
└── docs/
    └── PROTOCOL.md   the serial protocol, memory map, and design notes
```

## Building

Requires the **GNU `m68hc11-elf-gcc`** toolchain (the `3.3.x` "9s12x" build used
for the MS3 firmware; it understands `-m9s12x`). Put it on your `PATH` and run:

```sh
make
```

This produces:

- `bootldr.s19` — the monitor image, S-records covering `0xF000-0xFFFF`
  (reset vector `0xFFFE = 0xF000`),
- `bootldr.dmp` — a full disassembly for review,
- `bootldr.map` — the link map.

The build is fully standalone (`-nostdlib -nostartfiles`); it needs no libgcc
multilib because the soft registers are provided locally and no 32-bit math is
used (global addresses are carried as an 8-bit page + 16-bit offset).

## Flashing it

The monitor cannot program its **own** flash block over serial, so a *new*
monitor must be written over **BDM** (e.g. a USBDM pod and a BDM flash script).
Once a working monitor is present, it can flash *the application* over serial
using the protocol above.

```sh
# 1) Write the monitor over BDM (example — adapt to your programmer):
#    program bootldr.s19 to global 0x7FF000-0x7FFFFF, FSEC = 0xFE (unsecured)
# 2) Power-cycle with the boot jumper fitted; wake it (0x0D) and expect the
#    3-byte prompt.
# 3) Read-back test the top fixed page before trusting it further.
```

## Status

- **Core serial protocol — bench-validated** on an S12XEP100 development board
  over its serial link: wake/prompt, device-info, flash query, read (including
  the monitor's own page), write/program (serial read-back verified), reset,
  and the "unknown command → stay silent, stay responsive" behaviour.
- **Erase paths — implemented, pending bench validation**: the application
  erase and its single-page / single-sector variants are written to spare the
  monitor's own block (so the monitor survives an erase), but have not yet been
  exercised end-to-end on hardware.
- **Verify before production use**: `FCLKDIV` (set for a ~1 MHz flash clock from
  an 8 MHz oscillator — confirm against your board's clock), the device-info
  payload if your tool checks the monitor version, and the serial baud divisor.

## ⚠️ Safety

Replacing a boot monitor is inherently risky. A wrong or half-written monitor
can leave the board unable to boot until it is re-flashed over BDM.

- **Develop and prove this on a sacrificial / BDM-recoverable board first.**
- **Keep a working BDM recovery path** and a backup of the original monitor.
- Do not write a custom monitor to a board you cannot recover over BDM.

This software is provided **as-is, with no warranty** (see
[LICENSE](LICENSE)). You are responsible for what you flash to your hardware.

## License

[MIT](LICENSE).

> "MegaSquirt" and "MS3" are trademarks of their respective owners. This is an
> independent, unaffiliated, clean-room project and is not endorsed by or
> associated with Bowling & Grippo, James Murray, or any MegaSquirt vendor.
