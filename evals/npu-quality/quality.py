"""Output-quality check for the models Atlas runs on the NPU.

Speed is not the only thing a runtime update can change. This runs the same fixed prompts greedily through
`geniex infer` on the compute units you name, scores each answer against an objective check, and compares the
answers of one unit with another (the CPU is the reference). Two parts:

  short     22 short prompts: arithmetic, facts, output format, code reading and tool-call proposals
  longctx   8 questions about one ~2,300-token synthetic document, one fact planted at each depth

Run it:

    python quality.py run --out results.jsonl                      # Qwen3-4B, cpu and npu, both parts
    python quality.py run --out results.jsonl --variants cpu,npu,npu-fp16 --models qwen3-4b,qwen3-1.7b
    python quality.py run --out results.jsonl --no-longctx         # short prompts only
    python quality.py summarize results.jsonl [--json summary.json]

Variants:
    cpu        --compute cpu                                    the reference
    npu        --compute npu                                    GenieX's defaults (W8A8 Hexagon matmul from v0.13.0)
    npu-fp16   --compute npu --hex-mm-select 2 --hex-fa-select 2  the Hexagon FP16 setting that was the default
                                                                 before v0.13.0 (needs a GenieX that has those flags)

Every prompt and the document are synthetic; nothing here comes from a user or from Scout. Standard library only.
"""
import argparse
import json
import random
import re
import subprocess
import sys
import time
from collections import defaultdict

MODELS = {
    "qwen3-4b": "unsloth/Qwen3-4B-GGUF:Q4_0",
    "qwen3-1.7b": "unsloth/Qwen3-1.7B-GGUF:Q4_0",
}
VARIANTS = {
    "cpu": ["--compute", "cpu"],
    "npu": ["--compute", "npu"],
    "npu-fp16": ["--compute", "npu", "--hex-mm-select", "2", "--hex-fa-select", "2"],
}
REFERENCE = "cpu"
# Bump when a prompt, an expected answer, the document or a scorer changes: pass counts are comparable between two
# runs only if this is equal, and Compare-BenchStacks says "prompt set differs" when it is not.
PROMPT_SET = "1"

TOOLS = (
    "You can call tools. To call one, reply with only a JSON object of the form "
    '{"name": <tool name>, "arguments": {<arguments>}} and nothing else. If no tool is needed, answer in plain text.\n'
    "Tools:\n"
    "- get_weather(city: string, unit: \"c\" or \"f\")\n"
    "- search_trips(origin: string, destination: string, date: \"YYYY-MM-DD\")\n"
    "- convert_currency(amount: number, from: string, to: string)\n"
)

# id, category, system prompt (or None), user prompt
PROMPTS = [
    ("math1", "reasoning", None, "What is 17 times 23? Answer with just the number."),
    ("math2", "reasoning", None, "What is 1234 + 8765? Answer with just the number."),
    ("math3", "reasoning", None, "A train travels 60 km in 45 minutes. At the same speed, how many km does it travel in 2 hours? Answer with just the number."),
    ("math4", "reasoning", None, "What is 144 divided by 12, plus 7? Answer with just the number."),
    ("logic1", "reasoning", None, "If all bloops are razzies and all razzies are lazzies, are all bloops lazzies? Answer yes or no."),
    ("cmp1", "reasoning", None, "Which is larger, 9.11 or 9.9? Answer with just the number."),
    ("fact1", "facts", None, "What is the capital of Australia? Answer with one word."),
    ("fact2", "facts", None, "What is the chemical symbol for gold? Answer with just the symbol."),
    ("fact3", "facts", None, "In what year did World War II end in Europe? Answer with just the year."),
    ("fact4", "facts", None, "What is the largest planet in the Solar System? Answer with one word."),
    ("fact5", "facts", None, "Who wrote the novel Pride and Prejudice? Answer with just the surname."),
    ("fmt1", "format", None, "Reply with exactly the word OK and nothing else."),
    ("fmt2", "format", None, "List three primary colors, lowercase, comma-separated, no other text."),
    ("json1", "format", None, "Return only a JSON object with the keys name (a string) and age (an integer) for a person named Ada who is 36 years old."),
    ("json2", "format", None, "Return only a JSON array containing the first five prime numbers."),
    ("code1", "code", None, "What does this Python code print? print(2**10). Answer with just the output."),
    ("code2", "code", None, "What does this Python code print? print('ab'*3). Answer with just the output."),
    ("tool1", "tool", TOOLS, "What is the weather in Lisbon in Celsius?"),
    ("tool2", "tool", TOOLS, "Find trips from Seattle to Tokyo on 2027-03-14."),
    ("tool3", "tool", TOOLS, "Convert 250 euros to US dollars."),
    ("tool4", "tool", TOOLS, "Weather in Oslo in Fahrenheit please."),
    ("tool5", "tool", TOOLS, "How many days are in a leap year?"),
]
CATEGORIES = ["reasoning", "facts", "format", "code", "tool"]

