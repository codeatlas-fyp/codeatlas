# View API for the React application (PR A1)

The React application renders what the backend decides. These read-only routes serialise the
view models in `src/codeatlas/views/` (moved unchanged from `web/views.py`), the same functions
the Jinja pages render. React must not recompute rule logic, historical ordering, evidence
attribution or identity resolution; it may sort, filter and format dates for display.

Every response is an explicit Pydantic model in `src/codeatlas/api/views.py` with a
`schema_version`. Layout values (SVG paths, x/y, CSS grid columns, bar widths) are left out.
Evidence `href` values are `http(s)` only, otherwise `null`. Every route is a `GET`.

| Route | Model | Built from |
|---|---|---|
| `GET /api/cases/{hash}/view` | `CaseViewV1` (`case-view-v1`) | `case_detail` |
| `GET /api/cases/{hash}/requirements/{key}/view` | `RequirementViewV1` (`requirement-view-v1`) | `requirement_view`, `history_provenance` |
| `GET /api/cases/{hash}/links/view` | `LinksViewV1` (`links-view-v1`) | `links_view` |
| `GET /api/evaluation-stages` | `EvaluationStagesV1` (`evaluation-stages-v1`) | `jobs.service.STAGES`, `_stage_message`, `_safe_failure_message` |

Replay hash grouping (G4) is done by the client from `GET /api/cases/{hash}/replay`.
The field-by-field schemas are in `/openapi.json`; React generates its types from it.

## Notes per route

**Case list (`GET /api/cases`).** Each summary is cached in memory, keyed by the bundle hash
and the size and modification time (ns) of `bundle.json` and `verdict.json`. Bundles are
hash-addressed and never rewritten, so the second call loads no bundle. Any change to either
file misses the cache and the bundle is loaded and verified again, so a tampered bundle is
still listed as corrupt. The cache lives in the API process and is not shared between stores.
The last four loaded cases are kept the same way, so the tabs of one case (view, links,
semantic runs, graph) load a ~7 MB bundle once instead of once per call. A case that fails its
check is never kept, and `/replay` always reads and verifies the files again.

**Case summary (list and case view).** `title` is the newest version's summary of the first key
that has one (`title_source: "requirement_version"`). A frozen bundle rebuilds no versions, so
its title is the first non-empty line of the first key's cutoff text
(`title_source: "cutoff_text"`, `title_note: "summary at cutoff"`). With neither, `title`,
`title_source` and `title_note` are `null`. The case list and case header print `title_note`
next to the title.

