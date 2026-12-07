/* SPDX-License-Identifier: MIT */
#include <ntddk.h>
#include <wdf.h>
#include <hidport.h>
#include <vhf.h>
#include "protocol.h"
#include "descriptor.h"
#include "xusb_wire.h"

static const GUID IfXusbInterface = {0xec87f1e3, 0xc13b, 0x4100, {0xb5,0xf7,0x8b,0x84,0xd5,0x42,0x60,0xcb}};
DECLARE_CONST_UNICODE_STRING(IfXusbReference, L"xusb");

C_ASSERT(sizeof(IF_PAD_REPORT) == 14);
C_ASSERT(sizeof(IF_PAD_FEEDBACK) == 2);

typedef struct _PAD_CONTEXT {
    WDFWAITLOCK Lock;
    WDFTIMER Timer;
    VHFHANDLE Vhf;
    ULONGLONG LastReport;
    BOOLEAN NeedsNeutral;
    WDFFILEOBJECT Owner;
    BOOLEAN Removing;
    BOOLEAN Xusb;
    BOOLEAN XusbRegistered;
    IF_PAD_REPORT Latest;
    ULONG Packet;
    UCHAR Led;
    IF_PAD_FEEDBACK Feedback;
    WDFFILEOBJECT FeedbackOwner;
    ULONG XusbEpoch;
} PAD_CONTEXT;
WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(PAD_CONTEXT, PadContext)
typedef struct _PAD_FILE_CONTEXT {
    BOOLEAN Control;
    ULONG Epoch;
} PAD_FILE_CONTEXT;
WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(PAD_FILE_CONTEXT, PadFileContext)

DRIVER_INITIALIZE DriverEntry;
EVT_WDF_DRIVER_DEVICE_ADD PadAdd;
EVT_WDF_DEVICE_FILE_CREATE PadOpen;
EVT_WDF_FILE_CLEANUP PadClose;
EVT_WDF_IO_QUEUE_IO_DEVICE_CONTROL PadIoctl;
EVT_WDF_TIMER PadWatchdog;
EVT_WDF_OBJECT_CONTEXT_CLEANUP PadCleanup;

static NTSTATUS Submit(PAD_CONTEXT *ctx, IF_PAD_REPORT *report)
{
    HID_XFER_PACKET packet = {0};
    if (ctx->Xusb) {
        IF_PAD_REPORT visible = *report;
        visible.buttons &= 0x07ff;
        if (RtlCompareMemory(&ctx->Latest, &visible, sizeof(visible)) != sizeof(visible)) {
            ctx->Latest = visible;
            ++ctx->Packet;
        }
        return STATUS_SUCCESS;
    }
    packet.reportBuffer = (PUCHAR)report;
    packet.reportBufferLen = (ULONG)sizeof(*report);
    packet.reportId = IF_PAD_REPORT_ID;
    return VhfReadReportSubmit(ctx->Vhf, &packet);
}

static NTSTATUS Neutral(PAD_CONTEXT *ctx)
{
    IF_PAD_REPORT report = {0};
    report.id = IF_PAD_REPORT_ID;
    report.hat = 8;
    return Submit(ctx, &report);
}

/* All calls below are serialized by the passive wait lock. */
static VOID StopPad(WDFDEVICE device, PAD_CONTEXT *ctx)
{
    if (ctx->Xusb) {
        (void)Neutral(ctx);
        ctx->Xusb = FALSE;
        if (!ctx->Removing) WdfDeviceSetDeviceInterfaceState(device, &IfXusbInterface, &IfXusbReference, FALSE);
    }
    if (ctx->Vhf != NULL) {
        (void)Neutral(ctx);
        VhfDelete(ctx->Vhf, TRUE);
        ctx->Vhf = NULL;
    }
    ctx->NeedsNeutral = FALSE;
    RtlZeroMemory(&ctx->Feedback, sizeof(ctx->Feedback));
    ctx->FeedbackOwner = NULL;
}

