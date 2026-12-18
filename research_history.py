"""Read-only checkpoint archive. Never invokes the research pipeline."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path


def mapping(value):
    return value if isinstance(value, dict) else {}


def read_history(directory):
    records, skipped = [], 0
    for path in Path(directory).glob('*.json'):
        try:
            if not re.fullmatch(r'[a-f0-9]{64}', path.stem):
                raise ValueError('Invalid checkpoint name')
            record = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(record, dict) or record.get('research_id') != path.stem or not isinstance(record.get('event'), str):
                raise ValueError('Invalid checkpoint')
            records.append(record)
        except (OSError, ValueError, TypeError):
            skipped += 1
    def timestamp(record):
        try:
            return datetime.fromisoformat(record.get('updated_at', '')).timestamp()
        except (ValueError, TypeError, OverflowError, OSError):
            return 0
    return sorted(records, key=timestamp, reverse=True), skipped


def released(record, qc_version):
    report = mapping(record.get('stage_7'))
    qc = mapping(record.get('stage_6'))
    review = mapping(qc.get('quality_control'))
    flags = mapping(review.get('critical_flags'))
    return (record.get('status') == 'Completed' and report.get('status') == 'Completed'
            and qc.get('status') == 'Completed' and qc.get('qc_version') == qc_version
            and report.get('release_status') == 'Conditional' and report.get('release_decision') == 'Pass'
            and qc.get('release_decision') == 'Pass' and qc.get('full_chain_reviewed') is True
            and qc.get('coverage_issues') == [] and review.get('required_revisions') == []
            and bool(flags) and all(v is False for v in flags.values())
            and not report.get('active_critical_flags'))


def summary(record, qc_version):
    report = mapping(record.get('stage_7'))
    qc = mapping(record.get('stage_6'))
    decision = report.get('release_decision', qc.get('release_decision', 'Not assessed'))
    if decision == 'Pass' and not released(record, qc_version):
        decision = 'Withhold'
    return {'Event': record['event'], 'Updated (UTC)': record.get('updated_at', ''),
            'Status': record.get('status', 'Unknown'), 'Release': decision,
            'AI review score': report.get('quality_score', qc.get('total_score')),
            'Verification': report.get('verification_status', qc.get('verification_status', 'Unknown')),
            'QC version': qc.get('qc_version', 'Unknown')}


def export_record(record, qc_version):
    # Never export raw checkpoints: rejected candidates and unreleased analysis remain local.
    data = summary(record, qc_version)
    data['research_id'] = record['research_id']
    data['created_at'] = record.get('created_at')
    data['notice'] = 'Historical AI-assisted review; not independent accuracy measurement.'
    if released(record, qc_version):
        data['report'] = record['stage_7']
    else:
        body = mapping(mapping(record.get('stage_7')).get('briefing'))
        data['review_notes'] = {k: body[k] for k in ('required_revisions', 'critical_flag_explanations', 'evaluation_limitations') if k in body}
    return json.dumps(data, indent=2, ensure_ascii=False)
