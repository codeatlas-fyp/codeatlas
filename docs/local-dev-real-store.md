# Local real-case store (UI demo and readiness only)

This section belongs with `docs/local-dev.md` (branch `docs/local-dev-setup`); it is a separate
file only so the two branches do not both add that file. Move it into `docs/local-dev.md` once
both are merged.

`scripts/build-real-store.ps1` builds a bundle store from the 28 real frozen cases in
`codeatlas-eval`, so the React UI can be checked on real data.

> Demo/readiness store for the UI only. NOT the official V2 run. Must not feed any run record,
> score or decision.

The script writes that sentence, the codeatlas SHA, the flags and the exact command into
`DEMO_STORE_README.txt` in the store.

## What you need

- `codeatlas-eval` with `eval\cases\<case>\sources\` unpacked for every case (the sources come
  from the Drive zips).
- Clones of `airflow`, `arrow` and `spark` under `eval\repos`. A blobless clone with missing
  objects stops the script. A clone that still has `partialclonefilter=blob:none` but holds every
  object (git prints nothing as missing) is accepted, with a note.

## Build

```powershell
.\scripts\build-real-store.ps1 -C9Version 6
```

| Parameter | Default | Meaning |
| --- | --- | --- |
| `-EvalRepo` | `D:\FYP\codeatlas-eval` | The evaluation repository. |
| `-Repos` | `<EvalRepo>\eval\repos` | Where the `airflow`, `arrow` and `spark` clones are. |
| `-Out` | `D:\FYP\codeatlas-local\demo-store` | The store. Refused inside this repository, inside `codeatlas-eval`, or with a `run`, `runs` or `stores` folder in its path or inside it (official runs use those names). |
| `-C9Version` | none (required) | The C9 rule version, for example `6`. |
| `-CriteriaExtractor` | `criteria@0.2.1` | The cutoff criteria extractor. |
| `-CopyToCompose` | off | Copy the store into the running Compose stack instead of building. |

For every case folder `AF-*`, `AR-*` and `SP-*` (`AF-D01` is skipped) it runs:

```powershell
uv run codeatlas collect-frozen --case <case> --repo-path <repos>\<airflow|arrow|spark> `
  --store <Out> --frozen-history --cutoff-criteria --criteria-extractor <CriteriaExtractor> `
  --c9-rule-version <C9Version>
```

Each collection gets a new run id, so a rebuilt case has a new bundle hash. The script therefore
refuses an `-Out` that already holds bundle folders: use a new folder, or empty it first.

Exit codes 0, 1 and 2 mean a verdict was produced (PASS, FAIL, REVIEW or UNKNOWN); any other code
is a failure. The script prints one line per case (id, exit code, bundle hash, verdict, seconds),
the verdict counts, and writes `results.csv` and one log per case under `<Out>\logs`.

## Copy into Compose

With the stack running:

```powershell
.\scripts\build-real-store.ps1 -C9Version 6 -CopyToCompose
```

This runs, for every `<hash>` folder in the store:

```powershell
docker compose --env-file .env.compose cp <Out>\<hash> api:/data/bundles/<hash>
```

## Privacy

The store stays outside the repository. The bundles hold contributor logins, so screenshots of
the UI on these cases stay private. Never commit the store, its logs or screenshots.
