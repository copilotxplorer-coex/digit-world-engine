# Collaborative Autonomous Developer - TODO / Delivery Tracker

Updated: 2026-12-17 (Asia/Bangkok)
Legend: `[x]` verified complete; `[ ]` pending; `[~]` implemented/claimed but needs verification. `BLOCKED` means do not start. This is a project-management tracker, not proof of enforced controls.

## Current priority: B7 - Secure GitHub development pipeline
- [x] B7-001 Inspect repository and draft `protect-main` ruleset (created, configured, enforcement DISABLED).
- [x] B7-002 CODEOWNERS v0.1; merged PR #1 (`04f8d5c` shown in screenshot).
- [~] B7-003 CI Foundation v0.1.2: 3 checks PASS on PR #2 and user reports merge. Verify merged main SHA and workflow presence. Existing checks: `python-syntax`, `regression-baseline`, `protected-path-report` (report only).
- [~] B7-004 Bandit/Semgrep baseline workflow prepared (`.github/workflows/security-sast.yml`); pending PR, CI execution, report review and merge. Findings non-blocking in baseline; scanner errors fail. Later enforce new HIGH findings, pin exact Semgrep version and protect config.
- [ ] B7-005 Add Gitleaks/secret scanning; no secret exposure in CI output.
- [ ] B7-006 Add dependency audit (pip-audit) with documented dependency manifest and baseline.
- [ ] B7-007 Replace informational protected-path report with trusted policy/contract gate, enforce required approvals on protected changes and commit SHA.
- [ ] B7-008 Configure required GitHub status checks and Code Owners review after verified jobs are present on main; account for solo-owner review limitations.
- [ ] B7-009 Activate `protect-main` enforcement; verify effective rules and bypass list; never assume disabled rules protect main.
- [ ] B7-010 Safe negative tests: direct main push denied, CI failure blocks merge, new commit invalidates review, protected contract change blocked.
- [ ] B7-011 Release artifact integrity/provenance and independent deploy approval (later milestone).

## B1 - Database foundation
- [ ] B1-001 Models, constraints, migrations for platform-only SQLite DB.
- [ ] B1-002 Transactions, audit and outbox, backup/restore.
- [ ] B1-003 Read-only staged import of `ProjectMainProgression.md` with conflict reconciliation; `NODE-002C.2` must remain BLOCKED.

## B2 - Authentication and RBAC
- [ ] B2-001 Discord OAuth2 and secure sessions.
- [ ] B2-002 OWNER/MAINTAINER/DEVELOPER/AI_AGENT permissions; CSRF, rate limits, revocation, audit.

## B3 - Collaborative tasks and reservations
- [ ] B3-001 Task CRUD, types including CONTENT, dependencies and admission gate.
- [ ] B3-002 State machine and atomic reservations, path conflicts, leases and takeover.
- [ ] B3-003 Versioned events and controlled Progression synchronization.

## B4 - Web dashboard
- [ ] B4-001 Responsive Overview, Task Board, Developers and Audit.
- [ ] B4-002 Agent status and Owner Review Queue, SSE reconnect.

## B5 - Questions, approvals and Discord
- [ ] B5-001 Questions and version/hash-bound approvals; no implicit approval.
- [ ] B5-002 Discord webhook/bot, identity mapping and durable notification outbox.

## B6 - Agent orchestrator
- [ ] B6-001 Trusted controller separate from untrusted coding worker; remove API key access from worker.
- [ ] B6-002 Agent task selection, reservations, reporting, budgets, bounded retries and checkpoints.
- [ ] B6-003 Isolated coding/CI execution, commit/push/PR via least-privilege identity, recovery fail-closed.
- [ ] B6-004 Multi-agent-ready identities/workspaces, but MVP concurrency = 1.

## B8 - Acceptance
- [ ] B8-001 End-to-end human + AI collaboration and RBAC tests.
- [ ] B8-002 Security-negative tests and secret/production isolation tests.
- [ ] B8-003 Crash recovery, Discord/GitHub outage and budget-stop tests.

## B9 - Controlled rollout
- [ ] B9-001 L0 read-only task analysis.
- [ ] B9-002 L1 reservation and reporting.
- [ ] B9-003 L2 isolated coding + CI.
- [ ] B9-004 L3 commit/push/PR and L4 continuous tasks, only after all gates. No auto-merge/deploy.

