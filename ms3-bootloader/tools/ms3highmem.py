#!/usr/bin/env python3
# ms3highmem.py - one-file guided reader for the MS3 (MC9S12XEP100) boot
# monitor's OWN flash page, global 0x7FF000-0x7FFFFF (local 0xF000-0xFFFF).
#
# The boot monitor refuses to read its own 4 KB page over serial, so this tool
# installs a tiny clean-room on-chip helper (the "dumper"), has you run it, the
# helper streams the page out, and the tool saves it - then restores the two
# helper sectors from a backup it takes first.
#
# WHAT IT WRITES: ONLY the two helper sectors at 0x7FC000 and 0x7FEC00. It never
# writes the monitor page 0x7FF000-0x7FFFFF. It backs those two sectors up over
# serial before flashing and restores them afterwards.
#
# Nothing proprietary is embedded: the helper is this project's own MIT-licensed
# firmware (see firmware/dumper/). Original code (c) 2026, MIT (see ../LICENSE).
#
# Run as a .py: needs Python 3.8+ and pyserial  (pip install pyserial).
# Or use the prebuilt Windows ms3highmem.exe - no Python needed.

import argparse
import base64
import sys
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit("error: pyserial is required - install with:  pip install pyserial")

# ---- embedded clean-room helper image (global S-records). Regenerate with
#      tools/embed_dumper.py after rebuilding firmware/dumper/dumper_global.s19.
# BEGIN_DUMPER_S19_B64
DUMPER_S19_B64 = """
UzAwNjAwMDA0ODQ0NTIxQg0KUzMxNTAwN0ZDMDAwMTQxMENGM0ZGRkNFMjAwMDhFMjAxODI0MDQ2
OTMwMjBFNQ0KUzMxNTAwN0ZDMDEwRjcxNkMxRDYyMEZFMTgwMUFFMjAxNjFCOUY3RjIwMTY2RA0K
UzMxNTAwN0ZDMDIwRkUyMDE2NkIwMEY2MDBDQzJBRkJGRTIwMTYxODBEMDBBQw0KUzMxNTAwN0ZD
MDMwMDBDRjFCODExODA1QjEyMDE2M0QxODAxQUUyMDE2N0Y1Mw0KUzMxNTAwN0ZDMDQwMjAxNkY2
MDBDQzg3QzQyMDI3RjhGNjAwQ0Y4NzE4MDU4MA0KUzMxNTAwN0ZDMDUwQjEyMDE2M0QxODAxQUUy
MDE2MzQ3RjIwMTZGRTIwMTYxRA0KUzMxNTAwN0ZDMDYwMTgwMDAwQzI3NkY2QzI3NjI3MThGRDIw
MTZFRDQwRTY0OA0KUzMxNTAwN0ZDMDcwNDAwMkZFMjAxNjZEMDAwNzlERkQyMDE2RUQ0MEU2NDAy
RQ0KUzMxNTAwN0ZDMDgwMjZFODMwMTgwNUIxMjAxNjNEMTgwMUFFMjAxNjM0MzQ0Nw0KUzMxNTAw
N0ZDMDkwN0YyMDE2RkUyMDE2NkMwMEM2QUExNkMwMTZDNjU1MTYzOQ0KUzMxNTAwN0ZDMEEwQzAx
NkZEMjAxNkU2NEIxNkMwMTZGRTIwMTY4N0U2MDgzQw0KUzMxNTAwN0ZDMEIwMTZDMDE2RkQyMDE2
RTY0OTE2QzAxNkZFMjAxNjE4NjkwQw0KUzMxNTAwN0ZDMEMwMDJFQzA4MjcxQUZEMjAxNkVFNDBF
QzQyMUFFNkU2MDAzRg0KUzMxNTAwN0ZDMEQwMTZDMDE2RkQyMDE2RUU0MjA4NkU0MkFFNDgyNUU2
RkRENg0KUzMxNTAwN0ZDMEUwMjAxNkU2NEIxNkMwMTZDNjU1MTZDMDE2QzZBQTE2QzAyQg0KUzMx
NTAwN0ZDMEYwMTYzMDMwMTgwNUIxMjAxNjNEMTgwMUFFMjAxNjdGMjA2OA0KUzMxNTAwN0ZDMTAw
MTZDNkFBMTZDMDE2QzY1NTE2QzAxNkM2NTAxNkMwMTYyRg0KUzMxNTAwN0ZDMTEwRjYwMDA4MTZD
MDE2RjYwMDA5MTZDMDE2RjYwMDBCMTZBRQ0KUzMxNTAwN0ZDMTIwQzAxNkY2MDAwQzE2QzAxNkY2
MDAzMDE2QzAxNkM2NTA5RQ0KUzMxNTAwN0ZDMTMwMTZDMDE2QzY1NTE2QzAxNkM2QUExNkMwMTYx
ODA1QjE1RA0KUzMxNTAwN0ZDMTQwMjAxNjNEMTgwMUFFMjAxNjFCOUQ3RjIwMTZGRTIwMTY1OQ0K
UzMxNTAwN0ZDMTUwMTgwODAwQzBGRTIwMTYxODBEMDAwMDMwQzZBQTE2QzBBQg0KUzMxNTAwN0ZD
MTYwMTZDNjU1MTZDMDE2QzY0MjE2QzAxNkZFMjAxNkU2MDAxRg0KUzMxNTAwN0ZDMTcwMTZDMDE2
RkUyMDE2MTgwMDAxODAwMEZFMjAxNkVFMDE1RQ0KUzMxNTAwN0ZDMTgwRTYwMDE2QzAxNkZFMjAx
NkVDMDFDMzAwMDE2QzAxOEM3QQ0KUzMxNTAwN0ZDMTkwQkZGRjIzRTdFNjAwQzFGRjI3MDU1MjZC
MDAyMEI1MUJEMw0KUzMxNTAwN0ZDMUEwODMxODA1QjEyMDE2M0QxODAxQUUyMDE2N0YyMDE2MUQ3
Nw0KUzMxNTAwN0ZDMUIwMDAzOTgwMUMwMDNBNDAxODBCRDgwMDM0MTgwQjAzMDA1Ng0KUzMxNTAw
N0ZDMUMwMzU3OTAwMzZGNjAwMzc4N0M0MDgyN0Y4MUMwMDM5ODA5Mg0KUzMxNTAwN0ZDMUQwMTgw
NUIxMjAxNjNEMTgwMUFFMjAxNjdGMjAxNjA3QzcxOQ0KUzMxNTAwN0ZDMUUwNzkwMEM4MTgwQjFC
MDBDOTc5MDBDQTE4MEIwQzAwQ0I0NQ0KUzMxNTAwN0ZDMUYwMTZDMDU0MTZDMDNBQ0VGRkMxMUFF
NUI3NTQ4QzAwMTc0NQ0KUzMxNTAwN0ZDMjAwMjJGMTU5Qjc0NkVFRUFDMjQ2MDUwMEM2NTIzNzFC
OUY1Mg0KUzMxNTAwN0ZDMjEwMTgwMEFFMDQwMDg3QzcyMDFDQzY0RDM3MUI5RjE4MDAyOQ0KUzMx
NTAwN0ZDMjIwQUUxMDAwQ0NGMDAwMjAwREM2NTYzNzFCOUYxODAwQUUwRg0KUzMxNTAwN0ZDMjMw
MDBGMENDRkYxMDE2QzA4OTFCODQyMEI3MTZDMEY5MjBFQQ0KUzMxNTAwN0ZDMjQwQjIxNkMxNDMy
MEFEQzFGMEMxRjNDMjQxQzFGM0MxRjMwMA0KUzMxNTAwN0ZDMjUwQzFGM0MxRjNDMUYzQzFGM0Mx
RjNDMUYzQzFGM0MxRjNCOQ0KUzMxNTAwN0ZDMjYwQzFGM0MyMTlDMUYzQzFGM0MyM0NDMUYzQzIw
QkMxRjMxRg0KUzMxNTAwN0ZDMjcwQzFGM0MxRjNDMjI4NEQ1MzMzNDQ1NTRENTA0NTUyMjAyNw0K
UzMwRjAwN0ZDMjgwMzEyMDUyNDU0MTQ0NTkwRDBBMDA1Mg0KUzMxNTAwN0ZFRjEwRkZGRkZGRkZG
RkZGRkZGRkZGRkZGRkZGRkZGRkZGRkY3Qw0KUzMxNTAwN0ZFRjIwRkZGRkZGRkZGRkZGRkZGRkZG
RkZGRkZGRkZGRkZGRkY2Qw0KUzMxNTAwN0ZFRjMwRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZG
RkZGRkY1Qw0KUzMxNTAwN0ZFRjQwRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkY0Qw0K
UzMxNTAwN0ZFRjUwRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkYzQw0KUzMxNTAwN0ZF
RjYwRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkYyQw0KUzMxNTAwN0ZFRjcwRkZGRkZG
RkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkYxQw0KUzMxNTAwN0ZFRjgwRkZGRkZGRkZGRkZGRkZG
RkZGRkZGRkZGRkZGRkZGRkYwQw0KUzMxNTAwN0ZFRjkwRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZG
RkZGRkZGRkZGQw0KUzMxNTAwN0ZFRkEwRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZF
Qw0KUzMxNTAwN0ZFRkIwRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZEQw0KUzMxNTAw
N0ZFRkMwRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZDQw0KUzMxNTAwN0ZFRkQwRkZG
RkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZGRkZCQw0KUzMxNTAwN0ZFRkUwRkZGRkZGRkZGRkZG
RkZGRkZGRkZGRkZGRkZGRkZGRkZBQw0KUzMxNTAwN0ZFRkYwRkZGRkZGRkZGRkZGRkZGRkZGRkZG
RkZGRkZGRkMwMDBEQQ0KUzcwNTAwMDAwMDAwRkENCg==
"""
# END_DUMPER_S19_B64

