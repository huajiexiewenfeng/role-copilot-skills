"""Explicit, opt-in task observations. Import and help perform no storage IO."""
import argparse
import os
import re
import sys
from pathlib import Path

from pdc_context.observation import (MAX_INPUT_BYTES, ObservationError, canonical_json,
    digest, exact, identifier, parse_json, require, validate_anchor, validate_link, validate_record)
from pdc_context.observation_export import export_roster
from pdc_context.observation_store import ObservationStore

RECEIPT_SCHEMA = "pdc.observation-receipt.v0"


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise ObservationError("invalid_arguments")


def _input():
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    require(len(raw) <= MAX_INPUT_BYTES, "input_too_large")
    return parse_json(raw)


def _silence(stream):
    try:
        target = os.open(os.devnull, os.O_WRONLY)
        try: os.dup2(target, stream.fileno())
        finally: os.close(target)
    except (OSError, ValueError, AttributeError):
        pass


def _stderr(value):
    raw = canonical_json(value) + b"\n"
    require(len(raw) <= 1024, "output_unavailable")
    try:
        sys.stderr.buffer.write(raw); sys.stderr.buffer.flush()
        return True
    except OSError:
        _silence(sys.stderr)
        return False


def _error(action, code):
    return {"schema_version": RECEIPT_SCHEMA, "action": action, "status": "error", "code": code}


def _output(action, raw):
    import hashlib
    receipt = {"schema_version": RECEIPT_SCHEMA, "action": action, "status": "ok",
               "output_sha256": hashlib.sha256(raw).hexdigest()}
    try:
        sys.stdout.buffer.write(raw); sys.stdout.buffer.flush()
    except OSError:
        _silence(sys.stdout); _stderr(_error(action, "output_unavailable"))
        return 3
    return 0 if _stderr(receipt) else 3


def main(argv=None):
    action = "unknown"
    try:
        parser = SafeParser(description="Opt-in local task evidence; requires explicit external state paths")
        commands = parser.add_subparsers(dest="command", required=True, parser_class=SafeParser)
        for command in ("init", "append", "anchor", "link", "snapshot", "export"):
            child = commands.add_parser(command)
            child.add_argument("--observation-dir", type=Path, required=True)
            child.add_argument("--project-id", required=True); child.add_argument("--checkout-ref", required=True)
            if command == "init":
                child.add_argument("--project-root", type=Path, required=True)
                child.add_argument("--evidence-state-dir", type=Path, required=True)
                child.add_argument("--trace-dir", type=Path, required=True)
            if command == "snapshot": child.add_argument("--data-cutoff")
        args = parser.parse_args(argv); action = args.command
        identifier(args.project_id); identifier(args.checkout_ref)
        options = {"project_id": args.project_id, "checkout_ref": args.checkout_ref}
        if action in ("append", "anchor", "link", "export"):
            value = _input()
            if action == "append": value = validate_record(value)
            elif action == "link": value = validate_link(value)
            elif action == "anchor":
                exact(value, {"anchor_id", "metadata", "body_text"}, "invalid_anchor")
                require(value["body_text"] is None or type(value["body_text"]) is str, "invalid_anchor")
                body = None if value["body_text"] is None else value["body_text"].encode("utf-8", errors="strict")
                validate_anchor(value["anchor_id"], value["metadata"], body)
            else:
                exact(value, {"roster_id", "snapshot"}); identifier(value["roster_id"])
        elif not sys.stdin.isatty():
            require(sys.stdin.buffer.read(MAX_INPUT_BYTES + 1) == b"", "invalid_arguments")
        if action == "init":
            with ObservationStore.create(args.observation_dir, **options, project_root=args.project_root,
                    evidence_state_dir=args.evidence_state_dir, trace_dir=args.trace_dir) as store:
                output = {"schema_version": "pdc.observation-init.v0", **options, "binding_sha256": digest(store._config)}
        else:
            with ObservationStore.open(args.observation_dir, **options, read_only=action in ("snapshot", "export")) as store:
                if action == "append": output = store.append_record(value)
                elif action == "anchor": output = store.put_anchor(value["anchor_id"], value["metadata"], body)
                elif action == "link": output = store.link_run(value)
                elif action == "snapshot": output = store.snapshot(data_cutoff=args.data_cutoff)
                else:
                    raw = export_roster(store, roster_id=value["roster_id"], snapshot=value["snapshot"])
                    return _output(action, raw)
        return _output(action, canonical_json(output) + b"\n")
    except Exception as error:
        code = error.code if isinstance(error, ObservationError) else "observation_unavailable"
        if type(code) is not str or re.fullmatch(r"[a-z][a-z0-9_]{0,63}", code) is None:
            code = "observation_unavailable"
        return 2 if _stderr(_error(action, code)) else 3


if __name__ == "__main__":
    raise SystemExit(main())