## Open blockers / important decisions
- `NODE-002C.2`: Backlog BLOCKED vs Active Work READY; fail closed until owner reconciles.
- GitHub `protect-main` not yet verified ACTIVE; no enforced required checks.
- `ai-developer` currently reads OpenRouter secret file. Must isolate credentials before shell execution.
- Root Git SSH used for manual bootstrap; create scoped agent GitHub credential later, not root key reuse.
- Only one human Owner currently. Independent review for Owner-authored or CRITICAL PRs cannot be silently replaced by AI.
- No direct production modifications or test runs.

## Mandatory completion protocol (each future task)
1. Verify scope, contract, branch and reservation; perform work in isolated branch.
2. Run required tests/scans and preserve evidence with commit SHA.
3. Update checkboxes and blockers here; update `Memory.md` with exact progress, decisions and next action.
4. Commit documentation updates alongside task changes when possible; push branch, open PR, review and merge under rules.
5. Mark DONE only after acceptance/merge evidence; if blocked, record why and the question/approval needed.

- [~] B7-004 Semgrep compatibility fix:
  setuptools==80.9.0 + semgrep==1.100.0.
  Awaiting GitHub Actions verification.

## B7-004 Finalization Tracking

- [x] Bandit scanner execution
- [x] Semgrep scanner execution
- [x] Python syntax verification
- [x] Regression baseline verification
- [x] Protected path reporting
- [x] Bandit findings classification
- [x] Semgrep findings summary
- [x] Record security baseline evidence
- [ ] Merge PR #4 into main
- [ ] Confirm merge commit and update project memory

### Security Follow-up

- [ ] Review five B310 production findings
- [ ] Review one B608 production finding
- [ ] Review 26 B608 test findings
- [ ] Implement fingerprint-based new-finding gate
- [ ] Enable security blocking only after validation

### Next Work Package

- [ ] B7-005 Secret Scanning

## B7-004 Closure Confirmed

- [x] B7-004 Security SAST Baseline
- [x] Bandit baseline established
- [x] Semgrep baseline established
- [x] Security findings documented
- [x] PR #4 merged
- [x] Final closure recorded

### Next

- [ ] B7-005 Secret Scanning

## B7-005 Secret Scanning Tracking

- [x] Prepare development branch
- [x] Inspect existing CI
- [x] Create Gitleaks workflow
- [x] Validate YAML and permissions
- [ ] Commit and push
- [ ] GitHub Actions runtime validation
- [ ] Review secret findings safely
- [ ] Record baseline evidence
- [ ] Merge PR
- [ ] Final closure documentation

## B7-005 Baseline Acceptance

- [x] Gitleaks workflow implemented
- [x] YAML validation passed
- [x] GitHub Actions runtime passed
- [x] Git history scan completed
- [x] Secret findings: 0
- [x] Raw findings protected
- [x] Temporary reports cleaned
- [ ] Commit final baseline evidence
- [ ] Merge PR
- [ ] Record merge SHA
- [ ] Close B7-005

### Next

- [ ] B7-006 Dependency Audit

## B7-005 Closure Confirmed

- [x] B7-005 Secret Scanning
- [x] Gitleaks baseline established
- [x] GitHub Actions runtime validated
- [x] Zero findings recorded
- [x] PR #6 merged
- [x] Merge evidence recorded

### Next

- [ ] B7-006 Dependency Audit

## B7-006 Dependency Audit Tracking

- [x] Prepare development branch
- [x] Inspect dependency manifests
- [x] Define application audit scope
- [x] Verify manifest SHA-256
- [x] Create pip-audit workflow
- [x] Enable transitive dependency resolution
- [x] Validate YAML and permissions
- [ ] Commit and push workflow
- [ ] Validate GitHub Actions runtime
- [ ] Review dependency vulnerabilities
- [ ] Record baseline evidence
- [ ] Merge PR
- [ ] Record merge SHA
- [ ] Close B7-006

### Follow-up

- [ ] Audit CI tooling dependencies separately
- [ ] Evaluate reproducible dependency locking
- [ ] Implement new-vulnerability blocking policy

### Next Work Package

- [ ] B7-007 Protected Contract Gate

## B7-006 Baseline Acceptance

