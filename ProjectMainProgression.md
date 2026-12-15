# Digit World Engine: Project Main Progression

> Canonical handoff document for starting a new session, coordinating multiple developers, tracking the backlog, and recording every completed project update.
>
> **Last updated:** 2026-12-15
> **Primary branch:** `main`  
> **Repository:** `copilotxplorer-coex/digit-world-engine`  
> **Latest confirmed commit:** `48fb1ca` (confirmed HEAD before Node Selection commit)

---

## Document Workflow

1. Read **Section 5: Active Work** before modifying any file.
2. Select one task from **Section 2** and register the owner, start time, estimated duration, reservation expiry, affected files, and required test gates.
3. Do not edit production files manually. Use a `.py` patch that validates source fingerprints, creates backups, compiles changed files, runs focused tests, and rolls back on failure.
4. After tests, commit, and push succeed:
   - Mark the task as `DONE`.
   - Add an entry to **Section 4: Update History**.
   - Close or remove the corresponding entry in **Section 5**.
   - Update the latest commit and date at the top of this document.
5. Never use `git add .`. Stage only the files belonging to the current Work ID.
6. Let deployment automation update the VPS from Git. Do not patch production directly on the VPS.

---

# Section 1: Project Description

## 1.1 Overview

**Digit World Engine** is an online digital-world game engine intended to support CLI/TUI, 2D, and 3D clients. The Server and authorized Nodes are authoritative for gameplay, movement, combat, inventory, resources, character status, and Map state.

Core engineering principles:

- The Central Server stores critical records and commits permanent results.
- Nodes process gameplay only for the areas covered by their current authority.
- Clients submit intent and render results. Clients do not decide authoritative gameplay outcomes.
- Gameplay state and visual presentation contracts remain independent of client assets.
- Retrying the same operation must return the same result and must not apply the operation twice.
- Schema changes require migration, database backup, regression tests, and rollback protection.
- Development proceeds one scoped step at a time after inspecting the current source. API names and source structures must never be guessed.

## 1.2 Implemented Systems

### Authentication and Sessions

- Login Key authentication.
- Migration path from legacy password access to Login Keys.
- Server-owned session and logout countdown.
- Request receipts and command idempotency.

### Gameplay

- Server/Node-authoritative movement.
- Movement bounds derived from the current Map dimensions.
- Combat, block, dodge, stamina, and equipment systems.
- Harvesting, resource depletion, persistent respawn state, and resource reservation.
- Inventory, ground drops, and pickup by `drop_id`.
- Build, dismantle, and job workflows.
- Digit Soul and Worker Reward systems.

### Character

- `appearance_id` for client-side sprite/model selection.
- Visual contract fields: `state`, `facing`, `form`, and `appearance_id`.
- Primary character attributes:
  - `intelligence`
  - `constitution`
  - `agility`
  - `precision`
- Primary attributes start at 10 and are constrained to the safety range 1–1000.
- The CLI menu displays all four primary attributes.

### Map

- Schema version 8.
- Persistent random eight-digit Initial Map ID.
- Standard Map dimensions of 512 × 512 using centered local coordinates.
- Valid movement range: `-256 < x < 256` and `-256 < y < 256`.
- Persistent `template_id`, `asset_set_id`, `map_seed`, `visual_seed`, and `generation_version`.
- Four directional Warp records, with no more than one Warp per direction.
- Map Query Isolation for players, objects, drops, resources, social queries, and Read Worker snapshots.
- CLI Header displays the actual Map ID.
- CLI `Map Info` menu displays read-only Map and Warp metadata.
- Authoritative Warp Proximity Read Contract.

## 1.3 Approved Map Concept

- The world is an unbounded four-direction grid of Maps.
- A Map ID is a random eight-digit numeric string stored as `TEXT`.
- World coordinates identify a Map. Local coordinates identify positions inside that Map.
- Standard dimensions are 512 × 512, centered at `(0,0)`.
- Maps connect only through dedicated Warp Points. Reaching an arbitrary edge position must not change Maps.
- Initial Warp layout:
  - North activation `(0,248)`, arrival `(0,232)`
  - East activation `(248,0)`, arrival `(232,0)`
  - South activation `(0,-248)`, arrival `(0,-232)`
  - West activation `(-248,0)`, arrival `(-232,0)`
  - Activation radius: `3`
- Warp use requires an explicit player action. Entering the radius must not automatically trigger movement.
- Entering an existing Map is free.
- Digit Soul is charged only when opening a previously undiscovered Map.
- A new player must spawn in an existing eligible Map within a Manhattan distance of 10 Maps from an Active Map. Account creation must never generate a free Map.
- New Map content is deterministic from the world seed, coordinates, template, and generation version.
- After generation is committed, the SQL layout becomes the source of truth.
- The MVP uses `starter_field_v1`; additional biomes and templates are later content work.

## 1.4 Current Limitations

- No `use_warp` action.
- No second Map created through gameplay.
- No Map expansion quote/confirmation workflow.
- No Digit Soul charge for opening a new Map.
- No production Map handoff implementation.
- No new-player Map selection within the approved 10-Map radius.
- No city zoning, spatial-cell partitioning, or deterministic Map content generator.
- Client prediction and reconciliation remain deferred to a future client-development phase.

---

# Section 2: TODO List

## 2.1 Completed

