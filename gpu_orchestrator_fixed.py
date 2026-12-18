import gc
import hashlib
import json
import os
import platform
import queue
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import torch
import torchvision.models as models


TOTAL_SUBMITTED_IMAGES = 88
UNIQUE_VALID_IMAGES = 72
GPU_TRIALS = 3
PARALLEL_TRIALS = 3


@dataclass(order=True)
class AITask:
    priority: int
    task_id: str = field(compare=False)
    batch_size: int = field(compare=False)
    inject_corrupt: bool = field(default=False, compare=False)
    inject_oom: bool = field(default=False, compare=False)
    seed: int = field(default=42, compare=False)


@dataclass
class TaskResult:
    task_id: str
    priority: int
    batch_size: int
    strategy: str
    status_code: str
    error_flag: bool
    execution_time_ms: float
    cache_hit: bool = False
    message: str = ""


@dataclass
class RunMetrics:
    strategy: str
    optimizations: str
    wall_time_ms: float
    peak_vram_mb: float
    throughput_img_s: float
    inferred_images_last_trial: int
    fault_behavior: str
    trial_times_ms: List[float]
    trial_peaks_mb: List[float]
    task_results_last_trial: List[TaskResult]


def _cpu_parallel_worker(
    task_tuple: Tuple[str, int, int, int]
) -> TaskResult:
    task_id, priority, batch_size, seed = task_tuple
    start_t = time.perf_counter()

    if hasattr(os, "nice") and priority > 1:
        try:
            os.nice(2)
        except OSError:
            pass

    torch.set_num_threads(2)
    torch.manual_seed(42)
    model = models.resnet50(weights=None).eval()

    gen = torch.Generator().manual_seed(seed)
    inputs = torch.randn(
        (batch_size, 3, 224, 224), generator=gen, dtype=torch.float32
    )
    with torch.inference_mode():
        _ = model(inputs)

    elapsed_ms = (time.perf_counter() - start_t) * 1000.0
    return TaskResult(
        task_id=task_id,
        priority=priority,
        batch_size=batch_size,
        strategy="Parallel_Multiprocessing_CPU",
        status_code="SUCCESS",
        error_flag=False,
        execution_time_ms=round(elapsed_ms, 2),
        message="Executed in isolated OS process across multi-core CPU.",
    )


