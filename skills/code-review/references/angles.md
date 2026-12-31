# The 10 Finder Angles

Read this reference when running finder subagents or an inline review without `scripts/review_workflow.py` (which embeds these angle instructions directly).

## Angle A — Line-by-line diff scan (correctness)

Read every hunk in the diff line by line, then read the enclosing function for each hunk — bugs in unchanged lines of a touched function are in scope (the change may re-expose or fail to fix them). Ask of every line: what input, state, timing, or platform makes this line wrong? Check for inverted/wrong conditions, off-by-one, null/undefined deref, missing `await`, falsy-zero checks, wrong-variable copy-paste, swallowed errors in `catch`, and unescaped regex metacharacters. Tag security bugs with category `security`.

## Angle B — Removed-behavior auditor (correctness)

For every line the diff **deletes** or replaces, name the invariant or behavior it enforced, then search the new code for where that invariant is re-established. If you cannot find it, flag it: a removed guard, dropped error path, narrowed validation, or deleted test that covered a real case.

## Angle C — Cross-file tracer (correctness)

For each function the diff changes, grep for its callers and check whether the change breaks any call site: a new precondition, changed return shape, new exception, or timing/ordering dependency. Also check callees: does a parallel change in the same diff make a call unsafe?

## Angle D — Language-pitfall specialist (correctness, `xhigh`/`max`)

Scan for classic pitfalls of the diff's language and framework — e.g., JS/TS falsy-zero, `==` coercion, closure-captured loop vars, unawaited promises; Python mutable default args, late-binding closures; Go nil-map writes, range-var capture; SQL injection; timezone/DST drift; float equality. Flag any instance the diff introduces.

## Angle E — Wrapper/proxy correctness (correctness, `xhigh`/`max`)

When the diff adds or modifies a wrapper type (cache, proxy, decorator, adapter): verify every method routes to the wrapped delegate rather than back through a registry/session/global (which causes cache re-entry or recursion), and verify it forwards all methods callers actually use.

## Reuse (cleanup)

Flag new code that re-implements something the codebase already has. Grep shared/utility modules and files adjacent to the change, and name the existing helper to call instead.

## Simplification (cleanup)

Flag unnecessary complexity the diff adds: redundant or derivable state, copy-paste with slight variation, deep nesting, or dead code left behind. Name the simpler form that does the same job.

## Efficiency (cleanup)

Flag wasted work the diff introduces: redundant computation or repeated I/O, N+1 queries, independent operations run sequentially, blocking work added to startup or hot paths, or long-lived objects built from closures/captured environments that retain large enclosing scopes (prefer a struct/class copying only needed fields). Name the cheaper alternative.

## Altitude

Check that each change fixes the root cause at the right depth rather than patching a symptom with a fragile bandaid. Special cases layered on shared infrastructure signal the fix is not deep enough — prefer a simpler, more general change to the underlying mechanism, and name that change.

## Conventions (`AGENTS.md` / `CLAUDE.md` / area rules)

Locate the instruction files governing the changed code: repo-root `AGENTS.md` and/or `CLAUDE.md`, any `CLAUDE.md` or `CLAUDE.local.md` in an ancestor directory of a changed file (a directory's file only governs files at or below it), and any path-scoped rule files (e.g., `.agents/rules/*.md` or `.claude/rules/*.md`) whose paths match the changed files. User-level global instructions (such as `~/.claude/CLAUDE.md`) apply only if already present in context — never search for, list, or read them on disk, and never bypass read-deny rules via Git. Check the diff for clear, unambiguous violations. Only flag a violation when you can quote the **exact rule** and the **exact violating line** — no style preferences, no vague "spirit of the doc" inferences. If no rule applies or none is broken, return nothing.
