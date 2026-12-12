/* boot.x - linker script for the clean-room MS3 bootloader.
 * Places code at local 0xF000-0xFFFF (= global 0x7FF000-0x7FFFFF), the
 * hardware vector table at 0xFF10-0xFFFF, and puts the RAM-resident flash
 * launch routine + .bss/stack in RAM (0x2000-0x3FFF).
 */
OUTPUT_FORMAT("elf32-m68hc12")
OUTPUT_ARCH(m68hc12)
ENTRY(_start)

MEMORY
{
  ram     (rwx) : ORIGIN = 0x2000, LENGTH = 0x1800   /* 0x2000-0x37FF; stack 0x3800-0x3FFF */
  text    (rx)  : ORIGIN = 0xF000, LENGTH = 0x0F10   /* 0xF000-0xFF0F */
  vectors (rx)  : ORIGIN = 0xFF10, LENGTH = 0x00F0   /* 0xFF10-0xFFFF */
}

SECTIONS
{
  .text 0xF000 :
  {
    *(.text)
    *(.text.*)
    *(.rodata)
    *(.rodata.*)
    . = ALIGN(2);
    __ramcode_load_start = . ;
  } > text

  /* RAM-resident code: VMA in RAM, LMA right after .text in flash. */
  .ramcode 0x2000 : AT (__ramcode_load_start)
  {
    __ramcode_start = . ;
    *(.ramcode)
    . = ALIGN(2);
    __ramcode_end = . ;
  } > ram

  .data : AT (__ramcode_load_start + SIZEOF(.ramcode))
  {
    __data_start = . ;
    *(.data)
    *(.data.*)
    . = ALIGN(2);
    __data_end = . ;
  } > ram
  __data_load_start = __ramcode_load_start + SIZEOF(.ramcode) ;

  .bss (NOLOAD) :
  {
    __bss_start = . ;
    *(.softregs)              /* gcc m68hc12 soft registers (_.frame, _.d1 ...) */
    *(.bss)
    *(.bss.*)
    *(COMMON)
    . = ALIGN(2);
    __bss_end = . ;
  } > ram

  .vectors 0xFF10 :
  {
    *(.vectors)
  } > vectors

  /DISCARD/ : { *(.comment) *(.note) *(.eh_frame) *(.installN*) }
}
