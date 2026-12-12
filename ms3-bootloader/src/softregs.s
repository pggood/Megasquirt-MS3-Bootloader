;  softregs.s - gcc m68hc12 "soft registers".
;  The compiler emits references to these pseudo-registers (frame pointer and
;  temporaries); libgcc's _regs_*.o normally defines them, but this toolchain
;  ships no m9s12x/mshort libgcc multilib, so we define them here as 2-byte RAM
;  cells (placed in .bss via *(COMMON), zeroed by crt0). Self-contained: the
;  bootloader links with -nostdlib.

	.comm	_.tmp,2
	.comm	_.z,2
	.comm	_.xy,2
	.comm	_.frame,2
	.comm	_.d1,2
	.comm	_.d2,2
	.comm	_.d3,2
	.comm	_.d4,2
	.comm	_.d5,2
	.comm	_.d6,2
	.comm	_.d7,2
	.comm	_.d8,2
	.comm	_.d9,2
	.comm	_.d10,2
	.comm	_.d11,2
	.comm	_.d12,2
	.comm	_.d13,2
	.comm	_.d14,2
	.comm	_.d15,2
