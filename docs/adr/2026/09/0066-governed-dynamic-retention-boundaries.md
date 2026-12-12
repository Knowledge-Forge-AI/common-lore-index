# ADR 0066: Governed dynamic retention boundaries

## Status

Accepted bounded design for PR26-STAGING-FIX5-REVISE39. Admission requires
focused implementation evidence; unsupported boundaries remain residual.

## Date

2026-09-12

## Context

Some maintained tests intentionally execute module entry, reload modules, or
independently resolve source identities. Replacing these behaviors with static
imports would remove the contract under test. An unverified declaration cannot
make their dependencies governed.

## Decision

Identify each dynamic source operation by enclosing symbol, operation kind and
SHA-256 of its attribute-free AST. Keep source-byte commitments separately.
Recognize Python reload through import bindings, preserving Docker object reload
as an ordinary method call. Undeclared operations remain uncertainty.
Explicit imported-name aliases are recognized; arbitrary assignment dataflow is
not added to the detector. Exact `__main__` imports refer to the interpreter-owned
active namespace, while unresolved `__main__` submodule names remain blocked.

Introduce only closed, statically verifiable contract recipes. A recipe binds
the exact operation, owner bytes, target module/source identities, applicable
test owner and supported execution arguments. Literal package entry binds both
package initialization and its `__main__` module, including `run_name`.
Unresolvable names, source drift, missing/aliased targets, unused declarations,
unsupported expressions and malformed declarations fail closed. No target code
executes during checking.

Resolved edges enter the existing dependency graph before reachability and SCC
evaluation. Targets must receive effective governance under the existing fixed
point; pending targets cannot lend governance. Same-root atomic membership and
cross-root refusal remain unchanged. Declaration history is monotonic: changing
or retiring a contract requires source/test-bound transition evidence, preserving
prior records. A missing declaration collection cannot erase prior obligations.

FIX2 independent source/module/symbol re-resolution, source bytes, code identity,
executor source and canonical digest contributions remain mandatory. Closed
catalog declarations require independently enumerated catalog evidence and static
target verification. Unsupported generation/substitution recipes remain debt;
an operation fingerprint alone is never permission to ignore execution.

## Evidence and verification

Keep declarations compact and tracked. Bind them with governing inputs and carry
their resolved edges through existing atomic and regression evidence. ADR 0064
continues to own compact serialization and limits. Tests cover source/target
drift, undeclared operations, missing and residual targets, atomic closure,
module-entry arguments, reload discrimination and deterministic commitments.

## Scope and rejected alternatives

This is maintenance policy only. No product architecture, dependency, coverage
threshold, census exclusion, suppression, baseline reset or runtime qualification
is authorized. Ignored-call allowlists, wildcard exemptions, caller-callable
substitution for independent resolution and synthetic coverage execution are
rejected. Integration authoring remains static-only.

## Maintenance coupling and witness limits

A separate witness test must have a source-derived static dependency on its
owner; a unit owner may witness its own operation. Dynamic edges cannot satisfy
this check. This is a minimum applicability check plus a source-drift tripwire,
not proof that an imported function is exercised. Focused test execution and
review of behavioral assertions remain required evidence.

The guarded-symbol recipe deliberately matches the exact resolver AST. Renaming
its local variable or reordering its attribute traversal invalidates the recipe,
even if runtime behavior is equivalent. It is currently specific to this
resolver; reuse requires a separately validated recipe change. The failure is
reported as declaration invalidity and restores uncertainty, not silent admission.

Resolved targets couple the FIX2/3/4 support SCC to tools and product owners,
including `tools/run_tests.py`. A future direct finding in any required target
can block the entire SCC and its downstream owners. This cost follows from
independent source re-resolution and the prohibition on borrowing residual
governance. The phase ledger records the exact resolved target set and reverse
reachable owner counts so maintainers can assess that impact before editing.


## REVISE40 literal coverage fixture refinement

