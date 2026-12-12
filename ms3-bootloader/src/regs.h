/* regs.h - MC9S12XEP100 hardware register map (addresses only; datasheet facts).
 *
 * Clean-room: this file lists documented register ADDRESSES for the S12XEP100.
 * It contains no code from any proprietary monitor. Addresses are the public
 * values from the MC9S12XEP100 Reference Manual.
 */
#ifndef REGS_H
#define REGS_H

#define REG8(a)  (*(volatile unsigned char *)(a))
#define REG16(a) (*(volatile unsigned int  *)(a))   /* -mshort => int is 16-bit */

/* --- ports / pull control --- */
#define PORTE    REG8(0x0008)      /* PE7..PE0; PE3 (bit3) = boot jumper JP3 "B/LD" */
#define DDRE     REG8(0x0009)
#define PUCR     REG8(0x000C)      /* bit4 (0x10) = PUPEE: PORTE pull-up enable      */

/* --- global page (S12X linear addressing) ---
 * GPAGE (0x0010) supplies global address bits [22:16] for the global load/store
 * instructions (GLDAB etc.).  This is the documented S12X way to reach flash -
 * NOT the 0x8000-0xBFFF PPAGE window, which cannot reach the top 4 MB where the
 * P-flash lives.  (PPAGE is at 0x0030 but is unused here: the PPAGE window maxes
 * out at global 0x3FFFFF.) */
#define GPAGE    REG8(0x0010)      /* global address [22:16] for GLDAB/GSTAB         */

/* --- PLL / clock (S12XECRG) --- */
#define SYNR     REG8(0x0034)
#define REFDV    REG8(0x0035)
#define POSTDIV  REG8(0x0036)
#define CRGFLG   REG8(0x0037)      /* bit3 (0x08) = LOCK                             */
#define CLKSEL   REG8(0x0039)      /* bit7 (0x80) = PLLSEL                           */
#define PLLCTL   REG8(0x003A)      /* bit6 (0x40) = PLLON                            */
#define COPCTL   REG8(0x003C)      /* COP/watchdog control (0x00 = COP off)          */

/* --- SCI0 (monitor serial port: PS0=RXD0 / PS1=TXD0) --- */
#define SCI0BDH  REG8(0x00C8)
#define SCI0BDL  REG8(0x00C9)
#define SCI0CR1  REG8(0x00CA)
#define SCI0CR2  REG8(0x00CB)      /* 0x0C = TE|RE                                   */
#define SCI0SR1  REG8(0x00CC)      /* bit7 (0x80)=TDRE, bit5 (0x20)=RDRF             */
#define SCI0DRL  REG8(0x00CF)

/* --- FTMRK flash controller --- */
#define FCLKDIV  REG8(0x0100)      /* bit7 (0x80)=FDIVLD                             */
#define FSEC     REG8(0x0101)
#define FCCOBIX  REG8(0x0102)
#define FERSTAT  REG8(0x0105)
#define FSTAT    REG8(0x0106)      /* bit7 (0x80)=CCIF, 0x30=ACCERR|FPVIOL           */
#define FCCOBHI  REG8(0x010A)
#define FCCOBLO  REG8(0x010B)

/* FTMRK command codes (public datasheet values) */
#define FCMD_PROG_P       0x06     /* program P-flash phrase (8 bytes)               */
#define FCMD_ERASE_ALL    0x08     /* erase all blocks                               */
#define FCMD_ERASE_SECTOR 0x0A     /* erase one P-flash sector                       */

/* FSTAT bits */
#define FSTAT_CCIF   0x80
#define FSTAT_ACCERR 0x20
#define FSTAT_FPVIOL 0x10
#define FSTAT_MGSTAT 0x03

/* SCI status bits */
#define SCISR1_TDRE 0x80
#define SCISR1_RDRF 0x20

/* PORTE / boot */
#define PE3_MASK 0x08              /* boot jumper on PE3                             */

#endif /* REGS_H */