class GPUWorkloadOrchestrator:
    def __init__(
        self,
        max_concurrent_gpu_tasks: int = 2,
        use_amp: bool = True,
        use_pinned_memory: bool = True,
        use_cache: bool = True,
        use_priority_streams: bool = True,
    ):
        self.device = torch.device(
            "cuda" if torch.cuda.is_available() else "cpu"
        )
        self.use_cuda = self.device.type == "cuda"
        self.use_amp = bool(use_amp) and self.use_cuda
        self.use_pinned_memory = bool(use_pinned_memory) and self.use_cuda
        self.use_cache = bool(use_cache)
        self.use_priority_streams = bool(use_priority_streams) and self.use_cuda

        self.task_queue: "queue.PriorityQueue[AITask]" = queue.PriorityQueue()
        self.gpu_semaphore = threading.Semaphore(max_concurrent_gpu_tasks)
        self.metrics_lock = threading.Lock()
        self.cache_lock = threading.Lock()

        self.result_cache: Dict[str, torch.Tensor] = {}
        self.inflight: Dict[str, threading.Event] = {}
        self.results: List[TaskResult] = []

        self.model = models.resnet50(weights=None).to(self.device).eval()
        if self.use_cuda:
            self.cpu_fallback_model = models.resnet50(weights=None).eval()
            cpu_state = {
                key: value.detach().cpu()
                for key, value in self.model.state_dict().items()
            }
            self.cpu_fallback_model.load_state_dict(cpu_state)
        else:
            self.cpu_fallback_model = self.model

        if self.use_priority_streams:
            self.high_prio_stream = torch.cuda.Stream(
                device=self.device, priority=-1
            )
            self.low_prio_stream = torch.cuda.Stream(
                device=self.device, priority=0
            )
        else:
            self.high_prio_stream = None
            self.low_prio_stream = None

    def warmup(self) -> None:
        if not self.use_cuda:
            return
        x_cpu = torch.randn(4, 3, 224, 224, dtype=torch.float32)
        if self.use_pinned_memory:
            x_cpu = x_cpu.pin_memory()

        streams = (
            [self.high_prio_stream, self.low_prio_stream]
            if self.use_priority_streams
            else [None]
        )
        for stream in streams:
            if stream is not None:
                with torch.cuda.stream(stream):
                    x_gpu = x_cpu.to(self.device, non_blocking=True)
                    with torch.inference_mode(), torch.amp.autocast(
                        "cuda", dtype=torch.float16, enabled=self.use_amp
                    ):
                        _ = self.model(x_gpu)
                stream.synchronize()
            else:
                x_gpu = x_cpu.to(self.device, non_blocking=False)
                with torch.inference_mode(), torch.amp.autocast(
                    "cuda", dtype=torch.float16, enabled=self.use_amp
                ):
                    _ = self.model(x_gpu)
                torch.cuda.synchronize()
        del x_cpu

    def _generate_input_batch(self, task: AITask) -> torch.Tensor:
        gen = torch.Generator().manual_seed(task.seed)
        tensor = torch.randn(
            (task.batch_size, 3, 224, 224),
            generator=gen,
            dtype=torch.float32,
        )
        if task.inject_corrupt:
            tensor[0, 0, 0, 0] = float("nan")
        if self.use_pinned_memory:
            tensor = tensor.pin_memory()
        return tensor

    def _validate_tensor(self, tensor: torch.Tensor) -> Tuple[bool, str]:
        if tensor.ndim != 4 or tensor.shape[1] != 3:
            return (
                False,
                f"Invalid tensor shape {tuple(tensor.shape)}; expected (B, 3, H, W).",
            )
        if torch.isnan(tensor).any() or torch.isinf(tensor).any():
            return (
                False,
                "Corrupted input detected: tensor contains NaN or Inf values.",
            )
        return True, "OK"

    def _compute_fingerprint(self, tensor: torch.Tensor) -> str:
        header = f"{tuple(tensor.shape)}-{tensor.dtype}".encode("utf-8")
        payload = tensor.detach().cpu().contiguous().numpy().tobytes()
        digest = hashlib.sha256()
        digest.update(header)
        digest.update(payload)
        return digest.hexdigest()[:32]

    def _run_forward_pass(
        self,
        host_tensor: torch.Tensor,
        stream: Optional[torch.cuda.Stream],
    ) -> torch.Tensor:
        if self.use_cuda and stream is not None:
            end_event = torch.cuda.Event(enable_timing=True)
            with torch.cuda.stream(stream):
                gpu_tensor = host_tensor.to(self.device, non_blocking=True)
                with torch.inference_mode(), torch.amp.autocast(
                    "cuda", dtype=torch.float16, enabled=self.use_amp
                ):
                    output = self.model(gpu_tensor)
                end_event.record(stream)
            end_event.synchronize()
            return output.cpu()
        elif self.use_cuda:
            gpu_tensor = host_tensor.to(self.device, non_blocking=False)
            with torch.inference_mode(), torch.amp.autocast(
                "cuda", dtype=torch.float16, enabled=self.use_amp
            ):
                output = self.model(gpu_tensor)
            return output.cpu()
        else:
            with torch.inference_mode():
                return self.model(host_tensor)

    def _trigger_real_cuda_oom(self) -> None:
        if not self.use_cuda:
            raise torch.cuda.OutOfMemoryError(
                "CUDA device unavailable for OOM test"
            )
        device_index = (
            self.device.index
            if self.device.index is not None
            else torch.cuda.current_device()
        )
        _, total_bytes = torch.cuda.mem_get_info(device_index)
        oversized = max(int(total_bytes) * 4, 1 << 40)
        _ = torch.empty(oversized, dtype=torch.uint8, device=self.device)

    def _release_inflight(self, fingerprint: str) -> None:
        if not self.use_cache:
            return
        with self.cache_lock:
            event = self.inflight.pop(fingerprint, None)
            if event is not None:
                event.set()

    def _execute_single_task(self, task: AITask) -> TaskResult:
        start_t = time.perf_counter()
        if self.use_cuda:
            base_strategy = (
                "Concurrent_CUDA_Streams"
                if self.use_priority_streams
                else "Sequential_CUDA_DefaultStream"
            )
        else:
            base_strategy = "Concurrent_Threads_CPU"

        host_tensor = self._generate_input_batch(task)

        is_valid, validation_msg = self._validate_tensor(host_tensor)
        if not is_valid:
            elapsed_ms = (time.perf_counter() - start_t) * 1000.0
            return TaskResult(
                task_id=task.task_id,
                priority=task.priority,
                batch_size=task.batch_size,
                strategy=base_strategy,
                status_code="INVALID_INPUT",
                error_flag=True,
                execution_time_ms=round(elapsed_ms, 2),
                message=validation_msg,
            )

        fingerprint = ""
        if self.use_cache:
            fingerprint = self._compute_fingerprint(host_tensor)
            while True:
                with self.cache_lock:
                    if fingerprint in self.result_cache:
                        _ = self.result_cache[fingerprint]
                        elapsed_ms = (time.perf_counter() - start_t) * 1000.0
                        return TaskResult(
                            task_id=task.task_id,
                            priority=task.priority,
                            batch_size=task.batch_size,
                            strategy="Concurrent_Cache_Hit",
                            status_code="SUCCESS",
                            error_flag=False,
                            execution_time_ms=round(elapsed_ms, 2),
                            cache_hit=True,
                            message=(
                                "Skipped redundant GPU kernel execution "
                                "via memoization cache."
                            ),
                        )
                    if fingerprint in self.inflight:
                        wait_event = self.inflight[fingerprint]
                    else:
                        self.inflight[fingerprint] = threading.Event()
                        wait_event = None
                        break
                wait_event.wait(timeout=120.0)

        stream = (
            (
                self.high_prio_stream
                if task.priority == 1
                else self.low_prio_stream
            )
            if self.use_priority_streams
            else None
        )

        try:
            failure: Optional[BaseException] = None
            output: Optional[torch.Tensor] = None
            with self.gpu_semaphore:
                try:
                    if task.inject_oom:
                        self._trigger_real_cuda_oom()
                    output = self._run_forward_pass(host_tensor, stream)
                except (torch.cuda.OutOfMemoryError, RuntimeError) as exc:
                    failure = exc

            if failure is not None:
                raise failure

            if self.use_cache:
                with self.cache_lock:
                    self.result_cache[fingerprint] = output
            elapsed_ms = (time.perf_counter() - start_t) * 1000.0
            return TaskResult(
                task_id=task.task_id,
                priority=task.priority,
                batch_size=task.batch_size,
                strategy=(
                    (
                        f"Concurrent_Stream(AMP={self.use_amp})"
                        if self.use_priority_streams
                        else "Sequential_CUDA_DefaultStream"
                    )
                    if self.use_cuda
                    else "Concurrent_CPU"
                ),
                status_code="SUCCESS",
                error_flag=False,
                execution_time_ms=round(elapsed_ms, 2),
                message="Completed cleanly on primary execution path.",
            )
        except (torch.cuda.OutOfMemoryError, RuntimeError) as exc:
            if self.use_cuda:
                torch.cuda.empty_cache()
            with torch.inference_mode():
                micro_outputs = [
                    self.cpu_fallback_model(chunk)
                    for chunk in torch.chunk(host_tensor, chunks=2, dim=0)
                ]
                fallback_output = torch.cat(micro_outputs, dim=0)
            if self.use_cache:
                with self.cache_lock:
                    self.result_cache[fingerprint] = fallback_output
            elapsed_ms = (time.perf_counter() - start_t) * 1000.0
            first_line = str(exc).splitlines()[0] if str(exc) else ""
            return TaskResult(
                task_id=task.task_id,
                priority=task.priority,
                batch_size=task.batch_size,
                strategy="Fallback_MicroBatch_CPU",
                status_code="RECOVERED_FALLBACK",
                error_flag=True,
                execution_time_ms=round(elapsed_ms, 2),
                message=(
                    "Recovered via micro-batch CPU fallback after "
                    f"error: {first_line[:200]}"
                ),
            )
        finally:
            self._release_inflight(fingerprint)

    def _worker_loop(self) -> None:
        while True:
            try:
                task = self.task_queue.get_nowait()
            except queue.Empty:
                break
            res = self._execute_single_task(task)
            with self.metrics_lock:
                self.results.append(res)
            self.task_queue.task_done()

    def run_concurrent_workload(
        self, tasks: List[AITask], num_threads: int = 3
    ) -> List[TaskResult]:
        self.results = []
        for task in tasks:
            self.task_queue.put(task)

        threads = [
            threading.Thread(
                target=self._worker_loop, name=f"GPU-Worker-{i}", daemon=True
            )
            for i in range(num_threads)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        if self.use_cuda:
            torch.cuda.synchronize()
        return sorted(
            self.results, key=lambda r: (r.priority, r.task_id)
        )


def build_gpu_workload() -> List[AITask]:
    return [
        AITask(priority=3, task_id="Batch-Low-1", batch_size=16, seed=101),
        AITask(
            priority=1,
            task_id="Realtime-High-1",
            batch_size=8,
            seed=202,
        ),
        AITask(
            priority=2,
            task_id="Standard-Med-1",
            batch_size=16,
            seed=303,
        ),
        AITask(
            priority=1,
            task_id="Realtime-High-Duplicate",
            batch_size=8,
            seed=202,
        ),
        AITask(
            priority=2,
            task_id="Corrupt-Input-Test",
            batch_size=8,
            inject_corrupt=True,
        ),
        AITask(
            priority=3,
            task_id="OOM-Recovery-Test",
            batch_size=32,
            inject_oom=True,
        ),
    ]


def build_performance_workload() -> List[AITask]:
    return [
        AITask(priority=3, task_id="Batch-Low-1", batch_size=16, seed=101),
        AITask(
            priority=1,
            task_id="Realtime-High-1",
            batch_size=8,
            seed=202,
        ),
        AITask(
            priority=2,
            task_id="Standard-Med-1",
            batch_size=16,
            seed=303,
        ),
        AITask(
            priority=1,
            task_id="Realtime-High-Duplicate",
            batch_size=8,
            seed=202,
        ),
    ]


def count_inferred_images(results: List[TaskResult]) -> int:
    total = 0
    for result in results:
        if result.status_code == "SUCCESS" and not result.cache_hit:
            total += result.batch_size
        elif result.status_code == "RECOVERED_FALLBACK":
            total += result.batch_size
    return total


def _gpu_trial_inprocess(spec: dict) -> dict:
    orchestrator = GPUWorkloadOrchestrator(**spec["orchestrator_kwargs"])
    orchestrator.warmup()

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()

    if spec["workload"] == "performance":
        workload = build_performance_workload()
    else:
        workload = build_gpu_workload()

    t0 = time.perf_counter()
    results = orchestrator.run_concurrent_workload(
        workload, num_threads=spec["num_threads"]
    )
    if torch.cuda.is_available():
        torch.cuda.synchronize()
    wall_ms = (time.perf_counter() - t0) * 1000.0
    peak_mb = (
        torch.cuda.max_memory_allocated() / (1024 ** 2)
        if torch.cuda.is_available()
        else 0.0
    )
    return {
        "wall_ms": round(wall_ms, 2),
        "peak_mb": round(peak_mb, 2),
        "inferred": count_inferred_images(results),
        "task_results": [asdict(result) for result in results],
    }


def _parallel_trial_inprocess(parallel_tasks: List[List[object]]) -> dict:
    task_tuples = [tuple(item) for item in parallel_tasks]
    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(_cpu_parallel_worker, task_tuples))
    wall_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "wall_ms": round(wall_ms, 2),
        "peak_mb": 0.0,
        "inferred": count_inferred_images(results),
        "task_results": [asdict(result) for result in results],
    }