| ID | Status | Work | Evidence / Commit |
|---|---|---|---|
| AUTH-001 | DONE | Login Key authentication foundation | Implemented before this session |
| STARTER-001 | DONE | Combat cancels an active Harvest | Smoke tests passed |
| STARTER-002 | DONE | Depleted resource state survives restart | Smoke tests passed |
| STARTER-003 | DONE | Harvest output becomes a ground drop when the bag is full | Smoke tests passed |
| STARTER-004 | DONE | Pickup uses `drop_id` | Smoke tests passed |
| VISUAL-001 | DONE | `look` exposes actor `state` and `facing` | `5e3187a` |
| WORKER-001 | DONE | Read Worker parity for state, facing, and resources | `93d6b6c` |
| APPEAR-001 | DONE | Schema v5 adds `appearance_id` | `51cba2e` |
| APPEAR-002 | DONE | `me`, Central `look`, and Worker `look` expose `appearance_id` | `6ff9414` |
| STATUS-001 | DONE | Schema v6 adds `character_stats` and `character_stat_awards` | `ede2f60` |
| STATUS-002 | DONE | CLI menu displays Character Status | `aba7c18` |
| MAP-001 | DONE | Schema v7 adds `maps`, `map_warps`, Initial Map, and entity ownership | `9cc84e3` |
| MAP-002 | DONE | Map Read Contract and CLI Header use the actual Map ID | `faafe4f` |
| MAP-003 | DONE | Read-only CLI `Map Info` menu | `c4eedef` |
| MAP-004 | DONE | Map Query Isolation across Central, Social, Resources, and Read Worker | `8a5abe0` |
| MAP-005 | DONE | Centered Map Movement Bounds | `5ba7138` |
| MAP-006 | DONE | Warp Proximity Read Contract | `db18c42` |

## 2.2 Pending Work

### Priority: Map and Warp

| ID | Status | Work | Dependency | Scope / Constraint |
|---|---|---|---|---|
| MAP-007 | DONE | Read-only CLI Warp Prompt | MAP-006 | Shows a nearby Warp once per radius entry; does not move the player |
| MAP-008 | DONE | Read-only destination resolution | MAP-007 | Reports an existing destination Map or `Undiscovered` without changing world state |
| MAP-009 | DONE | Expansion quote contract | MAP-008 | Returns a deterministic read-only Digit Soul quote without charging it |
| MAP-010 | DONE | Expansion operation schema and state machine | MAP-009 | Persistent idempotent operations with validated lifecycle transitions and conflict detection |
| MAP-011 | DONE | Atomic Map creation, Warp creation, and Digit Soul charge | MAP-010 | Map, four Warps, payment, and operation commit atomically with rollback protection |
| MAP-012 | DONE | `use_warp` for an existing destination Map | MAP-011 | Prepares an idempotent existing-destination handoff contract after authoritative revalidation |
| MAP-013 | DONE | Map handoff integration | MAP-012 | Commits destination ownership and arrival coordinates exactly once with atomic rollback |
| MAP-014 | DONE | Warp exit-to-rearm debounce | MAP-013 | Disarms Warp use on arrival and rearms only after leaving the arrival radius |
| MAP-015 | DONE | New-player spawn within 10 Maps of an Active Map | MAP-014 | Assigns new players to deterministic existing eligible Maps without creating a free Map |
| MAP-016 | DONE | Map dormancy and activation contract | MAP-015 | Enforces Central-authoritative READY, DORMANT, and SUSPENDED transitions with safety gates |

### Map Content and Cities

| ID | Status | Work | Dependency | Scope / Constraint |
|---|---|---|---|---|
| CONTENT-001 | DONE | Deterministic Map generator v1 | MAP-016 | Produces reproducible read-only candidates with reserved safety areas |
| CONTENT-002 | DONE | Per-Map resource layout | CONTENT-001 | Commits deterministic resource nodes atomically while preserving SQL runtime state on retry |
| CONTENT-003 | DONE | Semantic asset-manifest contract | CONTENT-002 | Exposes deterministic client-independent terrain, lighting, ambient, and material profiles |
| CONTENT-004 | DONE | Decorative vs gameplay asset separation | CONTENT-003 | Decorative content remains outside authoritative gameplay SQL and collision rules |
| CITY-001 | DONE | 32 × 32 spatial cells | MAP-011 | Internal-only 16 × 16 grid, 256 cells per Map; 23 focused tests passed |
| CITY-002 | DONE | Build zoning masks | CITY-001 | Internal-only deterministic BUILDABLE, ROAD, WARP, ARRIVAL, SPAWN, and LANDMARK zoning masks |
| CITY-003 | DONE | Main roads and reserved City Center | CITY-002 | Exact 64 by 64 City Center, four 12-unit roads, and deterministic reserved-cell lookup |
| CITY-004 | TODO | Resource respawn occupancy check | CITY-002 | Foundation implemented; enforcement remains blocked until NODE-003 authoritative collision geometry is available |
| CITY-004A | DONE | Resource respawn occupancy foundation | CITY-003 | Read-only CLEAR/OCCUPIED/UNKNOWN; 19 focused and 55 regression tests passed |
| CITY-004B | BLOCKED | Resource respawn occupancy enforcement | CITY-004A, NODE-003 | Requires authoritative player, object, and resource collision geometry; do not enable respawn blocking |
| CITY-005 | TODO | Multi-Map cities and district metadata | MAP-013 | Core/residential/industrial/farmland districts |

### Character Status

| ID | Status | Work | Dependency | Scope / Constraint |
|---|---|---|---|---|
| STATUS-003 | TODO | Atomic server-owned award helper | STATUS-001 | Receipt and increment in one transaction |
| STATUS-004 | TODO | First primary-attribute condition | STATUS-003 | One condition at a time; no client-selected awards |
| STATUS-005 | TODO | Constitution-derived maximum HP | STATUS-004 | Update initialization, reset, and healing clamp together |
| STATUS-006 | TODO | Agility-derived stamina and regeneration | STATUS-004 | Do not change movement speed yet |
| STATUS-007 | TODO | Precision and Intelligence effects | STATUS-004 | Separate balancing tasks |

### Server and Nodes

