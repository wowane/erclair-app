# Web

The user interface, built with Next.js. It holds no business logic and never accesses the database or S3.

- **Image:** `erclair-web`, port **3000**, runs as the unprivileged `node` user.
- **Needs:** the API.
- **Expose:** over HTTPS, through your reverse proxy.

## Configuration

```bash title="web.env"
WEB_API_URL=http://api:5000
```

The web app has no secret.

## Variables

`WEB_API_URL`
:   Address of the API as the web server reaches it. Default: `http://localhost:5001`. See below.

`WEB_LOCALE`
:   Interface language, `en` or `fr`. Unset: the admin chooses it (default `en`). Set: locked; give `API_LOCALE` the same value. Read at run time.

## The API address

`WEB_API_URL` is used at two different moments, and both must be right:

| Moment | Used for |
|---|---|
| **Image build** (build argument) | The `/api/*` proxy that browsers go through |
| **Run time** (environment variable) | Pages rendered on the server |

The published image is built with `http://api:5000`. So:

- **keep that name**: make the API reachable as `api` on port 5000, and set `WEB_API_URL=http://api:5000` at run time;
- **or build your own image** for another address, and set the same value at run time:

    ```bash
    docker build --build-arg WEB_API_URL=http://my-api:5000 -t erclair-web web
    ```

Without the run-time variable, server-rendered pages call `localhost:5001` and fail, even though `/api/health` answers through the proxy.

## How it reaches the API

```mermaid
flowchart LR
    B["Browser"]
    subgraph N["Next.js"]
      P["/api/* proxy"]
      S["Server-rendered pages"]
    end
    A["API"]
    B --> P --> A
    B --> S -- "cookie forwarded" --> A
```

Photos do not go through the web app: the browser follows the API's redirect to S3.