def _run_trial_subprocess(spec: dict) -> dict:
    command = [
        sys.executable,
        os.path.abspath(__file__),
        "--trial",
        json.dumps(spec),
    ]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=900,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "Trial subprocess failed:\n"
            f"STDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}"
        )
    lines = [
        line for line in completed.stdout.splitlines() if line.strip()
    ]
    if not lines:
        raise RuntimeError("Trial subprocess returned no output.")
    return json.loads(lines[-1])


def run_gpu_strategy(
    strategy_name: str,
    optimizations: str,
    fault_behavior: str,
    orchestrator_kwargs: Dict[str, object],
    num_threads: int,
    workload_builder: Callable[[], List[AITask]] = build_gpu_workload,
    throughput_images: int = UNIQUE_VALID_IMAGES,
    trials: int = GPU_TRIALS,
    workload_name: str = "full",
) -> RunMetrics:
    trial_times: List[float] = []
    trial_peaks: List[float] = []
    last_results: List[TaskResult] = []
    last_inferred = 0

    for _ in range(trials):
        payload = _run_trial_subprocess(
            {
                "kind": "gpu",
                "orchestrator_kwargs": orchestrator_kwargs,
                "num_threads": num_threads,
                "workload": workload_name,
            }
        )
        trial_times.append(float(payload["wall_ms"]))
        trial_peaks.append(float(payload["peak_mb"]))
        last_results = [
            TaskResult(**item) for item in payload["task_results"]
        ]
        last_inferred = int(payload["inferred"])

    wall_median = statistics.median(trial_times)
    peak_median = statistics.median(trial_peaks)
    throughput = throughput_images / (wall_median / 1000.0)

    return RunMetrics(
        strategy=strategy_name,
        optimizations=optimizations,
        wall_time_ms=round(wall_median, 2),
        peak_vram_mb=round(peak_median, 2),
        throughput_img_s=round(throughput, 2),
        inferred_images_last_trial=last_inferred,
        fault_behavior=fault_behavior,
        trial_times_ms=trial_times,
        trial_peaks_mb=trial_peaks,
        task_results_last_trial=last_results,
    )


