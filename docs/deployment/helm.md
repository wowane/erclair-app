# Kubernetes with Helm

The repository provides a [Helm](https://helm.sh) chart for erclair's services: the web app, the API, the worker and the FTP server (SFTPGo). It fits into your cluster: your Ingress controller, your StorageClass, and the tools you already use for secrets and certificates.

For **PostgreSQL** and the **S3 storage**, choose for each one:

- **The chart deploys it**, next to erclair, and generates its passwords.
- **You already have it**: you only tell erclair how to connect.

Both are off by default. The steps below cover the two choices.

## Before you start

- A cluster with **x86-64** nodes (the published images do not support ARM), an Ingress controller and a default StorageClass. k3s has both.
- `kubectl`, Helm and Git on your machine.
- These DNS records:

    | Name | For |
    |---|---|
    | `photos.example.com` | The web app |
    | `s3.example.com` | The photos, which browsers load directly (when the chart deploys the S3 storage) |
    | `ftp.example.com` | The cameras |

- Your usual way to provide [secrets](#secrets) and [certificates](#certificates), such as External Secrets and cert-manager. The guide does not install any. Certificates are recommended, but [optional](#without-tls).
- These TCP ports open in your firewall: `443`, `30021` and `30000-30010`.

## 1. Get the chart

```bash
git clone https://github.com/wowane/erclair-app.git
cd erclair-app
helm repo add seaweedfs https://seaweedfs.github.io/seaweedfs/helm
helm repo add groundhog2k https://groundhog2k.github.io/helm-charts/
helm dependency build deploy/helm
```

The last command downloads the PostgreSQL and SeaweedFS charts. Helm needs them even when they are off. Run every command below from this folder.

## 2. Configure

Start from the default values:

```bash
cp deploy/helm/values.yaml my-values.yaml
```

The file describes every value. Change the ones below in place, and leave the others as they are.

### Addresses, secrets and certificate

```yaml
api:
  env:
    API_PUBLIC_URL: https://photos.example.com
    API_FTP_PUBLIC_HOST: ftp.example.com  # what photographers type in their camera
  secret:
    existingSecret: erclair

worker:
  secret:
    existingSecret: erclair

web:
  ingress:
    enabled: true
    className: ""  # empty: the cluster's default
    tls:
      secretName: wildcard-tls

sftpgo:
  env:
    SFTPGO_FTPD__BINDINGS__0__FORCE_PASSIVE_IP: 203.0.113.10  # the public IPv4 address behind ftp.example.com
  secret:
    existingSecret: erclair
  tls:
    secretName: wildcard-tls  # empty: plain FTP
```

`erclair` and `wildcard-tls` are the names of Secrets you provide in the [next step](#3-provide-the-secrets). For your Ingress controller, see [Ingress](#ingress).

### PostgreSQL

**The chart deploys it:**

```yaml
postgres:
  enabled: true
```

Its passwords are generated.

**You already have it:** prepare the [`sftpgo` role and schema](../services/postgresql.md#prepare-the-sftpgo-schema) in your database, then:

```yaml
api:
  env:
    API_DATABASE_URL: postgresql+psycopg://erclair:$(DB_PASSWORD)@postgres.example.com:5432/erclair

worker:
  env:
    WORKER_DATABASE_URL: postgresql://erclair:$(DB_PASSWORD)@postgres.example.com:5432/erclair

sftpgo:
  env:
    SFTPGO_DATA_PROVIDER__HOST: postgres.example.com
```

Leave `$(DB_PASSWORD)` as it is: the pod replaces it with the secret.

### S3 storage

**The chart deploys it** (SeaweedFS):

```yaml
seaweedfs:
  enabled: true
  s3:
    ingress:
      className: traefik  # your Ingress controller: cannot be empty
      host: s3.example.com
      tls:
        - secretName: wildcard-tls
          hosts: [s3.example.com]
```

Its keys are generated.

**You already have it:** create a private [bucket](../services/s3.md) that browsers reach over HTTPS, then:

```yaml
api:
  env:
    API_S3_ENDPOINT: https://s3.example.com
    API_S3_PUBLIC_ENDPOINT: https://s3.example.com

worker:
  env:
    WORKER_S3_ENDPOINT: https://s3.example.com
```

If they differ, also change the region and the bucket name, in both services.

Any other variable of a [service](../services/index.md) goes under its `env`, with the name its page gives.

## 3. Provide the secrets

Create the Secret `erclair` in the namespace `erclair`, with the tool you already use (External Secrets, Sealed Secrets, SOPS, Vault…) and these keys:

| Key | Value |
|---|---|
| `API_ADMIN_PASSWORD` | The password you will sign in with, as `admin` |
| `API_SECRET_KEY` | A long random value |
| `API_SFTPGO_ADMIN_PASSWORD`, `SFTPGO_DEFAULT_ADMIN_PASSWORD` | One random password, the same in both |
| `API_SFTPGO_SERVICE_PASSWORD`, `WORKER_SFTPGO_PASSWORD` | Another one, the same in both |

Add these only for what the chart does not deploy:

| Key | Value |
|---|---|
| `DB_PASSWORD` | Your PostgreSQL: the password of the role `erclair`. It goes into a URL: percent-encode its special characters |
| `SFTPGO_DATA_PROVIDER__PASSWORD` | Your PostgreSQL: the password of the role `sftpgo` |
| `API_S3_ACCESS_KEY_ID`, `API_S3_SECRET_ACCESS_KEY` | Your S3 storage: the keys of the API |
| `WORKER_S3_ACCESS_KEY_ID`, `WORKER_S3_SECRET_ACCESS_KEY` | Your S3 storage: the keys of the worker, which can be the same |

!!! danger "Keep these values"
    Do not change `API_SECRET_KEY`, `API_SFTPGO_ADMIN_PASSWORD` or the database passwords once erclair has started.

No such tool, or Secrets with other names and keys? See [Secrets](#secrets).

Provide the TLS Secret `wildcard-tls` in the same namespace: see [Certificates](#certificates). SFTPGo waits for it before starting.

## 4. Start

```bash
helm upgrade --install erclair deploy/helm --namespace erclair --create-namespace -f my-values.yaml --wait --timeout 10m
helm test erclair --namespace erclair
```

The first installation takes a few minutes. Meanwhile, the API, the worker and SFTPGo restart until PostgreSQL is ready. The test can show the storage as `unreachable` or `missing` for one more minute: its result is cached.

Open `https://photos.example.com` and sign in as `admin`, with `API_ADMIN_PASSWORD`. **Administration → Status** shows whether every service answers. Then [create a photographer](../getting-started/first-photo.md#2-create-a-photographer) and type the FTP settings erclair shows into the camera.

## Secrets

The guide puts every key in one Secret. Each pod only receives the keys of its own service, so you can also split them: one Secret per service, each named in its `existingSecret`.

For `api`, `worker` and `sftpgo`:

| You have | Set |
|---|---|
| A Secret with the keys above, from any tool | `secret.existingSecret` |
| Some keys in other Secrets, under other names | `secret.refs`, for those keys |
| No tool for secrets | `secret.values`: the chart creates the Secret. Keep these values in a file you never commit |

`refs` goes with either of the others:

```yaml
worker:
  secret:
    existingSecret: erclair
    refs:
      DB_PASSWORD: {name: my-database, key: password}
```

The objects of your tool, such as an `ExternalSecret` or a `SealedSecret`, can be installed with the release: list them in `extraObjects`. The pods wait until the Secret exists. When a value changes later, restart them yourself, or with a tool such as Reloader through `deploymentAnnotations`.

### Generated by the chart

With `postgres.enabled` and `seaweedfs.enabled`, the chart creates these Secrets on the first installation. Later updates keep their values, and uninstalling the release keeps the Secrets, as it keeps the volumes: the data needs the same passwords.

| Secret | Keys |
|---|---|
| `erclair-postgres` | `POSTGRES_PASSWORD` (its administrator), `DB_PASSWORD`, `SFTPGO_DB_PASSWORD` |
| `erclair-seaweedfs` | `API_ACCESS_KEY`, `API_SECRET_KEY`, `WORKER_ACCESS_KEY`, `WORKER_SECRET_KEY` |

!!! warning "Argo CD"
    Argo CD renders the chart without reading the cluster, so it would generate new passwords on every sync. Set `postgres.generateSecret` and `seaweedfs.generateSecret` to `false`, and provide these two Secrets yourself, with letters and digits only. Do the same with any tool that runs `helm template`.

## Certificates

The chart does not issue certificates: it reads TLS Secrets (`tls.crt`, `tls.key`) from the namespace of erclair. Provide them with cert-manager, or any other solution.

| For | Name | Value |
|---|---|---|
| The web app | `photos.example.com` | `web.ingress.tls.secretName` |
| The photos, when the chart deploys the S3 storage | `s3.example.com` | `seaweedfs.s3.ingress.tls` |
| The cameras, over FTPS | `ftp.example.com` | `sftpgo.tls.secretName` |

One wildcard certificate can serve all three, as in this guide, or each can have its own. Browsers must trust the first two: otherwise they do not show the photos.

With cert-manager, the annotations of its issuer go in `web.ingress.annotations` and `seaweedfs.s3.ingress.annotations`. FTP has no Ingress: its certificate needs a `Certificate` object, which can go in `extraObjects`.

A renewed certificate needs no restart: SFTPGo looks for a new file every 8 hours, and Ingress controllers follow the Secret.

If a load balancer or a proxy in front of the cluster holds the certificate, set `web.ingress.tls.enabled: false`, leave `seaweedfs.s3.ingress.tls` empty, and keep the `https://` addresses.

### Without TLS

!!! danger "Not recommended"
    Passwords, sessions and photos travel unencrypted. Keep it for a trial or a trusted network. Passkeys, and saving photos straight to a phone's gallery, do not work: browsers require HTTPS for them.

```yaml
tls:
  enabled: false

api:
  env:
    API_PUBLIC_URL: http://photos.example.com

sftpgo:
  tls:
    secretName: ""
```

Leave `seaweedfs.s3.ingress.tls` empty, remove any annotation that limits an Ingress to HTTPS (such as Traefik's `websecure`), and open port `80` instead of `443`. The web app and the photos are then served over HTTP. FTPS is independent: with a certificate in `sftpgo.tls.secretName`, cameras can still use it.

## Ingress

`web.ingress` exposes the web app. When the chart deploys the S3 storage, `seaweedfs.s3.ingress` exposes the photos: its values are described in `values.yaml`. FTP has [its own Service](#how-cameras-reach-the-ftp-server).

The host of the web app is the one of `API_PUBLIC_URL`, unless you set `web.ingress.host`. Set what your controller needs:

| Cluster | Values |
|---|---|
| k3s | `web.ingress.enabled: true` |
| Traefik, HTTPS only | The annotation `traefik.ingress.kubernetes.io/router.entrypoints: websecure`, in `web.ingress.annotations` and `seaweedfs.s3.ingress.annotations` |
| Another controller | `web.ingress.className`, `web.ingress.annotations` |
| Certificate held by the cloud load balancer | `web.ingress.tls.enabled: false`, and the annotations of your cloud |
| Controller that needs a NodePort Service | `web.service.type: NodePort`, `web.service.annotations` |
| Gateway API | `web.httpRoute.enabled: true` and `web.httpRoute.parentRefs`, instead of the Ingress |

## How cameras reach the FTP server

FTP does not go through an Ingress. It uses one port to connect, and a **passive** range for the transfers.

| | NodePort (default) | LoadBalancer |
|---|---|---|
| For | A node with a public address, such as a single-node k3s | A cloud provider, MetalLB |
| `sftpgo.ftpService.type` | `NodePort` | `LoadBalancer`, and its `annotations` |
| `API_FTP_PUBLIC_PORT` | `30021` | `2121` |
| `SFTPGO_FTPD__BINDINGS__0__FORCE_PASSIVE_IP` | The node's address | The load balancer's address |
| Ports to open | `30021`, `30000-30010` | `2121`, `30000-30010` |

Only the node that runs SFTPGo answers (`externalTrafficPolicy: Local`), so that SFTPGo sees each camera's own address. With several nodes, pin it with `sftpgo.nodeSelector` to the one `ftp.example.com` points at, before the first start.

NodePorts are reserved cluster-wide: if one is taken, change `sftpgo.ftpService.nodePort` and `API_FTP_PUBLIC_PORT`, or `sftpgo.ftpService.passivePorts`.

## The volumes

SFTPGo's volume holds the uploads not imported yet. **Choose before the first start.**

| You want | Set, under `sftpgo.persistence` |
|---|---|
| The cluster's default StorageClass | Nothing |
| Another StorageClass | `storageClass`, `size` |
| A PersistentVolume created by hand | `storageClass: "-"`, `volumeName` |
| Your own claim | `existingClaim` |

The claim stays when the release is uninstalled, unless `retain` is `false`.

PostgreSQL and SeaweedFS have their own: `postgres.storage` and `seaweedfs.allInOne.data`. Both stay when the release is uninstalled.

## Good to know

- **One release per namespace:** the published web image reaches the API as `http://api:5000`, so that Service keeps its name.
- **Do not scale** the API, the worker or SFTPGo: two workers would process the same files. Only `web.replicas` can change.
- **Camera transfers:** without `sftpgo.tls.secretName`, the FTP password and the photos travel unencrypted. With `sftpgo.tls.mode: 1`, plain FTP is refused: check first that your cameras accept the certificate.
- **Your own SFTPGo:** `sftpgo.enabled: false`, then `API_SFTPGO_URL` and `WORKER_SFTPGO_URL`. Run it with [this configuration](../services/sftpgo.md).
- **The PostgreSQL the chart deploys stays in version 19.** Do not change the major version in `postgres.image.tag` alone: dump the database, then restore it in the new version.
- **Your own registry:** `image.registry` for the three erclair images, or `image` in one service. The images keep their path, `wowane/erclair-app/…`, unless you change `repository`. `sftpgo.image`, `postgres.image` and `seaweedfs.global.imageRegistry` are separate.
- **Labels and annotations:** each service (`api`, `worker`, `web`, `sftpgo`) has `labels` and `annotations` for its Deployment, `podLabels` and `podAnnotations` for its pods. `commonLabels` and `deploymentAnnotations` apply to all of them.
- **Client addresses** in the audit trail need `API_TRUSTED_PROXIES` under `api.env`, with your cluster's pod range. See [Client address](../administration/audit.md#client-address).
- **Monitoring:** for the Prometheus Operator, dashboards and alerts, see [`deploy/monitoring`](https://github.com/wowane/erclair-app/tree/main/deploy/monitoring).

## Update

Read the [release notes](https://github.com/wowane/erclair-app/releases) and back up. Then take the new release of the repository and run:

```bash
helm dependency build deploy/helm
helm upgrade erclair deploy/helm --namespace erclair -f my-values.yaml --wait --timeout 10m
```

`my-values.yaml` is a copy of the defaults of the release you installed, image versions of SFTPGo and PostgreSQL included: before updating, compare it with the new `deploy/helm/values.yaml` and bring over what changed.

The erclair images follow `appVersion` in `Chart.yaml`, unless you set `image.tag`. The API migrates the database when it starts.

## Back up

With your own tools: the **database** (application and FTP accounts), the **photos** and the **Secrets**. When the chart deploys PostgreSQL and the S3 storage, the first two are on the cluster's volumes: copy them elsewhere.

With the PostgreSQL of the chart:

```bash
kubectl -n erclair exec erclair-postgres-0 -c postgres -- pg_dump -U postgres -Fc erclair > erclair.dump
```

Uninstalling the release keeps the volumes. The Secrets the chart generated stay too. Keep yours: a new installation needs the same passwords.

## If something goes wrong

```bash
kubectl -n erclair get pods,events
kubectl -n erclair logs deploy/erclair-api
```

| Symptom | Check |
|---|---|
| Helm says a value `is required` | That value, in `my-values.yaml` |
| Pods stay `Pending` | An x86-64 node is available, and the volumes are bound (`kubectl -n erclair get pvc`) |
| Pods stay in `ContainerCreating` or `CreateContainerConfigError` | The Secret named in `kubectl -n erclair describe pod` exists, with every key |
| Helm says a Secret `exists and cannot be imported` | You created `erclair-postgres` or `erclair-seaweedfs` yourself: set its `generateSecret` to `false` |
| The API and the worker cannot sign in to PostgreSQL | The Secret `erclair-postgres` was deleted while its volume was kept: restore it from your backup |
| Signing in brings you back to the sign-in page | The address in the browser is the one of `API_PUBLIC_URL`, with the same `https://` or `http://` |
| `sftpgo` restarts, with your own PostgreSQL | The `sftpgo` role and schema exist, and its password is right. A database that requires TLS needs `SFTPGO_DATA_PROVIDER__SSLMODE: "1"` |
| Photos do not load, the rest works | `https://s3.example.com` opens from a browser, with a certificate it trusts |
| The camera cannot connect | `ftp.example.com` points at the node that runs SFTPGo, and port `30021` is open |
| The camera connects but cannot send | The passive address is the public one, and ports `30000-30010` are open |
| `provided port is already allocated` | Another Service uses that NodePort |
