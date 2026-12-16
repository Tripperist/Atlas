# NPU output quality

Is the model still *right* after a runtime update, not only fast? This runs the same fixed prompts, greedy, through
`geniex infer` on the compute units you name and scores the answers. The CPU is the reference; the NPU is what is
under test.

It exists because a speed benchmark cannot see this. GenieX v0.13.0 made W8A8 matmul the default on the Hexagon NPU,
which about doubled prefill speed on Qwen3-4B (2,076 to 4,269 tok/s at a 512-token prompt, decode unchanged) and also
changed the arithmetic the activations go through. The first run of this check found no loss: see
[the data sheet](../../docs/data/adreno-driver-32.0.181.0.md#npu-output-quality-geniex-v0130-2026-12-15).

## What it checks

| Part | Prompts | Scored by |
| --- | --- | --- |
| `short` | 22: 6 arithmetic and logic, 5 facts, 4 output-format (exact word, a list, a JSON object, a JSON array), 2 reading Python, 5 tool-call proposals (including one where no tool should be called) | an exact or pattern check on each answer |
| `longctx` | 8 questions about one synthetic ~2,300-token travel document with a fact planted at each depth from 4 % to 94 % | the fact's pattern appears in the answer |

Each answer is generated at temperature 0, top-k 1, seed 1, thinking off (`--think=false`), at most 160 tokens (60
for the document questions). Everything is synthetic: no prompt, document or expected answer comes from a user, from
Scout or from a real itinerary.

Besides pass or fail it reports how many answers are **identical to the CPU's**, the prefix share of those that
differ, and which prompts a variant got right or wrong *against the CPU*. Small numeric differences between compute
units change a greedy answer's wording late in a long reply without making it wrong, so identical text is a
sensitive signal and pass or fail is the one to act on.

## Variants

| Variant | Runs | For |
| --- | --- | --- |
| `cpu` | `--compute cpu` | the reference |
| `npu` | `--compute npu` | GenieX's defaults (W8A8 Hexagon matmul from v0.13.0) |
| `npu-fp16` | `--compute npu --hex-mm-select 2 --hex-fa-select 2` | the setting that was the default before v0.13.0, to tell a change in precision from a change in the runtime. Needs a GenieX that has those flags |

## Run it

The usual way is the benchmark script, which also writes the history records and prints the table (about 5 minutes):

```powershell
.\Scripts\Invoke-BenchQuality.ps1
.\Scripts\Invoke-BenchQuality.ps1 -Model qwen3-4b, qwen3-1.7b -Variant cpu, npu, npu-fp16 -Determinism
.\Scripts\Invoke-BenchQuality.ps1 -NoLongContext            # the short prompts only
```

It is a step of the `stack-compare` suite. Leave it out with `Invoke-BenchSuite.ps1 -Suite stack-compare -NoQuality`
(or `-Skip npu-quality`). See [RUNNING-BENCHMARKS.md](../../docs/RUNNING-BENCHMARKS.md#invoke-benchquality).

The module can also be used directly, with nothing else from the repository:

```bash
python quality.py run --out results.jsonl --models qwen3-4b --variants cpu,npu
python quality.py summarize results.jsonl --json summary.json
```

The models must be in the GenieX cache (`geniex pull unsloth/Qwen3-4B-GGUF:Q4_0 --model-hub hf`). Standard library
only.

## Reading the result

`Compare-BenchStacks.ps1` prints a table of checks passed on each stack. The raw answers of every run are kept in
`.atlas-local/benchmarks/quality/<time>/results.jsonl` (git-ignored): read them before believing a changed count.
A record is written invalid, with the reason, if any generation crashed, printed no stats line or was empty; a run in
which no generation could be parsed fails (GenieX's output format may have changed: see `parse_output`).

What it does not tell you: it is 30 prompts and one document, so a small loss in answer quality that never flips a
check is invisible; it measures no log-probabilities or perplexity; and it covers Qwen3-4B and 1.7B, not the 30B or
Phi-4-mini. A clean result is evidence against a large regression, not a proof of none.

## Changing the prompts

Anything that changes a prompt, an expected answer, the document or a scorer must bump `PROMPT_SET` in `quality.py`:
pass counts are comparable between two runs only when it is equal, and `Compare-BenchStacks.ps1` says "prompt set
differs" instead of calling a change when it is not.

## Tests

No model needed:

```bash
python -m unittest discover -s evals/npu-quality/tests -v
```

```powershell
.\Scripts\Test-BenchQuality.ps1       # the history records and the stack comparison
```