| ID | Status | Work | Dependency | Scope / Constraint |
|---|---|---|---|---|
| NODE-001 | TODO | Map authority lease | MAP-013 | Lease storage foundation tested; trusted issuance, renewal, revocation and NODE-002 fencing remain pending |
| NODE-001A | DONE | Map authority lease storage foundation | NODE-001 | Central-only immutable lease record, validation and read-only readiness; 19 focused / 160 regression tests passed |
| NODE-001B | DONE | Trusted Map authority lifecycle and lease enforcement | NODE-001A, NODE-002 | Read-only lease identity/time validation, fail-closed without NODE-002 fencing; 14 focused and 160 regression tests passed |
| NODE-002 | TODO | Region Epoch and authority version in Map operations | NODE-001 | Immutable epoch/authority-version storage tested; stale-authority rejection and gameplay integration remain pending |
| NODE-SEL-001 | DONE | Balanced Latency node candidate selection foundation | NODE-001, NODE-002 | Pure candidate ranking; hard eligibility/capacity/reliability gates, minimax player RTT, deterministic ties; 18 focused and 91 combined regression tests passed |
| NODE-SEL-002 | TODO | Central Node assignment integration | NODE-SEL-001, NODE-001, NODE-002 | Trusted RTT/capacity/reliability evidence, selection stability, Central assignment and safe authority handoff; no automatic promotion |
| NODE-002A | DONE | Immutable Map epoch and authority-version storage | NODE-001B | Central-only, Map-scoped record v1; 18 focused and 178 regression tests passed |
| NODE-002B | DONE | Stale authority and expired lease rejection | NODE-002A | Read-only stale Node, lease, epoch and authority-version rejection; 22 focused and 200 regression tests passed; no gameplay grant |
| NODE-002C | TODO | Gameplay authority and epoch transition integration | NODE-002B | Read-only current-head prerequisite implemented; trusted Central head, epoch transition and atomic gameplay commit fencing remain pending |
| NODE-002C.1 | DONE | Read-only gameplay current-head prerequisite validation | NODE-002B | Validates stored lease/epoch identity and time; never grants gameplay authority |
| NODE-002C.2 | BLOCKED | Trusted current-head, epoch transition and atomic gameplay commit fencing | NODE-002C.1, NODE-001, NODE-002 | Requires Central-owned conditional current head and commit-time revalidation |
| NODE-003 | TODO | Collision and terrain movement validation | CONTENT-001 | 2.5D foundation tested; production movement integration and authoritative terrain/entity definitions still pending |
| NODE-003A | DONE | 2.5D terrain and collision foundation | NODE-003 | Pure heightfield query, circle geometry, swept path validation; 14 focused and 92 regression tests passed |
| NODE-003B | TODO | Authoritative terrain and movement integration | NODE-003A | Terrain storage tested; authoritative collision definitions and production movement integration remain pending |
| NODE-003B.1 | DONE | Authoritative per-Map terrain storage | NODE-003A | Central-only, persistent, idempotent terrain contracts; 11 focused and 61 regression tests passed |
| NODE-003B.2 | DONE | Authoritative collision definitions | NODE-003B.1 | Central-authoritative versioned circle definitions for player, object, and resource; 12 focused and 92 regression tests passed |
| NODE-003B.3 | TODO | Production movement integration | NODE-003B.2 | Shared validator passed; Runtime and Local movement enforcement remain pending authoritative data readiness |
| NODE-003B.3A | DONE | Shared authoritative movement validator | NODE-003B.2 | Read-only terrain, collision and rules validation; 9 focused and 89 regression tests passed |
| NODE-003B.3B | TODO | Runtime and Local movement enforcement | NODE-003B.3A | Readiness foundation tested; Map-wide activation and Runtime/Local movement enforcement remain disabled |
| NODE-003B.3B.1 | DONE | Read-only movement enforcement readiness foundation | NODE-003B.3A | 7 focused and 96 regression tests passed; activation always refused |
| NODE-003B.3B.2 | TODO | Map-wide readiness and activation contract | NODE-003B.3B.1 | Map-wide read-only inventory implemented; movement rules, authority attestation, and activation remain pending |
| NODE-003B.3B.2A | DONE | Map-wide movement readiness inventory | NODE-003B.3B.1 | Read-only terrain and entity collision checks; 8 focused and 110 regression tests passed |
| NODE-003B.3B.2B | TODO | Movement ruleset and authority activation contract | NODE-003B.3B.2A | Versioned ruleset storage and fail-closed activation tested; Map/Node authority attestation and atomic activation remain pending |
| NODE-003B.3B.2B.1 | DONE | Authoritative movement ruleset storage and fail-closed activation | NODE-003B.3B.2A | Central-only ruleset v1; idempotent persistence; 16 focused and 126 regression tests passed |
| NODE-003B.3B.2B.2 | TODO | Map/Node authority attestation and atomic movement activation | NODE-003B.3B.2B.1 | Attestation format validation implemented; trusted NODE-001/002 authority, epoch fencing and atomic activation remain blocked |
| NODE-003B.3B.2B.2A | DONE | Read-only movement authority attestation validation | NODE-003B.3B.2B.1 | Validates attestation fields without granting authority; 15 focused and 141 regression tests passed |
| NODE-003B.3B.2B.2B | BLOCKED | Trusted authority and atomic movement activation | NODE-003B.3B.2B.2A, NODE-001, NODE-002 | Requires trusted Map lease, epoch fencing, dependency revalidation and atomic idempotent activation |
| NODE-003B.3B.3 | TODO | Runtime and Local movement enforcement integration | NODE-003B.3B.2 | Gate both movement paths before state changes; preserve cooldown, Warp rearm and authority |
| NODE-004 | TODO | Spatial replication by Map and cell | CITY-001 | Eliminate full-Map scans |

### Deferred Client Phase

| ID | Status | Work | Dependency | Scope / Constraint |
|---|---|---|---|---|
| CLIENT-001 | DEFERRED | 2D animation mapping from state/facing/appearance | Stable server content | Client phase |
| CLIENT-002 | DEFERRED | 3D/VRM presentation mapping | Stable server content | Client phase |
| CLIENT-003 | DEFERRED | Predict Move and reconciliation | Stable movement protocol | Input sequence, acknowledgement, replay, correction |
| CLIENT-004 | DEFERRED | Real-time movement replication stream | NODE-004 | WebSocket may be evaluated later |

