# Changelog

All notable changes to this project are documented here.

## [0.1.0] — 2026-12-12

First public release of the clean-room MS3 (MC9S12XEP100) serial boot monitor.

### Added
- Reset/init: PLL bring-up, FTMRK flash clock, polled SCI0, PORTE boot strap.
- Boot decision on the PE3 boot jumper (run application vs. serial loader).
- Interrupt-forwarding trampoline to the application's vector table at `0xEF10`.
- True global flash read via `GPAGE` + global-load (reads the whole 8 MB map,
  including the monitor's own block).
- Serial loader: wake/prompt, read (`0xC0`), write/program (`0xC1`),
  flash query (`0xC2`), device info (`0xB7`), reset (`0xB4`).
- Erase commands that spare the monitor's own block: application erase (`0xB6`),
  per-page erase (`0xC3`), single 1 KB sector erase (`0xC4`), plus query-alias
  (`0xB8`) and ack (`0xB9`).
- Standalone build (no libgcc/libc/startup); local soft registers.
- `docs/PROTOCOL.md` — protocol and design notes.

### Status
- Core serial protocol bench-validated on an S12XEP100 development board.
- Erase paths implemented; end-to-end hardware validation pending.
