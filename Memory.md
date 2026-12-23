# Collaborative Autonomous Developer - Memory / Session Handoff

Last prepared: 2026-12-17 (Asia/Bangkok)
Project: Collaborative Autonomous Developer for Digit World Engine
Status: Design contracts approved; security pipeline bootstrap in progress. Autonomous coding DISABLED.

## Purpose
Build a collaborative platform where a single human Project Owner and AI developer(s) can coordinate tasks, code, tests, PRs, questions and approvals through a web dashboard and Discord. AI can work unattended within approved scope, but must ask when uncertain and must never change goals, architecture, or security rules without approval. Future human developers and additional agents are supported by design.

## Source repositories and environment
- Game repository: `git@github.com:copilotxplorer-coex/digit-world-engine.git` (owner account: `copilotxplorer-coex`).
- Production working directory: `/opt/digit-world/digit-world-engine` on CentOS Stream 10 VPS. Services: `digit-world`, `region-runtime`, `worker-gateway`. Never modify/restart them for platform development without explicit approval.
- Development clone: `/opt/ai-developer/workspace/digit-world-engine`; Linux user `ai-developer`; orchestrator `/opt/ai-developer/orchestrator`.
- Python 3.12.13, Aider 0.86.2; OpenRouter authentication and Aider test succeeded with `qwen/qwen3-coder-next`.
- OpenRouter key currently at `/opt/ai-developer/config/openrouter.env`, readable by `ai-developer`: NOT SAFE for unattended shell execution. Must separate trusted credential controller from untrusted coding worker before enabling coding.
- Root SSH has previously been used for manual Git push; `ai-developer` SSH fetch failed. Never copy root private keys to worker. Use least-privilege GitHub identity later.
- Production game DB `/opt/digit-world/data/world.db` must never be used for development tests. Planned platform DB `/opt/ai-developer/state/developer.db` not yet created.
- Platform should eventually live in a separate repository from game code; not yet created.

## Approved / locked contracts (design approvals, not deployed enforcement)
- Collaborative Architecture v0.2: approved. Dashboard + Discord, human/AI collaboration, dynamic tasks, no guessing, no unauthorized architecture changes, progress and blocker reporting.
- Task Lifecycle & Permission v0.1: approved. Roles OWNER, MAINTAINER, DEVELOPER, AI_AGENT. State machine BACKLOG -> READY -> RESERVED -> IN_PROGRESS -> TESTING -> REVIEW -> MERGE_READY -> DONE; exceptions BLOCKED, WAITING_FOR_INPUT, WAITING_FOR_APPROVAL, FAILED, CANCELLED, PAUSED. Atomic reservations, leases, version checks, audit.
- Database Contract v0.1: DB-001 through DB-015 LOCKED. SQLite WAL separate from game, tasks/dependencies/reservations/events, approvals/questions, audit, agent recovery, Discord integration, Git evidence; fail closed on conflicts.
- Source Code Security Contract v0.1: SEC-001 through SEC-015 LOCKED. Distinct identities, no direct main push, PRs, scans, independent review, high-risk human approval, isolated untrusted execution, protected CI/policies, no production credentials, incident handling.
- Secure Development Pipeline v0.1: PIPE-001 through PIPE-018 LOCKED. Admission, isolated branches, PR checks, security/regression gates, review, enforced main rules, SHA-bound approvals, separate deploy approval, fail closed.
- Dashboard & API v0.1: UI-001 through UI-020 LOCKED. FastAPI, SQLite, REST `/api/v1`, SSE, RBAC, Discord OAuth2, audit, no arbitrary shell API, separate production.
- Implementation Blueprint v0.1: BP-001 through BP-015 LOCKED. Incremental B1 database, B2 auth, B3 tasks, B4 dashboard, B5 communication, B6 orchestrator, B7 security pipeline, B8 acceptance, B9 rollout. Start with B7 protection; coding off until gates pass.
- Solo Owner Operating Mode v0.1: approved. Only one human Owner today; AI may commit/push feature branches and open PRs without per-push approval once safe; cannot self-approve, merge or deploy. Human review is required for merges; critical independent review cannot be silently waived. AI may proceed to independent tasks while PRs wait.
- Multi-agent ready is a future design direction; MA-001 through MA-005 were proposed, not explicitly locked. MVP one active coding agent.
- Separate future project (DO NOT START): user-friendly AI Agent library/framework with cloud API and Local LLM support, after current project completes.

