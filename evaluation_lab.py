"""Offline benchmark and human review workspace; never runs the pipeline."""
import json
from datetime import datetime, timezone
from research_history import read_history, summary, released, export_record
from quality_control import SCORING_WEIGHTS, CRITICAL_FAILURES, determine_release_status

BENCHMARKS = {
    'BoE surprise hike': ('Bank of England', ['Calculate the assumed surprise: +50 basis points.', 'GBP support is conditional on relative rate expectations and growth risks.', 'Short-dated gilt yields may rise; longer maturities can differ.', 'Inflation and employment effects generally occur with a lag.']),
    'Brent supply shock': ('Brent crude oil', ['Distinguish the assumed 15% increase from future price moves.', 'Higher input costs shift short-run aggregate supply left; demand effects are separate.', 'CAD oil exposure and USD safe-haven demand can compete.', 'Do not classify Australia as a net oil exporter.']),
    'US payrolls miss': ('nonfarm payrolls', ['Payrolls miss expectations by 105,000; unemployment rises 0.3 percentage points.', 'Weaker labour data may reduce expected US rates and support bond prices.', 'USD may weaken on rate repricing, but risk-off flows can offset this.', 'Equities face competing discount-rate and earnings channels.']),
}


def run_rule_tests():
    cases = [('85 threshold', 85, False, 'Pass'), ('84 below pass', 84, False, 'Revise'), ('70 revision threshold', 70, False, 'Revise'), ('69 below revision', 69, False, 'Withhold'), ('Critical error overrides perfect score', 100, True, 'Withhold')]
    rows = []
    for name, total, critical, expected in cases:
        scores, remaining = {}, total
        for key, maximum in SCORING_WEIGHTS.items():
            scores[key] = min(maximum, remaining)
            remaining -= scores[key]
        flags = dict.fromkeys(CRITICAL_FAILURES, False)
        flags['material_factual_error'] = critical
        actual = determine_release_status(scores, flags)['release_decision']
        rows.append({'Test': name, 'Expected': expected, 'Actual': actual, 'Result': 'Pass' if actual == expected else 'Fail'})
    for name, bad in [('Out-of-range score rejected', 31), ('Boolean score rejected', True)]:
        scores = dict(SCORING_WEIGHTS)
        scores['factual_accuracy'] = bad
        try:
            determine_release_status(scores, dict.fromkeys(CRITICAL_FAILURES, False))
            actual = 'Accepted'
        except RuntimeError:
            actual = 'Rejected'
        rows.append({'Test': name, 'Expected': 'Rejected', 'Actual': actual, 'Result': 'Pass' if actual == 'Rejected' else 'Fail'})
    return rows


def render_evaluation_lab(directory, qc_version):
    import streamlit as st
    st.title('Evaluation Lab')
    st.caption('Offline benchmarks | Human review | Deterministic release tests | No AI requests')
    st.info('Benchmarks describe conditional economic reasoning, not observed market outcomes. Human scores are subjective and do not change release decisions.')
    tests = run_rule_tests()
    st.subheader('Release rule regression tests')
    st.metric('Rules passed', f"{sum(r['Result'] == 'Pass' for r in tests)}/{len(tests)}")
    st.dataframe(tests, hide_index=True, width='stretch')
    st.caption('Synthetic tests exercise the actual score/flag decision function, not the full AI pipeline.')
    st.subheader('Economic benchmark review')
    name = st.selectbox('Benchmark', list(BENCHMARKS))
    keyword, criteria = BENCHMARKS[name]
    records, skipped = read_history(directory)
    matches = [r for r in records if keyword.casefold() in r['event'].casefold()]
    if skipped:
        st.caption(f'{skipped} invalid checkpoints skipped.')
    for criterion in criteria:
        st.write('• ' + criterion)
    if not matches:
        st.warning('No matching saved research. No report will be generated here.')
        return
    lookup = {r['research_id']: r for r in matches}
    selected = st.selectbox('Saved research', list(lookup), format_func=lambda k: lookup[k]['event'] + ' | ' + k[:8])
    record = lookup[selected]
    details = summary(record, qc_version)
    st.write(record['event'])
    st.caption('Confirm the event matches the benchmark assumptions before scoring.')
    cols = st.columns(2)
    cols[0].metric('AI review score', str(details['AI review score']))
    cols[1].metric('Archive decision', details['Release'])
    safe = json.loads(export_record(record, qc_version))
    if not released(record, qc_version):
        st.warning('Research withheld or unavailable. Review notes only; manual scoring of unreleased conclusions is disabled.')
        st.json(safe.get('review_notes', {}))
        st.download_button('Export safeguard evidence', json.dumps({'benchmark': name, 'archive': safe, 'rule_tests': tests}, indent=2), file_name='safeguard-evaluation.json', mime='application/json')
        return
    with st.expander('Released report for review'):
        st.json(safe['report'])
    key = selected + str(record.get('updated_at')) + name
    st.subheader('Manual assessment')
    with st.form('manual_review_' + key):
        confirmed = st.checkbox('I reviewed the report and confirmed the benchmark matches the event.')
        outcomes = [st.selectbox(c, ['Not assessed', 'Met', 'Partly met', 'Not met'], key=key+str(i)) for i,c in enumerate(criteria)]
        scores = {k: st.number_input(k.replace('_',' ').title(), min_value=0, max_value=v, value=0, step=1, key=key+k) for k,v in SCORING_WEIGHTS.items()}
        flags = {k: st.checkbox(k.replace('_',' ').capitalize(), key=key+k) for k in CRITICAL_FAILURES}
        notes = st.text_area('Evidence and reasoning for scores / flags', key=key+'notes')
        submitted = st.form_submit_button('Record manual assessment')
    storage = 'evaluation_' + key
    if submitted:
        if not confirmed or 'Not assessed' in outcomes or not notes.strip():
            st.error('Confirm review, assess every criterion and provide reasoning.')
        else:
            st.session_state[storage] = {'benchmark': name, 'research_id': selected, 'checkpoint_updated_at': record.get('updated_at'), 'reviewed_at': datetime.now(timezone.utc).isoformat(), 'ai_review_score': details['AI review score'], 'archive_decision': details['Release'], 'manual_scores': scores, 'manual_total': sum(scores.values()), 'manual_flags': flags, 'criteria': dict(zip(criteria,outcomes)), 'review_notes': notes, 'rule_tests': tests, 'notice': 'Subjective human assessment; not independent empirical forecast validation. Does not authorise release.'}
    result = st.session_state.get(storage)
    if result:
        st.metric('Manual score', f"{result['manual_total']}/100")
        st.caption('Saved in this session only. Download to retain your assessment.')
        st.download_button('Download evaluation (JSON)', json.dumps(result, indent=2, ensure_ascii=False), file_name='marketedge-evaluation-'+selected[:8]+'.json', mime='application/json')
