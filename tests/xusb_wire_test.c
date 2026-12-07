/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <string.h>
#include "../driver/xusb_wire.h"

static unsigned int get16(const unsigned char *p) { return p[0] | ((unsigned int)p[1] << 8); }
int main(void)
{
    unsigned char bytes[65];
    IF_PAD_REPORT r = {1,0,8,0,0,0,0,0,0};
    unsigned short masks[] = {0x1000,0x2000,0x4000,0x8000,0x0100,0x0200,0x0020,0x0010,0x0040,0x0080,0x0400};
    unsigned short hats[] = {1,9,8,10,2,6,4,5,0};
    unsigned int i;
    IF_PAD_FEEDBACK feedback = {0,0};
    unsigned char led = 0;
    unsigned char output[5] = {0,6,128,255,2};
    assert(sizeof(r) == 14);
    memset(bytes, 0xa5, sizeof(bytes));
    assert(IfXusbReply(IF_XUSB_STATE, &r, 0, 0, bytes, 28) == 0 && bytes[0] == 0xa5);
    assert(IfXusbReply(IF_XUSB_STATE, &r, 0x12345678, 0, bytes, 29) == 29);
    assert(get16(bytes) == 0x0103 && bytes[2] == 1 && bytes[4] == 255);
    assert(bytes[5] == 0x78 && bytes[6] == 0x56 && bytes[7] == 0x34 && bytes[8] == 0x12 && bytes[10] == 20);
    for (i = 11; i < 29; ++i) assert(bytes[i] == 0);
    assert(bytes[29] == 0xa5);
    for (i = 0; i < 11; ++i) {
        r.buttons = (unsigned short)(1u << i);
        assert(IfXboxButtons(&r) == masks[i]);
    }
    r.buttons = 0xf800; /* unsupported extra buttons */
    assert(IfXboxButtons(&r) == 0);
    for (i = 0; i < 9; ++i) {
        r.hat = (unsigned char)i;
        assert(IfXboxButtons(&r) == hats[i]);
    }
    r.hat = 1; r.buttons = 1;
    r.lx = -32767; r.ly = -32767; r.rx = 32767; r.ry = 32767;
    r.lt = 63; r.rt = 251;
    assert(IfXusbReply(IF_XUSB_STATE, &r, 12, 0, bytes, 29) == 29);
    assert(get16(bytes + 11) == 0x1009 && bytes[13] == 63 && bytes[14] == 251);
    assert(get16(bytes + 15) == 0x8001 && get16(bytes + 17) == 0x7fff);
    assert(get16(bytes + 19) == 0x7fff && get16(bytes + 21) == 0x8001);
    assert(IfXusbReply(IF_XUSB_INFO, &r, 0, 0, bytes, 64) == 12);
    assert(bytes[2] == 1 && get16(bytes+8) == 0 && get16(bytes+10) == 0);
    assert(IfXusbReply(IF_XUSB_CAPS, &r, 0, 0, bytes, 24) == 24);
    assert(bytes[3] == 1 && get16(bytes+4) == 0xf7ff && bytes[6] == 255);
    assert(IfXusbReply(IF_XUSB_CAPS, &r, 0, 0, bytes, 36) == 36);
    assert(bytes[3] == 1 && get16(bytes+4) == 1 && get16(bytes+6) == 0 && get16(bytes+8) == 0);
    assert(get16(bytes+16) == 0xf7ff && get16(bytes+28) == 0xffff && get16(bytes+30) == 0xffff);
    assert(IfXusbReply(IF_XUSB_BATTERY, &r, 0, 0, bytes, 4) == 4);
    assert(bytes[2] == 1 && bytes[3] == 3);
    assert(IfXusbReply(IF_XUSB_INFO_EX, &r, 0, 0, bytes, 65) == 64 && bytes[64] == 0xa5);
    assert(IfXusbReply(0xdeadbeef, &r, 0, 0, bytes, 64) == 0);
    assert(IfXusbOutput(output, 4, &led, &feedback) == 0);
    assert(IfXusbOutput(output, 6, &led, &feedback) == 0);
    assert(feedback.large == 0 && feedback.small == 0);
    assert(IfXusbOutput(output, 5, &led, &feedback) == 2);
    assert(feedback.large == 128 && feedback.small == 255 && led == 0);
    output[4] = 1;
    assert(IfXusbOutput(output, 5, &led, &feedback) == 1);
    assert(led == 6 && feedback.large == 128 && feedback.small == 255);
    output[0] = 1; output[4] = 2; output[2] = 0; output[3] = 0;
    assert(IfXusbOutput(output, 5, &led, &feedback) == 0);
    assert(feedback.large == 128 && feedback.small == 255);
    output[0] = 0; output[4] = 99;
    assert(IfXusbOutput(output, 5, &led, &feedback) == 0);
    output[4] = 2;
    assert(IfXusbOutput(output, 5, &led, &feedback) == 2);
    assert(feedback.large == 0 && feedback.small == 0);
    return 0;
}