# ---- protocol (see docs/PROTOCOL.md) ------------------------------------------
WAKE       = 0x0D
C_READ     = 0xC0           # read:  C0 page hi lo n-1  -> n data + prompt
C_WRITE    = 0xC1           # write: C1 page hi lo len-1 data... -> status
C_QUERY    = 0xC2
C_ERASE_1K = 0xC4           # erase 1 KB sector: C4 page hi lo -> status
C_RESET    = 0xB4

MON_LO, MON_HI = 0x7FF000, 0x7FFFFF      # monitor page - NEVER written
SECTOR     = 0x400                        # 1 KB flash sector
WR_BLK     = 16                           # max write block, 16-byte aligned
                                          # (safe for every known S12X monitor)
MONPAGE_LO, MONPAGE_LEN = 0x7FF000, 0x1000

BAR = "=" * 70


def say(*a):
    print(*a); sys.stdout.flush()


def pause(msg):
    try:
        input("\n>>> " + msg + "  [Enter] ")
    except EOFError:
        pass


def confirm(msg):
    try:
        return input(msg + "  type YES to proceed: ").strip() == "YES"
    except EOFError:
        return False


# ---- S-record parsing ---------------------------------------------------------
def parse_s19_text(text):
    mem = {}
    al = {"1": 2, "2": 3, "3": 4}
    for line in text.splitlines():
        line = line.strip()
        if len(line) < 4 or line[0] != "S" or line[1] not in al:
            continue
        n = al[line[1]]
        cnt = int(line[2:4], 16)
        addr = int(line[4:4 + 2 * n], 16)
        dlen = cnt - n - 1
        data = bytes.fromhex(line[4 + 2 * n: 4 + 2 * n + 2 * dlen])
        for i, b in enumerate(data):
            mem[addr + i] = b
    if not mem:
        raise ValueError("no S1/S2/S3 records found")
    return mem


