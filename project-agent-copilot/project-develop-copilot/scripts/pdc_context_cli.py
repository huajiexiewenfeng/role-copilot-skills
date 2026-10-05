import argparse
import json
import sys
from pathlib import Path

from pdc_context.pack import (
    DEFAULT_PACK_BYTES, DEFAULT_SOURCE_BYTES, PackError, build_pack, canonical_json,
)

MAX_MANIFEST_BYTES = 1024 * 1024


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PackError("duplicate_manifest_key")
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Capture selected UTF-8 project context without writes")
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--task-ref", required=True)
    parser.add_argument("--max-source-bytes", type=int, default=DEFAULT_SOURCE_BYTES)
    parser.add_argument("--max-pack-bytes", type=int, default=DEFAULT_PACK_BYTES)
    args = parser.parse_args(argv)
    try:
        manifest = sys.stdin.buffer.read(MAX_MANIFEST_BYTES + 1)
        if len(manifest) > MAX_MANIFEST_BYTES:
            raise PackError("manifest_too_large")
        try:
            selections = json.loads(manifest.decode("utf-8"), object_pairs_hook=_unique_object)
        except (UnicodeError, ValueError, RecursionError) as error:
            if isinstance(error, PackError):
                raise
            raise PackError("invalid_manifest") from error
        emitted = build_pack(
            args.project_root,
            project_id=args.project_id,
            task_ref=args.task_ref,
            selections=selections,
            max_source_bytes=args.max_source_bytes,
            max_pack_bytes=args.max_pack_bytes,
        )
    except PackError as error:
        sys.stderr.buffer.write(canonical_json({"status": "capture_error", "reason": error.code}) + b"\n")
        sys.stderr.buffer.flush()
        return 2
    try:
        sys.stdout.buffer.write(emitted)
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