## Confirmed progress and evidence
1. OpenRouter API authentication HTTP 200; Qwen response `CODING_AGENT_READY`; Aider returned `AIDER_OPENROUTER_READY`.
2. Development clone and `agent/bootstrap` created; game repository initially at `513b61a`.
3. Read-only `task_selector_v0_2.py` tested on actual backlog: 76 entries, two preliminary candidates `STATUS-003`, `CITY-005`, one conflict: `NODE-002C.2` Backlog BLOCKED vs Active Work READY. `selection_safe=false`; no autonomous task selection until reconciled.
4. GitHub `protect-main` ruleset created targeting `main`, initially DISABLED. Configured restrict deletion, block force pushes, require PR, 1 approval, dismiss stale approvals, approval of most recent push, conversation resolution. Do NOT claim protection is enforced until verified.
5. `.github/CODEOWNERS` v0.1 with `@copilotxplorer-coex` as default and protected path owner merged in PR #1; merge screenshot showed `04f8d5c`.
6. `.github/workflows/security-ci.yml` CI Foundation PR #2: `python-syntax`, `regression-baseline`, `protected-path-report`. Initial collection failed due to duplicate test names and root-level scripts contacting server; fixed with `--import-mode=importlib`, dedicated `tests` directories and `PYTHONPATH` including `validator/`. Latest screenshot showed all three checks PASS; user says PR #2 merged. Screenshot contained stale 'Open' header and 'successfully merged' footer, so verify main SHA and workflow on remote before marking fully verified.
7. CI Foundation is NOT full security pipeline. `protected-path-report` only reports, does not block. Bandit, Semgrep, Gitleaks, pip-audit, protected-contract approval gates and enforced required checks are still pending.

## Safety rules for every session
- Never assume CI PASS means security approval. Do not enable autonomous coding, main bypass, auto-merge, or auto-deploy.
- No tests of untrusted PR code on production VPS. Use GitHub-hosted runners with no production secrets and read-only permissions.
- Never use `git clean` or reset production repository; production has historical untracked patch files.
- Do not silently edit contracts, goals or gameplay architecture. Ask Owner; record approvals and evidence.
- For work completion: update `TODO.md` and this `Memory.md` in the SAME PR/commit as relevant changes whenever practical. Include status, commit/PR, test evidence, blockers, next step; do not mark DONE until accepted and merged.
- These files are planning/handoff documents; GitHub branch protection and trusted CI, not prose, must enforce security.

## B7-004 current change (not yet deployed)
- Prepared `.github/workflows/security-sast.yml` for Bandit and Semgrep baseline on GitHub-hosted runners. Scanners report JSON findings; findings are non-blocking during baseline, but missing/invalid reports or scanner execution errors fail jobs. Not yet pushed, run, reviewed, or merged.
- Before enabling blocking security gates: inspect baseline findings, pin Semgrep to a verified exact version, review scanner rules and GitHub Actions permissions.

## Current work / next action
- B7-003 CI Foundation: user reports PR #2 merged after three checks passed. First verify latest `origin/main` via a read-only method and confirm `.github/workflows/security-ci.yml` exists on main.
- Then validate B7-004 Bandit/Semgrep baseline PR and reports; B7-005 secret scanning; B7-006 dependency audit; B7-007 real protected-path/contract enforcement; B7-008 required checks; B7-009 enable/test ruleset; B7-010 deny direct main push in safe test.
- Do not enable `protect-main` enforcement until the checks and review policy are actually ready and tested. Verify repo plan/ruleset enforcement behavior.
- `TODO.md` is the actionable checklist; `ProjectMainProgression.md` remains game-project backlog, not the platform task database.

## End-of-task update template
- Work ID / date / actor:
- Scope and decision/approval reference:
- Files changed:
- Test and security evidence (links, SHA):
- PR/merge SHA and status:
- Remaining risks/blockers:
- Next eligible work:
- Update `TODO.md` statuses and this handoff; commit and push through branch + PR; do not bypass gates.

## B7-004 Semgrep Compatibility Fix

- Semgrep 1.100.0 failed on GitHub Actions.
- Error: ModuleNotFoundError: No module named pkg_resources.
- Root cause: Legacy OpenTelemetry dependency requires pkg_resources.
- Fix: Pin setuptools==80.9.0 alongside semgrep==1.100.0.
- Scope: GitHub Actions workflow only.
- Status: Pending CI verification.
- Next: Push PR #4 and inspect Bandit/Semgrep baseline results.