def embedded_dumper():
    b64 = DUMPER_S19_B64.strip()
    if not b64:
        sys.exit("error: no helper image embedded (run tools/embed_dumper.py).")
    return parse_s19_text(base64.b64decode(b64).decode("ascii"))


# ---- serial monitor -----------------------------------------------------------
class Monitor:
    def __init__(self, port, baud=115200):
        # dtr/rts left low (set before open) - some USB-serial adapters reset or
        # stall the target if these toggle on open.
        self.ser = serial.Serial()
        self.ser.port = port
        self.ser.baudrate = baud
        self.ser.timeout = 1.0
        self.ser.write_timeout = 5.0
        self.ser.dtr = False
        self.ser.rts = False
        self.ser.open()

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass

    def _w(self, data):
        self.ser.write(bytes(data)); self.ser.flush()

    def _r(self, n, timeout=2.0):
        old = self.ser.timeout
        self.ser.timeout = timeout
        try:
            return self.ser.read(n)
        finally:
            self.ser.timeout = old

    @staticmethod
    def _status_ok(r):
        if not r:
            return False, "no reply"
        if r[0] == 0xEC:
            return False, "flash error %s" % r.hex(" ")
        if (r[0] & 0xF0) == 0xE0 and len(r) >= 3 and r[2] == ord(">"):
            return True, "ok (st 0x%02X)" % r[1]
        return False, "unexpected %s" % r.hex(" ")

    def wake(self, tries=12):
        for _ in range(tries):
            self.ser.reset_input_buffer()
            self._w([WAKE])
            b = self._r(3, timeout=0.3)
            if len(b) >= 3 and (b[0] & 0xF0) == 0xE0 and ord(">") in b[:3]:
                return True
            time.sleep(0.1)
        return False

    def read(self, addr, n):
        out = bytearray()
        while n > 0:
            k = min(n, 256)
            out += self._read_chunk(addr, k)
            addr += k; n -= k
        return bytes(out)

    def _read_chunk(self, addr, k, tries=4):
        cmd = [C_READ, (addr >> 16) & 0xFF, (addr >> 8) & 0xFF, addr & 0xFF, k - 1]
        last = b""
        for _ in range(tries):
            self.ser.reset_input_buffer()
            self._w(cmd)
            chunk = self._r(k, timeout=2.0)
            if len(chunk) == k:
                self._r(3, timeout=0.2)     # drain trailing prompt
                return chunk
            last = chunk; time.sleep(0.05)
        raise IOError("short read at 0x%06X (%d/%d)" % (addr, len(last), k))

    def erase_1k(self, addr):
        self.ser.reset_input_buffer()
        self._w([C_ERASE_1K, (addr >> 16) & 0xFF, (addr >> 8) & 0xFF, addr & 0xFF])
        time.sleep(0.4)
        return self._status_ok(self._r(3, timeout=2.0))

    def write_block(self, addr, data):
        # header + data MUST go out as one contiguous write, or the monitor can
        # silently no-op and desync.
        hdr = bytes([C_WRITE, (addr >> 16) & 0xFF, (addr >> 8) & 0xFF,
                     addr & 0xFF, len(data) - 1])
        self.ser.reset_input_buffer()
        self._w(hdr + bytes(data))
        time.sleep(0.05)
        return self._status_ok(self._r(3, timeout=3.0))

    def reset(self):
        self._w([C_RESET]); time.sleep(0.2)


