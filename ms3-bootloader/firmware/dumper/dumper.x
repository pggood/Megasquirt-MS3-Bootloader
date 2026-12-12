/* dumper.x - linker script for the MS3 dumper APPLICATION.
 * Code in the app's fixed high page (local 0xC000-0xEF0F = global
 * 0x7FC000-0x7FEF0F); the app vector table at 0xEF10-0xEFFF (reset @0xEFFE).
 * .bss/soft-registers/stack in RAM (0x2000-0x3FFF). The monitor at
 * 0xF000-0xFFFF is untouched (not part of this image).
 */
OUTPUT_FORMAT("elf32-m68hc12")
OUTPUT_ARCH(m68hc12)
ENTRY(_start)

MEMORY
{
  ram   (rwx) : ORIGIN = 0x2000, LENGTH = 0x1800   /* 0x2000-0x37FF; stack 0x3800-0x3FFF */
  text  (rx)  : ORIGIN = 0xC000, LENGTH = 0x2F10   /* 0xC000-0xEF0F */
  avec  (rx)  : ORIGIN = 0xEF10, LENGTH = 0x00F0   /* 0xEF10-0xEFFF */
}

SECTIONS
{
  .text 0xC000 :
  {
    *(.text) *(.text.*)
    *(.rodata) *(.rodata.*)
    . = ALIGN(2);
  } > text

  .bss (NOLOAD) :
  {
    __bss_start = . ;
    *(.softregs)
    *(.bss) *(.bss.*) *(COMMON)
    . = ALIGN(2);
    __bss_end = . ;
  } > ram

  .appvectors 0xEF10 :
  {
    *(.appvectors)
  } > avec

  /DISCARD/ : { *(.comment) *(.note) *(.eh_frame) *(.installN*) }
}