## 2.3 Backlog Entry Template

```text
| NEW-ID | TODO | Work name | Dependency | Scope / prohibition |
```

---

# Section 3: Developers

| Name | Role | Responsibility | Status |
|---|---|---|---|
| Aisarayut300 K.Gear | Project Owner / Supervisor / Lead Developer | Architecture decisions, concept approval, patch execution, testing, commit, and push | Active |
| Microsoft Copilot | AI Engineering Assistant | Source analysis, contract design, inspection/test/production patch creation, regression review, and diff review | Active |
| Add later | Developer | Define module and file ownership | Planned |

## Developer Entry Template

```text
| Name | Role | Responsibility | Active/Paused/Left |
```

---

# Section 4: Update History

> Add each new entry at the top after tests, commit, and push succeed.

## 2026-12-15

### NODE-SEL-001 - Add Balanced Latency node candidate selection foundation

- Adds `digit_world/node_selection.py` and `tests/test_node_selection_balanced_latency.py`.
- Selects the eligible Node minimizing the maximum measured player RTT after mandatory capacity and reliability gates.
- Uses spare capacity, reliability score, then Node ID as deterministic tie-breakers.
- Rejects missing or invalid RTT, duplicate Node IDs, and invalid inputs; returns NO_CANDIDATE without fallback when necessary.
- Pure selection only: no lease, epoch, checkpoint, Node promotion, or gameplay authority is granted.
- Focused Node Selection tests passed: 18 of 18.
- Combined regression tests passed: 91 of 91 across Node Selection, NODE-002A/B and NODE-001A/B.
- Central Node assignment integration remains TODO under `NODE-SEL-002`.
- Movement enforcement remains DISABLED and CITY-004B remains BLOCKED.
- Git commit and push remain pending; baseline HEAD is `48fb1ca`.

## 2026-12-14











### NODE-002C.1 - Add read-only gameplay current-head prerequisite validation

- Adds `_gameplay_authority_commit_readiness` to World as a read-only prerequisite check.
- Reuses Map, Node, lease, Region Epoch, authority version and time fencing.
- Always returns `authorized=False` pending trusted Central current-head and atomic commit fencing.
- Focused NODE-002C tests passed in the preceding implementation run; full regression count must be verified from that run.
- NODE-002C and NODE-002 remain unfinished; epoch transition and Node promotion are not enabled.
- Movement enforcement remains DISABLED and CITY-004B remains BLOCKED.
- Git commit and push remain pending; confirmed baseline HEAD is `31a1ec0`.


### NODE-002B - Add read-only stale Map authority rejection

- Adds `_validate_map_authority_fencing` to World.
- Compares Map, Node, lease, Region Epoch, authority version, and lease validity against stored records.
- Rejects missing, expired, stale, or mismatched authority without gameplay mutation.
- Matching records still return `authorized=False` pending trusted current-head and gameplay commit fencing.
- Focused NODE-002B tests passed: 22 of 22.
- Regression tests passed: 200 of 200 across authority, movement, terrain, collision, Map isolation, and Warp rearm.
- NODE-002C and NODE-002 remain unfinished; Node promotion is not enabled.
- Movement enforcement remains DISABLED and CITY-004B remains BLOCKED.
- Git commit and push remain pending; confirmed baseline HEAD is `8d2f13a`.


### NODE-002A - Add immutable Map epoch and authority-version storage

- Adds `_validate_map_authority_epoch_payload`, `_load_map_authority_epoch`, and `_commit_map_authority_epoch` to World.
- Stores immutable version-1 Map-scoped Region Epoch and authority-version records in SQLite metadata.
- Requires Central authority and validates positive integer versions, Node ID, lease ID, and Map identity.
- Supports idempotent retry, conflict rejection, persistence, and SQLite savepoint rollback.
- Focused NODE-002A tests passed: 18 of 18.
- Regression tests passed: 178 of 178 across authority, movement, terrain, collision, Map isolation, and Warp rearm.
- NODE-002B stale-authority rejection and NODE-002C gameplay authority integration remain TODO.
- Epoch transitions, Node promotion, and gameplay authority are not enabled.
- Movement enforcement remains DISABLED; CITY-004B remains BLOCKED.
- Commit and push remain pending; latest confirmed commit is `5f4e4d8`.


### NODE-001B - Add read-only Map authority lease validation

- Adds `_validate_current_map_authority_lease(map_id, node_id, lease_id, now)` to World.
- Validates stored lease identity and the interval `issued_at <= now < expires_at`.
- Rejects invalid clocks, missing leases, mismatched Node/lease IDs, and out-of-window requests.
- Returns `authorized=False` even for matching leases until trusted NODE-002 epoch fencing exists.
- Focused NODE-001B tests passed: 14 of 14.
- Regression tests passed: 160 of 160 across authority lease, movement, Map isolation, terrain, collision and Warp rearm.
- NODE-001 and NODE-002 remain unfinished; trusted Node authority is not enabled.
- Movement enforcement remains DISABLED; CITY-004B remains BLOCKED.
- Git commit and push remain pending; confirmed baseline HEAD is `145ccc4`.


### NODE-001A - Map authority lease storage foundation (tested, not yet committed)

- Added `_validate_map_authority_lease_payload`, `_commit_map_authority_lease`, `_load_map_authority_lease`, and `_map_authority_lease_readiness` to `World`.
- Version-1 Map-scoped lease records are Central-only, persisted in SQLite metadata, validated for finite issue/expiry times, and immutable under conflicting retries.
- Missing and expired leases fail closed. Storage alone does not confer trusted Node authority.
- Focused NODE-001A tests: 19/19 passed. Regression gates: 160/160 passed across 13 suites.
- `git diff --check` passed. NODE-001B and NODE-002 remain TODO.
- Movement enforcement remains DISABLED; CITY-004B remains BLOCKED.
- No commit or push for NODE-001A yet. Baseline HEAD: `f61eb5d`.


