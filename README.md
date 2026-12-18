# GPU Concurrency & Parallelism Benchmark (Operating Systems Case Study)

A **Python CLI benchmark** that compares sequential, concurrent (multi-threaded
CUDA streams), AMP-optimized concurrent, and multiprocess CPU-parallel execution
of a ResNet-50 inference workload.

This is **not a GUI or web application**. The main program is
`gpu_orchestrator_fixed.py`; the other scripts generate the architecture diagram
and the written report.

The project maps operating-system/runtime concepts to PyTorch and CUDA:

- CPU scheduler interaction: priority queue, worker threads, `os.nice()` on Unix,
  `ProcessPoolExecutor` for isolated address spaces.
- GPU scheduling: CUDA stream priorities, semaphore-bounded GPU admission.
- Synchronization: `threading.Lock`, `threading.Event` single-flight cache,
  per-stream `torch.cuda.Event`.
- Memory management: pinned host memory, `CUDACachingAllocator`,
  `inference_mode()`, AMP autocast, run-level peak VRAM measurement.
- Failure handling: NaN/Inf input validation and genuine CUDA OOM recovery with
  CPU micro-batch fallback.

## Features

- True sequential baseline (FP32, pageable RAM, synchronous H2D, no cache, no
  CUDA streams, no AMP).
- Concurrent execution with bounded GPU semaphore and single-flight duplicate
  suppression.
- Full-tensor SHA-256 memoization cache.
- AMP FP16 optimization with `torch.inference_mode()`.
- Real CUDA OOM handling: the fault test triggers a genuine allocator OOM via an
  oversized allocation, catches `torch.cuda.OutOfMemoryError`, clears cached
  memory, and runs a CPU fallback model that shares the primary model's weights.
- Three trials per strategy, each in a fresh subprocess to isolate CUDA
  allocator state; warm-up before timing; median results reported.
- Generates `benchmark_results.json` and prints Tables 4.6A (full workload) and
  4.6B (performance-only subset).

## Project structure

```text
.
├── gpu_orchestrator_fixed.py   # Main benchmark / orchestrator implementation
├── benchmark_results.json      # Raw results (3 trials + task-level logs)
├── benchmark_output.txt        # Actual console output
├── architecture_diagram.png    # Process -> CUDA -> OS -> hardware diagram
├── make_diagram.py             # Regenerates architecture_diagram.png
├── build_report.py             # Regenerates Revised_Report.docx from results
├── docx_to_html.py             # Optional DOCX -> HTML helper for PDF export
├── REVISION_NOTES.md           # Notes on fixes and measurement changes
└── report/
    ├── Laporan Final - Concurrency and Parallel Computing on GPU.docx
    └── Laporan Final - Concurrency and Parallel Computing on GPU.pdf
```

## Requirements

- Python 3.8+ (tested with Python 3.8.8)
- PyTorch with CUDA for GPU measurements (tested with `torch 2.4.1+cu121`)
- torchvision
- NVIDIA GPU for GPU rows; a CPU-only machine can still run the code but GPU
  measurements are unavailable.

```bash
pip install -r requirements.txt
```

On Google Colab, install/verify PyTorch and torchvision from the Colab runtime
instead of reinstalling large CUDA wheels manually.

## Run the benchmark

```bash
python gpu_orchestrator_fixed.py
```

This prints both result tables, detailed task-level status for the last trial,
and writes `benchmark_results.json` next to the script.

Important: on Windows, `ProcessPoolExecutor` uses spawn, so the parallel CPU row
includes process spawn/import overhead. The subprocess isolation used for timing
also starts fresh Python processes for each trial.

## Results in this repository

Measured on a local **NVIDIA GeForce RTX 2050 (4 GiB VRAM, 16 SMs)**, Windows
(build 10.0.26100), Python 3.8.8, PyTorch 2.4.1+cu121. These are **not** Colab
T4 measurements.

### Full workload (88 submitted images, 72 unique valid images)

| Strategy | Wall (ms) | Peak VRAM (MB) | Throughput (img/s) |
|---|---:|---:|---:|
| Sequential Baseline | 1682.06 | 285.48 | 42.80 |
| Concurrent FP32 | 1549.85 | 339.01 | 46.46 |
| Concurrent AMP FP16 + Cache | 1571.33 | 233.03 | 45.82 |
| Parallel (3 OS processes CPU) | 7273.43 | 0.00 | 9.90 |

### Performance-only subset (48 submitted, 40 unique valid images)

| Strategy | Wall (ms) | Peak VRAM (MB) | Throughput (img/s) |
|---|---:|---:|---:|
| Sequential Baseline | 327.80 | 285.48 | 122.03 |
| Concurrent FP32 | 263.97 | 339.01 | 151.53 |
| Concurrent AMP FP16 + Cache | 166.46 | 236.22 | 240.30 |
| Parallel (3 OS processes CPU) | 5725.90 | 0.00 | 6.99 |

The full workload includes an OOM-recovery task whose CPU fallback dominates
wall-clock time; the performance-only subset isolates GPU concurrency and AMP
behavior.

## Measurement notes and limitations

- Model: ResNet-50 with `weights=None` (random initialization, inference only);
  this is a systems benchmark, not an accuracy benchmark.
- Dataset: synthetic `torch.randn` RGB tensors of shape `(B, 3, 224, 224)`;
  no CIFAR-10/ImageNet files are used.
- Throughput uses fixed unique-valid-image denominators (72 for the full
  workload, 40 for the performance-only subset). The sequential baseline
  recomputes the duplicate image because caching is disabled.
- Peak VRAM is measured per run with
  `torch.cuda.reset_peak_memory_stats()` and
  `torch.cuda.max_memory_allocated()` after synchronization; it is not a
  per-thread peak.
- Cache-hit task latency includes input generation, validation, full-tensor
  SHA-256 hashing, and any single-flight wait. It is not sub-millisecond.
- CUDA stream priority biases scheduling of pending work; it does not preempt an
  already-running kernel.

## Report

The completed report and its diagram are in `report/` and
`architecture_diagram.png`. `build_report.py` can regenerate the DOCX from
`benchmark_results.json`; `docx_to_html.py` converts `Revised_Report.docx` to
HTML as an optional step before printing to PDF.

Course assignment note: verify the AI-use declaration and your course's AI
policy before submitting; the report is a technical draft prepared for the
authors to review and paraphrase.
