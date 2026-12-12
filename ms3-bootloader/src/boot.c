/* boot.c - clean-room MS3 (MC9S12XEP100) serial boot monitor.
 *
 * Original code (c) 2026, written from a behavioural specification:
 *   - the MS3 serial boot protocol used by common host flashing tools
 *     (command opcodes, framing, the 'E0 00 >' prompt),
 *   - the board boot strap (boot jumper on PE3), and
 *   - the published MC9S12XEP100 register map.
 * It contains NO code or data copied from any proprietary MS3 monitor. It is a
 * functional, interoperable replacement, not a derivative of that binary. Do
 * not embed any proprietary monitor image in this project.
 *
 * Dependency-free: no libgcc, no 32-bit arithmetic. A global flash address is
 * carried as an 8-bit page (bits 23:16) plus a 16-bit offset (bits 15:0).
 *
 * Map (local, non-banked fixed page = global 0x7Fxxxx):
 *   0xF000-0xFFFF  this bootloader  (= global 0x7FF000-0x7FFFFF)
 *   0xEF10-0xEFFF  application vector table (app linked -Wl,vectors_addr=0xff10,
 *                  objcopy-relocated to 0xEF10); 0xEFFE = app reset vector.
 *
 * STATUS: startup/clock/boot-decision/vector-forwarding and the READ/WRITE
 * paths are bench-validated on a development board. Confirm FCLKDIV (flash
 * clock), the erase paths and the DEVICE_INFO payload against your own board
 * before production use. See README.md and docs/PROTOCOL.md.
 */
#include "regs.h"

#define MONVER 0x0100                 /* clean-room monitor version, v1.00 */

extern void boot_app(void);           /* crt0.s: jump to application reset  */
extern void reset(void);              /* crt0.s: restart the bootloader     */
extern void flash_launch(void);       /* crt0.s .ramcode (runs from RAM)    */

static unsigned char wbuf[256];       /* WRITEX staging buffer              */

/* ---- init ------------------------------------------------------------- */
static void init_clock(void)
{
    COPCTL  = 0x00;                   /* COP off (mass-erase takes seconds)  */
    CLKSEL &= ~0x80;                  /* run on OSCCLK while PLL (re)locks    */
    PLLCTL |= 0x40;                   /* PLLON                               */
    SYNR    = 0xD8;                   /* \ PLL ratio (values observed on the */
    REFDV   = 0x03;                   /*  > running MS3 1.6.2 monitor; 8 MHz  */
    POSTDIV = 0x00;                   /* / crystal)                          */
    while (!(CRGFLG & 0x08))          /* wait for LOCK                       */
        ;
    CLKSEL |= 0x80;                   /* switch system clock to PLL          */
}

static void init_flash_clock(void)
{
    if (!(FCLKDIV & 0x80))            /* FDIVLD latches after first write    */
        FCLKDIV = 0x07;              /* ~1 MHz flash clock @ 8 MHz OSC (VERIFY)*/
    FSTAT = 0x30;                     /* clear ACCERR | FPVIOL               */
}

static void init_sci(void)
{
    SCI0BDH = 0x00;
    SCI0BDL = 0x1B;                   /* baud divisor (value from running MS3)*/
    SCI0CR1 = 0x00;
    SCI0CR2 = 0x0C;                   /* TE | RE                             */
}

/* ---- polled serial ---------------------------------------------------- */
static void tx(unsigned char c)
{
    while (!(SCI0SR1 & SCISR1_TDRE))
        ;
    SCI0DRL = c;
}

static unsigned char rx(void)
{
    while (!(SCI0SR1 & SCISR1_RDRF))
        ;
    return SCI0DRL;
}

static void prompt(void)              /* status/prompt frame: E0 00 '>'      */
{
    tx(0xE0);
    tx(0x00);
    tx(0x3E);
}