### NODE-003B.3B.2B.2A - Add read-only movement authority attestation validation

- Adds `_movement_activation_attestation_readiness(map_id, attestation)` to World.
- Validates attestation version, Map ID, region epoch, authority version, Node ID, terrain/ruleset versions, SHA-256 digest format, and both path-ready flags.
- Rejects invalid attestations without granting trust to self-asserted fields.
- Always reports `ready=False` pending trusted NODE-001 Map leases, NODE-002 epoch fencing, and atomic activation.
- Focused authority attestation tests passed: 15 of 15.
- Regression tests passed: 141 of 141 across attestation, ruleset, Map-wide readiness, movement, terrain, collision, Map isolation and Warp rearm.
- NODE-003B.3B.2B.2B remains BLOCKED; Runtime/Local enforcement remains TODO and CITY-004B remains BLOCKED.
- Movement enforcement remains DISABLED; Git commit and push are pending.
- Latest confirmed commit before this work is `c267b78`.


### NODE-003B.3B.2B.1 - Add authoritative movement ruleset storage and fail-closed activation

- Adds `_commit_authoritative_movement_ruleset` and `_load_authoritative_movement_ruleset` to World.
- Stores explicit version-1 Map-scoped movement rules in SQLite metadata with Central-only commit.
- Validates slope and sample-step values without assigning production defaults.
- Supports persistent storage, idempotent retry, conflict rejection, and SQLite savepoint rollback.
- Adds `_activate_map_movement_enforcement` as a fail-closed activation placeholder.
- Focused movement ruleset and activation tests passed: 16 of 16.
- Regression tests passed: 126 of 126 across ruleset, readiness, terrain, collision, movement, Map isolation, and Warp rearm.
- Map/Node authority attestation, epoch fencing, and atomic activation remain TODO.
- Runtime/Local movement enforcement remains TODO; CITY-004B remains BLOCKED.
- Movement enforcement remains DISABLED; Git commit and push are pending.
- Latest confirmed commit before this work is `bcefd2e`.


### NODE-003B.3B.2A - Add Map-wide movement readiness inventory

- Adds `_map_wide_movement_readiness(map_id)` as a read-only World helper.
- Checks committed Map terrain and collision definitions for online players, gameplay objects, and resource nodes.
- Reports missing definitions deterministically while preserving Map isolation.
- Always reports `ready=False`; movement rules, authority attestation, and Runtime/Local activation are not yet implemented.
- Focused Map-wide readiness tests passed: 8 of 8.
- Regression tests passed: 110 of 110 across Map-wide readiness, movement validation, terrain, collision, Map isolation, and Warp rearm.
- NODE-003B.3B.2B and NODE-003B.3B.3 remain TODO; parent NODE-003 tasks remain unfinished.
- Movement enforcement remains DISABLED and CITY-004B remains BLOCKED.
- Git commit and push remain pending; latest confirmed commit is `bcc3a21`.


### NODE-003B.3B.1 - Add read-only movement enforcement readiness foundation

- Adds `_movement_enforcement_enabled`, `_movement_enforcement_readiness`, and `_enable_movement_enforcement` to World.
- Reports missing Map terrain, player collision, movement rules, Map-wide collision readiness, and movement-path readiness.
- Keeps enforcement disabled by default and rejects both Central and non-Central activation attempts.
- Does not change Runtime/Local movement, player position, cooldown, Warp rearm, or Gameplay SQL.
- Focused readiness tests passed: 7 of 7.
- Regression tests passed: 96 of 96 across readiness, shared validation, collision, terrain, movement bounds, Map schema, and Warp rearm.
- NODE-003B.3B.2 and NODE-003B.3B.3 remain TODO; parent NODE-003 tasks remain unfinished.
- CITY-004B remains BLOCKED and respawn enforcement remains disabled.
- Git commit and push remain pending; latest confirmed commit is `15295c0`.


### NODE-003B.3A - Add shared authoritative movement validator

- Adds `_validate_authoritative_move` to World as a read-only shared movement validation helper.
- Loads committed per-Map terrain and player/blocker collision definitions.
- Requires explicit movement rules and rejects missing authoritative inputs.
- Validates Map isolation, walkability, slope, and swept collision without modifying gameplay state.
- Focused validator tests passed: 9 of 9.
- Regression tests passed: 89 of 89 across movement validation, collision, terrain, Map schema, movement bounds, and Warp rearm.
- Runtime and Local movement enforcement remain TODO under NODE-003B.3B.
- NODE-003B.3, NODE-003B, and NODE-003 remain unfinished; CITY-004B remains BLOCKED.
- Git commit and push remain pending; latest confirmed commit is `68938fc`.


### NODE-003B.2 - Add authoritative collision definitions

- Adds `_commit_authoritative_collision_definition` and `_load_authoritative_collision_definition` to World.
- Stores explicit version-1 circle geometry in Map-scoped, entity-type-scoped SQLite metadata.
- Supports player, object, and resource definitions without assigning default collision radii.
- Requires Central authority, validates geometry, and fails closed when a definition is missing.
- Provides idempotent retries, conflict detection, persistence, and SQLite savepoint rollback.
- Focused collision-definition tests passed: 12 of 12.
- Regression tests passed: 92 of 92 across collision definitions, terrain storage, terrain/collision foundation, occupancy, Map schema, and movement bounds.
- Production movement integration remains TODO under NODE-003B.3; NODE-003B and NODE-003 are not DONE.
- CITY-004B remains BLOCKED; resource respawn enforcement is not enabled.
- Git commit and push remain pending; latest confirmed commit is `e9a3954`.

## 2026-12-14

