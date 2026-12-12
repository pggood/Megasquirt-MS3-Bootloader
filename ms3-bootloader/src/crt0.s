;  crt0.s - clean-room MS3 bootloader startup, vector table, and interrupt
;  forwarding trampoline for the MC9S12XEP100.  Original code (c) 2026.
;  No bytes from the proprietary monitor are used.
;
;  Reset -> _start (clock/flash/SCI init in main()).  All other hardware
;  vectors forward to the application's relocated table at 0xEF10, exactly
;  mirroring the stock monitor's "own the vectors, forward to the app" design.

	.sect .text
	.globl _start
	.globl boot_app
	.globl reset
	.globl _fwd

;  ---- reset entry -----------------------------------------------------
_start:
	sei
	lds	#0x3fff			; stack top (RAM 0x3800-0x3FFF)

	;  copy .ramcode  (flash LMA -> RAM VMA)
	ldx	#__ramcode_load_start
	ldy	#__ramcode_start
.Lcp:
	cpy	#__ramcode_end
	bhs	.Lcpd
	ldab	1,x+
	stab	1,y+
	bra	.Lcp
.Lcpd:

	;  clear .bss
	ldx	#__bss_start
.Lbz:
	cpx	#__bss_end
	bhs	.Lbzd
	clr	1,x+
	bra	.Lbz
.Lbzd:

	jsr	main			; -> boot.c
.Lhang:
	bra	.Lhang

;  ---- jump into the application ---------------------------------------
;  App reset vector lives at 0xEFFE (top of the app's relocated vector
;  table at 0xEF10).  The application's own startup sets PPAGE/stack.
boot_app:
	ldx	0xeffe
	jmp	0,x

;  ---- software "reset": restart the bootloader ------------------------
reset:
	jmp	_start

;  ---- global flash read: B = *(23-bit {GPAGE:off}) --------------------
;  unsigned char gload(unsigned int off).  gcc-m68hc12 passes the 16-bit
;  argument in D and returns the 8-bit result in D (B).  GPAGE (0x0010) must
;  already hold global bits [22:16].  GLDAB 0,X (18 E6 00) reads one byte from
;  the full 8 MB global space - the documented S12X way to reach the P-flash.
	.globl gload
gload:
	tfr	d,x			; X = off
	.byte	0x18,0xe6,0x00		; gldab 0,x   -> B = *{GPAGE:X}
	clra				; D = 0x00:B
	rts

;  ---- interrupt forwarding --------------------------------------------
;  119 five-byte stubs, one per forwarded vector.  Stub i loads the byte
;  offset (2*i) and jumps to the shared trampoline, which reads the app
;  handler from 0xEF10+2*i and jumps to it (or RTIs if that slot is 0xFFFF).
;  Hardware vector at 0xFF10+2*i  ->  app slot at 0xEF10+2*i.
_stubs:
	.set	si,0
	.rept	119
	ldab	#(si*2)
	jmp	_fwd
	.set	si,si+1
	.endr

_fwd:
	clra
	tfr	d,x			; X = 2*i (0..236)
	ldy	0xef10,x		; Y = app handler
	cpy	#0xffff
	beq	.Lspur
	jmp	0,y			; -> application ISR (interrupt frame intact)
.Lspur:
	rti				; unprogrammed slot: ignore

;  ---- RAM-resident FTMRK launch ---------------------------------------
;  Copied to RAM by _start.  Must not execute from a flash block that is
;  being erased/programmed (mass erase blanks the monitor's own block).
	.sect .ramcode
	.globl flash_launch
flash_launch:
	movb	#0x80,0x106		; FSTAT = CCIF  (launch command)
.Lwait:
	brclr	0x106,#0x80,.Lwait	; wait for CCIF = 1 (complete)
	rts

;  ---- hardware vector table 0xFF10-0xFFFF -----------------------------
	.sect .vectors
	.set	vi,0
	.rept	119
	.word	_stubs + (vi*5)
	.set	vi,vi+1
	.endr
	.word	_start			; 0xFFFE  RESET