def guard_monitor_page(addrs):
    if any(MON_LO <= a <= MON_HI for a in addrs):
        sys.exit("REFUSING: operation would touch the monitor page "
                 "0x%06X-0x%06X." % (MON_LO, MON_HI))


def program(mon, mem, label="programming"):
    """Write mem {addr:byte} in <=16-byte, 16-byte-aligned blocks, with verify.
    Caller must have erased the covered sectors first."""
    addrs = sorted(mem)
    guard_monitor_page(addrs)
    total = len(addrs); done = 0; fails = []
    i = 0
    while i < len(addrs):
        a0 = addrs[i]; page = (a0 >> 16) & 0xFF
        block = bytearray([mem[a0]]); a = a0
        while (len(block) < WR_BLK and (i + len(block)) < len(addrs)
               and addrs[i + len(block)] == a + 1
               and ((a + 1) >> 16) & 0xFF == page
               and ((a + 1) & (WR_BLK - 1)) != 0):
            a += 1; block.append(mem[a])
        ok = note = None
        for _ in range(3):
            ok, note = mon.write_block(a0, bytes(block))
            if ok and mon.read(a0, len(block)) == bytes(block):
                break
            ok, note = False, "verify mismatch"
            time.sleep(0.05)
        if not ok:
            fails.append((a0, len(block), note))
        done += len(block); i += len(block)
        sys.stdout.write("\r  %s %d/%d bytes (fails:%d)" % (label, done, total, len(fails)))
        sys.stdout.flush()
    print()
    return fails


def erase_sectors(mon, sectors):
    for s in sectors:
        ok, note = mon.erase_1k(s)
        rb = mon.read(s, 32)
        blank = all(b == 0xFF for b in rb)
        say("  erase 0x%06X: %s  blank=%s" % (s, note, blank))
        if not (ok and blank):
            sys.exit("  SECTOR ERASE FAILED - stopping before any write.")


