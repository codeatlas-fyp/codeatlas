# Phase B and C0: cutoff criteria and TECH-017

The adapter can split validated cutoff text without constructing a historical RequirementVersion or claiming a complete edit timeline. Criteria retain source, cutoff, text fingerprint and an incomplete-timeline marker. A computed fingerprint identifies the text used; it is not independent historical verification.

Extractor version 0.1.0 remains the implementation default. It reproduces the packets on 28/28 keyed pairs [measured by the packet reproduction check]. Version 0.2.0 reproduces 26/28 [measured in the reproduction report]. AF-R03 changes from 1 to 17 criteria; 13/14 list items come from the archive's previous-value was: block. AR-05 changes from 1 to 3 [measured in that report]. Those counts do not establish historical correctness. The new acceptance review must decide whether superseded text should be excluded.

The source headers contain 11 archive and 17 REST-cache entries [measured in the recon].

C0 added the non-default-extractor guard, renamed snapshot `source` to `text_source`, and clarified fingerprint wording. Cutoff criteria are currently opt-in; the official configuration must explicitly document or default any adopted option before the authoritative run.

Tests: `test_criteria_packets.py`, `test_criteria_wiki.py`, `test_cutoff_text.py`, `test_criterion_provenance.py`, `test_cutoff_criteria.py`. Packet/ID changes require an explicit derived-input decision, not silent regeneration.
