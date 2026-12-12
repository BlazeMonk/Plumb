#!/usr/bin/env python3
"""Generate strict static-audit CSV from structured JSONL records.

This is a deterministic formatter, not an audit engine. It never invents,
promotes, refutes, drops, or expands a research conclusion. Input records must
already contain the complete audit result and evidence identity.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import tempfile
from pathlib import Path


def load_columns(value: str) -> list[str]:
    try:
        parsed = json.loads(value, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError:
        parsed = [item.strip() for item in value.split(',') if item.strip()]
    if not isinstance(parsed, list) or not parsed:
        raise ValueError('columns must be a nonempty string array')
    if any(not isinstance(item, str) or not item for item in parsed):
        raise ValueError('columns must be a string array')
    if len(parsed) != len(set(parsed)):
        raise ValueError('columns must not contain duplicate names')
    return parsed


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def _reject_nonfinite_constant(value):
    raise ValueError(f'non-finite number is not allowed: {value}')


def _parse_record(line: str):
    return json.loads(
        line,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_nonfinite_constant,
    )


def normalize_json_field(value, field: str) -> str:
    if not isinstance(value, list):
        raise ValueError(f'{field} must be a JSON array')
    if any(not isinstance(item, str) or not item for item in value):
        raise ValueError(f'{field} must be an array of nonempty strings')
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def normalize_scalar(value, field: str) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f'{field} contains a non-finite float')
        return str(value)
    raise ValueError(
        f'{field} must be a string, finite number, or boolean; None, arrays, and objects are not allowed')


def write_delivery(
    records_path: Path,
    output_path: Path,
    columns: list[str],
    json_fields: list[str],
) -> None:
    if not records_path.is_file():
        raise ValueError(f'records file not found: {records_path}')
    if records_path.resolve() == output_path.resolve():
        raise ValueError('records and output paths must be different files')
    if output_path.is_symlink():
        raise ValueError('output path must not be a symlink')
    if len(columns) != len(set(columns)):
        raise ValueError('columns must not contain duplicate names')
    if any(field not in columns for field in json_fields):
        raise ValueError('json-fields must be declared in columns')

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=output_path.name + '.tmp-', dir=output_path.parent)
    os.close(fd)
    temporary_path = Path(temporary_name)
    row_count = 0
    try:
        with records_path.open(encoding='utf-8') as source, temporary_path.open('w', newline='', encoding='utf-8') as target:
            writer = csv.DictWriter(target, fieldnames=columns, lineterminator='\n')
            writer.writeheader()
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                try:
                    record = _parse_record(line)
                except (json.JSONDecodeError, ValueError) as error:
                    raise ValueError(
                        f'record line {line_number}: invalid JSON: {error}') from error
                row_count += 1
                if not isinstance(record, dict):
                    raise ValueError(f'record line {line_number}: top-level value must be an object')
                if set(record) != set(columns):
                    missing = sorted(set(columns) - set(record))
                    extra = sorted(set(record) - set(columns))
                    raise ValueError(
                        f'record line {line_number}: column mismatch; '
                        f'missing={missing}, extra={extra}')

                output = {}
                for field in columns:
                    value = record[field]
                    if field in json_fields:
                        output[field] = normalize_json_field(value, field)
                    else:
                        output[field] = normalize_scalar(value, field)
                writer.writerow(output)
            if row_count == 0:
                raise ValueError('records file has no rows')

        with temporary_path.open(newline='', encoding='utf-8') as verify:
            reader = csv.reader(verify, strict=True)
            if next(reader, []) != columns:
                raise ValueError('generated CSV header mismatch')
            for row in reader:
                if row and len(row) != len(columns):
                    raise ValueError(f'generated CSV row width mismatch at line {reader.line_num}')
        temporary_path.replace(output_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Generate a strict static-audit CSV from structured JSONL records.')
    parser.add_argument('--columns', required=True, help='Comma-separated columns or JSON string array')
    parser.add_argument('--records', required=True, help='Input JSONL records')
    parser.add_argument('--output', required=True, help='Output CSV path')
    parser.add_argument(
        '--json-fields', default='', help='Comma-separated fields serialized as JSON arrays')
    args = parser.parse_args()
    try:
        columns = load_columns(args.columns)
        json_fields = [item.strip() for item in args.json_fields.split(',') if item.strip()]
        write_delivery(Path(args.records), Path(args.output), columns, json_fields)
    except (OSError, ValueError) as error:
        print(f'generate_static_delivery: {error}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
