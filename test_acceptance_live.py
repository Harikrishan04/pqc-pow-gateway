#!/usr/bin/env python3
import subprocess
import json
import time
import sys

def tail_logs():
    print("Starting Acceptance Graph Diagnostic utility...")
    # Tail the gateway.py output
    cmd = ["python3", "gateway.py"]
    env = {"PYTHONPATH": "."}
    
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    
    last_update = time.time()
    try:
        while True:
            line = proc.stdout.readline()
            if not line: break
            
            if "GRAPH_DIAG:" in line:
                data = json.loads(line.split("GRAPH_DIAG:")[1])
                now = time.time()
                dt = now - last_update
                print(f"[OK] Graph Update received: Accepted={data['accepted']}, Rejected={data['rejected']}, Diff={data['difficulty']} (dt={dt:.2f}s)")
                last_update = now
            
            if time.time() - last_update > 5.0:
                print(f"[CRITICAL] No graph update for >5s! Printing last logs:")
                # In a real tool we'd print a buffer here
                last_update = time.time() # Reset to avoid spam
                
    except KeyboardInterrupt:
        proc.terminate()

if __name__ == "__main__":
    tail_logs()
