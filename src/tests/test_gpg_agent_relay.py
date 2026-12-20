# -*- coding: utf-8 -*-
"""The dev container's relay to Gpg4win's gpg-agent on the Windows host (.devcontainer/gpg_agent_relay.py)."""
import asyncio
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("gpg_agent_relay", ROOT / ".devcontainer" / "gpg_agent_relay.py")
relay = importlib.util.module_from_spec(_spec)
_writes_bytecode, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # no __pycache__ in .devcontainer/
_spec.loader.exec_module(relay)
sys.dont_write_bytecode = _writes_bytecode

NONCE = bytes(range(16))


async def _fake_agent(received):
    """A stand-in for Gpg4win's agent: records what arrives, then answers each line with OK."""

    async def handle(reader, writer):
        received.append(await reader.readexactly(16))
        while line := await reader.readline():
            received.append(line)
            writer.write(b"OK " + line)
            await writer.drain()
        writer.close()

    return await asyncio.start_server(handle, "127.0.0.1", 0)


def _socket_file(path, server):
    port = server.sockets[0].getsockname()[1]
    path.write_bytes(f"{port}\n".encode() + NONCE)


async def _ask(listen_path, line):
    reader, writer = await asyncio.open_unix_connection(str(listen_path))
    writer.write(line)
    await writer.drain()
    answer = await reader.readline()
    writer.close()
    return answer


def test_read_assuan_socket_gives_the_port_and_nonce(tmp_path):
    socket_file = tmp_path / "S.gpg-agent.extra"
    socket_file.write_bytes(b"50424\n" + NONCE)
    assert relay.read_assuan_socket(socket_file) == (50424, NONCE)


def test_the_nonce_goes_first_and_traffic_flows_both_ways(tmp_path):
    async def scenario():
        received = []
        agent = await _fake_agent(received)
        socket_file = tmp_path / "S.gpg-agent.extra"
        _socket_file(socket_file, agent)
        server = await relay.serve(tmp_path / "S.gpg-agent", socket_file, "127.0.0.1")
        answer = await _ask(tmp_path / "S.gpg-agent", b"GETINFO version\n")
        server.close()
        agent.close()
        return received, answer

    received, answer = asyncio.run(scenario())
    assert received[:2] == [NONCE, b"GETINFO version\n"]
    assert answer == b"OK GETINFO version\n"


def test_each_connection_rereads_the_port_so_an_agent_restart_is_followed(tmp_path):
    async def scenario():
        first, second = [], []
        socket_file = tmp_path / "S.gpg-agent.extra"
        old = await _fake_agent(first)
        _socket_file(socket_file, old)
        server = await relay.serve(tmp_path / "S.gpg-agent", socket_file, "127.0.0.1")
        await _ask(tmp_path / "S.gpg-agent", b"one\n")
        old.close()
        new = await _fake_agent(second)  # Kleopatra restarted: new port, rewritten socket file
        _socket_file(socket_file, new)
        await _ask(tmp_path / "S.gpg-agent", b"two\n")
        server.close()
        new.close()
        return first, second

    first, second = asyncio.run(scenario())
    assert b"one\n" in first and b"two\n" in second


def test_an_unreachable_agent_closes_the_client_instead_of_hanging(tmp_path):
    async def scenario():
        socket_file = tmp_path / "S.gpg-agent.extra"
        socket_file.write_bytes(b"1\n" + NONCE)  # nothing listens on port 1
        server = await relay.serve(tmp_path / "S.gpg-agent", socket_file, "127.0.0.1")
        answer = await asyncio.wait_for(_ask(tmp_path / "S.gpg-agent", b"GETINFO version\n"), timeout=5)
        server.close()
        return answer

    assert asyncio.run(scenario()) == b""