def run_parallel_cpu_strategy(
    parallel_tasks: List[Tuple[str, int, int, int]],
    optimizations: str,
    throughput_images: int,
    trials: int = PARALLEL_TRIALS,
) -> RunMetrics:
    trial_times: List[float] = []
    last_results: List[TaskResult] = []

    for _ in range(trials):
        payload = _run_trial_subprocess(
            {
                "kind": "parallel",
                "parallel_tasks": [list(task) for task in parallel_tasks],
            }
        )
        trial_times.append(float(payload["wall_ms"]))
        last_results = [
            TaskResult(**item) for item in payload["task_results"]
        ]

    wall_median = statistics.median(trial_times)
    inferred = count_inferred_images(last_results)
    throughput = throughput_images / (wall_median / 1000.0)

    return RunMetrics(
        strategy="Parallel (3 OS Processes on CPU)",
        optimizations=optimizations,
        wall_time_ms=round(wall_median, 2),
        peak_vram_mb=0.0,
        throughput_img_s=round(throughput, 2),
        inferred_images_last_trial=inferred,
        fault_behavior=(
            "Isolated processes without GIL contention; includes process "
            "spawn/import overhead; fault injection not applied to CPU run."
        ),
        trial_times_ms=trial_times,
        trial_peaks_mb=[0.0 for _ in trial_times],
        task_results_last_trial=last_results,
    )