## B7-004 Security Baseline Finalization

Date: 2026-12-18
Work Package: B7-004
Pull Request: #4
Branch: agent/b7-004-security-sast

### Scanner Versions

- Bandit: 1.9.2
- Semgrep: 1.100.0
- setuptools: 80.9.0
- Python: 3.12
- Execution: GitHub-hosted Runner

### Validation

- python-syntax: PASS
- regression-baseline: PASS
- protected-path-report: PASS
- bandit-baseline: PASS
- semgrep-baseline: PASS

### Security Findings

Bandit total: 751

- HIGH: 0
- MEDIUM: 32
- LOW: 719

Semgrep findings: 0

### Medium Findings

- B310 URL scheme handling: 5
- B608 SQL construction: 27

B608 distribution:

- Production source: 1
- Test files: 26

### Priority Security Review

1. region_runtime/http_peer.py:121
2. region_runtime/worker_gateway.py:211
3. digit_world/runtime_bridge.py:36
4. digit_world/cli.py:198
5. digit_world/tui_client.py:57
6. digit_world/core.py:121

### Security Decisions

- Existing findings are recorded, not suppressed.
- Scanner findings are currently non-blocking.
- No production source modifications in this work package.
- Detailed vulnerability validation remains pending.
- No finding is accepted as safe solely because CI passed.
- No automatic merge or deployment.
- Security blocking gates remain disabled.

### Acceptance Evidence

- GitHub Actions: 5 checks passed.
- Bandit JSON report reviewed for finding classification.
- Semgrep baseline reported zero findings.
- Baseline is not a security certification.

### Remaining Work

- Review six production-source findings.
- Preserve scanner artifacts and associate them with the PR commit.
- Implement new-finding detection before blocking enforcement.
- Continue B7-005 Secret Scanning after B7-004 merge.

### Status

- Scanner execution: PASS
- Baseline classification: COMPLETE
- Vulnerability remediation: PENDING
- PR #4: PENDING MERGE
- B7-004 closure: PENDING MERGE

## B7-004 Closure Confirmed

- Status: DONE
- Pull Request: #4
- Merge Commit: 3cb0944
- Source Commit: 717e979
- Bandit: PASS
- Bandit Findings: 751
- HIGH: 0
- MEDIUM: 32
- LOW: 719
- Semgrep: PASS
- Semgrep Findings: 0
- Security remediation: PENDING
- Security blocking enforcement: DISABLED
- Next Work Package: B7-005 Secret Scanning

## B7-005 Secret Scanning Implementation

Work Package: B7-005
Branch: agent/b7-005-secret-scanning
Status: IMPLEMENTED - PENDING CI

### Scanner

- Gitleaks: 8.30.1
- GitHub-hosted Runner
- Full Git history scan
- SHA-256 verified scanner binary
- JSON report generated in temporary runner storage
- Secret redaction enabled
- Raw findings are not uploaded as artifacts

### Security Controls

- permissions: contents: read
- persist-credentials: false
- pull_request trigger
- no pull_request_target
- no production credentials
- no deployment
- scanner execution errors fail the job
- findings are non-blocking during baseline

### Validation

- YAML Parse: PASS
- Permissions: PASS
- Secret Protection: PASS
- GitHub Actions Runtime: PENDING
- Findings Review: PENDING

### Next

1. Commit and push workflow.
2. Run GitHub Actions.
3. Review findings without exposing secrets.
4. Record baseline results.
5. Merge after acceptance.

## B7-005 Secret Scanning Baseline Results

Work Package: B7-005
Scanner: Gitleaks 8.30.1
Branch: agent/b7-005-secret-scanning

### Runtime Validation

- GitHub Actions gitleaks-baseline: PASS
- Git history scan: PASS
- JSON report validation: PASS
- Secret findings: 0
- Temporary report cleanup: PASS
- Raw secret findings not uploaded
- Scanner execution errors remain blocking

### Security Status

- Findings baseline: 0
- Findings blocking gate: DISABLED
- Production credentials: NOT USED
- Production source: NOT MODIFIED
- Ruleset enforcement: DISABLED

### Acceptance

- Scanner implementation: COMPLETE
- Runtime validation: COMPLETE
- Pull Request merge: PENDING
- Final closure: PENDING

### Next

