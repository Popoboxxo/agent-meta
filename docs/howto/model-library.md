# Model Library

Which models, prices and exclusions a project sees, and how to update them.

## Master and consumer

| | Framework checkout (master) | Project with agent-meta embedded (consumer) |
|---|---|---|
| Models | `config/generated/model-registry.json` | `.meta-config/generated/model-registry.json` |
| Prices | `config/pricing-overlay.yaml` | `.meta-config/pricing-overlay.yaml` |
| Exclusions | `config/model-curation.yaml` | `.meta-config/model-curation.yaml` |

A consumer never writes into `.agent-meta/`: not with `--update-models`, not from the Admin UI. Commit the `.meta-config/` files.

## Choose a source

```yaml
# .meta-config/project.yaml
model-library:
  source: local      # local (default) | global
  entries:           # optional, always win for the same id
    - id: opencode-go/my-model
      provider: opencode-go
      input_cost_api: 0.5
      output_cost_api: 1.5
```

- `local`: only the project files apply. The first sync copies the framework state once and freezes it.
- `global`: the framework library applies; project files and then `entries` go on top.

Existing projects without the key become `local` with the first sync after the upgrade. Set `source: global` to keep following the framework.

Tier defaults (`tier-presets`, `model-tiers`) always follow the framework. If a tier model is missing from a `local` library, the sync warns and continues.

## Update

```bash
python3 .agent-meta/scripts/sync.py --update-models                    # live fetch into the project library
python3 .agent-meta/scripts/sync.py --update-models --adopt-upstream   # import the framework library once
```

`--adopt-upstream` needs `source: local`. It keeps `entries`, models that exist only locally, and prices or exclusions you changed. The project stays `local`.

In the master, the run also lists tier models that the fresh registry does not contain. Models that only the CLI on your machine knows are not written to the framework registry; a consumer library may contain them.

## Diagnose

`sync.py --health` reports `doctor.health.model-library`:

| Problem | Fix |
|---|---|
| `local-library-missing` | Run a sync. |
| `local-library-corrupt`, `local-library-too-small` | Run `--update-models`, or delete the file and sync. |
| `tier-model-missing` | Run `--update-models` or `--adopt-upstream`, or add the model to `entries`. |
| `submodule-dirty` | An older version wrote into the submodule. Back up the values, then `git -C .agent-meta checkout -- <files>`. |
