# preference-app

Flask app with a simple key/value UI that saves user preferences to AWS
ElastiCache for Redis using IAM authentication.

Each user's preferences are stored as a Redis hash at `pref:<user>`.

## Files

- `app.py` — Flask app + REST endpoints
- `redis_client.py` — ElastiCache IAM auth token generator + Redis client
- `templates/index.html` — single-page key/value UI
- `requirements.txt` — Python dependencies

## Required environment variables

| Variable                    | Example                                                | Notes                               |
| --------------------------- | ------------------------------------------------------ | ----------------------------------- |
| `ELASTICACHE_HOST`          | `clustercfg.my-redis.abc123.use1.cache.amazonaws.com`  | Primary/config endpoint             |
| `ELASTICACHE_PORT`          | `6379`                                                 | Optional, defaults to 6379          |
| `ELASTICACHE_USER_ID`       | `app-user`                                             | The IAM-enabled ElastiCache user    |
| `ELASTICACHE_CLUSTER_NAME`  | `my-redis`                                             | Replication group / cluster name    |
| `AWS_REGION`                | `us-east-1`                                            | Region where the cluster lives      |
| `PORT`                      | `8080`                                                 | Optional, Flask bind port           |

> `ELASTICACHE_CLUSTER_NAME` is the replication group id (not the endpoint
> hostname). IAM auth signs the token against this identifier.

## IAM policy on the EC2/ECS role

Attach this to the role the app runs under:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "elasticache:Connect",
      "Resource": [
        "arn:aws:elasticache:<region>:<account-id>:replicationgroup:<cluster-name>",
        "arn:aws:elasticache:<region>:<account-id>:user:<user-id>"
      ]
    }
  ]
}
```

The ElastiCache user must already exist with `Authentication Mode = IAM` and be
in a User Group attached to the cluster. The user id and the IAM principal's
tag/name must match per the ElastiCache IAM requirements.

## Run

Copy the example env file and fill in your values:

```bash
cp .env.example .env
# edit .env with your ElastiCache host, user, cluster name, region
```

Install and run locally (uses whatever AWS credentials boto3 finds — SSO,
`AWS_PROFILE`, env vars, or instance role):

```bash
pip install -r requirements.txt
python app.py
```

On EC2/ECS the env vars are typically injected by the task/instance
definition, so `.env` isn't required — `load_dotenv()` is a no-op when the
file is absent.

## Docker

Build:

```bash
docker build -t preference-app .
```

Run (local dev, passing env vars directly):

```bash
docker run --rm -p 8080:8080 --env-file .env preference-app
```

On ECS, omit `--env-file` and set the variables in the task definition.
AWS credentials are picked up from the task role automatically — no need to
mount or pass them.

Production (on EC2/ECS with the role attached):

```bash
gunicorn -b 0.0.0.0:8080 -w 2 app:app
```

Open <http://localhost:8080>.

## API

- `GET  /api/health` — pings Redis
- `GET  /api/preferences/<user>` — returns all key/value pairs for the user
- `PUT  /api/preferences/<user>` — body `{"key": "...", "value": "..."}`
- `DELETE /api/preferences/<user>/<key>`

## Notes on IAM token lifecycle

ElastiCache IAM auth tokens are presigned URLs valid for up to 15 minutes. A
fresh token is generated on every new Redis connection via a
`CredentialProvider`. redis-py's connection pool reuses connections, so a
long-lived idle connection could outlive its token; `health_check_interval=30`
forces periodic pings, and dropped/stale connections are reopened with a new
token automatically.