def recv_monpage(mon, settle=1.5):
    """After the helper is running, read its banner then request the 'M' frame:
    AA 55 'M' lenHi lenLo <len bytes> 'M' 55 AA."""
    ser = mon.ser
    ser.reset_input_buffer()
    time.sleep(settle)
    banner = mon._r(64, timeout=settle)
    txt = banner.decode("latin1", errors="replace").strip()
    if txt:
        say("  helper banner: %r" % txt)
    # ask again in case we powered up before opening the port
    ser.reset_input_buffer()
    mon._w(b"?")
    b2 = mon._r(64, timeout=1.0)
    if b"DUMPER" in banner + b2:
        say("  helper is running.")
    ser.reset_input_buffer()
    mon._w(b"M")
    hdr = mon._r(5, timeout=5.0)
    if len(hdr) < 5 or hdr[0] != 0xAA or hdr[1] != 0x55 or hdr[2] != ord("M"):
        raise IOError("bad 'M' frame header: %s (is the helper running? "
                      "boot jumper OFF + power-cycled?)" % hdr.hex(" "))
    ln = (hdr[3] << 8) | hdr[4]
    data = mon._r(ln, timeout=8.0)
    trl = mon._r(3, timeout=2.0)
    if len(data) != ln:
        raise IOError("short page: %d/%d bytes" % (len(data), ln))
    if len(trl) < 3 or trl[0] != ord("M") or trl[1] != 0x55 or trl[2] != 0xAA:
        say("  warning: bad frame trailer %s" % trl.hex(" "))
    return data


# ---- S-record output ----------------------------------------------------------
def write_srec(path, base, data):
    def rec(t, addr, ab, payload):
        body = bytes([len(payload) + ab + 1]) + addr.to_bytes(ab, "big") + payload
        return "S%s%s%02X\n" % (t, body.hex().upper(), (~sum(body)) & 0xFF)
    with open(path, "w") as f:
        f.write(rec("0", 0, 2, b"ms3hm"))
        off = 0
        while off < len(data):
            chunk = data[off:off + 32]
            f.write(rec("2", base + off, 3, chunk)); off += 32
        f.write(rec("8", base, 3, b""))


def save_page(data, out):
    if out.lower().endswith((".s19", ".srec", ".mot")):
        write_srec(out, MONPAGE_LO, data)
    else:
        with open(out, "wb") as f:
            f.write(data)
    say("  saved %d bytes -> %s" % (len(data), out))


# ---- port selection -----------------------------------------------------------
def pick_port(given):
    if given:
        return given
    ports = list(list_ports.comports())
    if not ports:
        return input("serial port (e.g. COM5 or /dev/ttyUSB0): ").strip()
    say("\nAvailable serial ports:")
    for i, p in enumerate(ports):
        say("  [%d] %s  %s" % (i, p.device, p.description))
    sel = input("choose port number (or type a name): ").strip()
    if sel.isdigit() and int(sel) < len(ports):
        return ports[int(sel)].device
    return sel


# ---- flows --------------------------------------------------------------------
def connect(port):
    say("Opening %s ..." % port)
    mon = Monitor(port)
    if not mon.wake():
        mon.close()
        sys.exit("No monitor response. Fit the boot jumper and power-cycle so the\n"
                 "board stays in the loader, then check the port/baud.")
    say("Monitor is alive (serial boot loader responding).")
    return mon


def do_restore(mon, backup_path, sectors):
    data = open(backup_path, "rb").read()
    say("\n%s\nRESTORE helper sectors from %s\n%s" % (BAR, backup_path, BAR))
    # restore FULL sector content (incl. 0xFF) so blocks stay 16-byte aligned
    mem = {}
    base = sectors[0]
    for s in sectors:
        off = s - base
        for i in range(SECTOR):
            mem[s + i] = data[off + i]
    guard_monitor_page(mem.keys())
    erase_sectors(mon, sectors)
    fails = program(mon, mem, "restoring")
    if fails:
        say("RESTORE had %d failing block(s): %s" % (len(fails), fails[:5]))
        return False
    say("Restore complete and verified.")
    return True