/* ---- true global read ------------------------------------------------
 * 24-bit global = (page<<16)|off.
 *
 * The top 16K flash page (global 0x7F_C000-0x7F_FFFF) holds THIS monitor and
 * the application's vector/boot table (0xEF10-0xEFFF, boot flag 0xEFFE).  On
 * the S12X that page is permanently mapped at local 0xC000-0xFFFF and is NOT
 * reachable through the 0x8000-0xBFFF PPAGE window (every PPAGE value reads
 * unimplemented space there - confirmed on the XEP100 dev board).  Read it
 * directly from local space so C_READX can read the monitor's OWN page, which
 * the stock monitor cannot.  Every other page goes through the PPAGE window:
 * PPAGE = (page<<2)|(off>>14), window = 0x8000 + (off & 0x3FFF).  No 32-bit
 * math (the toolchain ships no libgcc multilib for it). */
extern unsigned char gload(unsigned int off);   /* crt0.s: GLDAB {GPAGE:off}  */

static unsigned char gread(unsigned char page, unsigned int off)
{
    if (page == 0x7F && off >= 0xC000)
        return *(volatile unsigned char *)off;      /* local 0xC000-0xFFFF */
    GPAGE = page;                                    /* global bits [22:16] */
    return gload(off);                               /* GLDAB 0,X           */
}

/* ---- FTMRK flash ------------------------------------------------------ */
static void set_cob(unsigned char ix, unsigned char hi, unsigned char lo)
{
    FCCOBIX = ix;
    FCCOBHI = hi;
    FCCOBLO = lo;
}

/* Program one 8-byte phrase at phrase-aligned global (page:off). */
static void prog_phrase(unsigned char page, unsigned int off,
                        const unsigned char *d)
{
    FSTAT = 0x30;
    set_cob(0, FCMD_PROG_P, page);
    set_cob(1, (unsigned char)(off >> 8), (unsigned char)off);
    set_cob(2, d[0], d[1]);
    set_cob(3, d[2], d[3]);
    set_cob(4, d[4], d[5]);
    set_cob(5, d[6], d[7]);
    flash_launch();                   /* launch + wait CCIF, from RAM        */
}

/* Program (page:base, len) with read-modify-write of each 8-byte phrase.
 * Assumes the block does not cross a 64 KB (page) boundary, which holds for
 * the <=256-byte, phrase-aligned records a host flasher sends. */
static void write_block(unsigned char page, unsigned int base, unsigned int len)
{
    unsigned int end = base + len;
    unsigned int pa  = base & 0xFFF8u;
    unsigned char ph[8];
    unsigned int i;
    while (pa < end) {
        for (i = 0; i < 8; i++) {
            unsigned int a = pa + i;
            ph[i] = (a >= base && a < end)
                    ? wbuf[a - base]
                    : gread(page, a);     /* preserve bytes outside the write */
        }
        prog_phrase(page, pa, ph);
        pa += 8;
    }
}

/* P-flash sector = 1 KB on the XEP100; FCMD 0x0A erases one sector. */
#define SECTOR_SIZE   0x0400u
#define PAGE_TOP      0xFC00u         /* last sector offset in a 64 KB page    */
#define MON_SPARE_TOP 0xEC00u         /* last sector to erase on page 0x7F;    */
                                      /* 0xF000-0xFFFF (this monitor) is spared*/

/* Erase the single 1 KB sector containing phrase-aligned global (page:off). */
static void erase_sector(unsigned char page, unsigned int off)
{
    FSTAT = 0x30;
    set_cob(0, FCMD_ERASE_SECTOR, page);
    set_cob(1, (unsigned char)(off >> 8), (unsigned char)off);
    flash_launch();                   /* launch + wait CCIF, from RAM          */
}

/* Erase one whole 64 KB page, sector by sector.  Page 0x7F stops at
 * MON_SPARE_TOP so this monitor (0xF000-0xFFFF) is never erased. */
