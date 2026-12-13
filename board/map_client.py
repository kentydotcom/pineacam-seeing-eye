"""Minimal MAP (ModelBest) API client for the Seeing Eye tools (stdlib only).

Credential order (see pineacam-docs/docs/02-模型API.md):
  1. MAP_API_KEY  - your personal MAP API key. Put it in /root/seeingeye/seeingeye.env on the board
                    (scripts/set_key.sh does this with hidden input). Never in the repo.
  2. Device binding fallback - if SEEINGEYE_ALLOW_DEVICE_BINDING=1 (default) and no personal key
                    is set, reuse the board's QR-binding credential through the read-only
                    map_demos helpers that ship with CPM Harness (same path the preinstalled
                    MiniCPM-V app uses). Nothing under /maixapp/modelbest is modified.
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

API_BASE = os.environ.get("MAP_API_BASE", "https://api.modelbest.cn").rstrip("/")
HARNESS_DIR = os.environ.get("SEEINGEYE_HARNESS_DIR", "/maixapp/modelbest/current/apps/map_omni_cam2")
TIMEOUT = float(os.environ.get("SEEINGEYE_MODEL_TIMEOUT", "40"))


def _personal_key():
    return os.environ.get("MAP_API_KEY", "").strip()


def _binding_modules():
    if HARNESS_DIR not in sys.path:
        sys.path.insert(0, HARNESS_DIR)
    from map_demos import config, vision  # noqa: E402  (read-only import)
    return config, vision


def credential_mode():
    if _personal_key():
        return "personal_key"
    if os.environ.get("SEEINGEYE_ALLOW_DEVICE_BINDING", "1") == "1":
        try:
            config, _ = _binding_modules()
            if config.has_credentials():
                return "device_binding"
        except Exception:
            pass
    return None


def chat_image(jpeg, prompt, model, max_tokens=900):
    """One image + text prompt -> text answer, via POST /v1/chat/completions."""
    key = _personal_key()
    if key:
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}},
            ]}],
            "max_tokens": max_tokens,
            "temperature": 0.1,
            "stream": False,
        }
        req = urllib.request.Request(API_BASE + "/v1/chat/completions", data=json.dumps(payload).encode(),
                                     method="POST", headers={"Content-Type": "application/json",
                                                             "Authorization": "Bearer " + key})
        last = None
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    data = json.load(r)
                return data["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as e:
                raise RuntimeError("MAP HTTP %s: %s" % (e.code, e.read()[:300].decode("utf-8", "replace")))
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = e
                time.sleep(0.7)
        raise RuntimeError("MAP network error: %r" % (last,))
    if credential_mode() == "device_binding":
        config, vision = _binding_modules()
        creds = config.credentials()
        return vision.describe_jpeg(creds.api_key, jpeg, prompt, signer=creds.signer, model=model)
    raise RuntimeError("no MAP credential: set MAP_API_KEY in /root/seeingeye/seeingeye.env or bind the board by QR")
