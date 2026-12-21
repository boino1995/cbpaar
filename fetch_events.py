import json
import os
import requests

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


def get_cbs_events():
    cookie_header = os.environ.get("PPLUS_COOKIE", "")
    headers = {**BASE_HEADERS, "cookie": cookie_header} if cookie_header else BASE_HEADERS

    meta_resp = requests.get(
        "https://www.paramountplus.com/live-tv/channels/uefa-champions-league-channel/metadata.json",
        headers=headers,
        timeout=15,
    )
    meta_resp.raise_for_status()
    metadata = meta_resp.json()
    token = metadata["CONTENT"]["drm"]["aes"]["header"]["Authorization"]

    events_resp = requests.get(CAROUSEL_URL, headers=headers, timeout=15)
    events_resp.raise_for_status()
    events_data = events_resp.json()

    data_list = (events_data.get("result") or {}).get("data") or []
    results = []
    for item in data_list:
        if not isinstance(item, dict):
            continue
        video = item.get("contentCANVideo") or {}
        streaming_url = video.get("streamingUrl")
        title = item.get("title")
        if streaming_url and title:
            results.append({
                "id": item.get("contentId") or title,
                "title": title,
                "url": streaming_url,
                "authorization": token,
                "image": (item.get("thumbnail") or {}).get("url"),
            })
    return results


if __name__ == "__main__":
    events = get_cbs_events()
    with open("events.json", "w", encoding="utf-8") as f:
        json.dump(events, f, indent=2)
    print(json.dumps(events, indent=2))
