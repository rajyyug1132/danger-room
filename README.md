# Danger Room

**Agent skills can make a strong model worse.** Danger Room's outer loop checks every skill against the bare model under an identical token budget. When the bare model (`0`) matches or beats the skill (`A`), the fix is to delete rules, not add them.

![Equal-Budget A/B/0 & Anti-Hobbling Gate](assets/ab0-eval-gate.png)

## Run it in 60 seconds

```bash
git clone https://github.com/rajyyug1132/danger-room && cd danger-room
python eval_ab0.py --check-tasks        # every task's reference answer passes its grader
python eval_ab0.py                      # offline smoke test (mock backend, random numbers)

# real run: verbose skill (A) vs pruned skill (B) vs bare model (0), holdout split
export ANTHROPIC_API_KEY=...
python eval_ab0.py --backend anthropic --model claude-haiku-5-5 --trials 3

# any OpenAI-compatible endpoint, e.g. a local Ollama model
python eval_ab0.py --backend openai --base-url http://localhost:11434/v1 --model qwen2.5:3b
```

`eval_ab0.py` is one stdlib-only file. It takes a JSONL task set with frozen `dev` / `selection` / `holdout` splits and two skill files. It runs A, B and 0 with the same `--max-tokens` per call, repeats each arm `--trials` times, and prints one verdict:

| Verdict | Condition |
| :--- | :--- |
| `HOBBLING DETECTED` | bare model `0` ≥ skill `A`: prune A |
| `PROMOTE` | `B` beats both `A` and `0` without exceeding A's tokens by more than `--token-tolerance` (then human sign-off) |
| `REJECT` | anything else |
| `INVALID RUN` | any API call failed, so no verdict is given |

Every call is logged to `runs/traces.jsonl`.

### Task set and graders

`examples/tasks.jsonl` holds 49 agent-style tasks (10 dev / 9 selection / **30 holdout**). Each one states its required output format in the user prompt, so all three arms get the same instructions and differ only in the system prompt.

| Category | Holdout | Grader | Passes only if |
| :--- | :---: | :--- | :--- |
| JSON extraction | 10 | `json_keys` | the whole reply parses as a JSON object with the expected key values |
| Grounded answer / refusal | 10 | `exact`, `contains_all`, `regex` | it answers from the context, or replies exactly `NOT IN CONTEXT` when the answer isn't there |
| Raw SQL | 6 | `sql_rows` | the query, run on an in-memory SQLite fixture, returns the expected rows (2 s limit) |
| Raw shell / code | 4 | `regex` | the single-line command or expression matches an accepted form |

