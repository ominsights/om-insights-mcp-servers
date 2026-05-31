"""Shared pytest bootstrap for the MCP Server test tree."""

import socket
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
	sys.path.insert(0, str(REPO_ROOT))


def pytest_collection_modifyitems(items):
	"""Existing MCP tests are unit tests unless a test opts into integration."""
	for item in items:
		if item.get_closest_marker("integration") is None and item.get_closest_marker("unit") is None:
			item.add_marker(pytest.mark.unit)


@pytest.fixture(autouse=True)
def block_external_network(request, monkeypatch):
	"""Unit tests must not open real sockets to providers, databases, Redis, or BS."""
	if request.node.get_closest_marker("integration") is not None:
		return

	def _blocked_connect(*_args, **_kwargs):
		raise AssertionError("Unit tests must not open real network sockets. Mark deliberate external tests as integration.")

	monkeypatch.setattr(socket.socket, "connect", _blocked_connect)
	monkeypatch.setattr(socket.socket, "connect_ex", _blocked_connect)