`literal_coverage_fixture` admits only three maintained literal-file export cases:
`uncovered_branch`, `export_refusal`, and `direct_report`. Its parameters use
`literal-coverage-fixture-v1` and bind the owning symbol, pytest temporary root,
relative filename, exact UTF-8 source, optional invocation suffix, namespace,
collector branch mode, and complete compile/exec chain. For `uncovered_branch`,
parameters also bind the asserted executed/missing line and arc observations.
The other two cases leave those observation lists empty: their maintained tails
bind export refusal and direct-report totals (two lines, both covered), respectively. The checker independently constructs the supported
source/write/compile/exec/stop AST and compares the maintained export tail.
The tail is a public source template, not a caller-supplied digest authority.
No generated module executes during validation.

Module initialization and execution-builtin rebinding fail closed. Collectors
must use new in-memory data with configuration loading disabled; unexpected
loads, source-root changes, extra operations, changed assertions, or omitted
cleanup differ from the closed template. Even behavior-preserving changes to
these small probe procedures require explicit recipe revalidation. This is an
intentional maintenance cost, matching the existing guarded resolver contract.

The declaration envelope still has one record per detected operation. Every
member of a closed chain must declare the same recipe and parameters, and the
independently enumerated operation identities must exactly match all peers in
that owner/symbol. Partial or duplicate chains cannot discharge uncertainty.
Generated bytes confer no independent governance credit. The tracked report
and coverage owners remain exact source-bound dependency obligations in the
same effective-governance and SCC calculation. Existing dynamic history is
preserved as an exact prefix.

The first REVISE40 generalized loader/generation/substitution prototype was
rejected because fingerprint membership and string presence did not establish
provenance. It authorized no admission. Unimplemented loader, child-module and
optional-dependency substitutions remain explicit debt, subject to closed
recipes and semantic negative tests; they are not waived or declared impossible.

### REVISE40 false-code identity refinement

`generated_false_code_identity` has two complete-chain declaration records, one
for compile and one for exec. Its closed parameters are `chain` (kind and AST
fingerprint descriptors) and `generated_source_sha256`. The latter must equal the
recipe-owned literal source commitment; it is not caller-supplied authority.
The validator checks literal generated bytes, runtime filename provenance,
`dict(runtime.__dict__)`, selection of `namespace["same_module_alternate"]`, the
TypeError/terminal_owner refusal and exact forwarding to the real runtime helper.
Generated code is never admitted as the true runtime owner. A target that declares
the generated symbol fails; canonical runtime source and package governance remain
independent obligations through the common target/source and dependency checks.

Maintained initialization and helper AST templates close eager initialization,
entry selection and false-refusal substitution. They include `_entries`,
`_psycopg_entry` and `_execute_with_caller_terminal_owner`; changing these contracts
requires an explicit recipe revalidation. Builtin/import rebinding, runtime
attribute/namespace mutation, wrong generated source/code-object/filename,
incomplete chains and target aliases fail closed. The namespace is a local copied
dictionary and neither runtime globals nor an installed module entry is replaced.
The checker only parses source; it never compiles or executes the generated body.

The initial narrow worker candidate exceeded the file limit and did not validate
entry-helper semantics. Parent integration replaced verbose forwarding checks
with explicit maintained AST templates and added a fake-refusal negative control.
These failed/superseded attempts remain evidence, not accepted intermediate states.


## REVISE41 governed dynamic retention boundaries

PR26-STAGING-FIX5-REVISE41 defines narrow, statically verified semantic AST recipes
for the six residual dynamic retention owners under ADR 0066, without waivers,
blanket fingerprints, or census alterations. Admission is gated on complete
semantic AST template verification, independent target resolution, exact lifecycle
and environment restorations, and negative control witness evidence; owners
remain residual dynamic debt until fully measured and verified.


### Conservative `exec_module` detector

The bounded dynamic operation detector in `tools/ci/python_retention_operations.py`
is extended with `"exec_module"` in `DYNAMIC_CALLS`. Detection is receiver-agnostic
and intentionally conservative: any attribute call or direct invocation named
`exec_module` is treated as a dynamic operation regardless of receiver identity.
This accepted overapproximation ensures complete coverage of standard library
loader invocation chains without relying on arbitrary execution permissions or
fragile local receiver typing.

### File loader specification (`file_loader_spec`)

`file_loader_spec` binds the complete loader chain consisting of
`spec_from_file_location`, `module_from_spec`, and `exec_module`. The recipe binds
exact AST structure, target source identity, target path, and the complete runtime-name
domain. These two file-loader contexts do not insert or remove module-cache entries.

