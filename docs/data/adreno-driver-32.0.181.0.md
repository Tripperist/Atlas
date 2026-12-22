# Data sheet: Adreno driver 32.0.172.2 and 32.0.181.0, llama.cpp OpenCL, 2026-10-29

Measurements only. No interpretation: that is in [../ADRENO-DRIVER-32.0.181.0.md](../ADRENO-DRIVER-32.0.181.0.md)
and [../BENCHMARKS.md](../BENCHMARKS.md#adreno-driver-3201810-against-3201722-2026-10-29).

**Fixed in 32.0.187.1:** the GPU figures returned, see [Adreno 32.0.187.1](#adreno-3201871-2026-12-22). The sections
before it record the two older drivers.

## System

| | |
| --- | --- |
| Machine | Microsoft Surface Laptop, Snapdragon X2 Elite (X2E78100), 64 GB |
| GPU | Qualcomm Adreno X2-85 |
| Adreno driver, before / after | 32.0.172.2 / 32.0.181.0 |
| NPU driver (both) | 30.0.228.10000 |
| OS (both) | Windows 11 ARM64, 10.0.28120 |
| Power | AC, battery 100 %, scheme Balanced, CPU idle at the start of each run |

## Software (identical before and after)

| | |
| --- | --- |
| llama.cpp (stock) | b10566, `bb4caa754`, asset `llama-b10566-bin-win-opencl-adreno-arm64.zip`, SHA256 `d78bd4db577eff9f8e3d77fe43e921c2c43aed9bacb35350723b23eaf373decd` |
| GenieX | v0.9.3 (llama.cpp `e467e5b`) |
| Foundry Local | 0.12.1 |
| ONNX Runtime / GenAI / QNN | 1.30.0 / 0.17.1 / 2.7.0 |
| Models | `unsloth/Qwen3-0.6B-GGUF` `Qwen3-0.6B-Q4_0.gguf`; `unsloth/Qwen3-4B-GGUF` Q4_0; `unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF` Q4_0 |

## GenieX was benchmarked and shows the same slowdown

GenieX (v0.9.3, which runs GGUF models on its bundled llama.cpp `e467e5b`, OpenCL backend for the GPU) was measured
on both drivers with two of its own tools, in the same two `stack-compare` runs as everything else below. On the GPU
it is affected; on the CPU and NPU it is not.

| GenieX measurement (Qwen3-4B Q4_0, GGUF, llama.cpp engine) | 32.0.172.2 | 32.0.181.0 | Change |
| --- | --- | --- | --- |
| GPU decode, `geniex-bench`, 512-token prompt (tok/s) | 29.54 | 9.04 | −69 % |
| GPU decode, `geniex infer --compute gpu`, short prompt (tok/s) | 31.2 | 8.9 | −72 % |
| GPU prefill, `geniex-bench`, 512 tokens (tok/s) | 335.07 | 305.71 | −8.8 % |
| GPU first token, `geniex-bench`, 512 tokens (s) | 1.53 | 1.68 | +0.15 s |
| CPU decode, `geniex-bench` / `geniex infer` (tok/s) | 30.21 / 33.7 | 30.49 / 32.0 | +0.9 % / −5 % |
| NPU decode, `geniex-bench` / `geniex infer` (tok/s) | 28.97 / 31.4 | 28.69 / 31.6 | −1.0 % / +0.6 % |
| NPU decode, QAIRT engine, `geniex-bench` (tok/s) | 33.68 | 32.80 | −2.6 % |

GenieX's CPU and NPU paths, and its QAIRT engine, did not move; only the GPU path did. The stock llama.cpp b10566
control on the same GPU fell by a similar amount (Qwen3-0.6B decode 98.12 to 12.84 tok/s, Qwen3-Coder-30B decode
26.80 to 5.86), so the slowdown is not specific to GenieX's build. GenieX's repository
(`qualcomm/GenieX`, commit `d66de04`) builds llama.cpp with `GGML_OPENCL` on and carries three Adreno OpenCL patches
(`sdk/patches/llama-opencl-adreno-*.patch`); the QAIRT engine ignores `--compute`.

### More GenieX models, GPU and CPU, on 32.0.181.0 only (2026-10-31)

The same two tools on three more models, all Q4_0 GGUF through the llama.cpp engine, run on the new driver after the
suite runs above (AC power, battery 100 %, Balanced, CPU 3 to 5 % busy at the start of each step, nothing else
running). Prefill is a 512-token prompt, 3 repeats; `geniex infer` is the 160-token short-prompt run, 3 runs per unit.
Stock llama.cpp b10566 on the same driver is from the `stack-compare` run above.

| Model | Tool | GPU decode | GPU prefill | GPU first token | CPU decode | CPU prefill |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen3-0.6B | `geniex-bench` | 11.79 | 1,291.08 | 397 ms | 110.95 | 1,339.26 |
| Qwen3-0.6B | `geniex infer` | 11.80 | | 0.1 s | 121.10 | |
| Qwen3-1.7B | `geniex-bench` | 11.66 | 681.33 | 752 ms | 59.39 | 551.07 |
| Qwen3-1.7B | `geniex infer` | 11.30 | | 0.2 s | 60.90 | |
| Qwen3-Coder-30B | `geniex-bench` | 4.88 | 67.53 | 7,582 ms | 29.52 | 125.92 |
| Qwen3-Coder-30B | `geniex infer` | 4.70 | | 0.6 s | 32.90 | |

Same driver, stock llama.cpp b10566 for comparison: Qwen3-0.6B GPU decode 12.84, prefill (256) 1,201.80; Qwen3-Coder-30B
GPU decode 5.86, prefill 68.19. The Qwen3-1.7B was not run on stock llama.cpp.

Old-driver GenieX figures for the same cells: there are none for the Qwen3-0.6B or the Qwen3-1.7B. For the
Qwen3-Coder-30B (`geniex-bench`, 512-token prompt, 32.0.172.2) the history holds GenieX v0.9.0 on 2026-10-17, on AC
power: decode 31.57, prefill 288.48. Earlier sessions on the same driver (GenieX v0.8.0 and v0.9.0, 2026-10-15 and
10-16) gave decode 17.42 to 28.9 and prefill 285.8 to 302.9; those records do not say whether the machine was on AC
power. The 30B was run with `-CtxSize 4096`; the others used the model default. The GenieX version differs from the
v0.9.3 used on the new driver.

A first pass of the 0.6B and 1.7B steps (15:09 to 15:25) overlapped a background file search (`find`, about one
core); the harness warned at the start of those steps and the CPU figures were far too low (0.6B CPU decode 1.5 to
5 tok/s). Those eight records are marked `valid = false` in the history and the figures above are from a rerun on the
idle machine (15:32 to 15:38). The 30B steps ran after the search had finished and were not rerun.

Not measured with GenieX: the `geniex serve` OpenAI-compatible endpoint on the GPU, the long-context runs
(`longctx`, 896 to 6,784 tokens) on the new driver, any quantisation other than Q4_0, any model other than the four
above, and any GenieX build other than v0.9.3.

## Commands

```text
llama-bench.exe -m Qwen3-0.6B-Q4_0.gguf -ngl 99 -p 256 -n 32 -r 3     (GPU)
llama-bench.exe -m Qwen3-0.6B-Q4_0.gguf -ngl 0  -p 256 -n 32 -r 3     (CPU)
llama-bench.exe -m Qwen3-Coder-30B-A3B-Instruct-Q4_0.gguf -ngl 99 -p 512 -n 128 -r 1   (30B, GPU)
llama-bench.exe -m Qwen3-Coder-30B-A3B-Instruct-Q4_0.gguf -ngl 0  -p 512 -n 128 -r 1   (30B, CPU)
```

GenieX v0.9.3, `geniex-bench` (512-token prompt, 128 generated tokens, 3 repeats; reports the median of the repeats):

```text
geniex-bench.exe --plugin llama_cpp --device gpu -m unsloth/Qwen3-4B-GGUF:Q4_0 -p 512 -n 128 -r 3                       (4B, GPU)
geniex-bench.exe --plugin llama_cpp --device cpu -m unsloth/Qwen3-4B-GGUF:Q4_0 -p 512 -n 128 -r 3                       (4B, CPU)
geniex-bench.exe --plugin llama_cpp --device npu -m unsloth/Qwen3-4B-GGUF:Q4_0 -p 512 -n 128 -r 3                       (4B, NPU)
geniex-bench.exe --plugin qairt     --device npu -m qualcomm/Qwen3-4B:W4A16 -p 512 -n 128 -r 3                          (4B, QAIRT, NPU)
geniex-bench.exe --plugin llama_cpp --device cpu -m unsloth/Phi-4-mini-reasoning-GGUF:Q4_0 -p 512 -n 128 -r 3           (Phi-4-mini, CPU)
geniex-bench.exe --plugin llama_cpp --device npu -m unsloth/Phi-4-mini-reasoning-GGUF:Q4_0 -p 512 -n 128 -r 3           (Phi-4-mini, NPU)
geniex-bench.exe --plugin llama_cpp --device gpu -m unsloth/Qwen3-0.6B-GGUF:Q4_0 -p 512 -n 128 -r 3                     (0.6B, GPU; new driver only)
geniex-bench.exe --plugin llama_cpp --device cpu -m unsloth/Qwen3-0.6B-GGUF:Q4_0 -p 512 -n 128 -r 3                     (0.6B, CPU; new driver only)
geniex-bench.exe --plugin llama_cpp --device gpu -m unsloth/Qwen3-1.7B-GGUF:Q4_0 -p 512 -n 128 -r 3                     (1.7B, GPU; new driver only)
geniex-bench.exe --plugin llama_cpp --device cpu -m unsloth/Qwen3-1.7B-GGUF:Q4_0 -p 512 -n 128 -r 3                     (1.7B, CPU; new driver only)
geniex-bench.exe --plugin llama_cpp --device gpu -m unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 -p 512 -n 128 -r 3 -c 4096   (30B, GPU; new driver only)
geniex-bench.exe --plugin llama_cpp --device cpu -m unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 -p 512 -n 128 -r 3 -c 4096   (30B, CPU; new driver only)
```

GenieX v0.9.3, `geniex infer` (short prompt, 160 tokens; each line run 3 times per model and unit, the units
interleaved and the order reversed on alternate rounds; one warm-up call per model, excluded:
`geniex infer <model> -p 'hi' --max-tokens 8 --think=false`):

```text
geniex infer unsloth/Qwen3-4B-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute gpu --power-mode burst --seed 42 --think=false   (4B, GPU)
geniex infer unsloth/Qwen3-4B-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute cpu --power-mode burst --seed 42 --think=false   (4B, CPU)
geniex infer unsloth/Qwen3-4B-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute npu --power-mode burst --seed 42 --think=false   (4B, NPU)
geniex infer unsloth/Qwen3-0.6B-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute gpu --power-mode burst --seed 42 --think=false   (0.6B, GPU; new driver only)
geniex infer unsloth/Qwen3-0.6B-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute cpu --power-mode burst --seed 42 --think=false   (0.6B, CPU; new driver only)
geniex infer unsloth/Qwen3-1.7B-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute gpu --power-mode burst --seed 42 --think=false   (1.7B, GPU; new driver only)
geniex infer unsloth/Qwen3-1.7B-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute cpu --power-mode burst --seed 42 --think=false   (1.7B, CPU; new driver only)
geniex infer unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute gpu --power-mode burst --seed 42 --think=false   (30B, GPU; new driver only)
geniex infer unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 -p "Explain how a lithium-ion battery works, in detail." --max-tokens 160 --compute cpu --power-mode burst --seed 42 --think=false   (30B, CPU; new driver only)
```

`geniex-bench.exe` is the harness published with the GenieX release (`geniex-bench-windows-arm64-v0.9.3.zip`). The
repository's wrappers run these lines and record the results: `Scripts/Invoke-BenchPrefill.ps1` (`-Matrix` for the
first six; `-Model <model> -Plugin llama_cpp -Device gpu,cpu`, and `-CtxSize 4096` for the 30B, for the rest) and
`Scripts/Invoke-BenchDecode.ps1` (`-Model <model> -Compute gpu,cpu[,npu] -Repeat 3`). The wrapper adds `--output-json
<file>` to each `geniex-bench` line. `--compute` and `--device` have no effect on the QAIRT bundle.

The 0.6B "runs" below are the same command with `-p 256 -n 32 -r 1 -o json`, two rounds (GPU first, then CPU first),
reported as the mean of the two rounds. The 30B rows are 3 interleaved rounds, the median.

## llama-bench output captured on 32.0.181.0 (0.6B, `-r 3`)

```text
| model                          |       size |     params | backend    | ngl |            test |                  t/s |
| ------------------------------ | ---------: | ---------: | ---------- | --: | --------------: | -------------------: |
| qwen3 0.6B Q4_0                | 358.78 MiB |   596.05 M | OpenCL     |  99 |           pp256 |      1183.38 ± 25.35 |
| qwen3 0.6B Q4_0                | 358.78 MiB |   596.05 M | OpenCL     |  99 |            tg32 |         12.58 ± 0.02 |
| qwen3 0.6B Q4_0                | 358.78 MiB |   596.05 M | OpenCL     |   0 |           pp256 |      1635.23 ± 24.97 |
| qwen3 0.6B Q4_0                | 358.78 MiB |   596.05 M | OpenCL     |   0 |            tg32 |       162.10 ± 18.44 |

build: bb4caa754 (10566)
```

`llama-bench` reports `gpu_info` "Qualcomm(R) Adreno(TM) X2-85 GPU", `cpu_info` "Snapdragon X2 Elite @ 4.03 GHz",
`backends` "OpenCL". No `llama-bench` table was captured on 32.0.172.2.

## 0.6B, tok/s, one row per run (mean of 2 rounds)

| Time | Driver | GPU `tg32` | GPU `pp256` | CPU `tg32` | CPU `pp256` |
| --- | --- | --- | --- | --- | --- |
| 2026-10-29 14:35 | 181.0 | 13.0 | 1,164 | 189 | 1,645 |
| 2026-10-29 14:41 | 181.0 | 12.6 | 1,196 | 159 | 1,503 |
| 2026-10-29 14:42 | 181.0 | 13.1 | 1,193 | 188 | 1,664 |
| 2026-10-29 14:49 | 172.2 | 100.3 | 1,355 | 195 | 1,685 |
| 2026-10-29 14:50 | 172.2 | 100.7 | 1,303 | 184 | 1,556 |
| 2026-10-29 15:06 | 172.2 | 98.2 | 1,264 | 184 | 1,544 |
| 2026-10-29 15:11 | 181.0 | 13.0 | 1,194 | 187 | 1,572 |
| 2026-10-29 15:12 | 181.0 | 13.0 | 1,217 | 191 | 1,560 |
| 2026-10-29 15:25 | 181.0 | 12.9 | 1,193 | 188 | 1,565 |
| 2026-10-17 (12 readings) | 172.2 | mean 95.3, range 93 to 97 | mean 1,508, range 1,352 to 1,792 | mean 166, range 127 to 187 | mean 1,541, range 1,363 to 1,662 |

The driver was changed between 14:42 and 14:49 (to 172.2) and between 15:06 and 15:11 (to 181.0).

## Full suite runs, same software, only the driver differs

Run folders `20261029-145037-stack-compare` (172.2, stack `50595dce79eb`) and `20261029-151203-stack-compare` (181.0,
stack `b1e7645e6ede`). Each has 21 figures. Prefill is tok/s on a 512-token prompt unless stated; decode is tok/s.

**GPU, OpenCL**

| Model, build, test | 172.2 | 181.0 |
| --- | --- | --- |
| Qwen3-0.6B, stock, `-p 256 -n 32`: decode | 98.12 | 12.84 |
| Qwen3-0.6B, stock: prefill (256) | 1,184.49 | 1,201.80 |
| Qwen3-4B, GenieX llama.cpp: decode | 29.54 | 9.04 |
| Qwen3-4B, GenieX llama.cpp: prefill | 335.07 | 305.71 |
| Qwen3-4B, GenieX llama.cpp: first token (s) | 1.53 | 1.68 |
| Qwen3-4B, short prompt, 160 tokens: decode | 31.2 | 8.9 |
| Qwen3-4B, short prompt: first token (s) | 0.2 | 0.3 |
| Qwen3-Coder-30B, stock, `-p 512 -n 128`: decode | 26.80 | 5.86 |
| Qwen3-Coder-30B, stock: prefill | 248.36 | 68.19 |

**CPU**

| Model, build, test | 172.2 | 181.0 |
| --- | --- | --- |
| Qwen3-0.6B, stock: decode / prefill | 181.11 / 1,671.77 | 187.18 / 1,692.12 |
| Qwen3-4B, GenieX llama.cpp: decode / prefill | 30.21 / 264.07 | 30.49 / 261.12 |
| Qwen3-4B, short prompt: decode | 33.7 | 32.0 |
| Phi-4-mini-reasoning, GenieX llama.cpp: decode / prefill | 33.56 / 313.22 | 33.42 / 318.91 |
| Qwen3-Coder-30B, stock: decode / prefill | 40.04 / 126.25 | 41.53 / 134.18 |

**NPU (separate driver, unchanged)**

| Model, runtime | 172.2 | 181.0 |
| --- | --- | --- |
| Qwen3-4B, QAIRT: decode / prefill | 33.68 / 2,197.58 | 32.80 / 2,127.32 |
| Qwen3-4B, GenieX llama.cpp: decode / prefill | 28.97 / 1,482.48 | 28.69 / 1,486.89 |
| Qwen3-4B, short prompt: decode | 31.4 | 31.6 |
| Qwen3-1.7B, short prompt: decode | 68.4 | 67.8 |
| Phi-4-mini-reasoning, GenieX llama.cpp: decode / prefill | 31.18 / 1,638.17 | 31.56 / 1,649.95 |
| Phi-4-mini-reasoning, ONNX Runtime GenAI, Python: decode / prefill | 16.32 / 405.70 | 16.69 / 413.80 |
| Phi-4-mini-reasoning, ONNX Runtime GenAI, C#: decode / prefill | 18.80 / 456.80 | 18.53 / 453.50 |

## GPU through WebGPU (Foundry Local, `qwen3-0.6b-generic-gpu:2`)

Streamed, open-ended prompt ("Write a long, detailed essay about the history of maritime navigation."), 60-second
limit, one run each, console runs.

| Run | 172.2 (2026-10-19) | 181.0 (2026-10-29) |
| --- | --- | --- |
| Session API, greedy: tok/s, tokens | 87.9, 929 | 90.1, 929 |
| Chat client API, greedy: tok/s, tokens | 90.9, 689 | 89.9, 689 |
| Session API, SDK defaults: tok/s | 88.2 | 90.7 |
| Chat client API, SDK defaults: tok/s | 90.9 | 89.4 |
| GPU engine utilization | 95 to 98 % | 95 to 96 % |

## llama.cpp OpenCL: Adreno xmem GEMM setting, new driver only (2026-10-31)

Run on 32.0.181.0, AC power, battery 100 %, scheme Balanced, stock b10566, GPU (`-ngl 99`). The two settings were
interleaved, one after the other in each round; each cell is `llama-bench` `avg_ts` in tok/s, per round, then the
median. The 0.6B used `-p 256 -n 32 -r 3` (2 rounds); the 30B used `-p 512 -n 128 -r 1` (3 rounds).

```text
GGML_OPENCL_ADRENO_XMEM_GEMM unset      (xmem off in b10566)
GGML_OPENCL_ADRENO_XMEM_GEMM=0          (xmem on in b10566: the variable only has to be set)
```

In b10566 (`ggml-opencl.cpp`, line 5997) `adreno_xmem_gemm_enabled` is `getenv("GGML_OPENCL_ADRENO_XMEM_GEMM") != nullptr`
on Adreno, so any value, including `0`, enables it. Upstream `19cce69` (2026-10-27) reads the value and defaults to on.

| Test | Variable unset | Variable set to `0` |
| --- | --- | --- |
| Qwen3-0.6B prefill (256) | 1,216.73 / 1,230.11, median 1,223.42 | 1,213.26 / 1,186.34, median 1,199.80 |
| Qwen3-0.6B decode | 11.97 / 11.86, median 11.91 | 11.91 / 11.85, median 11.88 |
| Qwen3-Coder-30B prefill (512) | 70.56 / 70.49 / 70.26, median 70.49 | 69.38 / 70.09 / 70.50, median 70.09 |
| Qwen3-Coder-30B decode | 5.28 / 6.00 / 6.18, median 6.00 | 6.03 / 6.01 / 5.34, median 6.01 |

Enabling the xmem path did not change any figure outside the run-to-run spread. The models are Q4_0; the xmem path
is described upstream as an F16 x F32 GEMM. Not run on 32.0.172.2. `llama-bench -o json` left the output array
without its closing `]` and the wrapper script exited with code 5; all ten files held complete results.

## After a software update, Adreno driver unchanged at 32.0.181.0 (2026-12-15)

The workspace was updated on 2026-12-15 with `Scripts/Update-Workspace.ps1 -Apply` and measured again on the same
laptop, still on Adreno driver **32.0.181.0**. Compared with the 2026-10-29 run on 32.0.181.0 (stack `b1e7645e6ede`):

| | 2026-10-29 (`b1e7645e6ede`) | 2026-12-15 (`61fd2ad6791b`) |
| --- | --- | --- |
| Adreno driver | 32.0.181.0 | 32.0.181.0 |
| NPU driver | 30.0.228.10000 | 30.0.230.10000 |
| GenieX | v0.9.3 (llama.cpp `e467e5b`) | v0.13.0 (llama.cpp `56354d9`) |
| `geniex-bench` harness | v0.9.3 | v0.13.0 (SHA256 verified) |
| onnxruntime / onnxruntime-genai / onnxruntime-qnn | 1.30.0 / 0.17.1 / 2.7.0 | 1.32.0 / 0.20.0 / 2.9.0 |
| Foundry Local, Windows build | 0.12.1, 28120 | 0.12.1, 28120 |
| Stock llama.cpp (control, canary) | b10566 | b10566 (unchanged binary) |

The table lists the Python packages. The C# programs use the NuGet versions pinned in their `.csproj` files, which were
not updated and last changed on 2026-10-16: for `OrtBench` that is Microsoft.ML.OnnxRuntime 1.30.0,
Microsoft.ML.OnnxRuntimeGenAI 0.17.1 and Qualcomm.ML.OnnxRuntime.QNN 2.6.0 (its default `QnnVersion`). So the C#
rows below ran on the same ONNX Runtime packages on both dates, and only the Python rows ran on the updated ones.

`uv sync --upgrade` also updated 26 other Python packages (among them `foundry-local-sdk` 2.4.1 to 2.5.0 and
`huggingface_hub` 2.4.0 to 2.7.0), and the GenieX installer took v0.11.0 to v0.13.0 (SHA256 verified). An intermediate
state (stack `fa6850f98a90`: GenieX v0.11.0, onnxruntime 1.31.0, onnxruntime-genai 0.19.0, onnxruntime-qnn 2.8.0) was
only smoke-tested. The GenieX v0.13.0 release notes (2026-12-11) list, among other items, "default llama.cpp Hexagon
matmul to W8A8 INT HMX" (qualcomm/GenieX#1713); v0.12.0 (2026-11-24) lists a bump of the bundled QAIRT to 2.51.

Conditions: AC power, battery 100 %, scheme Balanced, CPU 2 to 6 % busy at the start of each suite step and repeat
(11 % at the first canary attempt), run folder `20261215-202629-stack-compare` (an earlier attempt,
`20261215-202544-stack-compare`, stopped at the canary and ran no step).

**Canary (stock llama.cpp b10566, Qwen3-0.6B, against its recorded AC reference of 5 runs):**

| Reading | CPU prefill | CPU decode | GPU prefill | GPU decode |
| --- | --- | --- | --- | --- |
| Reference (5 runs) | 1,671.6 | 187.1 | 1,288.5 | 100.4 |
| 20:25, first attempt | 1,508.4 | 169.9 | 1,172.0 | 12.9 (13 %) |
| 20:26, before the suite | 1,600.9 | 170.2 | 1,179.2 | 12.9 (13 %) |
| after the suite | 1,548.1 | 180.7 | 1,189.7 | 12.9 (13 %) |

The canary aborts on GPU decode (below 60 % of the reference) in all three readings; the suite was run with
`-IgnoreCanary`.

**GenieX, `geniex-bench`, 512-token prompt, 128 generated, 3 repeats (prefill tok/s / decode tok/s):**

| Cell | 2026-10-29 (v0.9.3) | 2026-12-15, suite run | repeat 1 | repeat 2 |
| --- | --- | --- | --- | --- |
| Qwen3-4B, llama.cpp, NPU | 1,486.89 / 28.69 | 4,296.09 / 34.93 | 4,352.04 / 34.70 | 4,299.81 / 34.18 |
| Phi-4-mini, llama.cpp, NPU | 1,649.95 / 31.56 | 3,864.21 / 36.99 | 3,856.03 / 37.07 | 3,781.14 / 36.70 |
| Qwen3-4B, QAIRT, NPU | 2,127.32 / 32.80 | 2,136.82 / 27.69 | 2,198.36 / 34.73 | 2,239.03 / 33.56 |
| Qwen3-4B, llama.cpp, GPU | 305.71 / 9.04 | 409.76 / 9.59 | 413.39 / 9.63 | 406.01 / 9.27 |
| Qwen3-4B, llama.cpp, CPU | 261.12 / 30.49 | 283.51 / 31.51 | 272.24 / 31.14 | 258.76 / 28.78 |
| Phi-4-mini, llama.cpp, CPU | 318.91 / 33.42 | 339.15 / 34.00 | 309.78 / 33.08 | 285.34 / 29.29 |

First token (s), same runs, in the same row order:

| Cell | 2026-10-29 | 2026-12-15, suite run | repeat 1 | repeat 2 |
| --- | --- | --- | --- | --- |
| Qwen3-4B, llama.cpp, NPU | 0.34 | 0.12 | 0.12 | 0.12 |
| Phi-4-mini, llama.cpp, NPU | 0.31 | 0.13 | 0.13 | 0.14 |
| Qwen3-4B, QAIRT, NPU | 0.24 | 0.24 | 0.23 | 0.23 |
| Qwen3-4B, llama.cpp, GPU | 1.68 | 1.25 | 1.24 | 1.26 |
| Qwen3-4B, llama.cpp, CPU | 1.96 | 1.81 | 1.88 | 1.98 |
| Phi-4-mini, llama.cpp, CPU | 1.61 | 1.51 | 1.65 | 1.79 |

The two repeats were `Scripts/Invoke-BenchPrefill.ps1 -Matrix -PromptTokens 512 -Repeat 3` run twice in a row (20:46
and 20:49), CPU 2.8 % and 6 % busy at the start.

**GenieX, `geniex infer`, Qwen3-4B Q4_0, short prompt, 160 tokens, 3 runs (tok/s, per run, then mean):**

| Unit | 2026-10-29 | 2026-12-15 |
| --- | --- | --- |
| CPU | 32.0 | 31.4, 33.9, 30.8: 32.0 |
| GPU | 8.9 | 9.5, 9.3, 9.3: 9.4 |
| NPU | 31.6 | 36.4, 36.5, 36.5: 36.5 |

First token (s), 2026-10-29 then 2026-12-15: CPU 0.10 then 0.13, GPU 0.30 then 0.17, NPU 0.10 then 0.10 (`geniex
infer` rounds to 0.1 s). GPU engine utilisation peaked at 61 to 64 % during the GPU runs.

**Qwen3-1.7B Q4_0, NPU, `Update-Workspace.ps1` smoke test** (one short run each, not interleaved; CPU 7.4 % busy
before and 30 % busy after, with a browser using 0.5 to 1 core): 72.6 tok/s on GenieX v0.11.0 (stack `fa6850f98a90`), 76.9 on v0.13.0. The
2026-10-29 suite figure for the same model and unit was 67.8.

**Stock llama.cpp b10566, Qwen3-Coder-30B Q4_0, `-p 512 -n 128`, 3 interleaved rounds (tok/s):**

| | 2026-10-29 | 2026-12-15, per round |
| --- | --- | --- |
| GPU decode | 5.86 | 5.4, 5.4, 5.8 |
| GPU prefill | 68.19 | 68.4, 68.4, 68.2 |
| CPU decode | 41.53 | 29.9, 36.9, 40.6 |
| CPU prefill | 134.18 | 123.6, 123.7, 133.2 |

**ONNX Runtime GenAI, Phi-4-mini-reasoning, NPU, 512 prompt / 128 generated, 3 rounds, Python and C# interleaved
(decode tok/s per round; the harness's printed mean and range):**

| | 2026-10-29 (median figures) | 2026-12-15, per round | mean (range) |
| --- | --- | --- | --- |
| Python (updated packages: onnxruntime 1.32.0, genai 0.20.0, qnn 2.9.0) | decode 16.69, prefill 413.80 | 20.2, 16.9, 17.7 | 18.3 (16.9 to 20.2), prefill 468.4 |
| C# (same NuGet versions on both dates: 1.30.0, 0.17.1, QNN 2.6.0) | decode 18.53, prefill 453.50 | 18.6, 17.2, 19.1 | 18.3 (17.2 to 19.1), prefill 437.7 |

Commands: the same `geniex-bench`, `geniex infer` and `llama-bench` lines as in the Commands section above, run by
`Scripts/Invoke-BenchSuite.ps1 -Suite stack-compare -IgnoreCanary`. The `Compare-BenchStacks.ps1 -From b1e7645e -To
61fd2ad6` report calls the stock llama.cpp controls "held" (four figures within 10 %) and lists the six components in
the first table as the only differences between the stacks.

**Later on 2026-12-15, after the C# pins and the system tools were updated.** The C# NuGet pins moved to
Microsoft.ML.OnnxRuntime 1.32.0, Microsoft.ML.OnnxRuntimeGenAI 0.20.0 and Qualcomm.ML.OnnxRuntime.QNN 2.9.0
(Microsoft.AI.Foundry.Local 2.5.0 for `AtlasChat` and `FoundryProbe`; all five projects build). `winget` took uv 0.13.5
to 0.13.15, Python 3.14.7 to 3.14.11 (the virtualenv was rebuilt from the lock at the same package versions; all 10,890
installed files match their recorded hashes), Git 2.55.0.5 to 2.56.1.2 and the Foundry Local CLI 0.12.1 to 0.14.0. The
stack id stayed `61fd2ad6791b`, because it leaves out Foundry Local, the NuGet pins and the interpreter; each history
record stores the Foundry version separately, and every figure above was measured with Foundry Local 0.12.1.

`Scripts/Invoke-BenchSuite.ps1 -Suite ort -IgnoreCanary` on that state (AC power, CPU 3.1 % busy at the start of the
step; 14.1 % at the first canary reading, with a browser and the Claude app using about 0.4 core each; canary GPU decode
12.6 and 12.0 tok/s, abort as before). ONNX Runtime GenAI, Phi-4-mini-reasoning, NPU, 512 prompt / 128 generated, 3
rounds, Python and C# interleaved:

| | Decode per round (tok/s) | Mean (range) | Prefill |
| --- | --- | --- | --- |
| Python, onnxruntime 1.32.0, genai 0.20.0, qnn 2.9.0 | 17.0, 18.8, 15.9 | 17.3 (15.9 to 18.8) | 421.1 |
| C#, onnxruntime 1.32.0, genai 0.20.0, qnn 2.9.0 | 17.4, 17.5, 17.5 | 17.5 (17.4 to 17.5) | 434.5 |
| C#, earlier pins 1.30.0, 0.17.1, qnn 2.6.0, same day | 18.6, 17.2, 19.1 | 18.3 (17.2 to 19.1) | 437.7 |
| C#, earlier pins, 2026-10-29 | | 18.53 | 453.50 |

## NPU output quality, GenieX v0.13.0 (2026-12-15)

The change that moved NPU prefill was GenieX v0.13.0 making W8A8 the default Hexagon matmul (release notes,
qualcomm/GenieX#1713). These runs check whether the answers changed, and what that default accounts for in speed. Same
laptop, Adreno 32.0.181.0, GenieX v0.13.0 (llama.cpp `56354d9`), Qwen3 GGUF Q4_0. The power state was not recorded for
these runs; the prefill figures below match the AC runs of the same day (4,296 to 4,352 tok/s), so the machine was in its
normal state.

**What W8A8 accounts for in prefill.** `geniex-bench`, Qwen3-4B, llama.cpp, NPU, 512-token prompt, 128 generated, `-r 3`,
the two settings interleaved for 3 rounds (median per round, then the three rounds):

| Setting | Prefill tok/s per round | Decode tok/s | First token |
| --- | --- | --- | --- |
| default (W8A8 matmul; attention at GenieX's default) | 4,292, 4,250, 4,269 | 34.4, 34.4, 34.4 | 119 to 121 ms |
| `GGML_HEXAGON_MM_SELECT=2 GGML_HEXAGON_FA_SELECT=2` (FP16 HMX matmul and attention, the pre-v0.13.0 default) | 2,076, 2,074, 2,078 | 34.4, 34.4, 34.4 | 247 ms |

On GenieX v0.9.3 the same cell measured 1,486.89 tok/s (above). The variable setting follows the pull request's
description of the previous default.

**Answers, greedy** (`--temperature 0 --top-k 1 --seed 1 --think=false`, at most 160 tokens; the code is in
`evals/npu-quality/`). Checks passed of 22 short prompts (6 arithmetic and logic, 5 facts, 4 output format, 2 code
reading, 5 tool-call proposals), then the 8 questions about a 9,544-character (1,671-word, about 2,300-token) document:

| Model, check | CPU | NPU, FP16 setting | NPU, default (W8A8) |
| --- | --- | --- | --- |
| Qwen3-4B, short prompts | 18/22 | 18/22 | 19/22 |
| Qwen3-4B, of which tool calls | 5/5 | 5/5 | 5/5 |
| Qwen3-4B, document questions | 8/8 | 8/8 | 8/8 |
| Qwen3-1.7B, short prompts | 18/22 | 18/22 | 18/22 |
| Qwen3-1.7B, of which tool calls | 5/5 | 5/5 | 5/5 |
| Qwen3-4B, short answers identical to the CPU's | n/a | 20/22 (prefix share 0.92) | 19/22 (0.93) |
| Qwen3-4B, document answers identical to the CPU's | n/a | 8/8 | 8/8 |
| Qwen3-1.7B, short answers identical to the CPU's | n/a | 18/22 (0.90) | 18/22 (0.86) |
| Qwen3-4B, mean decode tok/s over the 30 answers | 31.8 | 33.7 | 33.7 |

By category on the 4B (CPU, FP16, W8A8): arithmetic and logic 3/6 in all three, facts 5/5, output format 4/4, code reading
1/2, 1/2 and 2/2. The one prompt whose result differed between variants was `print('ab'*3)` on the 4B: the CPU and the
FP16 setting printed the alphabet doubled up (`abbccdd...`) and the default printed `ababab`. The prompts failed by every
variant on both models are the same ones (for example `1234 + 8765`, where the 4B answered `21099` on the CPU and the FP16
setting and `2109` on the default). The default NPU configuration repeated itself on all 22 short prompts (22/22 identical
texts on a second run). The answer texts are kept on the measuring machine (`.atlas-local/benchmarks/quality/`).

**Prompt set.** 22 fixed short prompts; one document built from a seeded generator with eight planted facts (a hotel
price, a gate, a date, a name, a closing time, a number of days, a baggage weight, an access code) at 4, 17, 30, 43, 56,
69, 82 and 94 % of its length. The tool-call prompts give three tool signatures in a system prompt and ask for a JSON
call; one asks a question that needs no tool.

## Adreno 32.0.187.1 (2026-12-22)

Qualcomm's [release notes](https://apigwx-aws.qualcomm.com/qsc/public/v1/api/download/software/tools/Windows_Graphics_Driver/Windows/ARM64/2026.12.1/release-notes/Qualcomm_Adreno_Driver-v2026.12.1.pdf)
for this version list, for Snapdragon X2: "LLM performance degradation reported has been fixed". They give no cause, and
their known issues still mention performance limitations in some GenAI models.

| | |
| --- | --- |
| Adreno driver | 32.0.181.0 before, **32.0.187.1** now |
| NPU driver | 30.0.230.10000 before, **30.0.226.0** now (installed by Windows Update; a lower version number with a newer date) |
| Software, both | GenieX v0.13.0 (llama.cpp `56354d9`), Foundry Local 0.14.0, ONNX Runtime 1.32.0, genai 0.20.0, QNN 2.9.0, stock llama.cpp b10566 |
| Stacks | `61fd2ad6791b` (2026-12-15) and `98b51baef475` (2026-12-22) |
| Power | AC, scheme Balanced, nothing else running at the start of each step |

Two drivers changed between the stacks, so a change on the NPU cannot be assigned to one of them.

### GPU, across the three drivers

Prefill is tok/s on a 512-token prompt; decode is tok/s. The 32.0.172.2 and 32.0.181.0 columns repeat the sections above.

| Model, build, test | 172.2 | 181.0 | 187.1 |
| --- | --- | --- | --- |
| Qwen3-0.6B, stock, `-p 256 -n 32`: decode | 98.12 | 12.84 | 95.21 |
| Qwen3-4B, GenieX llama.cpp: decode | 29.54 | 9.04 | 27.93 (28.66 on a repeat) |
| Qwen3-4B, GenieX llama.cpp: prefill | 335.07 | 305.71 | 363.78 (367.88) |
| Qwen3-4B, short prompt, 160 tokens: decode | 31.2 | 8.9 | 30.30 |
| Qwen3-Coder-30B, stock, `-p 512 -n 128`: decode | 26.80 | 5.86 | 26.63 |
| Qwen3-Coder-30B, stock: prefill | 248.36 | 68.19 | 232.41 |
| Qwen3-Coder-30B, GenieX llama.cpp: decode | 31.57 * | 4.88 | 32.24 |
| Qwen3-Coder-30B, GenieX llama.cpp: prefill | 288.48 * | 67.53 | 283.90 |
| Qwen3-Coder-30B, GenieX short prompt, 160 tokens: decode | not measured | 4.70 | 33.80 |

\* GenieX v0.9.0 (2026-10-17); the other columns are v0.9.3 and v0.13.0 for the GenieX rows. The stock llama.cpp rows
are the like-for-like comparison: the same build on all three drivers. The 30B's stock prefill is 6 % below 32.0.172.2.

### The 30B on the three compute units, 32.0.187.1

One tool, one session. `geniex-bench`: 512-token prompt, 128 generated, 3 repeats, `-c 4096`. `geniex infer`: the
160-token short prompt, 3 runs per unit, interleaved, one warm-up excluded.

| | GPU | CPU | NPU |
| --- | --- | --- | --- |
| `geniex-bench` prefill (tok/s) | 283.90 | 115.66 | 917.48 |
| `geniex-bench` decode (tok/s) | 32.24 | 30.95 | 34.03 |
| `geniex-bench` first token (ms) | 1,804 | 4,427 | 558 |
| `geniex infer` decode (tok/s) | 33.8 | 35.8 | 37.3 |
| `geniex infer` first token (s) | 0.27 | 0.27 | 0.20 |
| `geniex infer` process startup (s) | 7.6 | 9.7 | 32.1 |
| Busy adapter during `geniex infer` | GPU 98 % | CPU 44 % | NPU 100 % |

### CPU and NPU in the suite run

The suite showed lower CPU decode than on 2026-12-15, which a GPU driver should not cause. The large drop did not repeat.

| tok/s | 2026-12-15 | Suite, 12-22 | Repeat, 12-22 |
| --- | --- | --- | --- |
| Phi-4-mini, llama.cpp CPU decode | 29.29 | 10.82 | 27.80 |
| Qwen3-4B, llama.cpp CPU decode | 28.78 | 19.74 | 25.95 |
| Qwen3-4B, CPU short prompt decode | 32.00 | 26.40 | not repeated |
| Qwen3-4B, QAIRT NPU prefill | 2,239 | 2,570 | 2,518 |
| Qwen3-4B, llama.cpp NPU prefill | | 4,321 | 4,322 |

Output quality (Qwen3-4B) passed as on 2026-12-15: short prompts 18/22 on the CPU and 19/22 on the NPU, tool calls 5/5
and long context 8/8 on both.

The canary (Qwen3-0.6B, stock) was ok before the suite (GPU prefill 1,576, decode 92.0) and warned after it (GPU
prefill 1,172, 76 % of its reference; decode 95.4). The 4B's GPU prefill was the same in the suite and on the repeat.

### Commands

```powershell
.\Scripts\Invoke-BenchCanary.ps1
.\Scripts\Invoke-BenchSuite.ps1 -Suite stack-compare
.\Scripts\Invoke-BenchPrefill.ps1 -Matrix -PromptTokens 512 -Repeat 3
.\Scripts\Invoke-BenchPrefill.ps1 -Model unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 -Plugin llama_cpp -Device gpu,cpu,npu -PromptTokens 512 -Repeat 3 -CtxSize 4096
.\Scripts\Invoke-BenchDecode.ps1 -Model unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 -Compute gpu,cpu,npu -Repeat 3
```

Raw data: `.atlas-local/benchmarks/runs/20261222-075835-stack-compare`, the history records of stack `98b51baef475`, and
`.atlas-local/benchmarks/20261222-082453-*.csv`.

Not measured on 32.0.187.1: a rollback to 32.0.181.0 to confirm in both directions, WebGPU, the GenieX 0.6B and 1.7B,
long prompts on the GPU, and the xmem setting.

## GenieX 0.14.0 on Adreno 32.0.187.1 (2026-12-22)

The same day, after `Scripts/Update-Workspace.ps1 -Apply`. Both drivers, the Windows build, stock llama.cpp b10566,
ONNX Runtime 1.32.0, genai 0.20.0 and QNN 2.9.0 are as in the section above. The laptop was restarted at 09:30, between
the two sets of runs.

| | Stack `98b51baef475` | Stack `675f41f857e6` |
| --- | --- | --- |
| GenieX | v0.13.0 (llama.cpp `56354d9`, QAIRT 2.51) | v0.14.0 (llama.cpp `223a76a`, QAIRT 2.51) |
| Python packages | | 9 updated, among them `onnx` 1.23.2 to 1.24.0 |

Conditions: AC power, scheme Balanced, code `ceb2afd`, nothing else running at the start of each step except a Windows
background download using about 0.9 cores when the output-quality step started. The canary was `ok` before the suite
and `warn` after it (GPU prefill 65 % of its reference, then 75 % at the end of the extra runs). GPU decode stayed at
98 to 101 %. The GPU prefill readings are from stock llama.cpp, which did not change, so read small GPU prefill
differences here as noise.

### Stock llama.cpp, the chart's fourth series

The same binary as in the other three columns. Mean of six rounds (two sessions of three).

| Model, test | Mean | Range |
| --- | --- | --- |
| Qwen3-0.6B, `-p 256 -n 32`: GPU decode | 95.38 | 94.6 to 96.4 |
| Qwen3-Coder-30B, `-p 512 -n 128`: GPU decode | 26.76 | 26.4 to 27.2 |
| Qwen3-Coder-30B, `-p 512 -n 128`: GPU prefill | 233.7 | 200 to 259 |

The 30B's GPU prefill gave 202, 225 and 200 in the suite and 259, 257 and 258 on the repeat.

### GenieX 0.13.0 to 0.14.0

`geniex-bench`, 512-token prompt, 128 generated, 3 repeats. Each figure is the mean of the medians of the sessions on
that stack (1 to 3 sessions; tok/s).

| Model, plugin, unit | Prefill 0.13.0 | Prefill 0.14.0 | Decode 0.13.0 | Decode 0.14.0 |
| --- | --- | --- | --- | --- |
| Qwen3-4B, llama.cpp, NPU | 4,325 | 4,437 | 34.1 | 43.9 |
| Phi-4-mini, llama.cpp, NPU | 3,798 | 3,886 | 36.8 | 46.5 |
| Qwen3-Coder-30B, llama.cpp, NPU | 917 | 811 (800, 821) | 34.0 | 40.6 |
| Qwen3-4B, QAIRT, NPU | 2,544 | 2,728 | 37.4 | 33.7 |
| Qwen3-4B, llama.cpp, GPU | 366 | 372 | 28.3 | 28.1 |
| Qwen3-Coder-30B, llama.cpp, GPU | 284 | 379 (374, 384) | 32.2 | 32.2 |
| Qwen3-Coder-30B, llama.cpp, CPU | 116 | 142 | 30.9 | 34.4 |

The 30B's 0.13.0 figures are from one session each.

`geniex infer`, 160-token short prompt, 3 runs per unit (decode tok/s, one session per stack):

| Model | CPU | GPU | NPU |
| --- | --- | --- | --- |
| Qwen3-4B, 0.13.0 then 0.14.0 | 26.4, 33.7 | 30.3, 30.9 | 36.4, 47.0 |
| Qwen3-Coder-30B, 0.13.0 then 0.14.0 | 35.8, 31.3 | 33.8, 33.6 | 37.3, 43.7 |

NPU decode through llama.cpp is 19 to 29 % higher on 0.14.0. The restart is unlikely to be the reason: the 1.7B smoke
test on the NPU read 79.7 tok/s after the restart on 0.13.0 and 97.1 after the update (one short run each). CPU figures
on this machine vary too much between sessions to attribute. QAIRT decode has read 28 to 37 on earlier stacks.

### Unchanged paths

ONNX Runtime GenAI, Phi-4-mini-reasoning, NPU, 3 rounds: Python 18.9 tok/s decode (438 prefill), C# 19.3 (443). All six
runs completed. Output quality (Qwen3-4B) passed as before: short prompts 18/22 on the CPU and 19/22 on the NPU, tool
calls 5/5 and long context 8/8 on both; 20/22 short and 8/8 long answers identical between the two.

### Commands

```powershell
.\Scripts\Invoke-BenchSuite.ps1 -Suite stack-compare
.\Scripts\Invoke-BenchControl.ps1 -Model unsloth/Qwen3-0.6B-GGUF -PromptTokens 256 -GenTokens 32 -Rounds 3
.\Scripts\Invoke-BenchControl.ps1 -Rounds 3
.\Scripts\Invoke-BenchPrefill.ps1 -Matrix -PromptTokens 512 -Repeat 3
.\Scripts\Invoke-BenchPrefill.ps1 -Model unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 -Plugin llama_cpp -Device gpu,cpu,npu -PromptTokens 512 -Repeat 3 -CtxSize 4096
.\Scripts\Invoke-BenchDecode.ps1 -Model unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF:Q4_0 -Compute gpu,cpu,npu -Repeat 3
.\Scripts\Invoke-BenchCanary.ps1
```

Raw data: `.atlas-local/benchmarks/runs/20261222-095607-stack-compare`, the history records of stack `675f41f857e6`, and
`.atlas-local/benchmarks/20261222-101958-*.csv`.

Not measured on GenieX 0.14.0: the 0.6B and 1.7B through `geniex-bench`, long prompts, `geniex serve`, Foundry Local,
and the stock llama.cpp NPU experiment, which was built against 0.13.0.

## Not measured

- Output quality beyond the fixed set in the section above: no log-probabilities or perplexity, no context longer
  than about 2,300 tokens, and no model other than Qwen3-4B and Qwen3-1.7B (so not Phi-4-mini or the 30B), and only
  against the CPU and the FP16 setting, not against GenieX v0.9.3.
- The `geniex-bench` v0.9.3 harness on the 2026-12-15 runtime, or v0.13.0 on the 2026-10-29 runtime: the harness and
  the runtime changed together.
- Foundry Local and the WebGPU path on the 2026-12-15 stack.
- The 4B and 30B models through WebGPU.
- The GenieX long-context runs (`longctx`, `genie-30b`) on 32.0.181.0; the GenieX 30B was measured at a 512-token
  prompt only.
- The GenieX 0.6B, 1.7B and 30B on 32.0.172.2 with the v0.9.3 harness; see the GenieX section for the baselines that
  exist.
- A `llama-bench` table on 32.0.172.2 (the figures above for that driver come from the wrapper's JSON runs).
- Any profile, driver log, or OpenCL kernel timing.
- Driver versions other than 32.0.172.2, 32.0.181.0 and 32.0.187.1.
- Machines other than the one above.

## Where the raw data is

Suite output: `.atlas-local/benchmarks/runs/20261029-145037-stack-compare` and `...-151203-stack-compare` (git-ignored,
on the measuring machine): `summary.md`, `records.jsonl`, `canary.json`, a log per step. History records:
`.atlas-local/benchmarks/history.jsonl`, stacks `50595dce79eb` and `b1e7645e6ede`. `llama-bench ... -o json` prints the
per-sample times and the device strings. The xmem runs wrote ten JSON files to a session scratch folder outside the
repository; the figures in that table are copied from them.
