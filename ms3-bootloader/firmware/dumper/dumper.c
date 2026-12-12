/* dumper.c - clean-room, read-only MS3 flash/register dumper application.
 *
 * Runs as an ORDINARY APPLICATION, loaded through the stock serial monitor
 * and started by it (reset vector at 0xEFFE).  It never writes or erases any
 * memory - it only reads and streams bytes out over SCI0, so it is a safe,
 * independent cross-check of what the monitor's own C_READX reports.
 *
 * Why an on-chip app at all?  The monitor's serial C_READX aliases two
 * regions it cannot read correctly from its own context:
 *    - the register bank at 0x0000 (C_READX returns all 00), and
 *    - the monitor's own flash page 0xF000-0xFFFF (C_READX returns a wrong
 *      bank, and the reset vector reads as FFFF).
 * Code executing ON the chip reads both directly and correctly.
 *
 * Protocol: inherits the monitor's clock + 115200 baud.  On boot it prints a
 * banner, then waits for single-byte commands and answers each with a framed
 * block:   AA 55 <tag> <len_hi> <len_lo> <len bytes...> <tag> 55 AA
 *   'R' -> register bank   0x0000..0x03FF  (1024 B)  <-- ports @ 0x08/0x09 etc.
 *   'M' -> monitor page    0xF000..0xFFFF  (4096 B)
 *   'V' -> monitor vectors 0xFF10..0xFFFF  (240 B)
 *   'P' -> quick ports: PORTE DDRE MODE PUCR PPAGE   (5 B, tag 'P')
 *   'A' -> all flash banks: PPAGE 0xC0..0xFF window 0x8000..0xBFFF (1 MB)
 *   '?' -> re-send the banner
 */
#include "regs.h"

static void txb(unsigned char c){ while(!(SCI0SR1 & SCI0SR1_TDRE)); SCI0DRL = c; }
static unsigned char rxb(void){ while(!(SCI0SR1 & SCI0SR1_RDRF)); return SCI0DRL; }

static void banner(void){
    const char *s = "MS3DUMPER 1 READY\r\n";
    while(*s) txb((unsigned char)*s++);
}

/* framed read of [start, start+len) from the app's own address space */
static void dump_block(unsigned int start, unsigned int len, unsigned char tag){
    unsigned int i;
    txb(0xAA); txb(0x55); txb(tag);
    txb((unsigned char)(len >> 8)); txb((unsigned char)len);
    for(i = 0; i < len; i++) txb(REG8(start + i));
    txb(tag); txb(0x55); txb(0xAA);
}

static void quick_ports(void){
    txb(0xAA); txb(0x55); txb('P');
    txb(PORTE); txb(DDRE); txb(MODE); txb(PUCR); txb(PPAGE);
    txb('P'); txb(0x55); txb(0xAA);
}

/* full 1 MB p-flash via the PPAGE window: page P maps global 0x400000+P*0x4000,
 * so P=0xC0..0xFF covers global 0x700000..0x7FFFFF at local 0x8000..0xBFFF. */
static void dump_banks(void){
    unsigned char p;
    unsigned int a;
    for(p = 0xC0; ; p++){
        PPAGE = p;
        txb(0xAA); txb(0x55); txb('B'); txb(p);
        for(a = 0x8000; a < 0xC000; a++) txb(REG8(a));
        if(p == 0xFF) break;
    }
}

/* Set the bus clock to 50 MHz, exactly as the stock monitor/MS3 firmware does
 * (8 MHz crystal: SYNR=0xD8, REFDV=0x03, POSTDIV=0x00 -> fVCO=100MHz, bus=50MHz).
 * We do this ourselves so the app's SCI baud (SBR=0x1B -> 115200) is correct
 * even if the monitor's reset/boot path handed control over without engaging
 * the PLL (the PORTE-strap reset jump can bypass the monitor's clock init). */
static void pll_init(void){
    CLKSEL &= (unsigned char)~CLKSEL_PLLSEL;  /* run on osc while we change PLL */
    PLLCTL |= PLLCTL_PLLON;
    SYNR    = 0xD8;
    REFDV   = 0x03;
    POSTDIV = 0x00;
    while(!(CRGFLG & CRGFLG_LOCK));           /* wait for PLL lock */
    CLKSEL |= CLKSEL_PLLSEL;                  /* switch system clock to PLL */
}

void dmain(void){
    pll_init();
    /* Re-assert SCI0 for TX+RX at the verified 115200 divisor (50 MHz bus). */
    SCI0BDH = 0x00;
    SCI0BDL = 0x1B;
    SCI0CR1 = 0x00;
    SCI0CR2 = SCI0CR2_TE_RE;

    banner();
    for(;;){
        unsigned char cmd = rxb();
        switch(cmd){
            case 'R': dump_block(0x0000, 0x0400, 'R'); break;
            case 'M': dump_block(0xF000, 0x1000, 'M'); break;
            case 'V': dump_block(0xFF10, 0x00F0, 'V'); break;
            case 'P': quick_ports();                   break;
            case 'A': dump_banks();                    break;
            case '?': banner();                        break;
            default:  break;
        }
    }
}
