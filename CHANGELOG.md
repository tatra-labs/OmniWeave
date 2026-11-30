# 1.0.3 - 2026-11-30

**The publish job ran for the first time, and could not finish.** 1.0.2 fixed the condition that
had been skipping it; past that condition the job reached its attestation step and failed there,
because its token had not been granted the scope that step writes with. No distribution was
uploaded. Nothing in the library changed in 1.0.2, and the one library change here is unrelated to
publishing.

## Why 1.0.3 and not a re-run of v1.0.2

A `workflow_dispatch` uses the workflow definition from the **selected ref**, so the fix cannot
reach `v1.0.2`, whose tree keeps the ungranted scope permanently. This is the third tag the
property has cost, and the reason it keeps costing is worth stating plainly rather than
rediscovering: the release workflow's publish path can only be exercised by a tag, and a tag cannot
be exercised before it exists. Each round therefore buys exactly one step further along that path.

What the three rounds bought, in order: the job is reachable; the job's token can write what the
job writes; and still unproven, the upload itself.

## What changed

- **The publish job's token can now persist the attestation the job creates.** A `permissions:`
  block that names any scope leaves every scope it does not name unavailable, and that block named
  the OIDC scope alone, so the attestation step received a 403 from the endpoint it posts to. The
  block now names the three scopes GitHub's artifact-attestation documentation shows together. A
  test asserts the set exactly and says in its own docstring that it is a register of something
  checked by hand, not a derivation: what a pinned third-party action asks of a token is a property
  of that action, which no reading of this repository can supply.
- **A process-group signal the kernel refuses no longer replaces the child's own failure.** On
  macOS, reaping a child that had already exited could raise a permissions error out of the cleanup
  path, which then stood in for the real diagnosis the caller was raising, and skipped the wait that
  collects the child. The leaked process objects became unraisable warnings that failed an unrelated
  package's test later in the same session. Both signals now tolerate a refusal, and the reap
  continues to the wait.

## What is still not published

No distribution has reached PyPI. The fourteen names remain unclaimed, and `omniweave-ports`'
pending publisher is still registered and still unconsumed: a failure before the upload step
performs no OIDC exchange, so there is nothing to re-register for the next round. The six signed
SBOMs a full release owes are still unwritten, which is why a `v*` tag push ends red while a
bootstrap round does not.

# 1.0.2 - 2026-11-30

**1.0.1 could not run the bootstrap it was cut for.** Its `publish` job carried a condition that
skips the job whenever `sbom-sign` is skipped -- which is precisely what a bootstrap round makes
happen -- so the first round completed green and claimed no name. Nothing in the library changed
in 1.0.1 and nothing changed here either. This is the tag the bootstrap actually runs against.

## Why 1.0.2 and not a re-run of v1.0.1

A `workflow_dispatch` uses the workflow definition from the **selected ref**, so the fix cannot
reach `v1.0.1`: that tag's tree keeps the broken condition permanently. Re-creating a pushed tag
is what the release checklist refuses, and it is how the SLSA provenance of an existing release
gets orphaned. So the bootstrap moves to the next tag, for the same reason it moved off 1.0.0.

This is that property charging twice. The lesson recorded with it is that a release tag cut to
carry a dispatch trigger **cannot be verified before it is cut** -- only a round run against it
can verify it -- so the first round should always name a distribution whose publisher is already
registered and whose loss costs nothing.

## What changed

- **`publish` no longer skips when `sbom-sign` is skipped.** GitHub's `success()` is false when a
  job named in `needs` was *skipped*, not only when one failed. The condition now calls
  `!cancelled()` and names `build` and `provenance` by result, and admits a skipped `sbom-sign`
  only on a round that named a bootstrap distribution. `needs` is unchanged, so a full release
  still waits for the SBOM job, and the guard step that refuses to publish a full release without
  it is unchanged and is still the real assertion.
- **A condition with no status function is a trap, and there is now a test for it.** An `if:`
  holding none of GitHub's four status functions has `success()` silently ANDed onto it, so
  rewriting this condition as a plain list of `needs.<job>.result` tests would restore the bug in
  a form that reads as a fix. One test holds that property; nothing else in the repository could.
- **Three test readers learned to fold a block scalar.** The new condition does not fit on one
  line, and three places assumed a job's `if:` was one line -- including the two that count which
  jobs are gated on the publish variable.

