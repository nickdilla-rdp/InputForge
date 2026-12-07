/* SPDX-License-Identifier: MIT
 * InputForge Pad v3. Private, fixed-size buffered IOCTL protocol.
 * Only a gamepad is exposed; no keyboard, mouse or physical-device filtering.
 */
#ifndef INPUTFORGE_PAD_PROTOCOL_H
#define INPUTFORGE_PAD_PROTOCOL_H

#define IF_PAD_ABI 3u
#define IF_PAD_REPORT_ID 1u
#define IF_PAD_DEVICE_TYPE 0x8337
#define IF_PAD_IOCTL_VERSION CTL_CODE(IF_PAD_DEVICE_TYPE, 0x800, METHOD_BUFFERED, FILE_READ_ACCESS)
#define IF_PAD_IOCTL_START   CTL_CODE(IF_PAD_DEVICE_TYPE, 0x801, METHOD_BUFFERED, FILE_WRITE_ACCESS)
#define IF_PAD_IOCTL_REPORT  CTL_CODE(IF_PAD_DEVICE_TYPE, 0x802, METHOD_BUFFERED, FILE_WRITE_ACCESS)
#define IF_PAD_IOCTL_STOP    CTL_CODE(IF_PAD_DEVICE_TYPE, 0x803, METHOD_BUFFERED, FILE_WRITE_ACCESS)
#define IF_PAD_IOCTL_START_XUSB CTL_CODE(IF_PAD_DEVICE_TYPE, 0x804, METHOD_BUFFERED, FILE_WRITE_ACCESS)
#define IF_PAD_IOCTL_FEEDBACK CTL_CODE(IF_PAD_DEVICE_TYPE, 0x805, METHOD_BUFFERED, FILE_READ_ACCESS)

#pragma pack(push, 1)
typedef struct _IF_PAD_REPORT {
    unsigned char id;
    unsigned short buttons;
    unsigned char hat;   /* 0..7 clockwise from up; 8 neutral */
    short lx, ly, rx, ry; /* HID: positive Y down; -32767..32767 */
    unsigned char lt, rt;
} IF_PAD_REPORT;
typedef struct _IF_PAD_FEEDBACK {
    unsigned char large, small; /* 0..255, converted to 0..65535 by client */
} IF_PAD_FEEDBACK;
#pragma pack(pop)

#endif
