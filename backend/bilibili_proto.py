"""Minimal protobuf reader for Bilibili's ``/x/v2/subtitle/web/view``.

The endpoint replies with a protobuf message instead of JSON::

    message Response {
      Data data = 1;
    }
    message Data {
      repeated Subtitle subtitles = 3;
    }
    message Subtitle {
      int64 id = 1;
      string id_str = 2;
      string lan = 3;
      string lan_doc = 4;
      string subtitle_url = 5;
    }

Only the fields above are read; unknown fields are skipped by wire type so a
schema change on Bilibili's side degrades instead of crashing.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProtoField:
    number: int
    wire_type: int
    varint: int | None = None
    data: bytes | None = None


def _read_varint(payload: bytes, offset: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while offset < len(payload):
        byte = payload[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
        if shift > 63:
            raise ValueError("protobuf varint is too long")
    raise ValueError("unterminated protobuf varint")


def decode_message(payload: bytes) -> list[ProtoField]:
    fields: list[ProtoField] = []
    offset = 0
    while offset < len(payload):
        key, offset = _read_varint(payload, offset)
        number = key >> 3
        wire_type = key & 0x07
        if number <= 0:
            raise ValueError("invalid protobuf field number")

        if wire_type == 0:
            value, offset = _read_varint(payload, offset)
            fields.append(ProtoField(number, wire_type, varint=value))
        elif wire_type == 1:
            end = offset + 8
            if end > len(payload):
                raise ValueError("truncated protobuf fixed64 field")
            fields.append(ProtoField(number, wire_type, data=payload[offset:end]))
            offset = end
        elif wire_type == 2:
            length, offset = _read_varint(payload, offset)
            end = offset + length
            if end > len(payload):
                raise ValueError("truncated protobuf bytes field")
            fields.append(ProtoField(number, wire_type, data=payload[offset:end]))
            offset = end
        elif wire_type == 5:
            end = offset + 4
            if end > len(payload):
                raise ValueError("truncated protobuf fixed32 field")
            fields.append(ProtoField(number, wire_type, data=payload[offset:end]))
            offset = end
        else:
            raise ValueError(f"unsupported protobuf wire type: {wire_type}")
    return fields


def _bytes_field(fields: list[ProtoField], number: int) -> bytes | None:
    return next(
        (field.data for field in fields if field.number == number and field.wire_type == 2),
        None,
    )


def _varint_field(fields: list[ProtoField], number: int) -> int | None:
    return next(
        (field.varint for field in fields if field.number == number and field.wire_type == 0),
        None,
    )


def _text_field(fields: list[ProtoField], number: int) -> str | None:
    value = _bytes_field(fields, number)
    return value.decode("utf-8", errors="replace") if value is not None else None


def parse_web_subtitle_response(payload: bytes) -> list[dict]:
    """Return subtitle tracks, tolerating malformed or unexpected payloads."""
    if not payload:
        return []
    try:
        top_fields = decode_message(payload)
        data_payload = _bytes_field(top_fields, 1)
        if not data_payload:
            return []

        tracks: list[dict] = []
        for field in decode_message(data_payload):
            if field.number != 3 or field.wire_type != 2 or not field.data:
                continue
            item_fields = decode_message(field.data)
            language = _text_field(item_fields, 3)
            subtitle_url = _text_field(item_fields, 5)
            if not language or not subtitle_url:
                continue
            tracks.append(
                {
                    "id": _varint_field(item_fields, 1),
                    "id_str": _text_field(item_fields, 2),
                    "lan": language,
                    "lan_doc": _text_field(item_fields, 4) or "",
                    "subtitle_url": subtitle_url,
                }
            )
        return tracks
    except ValueError:
        return []
