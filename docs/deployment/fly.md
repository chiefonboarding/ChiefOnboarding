# Deploy with Fly.io
You will need a [Fly.io](https://fly.io) account and [flyctl](https://docs.fly.io/flyctl/install). Log in with `fly auth login`.

1. Create a `fly.toml` file in an empty folder. Change `my-onboarding` to your own app name, in both places:

```toml
app = "my-onboarding"

[build]
image = "chiefonboarding/chiefonboarding:latest"

[env]
ALLOWED_HOSTS = "my-onboarding.fly.dev"

[http_service]
internal_port = 8000
force_https = true
auto_stop_machines = "off"
min_machines_running = 1

[[http_service.checks]]
path = "/health"
grace_period = "60s"
interval = "30s"
timeout = "5s"

[[vm]]
memory = "1gb"
```

2. Create the app from that folder. This doesn't deploy it yet:

```bash
fly launch --copy-config --no-deploy --secret SECRET_KEY=$(openssl rand -hex 32)
```

3. Create a [Managed Postgres](https://docs.fly.io/postgres) database on the Developer plan. Pick the same region as your app if you can:

```bash
fly mpg create --name my-onboarding-db --plan dev-256
```

4. Attach the database to your app. This sets `DATABASE_URL` for you:

```bash
fly mpg attach
```

5. Deploy it:

```bash
fly deploy --ha=false
```

6. Go to `https://my-onboarding.fly.dev` and create your admin account. Do this right away, the setup page is open to anyone until you do.

> Note: keep `auto_stop_machines` off. The scheduler runs in the same container, so scheduled items won't go out while the machine is stopped.

> Note: the Developer plan costs $4 a month, has up to 5GB of storage and keeps one daily backup for 1 day. You can [move to a larger plan](https://docs.fly.io/postgres/developer-plan) later.

To upload files, you will also need to set up [object storage](../config/objectstorage.md).

## Use your own domain
1. Run `fly certs add onboarding.yourcompany.com` and add the DNS records it shows you.
2. Put your domain first in `ALLOWED_HOSTS`. The first one is used for links in emails:

```toml
ALLOWED_HOSTS = "onboarding.yourcompany.com,my-onboarding.fly.dev"
```

3. Run `fly deploy`.

## Update Fly.io
Please make a backup of your database before doing this.

Run `fly deploy` in the folder with your `fly.toml`. It pulls the latest image and runs the migrations.
