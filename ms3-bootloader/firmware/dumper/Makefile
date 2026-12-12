# Makefile - clean-room on-chip high-memory read helper (the "dumper").
#
# Same toolchain as the monitor: GNU m68hc11-elf-gcc (3.3.x "9s12x" build).
# Put it on your PATH, then: `make`.  See ../../COMPILE.md.

CROSS   ?= m68hc11-elf-
CC       = $(CROSS)gcc
OBJCOPY  = $(CROSS)objcopy

CFLAGS   = -m9s12x -mshort -Os -Wall -fno-builtin -ffreestanding
LDFLAGS  = -mshort -nostdlib -nostartfiles -Wl,-m,m68hc12elfb \
           -Wl,--no-warn-mismatch -Wl,-T,dumper.x -Wl,-Map,dumper.map

OBJS     = dcrt0.o dumper.o softregs.o

# REBASE moves the local image (code at 0xC000) to its global/physical address
# (0x7FC000) so a flasher that works in the global map programs it correctly.
REBASE   = 0x7F0000

all: dumper.s19 dumper_global.s19

dumper.elf: $(OBJS) dumper.x
	$(CC) $(LDFLAGS) -o $@ $(OBJS)

dcrt0.o: dcrt0.s
	$(CC) $(CFLAGS) -c $< -o $@

dumper.o: dumper.c regs.h
	$(CC) $(CFLAGS) -c $< -o $@

softregs.o: softregs.s
	$(CC) $(CFLAGS) -c $< -o $@

# Local image (addresses 0xC000..).
dumper.s19: dumper.elf
	$(OBJCOPY) -O srec --srec-forceS3 $< $@

# Global/physical image (0x7FC000..) - this is what the host tool programs and
# what tools/embed_dumper.py bakes into ms3highmem.py.
dumper_global.s19: dumper.elf
	$(OBJCOPY) -O srec --srec-forceS3 --change-addresses $(REBASE) $< $@

clean:
	rm -f $(OBJS) dumper.elf dumper.map

.PHONY: all clean