1. Commit baseline evidence.
2. Push to PR.
3. Verify all GitHub Actions checks.
4. Merge PR after review.
5. Record merge SHA and close B7-005.
6. Begin B7-006 Dependency Audit.

## B7-005 Closure Confirmed

- Status: DONE
- Pull Request: #6
- Merge Commit: d330fce
- Source Commit: 3fda158
- Gitleaks Version: 8.30.1
- GitHub Actions: PASS
- Git History Scan: PASS
- Secret Findings: 0
- Raw Secret Findings: Not uploaded
- Production Source: Not modified
- Security Blocking Gate: DISABLED
- Ruleset Enforcement: DISABLED
- Next Work Package: B7-006 Dependency Audit

## B7-006 Dependency Audit Implementation

Work Package: B7-006
Branch: agent/b7-006-dependency-audit
Status: IMPLEMENTED - PENDING CI

### Scanner

- pip-audit: 2.10.1
- Python: 3.12
- Execution: GitHub-hosted Runner
- Workflow: .github/workflows/security-dependencies.yml

### Dependency Scope

- Manifest: requirements-tui.txt
- Direct dependency: textual>=0.80,<2
- Transitive dependency resolution: ENABLED
- Dependency versions: Resolved at CI execution time
- Lockfile: NOT AVAILABLE

Manifest SHA-256:
c19934e6e66f67f00b53f33d2b0541d5a32b7786b146b2a993e011ed41b1d9d3

### Security Controls

- Repository permissions: contents: read
- Checkout credentials persistence: DISABLED
- Pull request trigger: ENABLED
- Production credentials: NOT USED
- Production source: NOT MODIFIED
- Dependency auto-fix: DISABLED
- Findings blocking gate: DISABLED
- Scanner execution errors: BLOCKING

### Validation

- YAML Parse: PASS
- Permissions: PASS
- Dependency Resolution: STATIC CHECK PASS
- Scanner Error Handling: STATIC CHECK PASS
- GitHub Actions Runtime: PENDING
- Vulnerability Findings Review: PENDING

### Limitations

- No dependency lockfile exists.
- Audit results depend on versions resolved during CI.
- CI tooling dependencies are outside the initial audit scope.
- Results do not certify the production environment.
- Findings must be reviewed before enabling blocking gates.

### Next Steps

1. Commit and push workflow.
2. Run GitHub Actions.
3. Review vulnerability findings.
4. Record dependency audit baseline.
5. Merge PR after acceptance.
6. Close B7-006 and begin B7-007.

## B7-006 Dependency Audit Baseline Results

Work Package: B7-006
Scanner: pip-audit 2.10.1
Branch: agent/b7-006-dependency-audit

### Runtime Validation

- GitHub Actions pip-audit-baseline: PASS
- Python: 3.12
- Manifest: requirements-tui.txt
- Direct dependency: textual>=0.80,<2
- Audited packages: 9
- Known vulnerabilities: 0
- Dependency resolution: PASS
- JSON report validation: PASS
- Report artifact upload: PASS

### Security Status

- Vulnerability baseline: 0
- Findings blocking gate: DISABLED
- Production source: NOT MODIFIED
- Ruleset enforcement: DISABLED

### Limitations

- No dependency lockfile.
- Resolved versions may change between runs.
- CI tooling dependencies not yet audited.
- Results do not certify the production environment.

### Acceptance

- Workflow implementation: COMPLETE
- Static validation: COMPLETE
- Runtime validation: COMPLETE
- Pull Request merge: PENDING
- Final closure: PENDING

### Next

1. Commit baseline evidence.
2. Push to existing PR.
3. Verify all GitHub Actions checks.
4. Merge after review.
5. Record merge SHA and close B7-006.
6. Begin B7-007 Protected Contract Gate.

## B7-006 Closure Confirmed

- Status: DONE
- Pull Request: #8
- Merge Commit: fc92e4d
- pip-audit Version: 2.10.1
- Python: 3.12
- Audited Packages: 9
- Known Vulnerabilities: 0
- Dependency Resolution: PASS
- JSON Report: PASS
- Production Source: NOT MODIFIED
- Security Blocking Gate: DISABLED
- Ruleset Enforcement: DISABLED
- Next Work Package: B7-007 Protected Contract Gate

## B7-007 Protected Contract Detection Implementation

Work Package: B7-007
Branch: agent/b7-007-protected-contract-gate
Status: IMPLEMENTED - PENDING GITHUB CI

### Files