static NTSTATUS StartPad(WDFDEVICE device, PAD_CONTEXT *ctx)
{
    VHF_CONFIG config;
    NTSTATUS status;
    if (ctx->Vhf != NULL) return STATUS_SUCCESS;
    VHF_CONFIG_INIT(&config, WdfDeviceWdmGetDeviceObject(device),
                    (USHORT)sizeof(IfPadDescriptor), IfPadDescriptor);
    /* No impersonation of Xbox/Sony hardware or borrowed vendor/product IDs. */
    status = VhfCreate(&config, &ctx->Vhf);
    if (!NT_SUCCESS(status)) {
        ctx->Vhf = NULL;
        return status;
    }
    status = VhfStart(ctx->Vhf);
    if (!NT_SUCCESS(status)) {
        VhfDelete(ctx->Vhf, TRUE);
        ctx->Vhf = NULL;
        return status;
    }
    status = Neutral(ctx);
    if (!NT_SUCCESS(status)) {
        StopPad(device, ctx);
        return status;
    }
    ctx->LastReport = KeQueryInterruptTime();
    ctx->NeedsNeutral = FALSE;
    return STATUS_SUCCESS;
}

static NTSTATUS StartXusb(WDFDEVICE device, PAD_CONTEXT *ctx)
{
    NTSTATUS status;
    if (ctx->Vhf != NULL) return STATUS_DEVICE_BUSY;
    if (ctx->Xusb) return STATUS_SUCCESS;
    RtlZeroMemory(&ctx->Latest, sizeof(ctx->Latest));
    ctx->Latest.id = IF_PAD_REPORT_ID;
    ctx->Latest.hat = 8;
    ctx->Packet = 0;
    ctx->Led = 0;
    RtlZeroMemory(&ctx->Feedback, sizeof(ctx->Feedback));
    ctx->FeedbackOwner = NULL;
    if (!ctx->XusbRegistered) {
        status = WdfDeviceCreateDeviceInterface(device, &IfXusbInterface, &IfXusbReference);
        if (!NT_SUCCESS(status)) return status;
        ctx->XusbRegistered = TRUE;
    }
    ++ctx->XusbEpoch;
    ctx->LastReport = KeQueryInterruptTime();
    ctx->NeedsNeutral = TRUE;
    WdfTimerStart(ctx->Timer, WDF_REL_TIMEOUT_IN_MS(1000));
    ctx->Xusb = TRUE;
    WdfDeviceSetDeviceInterfaceState(device, &IfXusbInterface, &IfXusbReference, TRUE);
    return STATUS_SUCCESS;
}

/* The root control link has an empty filename; the XUSB interface is a
 * separate reference string. Only the owner of the private session writes
 * reports. XInput consumers may open concurrently, never own the session. */
VOID PadOpen(WDFDEVICE device, WDFREQUEST request, WDFFILEOBJECT file)
{
    PAD_CONTEXT *ctx = PadContext(device);
    NTSTATUS status = STATUS_DEVICE_NOT_CONNECTED;
    WdfWaitLockAcquire(ctx->Lock, NULL);
    if (!ctx->Removing && file != NULL) {
        PCUNICODE_STRING filename = WdfFileObjectGetFileName(file);
        PAD_FILE_CONTEXT *f = PadFileContext(file);
        DECLARE_CONST_UNICODE_STRING(path, L"\\xusb");
        if (filename != NULL && filename->Length == 0) {
            f->Control = TRUE;
            status = STATUS_SUCCESS;
        } else if (ctx->Xusb && filename != NULL && RtlEqualUnicodeString(filename, &path, TRUE)) {
            f->Epoch = ctx->XusbEpoch;
            status = STATUS_SUCCESS;
        }
    }
    WdfWaitLockRelease(ctx->Lock);
    WdfRequestComplete(request, status);
}