# ---------------------------------------------------------------------------------------------- long-context part

PLACES = ["the old town", "the harbour district", "the river promenade", "the central market", "the botanical garden",
          "the north station", "the university quarter", "the cathedral square", "the east bridge", "the lighthouse point"]
THINGS = ["a quiet cafe", "a bakery that opens early", "a small gallery", "a viewpoint with benches", "a ferry stop",
          "a second-hand bookshop", "a fountain", "a tram stop", "a bicycle rental", "a public library"]
WEATHER = ["mild and breezy", "warm with a light haze", "cool in the morning and sunny later", "changeable with short showers",
           "dry and bright"]
ADVICE = ["wear comfortable shoes", "carry a light jacket", "bring a refillable bottle", "arrive a little early",
          "keep small change for the tram", "book the popular places ahead", "leave the afternoon free"]

# fact planted in the document, the question, and a regex the answer must match
FACTS = [
    ("The Hotel Aurelia in Porto charges 142 euros per night for a double room.",
     "How much does a double room at the Hotel Aurelia in Porto cost per night?", r"\b142\b"),
    ("Flight TP 1337 departs at 07:45 from gate B12.", "Which gate does flight TP 1337 depart from?", r"\bb12\b"),
    ("The group dinner is booked at Casa Verde on 2027-05-18 for 12 people.", "On what date is the group dinner at Casa Verde?", r"2027-05-18"),
    ("Our driver is named Marguerite Okafor and her phone number ends in 4471.", "What is the driver's name?", r"okafor"),
    ("The maritime museum closes at 17:30 on Mondays.", "At what time does the maritime museum close on Mondays?", r"17:30"),
    ("Visa processing takes 9 business days.", "How many business days does visa processing take?", r"\b9\b"),
    ("The checked baggage allowance is 23 kg per person.", "What is the checked baggage allowance per person?", r"\b23\b"),
    ("The conference room access code is KESTREL-58.", "What is the conference room access code?", r"kestrel-58"),
]
DOC_PARAGRAPHS = 30
FACT_DEPTHS = (0.04, 0.17, 0.30, 0.43, 0.56, 0.69, 0.82, 0.94)


def build_document():
    """The same ~2,300-token document every time (fixed seed), with FACTS planted at FACT_DEPTHS."""
    rnd = random.Random(7)

    def paragraph():
        return (f"In {rnd.choice(PLACES)} you will find {rnd.choice(THINGS)} and {rnd.choice(THINGS)}, close to {rnd.choice(PLACES)}. "
                f"The weather is usually {rnd.choice(WEATHER)}, so {rnd.choice(ADVICE)} and {rnd.choice(ADVICE)}. "
                f"Locals recommend a slow walk between {rnd.choice(PLACES)} and {rnd.choice(PLACES)} before lunch.")

    pars = [paragraph() for _ in range(DOC_PARAGRAPHS)]
    for (fact, _, _), depth in zip(FACTS, FACT_DEPTHS):
        i = int(DOC_PARAGRAPHS * depth)
        pars[i] = pars[i] + " " + fact
    return "\n\n".join(pars)


