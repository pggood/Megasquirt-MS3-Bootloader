#!/usr/bin/env python3
# ms3boot.py - host-side downloader / recovery tool for the clean-room MS3
# (MC9S12XEP100) serial boot monitor.
#
# Original code (c) 2026, MIT-licensed (see ../LICENSE).  It drives the serial
# boot protocol documented in ../docs/PROTOCOL.md - no proprietary code.
#
# It recovers a "bricked" MS3 (bad application firmware, but the boot monitor is
# still alive and the board can be made to enter the loader) by erasing and
# reprogramming the application over the serial link, then verifying.
#
# It does NOT help when the boot monitor itself is gone/corrupt, when the chip
# is secured or blank, or when the processor is physically dead - those need the
# BDM path (see ../COMPILE.md) or hardware repair.
#
# Requires: Python 3.8+ and pyserial  (pip install pyserial)

import argparse
import sys
import time

try:
    import serial  # pyserial
except ImportError:
    sys.exit("error: pyserial is required - install with:  pip install pyserial")

# ---- protocol constants (see docs/PROTOCOL.md) --------------------------------
WAKE        = 0x0D
C_READ      = 0xC0
C_WRITE     = 0xC1
C_QUERY     = 0xC2
C_ERASE_APP = 0xB6
C_ERASE_PG  = 0xC3
C_ERASE_1K  = 0xC4
C_DEVINFO   = 0xB7
C_RESET     = 0xB4

PROMPT_MARK = 0x3E          # '>'  (3rd byte of the E0 00 3E prompt)
SECTOR      = 0x400         # 1 KB flash sector
MAX_CHUNK   = 256           # monitor write buffer / (len-1) is one byte
PAGE_SIZE   = 0x10000       # a WRITE must not cross a 64 KB page boundary


def _is_prompt(b: bytes) -> bool:
    """Tolerant check for the monitor's 3-byte prompt E0 00 3E.
    Accepts any status nibble 0xEn in the first byte, like the stock hosts."""
    return len(b) >= 3 and (b[0] & 0xF0) == 0xE0 and PROMPT_MARK in b[:3]


class Monitor:
    def __init__(self, port, baud=115200, timeout=1.0, verbose=False):
        self.verbose = verbose
        self.ser = serial.Serial(port, baud, timeout=timeout, write_timeout=5.0)

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass

    # --- low level ---
    def _w(self, data):
        self.ser.write(bytes(data))
        self.ser.flush()

    def _r(self, n, timeout=None):
        if timeout is not None:
            old = self.ser.timeout
            self.ser.timeout = timeout
            try:
                return self.ser.read(n)
            finally:
                self.ser.timeout = old
        return self.ser.read(n)

    def _prompt(self, timeout=2.0):
        b = self._r(3, timeout=timeout)
        if not _is_prompt(b):
            raise IOError("expected prompt, got %s" % b.hex(" "))

    # --- commands ---
    def wake(self, tries=10):
        """Send 0x0D until the monitor answers with its prompt."""
        for i in range(tries):
            self.ser.reset_input_buffer()
            self._w([WAKE])
            b = self._r(3, timeout=0.3)
            if _is_prompt(b):
                return True
            time.sleep(0.1)
        return False

    def device_info(self):
        """0xB7 -> DC verHi verLo 00 00 00 ; returns the 16-bit monitor version."""
        self.ser.reset_input_buffer()
        self._w([C_DEVINFO])
        b = self._r(6, timeout=1.0)
        if len(b) < 3 or b[0] != 0xDC:
            raise IOError("bad device-info reply: %s" % b.hex(" "))
        return (b[1] << 8) | b[2]

    def query(self):
        self._w([C_QUERY])
        self._prompt()

    def read(self, addr, n):
        """Read n bytes starting at 24-bit global addr (splits into <=256 reads)."""
        out = bytearray()
        while n > 0:
            k = min(n, MAX_CHUNK)
            out += self._read_chunk(addr, k)
            addr += k
            n -= k
        return bytes(out)

    def _read_chunk(self, addr, k, tries=4):
        """One <=256-byte read, retried on a short/stalled reply. The monitor
        answers with k data bytes followed by its 3-byte prompt; we drain the
        prompt so the stream stays aligned for the next chunk (some USB-serial
        adapters otherwise stall intermittently mid-transfer)."""
        page = (addr >> 16) & 0xFF
        cmd = [C_READ, page, (addr >> 8) & 0xFF, addr & 0xFF, k - 1]
        last = b""
        for _ in range(tries):
            self.ser.reset_input_buffer()
            self._w(cmd)
            chunk = self._r(k, timeout=2.0)
            if len(chunk) == k:
                self._r(3, timeout=0.2)   # drain the trailing E0 xx 3E prompt
                return chunk
            last = chunk
            time.sleep(0.05)
        raise IOError("short read at 0x%06X (got %d/%d) after %d tries"
                      % (addr, len(last), k, tries))

    def write(self, addr, data):
        """Program data at 24-bit global addr (caller keeps it <=256 and in-page)."""
        if not data:
            return
        if len(data) > MAX_CHUNK:
            raise ValueError("write chunk > %d bytes" % MAX_CHUNK)
        page = (addr >> 16) & 0xFF
        self._w([C_WRITE, page, (addr >> 8) & 0xFF, addr & 0xFF, len(data) - 1] + list(data))
        self._prompt(timeout=3.0)

    def erase_1k(self, addr):
        page = (addr >> 16) & 0xFF
        self._w([C_ERASE_1K, page, (addr >> 8) & 0xFF, addr & 0xFF])
        self._prompt(timeout=3.0)

    def erase_page(self, page):
        self._w([C_ERASE_PG, page & 0xFF])
        self._prompt(timeout=6.0)

    def erase_app(self):
        self._w([C_ERASE_APP])
        self._prompt(timeout=20.0)   # full application erase can take seconds

    def reset(self):
        self._w([C_RESET])
        time.sleep(0.2)


