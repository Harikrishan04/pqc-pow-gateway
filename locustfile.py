from locust import User, task, between, events
import os
import socket
import struct
import time

from gateway.pow import solve_challenge

GATEWAY_HOST = os.getenv("GATEWAY_HOST", "127.0.0.1")
GATEWAY_PORT = int(os.getenv("GATEWAY_PORT", "8443"))

class GatewayClient:
    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.sock = None

    def connect(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(5.0)
        self.sock.connect((self.host, self.port))

    def send_framed(self, data):
        self.sock.sendall(struct.pack(">H", len(data)) + data)

    def recv_framed(self):
        lb = self.sock.recv(2)
        if len(lb) < 2: return b""
        ln = struct.unpack(">H", lb)[0]
        return self.sock.recv(ln)

    def close(self):
        if self.sock:
            self.sock.close()

class LegitUser(User):
    wait_time = between(1, 5)

    def on_start(self):
        self.resume_token = None

    @task
    def handshake(self):
        start_time = time.time()
        client = GatewayClient(GATEWAY_HOST, GATEWAY_PORT)
        try:
            client.connect()
            msg = client.recv_framed()
            if msg and msg[0] == 0x01:
                if self.resume_token:
                    client.send_framed(b"\x05" + self.resume_token)
                else:
                    nonce = solve_challenge(msg[1:], max_nonce=1000, deadline_seconds=None)
                    client.send_framed(b"\x02" + nonce)
                resp = client.recv_framed()
                if resp and resp[0] == 0x04:
                    self.resume_token = resp[1:] or None
                    events.request.fire(request_type="tcp", name="handshake", response_time=(time.time()-start_time)*1000, response_length=len(resp))
                else:
                    self.resume_token = None
                    events.request.fire(request_type="tcp", name="handshake", response_time=(time.time()-start_time)*1000, response_length=0, exception=Exception("Rejected"))
        except Exception as e:
            self.resume_token = None
            events.request.fire(request_type="tcp", name="handshake", response_time=(time.time()-start_time)*1000, response_length=0, exception=e)
        finally:
            client.close()

class Attacker(User):
    wait_time = between(0.1, 0.5)

    @task
    def flood(self):
        start_time = time.time()
        client = GatewayClient(GATEWAY_HOST, GATEWAY_PORT)
        try:
            client.connect()
            msg = client.recv_framed()
            client.send_framed(b"\x02" + b"\x00"*8) # Garbage nonce
            resp = client.recv_framed()
            events.request.fire(request_type="tcp", name="attack", response_time=(time.time()-start_time)*1000, response_length=len(resp))
        except Exception as e:
            events.request.fire(request_type="tcp", name="attack", response_time=(time.time()-start_time)*1000, response_length=0, exception=e)
        finally:
            client.close()
