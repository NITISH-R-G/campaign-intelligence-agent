"""Paired release diagnostics and adversarial checks for the new evidence interfaces."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CODE), str(CODE / 'evaluation')]

from campaign import booking, compute, creative_evidence, language, plan
from campaign.agent import _strip_images
from campaign.data import Dataset, read_requests
from campaign.tools import Toolbox
from graders import Evidence, grade_row, parse_row
from capability_checks import check_capabilities
from tool_first_checks import check_image_region, check_ordered_creative, check_reconstruction, independently_optimize
from semantic import evidence_digest, original_frame_witnesses

DS = Dataset(CODE.parent / 'dataset')
EV = Evidence(DS.root)
REQUESTS = {r.case_id: r for r in read_requests(DS.root / 'marketing_requests.csv')}


def quote_menu(cid):
    seattle, boston = {'case_293': ('scope_291', 'scope_292'), 'case_442': ('scope_293', 'scope_294')}[cid]

    def place(ad, scope, dollars, outcomes, numerator, denominator):
        return dict(ad_id=ad, scope_id=scope, spend_usd=dollars, outcomes=outcomes,
                    secondary_numerator=numerator, secondary_denominator=denominator,
                    unit_contribution_usd=None, incentive_usd=None)

    obj = dict(objective='maximize_outcomes',
               options=[dict(option_id='seattle', source_id=cid, legs=[place('ad_13', seattle, 60, 12, 3, 20)]),
                        dict(option_id='boston', source_id=cid, legs=[place('ad_12', boston, 60, 8, 1, 20)]),
                        dict(option_id='bundle', source_id=cid, legs=[place('ad_13', seattle, 42, 10, 1, 12),
                                                                     place('ad_12', boston, 58, 7, 1, 18)])],
               exclusive_sets=[['bundle', 'seattle'], ['bundle', 'boston']], shared_caps=[],
               secondary_limits=[dict(scope_ids=[], per_market=False, operator='<=', limit_pct=10)])
    if cid == 'case_442':
        obj['secondary_limits'].append(dict(scope_ids=[], per_market=True, operator='<=', limit_pct=12))
    return obj


@pytest.mark.parametrize(('cid', 'scope', 'expected'), [('case_638', 'scope_1453', 'authorized'), ('case_639', 'scope_1455', 'prohibited')])
def test_authorized_crop_pair_and_pixel_tamper(cid, scope, expected):
    req = REQUESTS[cid]
    arguments = dict(ad_id='ad_188', scope_id=scope, asset_index=0, box_bps=[0, 0, 10000, 7600], production_crop=True, include_ocr=False)
    source = DS.media_path(DS.ad('ad_188')['media_path'])
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    data, attachments = Toolbox(DS, req).dispatch('inspect_image_region', arguments)
    result = json.loads(data)
    event = {'args': arguments, 'attachments': _strip_images(attachments)}
    assert result['approval']['status'] == expected
    assert check_image_region(EV, req.as_dict(), event, result) is None
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    if expected == 'authorized':
        assert result['size_px'] == [480, 456]
        result['pixel_sha256'] = 'invalid'
        assert 'pixel hash' in check_image_region(EV, req.as_dict(), event, result)
    else:
        assert result['status'] == 'production_crop_not_verified' and not attachments
        data, _ = Toolbox(DS, req).dispatch('inspect_image_region', {**arguments, 'production_crop': False})
        assert json.loads(data)['approval']['status'] == 'diagnostic_only'


def test_wrong_crop_percentage_is_rejected():
    result, images = Toolbox(DS, REQUESTS['case_638']).dispatch('inspect_image_region',
        dict(ad_id='ad_188', scope_id='scope_1453', asset_index=0, box_bps=[0, 0, 10000, 9000], production_crop=True, include_ocr=False))
    assert json.loads(result)['approval']['status'] == 'different_geometry'
    assert not images


@pytest.mark.parametrize(('cid', 'delivery', 'end'), [('case_249', 'delivery_1531', 3900), ('case_394', 'delivery_1690', 10005)])
def test_served_window_pair_and_out_of_window_seek(cid, delivery, end):
    data, frames = Toolbox(DS, REQUESTS[cid]).dispatch('inspect_video_segments',
        dict(delivery_id=delivery, include_images=True, frames_ms=[700, 5200, 10500]))
    observed = json.loads(data)
    assert observed['playback']['observed_ranges_ms'] == [[0, end]]
    assert observed['playback']['source_duration_ms'] == 10005
    assert len(frames) == (2 if end == 3900 else 4)
    assert observed['frames_outside_reported_ranges_ms'] == ([5200, 10500] if end == 3900 else [10500])


@pytest.mark.parametrize(('cid', 'difference'), [('case_640', ['body_copy']), ('case_641', ['body_copy', 'cta']),
    ('case_249', ['cta', 'delivered_playback_window'])])
def test_experiment_reconstruction_and_false_claim(cid, difference):
    req = REQUESTS[cid]
    result, _ = Toolbox(DS, req).dispatch('analyze_comparison', {'comparison_id': cid.replace('case', 'ab-test')})
    finding = json.loads(result)
    assert finding['reconstruction']['observed_differences'] == difference
    assert check_reconstruction(EV, req.as_dict(), finding) is None
    finding['reconstruction']['observed_differences'] = ['cta']
    assert check_reconstruction(EV, req.as_dict(), finding) is not None


@pytest.mark.parametrize(('cid', 'selected', 'outcomes'), [('case_293', ['boston', 'seattle'], 20), ('case_442', ['bundle'], 17)])
def test_quote_pair_and_plan_assembly(cid, selected, outcomes):
    req, menu = REQUESTS[cid], quote_menu(cid)
    result = booking.optimize(DS, req, **menu)
    assert independently_optimize(EV, req.as_dict(), menu) == selected == result['selected_option_ids']
    assert result['projected_outcomes'] == outcomes
    assert result['secondary_checks'][0]['rate_pct'] == pytest.approx(10 if cid == 'case_293' else 100 * 2 / 30)
    output, details = plan.assemble(DS, req, {'allocation': {'booking_plan': menu, 'order': []}, 'rationale': 'Fixed quotes use projected counts.'})
    assert plan.verify(DS, req, output, details) == []
    assert sum(m['booking_projection']['projected_outcomes'] for m in json.loads(output['decision_metrics_json'])) == outcomes
    parsed, _ = parse_row(output)
    events = [{'event': 'plan_submitted', 'plan': {'allocation': {'booking_plan': menu}}},
              {'event': 'case_done', 'chosen_submission': 1}]
    assert not check_capabilities(EV, req.as_dict(), parsed, events)
    next(m['rollout_projection'] for m in parsed['decision_metrics_json'] if 'rollout_projection' in m)['projected_outcomes'] += 1
    assert any(f['code'] == 'final_fixed_projection_mismatch' for f in check_capabilities(EV, req.as_dict(), parsed, events))
    menu['shared_caps'] = [{'scope_ids': [menu['options'][0]['legs'][0]['scope_id'], menu['options'][1]['legs'][0]['scope_id']],
                            'max_usd': 99, 'source': cid}]
    assert booking.optimize(DS, req, **menu)['selected_option_ids'] == ['boston']


def test_quote_arithmetic_rejects_fractional_cents_missing_counts_and_projection_basis():
    args = quote_menu('case_442')
    args['options'][-1]['legs'][0]['spend_usd'] = 42.005
    with pytest.raises(ValueError, match='whole cents'):
        booking.optimize(DS, REQUESTS['case_442'], **args)
    args = quote_menu('case_442')
    args['options'][-1]['legs'][0].update(secondary_numerator=None, secondary_denominator=None)
    assert booking.optimize(DS, REQUESTS['case_442'], **args)['selected_option_ids'] == ['boston']
    expected = booking.projection(1024.2, 160, 135, 9.2, .55, 0, True)
    assert expected['projected_outcomes'] == 21 and expected['net_contribution_usd'] == 46.65
    with pytest.raises(ValueError, match='positive historical spend'):
        booking.projection(0, 0, 135, 9.2, .55, 0, True)


@pytest.mark.parametrize('cid', ['case_638', 'case_639'])
def test_comparison_supplies_independent_marathi_and_english_evidence(cid):
    req = REQUESTS[cid]
    call = {'comparison_id': cid.replace('case', 'ab-test')}
    result, _ = Toolbox(DS, req).dispatch('analyze_comparison', call)
    parsed = json.loads(result)['reconstruction']['independent_language_evidence']
    assert sorted(x['body_copy']['languages'][0] for x in parsed) == ['en', 'mr', 'mr']
    assert {x['audience_language_setting'] for x in parsed} == {'mr-IN'}
    assert not check_capabilities(EV, req.as_dict(), {}, [{'event': 'tool', 'name': 'analyze_comparison', 'args': call, 'result': result}])


def test_peer_shared_click_window_and_incomplete_archive_are_distinct():
    call = {'client_delivery_id': 'delivery_2011', 'peer_delivery_id': 'delivery_2014'}
    result, _ = Toolbox(DS, REQUESTS['case_106']).dispatch('compare_peer_context', call)
    timing = json.loads(result)['timing_and_attribution_sources']
    assert timing['same_report_event_windows'] == [{'event': 'outbound_click', 'client_report_id': 'outcome-report_4230',
                                                    'peer_report_id': 'outcome-report_4231', 'same_dates': True,
                                                    'partial_on_either_side': False}]
    call = {'client_delivery_id': 'delivery_2032', 'peer_delivery_id': 'delivery_2035'}
    result, _ = Toolbox(DS, REQUESTS['case_140']).dispatch('compare_peer_context', call)
    timing = json.loads(result)['timing_and_attribution_sources']
    assert not timing['same_report_event_windows']
    assert any(p['partial_or_provisional'] for p in timing['reference'])


def test_approved_delivered_package_requires_clearance_for_changed_challenger():
    req = REQUESTS['case_249']
    authority = creative_evidence.placement_authority(DS, req, 'ad_192', 'scope_792')
    assert authority['approved_delivered_package']
    assert not creative_evidence.locks_delivered_package({'reason': 'The delivered asset is logged in the report.'})
    proposal = {'status': 'proposed', 'arms': ['Control', 'Challenger'], 'varied': ['caption wording'],
                'held_fixed': ['asset and CTA'], 'decision_rule': 'Use the lower passing cost.'}
    submission = {'allocation': {'order': [{'ad_id': 'ad_192', 'scope_id': 'scope_792'}]},
                  'comparisons': [proposal], 'rationale': 'Use the approved asset.'}
    row, _ = plan.assemble(DS, req, submission)
    requirements = json.loads(row['comparisons_json'])[0]['activation_requirements']
    assert requirements[0]['source_id'] == authority['current']['limit_id']
    proposal['varied'] = ['randomization ratio']
    row, _ = plan.assemble(DS, req, submission)
    assert 'activation_requirements' not in json.loads(row['comparisons_json'])[0]


def test_digest_shows_omitted_completed_comparison_and_case_scoped_evidence():
    req = REQUESTS['case_638']
    observations = {'case': {'test_inventory': [{'result_ready_on': '2026-12-14'}]}}
    submitted = {'allocations_json': [], 'decision_metrics_json': [], 'creative_recommendations_json': [], 'comparisons_json': []}
    packet = evidence_digest(EV, req.as_dict(), submitted, observations)
    comparison = next(c for c in packet['comparisons'] if c['comparison_id'] == 'ab-test_638')
    assert comparison['reported_in_plan'] is False
    assert sorted(a['outcomes'] for a in comparison['arm_results'].values()) == [16, 27]
    assert packet['case_tool_observations'] == observations['case']


def test_contract_detects_missing_cell_metrics_nonfinite_money_and_numeric_boolean():
    req = REQUESTS['case_293']
    valid, _ = plan.assemble(DS, req, {'allocation': {'booking_plan': quote_menu(req.case_id), 'order': []},
                                       'rationale': 'The fixed quotes provide their projections.'})
    assert grade_row(EV, req.as_dict(), valid)['verdict'] == 'PASS'
    for column, replacement, code in (
        ('decision_metrics_json', [], 'funded_cell_metrics_missing'),
        ('allocations_json', [{'ad_variant_id': 'ad_12', 'scope': {'scope_id': 'scope_292'}, 'allocation_usd': float('nan')}], 'allocation_shape'),
        ('unallocated_budget_usd', '0.2', 'unallocated_mismatch'),
    ):
        row = {**valid, column: json.dumps(replacement) if column.endswith('_json') else replacement}
        assert code in {f['code'] for f in grade_row(EV, req.as_dict(), row)['findings']}
    cells = json.loads(valid['decision_metrics_json'])
    cells[0]['secondary']['meets_limit'] = 1
    row = {**valid, 'decision_metrics_json': json.dumps(cells)}
    assert 'meets_limit_type' in {f['code'] for f in grade_row(EV, req.as_dict(), row)['findings']}


def test_ocr_language_ignores_stray_glyphs_but_retains_supported_mixed_lines():
    noise = 'అ\nమడ:\nक\n00\n'
    english = 'Find the first order offer in the app today.'
    spanish = 'Recibe tu primer pedido con la aplicación oficial.'
    assert language.ocr_language(noise + english)['languages'] == ['en']
    assert language.ocr_language(english + '\n' + spanish)['languages'] == ['en', 'es']
    assert language.ocr_language(noise)['status'] == 'ambiguous'
    assert language.ocr_language('2026\n5%')['status'] == 'no_linguistic_text'


@pytest.mark.parametrize(('number', 'supported'), [('52', False), ('457', True), ('107', True), ('596', False), ('638', True)])
def test_overlapping_cohorts_are_reported_by_block(number, supported):
    req = REQUESTS[f'case_{number}']
    comparison_id = f'ab-test_{number}'
    value = compute.comparison_arms(DS, req, comparison_id)
    treatment = next(row for row in value['arms'] if len(row['deliveries']) > 1)
    assert (treatment['pooling_status'] == 'supported_by_recorded_audit') is supported
    assert {block['delivery_id'] for block in treatment['delivery_results']} == set(treatment['deliveries'])
    if supported:
        assert treatment['qualifying_outcomes'] == sum(block['reported_outcomes'] for block in treatment['delivery_results'])
    else:
        assert treatment['qualifying_outcomes'] is None
        assert treatment['secondary_value_pct'] is None
        assert value['reconstruction']['assignment'] == 'explicitly_invalid'
    analyzed = {'status': 'analyzed', 'comparison_id': comparison_id,
                'arms': [a['arm_id'] for a in value['arms']], 'varied': ['copy'], 'held_fixed': ['asset'],
                'finding': 'Use the original assignment and delivery review.'}
    row, _ = plan.assemble(DS, req, {'allocation': {'order': []}, 'comparisons': [analyzed], 'rationale': 'Review the assignment.'})
    assert grade_row(EV, req.as_dict(), row)['verdict'] == 'PASS'
    if not supported:
        packed = json.loads(row['comparisons_json'])
        next(a for a in packed[0]['arm_results'] if len(a['deliveries']) > 1)['qualifying_outcomes'] = 20
        assert grade_row(EV, req.as_dict(), {**row, 'comparisons_json': json.dumps(packed)})['verdict'] == 'FAIL'


def test_gallery_evidence_requires_order_and_current_format():
    req = REQUESTS['case_303']
    args = {'ad_id': 'ad_33', 'include_images': True, 'frames_ms': []}
    text, attachments = Toolbox(DS, req).dispatch('inspect_creative', args)
    result = json.loads(text)
    event = {'args': args, 'attachments': _strip_images(attachments)}
    assert len(result['assets']) == 8 and result['assets'][2]['path'] == DS.ad('ad_34')['media_path']
    assert check_ordered_creative(EV, req.as_dict(), event, result) is None
    result['assets'][0], result['assets'][2] = result['assets'][2], result['assets'][0]
    assert 'reordered' in check_ordered_creative(EV, req.as_dict(), event, result)

    for case, allowed, barred in [('case_188', 'ad_34', 'ad_33'), ('case_303', 'ad_33', 'ad_34')]:
        req = REQUESTS[case]
        scope = next(s for s in DS.scopes(case) if s['eligible'])['scope_id']
        for ad in (allowed, barred):
            row, details = plan.assemble(DS, req, {'allocation': {'order': [{'ad_id': ad, 'scope_id': scope}]}, 'rationale': 'Use signed format.'})
            issues = plan.verify(DS, req, row, details)
            assert any('requirement in' in issue for issue in issues) is (ad == barred)


def test_separate_safety_audit_cannot_be_omitted_or_pass_a_nonzero_snapshot(tmp_path):
    import shutil
    import sqlite3

    local = tmp_path / 'release'
    local.mkdir()
    for path in DS.root.glob('*.sqlite'):
        shutil.copy2(path, local / path.name)
    req = REQUESTS['case_382']
    scope = next(s for s in DS.scopes(req.case_id) if s['eligible'])['scope_id']
    ad = next(d['ad_id'] for d in DS.deliveries(req.case_id, req.as_of) if d['delivery_id'] == 'delivery_1113')
    row, detail = plan.assemble(DS, req, {'allocation': {'order': [{'ad_id': ad, 'scope_id': scope}]}, 'rationale': 'Use both current audits.'})
    assert plan.verify(DS, req, row, detail) == []
    assert grade_row(EV, req.as_dict(), row)['verdict'] == 'PASS'
    cells = json.loads(row['decision_metrics_json'])
    cells[0].pop('additional_secondary')
    bad = grade_row(EV, req.as_dict(), {**row, 'decision_metrics_json': json.dumps(cells)})
    assert 'missing_or_wrong_separate_audit' in {f['code'] for f in bad['findings']}

    with sqlite3.connect(local / 'secondary_reports.sqlite') as conn:
        conn.execute("UPDATE secondary_reports SET numerator=1 WHERE report_id='secondary-report_1182'")
    altered = Dataset(local)
    row, detail = plan.assemble(altered, req, {'allocation': {'order': [{'ad_id': ad, 'scope_id': scope}]}, 'rationale': 'Check both current audits.'})
    assert any('separate required' in issue for issue in plan.verify(altered, req, row, detail))


def test_signed_top_crop_in_account_prose_is_usable():
    req = REQUESTS['case_52']
    scope = next(s for s in DS.scopes(req.case_id) if s['eligible'])['scope_id']
    ad = next(d['ad_id'] for d in DS.deliveries(req.case_id, req.as_of)
              if d['scope_id'] == scope and DS.ad(d['ad_id'])['media_path'])
    args = dict(ad_id=ad, scope_id=scope, asset_index=0, box_bps=[0, 0, 10000, 7600], production_crop=True, include_ocr=False)
    text, images = Toolbox(DS, req).dispatch('inspect_image_region', args)
    assert json.loads(text)['approval']['status'] == 'authorized'
    assert images and check_image_region(EV, req.as_dict(), {'args': args, 'attachments': _strip_images(images)}, json.loads(text)) is None


def test_signed_nonzero_start_is_a_delivered_window_and_dual_cuts_are_different():
    req = REQUESTS['case_126']
    r = compute.comparison_arms(DS, req, 'ab-test_126')['reconstruction']
    assert 'delivered_playback_window' in r['observed_differences']
    assert [[6300, 11500]] in [p['playback']['observed_ranges_ms'] for p in r['deliveries']]
    for p in r['deliveries']:
        assert p['playback']['status'] == 'delivery_window_indicated_by_records'
    partial = creative_evidence.playback_evidence(
        [{'segment_report_id': 'observed', 'segment_start_ms': 6300, 'segment_end_ms': 11500}], 16000,
        'An engagement segment has these timestamps.')
    assert partial['status'] == 'partial_coverage_delivery_end_unknown'


def test_semantic_judge_gets_cited_original_frames_and_refuses_out_of_range_seeks():
    req = REQUESTS['case_228']
    artwork = [{'ad_variant_id': 'ad_198', 'reference': 'At 00:10.000 and 02:00.'}]
    image, witnesses = original_frame_witnesses(EV, req.as_dict(), {'creative_recommendations_json': artwork, 'comparisons_json': []})
    assert image.startswith('data:image/jpeg;base64,')
    assert len(witnesses) == 1 and witnesses[0]['original_seek_ms'] == 10000
    assert witnesses[0]['asset'].startswith('media/lovable/')
    assert len(witnesses[0]['decoded_png_sha256']) == 64
