import base64
import json
import os
import secrets
import threading
import time
from typing import Any
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import requests

app = FastAPI(title="CBS Events Runner -> GitHub")
security = HTTPBasic()
RUN_LOCK = threading.Lock()

EVENTS_FILE = os.environ.get("EVENTS_FILE", "events.json")
NEW_EVENTS_FILE = os.environ.get("NEW_EVENTS_FILE", "new_events.json")

BASE_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "en-US,en;q=0.9",
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ),
}

CAROUSEL_URL = (
    "https://www.paramountplus.com/carousels/collections/configItems/rg/"
    "VoQUVc0J62d%2BioDjqMDYM8Vzayms9JPg%2B%2FXQSFBmOUWLbaxWazbn6rluIYutH2IxseozC9PXeRm8qD6NhrcVy%2B7BaCtt%2F8VrlucLBigEb2135P67vlgjtxGds4rMwADky1k1VOaKamVGHUFUrVRtDsmKskTtZZ9KBWNepo6JU5zjlQwYGSghZrIgr6dYu1tSsSHICrug2ca5tPbUCqc0l4OVMTaXNVYZSnT7z2OzKHBDl%2B5T2DIelHWxVEabMBp6ahOSBRtZmTb2bPQvCoQ0QRiedOqi%2BOp1Pg1iQ%2Bc87gC4thkH6Gtt5HZvDaIlCand5Zx2vhE3GtbokZ4FI8NpsZpqlasCMy2Oy8Kv%2FfZ4WuK%2BjSOd1sC7leU6qO3JQU6PGSyTMDTBpA9mCMzQpAN8%2BbEbhn7lYCo6scmCoCiTZ0%2FvE8C3e9JfQXrVOVCMGLtzdx1or4b993APdXSYibvEf8MpPleSmGHIMdtOR%2Fyy0vi4KfmbXNvATqxCGIQBocG4LrjFfvRm0pmc8qw5MrbyOY%2FV74U%2BkVpieGNGDlvZZtCqjGpCN11tYb4q8YWk4tLZRVF5YjXT%2BVTCiU4%2B1JNZlg%3D%3D/offset/0/limit/0/"
)


def verify_auth(credentials: HTTPBasicCredentials = Depends(security)):
    expected_user = os.environ.get("API_USER", "")
    expected_pass = os.environ.get("API_PASS", "")
    if not expected_user or not expected_pass:
        raise HTTPException(status_code=500, detail="API_USER/API_PASS not configured")
    ok_user = secrets.compare_digest(credentials.username.encode(), expected_user.encode())
    ok_pass = secrets.compare_digest(credentials.password.encode(), expected_pass.encode())
    if not (ok_user and ok_pass):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def gh_config() -> tuple[str, str, str, dict[str, str]]:
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPO", "")  # format: username/repo
    branch = os.environ.get("GITHUB_BRANCH", "main")
    if not token or not repo:
        raise RuntimeError("GITHUB_TOKEN and GITHUB_REPO must be set")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    return repo, branch, token, headers


def gh_get_json_list(path: str) -> tuple[list[dict[str, Any]], str | None]:
    repo, branch, _, headers = gh_config()
    url = f"https://api.github.com/repos/{repo}/contents/{path}?ref={branch}"
    resp = requests.get(url, headers=headers, timeout=15)
    if resp.status_code == 404:
        return [], None
    resp.raise_for_status()
    payload = resp.json()
    raw = base64.b64decode(payload["content"]).decode("utf-8")
    data = json.loads(raw)
    return (data if isinstance(data, list) else []), payload.get("sha")


def gh_put_json(path: str, data: list[dict[str, Any]], message: str, sha: str | None) -> None:
    repo, branch, _, headers = gh_config()
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    encoded = base64.b64encode(
        json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")
    body: dict[str, Any] = {
        "message": message,
        "content": encoded,
        "branch": branch,
    }
    if sha:
        body["sha"] = sha
    resp = requests.put(url, headers=headers, json=body, timeout=20)
    resp.raise_for_status()


def fetch_cbs_events() -> list[dict[str, Any]]:
    cookie_header = os.environ.get("PPLUS_COOKIE", "")
    headers = {**BASE_HEADERS, "cookie": cookie_header} if cookie_header else BASE_HEADERS

    meta_resp = requests.get(
        "https://www.paramountplus.com/live-tv/channels/uefa-champions-league-channel/metadata.json",
        headers=headers,
        timeout=15,
    )
    meta_resp.raise_for_status()
    token = meta_resp.json()["CONTENT"]["drm"]["aes"]["header"]["Authorization"]

    events_resp = requests.get(CAROUSEL_URL, headers=headers, timeout=15)
    events_resp.raise_for_status()
    data_list = ((events_resp.json().get("result") or {}).get("data")) or []

    results = []
    for item in data_list:
        if not isinstance(item, dict):
            continue
        video = item.get("contentCANVideo") or {}
        url = video.get("streamingUrl")
        title = item.get("title")
        if url and title:
            results.append({
                "id": str(item.get("contentId") or title),
                "title": title,
                "url": url,
                "authorization": token,
                "image": (item.get("thumbnail") or {}).get("url"),
            })
    return results


@app.get("/health")
def health():
    return {"status": "ok", "ts": int(time.time())}


@app.api_route("/run", methods=["GET", "POST"], dependencies=[Depends(verify_auth)])
def run_and_save_to_github():
    if not RUN_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Already running")
    try:
        existing, events_sha = gh_get_json_list(EVENTS_FILE)
        seen_ids = {str(e.get("id")) for e in existing if e.get("id") is not None}

        fetched = fetch_cbs_events()
        new_events = [e for e in fetched if str(e.get("id")) not in seen_ids]

        merged = {str(e.get("id")): e for e in existing if e.get("id") is not None}
        for e in fetched:
            merged[str(e.get("id"))] = e
        merged_list = list(merged.values())

        # Save master events.json to GitHub
        gh_put_json(
            EVENTS_FILE,
            merged_list,
            f"chore: update {EVENTS_FILE} ({len(new_events)} new)",
            events_sha,
        )

        # Save new_events.json only when new events are found
        if new_events:
            _, new_sha = gh_get_json_list(NEW_EVENTS_FILE)
            gh_put_json(
                NEW_EVENTS_FILE,
                new_events,
                f"chore: add {len(new_events)} new events",
                new_sha,
            )

        return {
            "saved_to_github": True,
            "total_fetched": len(fetched),
            "new_count": len(new_events),
            "new_events": new_events,
        }
    except requests.HTTPError as exc:
        return JSONResponse(
            status_code=502,
            content={"error": f"HTTP {exc.response.status_code}: {exc.response.text[:300]}"},
        )
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})
    finally:
        RUN_LOCK.release()


@app.get("/events", dependencies=[Depends(verify_auth)])
def get_events():
    events, _ = gh_get_json_list(EVENTS_FILE)
    return {"count": len(events), "events": events}


@app.get("/events/new", dependencies=[Depends(verify_auth)])
def get_new_events():
    events, _ = gh_get_json_list(NEW_EVENTS_FILE)
    return {"new_count": len(events), "new_events": events}
