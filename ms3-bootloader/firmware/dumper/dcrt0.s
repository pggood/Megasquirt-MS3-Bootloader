;  dcrt0.s - startup + application vector table for the MS3 dumper app.
;  Clean-room; no bytes from the proprietary monitor.
;
;  The stock monitor boots an application by reading the app reset vector at
;  local 0xEFFE and jumping through it.  This app uses no interrupts (sei), so
;  its 119 relocated vector slots at 0xEF10 are all 0xFFFF (the monitor's
;  forwarder treats 0xFFFF as spurious and just RTIs).

	.sect .text
	.globl _start
	.globl __bss_start
	.globl __bss_end

_start:
	sei
	lds	#0x3fff			; stack top (RAM 0x2000-0x3FFF)

	ldx	#__bss_start		; clear .bss (soft registers live here)
.Lbz:
	cpx	#__bss_end
	bhs	.Lbzd
	clr	1,x+
	bra	.Lbz
.Lbzd:
	jsr	dmain			; -> dumper.c (never returns)
.Lhang:
	bra	.Lhang

;  ---- application vector table 0xEF10-0xEFFF -------------------------
	.section .appvectors,"ax",@progbits
	.rept	119
	.word	0xffff			; unused interrupt slots
	.endr
	.word	_start			; 0xEFFE  app RESET vector
