# Posting Review Comments (`--comment`)

Read this reference only when `--comment` was passed.

Act **only** on the findings shown in the final list. Never post hidden/filtered findings or mention them.

## GitHub Pull Request

If the review target is a GitHub PR:

1. **Check PR state & existing comments first:**
   - When a full PR URL is given, extract `<owner>/<repo>` and `<pr#>` from the URL (never rely on `{owner}/{repo}` from an unrelated local `Cwd` remote).
   - Inspect the PR state, head commit SHA, and existing review/issue comments (e.g., `gh pr view <pr-or-url> --json state,headRefOid,comments,reviews` and `gh api repos/<owner>/<repo>/pulls/<pr#>/comments`).
   - If the PR is already closed or merged, note that and skip posting unless the user explicitly asked to comment on a closed PR.
   - Skip any finding that duplicates an already-posted or resolved PR comment on the same defect/location, and mention the skip in your brief post-action summary.
2. **No shown findings (or none remaining after dedup):** Do not post inline comments; if posting a clean review is appropriate for the PR target, post a short summary with an actual newline (never literal `\n\n`) via `gh pr comment <pr-or-url> --body-file -` (or a heredoc containing `## Code review` followed by a blank line and `Code review found no issues.`), or report clean locally if `gh` is unavailable.
3. **Shown findings — prefer one batched PR review:**
   - Partition shown findings by whether their `file:line` sits inside a PR diff hunk (using `in_diff` and `diff_side` from `review_workflow.py`, or verifying against `gh pr diff <pr-or-url>`):
     - **In-diff findings:** add to the review's `comments` array with `path`, `line`, `side` (`"RIGHT"` for added/context lines; `"LEFT"` for deleted lines), and `body`.
     - **Out-of-hunk findings** (e.g., unchanged lines in an enclosing function or file-level issues): **never** send as inline comments (GitHub returns HTTP 422). Include them in the review's top-level `body` with `path:line`, severity label, explanation, and `Fix:`.
   - Submit **one batched review** via `gh api repos/<owner>/<repo>/pulls/<pr#>/reviews --method POST --input -` with `commit_id` (the full 40-char `headRefOid`), `event: "COMMENT"`, `body` (summary + any out-of-hunk findings), and `comments` (the inline findings). This avoids spamming separate notifications per comment.
   - If a batched review call fails due to an invalid inline anchor (HTTP 422), move the failing item(s) into the review's top-level `body` and retry once.
   - If `mcp__github_inline_comment__create_inline_comment` is preferred for a single in-diff finding, you may use it directly (never duplicate comments for the same issue).
   - If neither tool nor `gh` is available, print the findings and note that posting was skipped because GitHub posting tools are unavailable.
4. **Comment content:**
   - Open with the severity label in words (`Important:`, `Pre-existing (not from this change, not blocking):`, or `Nit (optional):`) — never an emoji.
   - Give the concise 2–3 sentence explanation and `Fix:`.
   - Include a GitHub committable `suggestion` block **only** when committing that exact block fixes the issue completely with no follow-up edits elsewhere; omit the suggestion block for larger (6+ lines) or multi-location fixes.
   - When linking to repo files (e.g., a cited `AGENTS.md` or `CLAUDE.md` rule), use the full 40-character commit SHA in the GitHub blob URL (`https://github.com/<owner>/<repo>/blob/<full-sha>/<path>#L<start>-L<end>`), never a shell command substitution.

## GitLab Merge Request

If the review target is a GitLab MR:

- `glab` has no single verb for line-anchored comments, so post all shown findings as **one general MR note** from inside that project's checkout via:
  ```bash
  glab mr note <mr#> -m "<body>"
  ```
- Include every shown finding with its severity label, `file:line`, the issue, and the suggested fix (unless the user explicitly asked for inline discussion threads via `glab api projects/:id/merge_requests/:iid/discussions`).
- If `glab` is unavailable, print the findings and note that posting was skipped.

## Non-PR / Non-MR Target

If the review target is neither a GitHub PR nor a GitLab MR (e.g., a local branch or file path), print the findings normally and add one short line noting that `--comment` was ignored because the target is not a PR or MR.

## After Posting

After the findings list, add one short sentence stating what was posted (or what failed/was skipped).
