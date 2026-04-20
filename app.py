import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

load_dotenv()

from redis_client import build_redis_client

KEY_PREFIX = os.environ.get("PREF_KEY_PREFIX", "pref")

app = Flask(__name__)
r = build_redis_client()


def _user_key(user: str) -> str:
    return f"{KEY_PREFIX}:{user}"


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    try:
        r.ping()
        return jsonify(status="ok")
    except Exception as e:
        return jsonify(status="error", detail=str(e)), 503


@app.get("/api/preferences/<user>")
def get_preferences(user):
    data = r.hgetall(_user_key(user))
    return jsonify(user=user, preferences=data)


@app.put("/api/preferences/<user>")
def put_preference(user):
    body = request.get_json(silent=True) or {}
    key = body.get("key")
    value = body.get("value")
    if not key or value is None:
        return jsonify(error="key and value are required"), 400
    r.hset(_user_key(user), key, value)
    return jsonify(user=user, key=key, value=value)


@app.delete("/api/preferences/<user>/<key>")
def delete_preference(user, key):
    removed = r.hdel(_user_key(user), key)
    return jsonify(user=user, key=key, removed=bool(removed))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
