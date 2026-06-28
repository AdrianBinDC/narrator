"""Redis pub/sub interface for async communication."""
import json
import redis

# Global Redis connection (initialized lazily or at startup)
_client: redis.Redis = None


def get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)
    return _client


def init(url: str = "redis://localhost:6379/0") -> redis.Redis:
    global _client
    _client = redis.Redis.from_url(url, decode_responses=True)
    return _client


def publish(channel: str, data: dict) -> int:
    """Publish a JSON message to a Redis channel."""
    client = get_client()
    return client.publish(channel, json.dumps(data))


def subscribe(channel: str):
    """Return a pub/sub handle for listening to a channel."""
    client = get_client()
    pubsub = client.pubsub()
    pubsub.subscribe(channel)
    return pubsub


def subscribe_decoded(channel: str):
    """Return a pub/sub handle that auto-decodes responses."""
    client = get_client()
    pubsub = client.pubsub(decode_responses=True)
    pubsub.subscribe(channel)
    return pubsub