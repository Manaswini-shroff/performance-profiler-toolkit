# Windows Debugging with WinDbg — A Practical Guide

A hands-on reference for diagnosing crashes, memory leaks, deadlocks, and performance problems on Windows using WinDbg. Written for systems engineers who need to go beyond application-level profiling and inspect the raw state of a process or the kernel.

---

## Table of Contents

1. [Introduction](#1-introduction)
2. [Setting Up WinDbg](#2-setting-up-windbg)
3. [Crash Dump Types](#3-crash-dump-types)
4. [Debugging a Blue Screen (BSOD)](#4-debugging-a-blue-screen-bsod)
5. [Debugging a Memory Leak](#5-debugging-a-memory-leak)
6. [Debugging a Deadlock](#6-debugging-a-deadlock)
7. [Debugging High CPU Usage](#7-debugging-high-cpu-usage)
8. [Debugging a Handle Leak](#8-debugging-a-handle-leak)
9. [Common WinDbg Commands Reference](#9-common-windbg-commands-reference)
10. [Integration with Performance Profiler Toolkit](#10-integration-with-performance-profiler-toolkit)

---

## 1. Introduction

### When WinDbg Is the Right Tool

Most performance issues can be diagnosed with application-level profilers — CPU sampling, memory trackers, and the tooling in this repository. But certain classes of problems live below that layer:

| Problem | Better tool |
|---|---|
| "Which function is slow?" | CPU profiler, ETW, sampling profiler |
| "Why did the process crash with 0xC0000005?" | **WinDbg** |
| "Why is the kernel bugchecking?" | **WinDbg (kernel mode)** |
| "Where exactly is memory leaking at the allocation level?" | **WinDbg + UMDH** |
| "Two threads are deadlocked — which locks and in what order?" | **WinDbg** |
| "A driver is corrupting pool memory" | **WinDbg + Driver Verifier** |

WinDbg gives you raw access to process and kernel state: every thread's register context, every heap allocation's metadata, every lock's owner. When something has already gone wrong — a crash dump sitting on disk, a hung process — WinDbg is how you perform the post-mortem.

### User-Mode vs. Kernel-Mode

- **User-mode debugging** (`windbg -p <pid>` or opening a `.dmp` file): inspects a single process. You see its threads, heaps, handles, loaded DLLs.
- **Kernel-mode debugging** (`windbg -k` or opening a kernel/complete memory dump): inspects the entire OS. You see all processes, drivers, IRQLs, pool allocations, and the scheduler state.

This guide covers both, with the scenario clearly labeled.

---

## 2. Setting Up WinDbg

### Installation

**Option A — WinDbg Preview (recommended)**
Install from the Microsoft Store or via `winget`:
```
winget install Microsoft.WinDbg
```
WinDbg Preview has a modern UI, Time Travel Debugging (TTD) support, and a better source/disassembly window layout.

**Option B — Classic WinDbg from Windows SDK**
Install the "Debugging Tools for Windows" component from the [Windows SDK](https://developer.microsoft.com/en-us/windows/downloads/windows-sdk/). Installs to:
```
C:\Program Files (x86)\Windows Kits\10\Debuggers\x64\windbg.exe
```

### Symbol Configuration

Symbols are **critical**. Without them, stack traces show raw addresses instead of function names. Configure the symbol path before anything else:

```
.sympath srv*C:\Symbols*https://msdl.microsoft.com/download/symbols
.symfix+ C:\Symbols
.reload
```

This tells WinDbg to:
1. Check the local cache at `C:\Symbols` first.
2. Download missing PDBs from the Microsoft public symbol server.
3. Cache downloaded PDBs locally for future sessions.

For your own binaries, append your build server's symbol share:
```
.sympath+ \\buildserver\symbols
```

To verify symbols loaded correctly:
```
0:000> lm m ntdll
Browse full module list
start             end                 module name
00007ffa`1a600000 00007ffa`1a812000   ntdll      (pdb symbols)  c:\symbols\ntdll.pdb\...
```

If you see `(export symbols)` or `(no symbols)`, your symbol path is misconfigured.

**Noisy symbol loading** — when things aren't resolving, enable verbose output:
```
!sym noisy
.reload /f ntdll.dll
```

### Source Path

If you have source code and PDBs were built with source indexing:
```
.srcpath+ C:\src\myproject
```
WinDbg will open the source file and highlight the current line during stepping.

### Kernel-Mode Setup

For live kernel debugging of a test machine:

1. On the **target** (the machine to debug), enable debug mode:
   ```
   bcdedit /debug on
   bcdedit /dbgsettings net hostip:<debugger_ip> port:50000 key:1.2.3.4
   ```
2. On the **host** (your dev machine), launch:
   ```
   windbg -k net:port=50000,key=1.2.3.4
   ```

For analyzing kernel crash dumps (collected automatically to `C:\Windows\MEMORY.DMP`):
```
windbg -z C:\Windows\MEMORY.DMP
```

---

## 3. Crash Dump Types

### Comparison

| Dump Type | Contents | Typical Size | Collected By |
|---|---|---|---|
| **Minidump** (`.dmp`) | Thread stacks, loaded module list, exception record, partial memory | 256 KB – 5 MB | Windows Error Reporting, Task Manager |
| **Full user dump** | Entire process virtual address space | Same as process working set | `procdump -ma`, Task Manager "Create dump file" |
| **Kernel memory dump** | Kernel-mode memory (pool, stacks, loaded drivers), not user-mode pages | ~200 MB – 2 GB | Automatic on BSOD (`C:\Windows\MEMORY.DMP`) |
| **Complete memory dump** | All physical RAM | Same as installed RAM | BSOD (must configure in System → Advanced → Startup and Recovery) |
| **Active dump** | Kernel memory + user pages of processes relevant to the crash | Variable | Windows 10+ default for some configurations |

### When to Use Each

- **Minidump**: good enough for most application crashes — you get the exception code, faulting instruction, and call stacks. If you need heap data, it won't be there.
- **Full user dump**: needed for memory leak analysis (`!heap`), handle leak analysis (`!htrace`), or inspecting data structures in memory.
- **Kernel memory dump**: the standard for BSOD analysis. Contains everything you need in 95% of kernel crashes.
- **Complete memory dump**: needed only when the kernel dump is missing relevant pages (rare), or when debugging user-mode state from a kernel dump.

### Collection Methods

**Using Task Manager** (quick, interactive):
Right-click process → "Create dump file". Produces a full dump in `%LOCALAPPDATA%\Temp`.

**Using procdump** (scriptable, conditional):
```bash
# Capture immediately
procdump -ma myapp.exe

# Capture on unhandled exception
procdump -ma -e myapp.exe

# Capture when private bytes exceed 500 MB
procdump -ma -m 500 myapp.exe

# Capture on second-chance access violation
procdump -ma -e 1 -f C0000005 myapp.exe

# Capture 3 dumps, 10 seconds apart (for memory growth comparison)
procdump -ma -s 10 -n 3 myapp.exe
```

**Using Windows Error Reporting**:
Crashes automatically generate minidumps under:
```
C:\Users\<user>\AppData\Local\CrashDumps\
```
To force full dumps instead of minidumps, set this registry key:
```
HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\<exe name>
  DumpType (REG_DWORD) = 2
  DumpFolder (REG_EXPAND_SZ) = C:\CrashDumps
```

---

## 4. Debugging a Blue Screen (BSOD)

### Case Study: IRQL_NOT_LESS_OR_EQUAL (0x0000000A)

**Scenario**: A test machine running a custom filter driver (`StorPerf.sys`) blue-screens intermittently under heavy I/O load. The dump is collected automatically.

#### Step 1: Open the Dump

```
windbg -z C:\Windows\MEMORY.DMP
```

After symbols load, WinDbg prints the bugcheck on the status line. Run the automated analyzer first:

#### Step 2: `!analyze -v`

```
1: kd> !analyze -v
*******************************************************************************
*                                                                             *
*                        Bugcheck Analysis                                    *
*                                                                             *
*******************************************************************************

IRQL_NOT_LESS_OR_EQUAL (a)
An attempt was made to access a pageable (or completely invalid) address at an
interrupt request level (IRQL) that is too high.  This is usually caused by
drivers using improper addresses.
If a kernel debugger is available get the stack backtrace.
Arguments:
Arg1: ffffe001`4a37c010, memory referenced
Arg2: 0000000000000002, IRQL
Arg3: 0000000000000001, bitfield :
        bit 0 : value 0 = read operation, 1 = write operation
        bit 3 : value 0 = not an execute operation, 1 = execute operation
Arg4: fffff801`7c2a8156, address which referenced memory

Debugging Details:
------------------

WRITE_ADDRESS:  ffffe001`4a37c010

CURRENT_IRQL:  2

FAULTING_IP: 
StorPerf!CompletePendingIo+0x156
fffff801`7c2a8156 488901          mov     qword ptr [rcx],rax

DEFAULT_BUCKET_ID:  WIN8_DRIVER_FAULT

BUGCHECK_STR:  AV

PROCESS_NAME:  System

STACK_TEXT:  
ffff8c01`2ebc6918 nt!KeBugCheckEx
ffff8c01`2ebc6920 nt!KiBugCheckDispatch+0x69
ffff8c01`2ebc6a60 nt!KiPageFault+0x44a
ffff8c01`2ebc6bf8 StorPerf!CompletePendingIo+0x156
ffff8c01`2ebc6c80 StorPerf!IoCompletionDpc+0x89
ffff8c01`2ebc6d00 nt!KiExecuteAllDpcs+0x2b1
ffff8c01`2ebc6e70 nt!KiRetireDpcList+0x5f
ffff8c01`2ebc6fb0 nt!KiIdleLoop+0x5a

SYMBOL_NAME:  StorPerf!CompletePendingIo+0x156

MODULE_NAME:  StorPerf

IMAGE_NAME:  StorPerf.sys

FAILURE_BUCKET_ID:  AV_StorPerf!CompletePendingIo

OS_VERSION:  10.0.22621.1

BUILDLAB_STR:  ni_release
```

#### Step 3: Interpret the Arguments

- **Arg1** (`ffffe001`4a37c010`): The virtual address that was accessed. This is in the `ffffe001` range — a valid kernel address in the paged pool or session space.
- **Arg2** (`2`): The IRQL at the time of the fault. IRQL 2 = `DISPATCH_LEVEL`. At DISPATCH_LEVEL, page faults are fatal because the page fault handler runs at `PASSIVE_LEVEL` and cannot be invoked.
- **Arg3** (`1`): This was a **write** operation.
- **Arg4** (`fffff801`7c2a8156`): The instruction pointer — `StorPerf!CompletePendingIo+0x156`.

#### Step 4: Examine the Faulting Code

```
1: kd> u fffff801`7c2a8156 L5
StorPerf!CompletePendingIo+0x156:
fffff801`7c2a8156 488901          mov     qword ptr [rcx],rax
fffff801`7c2a8159 488b4b08        mov     rcx,qword ptr [rbx+8]
fffff801`7c2a815d e89efcffff      call    StorPerf!FreePendingEntry+0x0
fffff801`7c2a8162 eb0a            jmp     StorPerf!CompletePendingIo+0x16e
fffff801`7c2a8164 488b4b10        mov     rcx,qword ptr [rbx+10h]
```

The `mov qword ptr [rcx], rax` instruction wrote to the address in `rcx`. Let's check what `rcx` was:

```
1: kd> .frame /r
rax=0000000000000000 rbx=ffffe001`4a37bfa0 rcx=ffffe001`4a37c010
rdx=0000000000000001 rsi=ffffe001`4a37bfe0 rdi=fffff801`7c2b1000
rip=fffff801`7c2a8156 rsp=ffff8c01`2ebc6bf8 rbp=ffff8c01`2ebc6c40
 r8=0000000000000000  r9=0000000000000000 r10=fffff801`55e17b80
r11=ffff8c01`2ebc6900 r12=0000000000000000 r13=ffffe001`4a380000
r14=0000000000000002 r15=0000000000000000
```

`rcx` = `ffffe001`4a37c010` — this is the same address from Arg1. Let's check if this memory is paged:

```
1: kd> !pool ffffe001`4a37c010
Pool page ffffe001`4a37c010 region is Paged pool
 ffffe001`4a37c000 size:   80 previous size:    0  (Allocated)  Io   - Irp
```

**Root cause confirmed**: `CompletePendingIo` runs inside a DPC routine (`IoCompletionDpc`), which executes at `DISPATCH_LEVEL` (IRQL 2). It is writing to a pointer that resides in **paged pool**. When the page backing that address was swapped out, the CPU raised a page fault. Since page faults cannot be serviced at DISPATCH_LEVEL, the kernel bugchecked.

#### Step 5: Examine the Module

```
1: kd> lm vm StorPerf
Browse full module list
start             end                 module name
fffff801`7c2a0000 fffff801`7c2b8000   StorPerf   (private pdb symbols)
    Loaded symbol image file: StorPerf.sys
    Image path: \SystemRoot\system32\drivers\StorPerf.sys
    Image name: StorPerf.sys
    Browse all global symbols  functions  data
    Timestamp:        Thu Nov 14 09:23:17 2024
    CheckSum:         0001A3F0
    ImageSize:        00018000
    Translations:     0000.04b0 0000.04e9 0409.04b0 0409.04e9
    Information from resource tables:
        CompanyName:      Contoso Ltd.
        ProductVersion:   1.0.3.0
        FileVersion:      1.0.3.0
```

#### Step 6: Resolution

The DPC completion routine must not touch paged pool. Two fixes:

1. **Allocate the IRP tracking structure from NonPagedPoolNx** instead of PagedPool:
   ```c
   // BEFORE (buggy):
   pEntry = ExAllocatePool2(POOL_FLAG_PAGED, sizeof(PENDING_IO_ENTRY), 'fPrS');
   
   // AFTER (fixed):
   pEntry = ExAllocatePool2(POOL_FLAG_NON_PAGED, sizeof(PENDING_IO_ENTRY), 'fPrS');
   ```

2. **Or**, queue a work item from the DPC to complete the operation at `PASSIVE_LEVEL`:
   ```c
   IoQueueWorkItem(pWorkItem, CompletePendingIoWorker, DelayedWorkQueue, pContext);
   ```

---

## 5. Debugging a Memory Leak

### Case Study: Process Private Bytes Growing Unbounded

**Scenario**: `DataIngestService.exe` starts at ~60 MB private bytes and grows by approximately 15 MB/hour. After 3 days it reaches 1.1 GB and the machine starts paging heavily.

#### Step 1: Enable User-Mode Stack Trace Database

Before capturing dumps, enable allocation stack tracing with `gflags` so that `!heap` can show you *where* allocations came from:

```
gflags /i DataIngestService.exe +ust
```

Then restart the service. This adds modest overhead (~10-15%) but records the call stack for every heap allocation.

#### Step 2: Capture Two Snapshots with UMDH

```bash
# Set symbol path for UMDH
set _NT_SYMBOL_PATH=srv*C:\Symbols*https://msdl.microsoft.com/download/symbols

# Snapshot 1: shortly after startup (baseline)
umdh -pn:DataIngestService.exe -f:snap1.log

# Wait 2 hours for the leak to accumulate
timeout /t 7200

# Snapshot 2
umdh -pn:DataIngestService.exe -f:snap2.log

# Generate diff
umdh snap1.log snap2.log > diff.log
```

#### Step 3: Examine the UMDH Diff

```
// diff.log (excerpt)

+  154280 ( 198640 -  44360)    512 allocs	BackTrace00A47
+   512 (   512 -      0)      1 allocs	BackTrace00A47
Total increase == 154280 bytes

ntdll!RtlAllocateHeap+0x00000274
MSVCR140!malloc+0x0000005E
DataIngestService!TelemetryBuffer::Append+0x0000004A
DataIngestService!MetricsCollector::CollectCpuSample+0x000000B2
DataIngestService!CollectionLoop::Execute+0x00000127
KERNEL32!BaseThreadInitThunk+0x00000014
ntdll!RtlUserThreadStart+0x00000021
```

This tells us: **154,280 bytes** were allocated through `TelemetryBuffer::Append` (called from `CollectCpuSample`) between snapshots, across **512 allocations**. These allocations were never freed.

#### Step 4: WinDbg Heap Analysis

Open a full dump captured at the high-watermark:

```
0:000> !heap -s
 Heap     Flags   Reserv  Commit  Virt   Free  List   UCR  Virt  Lock  Fast
                    (k)     (k)    (k)     (k) length      blocks cont. heap
00e30000 00000002  524288 487620 524288  18432   847     5    0      0   LFH
00010000 00008000      64      4     64      2     1     1    0      0
00e00000 00001002    1088    212   1088     38    10     2    0      0   LFH
---------------------------------------------------------------------------
                    525440 487836 525440  18472
```

The process heap (`00e30000`) has committed **487 MB**. Let's look at allocation statistics:

```
0:000> !heap -stat -h 00e30000
 heap @ 00e30000
group-by: TOTSIZE  max-display: 20
    size     #blocks     total     ( %) (percent of total busy bytes)
    130      5a3c2    6dcf960     (23.09) 
    48       3b7e1    10a0e48      (3.53)
    80       1f4c2     fa6100      (3.33)
    20       6e8a0     dd1400      (2.95)
    258        3e21     989b58      (2.03)
```

The top bucket: allocations of size `0x130` (304 bytes), **369,602 blocks**, totaling **115 MB**. This is the telemetry buffer entry size.

```
0:000> !heap -flt s 130
    _HEAP @ e30000
      HEAP_ENTRY Size Prev Flags    UserPtr UserSize - state
        00e35a40 002a 0000  [00]   00e35a58    00130 - (busy)
        00e35b80 002a 002a  [00]   00e35b98    00130 - (busy)
        00e35cc0 002a 002a  [00]   00e35cd8    00130 - (busy)
        ...
```

Pick one and get its allocation stack trace:

```
0:000> !heap -p -a 00e35a58
    address 00e35a58 found in
    _HEAP @ e30000
      HEAP_ENTRY Size Prev Flags    UserPtr UserSize - state
        00e35a40 002a 0000  [00]   00e35a58    00130 - (busy)
    7ffa1a68ae64 ntdll!RtlAllocateHeap+0x00000274
    7ffa0c2b5e3e MSVCR140!malloc+0x0000005E
    7ff612a4804a DataIngestService!TelemetryBuffer::Append+0x0000004A
    7ff612a470b2 DataIngestService!MetricsCollector::CollectCpuSample+0x000000B2
    7ff612a46127 DataIngestService!CollectionLoop::Execute+0x00000127
    7ffa19e97034 KERNEL32!BaseThreadInitThunk+0x00000014
    7ffa1a657e51 ntdll!RtlUserThreadStart+0x00000021
```

Matches the UMDH output exactly. The leak is in `TelemetryBuffer::Append` — it allocates 304-byte entries each collection cycle and never frees them.

#### Step 5: Root Cause

Reviewing the source, `TelemetryBuffer` appends metric samples into a linked list. The list is only cleared on service shutdown (`OnStop()`). It is never drained after the metrics are uploaded. Over 3 days with a 1-second collection interval, that is ~259,200 allocations × 304 bytes = ~79 MB from this single call path alone (the actual number is higher because other collection routines have the same pattern).

#### Step 6: Fix

```cpp
// In UploadMetrics():
bool TelemetryBuffer::UploadMetrics() {
    ScopedLock lock(m_mutex);
    bool ok = m_transport->Send(m_entries);
    if (ok) {
        // ADDED: free entries after successful upload
        for (auto* entry : m_entries) {
            delete entry;
        }
        m_entries.clear();
    }
    return ok;
}
```

Better yet, replace the raw `new`/`delete` with `std::vector<MetricEntry>` (value semantics, no manual memory management).

---

## 6. Debugging a Deadlock

### Case Study: Application Hangs at 0% CPU

**Scenario**: `AnalyticsEngine.exe` stops responding to HTTP requests. Task Manager shows the process is alive but consuming 0% CPU. Threads are stuck waiting.

#### Step 1: Capture a Dump of the Hung Process

```
procdump -ma AnalyticsEngine.exe hung_analytics.dmp
```

#### Step 2: Check Thread Run Times

```
0:000> !runaway
 User Mode Time
  Thread       Time
   4:1a3c      0 days 0:12:34.567
   0:19f8      0 days 0:04:12.890
   7:1b40      0 days 0:00:00.015
   3:1a28      0 days 0:00:00.015
   5:1a90      0 days 0:00:00.000
   6:1af4      0 days 0:00:00.000
   1:1a04      0 days 0:00:00.000
   2:1a14      0 days 0:00:00.000
```

None of the threads have accumulated CPU time recently — consistent with a hang, not a spin.

#### Step 3: Show All Critical Sections

```
0:000> !locks

CritSec AnalyticsEngine!g_DataStoreLock+0 at 00007ff7`a1234560
    WaiterWoken        No
    LockCount          2
    RecursionCount     1
    OwningThread       1a3c
    EntryCount         0
    ContentionCount    47
*** Locked

CritSec AnalyticsEngine!g_IndexLock+0 at 00007ff7`a1234600
    WaiterWoken        No
    LockCount          1
    RecursionCount     1
    OwningThread       19f8
    EntryCount         0
    ContentionCount    31
*** Locked
```

Two critical sections are locked. Thread `1a3c` owns `g_DataStoreLock`. Thread `19f8` owns `g_IndexLock`.

#### Step 4: Examine Thread Stacks

```
0:000> ~4s
0:004> kb
 # RetAddr           : Args to Child                                                           : Call Site
00 00007ffa`1a68b3e4 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : ntdll!NtWaitForSingleObject+0x14
01 00007ffa`1a688f2e : 00000000`00000000 00007ff7`a1234600 00000000`00000000 00000000`00000000 : ntdll!RtlpWaitOnCriticalSection+0x44
02 00007ffa`1a688dca : 00007ff7`a1234600 00000000`00000000 00000000`00000000 00000000`00000000 : ntdll!RtlpEnterCriticalSectionContended+0x1e
03 00007ff7`a0fe1a47 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : ntdll!RtlEnterCriticalSection+0x2a
04 00007ff7`a0fe0d82 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : AnalyticsEngine!DataStore::RebuildIndex+0x47
05 00007ff7`a0fe08c1 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : AnalyticsEngine!DataStore::ProcessBatch+0x112
```

Thread `1a3c` (which owns `g_DataStoreLock`) is **waiting to enter `g_IndexLock`** (address `00007ff7`a1234600`), inside `RebuildIndex`.

```
0:000> ~0s
0:000> kb
 # RetAddr           : Args to Child                                                           : Call Site
00 00007ffa`1a68b3e4 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : ntdll!NtWaitForSingleObject+0x14
01 00007ffa`1a688f2e : 00000000`00000000 00007ff7`a1234560 00000000`00000000 00000000`00000000 : ntdll!RtlpWaitOnCriticalSection+0x44
02 00007ffa`1a688dca : 00007ff7`a1234560 00000000`00000000 00000000`00000000 00000000`00000000 : ntdll!RtlpEnterCriticalSectionContended+0x1e
03 00007ff7`a0fe2b91 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : ntdll!RtlEnterCriticalSection+0x2a
04 00007ff7`a0fe2234 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : AnalyticsEngine!IndexManager::CompactIndex+0x61
05 00007ff7`a0fe1fc0 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : AnalyticsEngine!IndexManager::Maintenance+0x94
```

Thread `19f8` (which owns `g_IndexLock`) is **waiting to enter `g_DataStoreLock`** (address `00007ff7`a1234560`), inside `CompactIndex`.

#### Step 5: Confirm the Deadlock

| Thread | Owns | Waits For |
|--------|------|-----------|
| `1a3c` | `g_DataStoreLock` | `g_IndexLock` |
| `19f8` | `g_IndexLock` | `g_DataStoreLock` |

Classic **ABBA deadlock** — a circular wait on two locks acquired in opposite order.

#### Step 6: Resolution

Establish a global lock ordering. For example, always acquire `g_DataStoreLock` before `g_IndexLock`:

```cpp
// In CompactIndex: acquire in correct order
void IndexManager::CompactIndex() {
    EnterCriticalSection(&g_DataStoreLock);  // Lock A first
    EnterCriticalSection(&g_IndexLock);       // Then Lock B
    // ... work ...
    LeaveCriticalSection(&g_IndexLock);
    LeaveCriticalSection(&g_DataStoreLock);
}
```

Or better: reduce the scope of locking so both locks are never held simultaneously, or use a single coarser lock if the contention is acceptable.

---

## 7. Debugging High CPU Usage

### Case Study: Process Pegs One Core at 100%

**Scenario**: `ReportGenerator.exe` normally completes in 30 seconds, but has been running for 20 minutes with one thread consuming an entire core.

#### Step 1: Capture a Dump (or Attach Live)

```bash
procdump -ma ReportGenerator.exe highcpu.dmp
```

#### Step 2: Identify the Hot Thread

```
0:000> !runaway
 User Mode Time
  Thread       Time
   3:2f10      0 days 0:19:47.234
   0:2edc      0 days 0:00:01.453
   1:2ef4      0 days 0:00:00.031
   2:2f08      0 days 0:00:00.015
   4:2f1c      0 days 0:00:00.000
```

Thread 3 (TID `2f10`) has consumed almost 20 minutes of CPU time. Everything else is negligible.

#### Step 3: Examine the Hot Thread's Stack

```
0:000> ~3s
0:003> kb
 # RetAddr           : Args to Child                                                           : Call Site
00 00007ff7`b2f04a1c : 000001cf`44f20000 00000000`000f4240 00000000`00000000 00000000`00000000 : ReportGenerator!RecordMatcher::Compare+0x38
01 00007ff7`b2f047b5 : 000001cf`44f20000 000001cf`45120000 00000000`000f4240 00000000`00000000 : ReportGenerator!RecordMatcher::FindDuplicates+0x9c
02 00007ff7`b2f03e20 : 000001cf`44f00080 00000000`00000000 00000000`00000000 00000000`00000000 : ReportGenerator!ReportBuilder::DeduplicateRecords+0x45
03 00007ff7`b2f03110 : 000001cf`44f00080 00000000`00000000 00000000`00000000 00000000`00000000 : ReportGenerator!ReportBuilder::Generate+0x120
04 00007ffa`19e97034 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : KERNEL32!BaseThreadInitThunk+0x14
05 00007ffa`1a657e51 : 00000000`00000000 00000000`00000000 00000000`00000000 00000000`00000000 : ntdll!RtlUserThreadStart+0x21
```

The thread is in `FindDuplicates` calling `Compare` in a tight loop.

#### Step 4: Inspect the Loop Parameters

```
0:003> dv
           this = 0x000001cf`44f10040
      pRecordSet = 0x000001cf`44f20000
         nCount = 0xf4240
              i = 0x7a0c3
              j = 0x7a0c4
```

`nCount` = `0xF4240` = **1,000,000 records**. The function is running an O(n²) nested-loop comparison. At 1 million records, that is 10¹² comparisons. This will take hours.

#### Step 5: Confirm with Multiple Samples

Break in several times to confirm the thread is always in the same function (not just passing through once):

```
0:003> .time
Debug session time: Thu Nov 14 14:23:17.000 2024
System Uptime: 5 days 3:42:10.123
Process Uptime: 0 days 0:20:14.567
  Kernel time: 0 days 0:00:02.109
  User time:   0 days 0:19:48.890
```

Almost all process time is user-mode computation. Combined with the O(n²) algorithm on a million rows, this is the root cause.

#### Step 6: Resolution

Replace the brute-force duplicate detection with a hash-based approach:

```cpp
// BEFORE: O(n^2)
for (int i = 0; i < nCount; i++)
    for (int j = i + 1; j < nCount; j++)
        if (Compare(records[i], records[j]) == 0)
            MarkDuplicate(j);

// AFTER: O(n) average case
std::unordered_set<uint64_t> seen;
for (int i = 0; i < nCount; i++) {
    uint64_t hash = ComputeHash(records[i]);
    if (!seen.insert(hash).second)
        MarkDuplicate(i);
}
```

---

## 8. Debugging a Handle Leak

### Case Study: Handle Count Growing Without Bound

**Scenario**: Task Manager shows `PipelineService.exe` with 48,000+ handles and rising. Normal baseline is ~300 handles. Eventually the system hits the per-process handle limit and new operations fail with `STATUS_INSUFFICIENT_RESOURCES`.

#### Step 1: Check Handle Counts by Type

```
0:000> !handle 0 0
48,127 Handles
Type            	Count
Event           	47,682
Thread          	12
File            	198
Section         	45
Key             	87
Mutant          	6
Directory       	4
...
```

**47,682 Event handles** — that's the leak. Someone is calling `CreateEvent` without `CloseHandle`.

#### Step 2: Enable Handle Tracing

For a live debugging session (or configure before restart):

```
0:000> !htrace -enable
Handle tracing enabled.
Handle tracing information snapshot successfully taken.
```

Let the application run for a minute, then:

```
0:000> !htrace -diff
Handle tracing information snapshot successfully taken.
0x1424 new handles created since the previous snapshot

--------------------------------------
Handle = 0x0000000000003a7c - OPEN
Thread ID = 0x00001e40, Process ID = 0x00002b1c

0x00007ffa1a62a1e0: ntdll!NtCreateEvent+0x0000000000000014
0x00007ffa0c8c5431: KERNELBASE!CreateEventW+0x0000000000000071
0x00007ff7c41a2f83: PipelineService!TaskScheduler::SubmitTask+0x0000000000000043
0x00007ff7c41a1b27: PipelineService!Pipeline::ProcessItem+0x00000000000000A7
0x00007ff7c41a0de5: PipelineService!Pipeline::RunLoop+0x0000000000000125
0x00007ffa19e97034: KERNEL32!BaseThreadInitThunk+0x0000000000000014
0x00007ffa1a657e51: ntdll!RtlUserThreadStart+0x0000000000000021
--------------------------------------

... (1424 identical stacks)
```

Every single leaked handle is created in `TaskScheduler::SubmitTask`.

#### Step 3: Root Cause

```cpp
void TaskScheduler::SubmitTask(Task* pTask) {
    HANDLE hEvent = CreateEvent(NULL, TRUE, FALSE, NULL);  // Created here
    pTask->SetCompletionEvent(hEvent);
    EnqueueTask(pTask);
    // BUG: when task completes, nobody closes hEvent
}
```

The completion event is signaled when the task finishes, but `CloseHandle` is never called.

#### Step 4: Fix

```cpp
void TaskScheduler::OnTaskComplete(Task* pTask) {
    SetEvent(pTask->GetCompletionEvent());
    // ... notify waiters ...
    
    // ADDED: close the event handle after all waiters have been released
    CloseHandle(pTask->GetCompletionEvent());
    pTask->SetCompletionEvent(NULL);
}
```

#### Step 5: Verification

After deploying the fix, monitor with:
```
0:000> !handle 0 0
317 Handles
Type            	Count
Event           	24
Thread          	12
File            	148
...
```

Handle count stable at ~300 over 72 hours.

---

## 9. Common WinDbg Commands Reference

### Execution Control

| Command | Description |
|---------|-------------|
| `g` | Go — continue execution |
| `p` | Step over — execute one source line or instruction |
| `t` | Step into — step into function calls |
| `gu` | Go up — execute until the current function returns |
| `bp <addr>` | Set a software breakpoint |
| `bp MyModule!MyFunc` | Breakpoint by symbol name |
| `bu MyModule!MyFunc` | Unresolved breakpoint (resolves when module loads) |
| `ba w4 <addr>` | Hardware breakpoint — break on 4-byte write to address |
| `bl` | List all breakpoints |
| `bc *` | Clear all breakpoints |
| `.restart` | Restart the debug target |
| `q` | Quit the debugger |

### Stack and Threads

| Command | Description |
|---------|-------------|
| `k` | Stack trace (return addresses only) |
| `kb` | Stack trace with first 3 parameters |
| `kp` | Stack trace with full parameters |
| `kn` | Stack trace with frame numbers |
| `~` | List all threads |
| `~*kb` | Stack trace for **all** threads |
| `~3s` | Switch to thread 3 |
| `.frame 2` | Select stack frame 2 for local variable inspection |
| `dv` | Display local variables in current frame |
| `dv /V` | Display local variables with addresses and types |

### Analysis Extensions

| Command | Description |
|---------|-------------|
| `!analyze -v` | Automatic crash/hang analysis with verbose output |
| `!analyze -hang` | Analyze for hang conditions specifically |
| `!locks` | Show all critical sections and their owners |
| `!cs -l` | Show only *locked* critical sections with details |
| `!runaway` | Per-thread cumulative CPU time (find hot/runaway threads) |
| `!runaway 2` | Per-thread elapsed time (find threads stuck waiting) |
| `!handle` | Summary of all handles in the process |
| `!handle 0 f Event` | Detailed info on all Event handles |
| `!htrace -enable` | Enable handle tracing (stack trace per open/close) |
| `!htrace -diff` | Show handles opened since last snapshot |

### Memory Inspection

| Command | Description |
|---------|-------------|
| `db <addr>` | Display bytes |
| `dw <addr>` | Display words (2 bytes) |
| `dd <addr>` | Display dwords (4 bytes) |
| `dq <addr>` | Display qwords (8 bytes) |
| `dc <addr>` | Display dwords + ASCII characters |
| `da <addr>` | Display ASCII string |
| `du <addr>` | Display Unicode string |
| `dps <addr>` | Display pointer-sized values with symbol resolution |
| `!address <addr>` | Describe what region of memory an address falls in |
| `!address -summary` | Full virtual address space summary |
| `!vprot <addr>` | Page protection for a specific address |

### Heap Analysis

| Command | Description |
|---------|-------------|
| `!heap -s` | Heap summary (all heaps, committed/reserved sizes) |
| `!heap -stat -h <heap>` | Allocation statistics grouped by size for one heap |
| `!heap -flt s <size>` | List all busy allocations of a specific size |
| `!heap -flt r <min> <max>` | List allocations in a size range |
| `!heap -p -a <addr>` | Show allocation stack trace (requires gflags +ust) |
| `!heap -l` | Detect leaked heap blocks (blocks with no references) |

### Kernel-Mode Specific

| Command | Description |
|---------|-------------|
| `!process 0 0` | List all processes (summary) |
| `!process 0 7` | All processes with full thread stacks |
| `!process <addr> 7` | Detailed info for one process |
| `!thread <addr>` | Detailed info for one thread |
| `!irql` | Show current IRQL |
| `!pool <addr>` | Identify pool type and tag for an address |
| `!poolused 2` | Pool usage sorted by total bytes |
| `!verifier` | Driver Verifier status and violations |
| `!object <addr>` | Display kernel object header |
| `!devnode 0 1` | Device tree |

### Modules and Symbols

| Command | Description |
|---------|-------------|
| `lm` | List all loaded modules |
| `lm vm <module>` | Verbose info for one module (version, timestamp, path) |
| `x MyModule!*Pattern*` | Search for symbols matching a wildcard pattern |
| `.reload` | Reload symbols (lazy) |
| `.reload /f` | Force-reload all symbols |
| `!sym noisy` | Enable verbose symbol resolution output |
| `!sym quiet` | Disable verbose symbol output |
| `.sympath` | Show current symbol path |
| `.sympath+ <path>` | Append to symbol path |
| `ln <addr>` | List nearest symbols to an address |

### Miscellaneous

| Command | Description |
|---------|-------------|
| `.time` | Show debug session time, system uptime, process uptime |
| `vertarget` | Show target OS version and machine info |
| `.bugcheck` | Display bugcheck code and parameters (kernel dump) |
| `.logopen <file>` | Log all debugger output to a file |
| `.logclose` | Close the log file |
| `.cls` | Clear the command window |
| `$$` | Comment (rest of line is ignored) |
| `.printf` | Formatted output (useful in scripts) |
| `.foreach` | Iterate over command output (scripting) |

---

## 10. Integration with Performance Profiler Toolkit

WinDbg and this profiler toolkit serve different layers of the same investigation workflow. Here is how they complement each other:

### The Investigation Funnel

```
+----------------------------------------------------+
|  1. Performance Profiler Toolkit                    |
|     - Identifies WHICH functions are slow           |
|     - Measures WHERE memory is allocated            |
|     - Detects bottleneck type (CPU/IO/Memory)       |
|     - Tracks regressions across builds              |
+----------------------------------------------------+
                        |
                   Need deeper?
                        |
                        v
+----------------------------------------------------+
|  2. ETW / xperf / WPA                              |
|     - System-wide tracing with microsecond timing   |
|     - Context switches, disk I/O, page faults       |
|     - Flame graphs across all processes             |
+----------------------------------------------------+
                        |
              Still unresolved? Crash?
                        |
                        v
+----------------------------------------------------+
|  3. WinDbg                                          |
|     - Exact state at crash moment                   |
|     - Heap block metadata and allocation stacks     |
|     - Lock ownership and wait chains                |
|     - Kernel pool and driver state                  |
+----------------------------------------------------+
```

### Practical Workflow Examples

**Scenario A: Slow Report Generation**
1. Run the sampling profiler from this toolkit: `profiler-toolkit profile --pid <pid> --duration 60`
2. The profiler identifies `RecordMatcher::FindDuplicates` consuming 94% of CPU time.
3. Attach WinDbg, break into the hot thread, examine `nCount` → discover it's processing 1M records with O(n²) logic.
4. Fix the algorithm, re-profile to confirm improvement.

**Scenario B: Memory Growth in a Service**
1. Use the memory profiler: `profiler-toolkit profile --pid <pid> --duration 3600 --interval 10`
2. The profiler detects Private Bytes growing linearly at 15 MB/hour.
3. Enable gflags + UMDH, capture two snapshots, diff to find the leaking call path.
4. Open full dump in WinDbg, use `!heap -stat` and `!heap -p -a` to confirm and get allocation-level detail.
5. Fix the leak, re-profile to verify memory is stable.

**Scenario C: Intermittent Crashes**
1. Configure `procdump -ma -e <process>.exe` to capture on exception.
2. After crash, open dump in WinDbg: `!analyze -v` identifies faulting module and instruction.
3. Use profiler toolkit to run before/after benchmarks to confirm the fix doesn't regress performance.

### Collecting Data for Both Tools

A useful pattern is to run the profiler toolkit in the background while WinDbg investigates interactively:

```bash
# Terminal 1: continuous profiling
profiler-toolkit profile --pid 5678 --duration 3600 --interval 5 --output baseline.json

# Terminal 2: attach WinDbg for interactive inspection
windbg -p 5678
```

The profiling JSON gives you the timeline view (CPU%, memory growth, I/O rates) while WinDbg gives you the point-in-time deep dive.

---

## Appendix: Quick Setup Checklist

Before a debugging session, ensure:

- [ ] Symbol path configured: `.sympath srv*C:\Symbols*https://msdl.microsoft.com/download/symbols`
- [ ] Source path set (if available): `.srcpath+ <path>`
- [ ] For memory leak investigations: `gflags /i <process>.exe +ust` and restart process
- [ ] For handle leak investigations: `!htrace -enable` after attaching
- [ ] procdump installed and on PATH for scripted dump collection
- [ ] Debugging Tools for Windows installed (includes `gflags.exe`, `umdh.exe`)
- [ ] If kernel debugging: target machine has `bcdedit /debug on` and debug transport configured
