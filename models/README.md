# models/

Local model weights for the inference service (`services/inference`). Weight files are
gitignored - only this README is committed.

Layout: `models/<plugin-name>/...` (the plugin reads `self.weights_dir`).

For every model you add, record here:

| Plugin | Files | Source / licence | Trained on | Date |
|---|---|---|---|---|
| gpu-selftest | none | built in | - | 2026-12-07 |
