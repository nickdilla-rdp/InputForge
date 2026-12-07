/* SPDX-License-Identifier: MIT */
#include <ntddk.h>
#include <wdf.h>
#include <hidport.h>
#include <vhf.h>
#include "protocol.h"
#include "descriptor.h"

C_ASSERT(sizeof(IF_PAD_REPORT) == 14);

typedef struct _PAD_CONTEXT {
    WDFWAITLOCK Lock;
    WDFTIMER Timer;
    VHFHANDLE Vhf;
    ULONGLONG LastReport;
    BOOLEAN NeedsNeutral;
    WDFFILEOBJECT Owner;
    BOOLEAN Removing;
} PAD_CONTEXT;
WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(PAD_CONTEXT, PadContext)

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
static VOID StopPad(PAD_CONTEXT *ctx)
{
    if (ctx->Vhf != NULL) {
        (void)Neutral(ctx);
        VhfDelete(ctx->Vhf, TRUE);
        ctx->Vhf = NULL;
    }
    ctx->NeedsNeutral = FALSE;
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
        StopPad(ctx);
        return status;
    }
    ctx->LastReport = KeQueryInterruptTime();
    ctx->NeedsNeutral = FALSE;
    return STATUS_SUCCESS;
}

VOID PadOpen(WDFDEVICE device, WDFREQUEST request, WDFFILEOBJECT file)
{
    PAD_CONTEXT *ctx = PadContext(device);
    NTSTATUS status = STATUS_DEVICE_BUSY;
    WdfWaitLockAcquire(ctx->Lock, NULL);
    if (!ctx->Removing && ctx->Owner == NULL && file != NULL) {
        ctx->Owner = file;
        status = STATUS_SUCCESS;
    }
    WdfWaitLockRelease(ctx->Lock);
    WdfRequestComplete(request, status);
}

VOID PadClose(WDFFILEOBJECT file)
{
    PAD_CONTEXT *ctx = PadContext(WdfFileObjectGetDevice(file));
    WdfWaitLockAcquire(ctx->Lock, NULL);
    if (ctx->Owner == file) {
        ctx->Owner = NULL;
        StopPad(ctx);
    }
    WdfWaitLockRelease(ctx->Lock);
}

VOID PadIoctl(WDFQUEUE queue, WDFREQUEST request, size_t outLen, size_t inLen, ULONG code)
{
    WDFDEVICE device = WdfIoQueueGetDevice(queue);
    PAD_CONTEXT *ctx = PadContext(device);
    NTSTATUS status = STATUS_INVALID_DEVICE_REQUEST;
    size_t written = 0;
    WdfWaitLockAcquire(ctx->Lock, NULL);
    if (ctx->Owner == NULL || ctx->Owner != WdfRequestGetFileObject(request) || ctx->Removing) {
        status = STATUS_INVALID_DEVICE_STATE;
    } else if (code == IF_PAD_IOCTL_VERSION && inLen == 0 && outLen == sizeof(ULONG)) {
        ULONG *version;
        status = WdfRequestRetrieveOutputBuffer(request, sizeof(*version), (PVOID *)&version, NULL);
        if (NT_SUCCESS(status)) { *version = IF_PAD_ABI; written = sizeof(*version); }
    } else if (code == IF_PAD_IOCTL_START && inLen == 0 && outLen == 0) {
        status = StartPad(device, ctx);
    } else if (code == IF_PAD_IOCTL_STOP && inLen == 0 && outLen == 0) {
        StopPad(ctx);
        status = STATUS_SUCCESS;
    } else if (code == IF_PAD_IOCTL_REPORT && inLen == sizeof(IF_PAD_REPORT) && outLen == 0) {
        IF_PAD_REPORT *report;
        status = WdfRequestRetrieveInputBuffer(request, sizeof(*report), (PVOID *)&report, NULL);
        if (NT_SUCCESS(status)) {
            if (ctx->Vhf == NULL) status = STATUS_INVALID_DEVICE_STATE;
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
    if (!ctx->Removing && ctx->Vhf != NULL && ctx->NeedsNeutral) {
        if (KeQueryInterruptTime() - ctx->LastReport >= 10000000ULL &&
            NT_SUCCESS(Neutral(ctx))) ctx->NeedsNeutral = FALSE;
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
        StopPad(ctx);
        WdfWaitLockRelease(ctx->Lock);
    }
    if (ctx->Timer != NULL) WdfTimerStop(ctx->Timer, TRUE);
}

NTSTATUS PadAdd(WDFDRIVER driver, PWDFDEVICE_INIT init)
{
    WDFDEVICE device;
    WDF_OBJECT_ATTRIBUTES attributes, child;
    WDF_FILEOBJECT_CONFIG files;
    WDF_IO_QUEUE_CONFIG queue;
    WDF_TIMER_CONFIG timer;
    PAD_CONTEXT *ctx;
    NTSTATUS status;
    DECLARE_CONST_UNICODE_STRING(name, L"\\Device\\InputForgePad");
    DECLARE_CONST_UNICODE_STRING(link, L"\\DosDevices\\Global\\InputForgePad");
    /* Local interactive users + SYSTEM/admin only; exclusive owner. */
    DECLARE_CONST_UNICODE_STRING(sddl, L"D:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;GRGW;;;IU)");
    UNREFERENCED_PARAMETER(driver);
    WdfDeviceInitSetDeviceType(init, IF_PAD_DEVICE_TYPE);
    WdfDeviceInitSetCharacteristics(init, FILE_DEVICE_SECURE_OPEN, TRUE);
    WdfDeviceInitSetExclusive(init, TRUE);
    WdfDeviceInitSetIoType(init, WdfDeviceIoBuffered);
    status = WdfDeviceInitAssignName(init, &name);
    if (!NT_SUCCESS(status)) return status;
    status = WdfDeviceInitAssignSDDLString(init, &sddl);
    if (!NT_SUCCESS(status)) return status;
    WDF_FILEOBJECT_CONFIG_INIT(&files, PadOpen, WDF_NO_EVENT_CALLBACK, PadClose);
    WdfDeviceInitSetFileObjectConfig(init, &files, WDF_NO_OBJECT_ATTRIBUTES);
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
