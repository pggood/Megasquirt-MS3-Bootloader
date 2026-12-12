#!/usr/bin/env python3
# embed_dumper.py - regenerate the base64 helper blob embedded in ms3highmem.py
# from firmware/dumper/dumper_global.s19.
#
# Run this after rebuilding the helper firmware:
#     python tools/embed_dumper.py
# It rewrites the text between the BEGIN/END markers in tools/ms3highmem.py.

import base64
import os

HERE = os.path.dirname(os.path.abspath(__file__))
S19 = os.path.join(HERE, "..", "firmware", "dumper", "dumper_global.s19")
TOOL = os.path.join(HERE, "ms3highmem.py")
BEGIN = "# BEGIN_DUMPER_S19_B64"
END = "# END_DUMPER_S19_B64"


def main():
    with open(S19, "rb") as f:
        raw = f.read()
    b64 = base64.b64encode(raw).decode("ascii")
    # wrap at 76 cols for readable diffs
    wrapped = "\n".join(b64[i:i + 76] for i in range(0, len(b64), 76))
    block = '%s\nDUMPER_S19_B64 = """\n%s\n"""\n%s' % (BEGIN, wrapped, END)

    with open(TOOL, "r", encoding="utf-8") as f:
        src = f.read()
    i = src.index(BEGIN)
    j = src.index(END) + len(END)
    new = src[:i] + block + src[j:]
    with open(TOOL, "w", encoding="utf-8") as f:
        f.write(new)
    print("embedded %d bytes (%d b64 chars) into %s"
          % (len(raw), len(b64), os.path.relpath(TOOL)))


if __name__ == "__main__":
    main()
