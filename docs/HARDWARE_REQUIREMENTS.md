# Hardware requirements

## Why this page starts with measurements

A language model needs memory before anything else: weights, runtime, context
window and the operating system must fit together in RAM or VRAM, or the process
dies or thrashes. This page records what was actually measured, then derives
requirements from arithmetic rather than hope.

## The build environment, as measured

Measured on 2026-12-07 in the development environment with `nproc`, `free -g`,
`df -h`, `lscpu` and `nvidia-smi`:

| Resource | Measured value |
|---|---|
| OS | Debian GNU/Linux 12 (bookworm) |
| CPU | 2 vCPU, AMD EPYC, 1 thread per core |
| RAM | 3 GB total |
| Disk | 16 TB available (network volume) |
| GPU | none (`nvidia-smi` absent) |
| Python | 3.11.2 |
| Node.js | 24.23.0 |

**Consequence:** this environment can build, test and serve the platform, but it
**cannot** host a useful general-purpose model. With 3 GB of RAM and no GPU the
largest thing that fits is a very small quantised model, answering too slowly to
develop against. Inference testing in Phases 1–2 must use a deliberately tiny
model or a stub adapter, and must never be presented as a product experience.

**The owner's own machine has not been measured.** Until it is, the numbers
below are requirements, not observations.

## Requirements by model size (CPU-only, 4-bit quantisation)

Rule of thumb: memory ≈ weights × 1.2 for runtime and KV cache at a 4k context,
plus 2 GB for the OS and the application.

| Model class | Weights (4-bit) | Minimum RAM | Comfortable | Expected speed |
|---|---|---|---|---|
| 0.5–1B | 0.4–0.7 GB | 4 GB | 8 GB | usable for short answers |
| 3–4B | 2.0–2.5 GB | 8 GB | 16 GB | slow but workable |
| 7–8B | 4.5–5 GB | 16 GB | 32 GB | minutes per long answer on CPU |
| 13–14B | 8–9 GB | 24 GB | 32 GB | CPU impractical; GPU advised |
| 30B+ | 18 GB+ | 32 GB | 48 GB + GPU | GPU required |

With a GPU, VRAM replaces much of the RAM requirement, provided the whole model
fits; partial offload works but costs speed.

## Minimum supported configuration (Phase 2 exit)

- 4 CPU cores, x86-64 or ARM64
- 8 GB RAM
- 10 GB free disk (a 3–4B model plus the toolchain)
- Linux, macOS, or Windows with WSL2

## Recommended configuration

- 8+ CPU cores, 16–32 GB RAM
- GPU with 8–24 GB VRAM, or Apple Silicon with unified memory
- 40 GB free disk for two or three models and their caches

## Disk in practice

A 4-bit 7B model is ~4.5 GB; an embedding model for the knowledge engine is
100–500 MB; the SQLite database grows with conversation history, not with model
size. Budget 40 GB to hold several models and still keep documents.

## The one question Phase 0 asks the owner

Which machine will PENGUIN AI actually run on — its CPU, RAM and GPU decide the
default model class, and therefore the experience the platform ships with. Until
that is answered the default is the 3–4B class at 4-bit: the largest model that
runs acceptably with no GPU.