VOID PadClose(WDFFILEOBJECT file)
{
    WDFDEVICE device = WdfFileObjectGetDevice(file);
    PAD_CONTEXT *ctx = PadContext(device);
    WdfWaitLockAcquire(ctx->Lock, NULL);
    if (ctx->Owner == file) {
        ctx->Owner = NULL;
        StopPad(device, ctx);
    } else if (ctx->FeedbackOwner == file) {
        ctx->FeedbackOwner = NULL;
        RtlZeroMemory(&ctx->Feedback, sizeof(ctx->Feedback));
    }
    WdfWaitLockRelease(ctx->Lock);
}

static NTSTATUS XusbIoctl(PAD_CONTEXT *ctx, WDFREQUEST request, size_t outLen,
                           size_t inLen, ULONG code, size_t *written)
{
    UCHAR reply[64], *buffer;
    unsigned int length;
    NTSTATUS status;
    WDFFILEOBJECT file = WdfRequestGetFileObject(request);
    if (!ctx->Xusb || file == NULL || PadFileContext(file)->Epoch != ctx->XusbEpoch)
        return STATUS_DEVICE_NOT_CONNECTED;
    /* Only a bounded control packet, never an arbitrary write or pointer. */
    if (code == IF_XUSB_SET) {
        if (inLen != 5 || outLen != 0) return STATUS_INVALID_PARAMETER;
        status = WdfRequestRetrieveInputBuffer(request, 5, (PVOID *)&buffer, NULL);
        if (!NT_SUCCESS(status)) return status;
        /* Don't re-arm rumble after the owner has stopped delivering reports. */
        if (buffer[4] == 2 && KeQueryInterruptTime() - ctx->LastReport >= 10000000ULL)
            return STATUS_DEVICE_NOT_READY;
        if (IfXusbOutput(buffer, 5, &ctx->Led, &ctx->Feedback) == 0)
            return STATUS_INVALID_PARAMETER;
        if (buffer[4] == 2) ctx->FeedbackOwner = file;
        return STATUS_SUCCESS;
    }
    if (inLen > 16) return STATUS_INVALID_PARAMETER;
    length = IfXusbReply(code, &ctx->Latest, ctx->Packet, ctx->Led, reply,
                         (unsigned int)(outLen > sizeof(reply) ? sizeof(reply) : outLen));
    if (length == 0) return STATUS_INVALID_DEVICE_REQUEST;
    status = WdfRequestRetrieveOutputBuffer(request, length, (PVOID *)&buffer, NULL);
    if (NT_SUCCESS(status)) {
        RtlCopyMemory(buffer, reply, length);
        *written = length;
    }
    return status;
}