def print_metrics(
    metrics: List[RunMetrics],
    title: str,
    denominator_note: str,
) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)
    header = (
        f"{'Strategy':<38} | {'Wall (ms)':>10} | "
        f"{'Peak VRAM (MB)':>14} | {'Throughput (img/s)':>18}"
    )
    print(header)
    print("-" * len(header))
    for item in metrics:
        print(
            f"{item.strategy:<38} | {item.wall_time_ms:>10.2f} | "
            f"{item.peak_vram_mb:>14.2f} | {item.throughput_img_s:>18.2f}"
        )
    print(f"\n{denominator_note}")
    print(
        "Peak VRAM: per-run torch.cuda.max_memory_allocated() after "
        "torch.cuda.synchronize() and reset_peak_memory_stats(); not per-thread."
    )

    for item in metrics:
        print(f"\n=== {item.strategy} ===")
        print(f"Optimizations : {item.optimizations}")
        print(f"Trials wall ms: {item.trial_times_ms}")
        print(f"Trials peak MB: {item.trial_peaks_mb}")
        print(f"Inferred last : {item.inferred_images_last_trial} images")
        print(f"Fault behavior: {item.fault_behavior}")
        print("Last-trial task results:")
        for result in item.task_results_last_trial:
            print(
                f"  [{result.status_code}] {result.task_id} "
                f"(P{result.priority}, B={result.batch_size}) | "
                f"{result.execution_time_ms:.2f} ms | "
                f"cache_hit={result.cache_hit} | error_flag={result.error_flag} | "
                f"strategy={result.strategy} | {result.message}"
            )


