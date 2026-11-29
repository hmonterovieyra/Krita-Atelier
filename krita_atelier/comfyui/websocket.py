"""Minimal websocket client (RFC 6455, stdlib only) for ComfyUI's progress messages.

Only what ComfyUI's `/ws` needs: the HTTP Upgrade handshake, reading unmasked server frames
(7/16/64-bit lengths, fragments), answering pings, the close handshake, and masked client
frames. No extensions, no TLS-specific options beyond `wss://` with the default context.
"""
import base64
import hashlib
import os
import socket
import ssl
import struct
import threading
import urllib.parse

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_CONT, OP_TEXT, OP_BINARY, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA
MAX_HEADER = 16384


class WebSocketError(OSError):
    pass


def accept_key(key):
    return base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()


def progress_url(base_url, client_id):
    """ComfyUI's websocket URL for a client id, from its HTTP base URL."""
    parts = urllib.parse.urlsplit(base_url.rstrip("/"))
    scheme = "wss" if parts.scheme == "https" else "ws"
    query = urllib.parse.urlencode({"clientId": client_id})
    return urllib.parse.urlunsplit((scheme, parts.netloc, parts.path + "/ws", query, ""))


def encode_frame(opcode, payload, mask=None):
    """One final frame; `mask` (4 bytes) is required for client frames, None for server ones."""
    payload = bytes(payload)
    size = len(payload)
    head = bytes([0x80 | opcode])
    bit = 0x80 if mask else 0
    if size < 126:
        head += bytes([bit | size])
    elif size < 65536:
        head += bytes([bit | 126]) + struct.pack(">H", size)
    else:
        head += bytes([bit | 127]) + struct.pack(">Q", size)
    if not mask:
        return head + payload
    return head + mask + _xor(payload, mask)


def _xor(data, mask):
    if not data:
        return b""
    key = int.from_bytes((mask * (len(data) // 4 + 1))[:len(data)], "big")
    return (int.from_bytes(data, "big") ^ key).to_bytes(len(data), "big")


def read_frame(read):
    """(fin, opcode, payload) from `read(n)`, unmasking if the frame is masked."""
    def exact(n):
        data = read(n) if n else b""
        if len(data) != n:
            raise WebSocketError("connection closed in the middle of a frame")
        return data

    b0, b1 = exact(2)
    size = b1 & 0x7F
    if size == 126:
        size = struct.unpack(">H", exact(2))[0]
    elif size == 127:
        size = struct.unpack(">Q", exact(8))[0]
    mask = exact(4) if b1 & 0x80 else None
    payload = exact(size)
    return bool(b0 & 0x80), b0 & 0x0F, _xor(payload, mask) if mask else payload


class WebSocket:
    def __init__(self, sock, buffered=b""):
        self._sock, self._buffer = sock, bytearray(buffered)
        self._send_lock = threading.Lock()  # pongs and the close frame can come from another thread
        self.closed = False

    @classmethod
    def connect(cls, url, timeout=5):
        """Open the connection and do the Upgrade handshake; WebSocketError on any failure."""
        parts = urllib.parse.urlsplit(url)
        secure = parts.scheme == "wss"
        port = parts.port or (443 if secure else 80)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        key = base64.b64encode(os.urandom(16)).decode()
        try:
            sock = socket.create_connection((parts.hostname, port), timeout=timeout)
            if secure:
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname)
            sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {parts.netloc}\r\nUpgrade: websocket\r\n"
                          f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                          "Sec-WebSocket-Version: 13\r\n\r\n").encode())
            head, rest = cls._read_head(sock)
        except OSError as exc:
            raise WebSocketError(f"websocket connection to {url} failed: {exc}") from exc
        lines = head.decode("latin-1").split("\r\n")
        headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:])}
        if " 101" not in lines[0] or headers.get("sec-websocket-accept") != accept_key(key):
            sock.close()
            raise WebSocketError(f"websocket upgrade refused by {url}: {lines[0]}")
        sock.settimeout(None)
        return cls(sock, rest)

    @staticmethod
    def _read_head(sock):
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk or len(data) > MAX_HEADER:
                raise WebSocketError("no websocket handshake answer")
            data += chunk
        head, _, rest = data.partition(b"\r\n\r\n")
        return head, rest

    def _read(self, n):
        while len(self._buffer) < n:
            try:
                chunk = self._sock.recv(max(4096, n - len(self._buffer)))
            except OSError:
                chunk = b""
            if not chunk:
                break
            self._buffer += chunk
        data = bytes(self._buffer[:n])
        del self._buffer[:n]
        return data

    def send(self, opcode, payload=b""):
        frame = encode_frame(opcode, payload, mask=os.urandom(4))
        with self._send_lock:
            self._sock.sendall(frame)

    def recv(self):
        """Next (opcode, payload) text or binary message; answers pings; None once closed."""
        parts, kind = [], None
        while not self.closed:
            try:
                fin, opcode, payload = read_frame(self._read)
            except WebSocketError:
                self.closed = True
                return None
            if opcode == OP_PING:
                self._safe_send(OP_PONG, payload)
            elif opcode == OP_CLOSE:
                self._safe_send(OP_CLOSE, payload[:2])
                self.closed = True
            elif opcode in (OP_TEXT, OP_BINARY, OP_CONT):
                kind = opcode if opcode != OP_CONT else kind
                parts.append(payload)
                if fin:
                    return kind, b"".join(parts)
        return None

    def _safe_send(self, opcode, payload):
        try:
            self.send(opcode, payload)
        except OSError:
            self.closed = True

    def close(self):
        """Close from any thread: a blocked `recv` then returns None."""
        if not self.closed:
            self._safe_send(OP_CLOSE, struct.pack(">H", 1000))
        self.closed = True
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._sock.close()
