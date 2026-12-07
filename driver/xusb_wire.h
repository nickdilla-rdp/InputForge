/* SPDX-License-Identifier: MIT
 * Experimental XUSB wire codec. Independent serialization of the observed
 * interface protocol (references in README); no vendor identity borrowed.
 * No Windows headers needed: the same codec is tested in user mode.
 */
#ifndef IF_XUSB_WIRE_H
#define IF_XUSB_WIRE_H
#include "protocol.h"

#define IF_XUSB_INFO 0x80006000u
#define IF_XUSB_CAPS 0x8000E004u
#define IF_XUSB_LED 0x8000E008u
#define IF_XUSB_STATE 0x8000E00Cu
#define IF_XUSB_SET 0x8000A010u
#define IF_XUSB_BATTERY 0x8000E018u
#define IF_XUSB_INFO_EX 0x8000E3FCu

static void IfPut16(unsigned char *p, unsigned short value)
{
    p[0] = (unsigned char)value;
    p[1] = (unsigned char)(value >> 8);
}

static void IfPut32(unsigned char *p, unsigned long value)
{
    IfPut16(p, (unsigned short)value);
    IfPut16(p + 2, (unsigned short)(value >> 16));
}

static unsigned short IfXboxButtons(const IF_PAD_REPORT *report)
{
    static const unsigned short map[11] = {
        0x1000, 0x2000, 0x4000, 0x8000, 0x0100, 0x0200,
        0x0020, 0x0010, 0x0040, 0x0080, 0x0400
    };
    static const unsigned short hats[9] = {1,9,8,10,2,6,4,5,0};
    unsigned short mask = report->hat <= 8 ? hats[report->hat] : 0;
    unsigned int i;
    for (i = 0; i < 11; ++i)
        if (report->buttons & (1u << i)) mask |= map[i];
    return mask;
}

/* XUSB output packet, exactly {slot, led, large, small, command}.
 * Failed decoding must not modify the current motor/LED state. */
static int IfXusbOutput(const unsigned char *in, unsigned int size,
                         unsigned char *led, IF_PAD_FEEDBACK *feedback)
{
    if (size != 5 || in[0] != 0) return 0;
    if (in[4] == 1) { *led = in[1]; return 1; }
    if (in[4] == 2) {
        feedback->large = in[2];
        feedback->small = in[3];
        return 2;
    }
    return 0;
}

/* Returns exact reply length, or zero for unsupported/short requests.
 * All bytes initialized before publication; caller validates request size.
 */
static unsigned int IfXusbReply(unsigned long code, const IF_PAD_REPORT *report,
                                unsigned long packet, unsigned char led,
                                unsigned char *out, unsigned int capacity)
{
    unsigned int i, size, base;
    switch (code) {
    case IF_XUSB_INFO: size = 12; break;
    case IF_XUSB_INFO_EX: size = capacity < 64 ? capacity : 64; if (size < 12) return 0; break;
    case IF_XUSB_CAPS: size = capacity >= 36 ? 36 : 24; break;
    case IF_XUSB_STATE: size = 29; break;
    case IF_XUSB_BATTERY: size = 4; break;
    case IF_XUSB_LED: size = 3; break;
    default: return 0;
    }
    if (capacity < size) return 0;
    for (i = 0; i < size; ++i) out[i] = 0;
    if (code == IF_XUSB_BATTERY) {
        out[2] = 1; out[3] = 3; /* virtual wired, full */
    } else {
        IfPut16(out, 0x0103);
        if (code == IF_XUSB_INFO || code == IF_XUSB_INFO_EX) {
            out[2] = 1; /* exactly one controller */
            if (code == IF_XUSB_INFO_EX) out[3] = 1;
        } else if (code == IF_XUSB_LED) {
            out[2] = led;
        } else if (code == IF_XUSB_STATE) {
            out[2] = 1;
            out[4] = 0xff;
            IfPut32(out + 5, packet);
            out[10] = 20;
            IfPut16(out + 11, IfXboxButtons(report));
            out[13] = report->lt;
            out[14] = report->rt;
            IfPut16(out + 15, (unsigned short)report->lx);
            IfPut16(out + 17, (unsigned short)(-report->ly));
            IfPut16(out + 19, (unsigned short)report->rx);
            IfPut16(out + 21, (unsigned short)(-report->ry));
        } else {
            /* Gamepad subtype with two rumble motors, no voice/plug-in flags. */
            out[3] = 1;
            base = size == 36 ? 16 : 4;
            if (size == 36) { out[2] = 1; IfPut16(out + 4, 0x0001); IfPut16(out + 10, 0x0110); }
            IfPut16(out + base, 0xf7ff);
            out[base + 2] = out[base + 3] = 255;
            for (i = 4; i < 12; i += 2) IfPut16(out + base + i, 0xffc0);
            IfPut16(out + base + 12, 0xffff);
            IfPut16(out + base + 14, 0xffff);
        }
    }
    return size;
}
#endif
