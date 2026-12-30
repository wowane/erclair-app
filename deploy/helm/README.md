# erclair Helm chart

Deploys erclair on Kubernetes: the **web app, the API, the worker** and the **FTP server (SFTPGo)** cameras upload to.

**Follow the [installation guide](../../docs/deployment/helm.md)**: secrets, certificates, Ingress, volumes, update and troubleshooting.

| File | Contains |
|---|---|
| [`values.yaml`](values.yaml) | Every value, with its default and what it does |
| [`examples/all-in-one.yaml`](examples/all-in-one.yaml) | Example of a typical instance: PostgreSQL and SeaweedFS included, one wildcard certificate |

PostgreSQL and the S3 storage are optional subcharts, `postgres.enabled` and `seaweedfs.enabled`. Leave them off to connect erclair to yours.

After a change to the chart, run `make lint-helm` from the root of the repository, and increase `version` in `Chart.yaml`.