# ---- S-record (S19) parsing / emission ---------------------------------------
def parse_srec(path):
    """Return a list of (addr, bytes) segments from an S1/S2/S3 file."""
    acount = {"1": 2, "2": 3, "3": 4}
    segs = []
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if len(line) < 4 or line[0] != "S" or line[1] not in acount:
                continue
            n = acount[line[1]]
            count = int(line[2:4], 16)          # bytes that follow: addr + data + csum
            addr = int(line[4:4 + 2 * n], 16)
            dlen = count - n - 1                 # data bytes (exclude addr and csum)
            data = bytes.fromhex(line[4 + 2 * n: 4 + 2 * n + 2 * dlen])
            if data:
                segs.append((addr, data))
    if not segs:
        raise ValueError("no S1/S2/S3 data records found in %s" % path)
    return segs


def write_srec(path, addr, data):
    """Write data as S2 (24-bit address) records with S0 header and S8 terminator."""
    def rec(rtype, address, abytes, payload):
        body = bytes([len(payload) + abytes + 1]) + address.to_bytes(abytes, "big") + payload
        csum = (~sum(body)) & 0xFF
        return "S%s%s%02X\n" % (rtype, body.hex().upper(), csum)
    with open(path, "w") as f:
        f.write(rec("0", 0, 2, b"ms3boot"))
        off = 0
        while off < len(data):
            chunk = data[off:off + 32]
            f.write(rec("2", addr + off, 3, chunk))
            off += 32
        f.write(rec("8", addr, 3, b""))


def flatten(segs):
    """Collapse segments into contiguous runs {start: bytearray}."""
    mem = {}
    for addr, data in segs:
        mem[addr] = data
    # merge adjacent
    runs = []
    for addr in sorted(mem):
        data = mem[addr]
        if runs and runs[-1][0] + len(runs[-1][1]) == addr:
            runs[-1] = (runs[-1][0], runs[-1][1] + data)
        else:
            runs.append((addr, bytearray(data)))
    return runs


