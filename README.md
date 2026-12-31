# code-review

A multi-angle `/code-review` agent skill and Antigravity plugin modeled on Claude Code's built-in `/code-review` command, built for non-Claude harnesses (Antigravity, Codex, OpenCode, Cursor, Gemini CLI, etc.).

> **Note:** Claude Code already ships a built-in `/code-review` command. Install this skill in harnesses that do not include it.

## Effort Levels

| Level | Stance | Phases | Default Cap | Shown by Default |
| :--- | :--- | :--- | :---: | :--- |
| `low` | Fast hunk scan | Single-pass diff scan (skips tests/fixtures) | 4 | `important` |
| `medium` *(default)* | Precision | Core angles + independent `flash` verify + dedup | 10 | `important` |
| `high` | Recall | Parallel core angles + recall-biased `flash` verify + dedup | 10 | `important` |
| `xhigh` | Recall+ | 10 angles + recall verify + verified gap sweep | 15 | `important` |
| `max` | Exhaustive | Diff-scaled 10 angles + verify + sweep + second look | 15 | `important`, `pre_existing`, `nit` |

Prefix abbreviations (`med`, `hig`, `xhi`) are accepted. Security findings and `REVIEW.md` violations are never hidden regardless of level.

## Features

- **Antigravity `run_workflow` orchestration** — Python 3.8+ standard-library orchestrator (`skills/code-review/scripts/review_workflow.py`; zero external dependencies). Strips lockfile/generated/vendored/binary noise, downscales tiny diffs, shards large diffs and large full-codebase directory audits (`/code-review .`), runs independent batched verification with refuted-item memory, isolates per-agent failures, enforces time budgets with partial recovery, and deduplicates across occurrences.
- **Any review target** — current branch + working tree (including untracked source files), GitHub PRs (`<pr#>` / URL), GitLab MRs (`!<mr#>` / URL), non-checked-out branches/tags/commits/ranges read in place via Git (`git show`/`git grep` without touching your checkout), or direct file/full-directory no-diff audits (`/code-review .`, `/code-review src/`).
- **Flags** — `--fix`, `--comment` (single batched GitHub PR review with `RIGHT`/`LEFT` hunk anchoring and out-of-hunk body fallback, or GitLab MR note), `--max-findings <n>|all|default`, `--include-nits`, `--include-pre-existing`.
- **`REVIEW.md` & repo rules** — default-branch-only tamper-resistant `REVIEW.md` loading via explicit SHAs, root `@<filename>` includes (up to 8 files / 150 KB, non-recursive, add-check-only), ancestor-folder scoping, hard security floor, read-deny propagation, and `AGENTS.md`/`CLAUDE.md` rule auditing.

## Requirements

- `git`
- `python3` (3.8+) for Antigravity `run_workflow` orchestration (inline/subagent harnesses need no Python)
- Optional: `gh` CLI for GitHub PR targets and `--comment`; `glab` CLI for GitLab MR targets and `--comment`

## Installation

### Standard Agent Skill (Antigravity, Codex, OpenCode, Cursor, etc.)

```bash
npx skills add eamodio/code-review-skill
```

### Antigravity Plugin

Clone the repository and install it with `agy`:

```bash
git clone https://github.com/eamodio/code-review-skill.git
agy plugin install ./code-review-skill
```

Or validate the plugin locally without installing:

```bash
agy plugin validate ./code-review-skill --strict
```

### Optional: Codex Read-Only Review Subagents

Codex users can optionally install the bundled read-only subagent definitions so `/code-review <level>` maps directly to Codex's `model_reasoning_effort` (`medium`, `high`, `xhigh`, with `review-max` using `xhigh`, Codex's highest setting) and `sandbox_mode = "read-only"`:

```bash
mkdir -p ~/.codex/agents
cp codex/agents/review-*.toml ~/.codex/agents/
```

Antigravity and other harnesses ignore `codex/agents/`.

### Manual Symlink

Symlink `skills/code-review` into your harness's skills directory (for example, `~/.gemini/config/skills/code-review` for Antigravity or `.agents/skills/code-review` in a workspace):

```bash
ln -s /path/to/code-review-skill/skills/code-review ~/.gemini/config/skills/code-review
```

## Usage

```text
/code-review [low|medium|high|xhigh|max] [--fix] [--comment] [<pr#>|<branch>|<path>] [--max-findings <n>|all|default] [--include-nits] [--include-pre-existing]
```

Examples:

- `/code-review` — default `medium`-effort precision review of current branch + working tree (including untracked files)
- `/code-review high 123 --comment` — recall-biased review of PR #123 and post a single batched PR review
- `/code-review xhigh --fix` — 10-angle review + verified gap sweep, then apply shown fixes directly
- `/code-review .` — full-codebase audit (automatically sharded on larger repos)
- `/code-review max src/auth/` — exhaustive review of a directory path with all severities shown

## Repository Layout

```text
code-review-skill/
├── plugin.json
├── README.md
├── LICENSE
├── codex/
│   └── agents/
│       ├── review-medium.toml
│       ├── review-high.toml
│       ├── review-xhigh.toml
│       └── review-max.toml
├── tests/
│   └── test_review_workflow.py
└── skills/
    └── code-review/
        ├── SKILL.md
        ├── references/
        │   ├── angles.md
        │   ├── posting.md
        │   └── review-md.md
        └── scripts/
            └── review_workflow.py
```

## Testing

```bash
python3 tests/test_review_workflow.py
```

## License

[MIT](./LICENSE)
