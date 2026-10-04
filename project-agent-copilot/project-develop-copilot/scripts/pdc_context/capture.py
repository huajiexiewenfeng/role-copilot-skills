import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from .pack import ID_PATTERN, PackError, build_pack, canonical_json
from .records import EvidenceError, EvidenceRef
from .store import EvidenceStore
from .trace import CODE_PATTERN, ContextRun, TraceError, TraceStore, evidence_id_for, validate_request


@dataclass(frozen=True)
class CaptureRequest:
    request_json: str

    @classmethod
    def from_mapping(cls, request):
        return cls(canonical_json(validate_request(request)).decode("utf-8"))

    def as_mapping(self):
        try:
            request = validate_request(json.loads(self.request_json))
            if canonical_json(request).decode("utf-8") != self.request_json:
                raise TraceError("invalid_request")
            return request
        except (ValueError, UnicodeError, TypeError, RecursionError) as error:
            if isinstance(error, TraceError):
                raise
            raise TraceError("invalid_request") from error


@dataclass(frozen=True)
class CaptureResult:
    pack_bytes: bytes
    run_id: str
    evidence_ref: EvidenceRef
    replayed: bool
    run: ContextRun


def _safe_error(error):
    if isinstance(error, (TraceError, EvidenceError, PackError)):
        code = error.code
        if type(code) is str and CODE_PATTERN.fullmatch(code):
            return TraceError(code)
    return TraceError("capture_unavailable")


def _historical(run, evidence_state_dir):
    if run.status == "incomplete":
        raise TraceError("run_incomplete")
    if run.status == "capture_failed":
        raise TraceError(run.error_code)
    request = run.request
    try:
        with EvidenceStore.open(evidence_state_dir, project_id=request["project_id"], checkout_ref=request["checkout_ref"]) as store:
            raw = store.read_context_pack(run.evidence_ref)
    except EvidenceError as error:
        raise TraceError(error.code) from error
    return CaptureResult(raw, run.run_id, run.evidence_ref, True, run)


def _existing(trace, request):
    try:
        run = trace.get_run(request["run_id"])
    except TraceError as error:
        if error.code == "run_missing":
            return None
        raise
    if run.request_sha256 != hashlib.sha256(canonical_json(request)).hexdigest():
        raise TraceError("run_conflict")
    return run


def _current_root(request, binding):
    if request["project_root"] != binding.project_root:
        raise TraceError("binding_conflict")
    try:
        root = Path(request["project_root"]).resolve(strict=True)
        if not root.is_dir():
            raise TraceError("source_unavailable")
        if os.path.normcase(str(root)) != binding.project_root:
            raise TraceError("binding_conflict")
        return root
    except (OSError, RuntimeError, ValueError) as error:
        if isinstance(error, TraceError):
            raise
        raise TraceError("source_unavailable") from error


def _record_failure(trace, run_id, code):
    try:
        trace.finish_run(run_id, error_code=code)
    except Exception:
        # A failed terminal write leaves incomplete; the original failure remains.
        pass


def capture_query(request, *, evidence_state_dir, trace_dir):
    request = request.as_mapping() if type(request) is CaptureRequest else validate_request(request)
    options = {"evidence_state_dir": evidence_state_dir, "project_id": request["project_id"],
               "checkout_ref": request["checkout_ref"]}
    # Completed/failed/incomplete resends take a strictly read-only history path.
    with TraceStore.open(trace_dir, **options) as history:
        run = _existing(history, request)
        if run is not None:
            return _historical(run, evidence_state_dir)
        root = _current_root(request, history.binding)
    with TraceStore.open(trace_dir, **options, read_only=False) as trace:
        if not trace.begin_run(request):
            return _historical(_existing(trace, request), evidence_state_dir)
        try:
            raw = build_pack(root, project_id=request["project_id"], task_ref=request["task_ref"],
                             selections=request["selections"], max_source_bytes=request["max_source_bytes"],
                             max_pack_bytes=request["max_pack_bytes"])
            with EvidenceStore.open(evidence_state_dir, project_id=request["project_id"],
                                    checkout_ref=request["checkout_ref"], read_only=False) as evidence:
                ref = evidence.put_context_pack(evidence_id_for(request["run_id"]), raw)
        except Exception as error:
            safe = _safe_error(error)
            _record_failure(trace, request["run_id"], safe.code)
            raise safe from error
        # From this point, storage may already have committed. Never fabricate a
        # failed terminal to repair a missing successful one or guess delivery.
        try:
            trace.finish_run(request["run_id"], evidence_ref=ref)
            run = trace.get_run(request["run_id"])
        except Exception as error:
            raise _safe_error(error) from error
        return CaptureResult(raw, request["run_id"], ref, False, run)


def read_capture(run_id, *, evidence_state_dir, trace_dir, project_id, checkout_ref):
    if type(run_id) is not str or ID_PATTERN.fullmatch(run_id) is None:
        raise TraceError("invalid_id")
    with TraceStore.open(trace_dir, evidence_state_dir=evidence_state_dir, project_id=project_id,
                         checkout_ref=checkout_ref) as history:
        return _historical(history.get_run(run_id), evidence_state_dir)