## What is still not published

No distribution has reached PyPI. The fourteen names remain unclaimed; `omniweave-ports`' pending
publisher is registered and was not consumed by the failed round, because no OIDC exchange took
place. The six signed SBOMs that a full release owes are still unwritten, and `sbom-sign` still
exits 1 saying so, which is why a `v*` tag push ends red while a bootstrap round does not.

# 1.0.1 - 2026-11-29

**The first version on PyPI, and the only reason this release exists.** 1.0.0 is the first
published release and is installable only by cloning: `pip install omniweave` returns nothing,
because the `publish` job of `release.yml` has never been reachable. Nothing in the library
changed here. Every change is release engineering, and the one that forces a new version number
is the workflow trigger.

## Why 1.0.1 and not 1.0.0

The fourteen distribution names have to be claimed on PyPI **one at a time**. A PyPI pending
publisher is unique on `(owner, repository, workflow, environment)` and is consumed when it
converts to a normal publisher on first use, so the first publish is fourteen runs of one tag,
each registering the next pending publisher and uploading one distribution alone. A tag push gives
one run, so the rounds are dispatched instead -- and a dispatch uses the workflow definition from
the **selected ref**. `v1.0.0`'s tree does not carry a dispatch trigger, and re-creating a
published tag would orphan the SLSA provenance its GitHub release already carries.

So the first tag that can be bootstrapped is the first one cut after that trigger landed. PyPI's
history therefore starts at 1.0.1 while this repository's starts at 1.0.0, and the 1.0.0 artefacts
remain exactly where they were, on the GitHub release.

## What changed

- **`release.yml` can publish one distribution.** A `workflow_dispatch` trigger takes one input,
  `bootstrap`, naming a single distribution; the group splitter moves everything else aside and
  each of the four upload steps carries a condition on its own group. A full release behaves as
  before: four uploads, in dependency order, with `skip-existing` on the first alone.
- **The SBOM sanity check exists.** `tools/check_sbom.py` holds the component-count bounds that
  must pass before anything is signed -- a cap, and a floor with two arms, of which exactly one
  runs: a fixed fraction of the previous stable release's count per format when there is a previous
  count, and the install profile's declared direct dependency count when there is not. The cap and
  the fraction are constants in that file. `tools/sbom_baseline.toml`
  is where a release records its counts for the next one, and it is empty until a release writes
  it. The report names the arm that did not apply and why, rather than printing only the one that
  did.
- **A bootstrap round publishes without a signed SBOM; a release does not.** Requiring six SBOMs
  of every round would regenerate identical output fourteen times over a tree that does not move
  between rounds, and put fourteen chances of a partial scan failure in front of uploads whose
  filenames are immutable. A round claims a name and uploads the same two files a release uploads,
  so the waiver defers the SBOM and not the artefact. A step in `publish` refuses a run that named
  no bootstrap distribution and whose SBOM job did not succeed.
- **`docs/verify.md` no longer says the publish gate is unset.** It had been set for some days,
  which no file could have detected, so the claim is replaced by a dated reading. The practical
  consequence for anyone verifying a download: a `v*` tag now reaches the SBOM job, which exits 1
  at its unwritten step, so a release run ends red. The 28 reproducible files and
  `provenance.intoto.jsonl` are produced exactly as described, and recipe 2 is unaffected.

## What is still not published

Recipes 3 and 4 of `docs/verify.md` have nothing to verify at 1.0.1. The six SBOMs -- SPDX and
CycloneDX over three install profiles -- are not generated yet, so none is signed and none is
attached. The container image and the two data artefacts are likewise not published. A full
release remains impossible until the SBOM job stops refusing, which is deliberate: it says so, in
the step that refuses.

`CONTRACT` and `SCHEMA` are unchanged. No migration is required, and no driver needs rebuilding.

# 1.0.0 - 2026-11-10

The first published release. omniweave indexes documents into a local SQLite corpus, keeping page
and polygon provenance. It serves cited passages to an agent over MCP, and compiles agent output
back into editable PPTX and DOCX. It is local-first and makes no network calls by default.

