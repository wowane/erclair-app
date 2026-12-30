# Kubernetes with Kustomize

The repository provides a [Kustomize](https://kustomize.io) base for erclair's services, and an example overlay to copy for your instance.

| | Contains | You |
|---|---|---|
| `deploy/kustomize/base` | The web app, the API, the worker and the FTP server (SFTPGo) | Use it as is |
| `deploy/kustomize/overlays/example` | Your settings and secrets, the namespace, an Ingress, and optional patches for the FTP server | Copy and adapt it |

**PostgreSQL and the S3 storage are up to you**: an operator, a managed service, or what you already run. erclair only needs their address and credentials.

## Before you start

- A cluster with **x86-64** nodes (the published images do not support ARM), an Ingress controller and a default StorageClass.
- `kubectl` and Git on your machine.
- A **PostgreSQL** database that the cluster reaches. The version tested is 19.
- An **S3 bucket**, private and already created, with a key that can list, read, write and delete in it. Browsers load the photos from it directly: its address must be reachable **from the internet, over HTTPS**.
- Two DNS records:

    | Name | Points at |
    |---|---|
    | `photos.example.com` | Your Ingress controller |
    | `ftp.example.com` | The node that runs SFTPGo, or its load balancer ([how cameras reach it](#how-cameras-reach-it)) |

- These TCP ports open in your firewall: `443`, `30021` and `30000-30010`.

## 1. Prepare the database

SFTPGo needs its own role and schema before it starts. Follow [Prepare the `sftpgo` schema](../services/postgresql.md#prepare-the-sftpgo-schema) and keep both passwords: the application's role and `sftpgo`.

## 2. Copy the example

```bash
git clone https://github.com/wowane/erclair-app.git
cd erclair-app/deploy/kustomize/overlays
cp -R example my-instance
cd my-instance
```

Run every command below from this folder.

??? tip "Keeping the overlay in your own repository"
    For Argo CD, Flux or your own Git repository, copy only the `example` folder and replace `../../base` in `kustomization.yaml` with the address of the base:

    ```yaml title="kustomization.yaml"
    resources:
      - https://github.com/wowane/erclair-app//deploy/kustomize/base?ref=<release>
    ```

    Use a [release](https://github.com/wowane/erclair-app/releases) that contains `deploy/kustomize`, and the same one for the images.

## 3. Configure

In `kustomization.yaml`, set the release to run under `images`. Then fill in every value of `config/settings.env`:

| Key | Value |
|---|---|
| `PUBLIC_URL` | Address of the web app |
| `FTP_HOST`, `FTP_PORT` | What photographers type in their camera |
| `FTP_PASSIVE_IP` | The public IPv4 address behind `FTP_HOST` |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` | Your PostgreSQL, and the application's role |
| `S3_ENDPOINT` | Your S3 storage as the pods reach it, without the bucket name |
| `S3_PUBLIC_ENDPOINT` | The same storage as browsers reach it. With most providers, the same address |
| `S3_REGION`, `S3_BUCKET` | Your bucket |

Then put your web address in `ingress.yaml`, and adapt it to your controller. It expects the certificate in a TLS Secret named `erclair-tls`, which you provide the way you usually do.

Any other variable of a [service](../services/index.md) goes in `config/api.env`, `config/worker.env`, `config/web.env` or `config/sftpgo.env`. They are merged into the base's own `config.env`, variable by variable: write only what you add or change.

These files are not secret and can be committed. Passwords go in `secrets.env` only.

[E-mail](../administration/email.md) is easiest to set in the admin. To set it by variables instead, put them in `config/api.env`, except the SMTP password and the API key: uncomment `SMTP_PASSWORD` or `MAIL_API_KEY` in `secrets.env`.

## 4. Secrets

Create `secrets.env` with a random value in place of every `change-me`:

```bash
umask 077
while IFS= read -r line; do
  case $line in
    *=change-me) echo "${line%change-me}$(openssl rand -hex 24)" ;;
    *) echo "$line" ;;
  esac
done < secrets.env.example > secrets.env
```

Then replace the `from-your-database` and `from-your-provider` values with yours. In `DB_PASSWORD`, percent-encode special characters: it goes into a URL.

!!! danger "Never commit `secrets.env`"
    The folder's `.gitignore` excludes it. Keep a copy in a safe place, and do not change `SECRET_KEY` or `SFTPGO_ADMIN_PASSWORD` once erclair has started.

**With your own tool** (External Secrets, SOPS, Vault…): remove the `secretGenerator` block and have your tool create a Secret named `erclair-secrets`, in the same namespace, with the keys of `secrets.env.example`. Restart the pods yourself when a value changes.

## 5. Start

```bash
kubectl kustomize .    # check what will be applied: it prints the secrets
kubectl apply -k .
kubectl -n erclair get pods
```

The worker logs connection errors until SFTPGo and the API are ready, then recovers by itself.

Open `https://photos.example.com` and sign in with `ADMIN_LOGIN` and `ADMIN_PASSWORD` from `secrets.env`. **Administration → Status** shows whether every service answers. Then [create a photographer](../getting-started/first-photo.md#2-create-a-photographer) and type the FTP settings erclair shows into the camera.

## The FTP server

The base runs [SFTPGo](../services/sftpgo.md) as erclair needs it. What depends on your cluster is in the `patches` folder of the example: uncomment `patches:` in `kustomization.yaml`, then the lines you need.

### How cameras reach it

FTP does not go through an Ingress. It uses one port to connect, and a **passive** range for the transfers. SFTPGo announces the port it listens on, so passive ports must have the same number inside and outside the cluster.

| | NodePort (default) | LoadBalancer |
|---|---|---|
| For | A node with a public address, where SFTPGo runs | A cloud provider, MetalLB |
| Patch | None | `patches/ftp-loadbalancer.yaml` |
| `FTP_PORT` | `30021` | `2121` |
| `FTP_PASSIVE_IP` | The node's address | The load balancer's address |
| Ports to open | `30021`, `30000-30010` | `2121`, `30000-30010` |

Only the node that runs SFTPGo answers on the NodePorts (`externalTrafficPolicy: Local`). This lets SFTPGo see each camera's own address, and refuse a transfer that comes from another one. With several nodes, pin SFTPGo to the one `ftp.example.com` points at:

```yaml title="kustomization.yaml"
patches:
  - patch: |-
      apiVersion: apps/v1
      kind: Deployment
      metadata:
        name: sftpgo
      spec:
        template:
          spec:
            nodeSelector:
              kubernetes.io/hostname: my-node
```

Do it before the first start: with local storage, the volume stays on the node where it was created.

NodePorts are reserved cluster-wide: if one is taken, change the range in the `sftpgo-ftp` Service with a patch, **and** in `config/sftpgo.env`.

### Encrypt camera transfers

By default, the FTP password and the photos travel **unencrypted**. To offer FTPS, put a certificate valid for `ftp.example.com` in a TLS Secret named `erclair-ftp-tls`, then enable `patches/ftps.yaml`. See [FTPS](../services/sftpgo.md#ftps).

### Its volume

`sftpgo-data` holds the uploads not imported yet. It takes 20 GiB on the default StorageClass; to change that, adapt and enable `patches/storage.yaml` before the first start.

## Good to know

- **Do not scale.** The API, the worker and SFTPGo run one replica each. Two workers would process the same files.
- **Keep the Service name `api`** and add no `namePrefix`: the published web image reaches the API as `http://api:5000`.
- **Another namespace:** change it in `kustomization.yaml` and `namespace.yaml`.
- **Client addresses** in the audit trail need `API_TRUSTED_PROXIES` in `config/api.env`, with your cluster's pod range. See [Client address](../administration/audit.md#client-address).
- **Monitoring:** the pods carry `prometheus.io/*` annotations. For the Prometheus Operator, dashboards and alerts, see [`deploy/monitoring`](https://github.com/wowane/erclair-app/tree/main/deploy/monitoring).

## Update

Read the [release notes](https://github.com/wowane/erclair-app/releases) and back up. Then update the base (`git pull`, or its `ref`), change the three `newTag`, and:

```bash
kubectl apply -k .
```

The API migrates the database when it starts. The web app is unavailable for a moment.

## Back up

With your own tools: the **database** (application and FTP accounts), the **bucket** (the photos), and `secrets.env`. The `sftpgo-data` volume only holds uploads not imported yet and the quarantine.

## If something goes wrong

```bash
kubectl -n erclair get pods,events
kubectl -n erclair logs deploy/api
```

| Symptom | Check |
|---|---|
| Pods stay `Pending` | An x86-64 node is available, and the volume is bound (`kubectl -n erclair get pvc`) |
| `sftpgo` restarts | The `sftpgo` role and schema exist, and `SFTPGO_DB_PASSWORD` is right. A database that requires TLS needs `SFTPGO_DATA_PROVIDER__SSLMODE=1` in `config/sftpgo.env` |
| Photos do not load, the rest works | `S3_PUBLIC_ENDPOINT` opens from a browser, over HTTPS |
| The camera cannot connect | `FTP_HOST` points at the node that runs SFTPGo (`kubectl -n erclair get pods -o wide`), and port `30021` is open |
| The camera connects but cannot send | `FTP_PASSIVE_IP` is the public address, and ports `30000-30010` are open |
| `provided port is already allocated` | Another Service uses that NodePort |
