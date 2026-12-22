# Case Study: Diagnosing a Windows Service Memory Leak

## Problem Statement

A Windows background service (`HealthMonitorService.exe`) deployed across a fleet of 200+ production machines exhibited steadily increasing memory consumption. The service, responsible for collecting system health telemetry and forwarding it to a central aggregation endpoint, was expected to run indefinitely with a stable ~45 MB memory footprint. Instead, operators observed Private Bytes growing linearly over time, reaching 1.2 GB after approximately 72 hours. At that point, the host machine began paging heavily, degrading performance for co-located workloads, and the service eventually failed with an out-of-memory condition (`STATUS_NO_MEMORY`, 0xC0000017).

The issue was initially reported as "server slowness" by application owners. It took correlating the timing of slowness reports with the service's memory growth curve to identify `HealthMonitorService.exe` as the root cause.

## Environment

| Component | Detail |
|---|---|
| **OS** | Windows 11 23H2 (Build 22631.2715) |
| **Hardware** | Intel Core i7-13700H, 16 GB DDR5, 512 GB NVMe SSD |
| **Service Runtime** | Native C++ (MSVC 19.37), linked against MSVCR140 |
| **Service Account** | LocalSystem |
| **Service Version** | 2.4.1 (build timestamp: 2024-10-28T14:12:00Z) |
| **Symbols** | Private PDBs available from internal symbol server |
| **Tools Used** | perfmon, procdump 11.0, gflags, UMDH, WinDbg Preview 1.2402 |

## Investigation

### Step 1: Confirm the Leak with Performance Monitor

Before diving into debugger tools, the first step was to confirm the leak quantitatively and rule out normal working-set growth.

Opened `perfmon.msc` and added the following counters for the `HealthMonitorService` process instance:

- `Process\Private Bytes` — total committed private memory (the primary leak indicator)
- `Process\Working Set` — physical memory pages currently resident
- `Process\Handle Count` — to rule out a handle leak as a contributing factor
- `Process\Thread Count` — to rule out thread leak

Configured logging interval to 15 seconds, collected for 24 hours.

**Results:**

| Metric | t=0 (startup) | t=12h | t=24h | Trend |
|---|---|---|---|---|
| Private Bytes | 44.8 MB | 232 MB | 420 MB | Linear growth, ~15.6 MB/hour |
| Working Set | 38.2 MB | 198 MB | 384 MB | Tracks Private Bytes closely |
| Handle Count | 287 | 291 | 294 | Stable (no handle leak) |
| Thread Count | 8 | 8 | 8 | Stable (no thread leak) |

The linear growth in Private Bytes with no flattening confirmed a classic memory leak. The working set tracking closely meant the leaked memory was actively being touched (not just committed and abandoned). Handle and thread counts were stable, narrowing the problem to heap allocations.

### Step 2: Capture Baseline and High-Watermark Dumps

Two full process dumps were captured to enable differential analysis:

```
:: Dump 1: captured at ~200 MB (shortly after confirming the leak)
procdump -ma -m 200 HealthMonitorService.exe C:\Dumps\healthmon_200mb.dmp

:: Wait approximately 2 hours for further growth
:: Dump 2: captured at ~230 MB
procdump -ma HealthMonitorService.exe C:\Dumps\healthmon_230mb.dmp
```

The `-ma` flag produces a full dump including all process memory, which is necessary for `!heap` analysis. A minidump would only contain thread stacks and loaded modules.

### Step 3: Enable User-Mode Stack Trace Database

To get allocation-level call stacks, the user-mode stack trace database (UST) must be enabled *before* the allocations occur. This instruments the heap allocator to record the call stack at each `HeapAlloc`/`malloc`/`new`.

```
gflags /i HealthMonitorService.exe +ust
```

Verified the setting:
```
C:\> gflags /i HealthMonitorService.exe
Current Registry Settings for HealthMonitorService.exe executable are: 00001000
    ust - Create user mode stack trace database
```

Then restarted the service to pick up the new flags:
```
net stop HealthMonitorService
net start HealthMonitorService
```

**Important**: `gflags +ust` adds overhead — each heap allocation records a stack trace into an in-process database. This typically costs 10-20% memory overhead and a small CPU cost. It should be enabled on a test machine or during a maintenance window, not permanently in production.