`v0.1.0` is **not** a published release and has no section here. It is a tag cut on
2026-10-23 (D979) over the v0.1 acceptance set, for one purpose: G13 and G16 hold that the
previous two releases' template Drivers still load against HEAD, and a gate with no previous
release to load passes vacuously. Nothing was ever uploaded under that version. `1.0.0` is
therefore the first version a consumer can install, and the first `RELEASE` this file describes.

## What ships

- **Fourteen distributions on one release train**, all `py3-none-any`:
  - `omniweave`: the `ow` CLI, the SDK, and the router, supervisor and planner.
  - `omniweave-core` and `omniweave-ports`, the core and the driver-facing types. Neither has
    any third-party dependency.
  - Drivers and targets, installed as extras (`pip install "omniweave[recommended]"` adds MCP
    serving, PDF and PPTX).
- **Parsing:**
  - PDF through pdfium;
  - the office family (DOCX, PPTX, XLSX and others) through anydoc;
  - ten text formats through the standard library;
  - native DOCX and PPTX readers that round-trip with their compilers;
  - scanned pages through a vision model (`omniweave-vision`). This is a billed call, and it
    waits for your approval.
- **Serving.** `ow serve --mcp` speaks stdio, and `ow serve --http --api-key <key>` speaks MCP
  Streamable HTTP. The default profile lists `ow_add`, `ow_corpora`, `ow_open` and `ow_query`,
  and the full profile lists thirteen tools. `llms.txt` describes every tool and is generated
  from the same registry.
- **Compiling.** `compile.pptx.native` and `compile.docx.native`. Two compiles of the 40-unit
  golden are equal on all nine CI cells: three OSes, three Python versions.
- **Wiring an agent.** `ow install --target auto` writes the agent's configuration and records
  the sha256 of each file it writes. `ow uninstall` restores each file byte for byte.
- **Guarantees, each held by a gate:**
  - a passage claimed as verbatim matches its stored source exactly;
  - an export and re-import reproduces the store exactly;
  - a process killed at any statement boundary of a store commit converges on restart;
  - an incremental re-index equals a full one;
  - `ow cost --by driver` reconciles with the run manifest's spend to the micro-unit.
- **A third-party driver** written against `omniweave-ports` alone passes all eleven mandatory
  conformance suites, provided its format is one the host already detects (see below).

## Known limitations

- **A third-party driver cannot add a new file format yet.** Format detection does not ask
  drivers to sniff their own formats (step 4 of the detection ladder). A driver for a format the
  host does not already recognise installs and passes conformance, but `ow add` cannot route its
  files to it. This is deferred past 1.0.
- **Accuracy rates are not published.** The parse suite scores ordering and table relations
  against labelled fixtures, and `structure_f1` scores document structure against committed
  references, but every one of those labels is drafted and not yet human-verified. Until a
  reviewer signs them, `ow eval release-check` reports every accuracy rate as unknown. Field
  extraction is not scored at all: no field-extraction driver ships, so `field_acc` and
  `doc_acc` are not applicable rather than unmeasured, and the corpus carries no field
  assertion for them to score.
- **Honesty measures are partial:**
  - `degradation_detection` covers 4 of the 13 planned damage types;
  - `false_confident_zero` is measured over 13 questions, below the minimum sample, so it reads
    unknown;
  - `hallucination_rate` does not apply, because no field-extraction driver ships;
  - judge agreement (Q-G20) needs 100 double-labelled items and is deferred past 1.0.
- **No performance figure is published with this release.** The latency and memory budgets are
  defined on a pinned benchmark machine, which does not exist yet. `ow bench query` and the
  100,000-unit scale run execute nightly on a GitHub-hosted runner, as indications whose recorded
  status is never a pass.
- **Very large spreadsheets are refused.** A sheet of about 4 million cells exceeds anydoc's
  `max_xml_nodes` limit, and the office worker reaches its 1 GiB memory limit well below that
  size. Both limits are kept as shipped.
- **Two compile targets are declared but not implemented.** `compile.deck.native` and
  `compile.video.native` refuse with their reason.
- **The query ledger is off.** The `events.owstore` sidecar, and `ow doctor`'s D-14 check of it,
  are deferred past 1.0.
- **The agent adoption benchmark is incomplete.** Six scanned-document tasks wait on
  public-domain scans. Four citation tasks need re-recording after a retrieval change, and their
  replay fails until then.
