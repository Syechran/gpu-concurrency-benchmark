import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle


fig, ax = plt.subplots(figsize=(8.5, 11))
ax.set_xlim(0, 100)
ax.set_ylim(0, 100)
ax.axis("off")


def box(
    x0,
    y0,
    x1,
    y1,
    face,
    edge="#333333",
    lw=1.2,
    title=None,
    body=None,
    title_size=9.5,
    body_size=8.4,
):
    ax.add_patch(
        Rectangle(
            (x0, y0),
            x1 - x0,
            y1 - y0,
            facecolor=face,
            edgecolor=edge,
            linewidth=lw,
        )
    )
    if title:
        ax.text(
            (x0 + x1) / 2,
            y1 - 1.6,
            title,
            ha="center",
            va="top",
            fontsize=title_size,
            fontweight="bold",
        )
    if body:
        ax.text(
            (x0 + x1) / 2,
            (y0 + y1) / 2 - 0.5,
            body,
            ha="center",
            va="center",
            fontsize=body_size,
            linespacing=1.25,
        )


def arrow(x, y0, y1, label=None, label_y=None):
    ax.annotate(
        "",
        xy=(x, y1),
        xytext=(x, y0),
        arrowprops=dict(arrowstyle="-|>", lw=1.6, color="#222222"),
    )
    if label:
        yl = label_y if label_y is not None else (y0 + y1) / 2
        ax.text(
            x + 1.2,
            yl,
            label,
            ha="left",
            va="center",
            fontsize=8.0,
            color="#222222",
        )


ax.add_patch(
    Rectangle(
        (5, 63),
        90,
        35,
        facecolor="#e8f2fb",
        edgecolor="#2f5d8a",
        linewidth=1.4,
    )
)
ax.text(
    50,
    96.2,
    "USER SPACE",
    ha="center",
    va="top",
    fontsize=10.5,
    fontweight="bold",
    color="#1f3f5f",
)

box(
    10,
    80.5,
    90,
    94.5,
    "white",
    title="Python AI Application (PyTorch)",
    body=(
        "PriorityQueue + Lock / Semaphore / Event  |  Worker Threads or ProcessPool\n"
        "CUDACachingAllocator (user-space VRAM slab/pool manager)\n"
        "AMP autocast + inference_mode + SHA-256 memoization cache"
    ),
    title_size=9.4,
    body_size=8.3,
)

arrow(50, 80.5, 76.2, "CUDA Runtime API (libcudart)", 78.2)

box(
    20,
    65.5,
    80,
    76,
    "white",
    title="User-Mode CUDA Driver Library",
    body=(
        "Translates tensor ops into GPU command buffers (pushbuffers);\n"
        "manages streams, events, and memory mappings"
    ),
    title_size=9.2,
    body_size=8.2,
)

arrow(50, 65.5, 60.0, "ioctl() system calls / mmap()", 62.6)

ax.add_patch(
    Rectangle(
        (5, 23),
        90,
        37,
        facecolor="#e8f7ee",
        edgecolor="#2e6b45",
        linewidth=1.4,
    )
)
ax.text(
    50,
    59.2,
    "KERNEL SPACE",
    ha="center",
    va="top",
    fontsize=10.5,
    fontweight="bold",
    color="#1f4a30",
)

box(
    8,
    43.5,
    34,
    56.5,
    "white",
    title="VFS & I/O Subsystem",
    body="OS page cache\nNVMe / block drivers\nFile & buffer I/O",
    title_size=8.8,
    body_size=7.9,
)
box(
    37,
    43.5,
    63,
    56.5,
    "white",
    title="Virtual Memory Manager",
    body="Page tables / TLB\nPinned (page-locked)\nhost RAM pages",
    title_size=8.8,
    body_size=7.9,
)
box(
    66,
    43.5,
    92,
    56.5,
    "white",
    title="CPU Scheduler",
    body="CFS / EEVDF\nPreemption & priorities\n(os.nice on Unix)",
    title_size=8.8,
    body_size=7.9,
)

for x in (21, 50, 79):
    ax.annotate(
        "",
        xy=(50, 40.7),
        xytext=(x, 43.5),
        arrowprops=dict(arrowstyle="-|>", lw=1.2, color="#333333"),
    )

box(
    22,
    27.0,
    78,
    40.5,
    "white",
    title="NVIDIA GPU Kernel Driver",
    body=(
        "GPU context management  |  VRAM page tables\n"
        "Hardware interrupt handling  |  nvidia.ko (Linux)\n"
        "NVIDIA WDDM kernel driver (Windows)"
    ),
    title_size=9.0,
    body_size=8.1,
)

arrow(50, 27.0, 20.8, "PCIe Bus (MMIO registers & DMA engine)", 23.6)

ax.add_patch(
    Rectangle(
        (5, 1),
        90,
        19.5,
        facecolor="#fff3e6",
        edgecolor="#9a5a17",
        linewidth=1.4,
    )
)
ax.text(
    50,
    20.0,
    "HARDWARE LAYER",
    ha="center",
    va="top",
    fontsize=10.5,
    fontweight="bold",
    color="#6b3d0f",
)

box(
    8,
    2.8,
    38,
    16.5,
    "white",
    title="Discrete GPU",
    body="Copy Engines (DMA)\nStreaming Multiprocessors (SMs)\nGDDR6 / HBM VRAM",
    title_size=8.8,
    body_size=8.0,
)
box(
    41,
    2.8,
    61,
    16.5,
    "white",
    title="Multi-Core CPU",
    body="Executes Python\nand OS syscalls",
    title_size=8.8,
    body_size=8.0,
)
box(
    64,
    2.8,
    92,
    16.5,
    "white",
    title="System RAM",
    body="Process address spaces\nPinned host buffers",
    title_size=8.8,
    body_size=8.0,
)

plt.tight_layout(pad=0.2)
plt.savefig(
    "architecture_diagram.png",
    dpi=180,
    bbox_inches="tight",
    pad_inches=0.12,
    facecolor="white",
)
print("saved")
