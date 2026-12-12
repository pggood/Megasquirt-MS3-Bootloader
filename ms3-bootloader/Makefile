# Makefile - clean-room MS3 boot monitor (MC9S12XEP100 / S12X)
#
# Toolchain: GNU m68hc11-elf-gcc (3.3.x "9s12x" build, the same compiler used
# for the MS3 firmware).  Put it on your PATH, then: `make`.
#
# On a typical setup:
#   export PATH="/path/to/m68hc11-elf/bin:$PATH"
#   make

CROSS   ?= m68hc11-elf-
CC       = $(CROSS)gcc
OBJCOPY  = $(CROSS)objcopy
OBJDUMP  = $(CROSS)objdump

SRC      = src
CFLAGS   = -m9s12x -mshort -Os -Wall -fno-builtin -ffreestanding -I$(SRC)

# Fully standalone: no libgcc/libc/startup.  Soft registers are provided by
# softregs.o, so no multilib libgcc is needed.  ld emulation = m68hc12elfb.
LDFLAGS  = -mshort -nostdlib -nostartfiles -Wl,-m,m68hc12elfb \
           -Wl,--no-warn-mismatch -Wl,-T,boot.x -Wl,-Map,bootldr.map

OBJS     = crt0.o boot.o softregs.o

all: bootldr.s19 bootldr.dmp

bootldr.elf: $(OBJS) boot.x
	$(CC) $(LDFLAGS) -o $@ $(OBJS)

crt0.o: $(SRC)/crt0.s
	$(CC) $(CFLAGS) -c $< -o $@

boot.o: $(SRC)/boot.c $(SRC)/regs.h
	$(CC) $(CFLAGS) -c $< -o $@

softregs.o: $(SRC)/softregs.s
	$(CC) $(CFLAGS) -c $< -o $@

# S19 image of the monitor (local 0xF000-0xFFFF; reset vector 0xFFFE = 0xF000).
bootldr.s19: bootldr.elf
	$(OBJCOPY) -O srec --srec-forceS3 $< $@

# Full disassembly, handy for review.
bootldr.dmp: bootldr.elf
	$(OBJDUMP) -D $< > $@

clean:
	rm -f $(OBJS) bootldr.elf bootldr.s19 bootldr.dmp bootldr.map

.PHONY: all clean
