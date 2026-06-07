import subprocess, time, threading, csv, sys, os
import ssl, socket

TARGET_HOST = "127.0.0.1"
TARGET_PORT = 9443
ALGORITHMS  = ["x25519", "mlkem768"]
THREAD_COUNTS = [1, 5, 10, 20, 50]

# Environment for OpenSSL
OSSL_ENV = os.environ.copy()
OSSL_ENV["OPENSSL_MODULES"] = "/home/hari/Documents/trae_projects/PQC/install/lib/ossl-modules"

def single_handshake(alg):
    """Time one TLS handshake using s_client."""
    t0 = time.perf_counter()
    # Using -groups for KEM negotiation
    cmd = [
        "openssl", "s_client",
        "-connect", f"{TARGET_HOST}:{TARGET_PORT}",
        "-groups", alg,
        "-provider", "oqsprovider",
        "-provider", "default",
        "-brief", "-verify_quiet"
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=10, input=b"", env=OSSL_ENV)
        return time.perf_counter() - t0, result.returncode == 0
    except subprocess.TimeoutExpired:
        return 10.0, False

def bench_threaded(alg, n_threads, duration=10):
    """Run n_threads for `duration` seconds, return handshakes/s."""
    results = []
    stop = threading.Event()

    def worker():
        while not stop.is_set():
            lat, ok = single_handshake(alg)
            if ok:
                results.append(lat)

    threads = [threading.Thread(target=worker) for _ in range(n_threads)]
    for t in threads: t.start()
    time.sleep(duration)
    stop.set()
    for t in threads: t.join()

    count = len(results)
    avg_lat = sum(results)/count if count else 0
    return count/duration, avg_lat*1000  # hs/s, avg_ms

if __name__ == "__main__":
    rows = []
    for alg in ALGORITHMS:
        print(f"\n=== {alg} ===")
        for n in THREAD_COUNTS:
            hs, lat = bench_threaded(alg, n)
            print(f"  threads={n:3d}  {hs:6.1f} hs/s  avg={lat:.1f}ms")
            rows.append({"alg": alg, "threads": n,
                         "hs_per_s": round(hs,2), "avg_ms": round(lat,1)})

    with open("baseline.csv","w",newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=rows[0].keys())
            w.writeheader(); w.writerows(rows)
    print("\nSaved baseline.csv")