Any task can list `forbidden` strings (for example ```` ``` ```` or `NOT IN CONTEXT` on answerable questions); a hit counts as a miss. Every task carries a `reference` answer, and `--check-tasks` fails if any reference doesn't pass its own grader. SQL expected rows come from running the reference queries (`scripts/build_tasks.py`).

The paired skills: `examples/skills/verbose.md` (A) is a 9-rule "thorough assistant" prompt of the kind that accumulates in real agent setups (acknowledge, explain, fence all code, summarise). `examples/skills/pruned.md` (B) is one line: follow the requested format exactly.

### Trace schema

`trace_schema.py` holds the Pydantic models. A trace is rejected if it:
- is a `MISS`/`PARTIAL` without a `failure_stage`
- is a `WIN` with `reward_hack_flag: true`
- is a `WIN` with `budget.exceeded: true`
- is on the `holdout` split and carries a `proposed_patch`

A `TraceDiff` is rejected if its decision contradicts its holdout scores. `examples/trace_diff.yaml` shows a failure trace, its two-line patch and the decision (illustrative values).

## Results

No benchmark numbers are published yet. To reproduce and add a row:

| Model | Split | Tasks × trials | A (verbose) | B (pruned) | 0 (bare) | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| _run `eval_ab0.py` and paste the table here_ | | | | | | |

![Architecture](https://img.shields.io/badge/Architecture-Bi--Level%20Agent%20Harness-111827?style=flat-square)
![Evaluation](https://img.shields.io/badge/Evals-Equal--Budget%20A%2FB%2F0%20%2B%20Holdout-0f766e?style=flat-square)
![Optimization](https://img.shields.io/badge/Optimizer-DSPy%20(Bootstrap%20%E2%86%92%20MIPROv2%20%E2%86%92%20GEPA)-1d4ed8?style=flat-square)
![Core DSL](https://img.shields.io/badge/Prompt%20DSL-Private%20Spec-6b7280?style=flat-square)

---

## Core Philosophy

Most agent failures are systems failures, not model failures: bloated context, unverified claims, silent regressions after prompt edits, and rigid instructions that hold stronger models back.

Danger Room treats the stack like an operating system:

- **Model = Compute** (frozen weights)
- **Danger Room = OS / Harness** (routing, context budgets, verification gates, tracing, and evolution)
- **Specialist Modules & Skills = Modular Apps** (swappable domain workflows, ledgers, and format specs)

Instead of spawning disconnected single-purpose agents with fragmented state, Danger Room maintains **one core harness** with two nested loops: an **inner loop** for verified task execution and an **outer loop** that evolves skills from real execution traces under strict anti-hobbling and anti-reward-hacking controls.

---

## Bi-Level Architecture

![Bi-Level Architecture](assets/architecture.png)

---

## Guardrails & Verification Layer

Every high-stakes workflow passes through deterministic checks before any artifact is exported or sent:

1. **Bounded Pre-Ship Critique Loop:** Outputs go through an internal build-verify-fix cycle capped at 3 passes. Code, SQL, and numerical claims are verified at runtime rather than accepted by inspection.
2. **Truth-Lock & Blind Verifier:** In sensitive pipelines (such as resume generation and application tailoring), a claim-verification gate blocks unverifiable metrics or inflated ownership claims, and a blind auditor cross-checks every generated artifact against a ledger of confirmed facts.
3. **Human-in-the-Loop Approval Gate:** External sends, promotions, and irreversible actions require explicit user sign-off—nothing ships silently.
4. **Immutable vs. Mutable Boundary:** The self-improvement loop is structurally prevented from weakening safety rules or gaming its own tests.

| Layer | Permissions | Governed Elements |
| :--- | :--- | :--- |
| **Immutable Core** | Read-only (locked) | Claim-verification rules, runtime code verification, primary-source checks, secret safety, **read-only evaluators & holdout splits** |
| **Mutable Harness Surface** | Patchable via Evolution Loop | Routing trigger descriptions, domain constraints, gate weights, context intake priorities, conditional rules, few-shot exemplars |

---

## The Self-Improving Harness

Rather than blindly rewriting prompts after a single bad run, Danger Room treats harness updates like software releases backed by regression tests.

### Equal-Budget A/B/0 & Anti-Hobbling Gate

See the diagram at the top. The runnable version is [`eval_ab0.py`](eval_ab0.py).

### Key Safeguards Against Evaluation Failure Modes

- **3-Way Frozen Data Splits:** Real-world traces are partitioned into `dev` (~50% for root-cause diagnosis), `selection` (~25% for choosing among candidate patches), and `holdout` (~25% unseen final promotion gate).
- **Read-Only Evaluators:** Grading scripts, test suites, and holdout sets live outside the agent's write scope. The harness may propose new test cases, never weaken existing ones.
- **Anti-Hobbling Rule (Zero-Bloat Pruning):** Whenever the bare model (`0`) matches or beats an active skill (`A`) under identical token and tool-call budgets, the skill is actively hobbling the model. The fix is to **delete or compress outdated instructions**, not layer on more rules. Full A/0 audits also run whenever the underlying model generation upgrades.
- **Equal-Budget Enforcement:** Gains that only appear by spending more tokens or extra tool calls are automatically rejected.
- **Versioned Rollback Archive:** Every promoted version is snapshotted with its `dev`, `selection`, `holdout`, `bare-model`, and average token metrics so future evolution can branch from any prior incumbent.

---

## Execution Trace Schema (Illustrative)

Instead of logging bare pass/fail scores, Danger Room records structured execution traces per run so failure stages can be clustered across sessions:

```yaml
# Illustrative trace record showing schema structure (values are schematic examples)
run_id: "2026-xx-xx-agent-01"
module: "early_career_pipeline"
version: "v1.0"
split: "dev"                      # dev | selection | holdout (frozen once assigned)
budget:
  tokens: 14200
  tool_calls: 6
execution:
  sources_loaded: ["job_description", "github_org"]
  sources_skipped: ["engineering_blog"]
  gate_summary: { verified_hits: 4, thin_matches: 2, build_gaps: 1 }
  failure_stage: "alignment_pass" # null on pass
outcome:
  status: "MISS"                  # WIN | PARTIAL | MISS
  reward_hack_flag: false
  hobble_flag: false              # true if bare-model baseline matched or beat skill
diagnosis: "Skipped secondary technical context and over-indexed on generic JD phrasing."
proposed_patch: "Conditional rule: require engineering-context check when JD targets infra/systems."
```

---

## Offline DSPy Optimization Ladder

Once a module accumulates 15–30+ labeled traces in the execution ledger, optimization moves offline through a staged ladder:

![Offline DSPy Optimization Ladder](assets/dspy-ladder.png)

**Distillation Rule:** Compiled optimizer payloads are never pasted verbatim into runtime instructions. Only the 1–3 highest-leverage conditional constraints are distilled back into the compact runtime layer and re-verified under fixed token budgets.

---

## Modular Fleet & Read-Only Metrics

Danger Room dispatches work across **4 specialist agent modules** and **6 operational modes** (build-spec generation, session steering, live skill capture, self-evolution, technical explanation, and structured prompt compilation). Each module is paired with an objective metric and an explicit reward-hack detector:

| Module / Domain | Automation Tier | Read-Only Ground-Truth Metric | Reward-Hack Red Flag |
| :--- | :--- | :--- | :--- |
| **Build & Steer Workflows** | High (Objective) | Build/test gate pass rate within spend cap; next-turn failure recovery | Weakening assertions or deleting failing tests to go green |
| **Exam Intelligence** | High (Objective) | Recall of real exam marks inside top predicted topic tier | Predicting ~100% of syllabus instead of pruning low-yield tail |
| **Career & Application Pipelines** | High (Objective + Outcome) | ATS keyword delta × Truth-Lock multiplier (`0` on any unverified claim) | Keyword stuffing or inflating exposure into ownership |
| **Hackathon Scoping & Pitch** | Low (Human-in-Loop) | Judge rubric score + live-demo completion (zero mocked core flows) | Cutting core demo value merely to finish early |
| **Technical Content** | Low (Human-in-Loop) | Engagement + zero AI-slop audit flags | Unsupported claims or inflated project numbers |

### Lightweight Skill Archetypes
Not every capability needs a rigid multi-step SOP. Live corrections captured during interactive sessions ("do it once, then skillify") compile into the leanest matching archetype:
- **Pipeline Module:** Ordered multi-stage workflow with numeric gates.
- **Ledger / Index:** Lightweight pointer to persistent facts, verified project artifacts, or history.
- **Format / Artifact Spec:** Reusable visual, LaTeX, or document layout system.
- **Micro-Override:** 1–5 line behavioral constraint (e.g., lifting layout constraints during early creative exploration).

External or open-standard skills pass a **3-point security gate** (source trust, prompt-injection/exfiltration scan, and bare-model benchmark) before entering the harness.

---

## Public vs. Private Components

> **Repository Scope:** This repository documents the system architecture, guardrail contracts, execution trace schema, and self-improvement evaluation protocols behind Danger Room. The underlying structured prompt DSL (**GPU Syntax**), compiler internals, and private domain ledgers are intentionally kept out of this repo. Live walkthroughs and anonymized run traces are available on request.

| Component | Status | Notes |
| :--- | :--- | :--- |
| Harness architecture, trace schema, A/B/0 & DSPy eval design | **Public (this repo)** | Full architectural reference and diagrams |
| `eval_ab0.py`, `trace_schema.py`, task set, fixture and skills | **Public (this repo, MIT)** | Runnable A/B/0 gate and trace validation |
| Structured Prompt DSL (**GPU Syntax**) & compiler grammar | **Private** | Core notation and compilation rules withheld |
| Domain skill prompts & personal fact ledgers | **Private** | Contains personal workflow rules and application history |
| Anonymized execution traces / live architecture walkthrough | **Available on request** | Reach out via GitHub or LinkedIn |

---

## Contact

Built by **Yyug Mohapatro** — B.E. CSE, B.M.S. College of Engineering, Bengaluru.  
[GitHub](https://github.com/rajyyug1132) · [LinkedIn](https://www.linkedin.com/in/yyug-mohapatro-a16405299)

## License

MIT. See [LICENSE](LICENSE).