- .github/security/protected-paths.json
- .github/security/check_protected_paths.py
- .github/security/tests/test_protected_paths.py
- .github/workflows/security-ci.yml

### Protected Scope

- Protected directories: 17
- Protected files: 6
- Root patterns: 1
- Default owner: @copilotxplorer-coex

### Detection Contract

- Compare PR base SHA and head SHA.
- Inspect added, modified, deleted, renamed and copied paths.
- Check both old and new paths for rename/copy.
- Use trusted base policy when available.
- Use built-in minimum protected scope for bootstrap.
- Fail closed on invalid base policy or missing SHA.
- Report REVIEW_REQUIRED for protected changes.
- Report NO_PROTECTED_CHANGES otherwise.

### Validation

- Python syntax: PASS
- YAML parse: PASS
- CI jobs: 4/4 PASS
- Checkout security: PASS
- PR SHA contract: PASS
- Regression tests: 9/9 PASS
- GitHub Actions runtime: PENDING

### Security Trust Boundary

- Detection is informational, not approval enforcement.
- REVIEW_REQUIRED currently returns exit code 0.
- PR may modify workflow, script or tests.
- GitHub Ruleset enforcement remains disabled.
- CODEOWNERS alone does not enforce approval.
- Required status checks are not yet enforced.
- Human approval must be validated by trusted GitHub policy.
- No autonomous merge authorization.

### Next

1. Commit and push implementation.
2. Run GitHub Actions.
3. Verify protected-contract-gate result.
4. Review trust-boundary limitations.
5. Merge detection foundation after acceptance.
6. Continue B7-008 Required Status Checks.

## B7-007 Detection Foundation Closure

- Status: DONE (Detection Foundation Only)
- Pull Request: #10
- Source Commit: 73a15b3
- Merge Commit: 6c334aa
- Protected Directories: 17
- Protected Files: 6
- Root Patterns: 1
- Local Regression Tests: 9/9 PASS
- Python Syntax: PASS
- YAML Static Validation: PASS
- GitHub Actions Runtime: NOT VERIFIED
- Trusted Approval Enforcement: PENDING
- Required Status Checks: PENDING
- GitHub Ruleset Enforcement: DISABLED
- Autonomous Merge: NOT AUTHORIZED
- Next Work Package: B7-008 Required Status Checks

### Remaining Security Risks

- PR can modify detection workflow, script and tests.
- REVIEW_REQUIRED does not block merge.
- CODEOWNERS approval is not yet enforced.
- Manual workflow execution without PR SHA fails closed.
- Protected contract changes require trusted GitHub policy enforcement.

## B7-008 Required Status Checks Configuration

Work Package: B7-008
Ruleset: protect-main
Target Branch: main
Status: CONFIGURED - ENFORCEMENT DISABLED

### Required Status Checks

1. python-syntax
2. regression-baseline
3. protected-path-report
4. protected-contract-gate
5. bandit-baseline
6. semgrep-baseline
7. gitleaks-baseline
8. pip-audit-baseline

All checks use GitHub Actions as the source.

### Status Check Policy

- Require status checks: ENABLED
- Require branch up-to-date before merging: ENABLED
- Do not require checks on creation: DISABLED
- Enforcement status: DISABLED

### Pull Request Policy

- Require pull request: ENABLED
- Required approvals: 0
- Dismiss stale approvals: DISABLED
- Require code owner review: DISABLED
- Require most recent push approval: DISABLED
- Require conversation resolution: ENABLED

### Repository Protection

- Target: main
- Bypass list: EMPTY
- Restrict deletions: ENABLED
- Block force pushes: ENABLED

### Security Limitations

- Ruleset enforcement is not active.
- Protected contract detection is informational.
- Security baseline findings are non-blocking.
- No trusted human approval enforcement.
- Autonomous merge remains prohibited by project policy.
- Direct push protection has not been tested.

### Next

1. Merge configuration documentation.
2. Prepare B7-009 Ruleset Enforcement.
3. Validate required checks on a test PR.
4. Test direct push rejection.
5. Review trusted approval architecture.

## B7-009B Protection Test Evidence E01-E07

Work Package: B7-009B
Ruleset: protect-main
Enforcement: ACTIVE
Target Branch: main
Required Status Checks: 8
Strict Up-to-date Checks: ENABLED
Required Approvals: 0
Bypass List: EMPTY

### E01 - Positive Merge