def serialize_metrics(metrics: List[RunMetrics]) -> List[dict]:
    rows = []
    for item in metrics:
        data = asdict(item)
        data["task_results_last_trial"] = [
            asdict(task) for task in item.task_results_last_trial
        ]
        rows.append(data)
    return rows


def run_gpu_suite(
    workload_builder: Callable[[], List[AITask]],
    throughput_images: int,
    fault_note: str,
    workload_name: str,
) -> List[RunMetrics]:
    suite: List[RunMetrics] = []

    suite.append(
        run_gpu_strategy(
            strategy_name="1. Sequential Baseline",
            optimizations=(
                "Single thread; FP32; pageable RAM; synchronous H2D; default "
                "stream; no cache; inference_mode; no AMP"
            ),
            fault_behavior=(
                f"No interference; duplicate recomputed (cache off); {fault_note}"
            ),
            orchestrator_kwargs=dict(
                max_concurrent_gpu_tasks=1,
                use_amp=False,
                use_pinned_memory=False,
                use_cache=False,
                use_priority_streams=False,
            ),
            num_threads=1,
            workload_builder=workload_builder,
            throughput_images=throughput_images,
            workload_name=workload_name,
        )
    )

    suite.append(
        run_gpu_strategy(
            strategy_name="2. Concurrent FP32",
            optimizations=(
                "3 threads; FP32; pinned RAM; priority CUDA streams; "
                "semaphore=2; SHA-256 cache; inference_mode; no AMP"
            ),
            fault_behavior=(
                "Duplicate served from cache via single-flight; "
                f"{fault_note}"
            ),
            orchestrator_kwargs=dict(
                max_concurrent_gpu_tasks=2,
                use_amp=False,
                use_pinned_memory=True,
                use_cache=True,
                use_priority_streams=True,
            ),
            num_threads=3,
            workload_builder=workload_builder,
            throughput_images=throughput_images,
            workload_name=workload_name,
        )
    )

    suite.append(
        run_gpu_strategy(
            strategy_name="3. Concurrent AMP FP16 + Cache",
            optimizations=(
                "3 threads; AMP FP16; pinned RAM; priority CUDA streams; "
                "semaphore=2; SHA-256 cache; inference_mode"
            ),
            fault_behavior=(
                "Duplicate served from cache via single-flight; "
                f"{fault_note}"
            ),
            orchestrator_kwargs=dict(
                max_concurrent_gpu_tasks=2,
                use_amp=True,
                use_pinned_memory=True,
                use_cache=True,
                use_priority_streams=True,
            ),
            num_threads=3,
            workload_builder=workload_builder,
            throughput_images=throughput_images,
            workload_name=workload_name,
        )
    )
    return suite


