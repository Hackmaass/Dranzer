"""Optional Redis REST cache for the two public synthetic directory reads only."""
from __future__ import annotations

import json
from collections.abc import Callable

import httpx

from app.config import Settings
from app.schemas import CategoryOut, DepartmentOut


def directory_rows(cfg: Settings, name: str, load: Callable[[], list[dict]]) -> list[dict]:
    model = {"departments": DepartmentOut, "categories": CategoryOut}[name]
    if not cfg.redis_rest_url.startswith("https://") or not cfg.redis_rest_token:
        return load()
    key = f"takrarsathi:{cfg.app_env}:nanded:public:v1:{name}"

    def command(*args):
        response = httpx.post(cfg.redis_rest_url, json=list(args), follow_redirects=False, timeout=0.25,
                              headers={"Authorization": f"Bearer {cfg.redis_rest_token}"})
        response.raise_for_status()
        return response.json()["result"]

    try:
        cached = command("GET", key)
        if cached:
            values = json.loads(cached)
            if isinstance(values, list) and values:
                validated = [model.model_validate(v).model_dump(mode="json") for v in values]
                if not any(r.get("is_real_contact") for r in validated):
                    return validated
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return load()
    rows = load()
    if rows and not any(r.get("is_real_contact") for r in rows):
        try:
            # Do not serialize extra DB columns. This is never called by the policy gate.
            public = [model.model_validate(r).model_dump(mode="json") for r in rows]
            command("SET", key, json.dumps(public), "EX", 60)
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            pass
    return rows