Two distinct maintained contexts are governed:
1. `helper_contract_probe`: In `helper_branches.unit.test.py`, dynamic probe generation
   in temporary directories is replaced with maintained governed fixtures in
   `src/test/support/python/repomap_test_support/contract_loader_fixtures/`. The test verifies callback discovery,
   nested resolution, single-match resolution, 0-match refusal (`found 0`),
   2-match refusal (`found 2`), and missing-class failure (`AttributeError`).
   Probe files are enrolled under the clean test-support governing profile and have
   effective governance; pending targets cannot lend governance.
2. `conftest_refusal` and `conftest_inspection`: In `test_iso1_runner.unit.test.py`,
   the loader exercises `src/test/int/python/conftest.py`. Under module name
   `"conftest"`, import-time guard enforcement raises `pytest.exit.Exception`
   demanding the authenticated container sandbox. Under module name
   `"repomap_int_conftest_inspection"`, inspection import succeeds without activating
   the container guard. Neither test changes the module cache.

### Optional-import substitution (`optional_import_substitution`)

`optional_import_substitution` governs tests that verify behavior when optional
scale-tools dependencies are absent. The recipe binds the complete chain:
`spec_from_file_location`, `module_from_spec`, `sys.modules` subscript assignment,
and `exec_module`.

The recipe strictly enforces:
- A closed literal domain `{"psutil", "docker"}` independently derived and verified.
- Exact hook forwarding: `builtins.__import__` is patched to raise `ModuleNotFoundError`
  only for modules in the closed domain, forwarding all other imports to real `__import__`.
- Target source provenance and alternate namespace: the module is loaded under an
  isolated alternate name (e.g. `_repomap_without_scale_tools` or `_scale28_missing_*`).
- Outcome discrimination:
  - `src/main/python/repomap_kg/__init__.py`: package is successfully importable without
    scale tools.
  - `tools/scale12_resource_sampling.py`: module execution raises `RuntimeError` matching
    `"scale-tools"`.
- Mandatory restoration of `sys.modules` and `builtins.__import__` even on execution failure.

### Literal coverage fixture extension (`caller_mod` and `decision_mod`)

`literal_coverage_fixture` is extended to support literal file-backed nested coverage
collection cases `caller_mod` (in `test_runner_coverage_child.unit.test.py`) and
`decision_mod` (in `test_runner_coverage_child_export.unit.test.py`).

The recipe binds:
- Maintained literal UTF-8 source written to test scratch directories.
- Exact collector lifecycle: real `coverage.Coverage` instances with branch configuration,
  execution via `importlib.import_module`, and clean stop/save/combine cycles.
- Accurate observation tails: line and arc aggregation, including untaken branch arcs
  (e.g. `(2, 4)` missing while `(2, 3)` executed) in `decision_mod`.
- Parent session collector identity: contributions must derive from actual session
  collectors rather than fabricated shards.
- Complete cleanup of temporary files and `sys.modules` aliases.

### Complete owner context and transition evidence

The maintained `python_retention_owner_*` source templates are parsed as inert AST
contracts. They bind imports, initializers, callback arguments, temporary-root
setup and cleanup, and measurement calls in addition to the operation-local
function template. A changed declaration SHA cannot admit a changed surrounding
program. The helper callback dispatch body is independently matched as well.
The helper runtime-name domain includes both `Selected` and `Missing` identities;
the sampling domain includes both exact missing-dependency alternate names.

Optional substitution uses nested `monkeypatch.context()` and `patch.dict` scopes,
so the import hook and previous module-cache contents (including a prior `None`
entry) survive success, refusal and early loader failure. Nested coverage fixtures
likewise preserve prior search-path and module state. These nested/reporting
fixtures are not evidence of an actual portable subprocess; ADR 0067 owns that
separate synthetic proof.

Published declarations remain an exact historical prefix. The existing export
owner gains an explicit covered-branch assertion and appended superseding records
to reattest its changed runner dependency. Unpublished draft declarations and
failed focused/static attempts remain in the private verification archive.

### Terminal maintenance clarification

The literal owner and operation templates are governance surface, not disposable
test scaffolding. They must not be regenerated from a changed owner merely to
make validation pass. Each intentional template change requires semantic review,
negative controls, and explicit source-bound declaration transitions. Closeout
adds unique recursive callback discovery without changing the admitted dynamic
loader target or runtime-name domain. Child fixture declarations reject unknown
keys; branch expectations remain enforced by the complete maintained AST.