VOID PadIoctl(WDFQUEUE queue, WDFREQUEST request, size_t outLen, size_t inLen, ULONG code)
{
    WDFDEVICE device = WdfIoQueueGetDevice(queue);
    PAD_CONTEXT *ctx = PadContext(device);
    NTSTATUS status = STATUS_INVALID_DEVICE_REQUEST;
    size_t written = 0;
    WdfWaitLockAcquire(ctx->Lock, NULL);
    if (ctx->Removing) {
        status = STATUS_DEVICE_NOT_CONNECTED;
    } else if (WdfRequestGetFileObject(request) == NULL ||
               !PadFileContext(WdfRequestGetFileObject(request))->Control) {
        status = XusbIoctl(ctx, request, outLen, inLen, code, &written);
    } else if (code == IF_PAD_IOCTL_VERSION && inLen == 0 && outLen == sizeof(ULONG)) {
        ULONG *version;
        status = WdfRequestRetrieveOutputBuffer(request, sizeof(*version), (PVOID *)&version, NULL);
        if (NT_SUCCESS(status)) { *version = IF_PAD_ABI; written = sizeof(*version); }
    } else if ((code == IF_PAD_IOCTL_START || code == IF_PAD_IOCTL_START_XUSB) && inLen == 0 && outLen == 0) {
        WDFFILEOBJECT file = WdfRequestGetFileObject(request);
        if (ctx->Owner != NULL && ctx->Owner != file) status = STATUS_DEVICE_BUSY;
        else {
            status = code == IF_PAD_IOCTL_START_XUSB ? StartXusb(device, ctx) :
                (ctx->Xusb ? STATUS_DEVICE_BUSY : StartPad(device, ctx));
            if (NT_SUCCESS(status)) ctx->Owner = file;
        }
    } else if (ctx->Owner == NULL || ctx->Owner != WdfRequestGetFileObject(request)) {
        status = STATUS_ACCESS_DENIED;
    } else if (code == IF_PAD_IOCTL_FEEDBACK && inLen == 0 && outLen == sizeof(IF_PAD_FEEDBACK)) {
        IF_PAD_FEEDBACK *feedback;
        status = WdfRequestRetrieveOutputBuffer(request, sizeof(*feedback), (PVOID *)&feedback, NULL);
        if (NT_SUCCESS(status)) {
            if (KeQueryInterruptTime() - ctx->LastReport >= 10000000ULL) {
                RtlZeroMemory(&ctx->Feedback, sizeof(ctx->Feedback));
                ctx->FeedbackOwner = NULL;
            }
            *feedback = ctx->Feedback;
            written = sizeof(*feedback);
        }
    } else if (code == IF_PAD_IOCTL_STOP && inLen == 0 && outLen == 0) {
        StopPad(device, ctx);
        ctx->Owner = NULL;
        status = STATUS_SUCCESS;
    } else if (code == IF_PAD_IOCTL_REPORT && inLen == sizeof(IF_PAD_REPORT) && outLen == 0) {
        IF_PAD_REPORT *report;
        status = WdfRequestRetrieveInputBuffer(request, sizeof(*report), (PVOID *)&report, NULL);
        if (NT_SUCCESS(status)) {
            if (ctx->Vhf == NULL && !ctx->Xusb) status = STATUS_INVALID_DEVICE_STATE;
            else if (report->id != IF_PAD_REPORT_ID || report->hat > 8 ||
                     report->lx == -32768 || report->ly == -32768 ||
                     report->rx == -32768 || report->ry == -32768)
                status = STATUS_INVALID_PARAMETER;
            else {
                status = Submit(ctx, report);
                if (NT_SUCCESS(status)) {
                    ctx->LastReport = KeQueryInterruptTime();
                    ctx->NeedsNeutral = TRUE;
                    WdfTimerStart(ctx->Timer, WDF_REL_TIMEOUT_IN_MS(1000));
                }
            }
        }
    }
    WdfWaitLockRelease(ctx->Lock);
    WdfRequestCompleteWithInformation(request, status, written);
}

VOID PadWatchdog(WDFTIMER timer)
{
    PAD_CONTEXT *ctx = PadContext((WDFDEVICE)WdfTimerGetParentObject(timer));
    WdfWaitLockAcquire(ctx->Lock, NULL);
    /* If the client hangs, release all buttons and axes after 1 second. */
    if (!ctx->Removing && (ctx->Vhf != NULL || ctx->Xusb) && ctx->NeedsNeutral) {
        if (KeQueryInterruptTime() - ctx->LastReport >= 10000000ULL &&
            NT_SUCCESS(Neutral(ctx))) {
            ctx->NeedsNeutral = FALSE;
            RtlZeroMemory(&ctx->Feedback, sizeof(ctx->Feedback));
            ctx->FeedbackOwner = NULL;
        }
        else WdfTimerStart(timer, WDF_REL_TIMEOUT_IN_MS(250));
    }
    WdfWaitLockRelease(ctx->Lock);
}

