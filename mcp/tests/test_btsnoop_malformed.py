"""Malformed btsnoop captures fail clearly or are skipped."""

import struct

import pytest

from brx_mcp.btsnoop import extract_att, parse_btsnoop

HEADER = b"btsnoop\x00" + struct.pack(">II", 1, 1002)


def _write(tmp_path, data):
    path = tmp_path / "capture.log"
    path.write_bytes(data)
    return path


def test_truncated_header_raises_clear_error(tmp_path):
    with pytest.raises(ValueError, match="truncated btsnoop header"):
        parse_btsnoop(_write(tmp_path, b"btsnoop\x00"))


def test_record_shorter_than_stated_length_raises(tmp_path):
    record = struct.pack(">IIIiq", 10, 10, 0, 0, 0) + b"\x02\x00"
    with pytest.raises(ValueError, match="truncated btsnoop record"):
        parse_btsnoop(_write(tmp_path, HEADER + record))


def test_non_acl_packet_is_skipped(tmp_path):
    packet = b"\x04\x0e\x04\x01\x03\x0c\x00"  # HCI event, not ACL data
    record = struct.pack(">IIIiq", len(packet), len(packet), 0, 0, 0) + packet
    packets = parse_btsnoop(_write(tmp_path, HEADER + record))
    assert len(packets) == 1
    assert extract_att(packets) == []