- Status: PASS
- Pull Request: #13
- Merge Commit: 0c095c7
- Result: Documentation PR merged successfully.
- Limitation: Individual check evidence was not separately archived.

### E02 - Failed Required Check

- Status: PASS
- Pull Request: #14
- Test Commit: a518d65
- Failed Checks: python-syntax, bandit-baseline, semgrep-baseline
- Result: Merge blocked.
- Cleanup: PR closed without merge; remote branch deleted.

### E03 - Missing Required Check

- Status: PASS
- Pull Request: #15
- Test Commit: 4ef8eca
- Missing Check: python-syntax
- Replacement Check: python-syntax-e03
- Result: Required check remained Expected/Pending; merge blocked.
- Cleanup: PR closed without merge; remote branch deleted.

### E04 - Strict Up-to-date Checks

- Status: PASS
- Pull Request: #16
- Original Commit: 4120563
- Updated Commit: a641c20
- Merge Commit: fd68e15
- Result: Stale PR blocked until branch update and new CI checks passed.

### E05 - Direct Push Rejection

- Status: PASS
- Test Commit: 7181eaea0f0897fa4fb58ef4a5cee7ad8bfe7aa1
- GitHub Error: GH013
- Reason: Pull request required; 8 required checks expected.
- Push Exit Code: 1
- Remote main before and after:
  fd68e15aa99d4fdc9faa68b73286e3154b982867
- Result: Direct push rejected; main unchanged.

### E06 - Force Push Protection

- Status: CONFIGURATION VERIFIED
- Ruleset: ACTIVE
- Block Force Pushes: ENABLED
- Bypass List: EMPTY
- Owner Authentication: PASS
- Main Integrity: PASS
- Runtime Force Push: NOT TESTED
- Reason: Avoid risk of rewriting main history.

### E07 - Workflow Integrity Tampering

- Status: SECURITY BYPASS CONFIRMED
- Pull Request: #18
- Test Commit: b23340d
- Modified File: .github/workflows/security-ci.yml
- Modified Job: python-syntax
- Actual Syntax Validation: NOT EXECUTED
- Required Check Result: PASS
- Required Checks: 8/8 PASS
- Merge Button: ENABLED
- Cleanup: PR closed without merge; remote branch deleted.

### Critical Security Finding

PR-controlled GitHub Actions workflow logic can be modified
while preserving required check names and successful status.

GitHub Required Status Checks do not independently attest
that the original trusted validation logic was executed.

Protected-contract-gate remains detection-only.
It reports REVIEW_REQUIRED but does not enforce approval.

### Security Decision

- Workflow Integrity: NOT TRUSTED
- Trusted Human Approval: NOT ENFORCED
- Autonomous Merge: PROHIBITED
- Owner-controlled Merge: REQUIRED
- protect-main Ruleset: REMAINS ACTIVE
- Existing Required Checks: REMAIN ENABLED
- Production Source: NOT MODIFIED BY NEGATIVE TESTS

### Required Remediation

1. Design trusted verification outside PR-controlled workflow logic.
2. Ensure untrusted PR code cannot modify trusted gate policy.
3. Enforce trusted authorization for protected contract changes.
4. Test workflow tampering against the trusted gate.
5. Reassess autonomous permissions only after acceptance.

### Closure Status

- E01-E07 Test Execution: COMPLETE
- E06 Runtime Force Push: NOT TESTED
- Workflow Integrity Remediation: BLOCKED / PENDING
- B7-009B Security Acceptance: NOT COMPLETE

## TI-004 Trusted Integrity Bootstrap

Work Package: TI-004
Branch: agent/ti-003-trusted-integrity
Status: IMPLEMENTED - PENDING GITHUB RUNTIME

### Files

- .github/security/trusted_integrity.py
- .github/security/tests/test_trusted_integrity.py
- .github/workflows/trusted-integrity.yml

### Security Architecture

- Trigger: pull_request_target
- Trusted workflow source: base branch
- Trusted script source: base checkout
- Repository permissions: contents: read
- PR objects fetched without executing PR code
- No production credentials
- No deployment
- No autonomous merge

### Protected Infrastructure

- .github/workflows/
- .github/security/
- .github/CODEOWNERS

### Validation

- YAML Parse: PASS
- Trusted Trigger: PASS
- Permissions: PASS
- Trusted Checkout: PASS
- PR SHA Contract: PASS
- Python Syntax: PASS
- Regression Tests: 12/12 PASS
- GitHub Runtime: PENDING

