import argparse
import json
import sys
import urllib.error
import urllib.request


def check(name: str, url: str) -> tuple[bool, str]:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            ok = 200 <= resp.status < 300
            return ok, f"HTTP {resp.status} ({len(body)} bytes)"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}: {exc.reason}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Non-destructive deployment smoke test")
    parser.add_argument("--frontend", default="http://127.0.0.1:5173")
    parser.add_argument("--backend", default="http://127.0.0.1:5000")
    parser.add_argument("--ml", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    fe = args.frontend.rstrip("/")
    be = args.backend.rstrip("/")
    ml = args.ml.rstrip("/")

    targets = [
        ("Frontend /", f"{fe}/"),
        ("Frontend /sos", f"{fe}/sos"),
        ("Frontend /responder", f"{fe}/responder"),
        ("Node Backend /health", f"{be}/health"),
        ("Backend -> ML /api/ml/health", f"{be}/api/ml/health"),
        ("ML Engine /health", f"{ml}/health"),
        ("Socket.IO Handshake", f"{be}/socket.io/?EIO=4&transport=polling"),
    ]

    results = []
    all_ok = True
    for label, url in targets:
        ok, detail = check(label, url)
        print(f"{'[PASS]' if ok else '[FAIL]'} {label:<30} {detail}")
        results.append({"check": label, "url": url, "ok": ok, "detail": detail})
        if not ok:
            all_ok = False

    print(json.dumps({"overall_status": "PASS" if all_ok else "FAIL", "checks": results}, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