### NODE-003B.1 - Add authoritative per-Map terrain storage

- Adds `_commit_authoritative_map_terrain` and `_load_authoritative_map_terrain` to World.
- Stores versioned, validated heightfields in SQLite metadata under `terrain:map:<map_id>`.
- Requires Central authority, preserves Map isolation, and fails closed when terrain is absent.
- Supports persistent storage, idempotent retries, conflict rejection, and SQLite savepoint rollback.
- Focused terrain-storage tests passed: 11 of 11.
- Regression tests passed: 61 of 61 across terrain storage, collision foundation, Map schema, and movement bounds.
- Production movement, collision definitions, and CITY-004B respawn enforcement remain disabled or pending.
- Git commit and push remain pending; latest confirmed commit is `c62e8a1`.

## 2026-12-14

### NODE-003A - Add isolated 2.5D terrain and collision foundation

- Adds `digit_world/terrain_collision.py` and `tests/test_node003_terrain_collision_contract.py`.
- Defines read-only authoritative heightfield queries with bilinear interpolation.
- Validates explicit circle collision geometry, Map isolation, terrain walkability, slope, and swept movement paths.
- Uses caller-supplied collision radii and movement rules; fixture values are not production defaults.
- Keeps CLI, 2D, and 3D clients on the same proposed 2.5D gameplay contract.
- Focused NODE-003A tests passed: 14 of 14.
- Regression tests passed: 92 of 92 across terrain/collision, movement bounds, Map schema, spatial cells, and occupancy.
- Production movement, terrain SQL, and authoritative entity definitions are not yet integrated.
- CITY-004B remains BLOCKED; resource respawn enforcement is not enabled.
- Git commit and push remain pending; latest confirmed commit is `d39087f`.

## 2026-12-14

### CITY-004A - Add read-only resource occupancy foundation

- Adds `digit_world/resource_occupancy.py` and `tests/test_resource_respawn_occupancy_foundation.py`.
- Defines `CLEAR`, `OCCUPIED`, and `UNKNOWN` without assuming collision radii.
- Uses supplied authoritative circle geometry, Map isolation, and a deterministic spatial-cell broad-phase foundation.
- Keeps offline players and non-collidable decorative objects from blocking occupancy.
- Does not change `depleted_until`, resource yield, reservations, SQL, or Client APIs.
- Focused occupancy tests passed: 19 of 19.
- Regression tests passed: 55 of 55 across occupancy, spatial cells, Map isolation, and Starter Field.
- CITY-004B remains BLOCKED pending NODE-003 authoritative collision geometry; respawn enforcement is not enabled.
- Git commit and push remain pending; the latest confirmed commit is `e31f1f2`.

## 2026-12-14

### CITY-003 - Add main roads and reserved City Center

- Adds `digit_world/city_roads.py` and `tests/test_city_main_roads.py`.
- Reserves an exact 64 by 64 City Center from -32 to 32 on both axes.
- Defines four connected 12-unit-wide main roads extending to Warp coordinates at plus or minus 248.
- Uses exact point and full-footprint geometry; touching a reserved boundary counts as intersection.
- Provides a deterministic reserved-cell index without treating entire zoning cells as construction restrictions.
- Keeps the contract Server/Node internal-only, read-only, and independent of Gameplay SQL, collision, ownership, and Client API.
- CITY-003 focused tests passed: 13 of 13.
- Regression gate passed: 89 of 89 across City roads, zoning, spatial cells, movement, Map schema, and isolation.
- Git commit and push remain pending; the latest confirmed commit is `dea478b`.

## 2026-12-14

### CITY-002 - Add internal-only zoning-mask foundation

- Adds `digit_world/zoning_masks.py` and `tests/test_zoning_masks.py`.
- Defines BUILDABLE, ROAD, WARP, ARRIVAL, SPAWN, and LANDMARK mask categories.
- Builds a deterministic zoning grid over 256 spatial cells per Map.
- Conservatively excludes reserved cells from BUILDABLE classification.
- Keeps LANDMARK as a reserved category without placement in this version.
- Keeps zoning internal to Server and Node, without SQL migration, gameplay authority changes, or Client API.
- Focused CITY-001 and CITY-002 tests passed: 34 of 34.
- Regression gate passed: 76 of 76 across zoning, spatial cells, movement, Map schema, and isolation.
- Git commit and push remain pending.

## 2026-12-14

### CITY-001 - Add internal-only 32 by 32 spatial-cell foundation

- Adds `digit_world/spatial_cells.py` with Map-local cell lookup, deterministic IDs, bounds, and neighboring-cell queries.
- Divides each centered 512 by 512 Map into a 16 by 16 grid of 256 cells.
- Keeps spatial cells internal to Server and Node; no Client API, SQL migration, or separate Cell authority.
- Validates strict movement boundaries and half-open mathematical cell boundaries.
- Focused unit tests passed: 23 of 23.
- Regression tests passed: 65 of 65 across spatial cells, movement bounds, Map schema, and Map query isolation.
- Staged file whitespace checks passed; Git commit and push remain pending.

## 2026-12-12

### CONTENT-004 - Separate decorative and gameplay-authoritative content

- Adds versioned decorative and gameplay classification channels.
- Generates deterministic decorative candidates with separate `decor-` identifiers.
- Rejects decorative collision, harvesting, ownership, and gameplay resource claims.
- Keeps decorative generation outside authoritative gameplay SQL.
- Preserves deterministic Map generation, resource layouts, semantic manifests, and Map isolation.
- Regression gate: 9 classification, 11 generator, 9 resource, 10 manifest, and 6 isolation tests passed.
- Implementation is tested; Git commit and push are still pending.

## 2026-12-08

### CONTENT-003 — Add semantic asset-manifest contract

