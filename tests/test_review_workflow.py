"""Mocked unit and end-to-end tests for skills/code-review/scripts/review_workflow.py."""

import ast
import asyncio
import io
import json
import pathlib
from contextlib import redirect_stdout

SCRIPT_PATH = (
    pathlib.Path(__file__).resolve().parents[1]
    / "skills"
    / "code-review"
    / "scripts"
    / "review_workflow.py"
)
SOURCE = SCRIPT_PATH.read_text(encoding="utf-8")


class MockBudgetExceeded(Exception):
    pass


async def run_script(args_dict, agent_handler, budget_raise_on_phase=None):
    code = compile(SOURCE, str(SCRIPT_PATH), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
    phases = []
    logs = []
    calls = []

    def mock_phase(name):
        phases.append(name)

    def mock_log(*parts):
        logs.append(" ".join(str(p) for p in parts))

    async def mock_agent(prompt=None, schema=None, role=None, type_name="self", workspace="inherit", model=None):
        calls.append({"role": role, "model": model, "type_name": type_name, "prompt": prompt})
        if budget_raise_on_phase and phases and phases[-1] == budget_raise_on_phase:
            raise MockBudgetExceeded(f"budget exceeded in {phases[-1]}")
        return await agent_handler(
            prompt=prompt,
            schema=schema,
            role=role,
            model=model,
            phase=phases[-1] if phases else None,
        )

    async def mock_parallel(items, fn):
        coros = [fn(item) for item in items]
        return await asyncio.gather(*coros)

    async def mock_with_budget(fn_or_coro, max_tokens=None, max_agents=None, max_seconds=None, *, timeout=None):
        scope = {"max_seconds": max_seconds}
        if callable(fn_or_coro):
            try:
                res = fn_or_coro(scope)
            except TypeError:
                res = fn_or_coro()
            return await res
        return await fn_or_coro

    def mock_tokens_used(scope=None):
        return {"input_tokens": 1000, "output_tokens": 200, "cache_read_tokens": 500, "total_tokens": 1700}

    ns = {
        "args": args_dict,
        "agent": mock_agent,
        "parallel": mock_parallel,
        "phase": mock_phase,
        "log": mock_log,
        "with_budget": mock_with_budget,
        "tokens_used": mock_tokens_used,
        "BudgetExceeded": MockBudgetExceeded,
    }

    buf = io.StringIO()
    with redirect_stdout(buf):
        coro = eval(code, ns)
        if asyncio.iscoroutine(coro):
            await coro

    out_text = buf.getvalue().strip()
    return json.loads(out_text), {"phases": phases, "logs": logs, "calls": calls, "ns": ns}


SAMPLE_DIFF = """diff --git a/src/app.py b/src/app.py
index 1111111..2222222 100644
--- a/src/app.py
+++ b/src/app.py
@@ -10,4 +10,5 @@ def compute(x):
     if x is None:
         return 0
-    old_val = x - 1
+    new_val = x + 1
+    return new_val
diff --git "a/dir with space/file name.ts" "b/dir with space/file name.ts"
new file mode 100644
--- /dev/null
+++ "b/dir with space/file name.ts"
@@ -0,0 +1,3 @@
+export function greet(name: string) {
+  return "hi " + name;
+}
diff --git a/package-lock.json b/package-lock.json
index 111..222 100644
--- a/package-lock.json
+++ b/package-lock.json
@@ -1,2 +1,2 @@
-old
+new
diff --git a/vendor/lib.go b/vendor/lib.go
--- a/vendor/lib.go
+++ b/vendor/lib.go
@@ -1,1 +1,1 @@
-a
+b
diff --git a/assets/img.png b/assets/img.png
Binary files a/assets/img.png and b/assets/img.png differ
"""


async def test_all():
    async def medium_handler(prompt, schema, role, model, phase):
        if phase == "Find":
            if "Conventions" in role or "Altitude" in role:
                raise RuntimeError("simulated transient failure")
            if role == "REVIEW.md Audit":
                return [
                    {
                        "file": "src/app.py",
                        "line": 12,
                        "category": "review-md",
                        "summary": "Missing docstring required by REVIEW.md.",
                        "failure_scenario": "REVIEW.md requires docstrings on public functions.",
                    }
                ]
            return [
                {
                    "file": "src/app.py",
                    "line": 12,
                    "category": "correctness",
                    "summary": "Off-by-one increment breaks pagination offset.",
                    "failure_scenario": "x + 1 skips index 0.",
                },
                {
                    "file": "src/app.py",
                    "line": 13,
                    "category": "correctness",
                    "summary": "Unchecked division by zero causes ZeroDivisionError crash.",
                    "failure_scenario": "Returning unvalidated divisor crashes caller.",
                },
                {
                    "file": "src/app.py",
                    "line": 50,
                    "category": "security",
                    "summary": "SQL query built via string interpolation allows injection.",
                    "failure_scenario": "Untrusted input reaches execute().",
                },
            ]
        if phase == "Verify":
            assert "Precision-biased 3-state verification" in prompt
            assert "Intent note XYZ" in prompt
            assert "Old comment ABC" in prompt
            marker = "## Candidates\n"
            start = prompt.index(marker) + len(marker)
            end = prompt.index("\n\n## Rubric")
            batch = json.loads(prompt[start:end])
            verdicts = []
            for c in batch:
                if c["category"] == "review-md":
                    verdicts.append(
                        {
                            "id": c["id"],
                            "verdict": "CONFIRMED",
                            "severity": "nit",
                            "category": "conventions",
                            "file": c["file"],
                            "line": c["line"],
                            "summary": "Missing docstring. Fix: add docstring.",
                            "reason": "Confirmed.",
                        }
                    )
                elif c["category"] == "security":
                    verdicts.append(
                        {
                            "id": c["id"],
                            "verdict": "CONFIRMED",
                            "severity": "important",
                            "category": "correctness",
                            "file": c["file"],
                            "line": c["line"],
                            "summary": "SQL injection in helper. Fix: use bound params.",
                            "reason": "Confirmed.",
                        }
                    )
                else:
                    verdicts.append(
                        {
                            "id": c["id"],
                            "verdict": "CONFIRMED",
                            "severity": "important",
                            "category": c["category"],
                            "file": c["file"],
                            "line": c["line"],
                            "summary": c["summary"] + " Fix: fix it.",
                            "reason": "Confirmed.",
                        }
                    )
            return verdicts
        if phase == "Synthesize":
            marker = "## Verified Findings\n"
            batch = json.loads(prompt[prompt.index(marker) + len(marker) :])
            return [{"keep_id": b["id"], "merged_ids": [b["id"]], "summary": b["summary"]} for b in batch]
        return []

    out, meta = await run_script(
        {
            "level": "medium",
            "diff": SAMPLE_DIFF,
            "target": "PR #42",
            "review_md": "All public functions must have docstrings.",
            "folder_review_mds": {
                "src": "No print() calls in src/.",
                "other_dir": "Should NOT match because other_dir has no changed files.",
            },
            "governance_files": ["AGENTS.md"],
            "intent_context": "Intent note XYZ",
            "existing_comments": "Old comment ABC",
        },
        medium_handler,
    )
    assert "Verify" in meta["phases"]
    assert out["stats"]["files_reviewed"] == 2
    assert out["stats"]["files_skipped_noise"] == 3
    assert "dir with space/file name.ts" in meta["ns"]["DIFF_SECTIONS"]
    assert "src" in meta["ns"]["FOLDER_REVIEW_MDS"]
    assert "other_dir" not in meta["ns"]["FOLDER_REVIEW_MDS"]
    assert any("simulated transient failure" in w for w in out["warnings"])
    assert len(out["findings"]) == 4
    cats = {f["category"] for f in out["findings"]}
    assert "security" in cats and "review-md" in cats
    by_line = {(f["file"], f["line"]): f for f in out["findings"] if f["category"] != "review-md"}
    assert by_line[("src/app.py", 12)]["in_diff"] is True and by_line[("src/app.py", 12)]["diff_side"] == "RIGHT"
    assert by_line[("src/app.py", 13)]["in_diff"] is True and by_line[("src/app.py", 13)]["diff_side"] == "RIGHT"
    assert by_line[("src/app.py", 50)]["in_diff"] is False and by_line[("src/app.py", 50)]["diff_side"] is None
    print("PASS 1: medium verify, noise stripping, quoted paths, folder REVIEW.md, protected categories, distinct nearby bugs, fault isolation, hunk annotation")

    del_diff = """diff --git a/src/del.py b/src/del.py
--- a/src/del.py
+++ b/src/del.py
@@ -20,3 +20,1 @@
-def gone():
-    return 1
 def keep():
"""
    ns = meta["ns"]
    hunks = ns["parse_diff_hunk_lines"](del_diff)
    ann_left = ns["annotate_diff_location"]({"file": "src/del.py", "line": 21}, {"src/del.py": hunks})
    assert ann_left["in_diff"] is True and ann_left["diff_side"] == "LEFT"
    print("PASS 2: deleted-line LEFT side anchoring")

    sweep_saw_refuted = False
    verify_sweep_ran = False

    async def xhigh_handler(prompt, schema, role, model, phase):
        nonlocal sweep_saw_refuted, verify_sweep_ran
        if phase == "Find":
            if role == "Correctness (A+B+C)":
                return [
                    {
                        "file": "src/app.py",
                        "line": 12,
                        "category": "correctness",
                        "summary": "False positive candidate alpha.",
                        "failure_scenario": "Claims None deref.",
                    }
                ]
            return []
        if phase == "Verify":
            assert "Recall-biased verification" in prompt
            return [
                {
                    "id": 0,
                    "verdict": "REFUTED",
                    "severity": "important",
                    "category": "correctness",
                    "file": "src/app.py",
                    "line": 12,
                    "summary": "False positive candidate alpha.",
                    "reason": "Already guarded on line 10.",
                }
            ]
        if phase == "Sweep":
            if "Already Refuted (Do Not Re-Suggest)" in prompt and "False positive candidate alpha." in prompt:
                sweep_saw_refuted = True
            return [
                {
                    "file": "src/app.py",
                    "line": 12,
                    "category": "correctness",
                    "summary": "False positive candidate alpha.",
                    "failure_scenario": "Claims None deref.",
                },
                {
                    "file": "dir with space/file name.ts",
                    "line": 2,
                    "category": "correctness",
                    "summary": "Null name concatenates literal 'null' string.",
                    "failure_scenario": "Passing null produces 'hi null'.",
                },
            ]
        if phase == "Verify Sweep":
            verify_sweep_ran = True
            marker = "## Candidates\n"
            start = prompt.index(marker) + len(marker)
            end = prompt.index("\n\n## Rubric")
            batch = json.loads(prompt[start:end])
            assert len(batch) == 1 and batch[0]["file"] == "dir with space/file name.ts"
            return [
                {
                    "id": 0,
                    "verdict": "CONFIRMED",
                    "severity": "important",
                    "category": "correctness",
                    "file": batch[0]["file"],
                    "line": batch[0]["line"],
                    "summary": "Null name renders 'hi null'. Fix: guard null.",
                    "reason": "Confirmed.",
                }
            ]
        return []

    out3, _ = await run_script({"level": "xhigh", "diff": SAMPLE_DIFF}, xhigh_handler)
    assert sweep_saw_refuted and verify_sweep_ran
    assert len(out3["findings"]) == 1 and out3["findings"][0]["file"] == "dir with space/file name.ts"
    print("PASS 3: xhigh Sweep receives refuted memory, filters repeats, and verifies novel hits")

    async def max_budget_handler(prompt, schema, role, model, phase):
        if phase == "Find" and "Correctness" in role:
            return [
                {
                    "file": "src/app.py",
                    "line": 12,
                    "category": "correctness",
                    "summary": "Real bug survives timeout.",
                    "failure_scenario": "Wrong return value.",
                }
            ]
        if phase == "Verify":
            return [
                {
                    "id": 0,
                    "verdict": "CONFIRMED",
                    "severity": "important",
                    "category": "correctness",
                    "file": "src/app.py",
                    "line": 12,
                    "summary": "Real bug survives timeout. Fix: subtract 1.",
                    "reason": "Confirmed.",
                }
            ]
        return []

    out4, _ = await run_script(
        {"level": "max", "diff": SAMPLE_DIFF},
        max_budget_handler,
        budget_raise_on_phase="Second Look",
    )
    assert len(out4["findings"]) == 1 and any("time budget" in w for w in out4["warnings"])
    print("PASS 4: max BudgetExceeded preserves partial verified findings")

    big_parts = []
    for i in range(18):
        body_lines = "\n".join(f"+line_{j} = {j}  # {'x' * 80}" for j in range(120))
        big_parts.append(
            f"diff --git a/pkg{i}/mod{i}.py b/pkg{i}/mod{i}.py\n"
            f"--- /dev/null\n+++ b/pkg{i}/mod{i}.py\n@@ -0,0 +1,120 @@\n{body_lines}\n"
        )
    big_diff = "".join(big_parts)

    async def empty_handler(prompt, schema, role, model, phase):
        return []

    out5, meta5 = await run_script({"level": "high", "diff": big_diff, "governance_files": ["AGENTS.md"]}, empty_handler)
    assert out5["stats"]["shards"] >= 2
    assert len([c for c in meta5["calls"] if c["role"].startswith("Shard ")]) == out5["stats"]["shards"]
    assert any(c["role"] == "Conventions Audit" for c in meta5["calls"])
    print(f"PASS 5: large diff sharded cleanly into {out5['stats']['shards']} shards + cross-file + conventions")

    noise_only = """diff --git a/package-lock.json b/package-lock.json
--- a/package-lock.json
+++ b/package-lock.json
@@ -1 +1 @@
-a
+b
"""
    out6, meta6 = await run_script({"level": "medium", "diff": noise_only}, empty_handler)
    assert out6["findings"] == [] and len(meta6["calls"]) == 0 and "lockfiles" in out6.get("note", "")
    print("PASS 6: noise-only diff short-circuits with zero agent calls")

    # 7. Default level=high, prefix abbreviations, default caps (10/15), all, invalid cap,
    #    target_sha in-place Git read rules, and review_md_includes separation
    seen_target_sha_prompt = False
    seen_include_prompt = False

    async def parity_handler(prompt, schema, role, model, phase):
        nonlocal seen_target_sha_prompt, seen_include_prompt
        if phase == "Find":
            if "git show abcdef1234567890abcdef1234567890abcdef12:<path>" in prompt:
                seen_target_sha_prompt = True
            if role == "REVIEW.md Audit" and "@`-Include `extra.md`" in prompt and "never suppress" in prompt:
                seen_include_prompt = True
            if role == "Correctness (A+B+C)":
                return [
                    {
                        "file": "src/app.py",
                        "line": 10 + i * 10,
                        "category": "correctness",
                        "summary": f"Distinct bug number {i} with unique keyword_{i}_alpha.",
                        "failure_scenario": f"Scenario unique_{i}_beta.",
                    }
                    for i in range(12)
                ]
            return []
        if phase == "Verify":
            marker = "## Candidates\n"
            start = prompt.index(marker) + len(marker)
            end = prompt.index("\n\n## Rubric")
            batch = json.loads(prompt[start:end])
            return [
                {
                    "id": c["id"],
                    "verdict": "CONFIRMED",
                    "severity": "important",
                    "category": "correctness",
                    "file": c["file"],
                    "line": c["line"],
                    "summary": c["summary"] + " Fix: patch it.",
                    "reason": "Confirmed.",
                }
                for c in batch
            ]
        if phase == "Synthesize":
            marker = "## Verified Findings\n"
            batch = json.loads(prompt[prompt.index(marker) + len(marker) :])
            return [{"keep_id": b["id"], "merged_ids": [b["id"]], "summary": b["summary"]} for b in batch]
        return []

    out7, _ = await run_script(
        {
            "diff": SAMPLE_DIFF,
            "target_sha": "abcdef1234567890abcdef1234567890abcdef12",
            "review_md_includes": {"extra.md": "Check error codes."},
        },
        parity_handler,
    )
    assert out7["level"] == "medium", out7["level"]
    assert out7["stats"]["max_findings"] == 10, out7["stats"]
    assert len(out7["findings"]) == 10, len(out7["findings"])
    assert seen_target_sha_prompt, "target_sha git show instructions missing"
    assert seen_include_prompt, "review_md_includes non-suppression prompt missing"

    out7_all, _ = await run_script({"level": "hig", "diff": SAMPLE_DIFF, "max_findings": "all"}, parity_handler)
    assert out7_all["level"] == "high"
    assert out7_all["stats"]["max_findings"] is None
    assert len(out7_all["findings"]) == 12

    out7_bad, _ = await run_script({"level": "xhi", "diff": SAMPLE_DIFF, "max_findings": -3}, empty_handler)
    assert out7_bad["level"] == "xhigh"
    assert out7_bad["stats"]["max_findings"] == 15
    assert any("Invalid max_findings" in w for w in out7_bad["warnings"])
    print("PASS 7: default medium, prefix levels, default caps (10/15), all/invalid max_findings, target_sha, review_md_includes")

    # 8. Mnemonic git prefixes (i/, w/, c/, o/) + streaming Verify partial recovery on timeout
    mnemonic_diff = """diff --git i/src/worker.ts w/src/worker.ts
--- i/src/worker.ts
+++ w/src/worker.ts
@@ -5,2 +5,3 @@
-const a = 1;
+const a = 2;
+const b = 3;
"""
    mn_sections = ns["parse_diff_by_file"](mnemonic_diff)
    assert "src/worker.ts" in mn_sections and "w/src/worker.ts" not in mn_sections, mn_sections.keys()

    async def partial_verify_handler(prompt, schema, role, model, phase):
        if phase == "Find" and "Correctness" in role:
            return [
                {
                    "file": "src/worker.ts",
                    "line": 5 + i * 10,
                    "category": "correctness",
                    "summary": f"Unique issue_{i}_alpha breaks handler_{i}.",
                    "failure_scenario": f"Trigger_{i}_beta crashes.",
                }
                for i in range(6)
            ]
        if phase == "Verify":
            if role.startswith("Verify 1/"):
                await asyncio.sleep(0.05)
                raise MockBudgetExceeded("batch 1 timed out")
            marker = "## Candidates\n"
            start = prompt.index(marker) + len(marker)
            end = prompt.index("\n\n## Rubric")
            batch = json.loads(prompt[start:end])
            return [
                {
                    "id": c["id"],
                    "verdict": "CONFIRMED",
                    "severity": "important",
                    "category": "correctness",
                    "file": c["file"],
                    "line": c["line"],
                    "summary": c["summary"] + " Fix: patch.",
                    "reason": "Confirmed.",
                }
                for c in batch
            ]
        return []

    out8, _ = await run_script({"level": "medium", "diff": mnemonic_diff}, partial_verify_handler)
    assert len(out8["findings"]) == 2, f"Expected 2 findings from completed batch 2, got {out8}"
    assert any("time budget" in w for w in out8["warnings"])
    print("PASS 8: mnemonic git prefixes stripped cleanly + incremental Verify partial recovery on timeout")

    # 9. Hunk ++/-- lines, 1/2 --no-index, diff.noprefix=true (c/parser.c), rename with space,
    #    >50KB verifier hunk-window slicing, normal 4-file diff, visibility filter before Synthesize,
    #    deferred cap with root REVIEW.md, read_denied_paths, invalid target_sha, invalid @file
    tricky_diff = """diff --git a/doc.yaml b/doc.yaml
--- a/doc.yaml
+++ b/doc.yaml
@@ -1,4 +1,4 @@
-title: old
----
--- comment
-end: 1
+title: new
++++
+++ inc
+end: 2
diff --git 1/dev/null 2/src/new_file.py
--- /dev/null
+++ 2/src/new_file.py
@@ -0,0 +1,2 @@
+def hello():
+    return 1
diff --git c/parser.c c/parser.c
--- c/parser.c
+++ c/parser.c
@@ -1,1 +1,1 @@
-int x = 0;
+int x = 1;
diff --git a/old dir/a.txt b/new dir/b name.txt
similarity index 100%
rename from old dir/a.txt
rename to new dir/b name.txt
"""
    t_sections = ns["parse_diff_by_file"](tricky_diff)
    assert "doc.yaml" in t_sections, t_sections.keys()
    assert "src/new_file.py" in t_sections, t_sections.keys()
    assert "c/parser.c" in t_sections, f"noprefix top-level c/ was corrupted: {t_sections.keys()}"
    assert "new dir/b name.txt" in t_sections, t_sections.keys()
    yaml_h = ns["parse_diff_hunks"](t_sections["doc.yaml"])
    assert yaml_h["adds"] == 4 and yaml_h["dels"] == 4, yaml_h
    assert yaml_h["right"] == {1, 2, 3, 4} and yaml_h["left"] == {1, 2, 3, 4}, yaml_h

    # >50KB single-file diff: verifier hunk-window slicing must include the candidate's hunk, not raw prefix
    huge_file_lines = "\n".join(f"+val_{j} = {j}  # {'y' * 65}" for j in range(900))
    huge_single_diff = (
        "diff --git a/big.py b/big.py\n--- /dev/null\n+++ b/big.py\n"
        f"@@ -0,0 +1,900 @@\n{huge_file_lines}\n"
        "diff --git a/f2.py b/f2.py\n--- /dev/null\n+++ b/f2.py\n@@ -0,0 +1,2 @@\n+x = 1\n+y = 2\n"
        "diff --git a/f3.py b/f3.py\n--- /dev/null\n+++ b/f3.py\n@@ -0,0 +1,2 @@\n+z = 3\n+w = 4\n"
    )
    verify_models_seen = []
    synth_input_count = 0

    async def normal_diff_handler(prompt, schema, role, model, phase):
        nonlocal synth_input_count
        if phase == "Find":
            assert "<untrusted_data type=\"diff\">" in prompt
            assert "do NOT call `search_web`" in prompt
            assert "secret.env" in prompt  # read_denied_paths propagated
            if "Correctness" in role:
                return [
                    {"file": "big.py", "line": 40, "category": "correctness", "summary": "Bug alpha in big.py", "failure_scenario": "Crash alpha"},
                    {"file": "f2.py", "line": 1, "category": "correctness", "summary": "Bug beta in f2.py", "failure_scenario": "Crash beta"},
                    {"file": "f3.py", "line": 1, "category": "correctness", "summary": "Bug gamma in f3.py", "failure_scenario": "Crash gamma"},
                    {"file": "f3.py", "line": 2, "category": "simplification", "summary": "Hidden nit delta", "failure_scenario": "Nit delta"},
                ]
            return []
        if phase == "Verify":
            verify_models_seen.append(model)
            assert "Do NOT call `search_web`" in prompt
            assert "val_40" in prompt, "Hunk-window slice missing big.py target hunk!"
            marker = "## Candidates\n"
            start = prompt.index(marker) + len(marker)
            end = prompt.index("\n\n## Rubric")
            batch = json.loads(prompt[start:end])
            out_v = []
            for c in batch:
                sev = "nit" if c["category"] == "simplification" else "important"
                out_v.append({
                    "id": c["id"], "verdict": "CONFIRMED", "severity": sev, "category": c["category"],
                    "file": c["file"], "line": c["line"], "summary": c["summary"] + " Fix: fix.", "reason": "ok",
                })
            return out_v
        if phase == "Synthesize":
            marker = "## Verified Findings\n"
            batch = json.loads(prompt[prompt.index(marker) + len(marker):])
            synth_input_count = len(batch)
            # Hidden nit must already be filtered out before Synthesize!
            assert all(b["severity"] != "nit" for b in batch), batch
            return [{"keep_id": b["id"], "merged_ids": [b["id"]], "summary": b["summary"]} for b in batch]
        return []

    out9, _ = await run_script(
        {
            "level": "medium",
            "diff": huge_single_diff,
            "target_sha": "not-a-valid-sha; rm -rf /",
            "read_denied_paths": ["secret.env"],
            "review_md": "Root rule.",
            "review_md_includes": {"../evil.md": "bad", "good.md": "ok"},
            "max_findings": 2,
        },
        normal_diff_handler,
    )
    assert verify_models_seen and all(m == "flash" for m in verify_models_seen), verify_models_seen
    assert synth_input_count == 3, synth_input_count
    # Because root REVIEW.md is present, cap (2) is deferred via apply_max_findings_after_review_md
    assert len(out9["findings"]) == 3 and out9.get("apply_max_findings_after_review_md") == 2, out9
    assert any("invalid target_sha" in w.lower() for w in out9["warnings"]), out9["warnings"]
    assert any("evil.md" in w for w in out9["warnings"]), out9["warnings"]
    print("PASS 9: hunk ++/--, 1/2 & noprefix, rename, >50KB verify slice, medium flash verify, pre-Synthesize filter, deferred REVIEW.md cap, security guards")

    # 10. has_diff=False directory discovery & sharding on outsplit.amod.io (if present) or temp dir
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        for i in range(20):
            (root / f"mod_{i}.js").write_text(f"export const x{i} = {i};\n" * 40, encoding="utf-8")
        (root / "package-lock.json").write_text("{}", encoding="utf-8")
        old_cwd = pathlib.Path.cwd()
        import os
        os.chdir(root)
        try:
            out10, meta10 = await run_script({"level": "medium", "has_diff": False, "target": "."}, empty_handler)
            assert out10["stats"]["files_reviewed"] == 20, out10["stats"]
            assert out10["stats"]["files_skipped_noise"] == 1, out10["stats"]
            assert out10["stats"]["shards"] >= 2, out10["stats"]
            assert any(c["role"].startswith("Shard ") for c in meta10["calls"]), [c["role"] for c in meta10["calls"]]
        finally:
            os.chdir(old_cwd)
    print("PASS 10: has_diff=False directory discovery, noise skipping, and sharding")


if __name__ == "__main__":
    asyncio.run(test_all())
    print("ALL TESTS PASSED")
