# Externally hosted data

The repository holds every dataset, result and script needed to verify the reported results. Large raw archives are hosted outside GitHub, because they exceed GitHub's file-size limits or would bloat the repository's history. `provenance/EXTERNAL_FILES.csv` lists each one with its SHA-256 and size, and `provenance/ORIGINAL_MANIFEST_COVERAGE.csv` lists every individual file inside them that an original checksum manifest names.

| File | Size | Needed for |
|---|---|---|
| `W5_FINAL_MECHANISM_EVIDENCE.zip` | 51 MB | Receipt-level check of Experiments 1–3 (7,248 receipts) |
| `W5A_COMPLETE_PILOT_144.zip` | 63 MB | W5A pilot records |
| `W10_FULL_EVIDENCE.tar.gz` | about 2.3 GB | Raw evidence of the W4 computational reproduction (archive identifier W10), the designated auditable W4 dataset |
| `R18_19_W4_Pilot_Candidate_v1_REVIEW.zip`, `R18_20_W4_Confirmatory_Candidate_v1_REVIEW.zip`, `R18_20_AUDIT_20261205T175152_4744.json` | small | W4 original evidence (three files) kept as historical provenance |
| `W9_STEP06_EXPORT.zip` | 45 MB | Receipt-level check of Experiments 4–5 (6,720 receipts, each listed by path and hash) |
| `W9_v0.3_FROZEN_RELEASE_REMAINDER.zip` | 2 MB | The 25 remaining files of the W9 release record, each listed by path and hash |

`W5A_COMPLETE_PILOT_144.zip` contains 144 copies of the UTP road graph, which is derived from OpenStreetMap; those copies are under the ODbL 1.0 (map data © OpenStreetMap contributors), the rest of the deposit under CC BY 4.0.

Third-party datasets are not redistributed. Obtain them from their own records:

- ESOGU-ML5EV, version 1.0.0: https://doi.org/10.5281/zenodo.14912892 (Apache-2.0). The copy used here had SHA-256 `599d0f37…`.
- RealLabHH emoin booking records: https://doi.org/10.5281/zenodo.14831830.

## When an archive is accepted

`verification/external_archives.py` holds the one set of rules that the fetch script, `verify_all.py --external` and the negative controls all use. An archive is accepted only if:

- its SHA-256 and size equal the registered values, where registered;
- where a member list exists (both W5 archives and both W9 archives), it is a readable ZIP whose members are exactly the listed paths, each present once with the listed SHA-256. A missing, altered, renamed, duplicated or additional member, an encrypted member, a link or an unsafe path rejects the whole archive.

A file name alone never makes a file acceptable. A file under an expected name that fails is reported as a conflict and fails the check. A correct archive under another name is found by its content. With `--external`, a required archive that is missing fails; it is not passed over.

## The two W9 archives

The W9 receipts and release files exist as individual files listed by path and hash. `provenance/build/assemble_w9_archives.py` builds the two archives from the original folders. It stops without writing if any file is missing, altered, present in conflicting copies, or if a receipts folder holds an unlisted file. It writes uncompressed ZIPs in sorted order with a fixed timestamp, so the same files always give the same bytes, checks the result and records the container SHA-256 and size. `provenance/build/set_release_identifiers.py` enters those values, and the Zenodo DOI, in this register.

## Getting and checking the files

The archives are to be deposited on Zenodo. Once the record is public, its DOI and file URLs are entered in `provenance/EXTERNAL_FILES.csv` and the files can be downloaded and checked with:

```
python verification/fetch_external_data.py --download
python verification/verify_all.py --external external_data
```

With copies already on disk, in any folder and under any names:

```
python verification/fetch_external_data.py --from <folder>
python verification/verify_all.py --external external_data
```

The fetch script writes each archive under a temporary name, checks it, and keeps it only if it passes; anything else is deleted. The external checks then confirm, among other things, that all 7,248 W5 receipts match the endpoint table and the historical ledger, and that each of the 6,720 W9 receipts carries the job record of the bound registry and a validated archive.

The original W4 raw execution receipts are not available anywhere and cannot be downloaded. The W4 computational reproduction stands in for audit purposes only (`docs/provenance_and_limitations.md`).
