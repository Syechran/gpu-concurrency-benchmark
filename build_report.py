import json
import os

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


BASE = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(BASE, "benchmark_results.json"), encoding="utf-8") as fh:
    DATA = json.load(fh)
with open(
    os.path.join(BASE, "gpu_orchestrator_fixed.py"), encoding="utf-8"
) as fh:
    CODE_TEXT = fh.read()

FULL = DATA["full_workload_results"]
PERF = DATA["performance_only_results"]


def exact(rows, prefix):
    for row in rows:
        if row["strategy"].startswith(prefix):
            return row
    raise KeyError(prefix)


FULL_BASE = exact(FULL, "1.")
FULL_CF32 = exact(FULL, "2.")
FULL_AMP = exact(FULL, "3.")
FULL_PAR = FULL[3]
PERF_BASE = exact(PERF, "1.")
PERF_CF32 = exact(PERF, "2.")
PERF_AMP = exact(PERF, "3.")
PERF_PAR = PERF[3]


def pct_change(new, old):
    return (new - old) / old * 100.0


doc = Document()

section = doc.sections[0]
section.page_width = Inches(8.27)
section.page_height = Inches(11.69)
section.left_margin = Inches(0.6)
section.right_margin = Inches(0.6)
section.top_margin = Inches(0.6)
section.bottom_margin = Inches(0.6)

styles = doc.styles
normal = styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(10.5)
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
normal.paragraph_format.space_after = Pt(4)
normal.paragraph_format.line_spacing = 1.08

for name, size, color in [
    ("Heading 1", 14, RGBColor(0x1F, 0x3F, 0x5F)),
    ("Heading 2", 12, RGBColor(0x1F, 0x3F, 0x5F)),
    ("Heading 3", 11, RGBColor(0x22, 0x22, 0x22)),
]:
    st = styles[name]
    st.font.name = "Times New Roman"
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = color
    st.paragraph_format.space_before = Pt(8)
    st.paragraph_format.space_after = Pt(3)

code_style = styles.add_style("CodeBlock", 1)
code_style.font.name = "Consolas"
code_style.font.size = Pt(7.0)
code_style._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
code_style.paragraph_format.space_after = Pt(0)
code_style.paragraph_format.space_before = Pt(0)
code_style.paragraph_format.line_spacing = 1.0

caption_style = styles.add_style("Caption2", 1)
caption_style.font.name = "Times New Roman"
caption_style.font.size = Pt(9)
caption_style.font.italic = True
caption_style.paragraph_format.space_after = Pt(6)


def add_page_number_footer():
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.append(fld_char1)
    run._r.append(instr)
    run._r.append(fld_char2)
    run.font.size = Pt(9)
    run.font.name = "Times New Roman"


add_page_number_footer()


def h1(text):
    doc.add_heading(text, level=1)


def h2(text):
    doc.add_heading(text, level=2)


def h3(text):
    doc.add_heading(text, level=3)


def para(text, bold=False, italic=False, size=None, align=None):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    if size:
        run.font.size = Pt(size)
    if align is not None:
        p.alignment = align
    return p


def bullet(text):
    p = doc.add_paragraph(text, style="List Bullet")
    p.paragraph_format.space_after = Pt(2)
    return p


def numbered(text):
    p = doc.add_paragraph(text, style="List Number")
    p.paragraph_format.space_after = Pt(2)
    return p


def caption(text):
    p = doc.add_paragraph(text, style="Caption2")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def add_table(headers, rows, widths=None, font_size=8.0):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = table.rows[0].cells
    for i, text in enumerate(headers):
        cell = hdr[i]
        cell.text = ""
        p = cell.paragraphs[0]
        run = p.add_run(text)
        run.bold = True
        run.font.size = Pt(font_size)
        run.font.name = "Times New Roman"
    for row in rows:
        cells = table.add_row().cells
        for i, text in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            run = p.add_run(str(text))
            run.font.size = Pt(font_size)
            run.font.name = "Times New Roman"
    if widths:
        for row in table.rows:
            for i, width in enumerate(widths):
                row.cells[i].width = Inches(width)
    return table


def add_code_block(text):
    for line in text.splitlines():
        p = doc.add_paragraph(style="CodeBlock")
        run = p.add_run(line if line else " ")
        run.font.name = "Consolas"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
        run.font.size = Pt(7.0)


# ---------------------------------------------------------------------------
# TITLE PAGE
# ---------------------------------------------------------------------------
for _ in range(4):
    doc.add_paragraph()