- Adds a deterministic read-only semantic manifest for supported Maps.
- Exposes terrain, lighting, ambient, material, asset-set, and visual-variant profiles.
- Adds the manifest to the Map Read Contract without exposing generation seeds.
- Rejects unsupported templates, asset sets, and generation versions.
- Keeps the contract independent from URLs, file paths, file extensions, and rendering engines.
- Preserves deterministic generation and committed resource-layout behavior.

### CONTENT-002 — Commit deterministic per-Map resource layouts

- Reads committed Map seed, template, generation version, and dimensions.
- Commits 12 deterministic resource nodes with Map-scoped resource IDs.
- Uses an explicit SQLite savepoint so partial resource inserts roll back together.
- Returns the committed SQL layout on retry without duplicating nodes or resetting depletion and reservation state.
- Rejects conflicting deterministic rows and Maps that already contain a different legacy or unrelated layout.
- Keeps the Initial Map legacy resources unchanged and preserves generator safety areas.

### CONTENT-001 — Add deterministic Map generator v1

- Adds a pure `starter_field_generator_v1` candidate generator for 512 by 512 Maps.
- Produces byte-stable layouts from Map seed, template ID, and generation version.
- Generates 12 deterministic stone, wood, or fiber resource candidates.
- Reserves Warp activation points, arrival points, the central spawn zone, and four primary routes.
- Rejects unsupported templates, generation versions, and dimensions.
- Does not write Maps, Warps, resource nodes, or players; SQL remains unchanged until a later commit step.

### MAP-016 — Add authoritative Map lifecycle transitions

- Adds Central-authoritative lifecycle transitions for `READY`, `DORMANT`, and `SUSPENDED` Maps.
- Allows `READY` to become `DORMANT` or `SUSPENDED`, and `DORMANT` to become `READY` or `SUSPENDED`.
- Keeps identical-state retries idempotent and requires manual recovery from `SUSPENDED`.
- Blocks dormancy while online players, pending expansion operations, or prepared handoffs exist.
- Preserves spawn, Warp, handoff, rearm, and expansion behavior.
- Does not create Maps or implement Node failover or spatial replication.

### MAP-015 — Add deterministic new-player Map selection

- Selects only existing Maps that are `READY` and have spawning enabled.
- Requires a Manhattan distance of 10 or less from an online Active Map.
- Uses the Initial Map as the bootstrap anchor when no player is online.
- Orders candidates by population, world coordinates, and Map ID for deterministic placement.
- Writes the selected Map ID when the player record is created.
- Fails registration before player creation when no eligible Map exists.
- Does not create a free Map or rebalance existing players.

### MAP-014 — Add Warp exit-to-rearm debounce

- Marks Warp use as disarmed after a committed handoff arrival.
- Rejects immediate reverse Warp use while the player remains disarmed.
- Rearms Warp use only after successful movement leaves the arrival radius.
- Applies the same rearm hook to Runtime and local movement paths.
- Keeps rejected movement from changing rearm state and isolates state per player.
- Preserves MAP-013 ownership and committed-handoff idempotency semantics.

### MAP-013 — Integrate atomic Map handoff commit

- Adds `commit_warp_handoff` for an existing `PREPARED` handoff contract.
- Revalidates source ownership, Combat state, post-defeat state, destination readiness, and finite arrival coordinates.
- Commits player Map ownership and arrival coordinates exactly once.
- Resets the actor to idle and clears movement cooldown on successful arrival.
- Returns the original committed result on retry without moving the player again.
- Relies on the existing gameplay transaction so player, actor, and metadata changes roll back together on failure.
- Does not combine undiscovered-destination expansion with handoff.

### MAP-012 — Add explicit Warp use for an existing destination

- Adds the `use_warp` action with operation ID and direction inputs.
- Revalidates Combat state, post-defeat state, Warp availability, authoritative proximity, source Map, and destination readiness.
- Rejects undiscovered destinations without creating a Map or charging Digit Soul.
- Stores an idempotent `PREPARED` handoff contract in metadata.
- Returns the original result for an identical request retry and rejects a reused request ID with different data.
- Does not change the player Map or coordinates and does not open destination gameplay.

### MAP-011 — Add atomic Map expansion commit

- Revalidates the pending operation, source Map, target coordinate, quote, ruleset, and player balance.
- Creates the destination Map and four directional Warp records.
- Charges 100 Digit Soul and commits the resulting Map ID to the operation.
- Uses an explicit SQLite savepoint so Map, Warp, payment, and operation changes roll back together.
- Returns the original committed result on retry without charging or creating records twice.
- Does not move the player or start Map handoff.

### MAP-010 — Add expansion operation schema and state machine

- Upgrades the database to schema version 8.
- Adds persistent `map_expansion_operations` records with request fingerprints.
- Supports `RECEIVED`, `PENDING`, `COMMITTED`, `CANCELLED`, `CONFLICT`, and `REJECTED`.
- Returns the same record for an identical retry and marks conflicting payloads as `CONFLICT`.
- Enforces allowed transitions and terminal-state protection.
- Does not charge Digit Soul, create a Map, move the player, or start handoff.

### MAP-009 — Add read-only Map expansion quote

- Adds a deterministic 100 Digit Soul quote for an undiscovered destination.
- Reports the current balance, affordability, target coordinate, and `map_expansion_v1` ruleset.
- Displays quote details in the CLI Warp Prompt.
- Does not reserve or charge Digit Soul, create a Map, move the player, or start handoff.
- Server and CLI quote regression tests cover affordability, determinism, and privacy.

### MAP-008 — Add read-only Warp destination resolution

- Resolves the adjacent world coordinate from the current Warp direction.
- Reports an existing destination Map or `Undiscovered`.
- Displays destination information in the CLI Warp Prompt.
- Does not create Maps, charge Digit Soul, move the player, or start handoff.
- Server and CLI destination regression tests cover all four directions and privacy.

### MAP-007 — Add read-only CLI Warp Prompt

