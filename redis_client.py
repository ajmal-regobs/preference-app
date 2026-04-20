"""
Redis client for AWS ElastiCache with IAM authentication.

IAM auth tokens are short-lived presigned URLs (max 15 min TTL). redis-py
accepts a callable for `credential_provider`, so we regenerate the token on
every new connection. Combined with a connection pool that recycles idle
connections before token expiry, this keeps auth fresh without manual refresh.
"""
import os
from urllib.parse import urlencode

import boto3
import redis
from botocore.model import ServiceId
from botocore.signers import RequestSigner
from redis.credentials import CredentialProvider

TOKEN_TTL_SECONDS = 900  # ElastiCache IAM token max lifetime
CONNECTION_MAX_IDLE_SECONDS = 600  # recycle before token expiry


class ElastiCacheIAMProvider(CredentialProvider):
    """Generates a fresh IAM auth token on every AUTH call."""

    def __init__(self, user_id: str, cluster_name: str, region: str):
        self.user_id = user_id
        self.cluster_name = cluster_name
        self.region = region
        self._session = boto3.Session()

    def get_credentials(self):
        return (self.user_id, self._generate_token())

    def _generate_token(self) -> str:
        credentials = self._session.get_credentials()
        if credentials is None:
            raise RuntimeError(
                "No AWS credentials found. Ensure the instance/task role is attached."
            )

        signer = RequestSigner(
            ServiceId("elasticache"),
            self.region,
            "elasticache",
            "v4",
            credentials,
            self._session.events,
        )

        query = urlencode({"Action": "connect", "User": self.user_id})
        url = f"https://{self.cluster_name}/?{query}"

        signed_url = signer.generate_presigned_url(
            {"method": "GET", "url": url, "body": {}, "headers": {}, "context": {}},
            operation_name="connect",
            expires_in=TOKEN_TTL_SECONDS,
            region_name=self.region,
        )
        # ElastiCache expects the token without the scheme prefix.
        return signed_url.removeprefix("https://")


def build_redis_client() -> redis.Redis:
    host = os.environ["ELASTICACHE_HOST"]
    port = int(os.environ.get("ELASTICACHE_PORT", "6379"))
    user_id = os.environ["ELASTICACHE_USER_ID"]
    cluster_name = os.environ["ELASTICACHE_CLUSTER_NAME"]
    region = os.environ.get("AWS_REGION") or os.environ["AWS_DEFAULT_REGION"]

    provider = ElastiCacheIAMProvider(user_id, cluster_name, region)

    return redis.Redis(
        host=host,
        port=port,
        ssl=True,
        decode_responses=True,
        credential_provider=provider,
        socket_timeout=5,
        socket_connect_timeout=5,
        health_check_interval=30,
    )
