"""Relay this container's gpg-agent socket to Gpg4win's agent on the Windows host.

On Windows, GnuPG has no Unix sockets: its "socket" file (libassuan socket emulation) holds a localhost
TCP port, a newline and a 16-byte nonce. A client connects to the port and sends the nonce first. Docker
Desktop routes host.docker.internal to the host's localhost, so this relay listens on the container's
agent socket and, per connection, reads the current port and nonce, connects, sends the nonce, then
copies bytes both ways. Reading the file per connection follows an agent restart (new port, new nonce).

Point it at S.gpg-agent.extra, the restricted socket GnuPG provides for forwarding: it can sign and
decrypt, but not export keys or change passphrases. The passphrase prompt (pinentry) appears on Windows.

    python3 gpg_agent_relay.py LISTEN_SOCKET HOST_SOCKET_FILE [HOST]
"""

import asyncio
import os
import sys
from pathlib import Path

NONCE_LENGTH = 16


def read_assuan_socket(path) -> tuple[int, bytes]:
    """Return the (port, nonce) a Windows libassuan socket file holds."""
    port, _, nonce = Path(path).read_bytes().partition(b"\n")
    if len(nonce) != NONCE_LENGTH:
        raise ValueError(f"{path} is not a libassuan socket file")
    return int(port), nonce


async def _copy(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()


def _handler(host_socket_file, host):
    async def handle(client_reader, client_writer):
        try:
            port, nonce = read_assuan_socket(host_socket_file)
            agent_reader, agent_writer = await asyncio.open_connection(host, port)
        except (OSError, ValueError) as exc:
            print(f"gpg-agent relay: cannot reach the host agent: {exc}", file=sys.stderr)
            client_writer.close()
            return
        agent_writer.write(nonce)
        await agent_writer.drain()
        await asyncio.gather(
            _copy(client_reader, agent_writer), _copy(agent_reader, client_writer), return_exceptions=True
        )

    return handle


async def serve(listen_socket, host_socket_file, host="host.docker.internal"):
    """Listen on ``listen_socket`` (owner-only) and relay each connection to the host agent."""
    listen_socket = Path(listen_socket)
    listen_socket.unlink(missing_ok=True)
    server = await asyncio.start_unix_server(_handler(host_socket_file, host), path=str(listen_socket))
    os.chmod(listen_socket, 0o600)
    return server


async def _main(listen_socket, host_socket_file, host="host.docker.internal"):
    server = await serve(listen_socket, host_socket_file, host)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(_main(*sys.argv[1:4]))
