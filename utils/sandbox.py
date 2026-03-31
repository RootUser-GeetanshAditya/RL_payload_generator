# utils/sandbox.py
import requests
import time

import config


def analyze_payload(file_path: str) -> int:
    """
    Upload *file_path* to the LitterBox sandbox and return the detection score
    (0 = clean, 100 = fully detected).

    Raises RuntimeError on unrecoverable API errors.
    """
    base = config.LITTERBOX_API.rstrip("/")

    # 1. Upload ────────────────────────────────────────────────────────────────
    with open(file_path, "rb") as fh:
        resp = requests.post(f"{base}/upload", files={"file": fh}, timeout=30)

    if resp.status_code != 200:
        print(f"[-] Upload failed ({resp.status_code}): {resp.text}")
        return 100

    file_hash = resp.json()["file_info"]["md5"]
    print(f"[+] Uploaded — hash: {file_hash}")

    # 2. Trigger analysis ──────────────────────────────────────────────────────
    requests.post(f"{base}/analyze/dynamic/{file_hash}", timeout=10)
    requests.post(f"{base}/analyze/static/{file_hash}",  timeout=10)

    # 3. Poll for results ──────────────────────────────────────────────────────
    time.sleep(5)

    for attempt in range(10):
        dyn  = requests.get(f"{base}/api/results/{file_hash}/dynamic", timeout=10)
        stat = requests.get(f"{base}/api/results/{file_hash}/static",  timeout=10)

        if dyn.status_code == 200 and stat.status_code == 200:
            info = requests.get(f"{base}/api/results/{file_hash}/info", timeout=10).json()
            score = info["risk_assessment"]["score"]
            print(f"[+] Detection score: {score}%")
            return score

        print(f"[~] Attempt {attempt + 1}/10 — waiting for results...")
        time.sleep(3)

    print("[-] Timeout waiting for sandbox results — treating as 100%")
    return 100