static void erase_page(unsigned char page)
{
    unsigned int top = (page == 0x7F) ? MON_SPARE_TOP : PAGE_TOP;
    unsigned int off = 0;
    for (;;) {
        erase_sector(page, off);
        if (off >= top)
            break;
        off += SECTOR_SIZE;
    }
}

/* ERASE_ALL: mirror the genuine monitor - sector-erase the top 256 KB
 * (pages 0x7C..0x7F) while sparing the monitor's own block on page 0x7F.
 * Unlike FCMD 0x08 (Erase All Blocks) this leaves the monitor intact. */
static void erase_all(void)
{
    erase_page(0x7C);
    erase_page(0x7D);
    erase_page(0x7E);
    erase_page(0x7F);                 /* bounded at 0xEC00, spares the monitor */
}

/* ---- serial command loop (MS3 boot protocol) -------------------------- */
static void loader(void)
{
    for (;;) {
        unsigned char cmd = rx();
        if (cmd == 0x0D) {                        /* WAKE        -> prompt    */
            prompt();
        } else if (cmd == 0xC0) {                 /* READX  C0 a[3] (n-1)     */
            unsigned char page = rx();
            unsigned int  off  = (unsigned int)rx() << 8;
            unsigned int  n;
            off |= rx();
            n = (unsigned int)rx() + 1;
            while (n--) {
                tx(gread(page, off));
                if (++off == 0)               /* carry into next 64K page     */
                    page++;
            }
        } else if (cmd == 0xC1) {                 /* WRITEX C1 a[3] (len-1) d */
            unsigned char page = rx();
            unsigned int  off  = (unsigned int)rx() << 8;
            unsigned int  len, i;
            off |= rx();
            len = (unsigned int)rx() + 1;
            for (i = 0; i < len; i++)
                wbuf[i] = rx();
            write_block(page, off, len);
            prompt();
        } else if (cmd == 0xC2) {                 /* QUERY                    */
            FSTAT = 0x30;
            prompt();
        } else if (cmd == 0xB6) {                 /* ERASE_ALL                */
            erase_all();
            prompt();
        } else if (cmd == 0xC3) {                 /* ERASE_PAGE  C3 page      */
            unsigned char page = rx();
            erase_page(page);
            prompt();
        } else if (cmd == 0xC4) {                 /* ERASE_1K    C4 a[3]      */
            unsigned char page = rx();
            unsigned int  off  = (unsigned int)rx() << 8;
            off |= rx();
            erase_sector(page, off & 0xFC00u);    /* align to 1 KB sector      */
            prompt();
        } else if (cmd == 0xB8) {                 /* QUERY (alias of C2)      */
            FSTAT = 0x30;
            prompt();
        } else if (cmd == 0xB9) {                 /* ack/no-op stub           */
            prompt();
        } else if (cmd == 0xB7) {                 /* DEVICE_INFO: DC mvH mvL  */
            tx(0xDC);
            tx((MONVER >> 8) & 0xFF);
            tx(MONVER & 0xFF);
            tx(0x00);
            tx(0x00);
            tx(0x00);
        } else if (cmd == 0xB4) {                 /* RESET                    */
            reset();
        }
        /* unknown: silent, like the stock monitor */
    }
}

int main(void)
{
    volatile unsigned int d;

    init_clock();
    init_flash_clock();
    init_sci();

    PUCR |= 0x10;                     /* PORTE pull-ups (PE3 reads 1 if JP3 off)*/
    DDRE &= (unsigned char)~PE3_MASK; /* PE3 input                           */
    for (d = 0; d < 4000; d++)        /* settle                              */
        ;

    /* App present (reset vector programmed) AND boot jumper OFF -> run app. */
    if (*(volatile unsigned char *)0xEFFE != 0xFF && (PORTE & PE3_MASK))
        boot_app();

    loader();                         /* jumper ON, or no app -> loader      */
    return 0;
}