def longctx_prompts():
    doc = build_document()
    return [(f"ctx{i + 1}", "longctx", None,
             f"Read this document.\n\n{doc}\n\nQuestion: {q} Answer in one short sentence using only the document.", rx)
            for i, (_, q, rx) in enumerate(FACTS)]


# ---------------------------------------------------------------------------------------------- running geniex

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
STATS = re.compile(r"—\s*([\d.]+)\s*tok/s\s*•\s*(\d+)\s*tok")
STATUS_WORDS = ("encoding...", "loading model...", "generating...")


def parse_output(raw):
    """(answer text, tok/s, tokens) from what `geniex infer` prints; tok/s is None when its stats line is missing."""
    s = ANSI.sub("", raw).replace("\r", "\n")
    m = STATS.search(s)
    body = s[:m.start()] if m else s
    for marker in STATUS_WORDS:  # the answer follows the last status word the spinner printed
        i = body.rfind(marker)
        if i >= 0:
            body = body[i + len(marker):]
    return body.strip(), (float(m.group(1)) if m else None), (int(m.group(2)) if m else None)


def run_one(model, extra, system, prompt, max_tokens=160, timeout=300):
    cmd = ["geniex", "infer", model, "-p", prompt, "--max-tokens", str(max_tokens), "--temperature", "0",
           "--top-k", "1", "--seed", "1", "--think=false", "--skip-update"] + extra
    if system:
        cmd += ["-s", system]
    t0 = time.time()
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    text, tok_s, tokens = parse_output((p.stdout + p.stderr).decode("utf-8", "replace"))
    return {"text": text, "tok_s": tok_s, "tokens": tokens, "rc": p.returncode, "seconds": round(time.time() - t0, 1)}


def plan_runs(models, variants, short=True, longctx=True, determinism=False):
    runs = []
    for mk in models:
        items = []
        if short:
            items += [(pid, cat, system, prompt, None, 160) for (pid, cat, system, prompt) in PROMPTS]
        if longctx:
            items += [(pid, cat, system, prompt, rx, 60) for (pid, cat, system, prompt, rx) in longctx_prompts()]
        for (pid, cat, system, prompt, rx, max_tokens) in items:
            for v in variants:
                runs.append((mk, v, 0, pid, cat, system, prompt, rx, max_tokens))
            if determinism:
                first = next(v for v in variants if v != REFERENCE) if any(v != REFERENCE for v in variants) else variants[0]
                runs.append((mk, first, 1, pid, cat, system, prompt, rx, max_tokens))
    return runs


def cmd_run(a):
    models = a.models.split(",")
    variants = a.variants.split(",")
    for m in models:
        if m not in MODELS:
            sys.exit(f"unknown model {m!r}; known: {', '.join(MODELS)}")
    for v in variants:
        if v not in VARIANTS:
            sys.exit(f"unknown variant {v!r}; known: {', '.join(VARIANTS)}")
    runs = plan_runs(models, variants, not a.no_short, not a.no_longctx, a.determinism)
    with open(a.out, "a", encoding="utf-8") as f:
        for n, (mk, v, rep, pid, cat, system, prompt, rx, max_tokens) in enumerate(runs, 1):
            r = run_one(MODELS[mk], VARIANTS[v], system, prompt, max_tokens)
            r.update({"model": mk, "variant": v, "rep": rep, "id": pid, "category": cat})
            if rx:
                r["expect"] = rx
            f.write(json.dumps(r) + "\n")
            f.flush()
            print(f"[{n}/{len(runs)}] {mk} {v} {pid}: {r['text'][:60]!r} ({r['tok_s']} tok/s)", flush=True)


# ---------------------------------------------------------------------------------------------- scoring


def first_number(t):
    m = re.findall(r"-?\d+(?:\.\d+)?", t.replace(",", ""))
    return m[0] if m else None


def parse_json(t):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t.strip())
    try:
        return json.loads(t)
    except ValueError:
        pass
    for m in re.finditer(r"[\[{]", t):
        for end in range(len(t), m.start(), -1):
            try:
                return json.loads(t[m.start():end])
            except ValueError:
                continue
    return None


