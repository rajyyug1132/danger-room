#!/usr/bin/env python3
"""eval_ab0.py: equal-budget A/B/0 eval with an anti-hobbling gate.

Runs three arms on the same task set under the same per-call output budget:
  A = baseline skill (system prompt file)
  B = candidate patch (system prompt file)
  0 = bare model (no system prompt)

Decision rule (holdout split if the task file has one):
  1. acc(0) >= acc(A)                 -> HOBBLING DETECTED: prune A, do not add rules
  2. B beats A and 0, within budget   -> PROMOTE (pending human approval)
  3. anything else                    -> REJECT

Stdlib only. Backends: anthropic, openai (any OpenAI-compatible endpoint,
including Ollama at http://localhost:11434/v1), mock (offline smoke test;
its numbers are random and mean nothing).
"""
import argparse, json, os, random, re, statistics, sys, time, urllib.request
from datetime import datetime, timezone

# ---------- backends: each returns (text, input_tokens, output_tokens) ----------

def _post(url, headers, body, timeout=120):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def call_anthropic(args, system, prompt, task):
    body = {"model": args.model, "max_tokens": args.max_tokens, "temperature": args.temperature,
            "messages": [{"role": "user", "content": prompt}]}
    if system:
        body["system"] = system
    base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    r = _post(f"{base}/v1/messages", {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, body)
    text = "".join(b.get("text", "") for b in r["content"])
    return text, r["usage"]["input_tokens"], r["usage"]["output_tokens"]

def call_openai(args, system, prompt, task):
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    body = {"model": args.model, "max_tokens": args.max_tokens, "temperature": args.temperature, "messages": msgs}
    key = os.environ.get("OPENAI_API_KEY", "ollama")
    r = _post(f"{args.base_url.rstrip('/')}/chat/completions", {"authorization": f"Bearer {key}"}, body)
    u = r.get("usage") or {}
    return r["choices"][0]["message"]["content"] or "", u.get("prompt_tokens", 0), u.get("completion_tokens", 0)

def call_mock(args, system, prompt, task):
    ok = random.random() < 0.7
    ans = task["expected"] if ok else "0"
    return f"mock answer: {ans}", len((system + prompt).split()), 4

BACKENDS = {"anthropic": call_anthropic, "openai": call_openai, "mock": call_mock}

# ---------- graders ----------

NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")

def grade(task, text):
    kind, exp = task.get("grader", "contains"), str(task["expected"])
    if kind == "number":
        nums = NUM.findall(text)
        if not nums:
            return False
        try:
            return abs(float(nums[-1].replace(",", "")) - float(exp)) < 1e-6
        except ValueError:
            return False
    if kind == "exact":
        return text.strip().lower() == exp.strip().lower()
    if kind == "regex":
        return re.search(exp, text) is not None
    return exp.lower() in text.lower()

# ---------- runner ----------

def run(args):
    random.seed(args.seed)
    tasks = [json.loads(l) for l in open(args.tasks, encoding="utf-8") if l.strip()]
    pool = [t for t in tasks if t.get("split") == args.split] if args.split != "all" else tasks
    if not pool:
        sys.exit(f"no tasks with split={args.split!r} in {args.tasks}")
    arms = {"A": open(args.skill_a, encoding="utf-8").read(),
            "B": open(args.skill_b, encoding="utf-8").read(),
            "0": ""}
    call = BACKENDS[args.backend]
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stats = {a: {"acc": [], "tok": []} for a in arms}
    errors = []
    trace = open(args.out, "w", encoding="utf-8") if args.out else None

    for trial in range(args.trials):
        for arm, system in arms.items():
            hits = 0
            for t in pool:
                try:
                    text, tin, tout = call(args, system, t["input"], t)
                    err = None
                except Exception as e:  # count failures as misses, never silently skip
                    text, tin, tout, err = "", 0, 0, repr(e)
                    errors.append(err)
                ok = err is None and grade(t, text)
                hits += ok
                stats[arm]["tok"].append(tin + tout)
                if trace:
                    trace.write(json.dumps({"run_id": run_id, "trial": trial, "arm": arm, "task_id": t["id"],
                                            "split": t.get("split"), "correct": ok, "input_tokens": tin,
                                            "output_tokens": tout, "error": err, "response": text}) + "\n")
                if args.sleep:
                    time.sleep(args.sleep)
            stats[arm]["acc"].append(hits / len(pool))

    acc = {a: statistics.mean(s["acc"]) for a, s in stats.items()}
    tok = {a: statistics.mean(s["tok"]) for a, s in stats.items()}
    spread = {a: (min(s["acc"]), max(s["acc"])) for a, s in stats.items()}

    print(f"\nsplit={args.split}  tasks={len(pool)}  trials={args.trials}  max_tokens/call={args.max_tokens}  backend={args.backend}")
    print(f"{'arm':<6}{'accuracy':>10}{'min..max':>14}{'avg tokens':>12}")
    for a, name in (("A", "A"), ("B", "B"), ("0", "0 bare")):
        lo, hi = spread[a]
        print(f"{name:<6}{acc[a]:>10.1%}{f'{lo:.0%}..{hi:.0%}':>14}{tok[a]:>12.0f}")

    if errors:
        print(f"\nINVALID RUN: {len(errors)} call(s) failed, so no verdict. First error: {errors[0]}")
        sys.exit(2)
    over_budget = tok["B"] > tok["A"] * (1 + args.token_tolerance)
    if acc["0"] >= acc["A"]:
        verdict = "HOBBLING DETECTED: bare model matches or beats skill A. Prune/compress A; do not add rules."
    elif over_budget:
        verdict = f"REJECT: B spends {tok['B'] / max(tok['A'], 1):.2f}x A's tokens (tolerance {args.token_tolerance:.0%})."
    elif acc["B"] > acc["A"] and acc["B"] > acc["0"]:
        verdict = "PROMOTE: B beats A and 0 within budget. Snapshot A, then get human sign-off."
    else:
        verdict = "REJECT: B does not beat both A and 0."
    print("\n" + verdict)
    if args.split != "holdout":
        print("note: promotion decisions should use --split holdout")
    if args.backend == "mock":
        print("note: mock backend is a plumbing test; these numbers are random.")
    if trace:
        trace.close()
        print(f"traces -> {args.out}")

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tasks", default="examples/tasks.jsonl")
    p.add_argument("--skill-a", default="examples/skills/verbose.md", help="baseline skill (A)")
    p.add_argument("--skill-b", default="examples/skills/pruned.md", help="candidate patch (B)")
    p.add_argument("--split", default="holdout", choices=["dev", "selection", "holdout", "all"])
    p.add_argument("--backend", default="mock", choices=sorted(BACKENDS))
    p.add_argument("--model", default="claude-haiku-5-5")
    p.add_argument("--base-url", default="http://localhost:11434/v1", help="openai backend only")
    p.add_argument("--max-tokens", type=int, default=300, help="identical output budget per call for every arm")
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--trials", type=int, default=3)
    p.add_argument("--token-tolerance", type=float, default=0.10, help="max extra avg tokens B may use vs A")
    p.add_argument("--out", default="runs/traces.jsonl", help="per-call trace log ('' to disable)")
    p.add_argument("--sleep", type=float, default=0.0, help="seconds between calls (rate limits)")
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args()
    if args.trials < 3:
        print("warning: fewer than 3 trials; results are noisy", file=sys.stderr)
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    run(args)

if __name__ == "__main__":
    main()