VOID PadCleanup(WDFOBJECT object)
{
    PAD_CONTEXT *ctx = PadContext((WDFDEVICE)object);
    if (ctx->Lock != NULL) {
        WdfWaitLockAcquire(ctx->Lock, NULL);
        ctx->Removing = TRUE;
        StopPad((WDFDEVICE)object, ctx);
        WdfWaitLockRelease(ctx->Lock);
    }
    if (ctx->Timer != NULL) WdfTimerStop(ctx->Timer, TRUE);
}

NTSTATUS PadAdd(WDFDRIVER driver, PWDFDEVICE_INIT init)
{
    WDFDEVICE device;
    WDF_OBJECT_ATTRIBUTES attributes, child, fileAttributes;
    WDF_FILEOBJECT_CONFIG files;
    WDF_IO_QUEUE_CONFIG queue;
    WDF_TIMER_CONFIG timer;
    PAD_CONTEXT *ctx;
    NTSTATUS status;
    DECLARE_CONST_UNICODE_STRING(name, L"\\Device\\InputForgePad");
    DECLARE_CONST_UNICODE_STRING(link, L"\\DosDevices\\Global\\InputForgePad");
    /* Local interactive users + SYSTEM/admin only; one report owner. */
    DECLARE_CONST_UNICODE_STRING(sddl, L"D:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;GRGW;;;IU)");
    UNREFERENCED_PARAMETER(driver);
    WdfDeviceInitSetDeviceType(init, IF_PAD_DEVICE_TYPE);
    WdfDeviceInitSetCharacteristics(init, FILE_DEVICE_SECURE_OPEN, TRUE);
    WdfDeviceInitSetExclusive(init, FALSE);
    WdfDeviceInitSetIoType(init, WdfDeviceIoBuffered);
    status = WdfDeviceInitAssignName(init, &name);
    if (!NT_SUCCESS(status)) return status;
    status = WdfDeviceInitAssignSDDLString(init, &sddl);
    if (!NT_SUCCESS(status)) return status;
    WDF_FILEOBJECT_CONFIG_INIT(&files, PadOpen, WDF_NO_EVENT_CALLBACK, PadClose);
    WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&fileAttributes, PAD_FILE_CONTEXT);
    WdfDeviceInitSetFileObjectConfig(init, &files, &fileAttributes);
    WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&attributes, PAD_CONTEXT);
    attributes.ExecutionLevel = WdfExecutionLevelPassive;
    attributes.EvtCleanupCallback = PadCleanup;
    status = WdfDeviceCreate(&init, &attributes, &device);
    if (!NT_SUCCESS(status)) return status;
    ctx = PadContext(device);
    WDF_OBJECT_ATTRIBUTES_INIT(&child);
    child.ParentObject = device;
    status = WdfWaitLockCreate(&child, &ctx->Lock);
    if (!NT_SUCCESS(status)) return status;
    WDF_IO_QUEUE_CONFIG_INIT_DEFAULT_QUEUE(&queue, WdfIoQueueDispatchSequential);
    queue.EvtIoDeviceControl = PadIoctl;
    status = WdfIoQueueCreate(device, &queue, WDF_NO_OBJECT_ATTRIBUTES, WDF_NO_HANDLE);
    if (!NT_SUCCESS(status)) return status;
    WDF_TIMER_CONFIG_INIT(&timer, PadWatchdog);
    timer.AutomaticSerialization = FALSE;
    child.ExecutionLevel = WdfExecutionLevelPassive;
    status = WdfTimerCreate(&timer, &child, &ctx->Timer);
    if (!NT_SUCCESS(status)) return status;
    status = WdfDeviceCreateSymbolicLink(device, &link);
    if (!NT_SUCCESS(status)) return status;
    return STATUS_SUCCESS;
}

NTSTATUS DriverEntry(PDRIVER_OBJECT driver, PUNICODE_STRING registry)
{
    WDF_DRIVER_CONFIG config;
    WDF_DRIVER_CONFIG_INIT(&config, PadAdd);
    return WdfDriverCreate(driver, registry, WDF_NO_OBJECT_ATTRIBUTES, &config, WDF_NO_HANDLE);
}