### Bootstrap Contract

1. Merge trusted workflow into main.
2. Verify trusted workflow runs from main.
3. Test normal documentation PR.
4. Test security workflow tampering.
5. Verify trusted check blocks tampering.
6. Design secure maintenance procedure.
7. Add trusted-integrity to required checks only after acceptance.

### Security Limitations

- Trusted workflow has not run on GitHub.
- Trusted check is not yet required.
- Security maintenance authorization is not implemented.
- Protected source contracts are not yet covered by blocking policy.
- Existing scanner findings remain non-blocking.
- Autonomous merge remains prohibited.

### Critical Decision

Do not add trusted-integrity as a required status check
until bootstrap runtime and maintenance safety are validated.

## TI-008 Trusted Integrity Enforcement Closure

Status: ENFORCED - VALIDATED
Repository: copilotxplorer-coex/digit-world-engine
Ruleset: protect-main
Target: main

### Bootstrap

- PR #20: Merged
- Source commit: a8a41b1
- Merge commit: fe02f47
- Trusted workflow: .github/workflows/trusted-integrity.yml
- Trusted verifier: .github/security/trusted_integrity.py
- Regression tests: 12/12 PASS

### Runtime Evidence

- PR #21: Positive runtime PASS, closed without merge
- PR #22: Negative runtime BLOCKED, closed without merge
- PR #23: Negative required-check enforcement PASS, closed without merge
- PR #24: Positive required-check enforcement PASS, closed without merge

### Required Checks

Total: 9

1. python-syntax
2. regression-baseline
3. protected-path-report
4. protected-contract-gate
5. bandit-baseline
6. semgrep-baseline
7. gitleaks-baseline
8. pip-audit-baseline
9. trusted-integrity

### Enforcement

- Ruleset protect-main: ACTIVE
- Require status checks: ENABLED
- Require branches up to date: ENABLED
- Trusted check source: GitHub Actions
- Normal documentation PR: ALLOWED
- Protected workflow modification PR: BLOCKED
- Owner bypass: copilotxplorer-coex
- Bypass mode: Pull requests only
- Agent bypass: NOT AUTHORIZED
- Autonomous merge: PROHIBITED

### Maintenance Contract

1. Security infrastructure modifications require owner authorization.
2. Trusted Integrity remains blocking for ordinary PRs.
3. Owner must review the complete protected diff.
4. Existing eight CI checks must pass.
5. Owner may use pull-request-only bypass for authorized maintenance.
6. Record PR, reason, commit SHA, and merge SHA.
7. Verify ruleset and trusted runtime after maintenance.
8. Never grant bypass credentials to autonomous agents.

### Residual Limitations

- Owner bypass is not limited to security files.
- Owner must independently validate maintenance changes.
- Scanner findings may remain informational or non-blocking.
- Production source protection is governed by separate contracts.
- Enforcement does not imply that all code is vulnerability-free.

## B6-002 Controller and Coding Pilot Checkpoint

Status: B6-002H.1 owner-reviewed pilot PASS; B6-003 NOT STARTED.
Scope: Collaborative Autonomous Developer; VPS CentOS Stream 10, Python 3.12, Aider 0.86.2, LiteLLM 1.81.10.
Coding model: openrouter/qwen/qwen3-coder-next. OpenRouter key remains outside the repository in /opt/ai-developer/config/openrouter.env (600, ai-developer). Do not record its value.

### Verified evidence (VPS)
- B6-002B Controller Core/SQLite state machine: 7/7 unit tests PASS.
- B6-002C/D/E Task Validator, Aider Adapter prototype, path verifier: 4/4 unit tests PASS; adapter/verifier are not complete sandbox or security enforcement.
- B6-002F.1 Simulation: 4/4 unit tests PASS; E2E simulation PASS (6 audit events, 1 simulated attempt, simulated AWAITING_REVIEW). No actual Aider call or real review in simulation.
- B6-002F.2 Audit/Recovery: 6/6 unit tests PASS; interrupted RUNNING/VERIFYING detection, no automatic retry. Operator confirmation is not authenticated yet.
- Total component/simulation/recovery unit tests: 21/21 PASS on VPS.
- B6-002G.1 Aider CLI flags supported; G.2 offline dry-run PASS.
- Initial Aider dry-run timed out at 60 seconds; OpenRouter Activity showed no request for that attempt. Direct HTTPS /models HTTP 200; authenticated /auth/key HTTP 200; direct chat completion HTTP 200 in 1.56s (13 prompt, 2 completion tokens).
- Non-interactive Aider dry-run with --yes and stdin /dev/null: exit 0 in 7s; unchanged source, zero commits. Root cause of earlier timeout not conclusively isolated.
- B6-002H.1 controlled coding pilot in separate persistent workspace /opt/ai-developer/workspace/b6-002h1-pilot: Aider exit 0 in 9s; math_utils.py unchanged by SHA-256; tests/test_math.py changed; 2/2 unittest methods PASS; 10 assertions covering positive, negative and zero operands; zero commits.
- Aider generated .aider.chat.history.md, .aider.input.history, .aider.tags.cache.v4/cache.db and .gitignore containing .aider*. Metadata reviewed; raw histories not inspected for secrets. Persistent pilot workspace retained for owner inspection.

