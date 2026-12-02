import json
import sys
import time
import urllib.error
import urllib.request


def check_http(name: str, url: str, timeout: float = 5.0) -> tuple[bool, str]:
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            body = resp.read().decode("utf-8", errors="ignore")
            if 200 <= resp.status < 300:
                return True, f"HTTP {resp.status} ({ms} ms)"
            return False, f"HTTP {resp.status} ({ms} ms): {body[:160]}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code} on {url}: {exc.reason}"
    except Exception as exc:
        return False, f"{type(exc).__name__} on {url}: {exc}"


def check_socketio_handshake(base_url: str = "http://127.0.0.1:5000") -> tuple[bool, str]:
    url = f"{base_url}/socket.io/?EIO=4&transport=polling"
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=5.0) as resp:
            ms = round((time.perf_counter() - t0) * 1000.0, 1)
            body = resp.read().decode("utf-8", errors="ignore")
            if resp.status == 200 and '"sid"' in body:
                return True, f"Handshake OK ({ms} ms)"
            return False, f"Unexpected handshake response ({resp.status}): {body[:120]}"
    except Exception as exc:
        return False, f"Socket.IO handshake failed on {url}: {exc}"


def main() -> int:
    checks = [
        ("React Frontend", "http://127.0.0.1:5173/"),
        ("Node Backend", "http://127.0.0.1:5000/health"),
        ("Python ML Engine", "http://127.0.0.1:8000/health"),
        ("Backend -> ML Engine", "http://127.0.0.1:5000/api/ml/health"),
    ]

    print("REAL-TIME DISASTER RESOURCE ALLOCATION SYSTEM\n")
    all_ok = True
    for label, url in checks:
        ok, detail = check_http(label, url)
        tag = "[PASS]" if ok else "[FAIL]"
        print(f"{tag} {label:<24} {detail}")
        if not ok:
            all_ok = False

    sio_ok, sio_detail = check_socketio_handshake()
    print(f"{'[PASS]' if sio_ok else '[FAIL]'} {'Socket.IO Handshake':<24} {sio_detail}")
    if not sio_ok:
        all_ok = False

    print(f"\nOverall Status: {'HEALTHY' if all_ok else 'UNHEALTHY'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