def main() -> None:
    print("=" * 78)
    print("GPU CONCURRENCY / PARALLELISM BENCHMARK (FIXED VERSION)")
    print("=" * 78)
    print(f"Python      : {platform.python_version()} ({platform.platform()})")
    print(f"PyTorch     : {torch.__version__}")
    print(f"CUDA avail  : {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        free_mem, total_mem = torch.cuda.mem_get_info(0)
        print(f"GPU         : {torch.cuda.get_device_name(0)}")
        print(
            f"VRAM        : total={total_mem / (1024 ** 3):.2f} GiB, "
            f"initial free={free_mem / (1024 ** 3):.2f} GiB"
        )
        print(
            f"Compute Cap : {props.major}.{props.minor}, "
            f"SMs={props.multi_processor_count}"
        )

    full_metrics = run_gpu_suite(
        workload_builder=build_gpu_workload,
        throughput_images=UNIQUE_VALID_IMAGES,
        fault_note=(
            "corrupt input rejected; real CUDA OOM (oversized allocator "
            "request) caught with CPU micro-batch fallback."
        ),
        workload_name="full",
    )
    full_metrics.append(
        run_parallel_cpu_strategy(
            parallel_tasks=[
                ("Proc-Task-1", 1, 24, 1001),
                ("Proc-Task-2", 2, 24, 1002),
                ("Proc-Task-3", 2, 24, 1003),
            ],
            optimizations=(
                "FP32, ProcessPoolExecutor, 3 isolated address spaces; "
                "3 x 24 images = 72"
            ),
            throughput_images=UNIQUE_VALID_IMAGES,
        )
    )
    print_metrics(
        full_metrics,
        title=(
            "TABLE 4.6A - FULL WORKLOAD (INCLUDING FAULT-INJECTION TASKS)"
        ),
        denominator_note=(
            f"Throughput denominator: {UNIQUE_VALID_IMAGES} unique valid images "
            f"(total submitted = {TOTAL_SUBMITTED_IMAGES}: 8 duplicate, "
            "8 corrupt, 32 CPU fallback in OOM task)."
        ),
    )

    perf_metrics = run_gpu_suite(
        workload_builder=build_performance_workload,
        throughput_images=40,
        fault_note=(
            "no corrupt/OOM tasks in this subset."
        ),
        workload_name="performance",
    )
    perf_metrics.append(
        run_parallel_cpu_strategy(
            parallel_tasks=[
                ("Proc-Perf-1", 1, 16, 101),
                ("Proc-Perf-2", 2, 16, 303),
                ("Proc-Perf-3", 2, 8, 202),
            ],
            optimizations=(
                "FP32, ProcessPoolExecutor, 3 isolated address spaces; "
                "3 tasks = 16 + 16 + 8 = 40 images"
            ),
            throughput_images=40,
        )
    )
    print_metrics(
        perf_metrics,
        title=(
            "TABLE 4.6B - PERFORMANCE-ONLY SUBSET (NO FAULT-INJECTION TASKS)"
        ),
        denominator_note=(
            "Throughput denominator: 40 unique valid images (total submitted = "
            "48: 8 duplicate cached in concurrent runs; 8 duplicate recomputed "
            "in sequential baseline)."
        ),
    )

    output = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "torch": torch.__version__,
            "cuda_available": torch.cuda.is_available(),
            "gpu": (
                torch.cuda.get_device_name(0)
                if torch.cuda.is_available()
                else None
            ),
            "total_vram_gib": (
                round(torch.cuda.get_device_properties(0).total_memory / (1024 ** 3), 2)
                if torch.cuda.is_available()
                else None
            ),
        },
        "workload": {
            "total_submitted_images": TOTAL_SUBMITTED_IMAGES,
            "unique_valid_images": UNIQUE_VALID_IMAGES,
            "performance_only_unique_valid_images": 40,
            "gpu_trials": GPU_TRIALS,
            "parallel_trials": PARALLEL_TRIALS,
            "aggregation": "median across trials",
        },
        "full_workload_results": serialize_metrics(full_metrics),
        "performance_only_results": serialize_metrics(perf_metrics),
    }
    output_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "benchmark_results.json",
    )
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(output, handle, indent=2)
    print(f"\nSaved JSON results to: {output_path}")


def _child_main(spec: dict) -> None:
    if spec["kind"] == "gpu":
        payload = _gpu_trial_inprocess(spec)
    elif spec["kind"] == "parallel":
        payload = _parallel_trial_inprocess(spec["parallel_tasks"])
    else:
        raise ValueError(f"Unknown trial kind: {spec['kind']}")
    print(json.dumps(payload))


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--trial":
        _child_main(json.loads(sys.argv[2]))
    else:
        main()
