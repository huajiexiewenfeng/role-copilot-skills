"""Export material in a fixed frame. Declarations remain declarations."""
from .observation import (EXPORT_SCHEMA, MAX_EXPORT_BYTES, MAX_EXPORT_RECORDS,
                         canonical_json, identifier, require)


def _dependencies(record):
    payload = record["payload"]
    refs = []
    if record["supersedes"] is not None: refs.append(record["supersedes"])
    for key in ("basis_anchor_ids", "artifact_anchor_ids", "resolves", "task_refs"):
        refs.extend(payload.get(key, []))
    for key in ("task_ref", "task_attempt_ref", "predecessor_task_ref", "retry_of_attempt_ref", "previous_roster_id", "roster_id"):
        if payload.get(key) is not None and payload[key] != record["record_id"]: refs.append(payload[key])
    for entry in payload.get("entries", []):
        refs.append(entry["task_ref"]); refs.extend(entry["reason_anchor_ids"])
    return refs


def _has_complete_intervention_declaration(coverage, window):
    declarations = [item["record"] for item in coverage
                    if item["record"]["payload"]["domain"] == "intervention"]
    superseded = {record["supersedes"] for record in declarations
                  if record["supersedes"] is not None}
    # Explicit revisions affect the diagnostic; every raw declaration stays in the export.
    applicable = [record["payload"] for record in declarations
                  if record["record_id"] not in superseded
                  and record["payload"]["window_start"] <= window["window_end"]
                  and record["payload"]["window_end"] >= window["window_start"]]
    if any(payload["completeness"] != "complete" for payload in applicable):
        return False
    return any(payload["window_start"] <= window["window_start"]
               and payload["window_end"] >= window["window_end"]
               for payload in applicable)


def export_roster(store, *, roster_id, snapshot):
    identifier(roster_id)
    records, anchors = store._snapshot_view(snapshot)
    by_id = {item["record"]["record_id"]: item for item in records}
    by_id.update({item["anchor_id"]: item for item in anchors})
    roster = by_id.get(roster_id)
    require(roster is not None and "record" in roster and roster["record"]["kind"] == "roster", "missing_reference")
    task_refs = {entry["task_ref"] for entry in roster["record"]["payload"]["entries"]}
    relevant = {roster_id}
    for item in records:
        record, payload = item["record"], item["record"]["payload"]
        if record["kind"] != "roster" and (payload.get("task_ref") in task_refs or
                (record["kind"] == "run_association" and payload["roster_id"] == roster_id)):
            relevant.add(record["record_id"])
    todo = list(relevant); visited = set()
    while todo:
        ref = todo.pop()
        if ref in visited: continue
        item = by_id.get(ref); require(item is not None, "missing_reference")
        visited.add(ref)
        require(len(visited) <= MAX_EXPORT_RECORDS, "export_too_large")
        if "record" in item: todo.extend(_dependencies(item["record"]))
    ordered = sorted((by_id[ref] for ref in visited), key=lambda item: item["seq"])
    observations = [item for item in ordered if "record" in item]
    associations = [item for item in observations if item["record"]["kind"] == "run_association"]
    anchor_rows = [item for item in ordered if "metadata" in item]
    tasks = []
    for entry in roster["record"]["payload"]["entries"]:
        task_ref = entry["task_ref"]; definition = by_id.get(task_ref)
        require(definition is not None and "record" in definition and definition["record"]["kind"] == "task", "missing_reference")
        related = [item for item in observations if item["record"]["payload"].get("task_ref") == task_ref]
        groups = {kind: [item for item in related if item["record"]["kind"] == kind]
                  for kind in ("attempt", "outcome", "intervention", "coverage")}
        exclusive = [item for item in associations if item["record"]["payload"]["association"] == "exclusive" and item["record"]["payload"]["task_refs"] == [task_ref]]
        gaps = []
        if not groups["outcome"]: gaps.append("outcome_unknown")
        if not _has_complete_intervention_declaration(groups["coverage"], roster["record"]["payload"]):
            gaps.append("intervention_coverage_unknown")
        if any(item["record"]["payload"]["assertion"] == "success" and not item["record"]["payload"]["artifact_anchor_ids"] for item in groups["outcome"]):
            gaps.append("success_without_artifact")
        assertions = {item["record"]["payload"]["assertion"] for item in groups["outcome"]}
        if {"success", "failure"} <= assertions: gaps.append("opposing_outcome_declarations")
        refs = set(entry["reason_anchor_ids"])
        for item in [definition, *related]: refs.update(_dependencies(item["record"]))
        if any(anchor["anchor_id"] in refs and anchor["availability"] == "external_reference" for anchor in anchor_rows):
            gaps.append("anchor_external_reference")
        tasks.append({"task": definition, "inclusion": entry["inclusion"], "reason_anchor_ids": entry["reason_anchor_ids"],
            "attempts": groups["attempt"], "exclusive_associations": exclusive, "outcomes": groups["outcome"],
            "interventions": groups["intervention"], "coverage": groups["coverage"], "gaps": gaps})
    runs = {}
    for item in associations:
        payload = item["record"]["payload"]
        key = (payload["run_id"], payload["run_snapshot_sha256"])
        runs.setdefault(key, {"run_id": payload["run_id"], "run_snapshot_sha256": payload["run_snapshot_sha256"], "run_snapshot": payload["run_snapshot"]})
    output = {"schema_version": EXPORT_SCHEMA, "snapshot": snapshot, "roster": roster, "tasks": tasks,
        "runs": list(runs.values()), "associations": associations,
        "shared_associations": [item for item in associations if item["record"]["payload"]["association"] == "shared"],
        "unknown_associations": [item for item in associations if item["record"]["payload"]["association"] == "unknown"], "anchors": anchor_rows}
    raw = canonical_json(output) + b"\n"
    require(len(raw) <= MAX_EXPORT_BYTES, "export_too_large")
    return raw