### Step 4: UMDH Differential Analysis

With UST enabled on the restarted service, two UMDH snapshots were taken one hour apart:

```
:: Ensure UMDH can resolve symbols
set _NT_SYMBOL_PATH=srv*C:\Symbols*https://msdl.microsoft.com/download/symbols;\\buildserver\symbols\HealthMonitorService

:: Snapshot 1: baseline (service has been running ~10 minutes)
umdh -pn:HealthMonitorService.exe -f:C:\Dumps\umdh_snap1.log

:: Wait 1 hour
timeout /t 3600

:: Snapshot 2: after leak accumulation
umdh -pn:HealthMonitorService.exe -f:C:\Dumps\umdh_snap2.log

:: Generate diff — shows allocations that grew between snapshots
umdh C:\Dumps\umdh_snap1.log C:\Dumps\umdh_snap2.log > C:\Dumps\umdh_diff.log
```

#### UMDH Diff Output (key excerpt):

```
+  15287680 ( 15631360 -    343680)   51200 allocs	BackTrace0042B7
+     51200 (    51200 -         0)
Total increase == 15287680

ntdll!RtlAllocateHeap+0x00000274
MSVCR140!malloc+0x0000005E
HealthMonitorService!TelemetryBuffer::AppendSample+0x0000003E
HealthMonitorService!MetricsCollector::CollectCpuMetrics+0x000000C8
HealthMonitorService!MetricsCollector::RunCollectionCycle+0x00000074
HealthMonitorService!CollectionThread::ThreadProc+0x0000005A
KERNEL32!BaseThreadInitThunk+0x0000000000000014
ntdll!RtlUserThreadStart+0x0000000000000021
```

**Interpretation**: Between the two snapshots (1 hour apart), **15,287,680 bytes** (14.6 MB) of new allocations came through `TelemetryBuffer::AppendSample`, across **51,200 new allocation requests**. Each allocation is `15631360 / 51200 ≈ 305 bytes`. The collection interval is configured at 1 sample per ~70 milliseconds (14.3 Hz), which over 3600 seconds yields 51,429 samples — matching the 51,200 count almost exactly.

Additional leaking backtraces (smaller contributors):

```
+   3276800 (  3358720 -     81920)   10240 allocs	BackTrace0042C1
ntdll!RtlAllocateHeap+0x00000274
MSVCR140!malloc+0x0000005E
HealthMonitorService!TelemetryBuffer::AppendSample+0x0000003E
HealthMonitorService!MetricsCollector::CollectDiskMetrics+0x000000A4
HealthMonitorService!MetricsCollector::RunCollectionCycle+0x00000092
...

+   1638400 (  1679360 -     40960)    5120 allocs	BackTrace0042C9
ntdll!RtlAllocateHeap+0x00000274
MSVCR140!malloc+0x0000005E
HealthMonitorService!TelemetryBuffer::AppendSample+0x0000003E
HealthMonitorService!MetricsCollector::CollectNetworkMetrics+0x000000B6
HealthMonitorService!MetricsCollector::RunCollectionCycle+0x000000B0
...
```

All leaking paths converge on `TelemetryBuffer::AppendSample`. Different metric types call it at different rates (CPU metrics most frequently), but the leak mechanism is the same.

### Step 5: WinDbg Deep-Dive Analysis

Opened the high-watermark dump in WinDbg Preview for detailed heap inspection:

```
File → Open dump file → C:\Dumps\healthmon_230mb.dmp
```

#### 5a. Process Overview

```
0:000> vertarget
Windows 10 Version 22631 MP (8 procs) Free x64
Product: WinNt, suite: SingleUserTS
Edition build lab: 22621.1.amd64fre.ni_release.220506-1250
Machine Name:
Debug session time: Thu Nov 14 10:47:33.000 2024
System Uptime: 12 days 7:14:22.456
Process Uptime: 0 days 3:12:45.789
  Kernel time: 0 days 0:01:14.234
  User time:   0 days 0:08:47.567
```

#### 5b. Heap Summary

```
0:000> !heap -s
 Heap     Flags   Reserv  Commit  Virt   Free  List   UCR  Virt  Lock  Fast 
                    (k)     (k)    (k)     (k) length      blocks cont. heap 
01250000 00000002  262144 235820 262144  14208   412     4    0      0   LFH
00010000 00008000      64      4     64      2     1     1    0      0      
01200000 00001002    1088    196   1088     32     8     2    0      0   LFH
---------------------------------------------------------------------------
                   263296 236020 263296  14242
```

