/* regs.h - MC9S12XEP100 register addresses used by the MS3 dumper app.
 * Clean-room; addresses from the Freescale S12XEP100 device guide. */
#ifndef REGS_H
#define REGS_H

#define REG8(a)   (*(volatile unsigned char *)(a))

/* ---- ports / mode (the 0x0000 register bank the app reports) ---- */
#define PORTE     REG8(0x0008)
#define DDRE      REG8(0x0009)
#define MODE      REG8(0x000B)
#define PUCR      REG8(0x000C)
#define PPAGE     REG8(0x0030)

/* ---- CRG / PLL (clock gen) - set bus to 50 MHz like stock MS3/monitor ---- */
#define SYNR      REG8(0x0034)
#define REFDV     REG8(0x0035)
#define POSTDIV   REG8(0x0036)
#define CRGFLG    REG8(0x0037)
#define CLKSEL    REG8(0x0039)
#define PLLCTL    REG8(0x003A)
#define CRGFLG_LOCK 0x08        /* PLL locked */
#define CLKSEL_PLLSEL 0x80      /* select PLL as system clock */
#define PLLCTL_PLLON  0x40      /* PLL enable */

/* ---- SCI0 (the monitor's serial link, 115200 8N1) ---- */
#define SCI0BDH   REG8(0x00C8)
#define SCI0BDL   REG8(0x00C9)
#define SCI0CR1   REG8(0x00CA)
#define SCI0CR2   REG8(0x00CB)
#define SCI0SR1   REG8(0x00CC)
#define SCI0DRL   REG8(0x00CF)

#define SCI0SR1_TDRE  0x80      /* transmit data register empty */
#define SCI0SR1_RDRF  0x20      /* receive data register full   */
#define SCI0CR2_TE_RE 0x0C      /* enable transmitter + receiver */

#endif /* REGS_H */
