;  softregs.s - gcc m68hc12 "soft registers" (frame pointer + temporaries).
;  This toolchain ships no m9s12x/mshort libgcc multilib, so define them here
;  as 2-byte RAM cells (placed in .bss via *(COMMON), zeroed by dcrt0).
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
