# G11 extractor decision — final affected set

G11: GREEN [verified by running]. W9/W10 may proceed only after this record and the committed regression tests exist. Final affected cases: AF-03, AF-R03, AR-05. Exactly 23 other keyed packet folders reproduce committed criteria.csv bytes, including header, row ordering and line endings; SP-03/SP-04 have no key/criterion packet and remain unchanged, giving 25 unaffected cases out of 28. This supersedes the earlier expectation of 26 unaffected cases.

## AF-03: two distinct historical observations

1. Created email g6w3srf5kztb907sdcvv116b5smqb47h, 24 Oct 2019: its description independently matches the previous-value block carried by the later Updated notice [verified by running].
2. Updated email l91f3oqql59ty4css6rsy079bpllp26c, 11 Dec 2019: a Description field carries current paragraphs, then an exact two-space standalone was: marker, then previous paragraphs, then a bounded quoted Jira issue header and current-description copy [read from source; verified by running].

Different Message-IDs and source hashes are in g11-independent-evidence.json and extractor-archive/manifest.json. These are distinct creation/update observations from the same system, not independent proof of complete history or edit-event timing. The cutoff text and frozen JSON corroborate these messages but are derived representations and are not counted as additional independent observations.

AF-03 cutoff source lines 7-13 contain the title and active description: dynamic configuration paths, runtime environment variables for Yarn, and SparkSubmitHook propagation to Popen. Lines 15-22 are the previous-value notice: older Hadoop/YARN configuration explanation, replication instructions, and a suggested line-level fix. Lines 25-39 are the quoted issue notification, including another copy of current text.

criteria@0.1.0 and 0.2.0 both include all three regions, yielding 17 criteria. Narrowed criteria@0.2.1 keeps lines 7-13, excludes the bounded previous-value block and quoted notification, yielding seven criteria. A byte-identical AF-03 packet would retain proven superseded/duplicate notice text. Therefore the third-case branch of Saleha's instruction applies; do not force packet identity. Full private text of every criterion from each version is recorded in extractor-archive/AF-03-version-texts.json.

## Narrowing and safeguards

Only explicit text_source=apache_mail_archive enables exclusion. REST and unknown sources are untouched. Require the exact line-anchored two-space marker after a blank line outside literal blocks, followed by a separated quoted title, underline, blank quote, matching Jira Key, matching Apache URL, Project field and a nonempty quoted body. Multiple/ambiguous/incomplete notices are preserved. The contiguous quoted body establishes the end: any following unquoted criterion is preserved. Source is explicitly propagated by CutoffRequirementText; no source is inferred from a ticket name.

## AF-R03 and AR-05

AF-R03 cutoff lines 7-13 retain Dataflow deprecation requirements. Previous BigQuery items and the bounded quoted notification are excluded. Counts 0.1.0=1, 0.2.0=17, 0.2.1=1; the cleaned criterion content is unchanged from the validated result [verified by running].

AR-05 is independently REST-sourced. Its cutoff text names two numbered active requests: warn about unsupported legacy keywords; warn about legacy mode and/or change the default. No previous-value notice occurs. Wiki extraction yields the introductory criterion plus the two numbered requests (1 -> 3); no archive cleaning occurs [read from source; verified by running].

## Approval boundary

Extend the official derived-input approval to AF-03. All regenerated packets remain only under phasee/packets-regen/{AF-03,AF-R03,AR-05}; none is used in scoring. Reference compatibility is identifiers-only, recorded by the previous K2 audit and the ID-change table. ID reuse does not imply unchanged semantics. Original frozen packets and references remain unchanged.

## Reproduction and checks

Run tools/g11_verify.py with the application venv Python, -I -B. It checks exact historical cutoff text identity, every committed packet byte, the exact affected set, distinct archive Message-IDs and previous-block identity. It reads no governance labels. g11-tests.xml records 48 passing splitter/cutoff-source tests, including archive/REST/unknown sources, legitimate inline was:, literal blocks, bounded trailing criteria and malformed/wrong-key notices. Existing TECH-017 tests remain.
