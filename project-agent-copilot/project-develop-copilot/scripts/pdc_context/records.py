from dataclasses import dataclass, field


class EvidenceError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ProjectBinding:
    project_id: str
    checkout_ref: str
    project_root: str


@dataclass(frozen=True)
class PackDescriptor:
    project_id: str
    task_ref: str
    content_sha256: str
    content_bytes: int
    payload_sha256: str


@dataclass(frozen=True)
class EvidenceRef:
    project_id: str
    checkout_ref: str
    evidence_id: str
    task_ref: str
    content_sha256: str
    content_bytes: int
    payload_sha256: str
    schema_version: str = field(default="pdc.evidence-ref.v0", init=False)
    kind: str = field(default="context_pack", init=False)
    storage_origin: str = field(default="runtime_observed", init=False)
    input_origin: str = field(default="caller_supplied", init=False)
    observed_scope: str = field(default="stored_pack_bytes_only", init=False)