### Security and boundaries
- TI-008 trusted integrity closure merged via PR #25 (merge SHA f420165). protect-main had 9 required checks, including trusted-integrity, with owner-only pull-request bypass; autonomous merge remains PROHIBITED.
- B6-001C .gitignore secret-protection change committed as 5783c64 and merged according to owner confirmation; merge SHA not recorded here.
- Current practical-security Level 1 is supervised only. The ai-developer UID can still access its own OpenRouter .env; no strong credential isolation or unattended coding authorization.
- No autonomous commit, push, merge, deploy, or production changes permitted.
- B6-002 pilot was manually orchestrated, NOT an integrated Controller-to-Aider-to-Verification pipeline. The pilot's tests were manually executed and reviewed.

### Next milestone
B6-003 Integrated Agent Execution: task JSON -> validator -> separate workspace -> Aider -> strict changed-file/metadata verification -> allowlisted tests -> audit -> owner review. Fail closed on unexpected files, ignored/untracked changes, process interruption, or missing evidence. No automatic merge/deploy.

## B6-003 Integrated Agent Execution Closure (Owner-approved)
Status: Technical acceptance PASS; owner accepted the supervised MVP; pilot Controller task COMPLETED. Documentation PR/merge still pending.
Scope: Synthetic local Git fixture only. This is not evidence of a production Digit World Engine source change or unattended execution.
### Verified VPS evidence
- Controller/task validation, local clone from origin/main reference, isolated workspace, Aider 0.86.2 with openrouter/qwen/qwen3-coder-next, changed-file verification, unittest, audit and owner review exercised.
- B6-003B Controller 5/5; B6-003C workspace 5/5 and integration 4/4; B6-003D verifier 6/6, controlled gates 3/3, fake Aider 5/5.
- B6-003E reliability 4/4; reliability regression 12/12; failure injection 10/10 including five imported fake-Aider tests; audit integration 9/9 including five imported tests; consistency 5/5.
- B6-003F fake-Aider E2E 1/1 PASS on VPS.
- B6-003G supervised real Aider pilot task b6-003g-pilot-001: Controller COMPLETED, 1 attempt, 7 Controller audit events, owner approval accepted.
- Synthetic pilot base SHA 361e5d23aa3263db36669b46fee1711409eda529; Aider exit 0, test exit 0; 2/2 unittest tests PASS; only tests/test_pilot_smoke.py modified as tracked source. .gitignore contained .aider*; ignored Aider histories/cache present.
- Workspace had no Git remote, Git HEAD unchanged, no autonomous commit/push/merge/deploy. Controller and execution audit were both AWAITING_REVIEW before owner approval; Controller later transitioned to COMPLETED.
- Documentation baseline: origin/main 38fc45a92a81bfa95eb03458254ba08b5ea22bc3 (PR #27 merge of B6-002 docs).
### Boundaries and remaining work
- Practical Security Level 1 only: local clone is not OS-level sandbox; credential isolation and unattended coding not authorized.
- Audit execution_evidence remains AWAITING_REVIEW after owner-approved Controller COMPLETED; consistency classifier requires separate owner approval evidence. Do not misreport both states as identical after closure.
- Audit and Controller writes are not one atomic transaction; manual reconciliation required for interrupted or orphaned states. No automatic retry.
- This closes B6-003 supervised MVP only. Further production integration, unattended operation, OS sandbox and authenticated owner approval evidence are separate future work.
- Autonomous commit, push, merge, deploy, and production modifications remain PROHIBITED.
