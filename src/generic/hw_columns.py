"""The recogniser with one more output for the graphics card: only the columns the reader uses (ADR-059).

The model's output is its softmax over all 18,710 classes; the reader keeps 96 of them (``card_columns``). On the
card the whole output had to come back to the processor for every batch (48-383 MB), which took about as long as
the model itself. ``with_columns`` adds one ``Gather`` of those columns after the softmax as a SECOND output; the
first output and every node before it are kept, so the model computes exactly what it computed before, and only the
small output crosses back. It is built in memory from the shipped model's bytes (no second model file, no ``onnx``
package: the protobuf fields are appended as they are encoded). The processor never uses it: it reads the official
file. The card process checks on real lines that the columns are bit for bit those of the full output, and uses the
full output when they are not (``hw_card.card_main``).
"""

from __future__ import annotations

from typing import Iterator, Sequence, Tuple

import numpy as np

OUTPUT = "crator_columns"
MASS = "crator_mass"  # each frame's total probability over all classes (a third output)
_INDICES = "crator_columns_indices"


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        low = value & 0x7F
        value >>= 7
        if value:
            out.append(low | 0x80)
        else:
            out.append(low)
            return bytes(out)


def _read_varint(data: bytes, at: int) -> Tuple[int, int]:
    shift = value = 0
    while True:
        if at >= len(data):
            raise ValueError("truncated varint")
        byte = data[at]
        at += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, at
        shift += 7
        if shift > 63:
            raise ValueError("varint too long")


def _fields(data: bytes) -> Iterator[Tuple[int, int, int, int, int]]:
    """``(field, wire type, value start, value end, field start)`` for each top-level field of a message."""
    at = 0
    while at < len(data):
        start = at
        key, at = _read_varint(data, at)
        field, wire = key >> 3, key & 7
        if wire == 0:
            _value, end = _read_varint(data, at)
        elif wire == 1:
            end = at + 8
        elif wire == 2:
            size, at = _read_varint(data, at)
            end = at + size
        elif wire == 5:
            end = at + 4
        else:
            raise ValueError(f"unexpected wire type {wire}")
        if end > len(data):
            raise ValueError("truncated field")
        yield field, wire, at, end, start
        at = end


def _bytes_field(field: int, payload: bytes) -> bytes:
    return _varint((field << 3) | 2) + _varint(len(payload)) + payload


def _int_field(field: int, value: int) -> bytes:
    return _varint(field << 3) + _varint(value)


def with_columns(model: bytes, columns: Sequence[int]) -> bytes:
    """The model's bytes with two more outputs: ``OUTPUT`` = ``Gather(first output, columns, axis=2)`` and ``MASS`` =
    ``ReduceSum(first output, axes=[2])``.

    ONNX field numbers: ModelProto.graph = 7; GraphProto.node = 1, .initializer = 5, .output = 12;
    ValueInfoProto.name = 1, .type = 2; NodeProto.input = 1, .output = 2, .name = 3, .op_type = 4, .attribute = 5;
    AttributeProto.name = 1, .i = 3, .type = 20 (INT = 2); TensorProto.dims = 1, .data_type = 2 (INT64 = 7),
    .name = 8, .raw_data = 9; TypeProto.tensor_type = 1, Tensor.elem_type = 1 (FLOAT = 1).
    Raises ``ValueError`` when the bytes are not a model with a graph and an output (the caller then reads the full
    output)."""
    model = bytes(model)
    graph = [(start, end, head) for field, wire, start, end, head in _fields(model) if field == 7 and wire == 2]
    if len(graph) != 1:
        raise ValueError("no single graph in the model")
    start, end, head = graph[0]
    body = model[start:end]
    outputs = [body[s:e] for field, wire, s, e, _h in _fields(body) if field == 12 and wire == 2]
    if not outputs:
        raise ValueError("the graph has no output")
    names = [outputs[0][s:e] for field, wire, s, e, _h in _fields(outputs[0]) if field == 1 and wire == 2]
    if not names:
        raise ValueError("the graph's output has no name")
    first = names[0]
    indices = np.asarray([int(c) for c in columns], "<i8")
    if not len(indices) or (indices < 0).any():
        raise ValueError("no columns")
    tensor = _int_field(1, len(indices)) + _int_field(2, 7) + _bytes_field(8, _INDICES.encode()) + _bytes_field(9, indices.tobytes())
    attribute = _bytes_field(1, b"axis") + _int_field(3, 2) + _int_field(20, 2)
    node = (_bytes_field(1, first) + _bytes_field(1, _INDICES.encode()) + _bytes_field(2, OUTPUT.encode())
            + _bytes_field(3, b"crator_columns_gather") + _bytes_field(4, b"Gather") + _bytes_field(5, attribute))
    value_info = _bytes_field(1, OUTPUT.encode()) + _bytes_field(2, _bytes_field(1, _int_field(1, 1)))
    # And each frame's total probability over all classes (ReduceSum over the class axis, opset 11: axes as an
    # attribute, INTS = 7): a softmax sums to 1, so a card whose arithmetic went wrong shows it in every batch.
    axes = _bytes_field(1, b"axes") + _int_field(8, 2) + _int_field(20, 7)
    keep = _bytes_field(1, b"keepdims") + _int_field(3, 0) + _int_field(20, 2)
    total = (_bytes_field(1, first) + _bytes_field(2, MASS.encode()) + _bytes_field(3, b"crator_columns_mass")
             + _bytes_field(4, b"ReduceSum") + _bytes_field(5, axes) + _bytes_field(5, keep))
    mass_info = _bytes_field(1, MASS.encode()) + _bytes_field(2, _bytes_field(1, _int_field(1, 1)))
    body += (_bytes_field(1, node) + _bytes_field(1, total) + _bytes_field(5, tensor) + _bytes_field(12, value_info)
             + _bytes_field(12, mass_info))
    return model[:head] + _bytes_field(7, body) + model[end:]


def first_output_name(model: bytes) -> str:
    """The name of the model's first graph output (the full softmax)."""
    model = bytes(model)
    for field, wire, start, end, _head in _fields(model):
        if field == 7 and wire == 2:
            body = model[start:end]
            for f2, w2, s2, e2, _h2 in _fields(body):
                if f2 == 12 and w2 == 2:
                    out = body[s2:e2]
                    for f3, w3, s3, e3, _h3 in _fields(out):
                        if f3 == 1 and w3 == 2:
                            return out[s3:e3].decode("utf-8")
    raise ValueError("the graph has no output")