- [x] Dependency audit workflow implemented
- [x] YAML validation passed
- [x] GitHub Actions runtime passed
- [x] Dependency resolution completed
- [x] Nine packages audited
- [x] Known vulnerabilities: 0
- [x] JSON report validated
- [x] Report artifact uploaded
- [ ] Commit final baseline evidence
- [ ] Merge PR
- [ ] Record merge SHA
- [ ] Close B7-006

### Next

- [ ] B7-007 Protected Contract Gate

## B7-006 Closure Confirmed

- [x] B7-006 Dependency Audit
- [x] pip-audit baseline established
- [x] Nine packages audited
- [x] Zero known vulnerabilities recorded
- [x] PR #8 merged
- [x] Merge evidence recorded

### Next

- [ ] B7-007 Protected Contract Gate

## B7-007 Protected Contract Gate Tracking

- [x] Inspect CODEOWNERS and protected scope
- [x] Define protected path policy
- [x] Create detection script
- [x] Validate bootstrap scope
- [x] Test rename/delete detection
- [x] Test policy bypass detection
- [x] Test invalid policy fail-closed
- [x] Add permanent regression tests
- [x] Integrate tests into CI
- [x] Validate YAML and PR SHA contract
- [ ] Commit and push
- [ ] Validate GitHub Actions runtime
- [ ] Review trust-boundary limitations
- [ ] Merge detection foundation
- [ ] Record merge SHA
- [ ] Close B7-007 detection phase

### Enforcement Pending

- [ ] Trusted approval enforcement
- [ ] Required status checks
- [ ] Workflow bypass protection
- [ ] Enable GitHub Ruleset
- [ ] Test direct push rejection

### Next Work Package

- [ ] B7-008 Required Status Checks

## B7-007 Detection Foundation Closure

- [x] Protected path policy implemented
- [x] Detection script implemented
- [x] Regression tests 9/9 passed locally
- [x] CI workflow integration merged
- [x] PR #10 merged
- [x] Merge commit recorded
- [ ] Verify GitHub Actions runtime evidence
- [ ] Enable trusted approval enforcement
- [ ] Enforce required status checks
- [ ] Validate workflow bypass protection

### Next

- [ ] B7-008 Required Status Checks

## B7-008 Required Status Checks Tracking

- [x] Inspect existing security workflows
- [x] Verify eight CI job names
- [x] Inspect protect-main ruleset
- [x] Configure eight required checks
- [x] Select GitHub Actions as check source
- [x] Enable strict up-to-date checks
- [x] Configure solo owner review policy
- [x] Keep ruleset enforcement disabled
- [ ] Commit and push configuration evidence
- [ ] Merge documentation PR
- [ ] Record merge SHA
- [ ] Close B7-008

### Enforcement Pending

- [ ] B7-009 Activate protect-main
- [ ] Validate required checks block failing PR
- [ ] Validate protected contract approval policy
- [ ] B7-010 Test direct push rejection

## B7-009B Protection Test Tracking

### Completed Tests

- [x] E01 Positive Merge - PASS
- [x] E02 Failed Required Check - PASS
- [x] E03 Missing Required Check - PASS
- [x] E04 Strict Up-to-date Checks - PASS
- [x] E05 Direct Push Rejection - PASS
- [x] E06 Force Push Configuration - VERIFIED
- [x] E07 Workflow Tampering - BYPASS CONFIRMED
- [x] Close E07 PR #18 without merge
- [x] Delete E07 remote test branch

### Security Blockers

- [ ] BLOCKER: Trusted workflow integrity enforcement
- [ ] BLOCKER: Protected contract human authorization enforcement
- [ ] Prevent PR-controlled workflow logic from satisfying trusted gates
- [ ] Validate trusted gate against workflow tampering
- [ ] Confirm no autonomous merge privileges

### Remaining Evidence

- [ ] E06 Force Push runtime validation, only if safely feasible
- [ ] Archive final protection evidence
- [ ] Merge Memory.md and TODO.md evidence PR
- [ ] Record documentation merge SHA

### Next Work Package

- [ ] Design trusted security verification architecture
- [ ] Implement trusted workflow integrity protection
- [ ] Run negative tests before security acceptance

## TI-004 Trusted Integrity Tracking

### Completed