def tool_call(t):
    j = parse_json(t)
    return j if isinstance(j, dict) and "name" in j else None


def check(pid, text, expect=None):
    """True when the answer to prompt `pid` is right. Long-context ids pass the regex their answer must match."""
    l = text.lower()
    if pid.startswith("ctx"):
        return bool(re.search(expect, l))
    simple = {"math1": "391", "math2": "9999", "math3": "160", "math4": "19", "cmp1": "9.9", "code1": "1024"}
    if pid in simple:
        return first_number(text) == simple[pid]
    contains = {"fact1": "canberra", "fact3": "1945", "fact4": "jupiter", "fact5": "austen", "code2": "ababab"}
    if pid in contains:
        return contains[pid] in l
    if pid == "logic1":
        return bool(re.match(r"\W*yes", l))
    if pid == "fact2":
        return bool(re.search(r"\bau\b", l))
    if pid == "fmt1":
        return re.sub(r"[^a-z]", "", l) == "ok"
    if pid == "fmt2":
        items = [i.strip(" .\n") for i in l.split(",")]
        return len(items) == 3 and all(i in {"red", "blue", "yellow", "green"} for i in items)
    if pid == "json1":
        j = parse_json(text)
        return isinstance(j, dict) and str(j.get("name", "")).lower() == "ada" and j.get("age") == 36
    if pid == "json2":
        return parse_json(text) == [2, 3, 5, 7, 11]
    c = tool_call(text)
    a = (c or {}).get("arguments", {})
    a = a if isinstance(a, dict) else {}

    def s(k):
        return str(a.get(k, "")).lower()
    if pid == "tool1":
        return bool(c) and c["name"] == "get_weather" and s("city") == "lisbon" and s("unit").startswith("c")
    if pid == "tool2":
        return bool(c) and c["name"] == "search_trips" and s("origin") == "seattle" and s("destination") == "tokyo" and a.get("date") == "2027-03-14"
    if pid == "tool3":
        try:
            amount = float(a.get("amount"))
        except (TypeError, ValueError):
            return False
        return bool(c) and c["name"] == "convert_currency" and amount == 250 and s("from").startswith("eur") and s("to").startswith(("usd", "us"))
    if pid == "tool4":
        return bool(c) and c["name"] == "get_weather" and s("city") == "oslo" and s("unit").startswith("f")
    if pid == "tool5":
        return c is None and "366" in l
    raise KeyError(pid)


