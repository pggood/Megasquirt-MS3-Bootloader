# Prebuilt monitor images

Compiled images of the clean-room boot monitor, so you can flash it without
installing the toolchain. Both are built from this repository's own `src/` with
`make` (GNU `m68hc11-elf-gcc` 3.3.x, S12X) — see [../COMPILE.md](../COMPILE.md) —
and the build is byte-reproducible, so a `make` here should reproduce these.

| File | Addresses | Use it for |
|------|-----------|------------|
| `bootldr.s19` | **local** `0xF000–0xFFFF` (reset vector `0xFFFE = 0xF000`) | tools/flows that expect the monitor's native 16-bit local address |
| `bootldr_global.s19` | **global/physical** `0x7FF000–0x7FFFFF` (reset vector `0x7FFFFE`) | **BDM/USBDM programming** — a BDM programmer works in the global map |

Both contain the same 2140 bytes of monitor code + vectors; `bootldr_global.s19`
is just `bootldr.s19` rebased by `+0x7F0000` (the top 16 KB page is permanently
mapped local `0xC000–0xFFFF` ⇔ global `0x7FC000–0x7FFFFF`).

## Flashing over BDM (USBDM)

Load **`bootldr_global.s19`** (already at `0x7FF000`, no rebasing needed) into
the HCS12 USBDM Flash Programmer, set the device to MC9S12XEP100, program +
verify, and make sure `FSEC @ 0x7FFF0F = 0xFE` (unsecured). Full walkthrough:
[../COMPILE.md §3](../COMPILE.md#3-flashing-with-usbdm).

## Verify integrity

```sh
sha256sum -c SHA256SUMS
```

> ⚠️ Replacing a boot monitor is risky — do it on a BDM-recoverable board and
> keep a backup of the original monitor. See the safety notes in the
> [README](../README.md).
