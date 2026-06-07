# attacker.py — simulates a DoS flood against the gateway
import asyncio, hashlib, secrets, struct, time, sys
import os

GATEWAY_HOST = os.getenv("GATEWAY_HOST", "127.0.0.1")
GATEWAY_PORT = int(os.getenv("GATEWAY_PORT", "8443"))
ATTACK_RATE  = int(sys.argv[1]) if len(sys.argv) > 1 else 50  # req/s
DURATION = int(sys.argv[2]) if len(sys.argv) > 2 else 30

async def send_framed(writer, data):
    writer.write(struct.pack(">H", len(data)) + data)
    await writer.drain()

async def recv_framed(reader):
    lb = await reader.read(2)
    if len(lb) < 2: return b""
    ln = struct.unpack(">H", lb)[0]
    return await reader.read(ln)

async def attack_connection(skip_puzzle=True):
    """Connect and either skip puzzle (raw flood) or send wrong nonce."""
    try:
        r, w = await asyncio.wait_for(
            asyncio.open_connection(GATEWAY_HOST, GATEWAY_PORT), timeout=5)
        
        # Step 1: receive challenge
        challenge_msg = await recv_framed(r)
        
        # Step 2: send garbage nonce
        if skip_puzzle:
            # Send garbage nonce — no valid proof-of-work
            # Format: type 0x02 + 8-byte nonce
            await send_framed(w, b"\x02" + secrets.token_bytes(8))
        
        # Step 3: check response
        response = await recv_framed(r)
        w.close()
        return bool(response) and response[:1] == b"\x04"
    except Exception:
        return False

async def flood(rate, duration=30):
    interval = 1.0 / rate
    admitted = rejected = 0
    t0 = time.time()
    
    tasks = []
    
    while time.time() - t0 < duration:
        async def run_one():
            nonlocal admitted, rejected
            result = await attack_connection(skip_puzzle=True)
            if result: admitted += 1
            else: rejected += 1
        
        tasks.append(asyncio.create_task(run_one()))
        await asyncio.sleep(interval)
    
    if tasks:
        await asyncio.gather(*tasks)
        
    return admitted, rejected

if __name__ == "__main__":
    print(f"Attacking at {ATTACK_RATE} req/s for {DURATION}s...")
    adm, rej = asyncio.run(flood(ATTACK_RATE, duration=DURATION))
    print(f"Admitted: {adm}  Rejected: {rej}  "
          f"Rejection rate: {rej/(adm+rej)*100 if (adm+rej) > 0 else 0:.1f}%")