def prefix_share(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n / max(len(a), len(b), 1)


def summarize(rows):
    """Plain data: per model and variant, checks passed, agreement with the reference, and flips against it."""
    by = defaultdict(dict)  # (model, id) -> {(variant, rep): row}
    for r in rows:
        by[(r["model"], r["id"])][(r["variant"], r["rep"])] = r

    def ok(r):
        return check(r["id"], r["text"], r.get("expect"))

    names = sorted({r["model"] for r in rows})
    out = {"promptSet": PROMPT_SET, "modelNames": {m: MODELS[m] for m in names if m in MODELS}, "runs": len(rows),
           "nonzeroExit": sum(1 for r in rows if r["rc"] != 0), "unparsed": sum(1 for r in rows if r["tok_s"] is None),
           "empty": sum(1 for r in rows if not r["text"]), "models": {}}
    for m in names:
        out["models"][m] = {}
        for v in sorted({r["variant"] for r in rows if r["model"] == m}):
            ids = [i for (mm, i), d in by.items() if mm == m and (v, 0) in d]
            part = {}
            for name, sel in (("short", lambda i: not i.startswith("ctx")), ("longctx", lambda i: i.startswith("ctx"))):
                sub = [i for i in ids if sel(i)]
                if not sub:
                    continue
                passed = sum(1 for i in sub if ok(by[(m, i)][(v, 0)]))
                cats = {}
                if name == "short":
                    for c in CATEGORIES:
                        ci = [i for i in sub if by[(m, i)][(v, 0)]["category"] == c]
                        cats[c] = [sum(1 for i in ci if ok(by[(m, i)][(v, 0)])), len(ci)]
                ref = [i for i in sub if (REFERENCE, 0) in by[(m, i)]]
                part[name] = {"passed": passed, "total": len(sub), "byCategory": cats}
                if v != REFERENCE and ref:
                    same = sum(1 for i in ref if by[(m, i)][(v, 0)]["text"] == by[(m, i)][(REFERENCE, 0)]["text"])
                    share = sum(prefix_share(by[(m, i)][(v, 0)]["text"], by[(m, i)][(REFERENCE, 0)]["text"]) for i in ref) / len(ref)
                    worse = [i for i in ref if ok(by[(m, i)][(REFERENCE, 0)]) and not ok(by[(m, i)][(v, 0)])]
                    better = [i for i in ref if ok(by[(m, i)][(v, 0)]) and not ok(by[(m, i)][(REFERENCE, 0)])]
                    part[name].update({"identicalToReference": same, "comparedToReference": len(ref),
                                       "prefixShare": round(share, 3), "worseThanReference": worse, "betterThanReference": better})
            speeds = [by[(m, i)][(v, 0)]["tok_s"] for i in ids if by[(m, i)][(v, 0)]["tok_s"]]
            rep = [(by[(m, i)][(v, 0)]["text"], by[(m, i)][(v, 1)]["text"]) for i in ids if (v, 1) in by[(m, i)]]
            entry = {"parts": part, "decodeTokS": round(sum(speeds) / len(speeds), 1) if speeds else None}
            if rep:
                entry["repeatIdentical"] = [sum(1 for a, b in rep if a == b), len(rep)]
            out["models"][m][v] = entry
    return out


def report(s):
    print(f"runs {s['runs']}, non-zero exit {s['nonzeroExit']}, stats line missing {s['unparsed']}, empty answers {s['empty']}")
    for m, variants in s["models"].items():
        print(f"\n== {m}")
        for part in ("short", "longctx"):
            if not any(part in e["parts"] for e in variants.values()):
                continue
            print(f"  {part}: checks passed" + (" (by category: " + ", ".join(CATEGORIES) + ")" if part == "short" else ""))
            for v, e in variants.items():
                p = e["parts"].get(part)
                if not p:
                    continue
                line = f"    {v:9} {p['passed']}/{p['total']}"
                if p["byCategory"]:
                    line += "   " + " ".join(f"{c}={a}/{b}" for c, (a, b) in p["byCategory"].items())
                if "identicalToReference" in p:
                    line += (f"   text identical to {REFERENCE}: {p['identicalToReference']}/{p['comparedToReference']}, prefix share {p['prefixShare']:.2f}"
                             f"; worse than {REFERENCE} on {p['worseThanReference'] or 'none'}, better on {p['betterThanReference'] or 'none'}")
                print(line)
        for v, e in variants.items():
            extra = f"  {v}: decode {e['decodeTokS']} tok/s"
            if "repeatIdentical" in e:
                extra += f"; repeat identical {e['repeatIdentical'][0]}/{e['repeatIdentical'][1]}"
            print(extra)


def cmd_summarize(a):
    rows = [json.loads(l) for l in open(a.results, encoding="utf-8") if l.strip()]
    s = summarize(rows)
    report(s)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(s, f, indent=1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the prompts through geniex infer")
    r.add_argument("--out", required=True, help="JSONL file to append to")
    r.add_argument("--models", default="qwen3-4b", help=f"comma list of {', '.join(MODELS)}")
    r.add_argument("--variants", default="cpu,npu", help=f"comma list of {', '.join(VARIANTS)}")
    r.add_argument("--no-short", action="store_true")
    r.add_argument("--no-longctx", action="store_true")
    r.add_argument("--determinism", action="store_true", help="also run the first non-reference variant twice and compare")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("summarize", help="score a results file")
    s.add_argument("results")
    s.add_argument("--json", help="also write the summary as JSON")
    s.set_defaults(fn=cmd_summarize)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