- Displays the nearest enabled Warp direction, distance, and activation radius.
- Emits once when entering a Warp radius and rearms after leaving it.
- Does not resolve destinations, charge Digit Soul, create Maps, or start handoff.
- CLI Warp Prompt regression tests cover formatting and transition behavior.

### `db18c42` — Expose warp proximity in player state

- Added authoritative Warp Proximity to `me`.
- Uses Euclidean distance and `activation_radius`.
- Chooses the nearest enabled Warp in the current Map.
- Does not expose `use_warp` or create a new Map.
- Map and Warp Proximity tests passed: 20.

### `5ba7138` — Enforce centered map movement bounds

- Enforced Movement Bounds from the current Map dimensions.
- Runtime and local fallback use the same validator.
- Rejects NaN, Infinity, and positions on or outside the boundary.
- Movement Bounds tests passed: 8.

### `8a5abe0` — Enforce map query isolation

- Isolated players, objects, drops, resources, social queries, and Read Worker snapshots by `map_id`.
- Added observer `map_id` to the Read Worker protocol.
- Central/Worker parity and fallback gates passed.
- Map Query Isolation tests passed: 6.

### `c4eedef` — Add read-only Map Info menu

- Added the `Map Info` menu entry.
- Displays Map metadata and all four Warp records.
- Remains read-only.

### `faafe4f` — Expose current map in CLI header

- Added the Map Read Contract to `me`.
- CLI Header displays the actual eight-digit Map ID.
- Added Header and Map Read Contract tests.

### `9cc84e3` — Add map schema v7 foundation

- Added `maps`, `map_warps`, Initial Map, and entity ownership.
- Added `resource_nodes.map_id`.
- Added schema migration from v6 to v7.

## 2026-12-04

### `aba7c18` — Show character status in CLI menu

- Added `base_stats` to `me`.
- CLI Menu displays all four primary character attributes.

### `ede2f60` — Add character status schema v6 foundation

- Added `character_stats` and `character_stat_awards`.
- Added default value 10 and safety constraints 1–1000.

### `6ff9414` — Expose appearance ID to game clients

- Added `appearance_id` to `me`, Central `look`, and Worker `look`.

### `51cba2e` — Add appearance schema v5 migration

- Added the `appearance_id` schema and migration.

### `93d6b6c` — Keep Read Worker look response in parity

- Added Read Worker parity for state, facing, and resources.

### `5e3187a` — Expose actor state and facing in look response

- Added the visual-state contract for clients.

## Update Entry Template

```markdown
## YYYY-MM-DD

### `commit` — Work title

- Changes made
- Tests and gates passed
- Remaining constraints
```

---

# Section 5: Active Work

> Every developer must register the work here before modifying files. Reservations reduce conflicts between concurrent contributors.

## Active Work Table

| Work ID | Owner | Work | Reserved Files / Modules | Start | Estimate | Reservation Expiry | Status | Notes |
|---|---|---|---|---|---|---|---|---|
| NODE-002C.2 | Unassigned | Trusted current-head and atomic gameplay commit fencing | `digit_world/core.py`, Central authority head and gameplay commit tests | - | 2–4 hours | - | READY | BLOCKED: trusted Central current-head contract and epoch transition not implemented |

## Work Reservation Rules

1. A small task may reserve files for no more than **2 hours**.
2. A migration or cross-module task may reserve files for no more than **4 hours** and must post a checkpoint every 60 minutes.
3. A reservation that expires without an update becomes `STALE`. A new developer must inspect the working tree before taking over.
4. Do not begin work that changes files reserved by another Active Work entry without coordinating with the current owner.
5. Every Active Work entry must include:
   - Work ID
   - Owner
   - Files or modules
   - Start time
   - ETA
   - Reservation expiry
   - Required test gates
6. Use one of these states:
   - `READY`
   - `IN_PROGRESS`
   - `BLOCKED`
   - `TESTING`
   - `READY_TO_COMMIT`
   - `STALE`
7. Do not combine unrelated Work IDs in one commit.

## Active Work Entry Template

```text
| WORK-ID | Developer | Work | file1, file2 | YYYY-MM-DD HH:MM | 2 hours | YYYY-MM-DD HH:MM | IN_PROGRESS | test gates |
```

## Session Handoff Template

```markdown
### Session Handoff

- Current commit:
- Current branch:
- Work ID:
- Owner:
- Started at:
- Reservation expires at:
- Goal:
- Files inspected:
- Files modified:
- Patch file:
- Tests passed:
- Tests failing:
- Last error:
- Rollback status:
- Next exact step:
- Do not touch:
```

---

# Quality Gates

Every task must pass the relevant gates before commit:

```text
py -m py_compile <files>
py -m pytest <target tests> -v
git diff --check
git diff --cached --check
```

Relevant Map and gameplay suites include:

```text
Movement Bounds
Map Schema / Read Contract
Map Query Isolation
Starter Field Smoke
Read Worker HTTP parity
Character Status
Appearance Migration
```

## Git Safety

- Stage with `git add -- file1 file2`.
- Never use `git add .`.
- Check `git status --short`.
- Check `git diff --cached --check`.
- Review the cached diff for only the files owned by the current Work ID.
- Push only after commit succeeds.
- Let deployment automation update the VPS.

---

# New Session Start

1. Compare the current commit with `9c5c0a7` and inspect later CITY-001 changes.
2. Read the Active Work table in Section 5.
3. If no developer owns the task, claim `NODE-002C.2`.
4. Inspect the current source before creating Red Tests.
5. `NODE-002C.2` is trusted current-head and atomic gameplay commit fencing work.
   - Define a Central-owned current-head record and conditional epoch transition.
   - Recheck lease, Node, epoch and authority version immediately before gameplay commit.
   - Reject stale authority without gameplay mutation or reservation release.
   - Keep Node promotion and movement enforcement DISABLED and CITY-004B BLOCKED.
   - Add Red Tests before enabling gameplay authority.
6. Update this document after a successful push.