`origin` says where the evidence came from, read from the bundle only: `frozen` when it holds a
frozen Jira cutoff snapshot (`frozen_jira_cutoff`, frozen contract v4); otherwise `live` or
`fixture` from the source mode the evaluation recorded (`explicit source mode: ...` note);
otherwise `unknown`. It is never guessed from the repository name, so a frozen bundle from
before contract v4 is `unknown`. `origin_label` is the text to print ("Frozen historical
(offline)", "Live", "Fixture (sandbox)", "Origin not recorded"). A corrupt bundle is `unknown`.
`api/comparison.py` reads the source mode through the same helper (`cases.source_mode`).

**Case view.** `deciding_rule` (1 FAIL, 2 REVIEW, 3 UNKNOWN, 4 PASS) is the row of the verdict
table the view computes; if it ever disagreed with the stored verdict the route returns
`500 internal_error` rather than show an inconsistent page. `checks` keep the backend order
(violated, missing evidence, satisfied, not checked). A check that did not run in the ruleset
has `outcome`, `severity` and `required` set to `null`. Each of `requirements` carries the
page's `versions_label` and `approval_label`. A frozen key with a cutoff snapshot and no rebuilt
versions has `versions_label: "cutoff snapshot · versions not rebuilt"`, `latest_approved: null`
and `approval_label: "approval unknown"` (not `false` / "not approved"); the links view uses the
same `versions_label`. Other keys keep "N versions" and "latest approved" / "latest not approved".
Check names come from `views.check_name`. C9's name follows the C9 version in the verdict's
`ruleset_version`: C9@3 and older "Advisory: changed functions without a suggested requirement
link"; C9@4, C9@5 and C9@6 "Changed functions without a requirement link". `c9_rule_version` is
the bundle's value as recorded (`"3"` to `"6"`).

**Requirement view.** Events keep the page order; `at` is UTC and `at_label` is the page's text.
Version bands give `first_event_index` and `last_event_index` instead of grid columns.
Implementers carry `resolved: false` when the identity map does not know them; the name is
never guessed. The page shows one note; the JSON keeps `unresolved_note` (text that could not be
rebuilt) and `history_note` (frozen6 partial history) apart. `criteria` carries the criterion
provenance fields from PR #64 (`source`, `cutoff`, `text_sha256`, `timeline_complete`).

**Links view.** `suggestions_are_unverified` is always `true`: semantic suggestions are never
proof. Candidates carry raw `bm25_rank`, `dense_rank` and `fused_score`. A candidate without a
trace link has state `UNRESOLVED`, as on the page. `/graph` and `/semantic-runs` are unchanged.

**Evaluation stages.** The 13 stages in service order. `queued` and `complete` have no label in
`jobs.service`, so the API names them "Queued" and "Completed" (plan GAP-S1). Each failure code
has its service message and an action: `reconnect_jira`, `reconnect_github`,
`check_repository`, `refresh_prs`, `submit_again` or `none` (`worker_lost` is terminal; the
`evaluation_failed` fallback names no single action). A job code not in the list uses
`fallback_failure_code`.

## Errors

Every `/api` error has one shape: `{"error": {"code", "message", "details"}}`.

- Case routes: `case_not_found` (404), `requirement_not_in_case` (404), `bundle_corrupt` (422).
- Other routes now return the route's own code as `error.code` (for example
  `pull_request_not_open`), not `request_rejected` with the code nested in `message`.
  Coded 502 errors (`github_unavailable`, `invalid_pull_request_metadata`) are returned as such
  instead of a generic `internal_error`. Plain-text details keep `request_rejected`.
- FastAPI request-validation errors (422 with `{"detail": [...]}`) are not changed by A1.

## The React routes

`GET /app/{path}` returns the React `index.html` for every deep link (for example
`/app/cases/<hash>/links`), so a refresh or a bookmark works. Assets stay under
`/static/application/`. Unknown `/api/...` paths still get the JSON error, never the index.

## Open gaps (not changed in A1; need a team decision)

- **GAP-V1** Resolved by the UI audit (2.4): see the case view notes.
- **GAP-W1** Resolved by the UI audit (2.5): C9 is named by the rule version that ran.
- **GAP-P1** Evidence notes, timeline details and implementer names fall back to the commit
  author's git email when the commit has no GitHub login. The pages already show this; the
  JSON repeats it for parity. A decision is needed before the UI may show any email.

## Tests

- `tests/unit/test_api_views.py` and `tests/integration/test_api_views_frozen.py` compare the
  JSON with the view models (`tests/view_parity.py`) for the committed fixture, the sample
  bundle, a no-key case, a multi-key case, frozen6 (REST and mail-archive history), C9@5
  undetermined and a C9@5 two-key case with criterion provenance, plus tampered and unknown
  bundles. They also check that no response holds a token field or a non-http(s) href.
- `tests/unit/test_api_stages.py` covers G5, `tests/unit/test_api_errors.py` every documented
  submit error code, `tests/unit/test_spa_fallback.py` the `/app` fallback, and
  `tests/unit/test_views_module.py` the module move.

## How React uses these routes (UI audit fixes)