## CLOE-RC010-CI175-FIXES3 amendment (2026-12-12): verified guest execution

### Why

The W5 guest bootstraps and startups run program bytes only after checking them
against a pinned digest. The verifier, the delivered pin program, the rank or
grade role entry and the model worker are capsule members. A static import would
run whatever module the interpreter finds on `sys.path` without that check, so it
would break custody. The model worker's three third-party modules are installed
from hash-locked offline requirements into a scratch site directory. They are
absent from the CI lock, so a static import fails type checking with
import-not-found. These are the only essential dynamic loads in the new W5 code;
the inventory reported every one of them as "dynamic import uncertainty".

Dynamic loads that were not essential were removed instead of admitted:

- The host-side `run_path` of the emitted verifier in
  `w5_native_qualification_capsules._emit` and
  `w5_native_qualification_projection._capsules` is now a direct call to
  `w5_native_qualification_publisher_bootstrap.verify_publisher_source(...,
  entry=...)`. `verify_emitted` first requires the emitted bytes to equal the
  imported module's own bytes or its derived owner verifier, so the host still
  runs exactly the bytes the guest will run.
- The `compile(tree, ENTRY, "exec")` self-check in the grade and rank entry
  renderers is now `symtable.symtable(rendered, ENTRY, "exec")`. Scope errors
  (duplicate arguments, misplaced `nonlocal` or `global`) are still caught at
  render time. **Residual, accepted by this amendment:** errors found only
  during code generation, such as `return`, `yield`, `await` or `break` outside
  their construct, are no longer caught at render time. They are still caught
  when the role-entry unit tests and the native qualification run the rendered
  entries.
- `import_module` of fixed names (the model worker's runtime factory, the
  native qualification entry test's module list, and the W8 server check's
  `psycopg_c.pq` origin) became static imports or `importlib.util.find_spec`.
  The entry test builds its relocated traceback frames with
  `CodeType.replace` instead of `compile` and `exec`. A host custody test
  variable named `modules` was renamed, because the detector reads a
  subscripted name `modules` as `sys.modules`.

### What is admitted

There is one new closed recipe kind: `verified_guest_execution`, in
`tools/ci/python_retention_dynamic_verified_guest.py`. It is dispatched by one
new branch in `validate_boundary` and declared only in
`tools/ci/python_retention_inventory.json`; no pinned file was edited to declare
it.

Parameters (schema `verified-guest-execution-v1`, closed keys):

- `shape`: `run_path_entry`, `exec_compiled` or `locked_import`.
- `line`: the call's line.
- `operand`: the verified name that is run, or the locked module name.
- `selector`: for `run_path_entry` only, the entry read from the result.
- `guard`:
  - `mode`
  - `function`
  - `call`: the owner's module-level verifying function
  - `fingerprint`: the full guard call
  - `digest`: either `{kind: bundle, position, name, key}` or
    `{kind: argv, position, index}`
- `artifacts`: for `locked_import` only, exactly the supplement guest recipe's
  artifact source identity, pin document, artifacts and kernel source paths and
  digests, and versions. The two source digests are re-verified.

The validator enforces all of the following:

- **Owner, test and targets.**
  - The owner is `tools/w5_*.py` and is bound by `owner_sha256`.
  - The test is under `src/test/unit/python/tools/` and statically imports the owner.
  - `targets` is empty, so the recipe creates no project dependency edge.
- **Shape.** The call has exactly the declared shape, on the declared line, in
  the declared module-level function. No other call with the same fingerprint
  exists in that function. The shape-specific bindings (`run_path`, `exec`,
  `compile`, `str`, `import_module`) are closed.
- **Guard.**
  - The guard is the only matching call. It is a module-level function that is
    never rebound.
  - Its digest argument is the pinned bundle subscript or `sys.argv` element,
    and does not mention the operand.
  - The guard statement dominates the call: it comes earlier in the same
    statement list, or sits directly in a `try` whose every handler ends in
    `return` or `raise`.
- **Operand.** It is bound exactly once in its function. A rebinding, `del`,
  `global` or extra parameter refuses it. A tuple-unpack assignment from the
  guard is accepted.
