# Deployment

Run your own erclair instance on a server.

!!! warning "Not production ready yet"
    Expect bugs and breaking changes. You expose an instance to the internet at your own risk. erclair is not a backup: keep your cards and your usual backup.

| Method | For |
|---|---|
| [Docker Compose](docker-compose.md) | Everything on one server |
| [Debian 13](debian.md) | One server, without containers, with your own S3 storage |
| [Kubernetes with Kustomize](kustomize.md) | An existing cluster, with your own PostgreSQL and S3 storage |
| [Kubernetes with Helm](helm.md) | A Kubernetes cluster, with PostgreSQL and the S3 storage included or your own |

To try erclair on your own machine, see [Local development](../getting-started/local-development.md) instead. For any other setup, the [services](../services/index.md) pages list what each one needs.

## What faces the internet

| Who connects | To | Ports |
|---|---|---|
| Browsers | The web app and the photos (S3), over HTTPS | 443, and 80 to redirect |
| Cameras | The FTP server | 2121, and 50000 to 50010 for the transfers. [Other ports](kustomize.md#how-cameras-reach-it) on Kubernetes |

Everything else stays private: the API, the worker, PostgreSQL and SFTPGo's HTTP port.
