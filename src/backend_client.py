import requests
from requests.exceptions import RequestException

BACKEND_URL = "http://127.0.0.1:5000/api/state"
TIMEOUT = 1.0  

def load_state():
    try:
        r = requests.get(BACKEND_URL, timeout=TIMEOUT)
        if r.status_code == 200:
            return r.json()
    except RequestException as e:
        print("[backend_client] load_state failed:", e)
    return {"shard_count": 0, "bosses_defeated": [], "shards_needed": 5}

def save_state(shard_count=None, bosses_defeated=None, shards_needed=None):
    payload = {}
    if shard_count is not None:
        payload["shard_count"] = int(shard_count)
    if bosses_defeated is not None:
        payload["bosses_defeated"] = list(bosses_defeated)
    if shards_needed is not None:
        payload["shards_needed"] = int(shards_needed)
    if not payload:
        return False
    try:
        r = requests.post(BACKEND_URL, json=payload, timeout=TIMEOUT)
        return r.status_code == 200
    except RequestException as e:
        print("[backend_client] save_state failed:", e)
        return False