The process heap (`01250000`) has committed **235 MB**. With the LFH (Low Fragmentation Heap) active, we can drill into allocation statistics.

#### 5c. Allocation Statistics by Size

```
0:000> !heap -stat -h 01250000
 heap @ 01250000
group-by: TOTSIZE  max-display: 20
    size     #blocks     total     ( %) (percent of total busy bytes)
    131      37f42    47e55f2     (32.26) 
    148       a01c     e82510      (6.21)
    160       5017     781170      (3.21)
    20       4c8e0     999c00      (4.11)
    48       19a3f      b3ad48     (4.82)
    80       12f8c      97c600     (4.07)
    40        f21c      3c8700     (1.62)
    328        2d14      924330     (3.93)
    ...
```

The dominant bucket: size `0x131` (305 bytes), **229,186 blocks**, totaling **75.5 MB**. This is the telemetry sample allocation.

#### 5d. Inspect a Specific Allocation

```
0:000> !heap -flt s 131
    _HEAP @ 1250000
      HEAP_ENTRY Size Prev Flags    UserPtr UserSize - state
        0125a4c0 0028 0000  [00]   0125a4d8    00131 - (busy)
        0125a600 0028 0028  [00]   0125a618    00131 - (busy)
        0125a740 0028 0028  [00]   0125a758    00131 - (busy)
        ...
```

Get the allocation stack trace for one block:

```
0:000> !heap -p -a 0125a4d8
    address 0125a4d8 found in
    _HEAP @ 1250000
      HEAP_ENTRY Size Prev Flags    UserPtr UserSize - state
        0125a4c0 0028 0000  [00]   0125a4d8    00131 - (busy)
    7ffa1a68ae64 ntdll!RtlAllocateHeap+0x00000274
    7ffa0c2b5e3e MSVCR140!malloc+0x0000005E
    7ff7b8ca103e HealthMonitorService!TelemetryBuffer::AppendSample+0x0000003E
    7ff7b8ca00c8 HealthMonitorService!MetricsCollector::CollectCpuMetrics+0x000000C8
    7ff7b8c9f074 HealthMonitorService!MetricsCollector::RunCollectionCycle+0x00000074
    7ff7b8c9e05a HealthMonitorService!CollectionThread::ThreadProc+0x0000005A
    7ffa19e97034 KERNEL32!BaseThreadInitThunk+0x0000000000000014
    7ffa1a657e51 ntdll!RtlUserThreadStart+0x0000000000000021
```

Exactly matches the UMDH output. Every 70 ms, a 305-byte sample struct is `malloc`'d and appended to the buffer. After 3 hours, that is ~154,000 samples from CPU metrics alone, consuming ~47 MB.

#### 5e. Check for Unreferenced Blocks

```
0:000> !heap -l
Searching the memory for potential unreferenced busy blocks.
...
Scan found 198,247 potential unreferenced busy blocks.
```

198,247 heap blocks have no pointers referencing them from thread stacks or global data — classic leaked memory that the application can no longer reach (the linked-list pointers were overwritten as the list grew, leaving orphaned nodes from before the buffer was last compacted).

#### 5f. Confirm the Buffer Structure

```
0:000> dt HealthMonitorService!TelemetryBuffer 7ff7b8cb8040
   +0x000 m_mutex          : _RTL_CRITICAL_SECTION
   +0x028 m_pHead          : 0x000001cf`82f10040 TelemetrySample
   +0x030 m_pTail          : 0x000001cf`90a24f80 TelemetrySample
   +0x038 m_nCount         : 0x37f42
   +0x040 m_nMaxCount      : 0xffffffff
   +0x048 m_pTransport     : 0x000001cf`7e8a0100 HttpTransport
