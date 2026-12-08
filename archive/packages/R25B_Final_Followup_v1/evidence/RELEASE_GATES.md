# Release plan and unresolved decisions

Public release blocked. The final paper may be drafted using the verified numerical results while source issues are resolved. Do not claim the deposit is public, licensed, field-validated or DOI-registered.

| Class | Proposed handling | Status |
|---|---|---|
| UM geographic originals, derived graph and hotspot data | ODbL notices; preserve upstream attribution; provide qualifying derived database or alteration information in accordance with ODbL | Upstream license confirmed; final release compliance pending |
| UTP graph and hotspot CSV | Verify source(s), edits and third-party rights; preserve exact frozen input | Original lineage incomplete |
| Original research simulator and analysis scripts | Separate code license only after rights-holder approval; MIT is a proposed option, not an assigned license | Pending researcher/institution confirmation |
| Dependency packages | Pin versions; link to upstream packages; preserve required notices if redistributing any package | Version verification complete; redistribution-license review pending if bundled |
| Generated tables and figures | Separate output class; review ODbL obligations where geographic data are present; select release terms only with owner approval | Pending |
| Raw simulation archives | Keep local for now; define lawful access route and integrity procedure; no blanket access promise | Presence verified for historical files; W4 audited separately |
| Third-party papers and datasheets | Cite and link; exclude PDFs without separate redistribution rights | Proposed restriction |
| Private paths and logs | Redact only in distinct public copies; preserve original hashes and transformation ledger | Pending review |

## Candidate attribution (UM; UTP after source verification)
Map data © OpenStreetMap contributors, available under the Open Database License (ODbL) 1.0. https://www.openstreetmap.org/copyright

Place readable attribution near network figures and in the geographic-data README; include the ODbL link. When public use of a derived database or produced work triggers ODbL sharing requirements, provide the required database or alterations under the applicable terms. No blanket MIT/CC BY licence for all mixed assets.

## Draft manuscript data availability wording (private-review status)
The simulations use fixed archived campus-network inputs and modelled request workloads. Source-code versions, experimental protocols, seed schedules, run receipts, and statistical result tables are retained in a private reproducibility deposit. The UM geographic inputs derive from OpenStreetMap and are subject to ODbL 1.0. Original UTP geographic acquisition records and software release permissions remain under review. A public repository and access conditions have not yet been established. Replace this provisional statement with verified repository/access information before submission; do not imply availability on request without author commitment and rights clearance.

## Author evidence needed
1. UTP road graph and hotspot CSV: confirm provider(s), extraction method (if remembered), whether hotspot names/coordinates were extracted, manually edited or sourced separately, and whether original scripts/cached query records are still available. Unknown is acceptable and should be recorded. Do not reacquire to replace frozen inputs.
2. Who owns the simulator/analysis code? Is release authorised by the rights-holder(s), including institution/coauthors where relevant? If authorised, select a separate code licence; no automatic assignment here.
3. Exact original acquisition query and generation scripts remain desirable for UM too. If unrecoverable, archive exact input bytes and document the limited ability to regenerate them from upstream.

The prior missing original queue extraction script remains a supplementary reproducibility limitation, not resolved by this licence review. R20 confirms historical file presence only, not a new hash verification of all 501,384 raw payloads. All frozen research outputs remain unchanged.
