# Dumper — on-chip high-memory read helper

This is the tiny **clean-room** application that `tools/ms3highmem.py` (and the
prebuilt `ms3highmem.exe`) installs to read the boot monitor's own flash page,
global `0x7FF000–0x7FFFFF` (local `0xF000–0xFFFF`).

The boot monitor refuses to read its *own* 4 KB page over serial, so there is no
way to download it with the normal serial read command. This helper runs **on
the chip** as an ordinary application — loaded through the stock serial monitor
and started by it (app reset vector at `0xEFFE`) — and simply reads memory and
streams it out over SCI0. Code executing on the chip sees the fixed top page
directly, so it reads the monitor page correctly.

It is **read-only toward flash**: it never erases or writes anything. It shares
no code or bytes with any proprietary monitor; every byte is this project's own,
MIT-licensed (see [../../LICENSE](../../LICENSE)).

## Where it lives

The helper occupies the fixed top page just **below** the monitor:

```
local 0xC000–0xEFFF   =   global 0x7FC000–0x7FEFFF    (helper code + app vectors)
local 0xF000–0xFFFF   =   global 0x7FF000–0x7FFFFF    (monitor — NOT part of this image)
```

So installing it only writes sectors `0x7FC000` and `0x7FEC00`; the monitor page
is never touched.

## Serial interface

Inherits the monitor's clock and 115200 8N1. On boot it prints a banner, then
answers single-byte commands with a framed block
`AA 55 <tag> <len_hi> <len_lo> <len bytes…> <tag> 55 AA`:

| Cmd | Returns |
|-----|---------|
| `M` | monitor page, local `0xF000–0xFFFF` (4096 B) — the point of this helper |
| `V` | monitor vectors, `0xFF10–0xFFFF` (240 B) |
| `R` | register bank `0x0000–0x03FF` (1024 B) |
| `P` | quick ports: PORTE DDRE MODE PUCR PPAGE (5 B) |
| `A` | all 1 MB p-flash via the PPAGE window |
| `?` | re-send the banner |

## Files

| File | What it is |
|------|------------|
| `dumper.c` | the helper (banner + framed reads; no writes) |
| `dcrt0.s` | startup + application vector table (`_start`, reset `0xEFFE`) |
| `dumper.x` | linker script (code `0xC000`, app vectors `0xEF10`, RAM `0x2000`) |
| `regs.h` | MC9S12XEP100 register addresses (datasheet facts) |
| `softregs.s` | gcc m68hc12 soft registers (keeps the build libgcc-free) |
| `dumper.s19` | build output, **local** addresses `0xC000…` |
| `dumper_global.s19` | `dumper.s19` rebased to **global** `0x7FC000…` — this is the image the host tool programs and embeds |

## Building

Needs the same `m68hc11-elf-gcc` (3.3.x, S12X) toolchain as the monitor — see
[../../COMPILE.md](../../COMPILE.md).

```sh
make                      # -> dumper.s19 (local) and dumper_global.s19 (global)
python ../../tools/embed_dumper.py   # re-embed dumper_global.s19 into ms3highmem.py
```

`dumper_global.s19` is checked in so the embedded blob is reproducible without
the toolchain; rebuild only if you change the helper.
