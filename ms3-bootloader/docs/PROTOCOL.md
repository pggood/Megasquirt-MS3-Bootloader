# MS3 boot monitor — protocol & design notes

This describes the behaviour of **this** clean-room monitor: its memory map, the
boot decision, the serial protocol it implements, and the S12X-specific details
that make it work. It is a specification of our own code, written from the
public MC9S12XEP100 Reference Manual and the observable wire protocol.

---

## 1. Memory map

| Region | Local | Global | Notes |
|--------|-------|--------|-------|
| Monitor code | `0xF000-0xFF0F` | `0x7FF000-0x7FFF0F` | this program |
| HW vectors | `0xFF10-0xFFFF` | `0x7FFF10-0x7FFFFF` | owned by the monitor |
| App vector table | `0xEF10-0xEFFF` | `0x7FEF10-0x7FEFFF` | app's forwarded handlers |
| App reset vector | `0xEFFE` | `0x7FEFFE` | `0xFFFF`/`0xFF` ⇒ "no app" |
| RAM (stack/bss/ramcode) | `0x2000-0x3FFF` | — | stack top `0x3FFF` |

The top 16 KB flash page (global `0x7FC000-0x7FFFFF`) is **permanently mapped**
at local `0xC000-0xFFFF` on the S12X. The monitor lives in the top 4 KB of it.

## 2. Reset & boot decision

On reset the monitor:

1. Initialises the PLL (`SYNR/REFDV/POSTDIV`) for a 50 MHz bus from an 8 MHz
   crystal, waits for lock, switches the system clock to the PLL.
2. Sets the FTMRK flash clock divider (`FCLKDIV`) for a ~1 MHz flash clock.
3. Brings up SCI0 (polled, `TE|RE`) at the configured baud divisor.
4. Enables PORTE pull-ups and samples the **boot jumper on PE3**.

Then:

```
if (app reset vector @0xEFFE != 0xFF) and (PE3 == 1, jumper OFF):
        jump to the application
else:
        enter the serial loader
```

## 3. Serial framing

Polled SCI0. All multi-byte addresses are **3 bytes, big-endian**, forming a
24-bit global address `page:offHi:offLo` (`page` = global bits `[23:16]`).

The **prompt / status frame** is three bytes:

```
0xE0  0x00  0x3E        ; 0x3E = '>'
```

A host wakes the monitor by sending `0x0D` and waiting for this prompt. (Hosts
typically treat the middle byte as a status nibble — any value `0xE0`–`0xEF` in
the first byte and `0x00` in the second are accepted.)

## 4. Command set

| Byte | Name | Arguments | Reply |
|------|------|-----------|-------|
| `0x0D` | WAKE | — | prompt `E0 00 3E` |
| `0xC0` | READ | `page off_hi off_lo (n-1)` | `n` data bytes |
| `0xC1` | WRITE | `page off_hi off_lo (len-1) data…` | prompt |
| `0xC2` | QUERY | — | prompt (clears flash error flags) |
| `0xB6` | ERASE_APP | — | prompt |
| `0xC3` | ERASE_PAGE | `page` | prompt |
| `0xC4` | ERASE_1K | `page off_hi off_lo` | prompt |
| `0xB7` | DEVICE_INFO | — | `DC verHi verLo 00 00 00` |
| `0xB8` | QUERY (alias) | — | prompt |
| `0xB9` | ACK | — | prompt |
| `0xB4` | RESET | — | (restarts the monitor) |

Any unrecognised byte is ignored silently; the monitor stays responsive.

### READ (`0xC0`)
Reads `n` bytes starting at the 24-bit address, incrementing across 64 KB page
boundaries. The read uses `GPAGE` + a global-load instruction, so it can read
**anywhere** in the 8 MB global space — including the monitor's own block.

### WRITE (`0xC1`)
Stages up to 256 bytes, then programs them with a read-modify-write of each
8-byte flash *phrase* (bytes outside the written range are preserved). Intended
for ≤256-byte, phrase-aligned records that do not cross a 64 KB page boundary.

### Erase commands
All erases use the FTMRK **sector-erase** command (1 KB sectors) and are bounded
so the monitor's own block (`0xF000-0xFFFF`) is **never** erased:

- **`0xB6` ERASE_APP** — erases the application region (the top flash pages) one
  sector at a time, stopping short of the monitor. The monitor survives and
  replies with the prompt.
- **`0xC3` ERASE_PAGE** — erases one 64 KB page; the monitor's page is bounded
  to spare `0xF000-0xFFFF`.
- **`0xC4` ERASE_1K** — erases the single 1 KB sector containing the given
  address.

Because the FTMRK controller cannot fetch from a flash block that is being
erased or programmed, the launch-and-wait routine (`flash_launch`) is copied
into RAM at startup and executed from there.

## 5. S12X addressing notes

Two details specific to the MC9S12XEP100:

- **Use `GPAGE` (`0x0010`), not `PPAGE`.** The 1 MB P-flash lives in the top of
  the 8 MB global space (`0x700000-0x7FFFFF`). The classic `PPAGE` window at
  local `0x8000-0xBFFF` only reaches global `≤0x3FFFFF`, so it cannot address
  the P-flash. The global-load/store instructions (`GLDAB`, …) with `GPAGE`
  supplying bits `[22:16]` reach the whole map. `crt0.s` provides a tiny
  `gload()` helper that emits `GLDAB 0,X`.

- **The top page is fixed.** Global `0x7FC000-0x7FFFFF` is always visible at
  local `0xC000-0xFFFF`, so the monitor reads its own block directly rather than
  through any window.

## 6. FTMRK flash

- `FCLKDIV` must be programmed once for a flash clock near 1 MHz
  (`= OSCCLK_MHz - 1` for an integer-MHz oscillator); it latches after the first
  write.
- Commands are issued through the `FCCOB` register file and launched by setting
  `CCIF` in `FSTAT`; completion is polled on the same bit. `ACCERR`/`FPVIOL` are
  cleared by writing `0x30` to `FSTAT` before each command.
- Command codes used: program P-flash phrase (`0x06`), erase P-flash sector
  (`0x0A`). These are public Reference-Manual values.

## 7. Interrupt forwarding

The monitor owns the hardware vector table but immediately forwards every
interrupt to the application. Each vector points at a small stub; the stub loads
its index and jumps to a shared trampoline (`_fwd`), which reads the
application's handler from `0xEF10 + 2*index` and jumps to it with the interrupt
frame intact. An unprogrammed slot (`0xFFFF`) simply returns (`RTI`). The reset
vector (`0xFFFE`) points at the monitor's own entry.