```

`m_nCount` = `0x37F42` = **229,122 entries**. `m_nMaxCount` = `0xFFFFFFFF` — there is no cap on buffer growth.

### Step 6: Root Cause Analysis

The investigation converged on the following root cause:

**`TelemetryBuffer::AppendSample` allocates a `TelemetrySample` struct (305 bytes) for every metric collection and appends it to a singly-linked list. The buffer is designed to be drained by the upload path (`TelemetryBuffer::Flush`), which serializes the samples into an HTTP POST body and sends them to the aggregation endpoint. However, `Flush` only serializes the data — it does not free the sample nodes or reset the list.**

The relevant code paths:

```cpp
// MetricsCollector.cpp — called every ~70ms
void MetricsCollector::CollectCpuMetrics() {
    TelemetrySample* pSample = (TelemetrySample*)malloc(sizeof(TelemetrySample));
    pSample->timestamp = GetTickCount64();
    pSample->metricType = METRIC_CPU;
    pSample->value = ReadCpuUtilization();
    pSample->pNext = nullptr;
    
    m_pBuffer->AppendSample(pSample);  // Appends to linked list
}

// TelemetryBuffer.cpp — called every 60 seconds by the upload thread
bool TelemetryBuffer::Flush() {
    ScopedLock lock(m_mutex);
    
    // Serialize all samples to JSON
    std::string payload = SerializeSamples(m_pHead, m_nCount);
    
    // Upload
    bool ok = m_pTransport->Post("/api/v1/telemetry", payload);
    
    // BUG: on success, the list is NOT freed.
    // The original developer likely intended to add cleanup here
    // but it was missed, possibly during a refactor.
    
    return ok;
}
```

The buffer was only freed in the service's `OnStop()` handler, which walks the list and calls `free()` on each node. Under normal operation (service running for days/weeks), `OnStop()` is never called, so the buffer grows without bound.

### Step 7: The Fix

The fix is straightforward — free the sample nodes after a successful upload:

```cpp
bool TelemetryBuffer::Flush() {
    ScopedLock lock(m_mutex);
    
    if (m_nCount == 0) {
        return true;  // Nothing to flush
    }
    
    // Serialize all samples to JSON
    std::string payload = SerializeSamples(m_pHead, m_nCount);
    
    // Upload
    bool ok = m_pTransport->Post("/api/v1/telemetry", payload);
    
    if (ok) {
        // FREE THE BUFFER after successful upload
        TelemetrySample* pCurrent = m_pHead;
        while (pCurrent != nullptr) {
            TelemetrySample* pNext = pCurrent->pNext;
            free(pCurrent);
            pCurrent = pNext;
        }
        m_pHead = nullptr;
        m_pTail = nullptr;
        m_nCount = 0;
    }
    // If upload failed, retain samples for retry on next cycle
    
    return ok;
}
```

**Additional hardening** applied in the same change:

1. **Added a maximum buffer size** (`m_nMaxCount = 100000`). If the buffer exceeds this limit (which would indicate upload failures), the oldest samples are dropped to prevent unbounded growth even when the upload endpoint is unreachable.

2. **Replaced raw `malloc`/`free` with `std::vector<TelemetrySample>`** in a follow-up refactor, eliminating the linked-list pointer management entirely:

```cpp
class TelemetryBuffer {
    std::mutex m_mutex;
    std::vector<TelemetrySample> m_samples;
    static constexpr size_t MAX_BUFFERED_SAMPLES = 100000;
    
public:
    void AppendSample(const TelemetrySample& sample) {
        std::lock_guard<std::mutex> lock(m_mutex);
        if (m_samples.size() >= MAX_BUFFERED_SAMPLES) {
            m_samples.erase(m_samples.begin(),
                            m_samples.begin() + (m_samples.size() / 2));
        }
        m_samples.push_back(sample);
    }
    
