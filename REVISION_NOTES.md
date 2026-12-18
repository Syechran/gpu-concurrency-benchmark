# Revision Summary

## Files produced

- `gpu_orchestrator_fixed.py` - corrected benchmark/code.
- `benchmark_output.txt` - actual console output.
- `benchmark_results.json` - raw results (3 trials per strategy, last-trial task logs).
- `architecture_diagram.png` - full diagram including hardware layer.
- `Revised_Report.docx` / `Revised_Report.pdf` - revised report draft.
- `make_diagram.py`, `build_report.py`, `docx_to_html.py` - reproducible build scripts.

## Critical fixes

1. **Table 4.6 is now produced by the code.**
   - Added a true Sequential Baseline (single thread, FP32, pageable RAM,
     synchronous H2D, default stream, no cache, no AMP).
   - Relabeled the concurrent FP32 row honestly: it uses pinned RAM, priority
     CUDA streams, semaphore, full SHA-256 cache, and `inference_mode`; it is
     FP32 without AMP.
   - Throughput is calculated by the code over fixed unique-valid-image counts:
     72 images for the full workload (88 submitted), 40 images for the
     performance-only subset (48 submitted).
   - Added a performance-only table (4.6B) so the concurrency/AMP effects are
     not hidden by CPU fallback time.

2. **Actual measured results** (NVIDIA GeForce RTX 2050 4 GiB, Windows,
   Python 3.8.8, PyTorch 2.4.1+cu121; median of 3 isolated subprocess trials):

   Full workload (88 submitted / 72 unique valid):

   | Strategy | Wall (ms) | Peak VRAM (MB) | Throughput (img/s) |
   |---|---:|---:|---:|
   | Sequential Baseline | 1682.06 | 285.48 | 42.80 |
   | Concurrent FP32 | 1549.85 | 339.01 | 46.46 |
   | Concurrent AMP FP16 + Cache | 1571.33 | 233.03 | 45.82 |
   | Parallel (3 OS processes CPU) | 7273.43 | 0.00 | 9.90 |

   Performance-only subset (48 submitted / 40 unique valid):

   | Strategy | Wall (ms) | Peak VRAM (MB) | Throughput (img/s) |
   |---|---:|---:|---:|
   | Sequential Baseline | 327.80 | 285.48 | 122.03 |
   | Concurrent FP32 | 263.97 | 339.01 | 151.53 |
   | Concurrent AMP FP16 + Cache | 166.46 | 236.22 | 240.30 |
   | Parallel (3 OS processes CPU) | 5725.90 | 0.00 | 6.99 |

   The report states clearly that these are local RTX 2050 numbers, not Colab
   T4 numbers.

3. **Measurement/code bugs fixed**
   - Per-task peak VRAM from device-wide stats removed; peak VRAM is run-level
     and measured once per isolated trial process.
   - Single-flight duplicate suppression added (one duplicate task computes,
     the other waits and gets a cache hit).
   - SHA-256 now hashes the full tensor bytes, not only an 8x8 corner slice.
   - CPU fallback model loads the primary model's state_dict.
   - OOM injection now triggers a genuine CUDA allocator OOM (oversized 1 TiB
     allocation) instead of a manual `raise`; the exception is caught and
     handled through CPU micro-batch fallback.
   - Warm-up is performed before timing; 3 trials are used; each trial runs in
     a fresh subprocess to isolate CUDA allocator state.
   - Semaphore is acquired only around GPU forward execution, not around input
     preparation or cache waiting.
   - Parallel CPU runs use the same image-count denominator as the GPU rows.

4. **Text corrections reflected in `Revised_Report.pdf`**
   - Section 2.1: synthetic `torch.randn` tensors, random ResNet-50 weights
     (`weights=None`), no CIFAR-10/ImageNet dataset.
   - Section 2.5: AMP keeps master weights FP32 and reduces
     activations/workspace; CoW analogy replaced with limited read-only/no-write
     bookkeeping analogy.
   - Section 4.2: removed threshold-based `empty_cache()` claim.
   - Section 4.3: updated to direct CPU micro-batch fallback (no GPU retry) and
     documented genuine OOM injection.
   - Section 4.5: stream priority does not preempt already-running kernels.
   - Section 4.6: replaced fabricated numbers and `<0.5 ms` cache-hit claim with
     actual measurements; cache-hit task latency measured about 151 ms
     (FP32) / 96.5 ms (AMP) including input creation, validation, full hashing,
     and single-flight wait.
   - Figure 2.3: full diagram including the hardware layer fits on one page.
   - Appendix: names/NIMs/date/AI-use rows filled; assignment type still needs
     selection according to the course syllabus.

## AI policy warning

The assessment form uses **Limited** AI use and explicitly prohibits AI
generating report content, code, comparisons, and editing final text, and does
not list AI checking as permitted. The revised report is a technical draft for
your reference. Before submission, rewrite/rework the prohibited sections
yourselves, update the AI declaration honestly, and confirm with the lecturer
whether using AI to check the work is allowed.
