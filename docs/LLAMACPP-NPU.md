# Stock llama.cpp on the Hexagon NPU, without test signing

Upstream llama.cpp's Hexagon backend needs its NPU libraries to be signed. Building and signing them yourself means
turning on Windows test signing. This page runs the official llama.cpp release with the **Microsoft-signed NPU
libraries that GenieX already installs**, so no Windows security setting changes, and compares the result with GenieX
at the same llama.cpp version.

Done once, on 2026-12-22, on a Surface Laptop (Snapdragon X2 Elite, Hexagon v81) with GenieX v0.13.0, Adreno driver
32.0.187.1 and NPU driver 30.0.226.0. It is an experiment, not a supported configuration of either project.

## What is and is not stock

| Piece | From |
| --- | --- |
| `llama-bench.exe`, `ggml-base.dll`, the CPU and OpenCL backends | the official llama.cpp release `b13041` |
| `ggml-hexagon.dll` (the CPU-side half of the NPU backend) | GenieX, which builds it with its own patches |
| `libggml-htp-v81.so` (runs on the NPU) and `libggml-htp.cat` (its Microsoft signature) | GenieX |
| `hexagon-shim.dll` | linked by you, a forwarding DLL with no code of its own |

So the GPU and CPU runs are pure upstream, and the NPU run is upstream with GenieX's Hexagon backend. GenieX's DLL
registers itself as `ggml_backend_hexagon_reg`, while the stock program looks for `ggml_backend_init`; the forwarding
DLL connects the two names.

**The versions must match.** The stock release has to be the commit GenieX was built from. `geniex --version` prints it
(`LlamaCPP Runtime Hash`), and this finds the release tag for it:

```powershell
git ls-remote --tags https://github.com/ggml-org/llama.cpp | Select-String '^56354d9'
```

For GenieX v0.13.0 that is commit `56354d9`, tag `b13041`. After a GenieX update, start again with its new commit.

## Set it up

From the repository root, in PowerShell 7. `.atlas-local` is ignored by Git. Do not commit or redistribute GenieX's files.

```powershell
$root = "$PWD\.atlas-local\tools\llama-b13041-hexagon"
New-Item -ItemType Directory -Force "$root\download", "$root\bin" | Out-Null
$zip = "$root\download\llama-b13041-bin-win-opencl-adreno-arm64.zip"
curl.exe -sL --fail -o $zip https://github.com/ggml-org/llama.cpp/releases/download/b13041/llama-b13041-bin-win-opencl-adreno-arm64.zip
(Get-FileHash $zip -Algorithm SHA256).Hash   # 17A9CA5F54EA0FBBE9C83B23B509336714A61D36A3C96ED5FAF20BB393EAF388
```

Check the hash before going on. Then unpack, copy GenieX's three files and check their signature:

```powershell
Expand-Archive $zip -DestinationPath "$root\bin"
$geniex = "$env:LOCALAPPDATA\GenieX CLI\llama_cpp"
Copy-Item "$geniex\ggml-hexagon.dll", "$geniex\libggml-htp-v81.so", "$geniex\libggml-htp.cat" "$root\bin"
Get-AuthenticodeSignature "$root\bin\libggml-htp.cat" | Format-List Status, SignerCertificate
```

The status must be `Valid` and the signer `Microsoft Windows Hardware Compatibility Publisher`. Use `v81` for
Snapdragon X2 Elite; other chips have other versions in the same folder.

Link the forwarding DLL. This needs only `link.exe` from the Visual Studio C++ tools (the x64 one works, no ARM64
libraries are needed):

```powershell
$link = Get-ChildItem "$env:ProgramFiles\Microsoft Visual Studio\*\*\VC\Tools\MSVC\*\bin\Hostx64\x64\link.exe" | Select-Object -Last 1
Push-Location "$root\bin"
& $link /nologo /DLL /NOENTRY /MACHINE:ARM64 /EXPORT:ggml_backend_init=ggml-hexagon.ggml_backend_hexagon_reg /OUT:hexagon-shim.dll
Pop-Location
```

The linker warns that no object files were given. That is expected.

## Run it

```powershell
$env:GGML_BACKEND_PATH = "$root\bin\hexagon-shim.dll"
$model = (Get-ChildItem "$env:USERPROFILE\.cache\geniex\models\unsloth\Qwen3-4B-GGUF\*Q4_0.gguf").FullName
& "$root\bin\llama-bench.exe" -m $model -dev HTP0 -ngl 99 -p 512 -n 128 -r 3          # NPU
& "$root\bin\llama-bench.exe" -m $model -dev GPUOpenCL -ngl 99 -p 512 -n 128 -r 3     # GPU
& "$root\bin\llama-bench.exe" -m $model -dev none -ngl 0 -p 512 -n 128 -r 3           # CPU
Remove-Item Env:GGML_BACKEND_PATH
```

The start-up log must say `ggml-hex: device 0: HTP0` and `loaded HTP backend`. Without those lines the NPU backend did
not load; `llama-bench.exe --list-devices` shows the same lines. With `-o json`, `b13041` leaves off the closing `]`.

To undo everything, delete `$root`.

## Results

tok/s, 512-token prompt, 128 generated tokens, 3 repeats, the same GGUF files (Q4_0), AC power, Balanced, one session
on 2026-12-22. Stock is `llama-bench` `b13041`; GenieX is `geniex-bench` v0.13.0 (the commands are in
[the data sheet](data/adreno-driver-32.0.181.0.md#adreno-3201871-2026-12-22)). Both are llama.cpp `56354d9`.

| Model | Unit | Stock prefill | GenieX prefill | Stock decode | GenieX decode |
| --- | --- | --- | --- | --- | --- |
| Qwen3-0.6B | GPU | 2,260 | 1,647 | 93.1 | 87.4 |
| | CPU | 1,663 | 755 | 162.6 | 105.1 |
| | NPU | 11,254 | 10,772 | 174.5 | 149.7 |
| Qwen3-4B | GPU | 389 | 366 | 30.9 | 28.3 |
| | CPU | 289 | 268 | 38.7 | 30.5 |
| | NPU | 4,326 | 4,332 | 37.0 | 34.4 |
| Qwen3-Coder-30B | GPU | 283 | 284 | 30.7 | 32.2 |
| | CPU | 135 | 116 | 40.7 | 31.0 |
| | NPU | 802 | 917 | 37.2 | 34.0 |

- **Stock is level with GenieX or ahead in most cells.** GenieX leads on the 30B only: 14 % on NPU prefill and 5 % on GPU
  decode.
- **An earlier GenieX lead on the GPU was a version difference.** Against the older stock `b10566` that the control uses,
  GenieX was about 20 % ahead on the 30B (232 and 26.6 tok/s stock on the same day). At the same commit it is not.

Read with care:

- `llama-bench` and `geniex-bench` do not time the same way (random tokens without sampling against a real prompt and
  generation), so differences under about 10 % are ties.
- The cause of the CPU gap was not investigated. Thread counts and GenieX v0.13.0 memory-mapping models by default are
  possibilities, not findings. The 0.6B's GenieX CPU prefill is far below its October figure and was not repeated.
- One session, not recorded in the benchmark history, and the conditions check the Atlas scripts make was not run for
  the stock runs.
- Not tried: `llama-server` on the NPU this way, long prompts, or a `ggml-hexagon.dll` built from upstream source.