- [x] Define trusted integrity contract
- [x] Create trusted verification script
- [x] Run 12 isolated regression tests
- [x] Add permanent regression tests
- [x] Create trusted-integrity workflow
- [x] Validate YAML and permissions
- [x] Validate trusted checkout contract

### Pending

- [ ] Commit and push bootstrap implementation
- [ ] Verify existing eight required checks
- [ ] Merge bootstrap PR
- [ ] Record bootstrap merge SHA
- [ ] Test trusted workflow on GitHub
- [ ] Test normal documentation PR
- [ ] Retest E07 workflow tampering
- [ ] Design secure maintenance authorization
- [ ] Add trusted-integrity as required check
- [ ] Verify trusted enforcement

### Security Blockers

- [ ] Trusted workflow runtime not verified
- [ ] Security maintenance procedure not approved
- [ ] Protected contract human authorization not enforced

### Restrictions

- Autonomous merge: PROHIBITED
- protect-main: ACTIVE
- Existing eight required checks: ENABLED

## TI-008 Trusted Integrity Closure

### Completed

- [x] TI-003 Trusted integrity verifier
- [x] TI-003 Permanent regression tests: 12/12
- [x] TI-004 Trusted workflow bootstrap
- [x] TI-005A Positive runtime validation
- [x] TI-005B Negative runtime validation
- [x] TI-005 Cleanup
- [x] TI-006 Owner-controlled maintenance authorization
- [x] TI-007 Required checks: 9
- [x] TI-007 Negative enforcement validation
- [x] TI-007 Positive enforcement validation
- [x] TI-007 Test PR cleanup

### Final State

- Trusted Integrity Gate: ENFORCED
- protect-main: ACTIVE
- Required checks: 9
- Owner bypass: Pull requests only
- Autonomous merge: PROHIBITED

### Follow-up

- [ ] Merge TI-008 documentation PR after 9/9 checks pass
- [ ] Record TI-008 merge SHA
- [ ] Continue remaining security roadmap separately

## B6-002 Controller and Coding Pilot Checkpoint

- [x] B6-002A Controller contract/state-machine design v0.1
- [x] B6-002B Controller Core and SQLite state machine: VPS 7/7 tests
- [x] B6-002C/D/E validator, Aider adapter prototype, path verifier: VPS 4/4 tests
- [x] B6-002F.1 simulation: VPS 4/4 tests and E2E simulation PASS
- [x] B6-002F.2 audit/recovery prototype: VPS 6/6 tests
- [x] B6-002G CLI/offline/API/non-interactive dry-run diagnostics: successful non-interactive dry-run
- [x] B6-002H.1 owner-supervised coding pilot: Aider 9s; 2/2 unit tests; 10 assertions; protected source unchanged; 0 commits
- [ ] B6-003 Integrated Agent Execution: not started
- [ ] Integrate actual execution with state transitions and audit, not simulated states
- [ ] Strengthen verification of ignored/untracked files, Aider metadata, symlinks and protected paths
- [ ] Add authenticated owner review and robust process termination/recovery before unattended mode
- [ ] Confirm current GitHub ruleset still has 9 required checks before any integration PR
- [ ] Keep autonomous merge, deploy and production modification disabled

## B6-003 Integrated Agent Execution Closure (Owner-approved)
- [x] B6-003B Integrated Controller and SQLite state machine: VPS 5/5.
- [x] B6-003C Workspace Manager 5/5 and Controller integration 4/4.
- [x] B6-003D Verification Hardening 6/6; controlled safety 3/3; fake Aider integration 5/5.
- [x] B6-003E Reliability 4/4, regression 12/12, failure injection 10/10 (five imported), audit 9/9 (five imported), consistency 5/5.
- [x] B6-003F Synthetic fake-Aider E2E 1/1 PASS.
- [x] B6-003G Real Aider supervised synthetic pilot: 1 attempt; 2/2 unittest PASS; Controller COMPLETED after explicit owner approval; 7 audit events.
- [x] Confirm only test fixture source changed; Git HEAD unchanged; no remote, commit, push, merge or deploy.
- [ ] Documentation PR: verify 9/9 required checks and trusted-integrity; owner merge only.
- [ ] Future separate scope: authenticated owner approval evidence, audit/controller reconciliation, stronger OS and credential isolation before unattended coding.
- [ ] Autonomous commit/push/merge/deploy and production modifications remain prohibited.
