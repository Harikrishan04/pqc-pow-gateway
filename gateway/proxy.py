import asyncio
import struct
import time
import os
from concurrent.futures import ProcessPoolExecutor
from .metrics import state, logger, PROM_ADMITTED, PROM_REJECTED, ROTATION_STATE
from .puzzle import make_challenge, verify_solution
from .config import settings
from .state_backend import get_state_backend, ResumeTokenStatus

# Pre-warmed worker pool for CPU-bound Argon2id verification
executor = ProcessPoolExecutor(max_workers=os.cpu_count())

async def recv_exact(reader: asyncio.StreamReader, n: int) -> bytes:
    """
    Reads exactly n bytes from the reader. 
    Raises ConnectionError if the connection drops before n bytes are read.
    """
    buf = b""
    while len(buf) < n:
        chunk = await reader.read(n - len(buf))
        if not chunk: raise ConnectionError("disconnected")
        buf += chunk
    return buf

async def send_framed(writer: asyncio.StreamWriter, data: bytes) -> None:
    """
    Wraps data in a 2-byte length header and sends it over the writer.
    """
    writer.write(struct.pack(">H", len(data)) + data)
    await writer.drain()

async def recv_framed(reader: asyncio.StreamReader) -> bytes:
    """
    Reads a 2-byte length header, then reads the corresponding payload.
    """
    length_b = await recv_exact(reader, 2)
    length   = struct.unpack(">H", length_b)[0]
    return await recv_exact(reader, length)

async def open_backend_connection() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """
    Establishes a connection to the protected backend server with a configured timeout.
    """
    return await asyncio.wait_for(
        asyncio.open_connection(settings.backend_host, settings.backend_port),
        timeout=settings.backend_connect_timeout,
    )

async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """
    Core TCP proxy handler. 
    Forces the client to solve a PoW challenge or provide a valid resume token 
    before proxying their traffic to the backend server.
    """
    peer = writer.get_extra_info("peername")
    client_ip = peer[0] if peer else "unknown"
    start_time = time.time()

    if not state["enabled"]:
        try:
            b_reader, b_writer = await open_backend_connection()
            state["admitted"] += 1; state["admitted_delta"] += 1
            PROM_ADMITTED.inc()
            async def pipe(r: asyncio.StreamReader, w: asyncio.StreamWriter):
                try:
                    while chunk := await r.read(4096):
                        w.write(chunk)
                        await w.drain()
                except (ConnectionError, asyncio.IncompleteReadError, asyncio.CancelledError):
                    # Normal disconnect events during proxying
                    pass
                except Exception as e:
                    logger.debug("pipe_error", error=str(e))
                finally:
                    w.close()
            await asyncio.gather(pipe(reader, b_writer), pipe(b_reader, writer))
            return
        except Exception as e:
            logger.error("backend_connection_failed", error=str(e))
            writer.close(); return

    try:
        # Reputation Scoring: adjust base bits
        # +4 bits for IPs with recent failures, -2 bits for clean history
        base_bits = state["diff_bits"]
        backend = get_state_backend()
        reputation = await backend.get_reputation(client_ip)
        
        effective_bits = base_bits
        if reputation < 0: # Bad behavior
            effective_bits = min(20, base_bits + 4)
        elif reputation > 5: # Trusted user
            effective_bits = max(2, base_bits - 2)

        challenge = make_challenge(client_ip, effective_bits)
        await send_framed(writer, b"\x01" + challenge)
        
        msg = await asyncio.wait_for(recv_framed(reader), timeout=60.0)
        is_valid = False
        replacement_token = None
        
        if msg and msg[0] == 0x05: # Resume token
            token = msg[1:]
            result = await backend.consume_resume_token(client_ip, token)
            if result.status == ResumeTokenStatus.ACCEPTED:
                is_valid = True
                replacement_token = result.replacement_token
            else:
                logger.info("resume_token_rejected", client_ip=client_ip, status=result.status.value)
        elif msg and len(msg) == 9 and msg[0] == 0x02: # PoW solution
            nonce = msg[1:]
            # Step 3: verify O(1) server-side, memory-hard for client
            loop = asyncio.get_running_loop()
            current_key = ROTATION_STATE["current_key"]
            previous_key = ROTATION_STATE["previous_key"]
            is_valid = await loop.run_in_executor(
                executor, 
                verify_solution, 
                challenge, 
                nonce, 
                client_ip,
                current_key,
                previous_key,
            )
        else:
            raise ValueError("bad solution or protocol")
        
        if not is_valid:
            await send_framed(writer, b"\x03FAIL")
            state["rejected"] += 1; state["rejected_delta"] += 1
            PROM_REJECTED.inc()
            
            # Penalize reputation
            await backend.update_reputation(client_ip, -1)
            reputation = await backend.get_reputation(client_ip)
            
            logger.info("handshake_rejected", client_ip=client_ip, reason="bad_pow_or_token", reputation=reputation)
            writer.close(); return

        try:
            b_reader, b_writer = await open_backend_connection()
        except Exception as e:
            await send_framed(writer, b"\x03FAIL")
            state["rejected"] += 1; state["rejected_delta"] += 1
            PROM_REJECTED.inc()
            logger.error("backend_connection_failed", client_ip=client_ip, error=str(e))
            writer.close(); return

        # Reward reputation on success only after the backend is ready.
        await backend.update_reputation(client_ip, 1)
        if msg and len(msg) == 9 and msg[0] == 0x02:
            replacement_token = await backend.issue_resume_token(client_ip)

        ok_msg = b"\x04" + (replacement_token if replacement_token else b"")
        await send_framed(writer, ok_msg)
        state["admitted"] += 1; state["admitted_delta"] += 1
        PROM_ADMITTED.inc()
        state["ntt_queue"] += 1

        async def pipe(r: asyncio.StreamReader, w: asyncio.StreamWriter):
            try:
                while chunk := await r.read(4096):
                    w.write(chunk)
                    await w.drain()
            except (ConnectionError, asyncio.IncompleteReadError, asyncio.CancelledError):
                pass
            except Exception as e:
                logger.debug("pipe_error", error=str(e))
            finally:
                w.close()
            
        logger.info("handshake_admitted", client_ip=client_ip, elapsed_ms=(time.time()-start_time)*1000)
        await asyncio.gather(pipe(reader, b_writer), pipe(b_reader, writer))

    except Exception as e:
        state["rejected"] += 1; state["rejected_delta"] += 1
        logger.error("handshake_error", client_ip=client_ip, error=str(e))
    finally:
        state["ntt_queue"] = max(0, state["ntt_queue"] - 1)
        writer.close()

