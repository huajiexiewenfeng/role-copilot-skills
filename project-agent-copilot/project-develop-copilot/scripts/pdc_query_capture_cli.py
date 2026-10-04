"""Explicit query capture entrypoint; ordinary queries do not call this module."""

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from pdc_context.capture import capture_query, read_capture
from pdc_context.pack import PackError, canonical_json
from pdc_context.records import EvidenceError
from pdc_context.trace import CODE_PATTERN, MAX_INPUT_BYTES, MAX_METADATA_BYTES, TraceError, TraceStore

RECEIPT_SCHEMA = "pdc.query-capture-receipt.v0"


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise TraceError("invalid_arguments")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise TraceError("invalid_request")
        result[key] = value
    return result


def _nonfinite(value):
    raise TraceError("invalid_request")


def _request():
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise TraceError("request_too_large")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite)
    except (UnicodeError, ValueError, RecursionError) as error:
        if isinstance(error, TraceError):
            raise
        raise TraceError("invalid_request") from error


def _receipt(result):
    run = result.run
    request = run.request
    return {
        "schema_version": RECEIPT_SCHEMA, "status": run.status,
        "run_id": result.run_id, "project_id": request["project_id"],
        "checkout_ref": request["checkout_ref"], "task_ref": request["task_ref"],
        "task_attempt_ref": request["task_attempt_ref"], "retry_of_run_id": request["retry_of_run_id"],
        "replayed": result.replayed, "evidence_ref": asdict(result.evidence_ref),
        "capture_origin": "runtime_observed", "observed_scope": run.observed_scope,
        "host_received": run.host_received, "model_adoption": run.model_adoption,
        "timing_scope": run.timing_scope, "capture_duration_ms": run.as_dict()["capture_duration_ms"],
        "versions": request["versions"], "versions_origin": run.versions_origin,
    }


def _error_receipt(code):
    return {"schema_version": RECEIPT_SCHEMA, "status": "capture_error", "code": code,
            "host_received": "unknown", "model_adoption": "unknown"}


def _bytes(receipt):
    raw = canonical_json(receipt) + b"\n"
    if len(raw) > MAX_METADATA_BYTES:
        raise TraceError("metadata_too_large")
    return raw


def _silence(stream):
    # Prevent interpreter shutdown from flushing the same broken pipe again.
    try:
        target = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(target, stream.fileno())
        finally:
            os.close(target)
    except (OSError, ValueError, AttributeError):
        pass


def _stderr(raw):
    try:
        sys.stderr.buffer.write(raw)
        sys.stderr.buffer.flush()
        return True
    except OSError:
        _silence(sys.stderr)
        return False


def _output(body, receipt):
    raw_receipt = _bytes(receipt)
    if body is not None:
        try:
            sys.stdout.buffer.write(body)
            sys.stdout.buffer.flush()
        except OSError:
            _silence(sys.stdout)
            _stderr(_bytes(_error_receipt("output_unavailable")))
            return 3
    return 0 if _stderr(raw_receipt) else 3


def main(argv=None):
    try:
        parser = SafeParser(description="Opt-in capture: requires explicit body-retention and external-state write authorization")
        commands = parser.add_subparsers(dest="command", required=True, parser_class=SafeParser)
        for command in ("init", "capture", "read"):
            child = commands.add_parser(command)
            child.add_argument("--evidence-state-dir", type=Path, required=True,
                               help="Existing S1-A evidence store outside the project; never implicitly created")
            child.add_argument("--trace-dir", type=Path, required=True,
                               help="Separate external trace directory; created only by explicit init")
            if command in ("init", "read"):
                child.add_argument("--project-id", required=True)
                child.add_argument("--checkout-ref", required=True)
            if command == "read":
                child.add_argument("--run-id", required=True)
        args = parser.parse_args(argv)
        options = {"evidence_state_dir": args.evidence_state_dir, "trace_dir": args.trace_dir}
        if args.command == "init":
            with TraceStore.create(args.trace_dir, evidence_state_dir=args.evidence_state_dir,
                                   project_id=args.project_id, checkout_ref=args.checkout_ref):
                pass
            return _output(None, {"schema_version": RECEIPT_SCHEMA, "status": "trace_initialized",
                                  "project_id": args.project_id, "checkout_ref": args.checkout_ref})
        if args.command == "capture":
            result = capture_query(_request(), **options)
        else:
            result = read_capture(args.run_id, project_id=args.project_id, checkout_ref=args.checkout_ref, **options)
        return _output(result.pack_bytes, _receipt(result))
    except Exception as error:
        code = error.code if isinstance(error, (TraceError, EvidenceError, PackError)) else "capture_unavailable"
        if type(code) is not str or CODE_PATTERN.fullmatch(code) is None:
            code = "capture_unavailable"
        return 2 if _stderr(_bytes(_error_receipt(code))) else 3


if __name__ == "__main__":
    raise SystemExit(main())