    bool Flush() {
        std::lock_guard<std::mutex> lock(m_mutex);
        if (m_samples.empty()) return true;
        
        std::string payload = SerializeSamples(m_samples);
        bool ok = m_pTransport->Post("/api/v1/telemetry", payload);
        if (ok) {
            m_samples.clear();      // Frees all sample memory
            m_samples.shrink_to_fit(); // Release reserved capacity
        }
        return ok;
    }
};
```

### Step 8: Verification

After deploying the fixed service (version 2.4.2):

#### 8a. Memory Stability Test

Ran the same 72-hour perfmon collection as Step 1:

| Metric | t=0 | t=24h | t=48h | t=72h |
|---|---|---|---|---|
| Private Bytes | 46.1 MB | 47.8 MB | 48.2 MB | 47.9 MB |
| Working Set | 39.4 MB | 41.2 MB | 41.5 MB | 41.1 MB |

Memory is now **stable** — fluctuating within a 2 MB band corresponding to the buffered samples between upload cycles (60-second flush interval × 14.3 Hz × 305 bytes ≈ 262 KB peak buffer size).

#### 8b. Functional Verification

- Confirmed telemetry data continues to arrive at the aggregation endpoint with no gaps.
- Confirmed `gflags /i HealthMonitorService.exe` shows `00000000` (UST flag removed after debugging).
- Confirmed no regression in CPU usage (steady at <1% CPU).

#### 8c. Fleet Rollout

Deployed to 10 canary machines for 1 week. Memory stable across all hosts. Full fleet rollout completed the following week with no issues reported.

## Timeline Summary

| Date | Action |
|---|---|
| Nov 7, 2024 | Initial report: "servers slow" from application team |
| Nov 8, 2024 | Correlated slowness with HealthMonitorService memory growth via perfmon |
| Nov 9, 2024 | Reproduced on test machine, captured perfmon data for 24 hours |
| Nov 10, 2024 | Enabled gflags +ust, captured UMDH snapshots, identified leaking call path |
| Nov 11, 2024 | WinDbg heap analysis confirmed root cause in TelemetryBuffer::Flush |
| Nov 12, 2024 | Fix implemented and code-reviewed |
| Nov 13, 2024 | Fix verified on test machine (72-hour stability test started) |
| Nov 16, 2024 | Stability test passed, deployed to canary |
| Nov 23, 2024 | Canary clean, full fleet rollout |

## Lessons Learned

### 1. Always Pair Allocations with Deallocations — Or Don't Manually Manage Memory

The root cause was a `malloc` without a corresponding `free` on the success path. This is one of the most common bug patterns in C/C++. The fix is simple in hindsight, but the bug survived code review because the allocation and the expected deallocation were in different functions, in different files, authored by different developers.

**Mitigation**: Use RAII containers (`std::vector`, `std::unique_ptr`) instead of raw memory management. The vector-based refactor makes the leak structurally impossible — `clear()` is unambiguous.

### 2. Establish Memory Baselines for Long-Running Services

This service was tested with short-duration runs during development (minutes, not days). The leak rate of 15 MB/hour is invisible in a 5-minute test. Long-running services need dedicated soak tests — 24-72 hours minimum — with perfmon counters monitored.

### 3. Set Upper Bounds on All Buffers

The original `m_nMaxCount = 0xFFFFFFFF` was effectively no limit. Even without the leak, this means a network outage (upload failures) would cause unbounded memory growth. Defensive programming requires a cap with a shedding policy (drop oldest, drop newest, or fail loudly).

### 4. Enable gflags +ust Early — Preferably in Dev/Test Environments

The UST overhead is modest (~10-15%). Enabling it routinely in test environments means you always have allocation stacks available when a leak surfaces, without needing to reproduce the issue a second time.

### 5. UMDH Differential Analysis Is the Fastest Path to a Heap Leak

While WinDbg's `!heap` commands are powerful, UMDH's snapshot-and-diff workflow is specifically designed for the "memory growing over time" problem. The diff output directly answers "what allocations grew?" — cutting through the noise of stable allocations. Use UMDH for the initial triage, then switch to WinDbg for deep confirmation.

### 6. perfmon Before Debuggers

The 10-minute perfmon session in Step 1 immediately confirmed the leak was in Private Bytes (not handles, not threads, not a file mapping growth) and established the growth rate. This narrowed the investigation before any heavyweight tooling was deployed. Always start with the cheapest observation.

## Tools Reference

| Tool | Purpose | Where to Get It |
|---|---|---|
| **perfmon** | Counter-based monitoring, trend analysis | Built into Windows |
| **procdump** | Conditional dump capture | [Sysinternals](https://learn.microsoft.com/en-us/sysinternals/downloads/procdump) |
| **gflags** | Enable/disable debugging features (UST, heap checking) | Windows SDK (Debugging Tools) |
| **UMDH** | Heap allocation diffing with stack traces | Windows SDK (Debugging Tools) |
| **WinDbg** | Full process/kernel state inspection | Microsoft Store or Windows SDK |
| **Performance Profiler Toolkit** | Application-level CPU/memory/IO profiling | This repository |