def chunk_writes(addr, data):
    """Yield (addr, bytes) pieces <= MAX_CHUNK that never cross a 64 KB page."""
    i = 0
    while i < len(data):
        a = addr + i
        page_end = (a // PAGE_SIZE + 1) * PAGE_SIZE
        k = min(MAX_CHUNK, page_end - a, len(data) - i)
        yield a, bytes(data[i:i + k])
        i += k


def sectors_for(runs):
    """Set of 1 KB sector base addresses spanned by the runs."""
    s = set()
    for addr, data in runs:
        a = addr & ~(SECTOR - 1)
        end = addr + len(data)
        while a < end:
            s.add(a)
            a += SECTOR
    return s


# ---- high-level operations ----------------------------------------------------
def connect(args):
    m = Monitor(args.port, args.baud, verbose=args.verbose)
    print("waking monitor on %s @ %d ..." % (args.port, args.baud))
    if not m.wake():
        m.close()
        sys.exit("error: no response. Is the board in the loader (boot jumper "
                 "fitted)? Is the port/baud right? If the monitor itself is "
                 "dead, use the BDM path (see COMPILE.md).")
    try:
        ver = m.device_info()
        print("connected. monitor version %d.%02d" % (ver >> 8, ver & 0xFF))
    except IOError:
        print("connected (device-info not reported).")
    return m


def do_probe(args):
    m = connect(args)
    m.close()


def do_info(args):
    m = connect(args)
    m.close()


def do_read(args):
    m = connect(args)
    try:
        print("reading 0x%X bytes from 0x%06X ..." % (args.length, args.start))
        data = m.read(args.start, args.length)
    finally:
        m.close()
    if args.out.lower().endswith((".s19", ".s2", ".srec", ".mot")):
        write_srec(args.out, args.start, data)
    else:
        with open(args.out, "wb") as f:
            f.write(data)
    print("wrote %d bytes -> %s" % (len(data), args.out))


def do_write(args):
    segs = parse_srec(args.input)
    runs = flatten(segs)
    total = sum(len(d) for _, d in runs)
    lo = min(a for a, _ in runs)
    hi = max(a + len(d) for a, d in runs)
    print("image: %d bytes across 0x%06X-0x%06X (%d run(s))" % (total, lo, hi - 1, len(runs)))

    m = connect(args)
    try:
        # --- erase ---
        if args.erase == "all":
            print("erasing application (ERASE_APP) ...")
            m.erase_app()
        elif args.erase == "sectors":
            secs = sorted(sectors_for(runs))
            print("erasing %d sector(s) ..." % len(secs))
            for i, a in enumerate(secs, 1):
                m.erase_1k(a)
                if args.verbose or i % 16 == 0 or i == len(secs):
                    print("  erased %d/%d (0x%06X)" % (i, len(secs), a))
        else:
            print("skipping erase (--erase none): target sectors must already be blank")

        # --- program ---
        print("programming ...")
        done = 0
        for addr, data in runs:
            for a, piece in chunk_writes(addr, data):
                m.write(a, piece)
                done += len(piece)
                pct = 100 * done // total
                sys.stdout.write("\r  %d/%d bytes (%d%%)" % (done, total, pct))
                sys.stdout.flush()
        print()

        # --- verify ---
        if not args.no_verify:
            print("verifying ...")
            bad = 0
            for addr, data in runs:
                rb = m.read(addr, len(data))
                for i in range(len(data)):
                    if rb[i] != data[i]:
                        bad += 1
                        if bad <= 8:
                            print("  mismatch @0x%06X: wrote %02X read %02X"
                                  % (addr + i, data[i], rb[i]))
            if bad:
                sys.exit("VERIFY FAILED: %d byte(s) differ" % bad)
            print("verify OK")

        if args.reset:
            print("resetting target ...")
            m.reset()
    finally:
        m.close()
    print("done.")


def do_erase(args):
    m = connect(args)
    try:
        if args.all:
            print("ERASE_APP ...")
            m.erase_app()
        elif args.page is not None:
            print("erasing page 0x%02X ..." % args.page)
            m.erase_page(args.page)
        elif args.sector is not None:
            print("erasing 1 KB sector at 0x%06X ..." % args.sector)
            m.erase_1k(args.sector)
        else:
            sys.exit("specify --all, --page P, or --sector ADDR")
        print("done.")
    finally:
        m.close()


def do_reset(args):
    m = Monitor(args.port, args.baud, verbose=args.verbose)
    m.wake()
    m.reset()
    m.close()
    print("reset sent.")


def auto_int(x):
    return int(x, 0)


def main():
    p = argparse.ArgumentParser(
        description="Downloader / recovery tool for the ms3-bootloader serial "
                    "boot monitor (MC9S12XEP100).")
    p.add_argument("-p", "--port", required=True, help="serial port (e.g. COM5 or /dev/ttyUSB0)")
    p.add_argument("-b", "--baud", type=int, default=115200, help="baud rate (default 115200)")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("probe", help="wake the monitor and show its version")
    sp.set_defaults(func=do_probe)

    sp = sub.add_parser("info", help="alias of probe")
    sp.set_defaults(func=do_info)

    sp = sub.add_parser("read", help="dump memory to a .bin or .s19 file")
    sp.add_argument("--start", type=auto_int, required=True, help="24-bit global start address")
    sp.add_argument("--length", type=auto_int, required=True, help="number of bytes")
    sp.add_argument("--out", required=True, help="output file (.s19 => S-records, else raw .bin)")
    sp.set_defaults(func=do_read)

    sp = sub.add_parser("write", help="recover/flash: erase + program + verify an S19 image")
    sp.add_argument("--input", required=True, help="application image (.s19)")
    sp.add_argument("--erase", choices=["sectors", "all", "none"], default="sectors",
                    help="erase strategy before programming (default: sectors)")
    sp.add_argument("--no-verify", action="store_true", help="skip read-back verify")
    sp.add_argument("--reset", action="store_true", help="reset the target when done")
    sp.set_defaults(func=do_write)

    sp = sub.add_parser("erase", help="erase flash")
    sp.add_argument("--all", action="store_true", help="erase the application (ERASE_APP)")
    sp.add_argument("--page", type=auto_int, help="erase one 64 KB page (page byte, e.g. 0x7C)")
    sp.add_argument("--sector", type=auto_int, help="erase the 1 KB sector at this address")
    sp.set_defaults(func=do_erase)

    sp = sub.add_parser("reset", help="reset the target")
    sp.set_defaults(func=do_reset)

    args = p.parse_args()
    try:
        args.func(args)
    except serial.SerialException as e:
        sys.exit("serial error: %s" % e)
    except (IOError, ValueError) as e:
        sys.exit("error: %s" % e)
    except KeyboardInterrupt:
        sys.exit("\ninterrupted")


if __name__ == "__main__":
    main()