para(
    "CONCURRENCY AND PARALLEL COMPUTING ON GPU IN OPERATING SYSTEMS",
    bold=True,
    size=20,
    align=WD_ALIGN_PARAGRAPH.CENTER,
)
para(
    "Case Study Report - Operating Systems (COMP6716031)",
    size=12,
    align=WD_ALIGN_PARAGRAPH.CENTER,
)
doc.add_paragraph()
para("Group Members:", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
para(
    "SYECHRAN AQILLA FAJARPUTRA - 2802504270",
    align=WD_ALIGN_PARAGRAPH.CENTER,
)
para(
    "GERALD JORDAN KARIM - 2802436553",
    align=WD_ALIGN_PARAGRAPH.CENTER,
)
para(
    "MUHAMMAD RIZKI PRATAMA - 2802451075",
    align=WD_ALIGN_PARAGRAPH.CENTER,
)
doc.add_paragraph()
para(
    "Measurement environment: NVIDIA GeForce RTX 2050 (4 GiB VRAM, "
    "16 SMs), Windows (build 10.0.26100), Python 3.8.8, "
    "PyTorch 2.4.1+cu121.",
    italic=True,
    size=9.5,
    align=WD_ALIGN_PARAGRAPH.CENTER,
)
para(
    "All performance numbers in Section 4.6 are reproduced from "
    "benchmark_results.json generated by the code in Section 4.4.",
    italic=True,
    size=9.5,
    align=WD_ALIGN_PARAGRAPH.CENTER,
)
doc.add_page_break()

# ---------------------------------------------------------------------------
# TABLE OF CONTENTS
# ---------------------------------------------------------------------------
h1("Table of Contents")
toc_items = [
    "1. Background",
    "2. Literature Review / Theoretical Review",
    "    2.1 Chosen Workload, Dataset, and Execution Framework",
    "    2.2 Operating System Components and Hardware Interplay",
    "    2.3 Architectural Block Diagram: Process-to-GPU Execution Flow",
    "    2.4 Concurrency vs. Parallelism in GPU-Accelerated Workloads",
    "    2.5 Fundamental OS Theories Adapted in Modern AI Runtimes",
    "3. Weakness Analysis",
    "    3.1 Architectural and OS-Level Bottlenecks",
    "    3.2 Failure Modes in Concurrent and Parallel GPU Workloads",
    "4. Proposed Solution and Experimental Implementation",
    "    4.1 System Architecture, Priority Scheduling, and Synchronization Design",
    "    4.2 Memory Footprint Optimization Strategy",
    "    4.3 Fault Tolerance and Failure Handling Mechanism",
    "    4.4 Complete Python Implementation (PyTorch)",
    "    4.5 Code-to-Operating-System Concept Mapping",
    "    4.6 Experimental Results and Performance Evaluation",
    "5. References",
    "6. Appendix: Artificial Intelligence Use Declaration Form",
]
for item in toc_items:
    p = doc.add_paragraph(item)
    p.paragraph_format.space_after = Pt(2)
doc.add_page_break()

# ---------------------------------------------------------------------------
# 1. BACKGROUND
# ---------------------------------------------------------------------------
h1("1. Background")
para(
    "Modern artificial intelligence (AI) and deep learning workloads, ranging "
    "from real-time computer vision inference to large-scale model training, "
    "place extreme demands on underlying computer hardware and operating "
    "system (OS) abstractions. Unlike traditional CPU-bound applications that "
    "rely on sequential control flow and low-latency scalar instructions, deep "
    "neural networks execute dense matrix multiplications and tensor operations "
    "across thousands of parallel arithmetic cores on a Graphics Processing "
    "Unit (GPU)."
)
para(
    "A GPU does not operate autonomously. Every tensor allocation, disk read, "
    "host-to-device memory transfer, and kernel dispatch is orchestrated "
    "through a tight collaboration between user-space AI frameworks (such as "
    "PyTorch) [5], vendor runtime libraries (NVIDIA CUDA Runtime and GPU "
    "drivers) [4], and core OS kernel subsystems, specifically the CPU "
    "process/thread scheduler, the virtual memory manager, synchronization "
    "primitives, and the I/O subsystem [1], [2], [3]. When multiple AI "
    "inference or training tasks run simultaneously on a shared machine, naive "
    "execution can lead to resource contention: PCIe bandwidth bottlenecks, "
    "GPU Streaming Multiprocessor (SM) underutilization, host thread blocking, "
    "race conditions on shared telemetry structures, and fatal CUDA "
    "Out-of-Memory (OOM) failures."
)
para(
    "In this case study, acting as an AI engineering team at a research "
    "laboratory, we investigate how concurrency and parallelism operate across "
    "the CPU-GPU boundary [1], [4]. Using PyTorch and a ResNet-50 workload "
    "[5], we design, implement, and benchmark concurrent execution "
    "(multi-threaded asynchronous CUDA streams sharing a single GPU) against "
    "parallel execution (multi-process workers with isolated address spaces) "
    "[1], [4]. We further analyze how classical OS design principles (slab "
    "allocation, working-set memory management, priority scheduling, "
    "mutex/semaphore synchronization, and graceful fault recovery) are adapted "
    "within modern GPU runtimes to minimize Video RAM (VRAM) consumption and "
    "execution latency [1], [2], [5]."
)

# ---------------------------------------------------------------------------
# 2. LITERATURE REVIEW
# ---------------------------------------------------------------------------
h1("2. Literature Review / Theoretical Review")
h2("2.1 Chosen Workload, Dataset, and Execution Framework")
para(
    "To evaluate OS scheduling and memory management under controlled compute "
    "and memory pressure, the experimental configuration is defined as follows:"
)
bullet(
    "Execution Framework: PyTorch (with CUDA Runtime backend and automatic "
    "CPU fallback support for portability across Google Colab T4/L4 GPUs, "
    "local NVIDIA GPUs, and multi-core CPUs) [5]."
)
bullet(
    "Model Architecture: ResNet-50 with approximately 25.56 million parameters "
    "(about 97.5 MB for FP32 weights). The model is initialized with random "
    "weights (weights=None) and used in evaluation mode for inference only. It "
    "is therefore not a pretrained classifier; the experiment measures OS and "
    "runtime behavior, not prediction accuracy. ResNet-50 is chosen because "
    "its residual convolutional blocks create substantial intermediate "
    "activation maps while remaining small enough for reproducible "
    "multi-stream benchmarking."
)
bullet(
    "Dataset / Modality: Synthetic image-like tensors generated on the host "
    "with torch.randn, using per-task seeds, with shape (batch, 3, 224, 224) "
    "and dtype float32. No external CIFAR-10 or ImageNet image files are used; "
    "the workload is synthetic. The resolution stresses host-to-device (H2D) "
    "transfer bandwidth and GPU compute throughput in a controlled way."
)
bullet(
    "Workload Size: The fault-inclusive GPU workload has six tasks with a "
    "total of 88 submitted images: batch sizes 16, 8, 16, 8 (duplicate of the "
    "8-image task), 8 (corrupted with NaN), and 32 (OOM recovery test). After "
    "deduplication and validation, 72 unique valid images require inference "
    "(40 on GPU and 32 through the CPU fallback). The performance-only subset "
    "used in Section 4.6B has 48 submitted images and 40 unique valid images."
)

h2("2.2 Operating System Components and Hardware Interplay")
para(
    "Running an AI workload on a GPU requires continuous coordination across "
    "three primary OS subsystems and their corresponding hardware layers:"
)
numbered(
    "CPU Process and Thread Scheduler (for example Linux CFS/EEVDF): The OS "
    "kernel scheduler allocates CPU time slices to user-space Python processes "
    "and worker threads [1], [3]. Because GPU execution is asynchronous "
    "relative to the CPU, the host CPU thread acts as a control plane that "
    "prepares input batches, invokes CUDA Runtime API functions, and pushes "
    "kernel launch descriptors into hardware command queues [4]. If the CPU "
    "scheduler starves a GPU-feeding thread or causes excessive context "
    "switches, the GPU SMs can sit idle waiting for launch commands. "
    "Appropriate thread priorities and decoupling of I/O preprocessing from "
    "GPU dispatch help keep the pipeline fed [1], [3]."
)
numbered(
    "Memory Manager (virtual memory, page tables, pinned memory, and VRAM via "
    "the GPU driver): The OS kernel gives each process an isolated virtual "
    "address space backed by physical RAM pages mapped through hardware page "
    "tables and the Translation Lookaside Buffer (TLB) [1], [2]. Meanwhile, "
    "the GPU has its own high-bandwidth physical memory (VRAM) managed by the "
    "NVIDIA kernel-mode driver and CUDA Runtime [4]. Normal malloc host memory "
    "is pageable and can be moved by the OS; the GPU DMA engine needs stable "
    "physical addresses for direct transfers. The OS memory manager therefore "
    "supports pinned (page-locked) host buffers through cudaHostAlloc / "
    "pin_memory=True [4], [5]. On the device side, PyTorch layers a user-space "
    "caching allocator (CUDACachingAllocator) on top of the CUDA driver's "
    "allocator to sub-allocate VRAM blocks without expensive kernel-mode "
    "allocations on every tensor [4], [5]."
)
numbered(
    "I/O Subsystem and PCIe Bus Controller: The OS Virtual File System (VFS), "
    "block device drivers, and OS page cache read files from storage into "
    "system RAM [2]. Once data is preprocessed into tensors, the PCIe bus "
    "controller executes DMA transfers between pinned host RAM and GPU VRAM "
    "[4]. Modern GPUs have dedicated Copy Engines separate from compute SMs. "
    "When orchestrated asynchronously through CUDA streams, the I/O subsystem "
    "and DMA engine can transfer batch N+1 while GPU SMs compute batch N, "
    "hiding transfer latency behind compute execution [2], [4]."
)

# 2.3 diagram
doc.add_page_break()
h2("2.3 Architectural Block Diagram: Process-to-GPU Execution Flow")
para(
    "Figure 2.3 shows how a user-space Python process interacts with OS "
    "kernel subsystems, the CUDA runtime, and the GPU hardware. The diagram "
    "is placed on a single page so that the hardware layer is not split or "
    "clipped across pages."
)
img_path = os.path.join(BASE, "architecture_diagram.png")
doc.add_picture(img_path, width=Inches(6.55))
doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
caption(
    "Figure 2.3. Block diagram of user-space Python/PyTorch, the CUDA "
    "runtime and user-mode driver, OS kernel subsystems, and the hardware "
    "layer (CPU, system RAM, GPU copy engines, SMs, and VRAM)."
)
doc.add_page_break()
para("End-to-End Execution Walkthrough:", bold=True)
numbered(
    "Task Submission and Scheduling: A user-space worker thread pops a "
    "prioritized task from the thread-safe queue and receives CPU time from "
    "the OS scheduler [1], [3]. The task is admitted to GPU execution through "
    "a semaphore that limits the number of simultaneous forward passes."
)
numbered(
    "Host Memory and I/O Staging: Input image tensors are generated (or read) "
    "on the host and, when pinned memory is enabled, staged in page-locked "
    "host RAM buffers so the OS virtual memory manager does not page them out "
    "during transfer [1], [4]. In the sequential baseline, pageable memory "
    "and synchronous copies are used instead."
)
numbered(
    "Command Submission via CUDA Runtime: PyTorch invokes CUDA Runtime "
    "functions (for example asynchronous copy and kernel launch) that write "
    "command packets into a memory-mapped command buffer managed by the "
    "user-mode driver and registered with the kernel driver through ioctl() "
    "and mmap() [2], [4]."
)
numbered(
    "DMA Transfer and SM Execution: The GPU PCIe DMA Copy Engine reads the "
    "batch from pinned host RAM into VRAM without CPU intervention [4]. Once "
    "the H2D transfer completes, the GPU warp scheduler dispatches thread "
    "blocks across Streaming Multiprocessors (SMs) [4]."
)
numbered(
    "Completion Signaling: On kernel completion, the GPU updates a CUDA event "
    "and/or raises a hardware interrupt handled by the kernel-mode driver, "
    "allowing the waiting host thread to retrieve output predictions without "
    "a global busy-wait [2], [3], [4]."
)

h2("2.4 Concurrency vs. Parallelism in GPU-Accelerated Workloads")
para(
    "As established in foundational operating systems literature by "
    "Silberschatz et al. [1] and Stallings [3], concurrency involves managing "
    "multiple execution contexts that make interleaved progress over shared "
    "resources, whereas parallelism entails simultaneous execution across "
    "distinct physical compute units. In GPU-accelerated computing, NVIDIA's "
    "architecture [4] materializes this distinction by contrasting "
    "single-process multi-stream concurrency with multi-process parallel "
    "architectures:"
)
add_table(
    ["Dimension", "Concurrent Execution (Multi-Threading + CUDA Streams)",
     "Parallel Execution (Multiprocessing / Data Parallelism)"],
    [
        ["OS abstraction",
         "Multiple user-space threads within one OS process sharing one "
         "virtual address space and one CUDA context.",
         "Multiple independent OS processes (fork/spawn), each with its own "
         "virtual address space, GIL instance, and CUDA context (if using "
         "GPU)."],
        ["Hardware execution",
         "Interleaves CPU control tasks and overlaps GPU DMA transfers (Copy "
         "Engine) with kernel execution (SMs) through separate CUDA streams.",
         "Executes simultaneously across multiple CPU cores, or across multiple "
         "GPUs if available; on one GPU, separate processes time-share SMs."],
        ["VRAM overhead",
         "Low baseline overhead (one shared CUDA context and allocator); "
         "however, two active streams hold two active batches, raising peak "
         "allocated VRAM in our measurements.",
         "The CPU multiprocessing run uses 0 MB GPU VRAM. A multi-process GPU "
         "variant would duplicate driver/context state per worker and have "
         "higher baseline overhead."],
        ["Synchronization primitives",
         "Lightweight intra-process threading.Lock, threading.Semaphore, "
         "queue.PriorityQueue, and torch.cuda.Event; single-flight map for "
         "duplicate cache entries.",
         "Inter-process communication (IPC) through multiprocessing.Queue, "
         "multiprocessing.Semaphore, and shared memory (shm)."],
        ["Best use case",
         "Single-GPU inference servers overlapping I/O transfers with compute "
         "while sharing one VRAM pool and one model copy.",
         "Multi-GPU training/inference clusters or hybrid CPU preprocessing + "
         "GPU execution pipelines with isolated failure domains."],
    ],
    widths=[1.15, 2.8, 3.1],
    font_size=8.0,
)
caption("Table 2.4. Concurrency versus parallelism dimensions.")

h2("2.5 Fundamental OS Theories Adapted in Modern AI Runtimes")
para(
    "Modern AI runtimes adapt several foundational operating system theories, "
    "with important qualifications:"
)
numbered(
    "Kernel Slab and Buddy Allocators to PyTorch CUDACachingAllocator: OS "
    "kernels (for example Linux SLUB and buddy allocators) avoid frequent "
    "page-frame allocations and external fragmentation by caching freed "
    "objects of common sizes for immediate reuse [1], [2]. Native cudaMalloc "
    "and cudaFree calls can synchronize the device and incur high "
    "kernel-driver latency [4]. PyTorch adapts the slab/pool pattern through "
    "CUDACachingAllocator: freed tensor blocks are retained in split/pooled "
    "lists in VRAM so subsequent allocations happen quickly in user space "
    "[5]. Calling torch.cuda.empty_cache() returns unused cached segments to "
    "the CUDA driver; in the corrected implementation it is called only on "
    "OOM recovery and during isolated-run cleanup, not on a memory threshold."
)
numbered(
    "Working Set Model and Page Replacement to Mixed Precision and "
    "Micro-Batching: Denning's Working Set Model states that a process must "
    "keep actively referenced pages within physical memory to avoid thrashing "
    "[1]. GPUs do not provide transparent demand paging to disk without severe "
    "PCIe penalties, so exceeding physical VRAM raises a CUDA "
    "OutOfMemoryError [4], [5]. Automatic Mixed Precision (AMP) runs eligible "
    "operations in FP16/BF16 while keeping master weights in FP32; it does "
    "not shrink the stored model weights by 50%. Instead, it reduces the "
    "precision and size of many activation tensors and workspaces. In this "
    "experiment, AMP reduced peak allocated VRAM by about "
    f"{abs(pct_change(PERF_AMP['peak_vram_mb'], PERF_CF32['peak_vram_mb'])):.1f}% "
    "relative to concurrent FP32 in the performance-only subset. The CPU "
    "fallback path additionally uses two sequential micro-batches to bound "
    "host working-set pressure [5]."
)
numbered(
    "Read-Only / No Write-Tracking Semantics to torch.inference_mode(): "
    "Operating systems optimize read-only mappings by avoiding unnecessary "
    "dirty-page tracking and write-back bookkeeping [1], [3]. During neural "
    "network inference, gradients are not needed. torch.inference_mode() "
    "disables autograd graph construction and version-counter/dirty-tracking "
    "metadata for inference tensors, which reduces memory allocation and "
    "overhead [5]. This is an analogy to eliminating write bookkeeping, not a "
    "literal Copy-on-Write implementation."
)

# ---------------------------------------------------------------------------
# 3. WEAKNESS ANALYSIS
# ---------------------------------------------------------------------------
h1("3. Weakness Analysis")
h2("3.1 Architectural and OS-Level Bottlenecks")
para(
    "Despite hardware acceleration, concurrent and parallel GPU systems "
    "suffer from four critical weaknesses:"
)
numbered(
    "Context-Switching and Driver Serialization Overhead: On a single GPU, "
    "launching multiple OS processes or CUDA contexts multiplies driver and "
    "context overhead. Time-slicing SMs across competing processes incurs "
    "GPU context-switch latency and fixed driver VRAM overhead [3], [4]."
)
numbered(
    "PCIe Bus Bandwidth Contention (the Host-Device Bottleneck): "
    "High-resolution image batches transferred synchronously "
    "(non_blocking=False) stall the host CPU thread and serialize H2D copies "
    "with kernel execution, leaving GPU SMs idle during transfer intervals "
    "[2], [4]."
)
numbered(
    "VRAM Fragmentation and Oversubscription: Even when total free VRAM "
    "exceeds a requested tensor size, interleaved allocations and "
    "deallocations across concurrent streams of varying batch sizes can "
    "fragment contiguous address ranges and trigger OOM errors [1], [5]."
)
numbered(
    "Priority Inversion and Resource Starvation: Without explicit admission "
    "control and priority queues, large low-priority batch jobs can monopolize "
    "SM warps and VRAM pools, starving latency-sensitive high-priority "
    "inference tasks [1], [3]."
)

h2("3.2 Failure Modes in Concurrent and Parallel GPU Workloads")
bullet(
    "CUDA Out-of-Memory (torch.cuda.OutOfMemoryError): Occurs when concurrent "
    "threads simultaneously allocate peak activation buffers exceeding "
    "available VRAM [5]. Without exception isolation, a single OOM terminates "
    "the entire worker pool."
)
bullet(
    "Corrupted or Malformed Input Tensors (NaN/Inf/Shape Mismatch): "
    "Unvalidated input batches containing NaN values or incorrect channel "
    "dimensions can propagate numerical corruption through batch-"
    "normalization layers or crash CUDA kernels asynchronously [4]."
)
bullet(
    "Race Conditions in Shared Telemetry and Cache State: Unsynchronized "
    "writes from concurrent threads to shared latency logs, result "
    "dictionaries, or embedding caches cause lost updates and corrupted "
    "benchmark metrics [1], [2]. In the original prototype, two duplicate "
    "high-priority tasks could also execute simultaneously because no "
    "single-flight guard existed."
)
bullet(
    "Fallback Model Consistency: If the CPU fallback model is initialized "
    "with a different random seed instead of sharing the primary model's "
    "weights, fallback outputs are not comparable to primary outputs. The "
    "corrected implementation loads the primary state_dict into the CPU "
    "fallback model."
)

# ---------------------------------------------------------------------------
# 4. PROPOSED SOLUTION
# ---------------------------------------------------------------------------
h1("4. Proposed Solution and Experimental Implementation")
h2("4.1 System Architecture, Priority Scheduling, and Synchronization Design")
para(
    "To resolve the weaknesses identified in Section 3, we implement a "
    "Priority-Aware Concurrent and Parallel GPU Task Orchestrator with these "
    "OS-level mechanisms:"
)
bullet(
    "Priority Scheduling (queue.PriorityQueue + CUDA Stream Priorities): "
    "Incoming AI tasks are tagged with integer priority levels (1 = "
    "CRITICAL_REALTIME, 2 = STANDARD_INFERENCE, 3 = BACKGROUND_BATCH) [1], "
    "[3]. On CUDA-capable GPUs, high-priority tasks are dispatched on a "
    "high-priority CUDA stream (priority=-1) and other tasks on a lower-"
    "priority stream (priority=0) [4]. CUDA stream priority influences the "
    "scheduling of pending work; it does not preempt a kernel that is already "
    "running."
)
bullet(
    "Bounded Concurrency Admission Control (threading.Semaphore): A semaphore "
    "restricts the maximum number of simultaneous GPU forward passes (for "
    "example max_concurrent_gpu_tasks=2), preventing unbounded VRAM "
    "oversubscription [1], [3]. In the corrected version, the semaphore is "
    "acquired only around the GPU forward pass, not around input generation, "
    "validation, hashing, or cache waiting."
)
bullet(
    "Mutual Exclusion (threading.Lock): Protects the shared telemetry list, "
    "the result cache, and the in-flight table from concurrent data races "
    "[1], [3]."
)
bullet(
    "Single-Flight Duplicate Suppression: When a task with the same full-"
    "tensor fingerprint is already in flight, another thread waits on an "
    "event instead of launching a duplicate kernel. This guarantees that the "
    "duplicate high-priority task produces a cache hit rather than two "
    "concurrent identical forward passes."
)
bullet(
    "Non-Blocking Hardware Synchronization (torch.cuda.Event): Replaces "
    "global torch.cuda.synchronize() barriers inside worker execution with "
    "per-stream CUDA events so each thread waits only for its own stream's "
    "completion [4]. A device-wide synchronize is used by the benchmark "
    "harness only at run boundaries for measurement."
)

h2("4.2 Memory Footprint Optimization Strategy")
para("The implementation applies four targeted optimizations:")
numbered(
    "Automatic Mixed Precision (torch.amp.autocast('cuda', "
    "dtype=torch.float16, enabled=use_amp)): Runs eligible operations in "
    "FP16 on GPU Tensor Cores while master model weights remain FP32. It "
    "reduces activation and workspace memory, not stored weight size [5]."
)
numbered(
    "Autograd Graph Suppression (torch.inference_mode()): Eliminates "
    "intermediate gradient buffers and autograd metadata during inference "
    "[5]."
)
numbered(
    "Input Fingerprinting Cache with Full-Tensor SHA-256 and Single-Flight: "
    "Computes SHA-256 over the full input tensor bytes plus shape/dtype to "
    "bypass redundant inference on duplicate inputs. The original sample "
    "slice of only the 8x8 corners was replaced because different inputs "
    "could collide. Cache-hit task latency includes input generation, "
    "validation, full hashing, and any wait for the in-flight leader; it is "
    "not sub-millisecond."
)
numbered(
    "Explicit Cache Reclamation: torch.cuda.empty_cache() is called on OOM "
    "recovery and between isolated benchmark runs. There is no threshold-"
    "based empty_cache call in the code."
)

h2("4.3 Fault Tolerance and Failure Handling Mechanism")
para(
    "Each task returns a structured TaskResult object containing an explicit "
    "error_flag, status_code (SUCCESS, RECOVERED_FALLBACK, INVALID_INPUT, "
    "FAILED), timing, and diagnostic metadata:"
)
numbered(
    "Pre-Flight Input Validation: Rejects empty tensors, rank mismatches, or "
    "NaN/Inf values on the host before touching GPU memory, setting "
    "error_flag=True and status_code='INVALID_INPUT'."
)
numbered(
    "Real CUDA OOM Handling: For the fault-injection task, the code triggers "
    "a genuine CUDA OutOfMemoryError by requesting an oversized allocation "
    "larger than device capacity (1 TiB) through PyTorch's CUDA allocator. "
    "The exception is caught by the same recovery path used for a real "
    "forward-pass OOM. The handler calls torch.cuda.empty_cache(), then "
    "directly executes the fallback on CPU in two micro-batches using "
    "torch.chunk(host_tensor, chunks=2, dim=0). The CPU fallback model is "
    "initialized from the primary model's state_dict, so its weights match "
    "the primary model; remaining numerical differences come from CPU FP32 "
    "versus GPU floating-point/TF32 arithmetic, not different weights. The "
    "task completes with status_code='RECOVERED_FALLBACK' and "
    "error_flag=True. The code does not retry micro-batches on GPU before "
    "falling back to CPU."
)
numbered(
    "Isolation: A failure in one task is contained in its TaskResult and does "
    "not terminate worker threads or lose results from other tasks."
)

# 4.4 code
doc.add_page_break()
h2("4.4 Complete Python Implementation (PyTorch)")
para(
    "The complete corrected implementation below is the same file that "
    "produced benchmark_results.json and the tables in Section 4.6 "
    "(gpu_orchestrator_fixed.py)."
)
add_code_block(CODE_TEXT)

# 4.5 mapping
h2("4.5 Code-to-Operating-System Concept Mapping")
bullet(
    "tensor.pin_memory() and non_blocking=True (Virtual Memory and DMA I/O): "
    "Calls cudaHostAlloc to instruct the OS virtual memory manager to lock "
    "host pages in physical RAM, enabling the GPU PCIe DMA engine to copy "
    "tensors asynchronously without CPU page-fault intervention [1], [2], "
    "[4]. The sequential baseline disables this and uses pageable memory with "
    "synchronous copies."
)
bullet(
    "queue.PriorityQueue and torch.cuda.Stream(priority=-1) (Priority-Aware "
    "Scheduling): Combines user-space priority-queue dispatch with CUDA stream "
    "priorities that bias the GPU's scheduling of pending work. Stream "
    "priority does not forcibly preempt kernels that are already executing, "
    "and the OS-level os.nice() call in the CPU worker only has an effect on "
    "Unix-like platforms [1], [3], [4]."
)
bullet(
    "threading.Semaphore(max_concurrent_gpu_tasks) (Bounded Resource "
    "Admission Control): Acts as a counting semaphore limiting simultaneous "
    "GPU forward passes so combined activation working sets remain within "
    "physical VRAM [1], [3]."
)
bullet(
    "threading.Lock and the single-flight event table (Mutual Exclusion and "
    "Coordinated Waiting): Serializes writes to self.results, "
    "self.result_cache, and self.inflight, preventing race conditions and "
    "ensuring duplicate tasks wait for the first computation instead of "
    "launching together [1], [3]."
)
bullet(
    "torch.cuda.Event (Asynchronous Hardware-Software Synchronization): "
    "Synchronizes each thread against its own stream's completion marker "
    "instead of a coarse-grained global device synchronize inside the worker "
    "loop [4]."
)
bullet(
    "torch.amp.autocast, torch.inference_mode(), and torch.cuda.empty_cache() "
    "(Working-Set Reduction and Cache Reclamation): Reduces activation "
    "precision/workspace, suppresses autograd bookkeeping, and returns unused "
    "cached allocator segments to the driver on OOM recovery or run cleanup. "
    "Model weights remain FP32 [1], [4], [5]."
)
bullet(
    "CUDA OutOfMemoryError and CPU micro-batch fallback (Fault Containment): "
    "Implements an exception-to-error-flag boundary with a CPU fallback path "
    "and structured status reporting, matching OS-like fault isolation and "
    "graceful degradation."
)
bullet(
    "ProcessPoolExecutor (Process Isolation and True Multi-Core Parallelism): "
    "Creates separate OS processes with separate address spaces and Python "
    "interpreters, eliminating GIL contention for CPU parallelism while "
    "introducing process spawn/import and IPC overhead [1], [3]."
)

# 4.6 results
h2("4.6 Experimental Results and Performance Evaluation")
para(
    "Measurements were collected on a local NVIDIA GeForce RTX 2050 (4.00 GiB "
    "VRAM, compute capability 8.6, 16 SMs) with 3.23 GiB initially free, on "
    "Windows (build 10.0.26100), Python 3.8.8, and PyTorch 2.4.1+cu121. The "
    "assignment permits a local GPU machine when Colab is not used; these "
    "numbers are from this local GPU, not from a Colab T4, and should not be "
    "compared directly with T4 measurements."
)
para(
    "Methodology: Every GPU strategy is warmed up before timing. Each strategy "
    "is run for three trials, and each trial runs in a fresh subprocess so "
    "that CUDA allocator and process state from one trial cannot contaminate "
    "the next. The reported wall-clock time and peak allocated VRAM are "
    "medians across the three trials; raw trial values are stored in "
    "benchmark_results.json. Peak VRAM is measured once per run with "
    "torch.cuda.reset_peak_memory_stats() before the run and "
    "torch.cuda.max_memory_allocated() after torch.cuda.synchronize(); it is "
    "not a per-thread peak and includes the loaded model and active tensors/"
    "workspaces. Throughput is computed by the code as (unique valid images) "
    "/ (median wall-clock seconds). The full workload has 88 submitted images "
    "and 72 unique valid images (8 duplicate, 8 corrupt, 32 CPU fallback in "
    "the OOM task). The baseline disables caching, so it actually recomputes "
    "the 8-image duplicate (80 inferred images) but is still normalized to "
    "the same 72-image workload denominator. The performance-only subset has "
    "48 submitted images and 40 unique valid images; the sequential baseline "
    "recomputes the duplicate (48 inferred) while concurrent runs serve it "
    "from cache (40 inferred)."
)
para(
    "The CPU parallel strategy uses ProcessPoolExecutor with three isolated "
    "processes. Its wall-clock time includes Windows process spawn and module "
    "import overhead, so it measures end-to-end strategy cost rather than "
    "steady-state compute alone."
)

full_rows = [
    [
        "1. Sequential Baseline",
        "Single thread; FP32; pageable RAM; synchronous H2D; default stream; "
        "no cache; inference_mode; no AMP",
        f"{FULL_BASE['wall_time_ms']:.2f}",
        f"{FULL_BASE['peak_vram_mb']:.2f}",
        f"{FULL_BASE['throughput_img_s']:.2f}",
        "No interference; duplicate recomputed (80 inferred); corrupt input "
        "rejected; real CUDA OOM recovered via CPU micro-batch fallback.",
    ],
    [
        "2. Concurrent FP32",
        "3 threads; FP32; pinned RAM; priority CUDA streams; semaphore=2; "
        "full SHA-256 cache; inference_mode; no AMP",
        f"{FULL_CF32['wall_time_ms']:.2f}",
        f"{FULL_CF32['peak_vram_mb']:.2f}",
        f"{FULL_CF32['throughput_img_s']:.2f}",
        "Duplicate served from cache via single-flight; corrupt rejected; "
        "real OOM recovered via CPU fallback; 72 inferred.",
    ],
    [
        "3. Concurrent AMP FP16 + Cache",
        "3 threads; AMP FP16; pinned RAM; priority CUDA streams; "
        "semaphore=2; full SHA-256 cache; inference_mode",
        f"{FULL_AMP['wall_time_ms']:.2f}",
        f"{FULL_AMP['peak_vram_mb']:.2f}",
        f"{FULL_AMP['throughput_img_s']:.2f}",
        "Duplicate served from cache via single-flight; corrupt rejected; "
        "real OOM recovered via CPU fallback; 72 inferred.",
    ],
    [
        "4. Parallel (3 OS Processes on CPU)",
        "FP32; ProcessPoolExecutor; 3 isolated address spaces; 3 x 24 = "
        "72 images",
        f"{FULL_PAR['wall_time_ms']:.2f}",
        f"{FULL_PAR['peak_vram_mb']:.2f}",
        f"{FULL_PAR['throughput_img_s']:.2f}",
        "Isolated processes; no GIL contention; includes Windows spawn/import "
        "overhead; no fault injection in CPU run.",
    ],
]
add_table(
    ["Execution Strategy", "Precision & Optimizations",
     "Total Wall-Clock Time (ms)", "Peak Allocated VRAM (MB)",
     "Throughput (img/s)", "Fault & Interference Behavior"],
    full_rows,
    widths=[1.05, 1.55, 0.7, 0.75, 0.65, 2.35],
    font_size=7.5,
)
caption(
    "Table 4.6A. Full workload including fault-injection tasks (median of 3 "
    "trials; 88 submitted images, 72 unique valid images). Generated by the "
    "code in Section 4.4."
)

perf_rows = [
    [
        "1. Sequential Baseline",
        "Single thread; FP32; pageable RAM; synchronous H2D; default stream; "
        "no cache; inference_mode; no AMP",
        f"{PERF_BASE['wall_time_ms']:.2f}",
        f"{PERF_BASE['peak_vram_mb']:.2f}",
        f"{PERF_BASE['throughput_img_s']:.2f}",
        "Duplicate recomputed (48 inferred); no corrupt/OOM tasks.",
    ],
    [
        "2. Concurrent FP32",
        "3 threads; FP32; pinned RAM; priority CUDA streams; semaphore=2; "
        "full SHA-256 cache; inference_mode; no AMP",
        f"{PERF_CF32['wall_time_ms']:.2f}",
        f"{PERF_CF32['peak_vram_mb']:.2f}",
        f"{PERF_CF32['throughput_img_s']:.2f}",
        "Duplicate served from cache via single-flight (40 inferred); no "
        "corrupt/OOM tasks.",
    ],
    [
        "3. Concurrent AMP FP16 + Cache",
        "3 threads; AMP FP16; pinned RAM; priority CUDA streams; "
        "semaphore=2; full SHA-256 cache; inference_mode",
        f"{PERF_AMP['wall_time_ms']:.2f}",
        f"{PERF_AMP['peak_vram_mb']:.2f}",
        f"{PERF_AMP['throughput_img_s']:.2f}",
        "Duplicate served from cache via single-flight (40 inferred); no "
        "corrupt/OOM tasks.",
    ],
    [
        "4. Parallel (3 OS Processes on CPU)",
        "FP32; ProcessPoolExecutor; 3 isolated address spaces; 16 + 16 + 8 "
        "= 40 images",
        f"{PERF_PAR['wall_time_ms']:.2f}",
        f"{PERF_PAR['peak_vram_mb']:.2f}",
        f"{PERF_PAR['throughput_img_s']:.2f}",
        "Isolated processes; no GIL contention; includes Windows spawn/import "
        "overhead; no fault injection in CPU run.",
    ],
]
add_table(
    ["Execution Strategy", "Precision & Optimizations",
     "Total Wall-Clock Time (ms)", "Peak Allocated VRAM (MB)",
     "Throughput (img/s)", "Fault & Interference Behavior"],
    perf_rows,
    widths=[1.05, 1.55, 0.7, 0.75, 0.65, 2.35],
    font_size=7.5,
)
caption(
    "Table 4.6B. Performance-only subset without fault-injection tasks "
    "(median of 3 trials; 48 submitted images, 40 unique valid images). "
    "Generated by the code in Section 4.4."
)

h3("Key Analytical Findings")
para(
    f"1. Concurrency overlaps host preparation and GPU work in the "
    f"performance-only subset. Concurrent FP32 reduced wall-clock time from "
    f"{PERF_BASE['wall_time_ms']:.2f} ms to {PERF_CF32['wall_time_ms']:.2f} "
    f"ms ({abs(pct_change(PERF_CF32['wall_time_ms'], PERF_BASE['wall_time_ms'])):.1f}% "
    f"lower) and increased throughput from {PERF_BASE['throughput_img_s']:.2f} "
    f"to {PERF_CF32['throughput_img_s']:.2f} images/s "
    f"(+{pct_change(PERF_CF32['throughput_img_s'], PERF_BASE['throughput_img_s']):.1f}%). "
    f"Peak allocated VRAM rose from {PERF_BASE['peak_vram_mb']:.2f} MB to "
    f"{PERF_CF32['peak_vram_mb']:.2f} MB "
    f"(+{pct_change(PERF_CF32['peak_vram_mb'], PERF_BASE['peak_vram_mb']):.1f}%) "
    f"because two active batches and their intermediate activations can be "
    f"resident at the same time. This is the expected working-set trade-off "
    f"of concurrency."
)
para(
    f"2. AMP FP16 plus cache gives the best performance-only result. "
    f"Compared with concurrent FP32, it reduced wall-clock time from "
    f"{PERF_CF32['wall_time_ms']:.2f} ms to {PERF_AMP['wall_time_ms']:.2f} ms "
    f"({abs(pct_change(PERF_AMP['wall_time_ms'], PERF_CF32['wall_time_ms'])):.1f}% "
    f"lower), increased throughput from {PERF_CF32['throughput_img_s']:.2f} to "
    f"{PERF_AMP['throughput_img_s']:.2f} images/s "
    f"(+{pct_change(PERF_AMP['throughput_img_s'], PERF_CF32['throughput_img_s']):.1f}%), "
    f"and reduced peak allocated VRAM from {PERF_CF32['peak_vram_mb']:.2f} MB "
    f"to {PERF_AMP['peak_vram_mb']:.2f} MB "
    f"({abs(pct_change(PERF_AMP['peak_vram_mb'], PERF_CF32['peak_vram_mb'])):.1f}% "
    f"lower). The VRAM reduction is smaller than 50% because master weights "
    f"remain FP32 and some workspaces are still allocated, consistent with "
    f"the corrected theoretical discussion in Section 2.5."
)
para(
    f"3. In the full workload, the CPU fallback of the OOM task dominates "
    f"wall-clock time. Sequential baseline took {FULL_BASE['wall_time_ms']:.2f} "
    f"ms, concurrent FP32 took {FULL_CF32['wall_time_ms']:.2f} ms, and "
    f"concurrent AMP took {FULL_AMP['wall_time_ms']:.2f} ms; the corresponding "
    f"throughputs were {FULL_BASE['throughput_img_s']:.2f}, "
    f"{FULL_CF32['throughput_img_s']:.2f}, and "
    f"{FULL_AMP['throughput_img_s']:.2f} images/s. The OOM fallback task alone "
    f"consumed roughly 1.3-1.5 s in each run, so the GPU-side speedup is "
    f"diluted at end-to-end scale. Peak VRAM still reflects the optimization: "
    f"{FULL_BASE['peak_vram_mb']:.2f} MB (baseline), "
    f"{FULL_CF32['peak_vram_mb']:.2f} MB (concurrent FP32), and "
    f"{FULL_AMP['peak_vram_mb']:.2f} MB (AMP, "
    f"{abs(pct_change(FULL_AMP['peak_vram_mb'], FULL_CF32['peak_vram_mb'])):.1f}% "
    f"lower than concurrent FP32)."
)
para(
    "4. Fault containment and cache behavior were observed directly in the "
    "last trial. The corrupted NaN task was rejected with status "
    "INVALID_INPUT and error_flag=True in about 5-13 ms without touching GPU "
    "memory. The duplicate task returned cache_hit=True with status SUCCESS; "
    "in the full workload its measured task time was 151.35 ms for concurrent "
    "FP32 and 96.51 ms for AMP. This latency includes input generation, "
    "validation, full-tensor SHA-256, and any single-flight wait, so the "
    "original '<0.5 ms' claim has been removed. The OOM task returned "
    "RECOVERED_FALLBACK with error_flag=True after a genuine CUDA "
    "OutOfMemoryError ('Tried to allocate 1024.00 GiB') and completed on CPU "
    "without terminating other workers."
)
para(
    f"5. Parallel CPU multiprocessing is slower in this environment but "
    f"demonstrates process isolation. Three isolated processes completed 72 "
    f"images in {FULL_PAR['wall_time_ms']:.2f} ms "
    f"({FULL_PAR['throughput_img_s']:.2f} images/s) in the full workload and "
    f"40 images in {PERF_PAR['wall_time_ms']:.2f} ms "
    f"({PERF_PAR['throughput_img_s']:.2f} images/s) in the performance-only "
    f"subset, using 0 MB of GPU VRAM. The wall-clock time is much longer than "
    f"the GPU runs because the CPU executes ResNet-50 without Tensor Cores, "
    f"and on Windows each spawned worker pays Python/torch import overhead. "
    f"The worker-reported compute times (about 3.4-3.5 s for 24-image full "
    f"tasks and 1.26-1.99 s for performance-only tasks) confirm that spawn/"
    f"import and limited CPU throughput dominate. On Linux/Colab, fork-based "
    f"workers and a different CPU would produce different absolute numbers."
)

# ---------------------------------------------------------------------------
# 5. REFERENCES
# ---------------------------------------------------------------------------
doc.add_page_break()
h1("5. References")
refs = [
    "[1] Silberschatz, A., Galvin, P. B., & Gagne, G. (2018). Operating "
    "System Concepts (10th ed.). John Wiley & Sons. (Chapters 3-5: Processes, "
    "Threads & Concurrency, CPU Scheduling; Chapters 6-7: Synchronization "
    "Tools; Chapters 9-10: Main Memory and Virtual Memory).",
    "[2] Tanenbaum, A. S., & Bos, H. (2022). Modern Operating Systems (5th "
    "ed.). Pearson. (Chapter 2: Processes and Threads; Chapter 3: Memory "
    "Management; Chapter 5: Input/Output).",
    "[3] Stallings, W. (2018). Operating Systems: Internals and Design "
    "Principles (9th ed.). Pearson.",
    "[4] NVIDIA Corporation. (2025). CUDA C++ Programming Guide: "
    "Asynchronous Concurrent Execution, Streams, Events, and Pinned Memory. "
    "NVIDIA Developer Documentation. "
    "https://docs.nvidia.com/cuda/cuda-c-programming-guide/",
    "[5] PyTorch Contributors. (2025). CUDA Semantics, Caching Allocator, "
    "and Automatic Mixed Precision (AMP) Documentation. PyTorch Official "
    "Documentation. https://pytorch.org/docs/stable/notes/cuda.html",
]
for ref in refs:
    p = doc.add_paragraph(ref)
    p.paragraph_format.space_after = Pt(4)

# ---------------------------------------------------------------------------
# 6. APPENDIX
# ---------------------------------------------------------------------------
doc.add_page_break()
h1("6. Appendix: Artificial Intelligence Use Declaration Form")
para(
    "BINUS UNIVERSITY - ARTIFICIAL INTELLIGENCE USE DECLARATION FORM "
    "(FM-BINUS-AE-FSM-144/R1)",
    bold=True,
    size=9.5,
)
bullet("Name: Syechran Aqilla Fajarputra (Group Coordinator)")
bullet("Student ID: 2802504270")
bullet(
    "Group Members: Gerald Jordan Karim (2802436553); Muhammad Rizki "
    "Pratama (2802451075)"
)
bullet("Course Code: COMP6716031")
bullet("Course Title: Operating Systems")
bullet("AI Use Type: Limited")
bullet(
    "Assignment Title: Case Study: Concurrency and Parallel Computing on GPU"
)
bullet(
    "Assignment Type: Type 1 / Type 2 / Type 3 / Type 4 / Type 5 "
    "(circle one)"
)
para(
    "I/We hereby declare that I/we have used AI in the completion and "
    "preparation of the assignment listed above."
)
add_table(
    ["Assignment Part", "Used AI Tool?", "Tool(s) Used",
     "Key Prompt / Purpose"],
    [
        ["Idea and content discussion", "Yes", "Gemini",
         "Brainstorming OS scheduling and memory-management concepts"],
        ["Text/Script generation", "Yes", "Gemini",
         "Drafting initial report structure and script"],
        ["Image/Video/Graphics generation", "No", "None", "N/A"],
        ["Translation, grammar, and spelling check", "Yes", "Gemini",
         "Reviewing academic English wording"],
        ["Others", "No", "None", "N/A"],
    ],
    widths=[1.55, 0.75, 0.8, 3.95],
    font_size=8.0,
)
para(
    "Approximate contribution of AI in the final submission of assignment: "
    "25%"
)
para("Location & Date: Bandung, 17 December 2026")
para("Signature: ____________________")
para(
    "Syechran Aqilla Fajarputra - 2802504270 (Group Coordinator)"
)

out_docx = os.path.join(BASE, "Revised_Report.docx")
doc.save(out_docx)
print("saved", out_docx)
