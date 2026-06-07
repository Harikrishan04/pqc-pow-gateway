# client.py — a legitimate client that solves the PoW puzzle
import asyncio, struct, os

from gateway.pow import solve_challenge

GATEWAY_HOST = os.getenv("GATEWAY_HOST", "127.0.0.1")
GATEWAY_PORT = int(os.getenv("GATEWAY_PORT", "8443"))
OSSL_ENV = os.environ.copy()
OSSL_ENV["OPENSSL_MODULES"] = "/home/hari/Documents/trae_projects/PQC/install/lib/ossl-modules"
RESUME_TOKEN = None

async def recv_exact(reader, n):
    buf = b""
    while len(buf) < n:
        chunk = await reader.read(n - len(buf))
        if not chunk:
            raise ConnectionError("server disconnected")
        buf += chunk
    return buf

async def send_framed(writer, data: bytes):
    writer.write(struct.pack(">H", len(data)) + data)
    await writer.drain()

async def recv_framed(reader) -> bytes:
    length_b = await recv_exact(reader, 2)
    length   = struct.unpack(">H", length_b)[0]
    return await recv_exact(reader, length)

async def connect_and_handshake():
    global RESUME_TOKEN
    try:
        r, w = await asyncio.open_connection(GATEWAY_HOST, GATEWAY_PORT)
        
        # Step 1: receive challenge
        msg = await recv_framed(r)
        if msg[0] != 0x01:
            raise ValueError("expected challenge frame")
        challenge = msg[1:]
        
        if RESUME_TOKEN:
            await send_framed(w, b"\x05" + RESUME_TOKEN)
        else:
            # Step 2: solve puzzle
            nonce = solve_challenge(challenge)
            
            # Step 3: send solution
            await send_framed(w, b"\x02" + nonce)
        
        # Step 4: check admission
        msg = await recv_framed(r)
        if msg and msg[0] == 0x04:
            RESUME_TOKEN = msg[1:] or None
            print("Admitted! Handing over to OpenSSL...")
            # Hand over the socket to openssl s_client
            # This is tricky because we're using asyncio. 
            # For simplicity in this simulation, we'll just run s_client separately 
            # but in a real system we'd use the same FD.
            # Here we'll just close the gateway connection and return success.
            w.close()
            return True
        else:
            RESUME_TOKEN = None
            print(f"Rejected: {msg}")
            w.close()
            return False
            
    except Exception as e:
        RESUME_TOKEN = None
        print(f"Error: {e}")
        return False

if __name__ == "__main__":
    asyncio.run(connect_and_handshake())
