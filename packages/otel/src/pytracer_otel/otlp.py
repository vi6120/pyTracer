"""Read OpenTelemetry traces in the OTLP/JSON encoding.

Accepts what the OpenTelemetry Collector's ``file`` exporter and most backends'
"download trace" buttons write: one ``ExportTraceServiceRequest`` object
(``{"resourceSpans": [...]}``), several of them one per line, or a list of them.
Each span comes out as a :class:`RawSpan` with its attributes decoded from OTLP's
``AnyValue`` wrappers into plain Python values, and its ids as lowercase hex.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RawSpan:
    """One span as the trace carries it, before any convention is applied."""

    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    start_time_ns: int
    end_time_ns: int | None
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    status: str = "unset"  # "unset", "ok" or "error"
    status_message: str | None = None
    resource: dict[str, Any] = field(default_factory=dict)


def any_value(value: Any) -> Any:
    """Decode an OTLP ``AnyValue`` (``{"stringValue": ...}`` and friends)."""
    if not isinstance(value, Mapping):
        return value
    if "stringValue" in value:
        return value["stringValue"]
    if "boolValue" in value:
        return bool(value["boolValue"])
    if "intValue" in value:
        return int(value["intValue"])
    if "doubleValue" in value:
        return float(value["doubleValue"])
    if "arrayValue" in value:
        return [any_value(v) for v in (value["arrayValue"] or {}).get("values") or []]
    if "kvlistValue" in value:
        return key_values((value["kvlistValue"] or {}).get("values") or [])
    if "bytesValue" in value:
        return value["bytesValue"]
    return None


def key_values(items: Any) -> dict[str, Any]:
    """Decode an OTLP ``KeyValue`` list; a plain dict is taken as it is."""
    if isinstance(items, Mapping):
        return dict(items)
    return {str(kv.get("key")): any_value(kv.get("value")) for kv in items or [] if isinstance(kv, Mapping)}


def hex_id(value: Any, length: int) -> str | None:
    """An id as ``length`` lowercase hex characters.

    OTLP/JSON writes ids as hex, but some exporters write the protobuf bytes in
    base64; other sources (an older Langfuse) use UUIDs or free text. Anything
    that is not already hex of the right length is decoded from base64 when it
    fits, else hashed to a stable id, so parent links still resolve.
    """
    if value is None or value == "":
        return None
    text = str(value).strip().lower().replace("-", "")
    if len(text) == length and all(c in "0123456789abcdef" for c in text) and set(text) != {"0"}:
        return text
    try:
        raw = base64.b64decode(str(value), validate=True)
    except (binascii.Error, ValueError):
        raw = b""
    if len(raw) * 2 == length and any(raw):
        return raw.hex()
    return hashlib.sha256(str(value).encode()).hexdigest()[:length]


def _status(span: Mapping[str, Any]) -> tuple[str, str | None]:
    status = span.get("status") or {}
    code = status.get("code")
    message = status.get("message") or None
    if code in (2, "2", "STATUS_CODE_ERROR", "ERROR", "error"):
        return "error", message
    if code in (1, "1", "STATUS_CODE_OK", "OK", "ok"):
        return "ok", message
    return "unset", message


def _nanos(value: Any) -> int | None:
    if value in (None, "", 0, "0"):
        return None
    return int(value)


def _requests(data: Any) -> Iterator[Mapping[str, Any]]:
    if isinstance(data, list):
        for item in data:
            yield from _requests(item)
    elif isinstance(data, Mapping):
        yield data


def load_json(text: str) -> Any:
    """Parse one JSON document, or JSON lines (one document per line) as a list."""
    text = text.strip()
    try:
        return json.loads(text)
    except ValueError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]


def is_otlp(data: Any) -> bool:
    return any("resourceSpans" in r for r in _requests(data))


def read_spans(data: Any) -> list[RawSpan]:
    """Every span in OTLP/JSON ``data`` (already parsed), in start order."""
    spans: list[RawSpan] = []
    for request in _requests(data):
        for resource_spans in request.get("resourceSpans") or []:
            resource = key_values((resource_spans.get("resource") or {}).get("attributes"))
            scopes = (
                resource_spans.get("scopeSpans") or resource_spans.get("instrumentationLibrarySpans") or []
            )
            for scope in scopes:
                for span in scope.get("spans") or []:
                    trace_id = hex_id(span.get("traceId"), 32)
                    span_id = hex_id(span.get("spanId"), 16)
                    start = _nanos(span.get("startTimeUnixNano"))
                    if trace_id is None or span_id is None or start is None:
                        continue
                    end = _nanos(span.get("endTimeUnixNano"))
                    status, message = _status(span)
                    spans.append(
                        RawSpan(
                            trace_id=trace_id,
                            span_id=span_id,
                            parent_span_id=hex_id(span.get("parentSpanId"), 16),
                            name=str(span.get("name") or ""),
                            start_time_ns=start,
                            end_time_ns=end if end is None or end >= start else start,
                            attributes=key_values(span.get("attributes")),
                            events=[
                                (str(e.get("name") or ""), key_values(e.get("attributes")))
                                for e in span.get("events") or []
                                if isinstance(e, Mapping)
                            ],
                            status=status,
                            status_message=message,
                            resource=resource,
                        )
                    )
    spans.sort(key=lambda s: s.start_time_ns)
    return spans