def main():
    ap = argparse.ArgumentParser(
        description="Guided reader for the MS3 boot monitor's own flash page "
                    "(global 0x7FF000-0x7FFFFF) via a tiny on-chip helper.")
    ap.add_argument("-p", "--port", help="serial port (e.g. COM5). Omit to choose.")
    ap.add_argument("-o", "--out", default="monpage.bin",
                    help="output file for the 4 KB page (.bin or .s19; default monpage.bin)")
    ap.add_argument("--backup", default="helper_sectors_backup.bin",
                    help="file for the pre-flash sector backup (default helper_sectors_backup.bin)")
    ap.add_argument("--restore-only", metavar="BACKUP",
                    help="skip reading; just restore the two helper sectors from BACKUP")
    ap.add_argument("--no-restore", action="store_true",
                    help="stop after saving the page; leave the helper installed")
    args = ap.parse_args()

    mem = embedded_dumper()
    sectors = sorted({a & ~(SECTOR - 1) for a in mem})
    guard_monitor_page(mem.keys())

    say(BAR)
    say("  MS3 high-memory reader  -  monitor page 0x%06X-0x%06X" % (MON_LO, MON_HI))
    say(BAR)
    say("This installs a small helper into flash sectors %s, runs it to read the"
        % ", ".join("0x%06X" % s for s in sectors))
    say("monitor's own page (which the monitor hides over serial), saves it, and")
    say("restores those sectors. The monitor page itself is NEVER written.")
    say("\nYou will be asked to move the BOOT JUMPER and power-cycle twice.")

    port = pick_port(args.port)

    if args.restore_only:
        mon = connect(port)
        try:
            do_restore(mon, args.restore_only, sectors)
        finally:
            mon.close()
        return

    # ---- STEP 1: back up the helper sectors, then flash the helper ----
    mon = connect(port)
    try:
        say("\n%s\nSTEP 1/3  Back up the two helper sectors, then install the helper\n%s" % (BAR, BAR))
        buf = bytearray()
        for s in sectors:
            buf += mon.read(s, SECTOR)
        with open(args.backup, "wb") as f:
            f.write(buf)
        say("  backed up %d bytes of current sector content -> %s" % (len(buf), args.backup))
        say("\n  About to ERASE + PROGRAM sectors %s (%d bytes of helper)."
            % (", ".join("0x%06X" % s for s in sectors), len(mem)))
        say("  The monitor page 0x%06X-0x%06X is NOT touched." % (MON_LO, MON_HI))
        if not confirm("  This writes flash on the target."):
            say("Aborted. Nothing was written."); return
        erase_sectors(mon, sectors)
        fails = program(mon, mem, "installing helper")
        if fails:
            say("Helper program FAILED (%d blocks): %s" % (len(fails), fails[:5]))
            say("Attempting to restore the original sectors from the backup ...")
            do_restore(mon, args.backup, sectors)
            return
        say("Helper installed and verified.")
    finally:
        mon.close()

    # ---- STEP 2: user runs the helper; capture the page ----
    say("\n%s\nSTEP 2/3  Run the helper and capture the page\n%s" % (BAR, BAR))
    say("  1. Set the BOOT JUMPER to OFF (so the board runs the app, not the loader).")
    say("  2. Power-cycle the board.")
    pause("Done? Board powered back up with the boot jumper OFF?")
    page = None
    mon = Monitor(port)
    try:
        page = recv_monpage(mon)
        say("  got %d bytes." % len(page))
        if len(page) >= 0x1000:
            say("  reset vector @0x7FFFFE (local 0xFFFE): %02X %02X"
                % (page[0xFFE], page[0xFFF]))
        save_page(page, args.out)
    except IOError as e:
        say("  ERROR: %s" % e)
    finally:
        mon.close()

    # ---- STEP 3: back to the monitor, restore the sectors ----
    if args.no_restore:
        say("\n--no-restore: helper left installed. To restore later:")
        say("    ms3highmem --port %s --restore-only %s" % (port, args.backup))
        return
    say("\n%s\nSTEP 3/3  Return to the monitor and restore the helper sectors\n%s" % (BAR, BAR))
    say("  1. Fit the BOOT JUMPER (ON).")
    say("  2. Power-cycle the board.")
    pause("Done? Board powered back up with the boot jumper FITTED?")
    mon = connect(port)
    try:
        do_restore(mon, args.backup, sectors)
    finally:
        mon.close()

    say("\n%s" % BAR)
    if page and len(page) >= 0x1000:
        say("  DONE. Monitor page saved to %s ; original sectors restored." % args.out)
    else:
        say("  Page capture did not complete. Sectors restored from %s." % args.backup)
        say("  Re-run and make sure the boot jumper is OFF before power-cycling in STEP 2.")
    say(BAR)


if __name__ == "__main__":
    try:
        main()
    except serial.SerialException as e:
        sys.exit("serial error: %s" % e)
    except KeyboardInterrupt:
        sys.exit("\ninterrupted")