**Graph tab (`/graph`).** Real graphs have about 11,000 nodes and 15,000 edges (5 to 10 MB), so
the tab parses the response once and builds one index (nodes by id, incoming and outgoing edges
by id). It starts in a focus view: the change, every entity it `CHANGES`, requirement →
criterion (`HAS_CRITERION`), both ends of every `TRACE` edge, and one hop of `CALLS` callers and
callees of the changed entities. It shows "Showing N of M nodes". Each selected node offers
"Show neighbours" (one hop of `CALLS` and `IMPORTS`) and "Hide"; a search over every node (id,
entity, file) adds the picked node and selects it. "Show all nodes" is offered only when the graph
has fewer than 300 nodes. The node and edge tables cover the whole graph, 50 rows a page, with a
kind filter and a search. Status, limitations, kind filters, keyboard selection (Enter or Space)
and the side panel are kept; the tab never shows source code.

**Case list.** `GET /api/cases` is loaded once per page load by a shared provider
(`src/app/cases.tsx`); the sidebar, Overview, Cases and Compare read the same answer. The sidebar
shows a small "Loading…" and never holds back the page. When a run page sees a finished
evaluation whose bundle is not in the list, the list is loaded once more (the old list stays shown
meanwhile).

**Origin and title.** Every case card (Overview, Cases), the case header and each Compare column
show `origin_label` as a tag, and Compare has an Origin row. A title with a `title_note` shows the
note after it ("summary at cutoff"). Cases has an origin filter built from the origins in the
list; React keeps no list of origins. The fixture banner says fixture mode applies to new
evaluations only: "Fixture mode: new evaluations use recorded sandbox data. Stored cases keep
their own origin." The case overview prints each requirement's `versions_label` and
`approval_label` as sent.

**Compare: comparability gate (PR #67 review, option A; no backend change).** For the two
picked cases, Compare finds each case's evaluation id in `GET /api/evaluations` (the first job
whose `bundle_hash` is the case's hash). With both ids it calls
`GET /api/evaluations/compare?before=<id>&after=<id>`, and that answer is the only authority on
comparability: the page shows `directly_comparable` and every item of `limitations` exactly as
returned. When either id is missing (frozen real cases have no evaluation, so this is expected
for them), or the call fails (including `404 evaluation_not_found` and
`409 evaluation_incomplete`), the page says "Comparability cannot be verified" with the reason or
the error code, and never says the cases are compatible. The side-by-side table stays, marked as
for reading only when comparability is not verified. The endpoint and its contract are unchanged.

**Trace links: semantic run labels.** Two run statuses are shown in plain words: `fallback` as
"BM25 only: dense rankers did not run" and `unavailable` as "No semantic run recorded", with the
API's `reason` under the label and the raw status in a `title` attribute. Every other status
(`accepted`, `review`, `abstained`, ...) is shown as sent, never relabelled. Each ranker is a chip
("bm25 ok", "minilm unavailable") followed by its model id and reason.

**Tables.** No table widens the page at 1280 or 1440 px: cards and grid columns may shrink,
`.tablebox` scrolls a wide table inside its card, long ids in table cells wrap anywhere, and the
suggestions and links tables on Trace links keep their first column in view (`sticky1`).

**Project page.** The catalogs (`/api/jira/projects`, `/api/github/repositories`) are read only
after `/api/setup` answers, and not at all in live mode while a connection is missing. The page
then shows "Connect Jira and GitHub first" with a link to Connections, and each connection's
state from `/api/setup` (`jira.connected: ...`) as small meta text.

**Compare with previous run.** The Evaluations list and a finished Run page offer "Compare with
previous run" when the same repository and pull request has an earlier evaluation with a bundle.
It opens `/app/evaluations/compare?before=<id>&after=<id>`, which calls
`GET /api/evaluations/compare` and shows exactly what it returns: `directly_comparable`, every
item of `limitations`, every field of `before` and `after`, each finding's `change` label as sent
(`resolved`, `new`, `not_comparable`, ...), and `graph_note` and `semantic_note`. An API error
is shown as sent.