- **Groups.** `exec` and `compile` are one declaration pair. The three locked
  imports are one group, with identical parameters except `operand` and `line`.
- **Locked imports.** The imports follow a single local `from importlib import
  import_module`. They run in the only function whose only caller first
  assigns the site from `prepare_dependencies(..., sys.argv[3])` and then
  inserts `str(site)` into `sys.path`, in that order. `prepare_dependencies`
  must use `--no-index`, `--only-binary=:all:`, `--require-hashes` and
  `--no-deps`, and must derive its requirements through
  `derive_offline_requirements` after `verify_artifact_directory`. The
  `sys.path.insert` index must be the integer literal 0 or 1, which puts the
  locked site ahead of the interpreter's own standard-library and
  site-packages entries. The admitted worker inserts the site at index 1,
  directly after `/source`.

Admitted sites (ten records, ids `cloe.rc010-ci175-fixes3.verified-guest.*`,
tested by `src/test/unit/python/tools/w5_guest_execution_witness.unit.test.py`):

| Owner:line | Call | Shape / guard |
|---|---|---|
| `w5_generated_supervisor_startup.py:83` | `run_path` | `run_path_entry`, `verified(verifier, bundle["owner_verifier_sha256"], …)` |
| `w5_native_qualification_startup.py:84` | `run_path` | `run_path_entry`, same guard |
| `w5_native_qualification_startup.py:155` | `run_path` | `run_path_entry`, `verified(program, bundle["approval_pin_source_sha256"], …)` |
| `w5_role_source_bootstrap.py:107` | `exec` and `compile` | `exec_compiled`, `entry, program = verify_source(…, sys.argv[2], …)` |
| `w5_model_worker_preimport.py:127` | `exec` and `compile` | `exec_compiled`, `worker = verify_capsule(…, sys.argv[1])` in the caller |
| `w5_model_worker_preimport.py:118–120` | `import_module` ×3 | `locked_import` of numpy, onnxruntime, tokenizers |

The last row admits hash-locked third-party wheels, not repository program
bytes. That is wider than "digest-verified pinned program bytes". It binds the
same artifact identities that the existing `supplement_native_guest_import`
recipe binds for the supplement worker's identical imports.

`src/test/unit/python/tools/ci/python_retention_dynamic_verified_guest.unit.test.py`
proves that each of these leaves the owner uncertain:

- a wrong line
- a missing guard
- a guard after the call
- a guard with an added keyword
- a different selector
- a second identical call in the same function or in another function
- a guard digest bound to another key
- `exec` without `compile`
- a rebound or deleted operand
- a partial locked-import group
- a site not inserted on the path
- a site inserted after the interpreter's own entries (index other than 0 or 1)
- drifted artifact identity
- non-empty targets
- an unknown parameter
- an owner outside `tools/w5_*`

### What would make this wrong

- A guard that does not always run, and always refuse on mismatch, before the
  call: for example, a guard inside a branch, a handler that falls through, or a
  guard whose own body (bound only by `owner_sha256`) stops raising on a digest
  mismatch.
- Bytes that are not covered by a pinned digest: a digest computed from the
  operand itself, or a bundle that is not itself digest-verified.
  **Validator residual:** the validator checks only the syntactic shape of the
  digest argument, `<name>["<key>"]` or `sys.argv[<n>]`. It does not trace
  where `<name>` was bound, so it cannot tell that the bundle came from a
  digest-verified document. It also does not check whether `sys` is rebound
  before the `argv` read. Both properties are left to human review of the
  owner bytes, which `owner_sha256` binds. Any edit to an owner therefore
  needs that review again before its superseding record is appended.
- Any admitted use outside `tools/w5_*`, or any host-side (non-guest) site
  admitted under this kind. Host-side verification must be a direct call, as
  the capsule builders now do.
- A record that discharges more than one call.
- Locked imports whose site is not the hash-locked install, or whose artifact
  identities drift from the supplement guest recipe.

### Upkeep cost

Records bind `owner_sha256` and `test_sha256` in append-only history. Any later
edit to one of the four owners or to the witness test needs appended
superseding records, with both the owner and the test changed, recomputed on
the final bytes. Line numbers and fingerprints are part of each record.
