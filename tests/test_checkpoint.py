"""Tests for CheckpointWriter protocol and NullCheckpointWriter."""

import pytest

from e2e_agent.checkpoint import CheckpointWriter, NullCheckpointWriter


class TestCheckpointWriterProtocol:
    def test_protocol_is_runtime_checkable(self):
        assert isinstance(NullCheckpointWriter(), CheckpointWriter)

    def test_non_conforming_object_fails(self):
        assert not isinstance(object(), CheckpointWriter)


class TestNullCheckpointWriter:
    @pytest.mark.asyncio
    async def test_save_succeeds_silently(self):
        writer = NullCheckpointWriter()
        await writer.save("job-1", {"step": 3, "flows": ["a", "b"]})

    @pytest.mark.asyncio
    async def test_load_returns_none(self):
        writer = NullCheckpointWriter()
        result = await writer.load("job-1")
        assert result is None

    @pytest.mark.asyncio
    async def test_clear_succeeds_silently(self):
        writer = NullCheckpointWriter()
        await writer.clear("job-1")

    @pytest.mark.asyncio
    async def test_round_trip_returns_none(self):
        writer = NullCheckpointWriter()
        await writer.save("job-1", {"step": 5})
        result = await writer.load("job-1")
        assert result is None
