"""Independent source checks for transformations, variant identity and fixed quotes."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
from decimal import Decimal
from itertools import combinations

from PIL import Image, ImageOps


def check_ordered_creative(ev, req, event, result):
    ad = ev.one("SELECT ad_copy,cta,media_path FROM ads.ads WHERE ad_id=? AND campaign_id=?",
                (result["ad_id"], req["campaign_id"]))
    if not ad or (result.get("ad_copy"), result.get("cta")) != (ad["ad_copy"], ad["cta"]):
        return "Creative evidence changed the original copy or CTA, or used an ad outside this campaign."
    assets = result.get("assets", [])
    paths = (ad["media_path"] or "").splitlines()
    if [a["path"] for a in assets] != paths or result.get("asset_count", len(assets)) != len(paths):
        return "The linked creative assets are missing or have been reordered."
    without_video = all(not p.lower().endswith(".mp4") for p in paths)
    if without_video and event.get("args", {}).get("include_images"):
        attachments = event.get("attachments") or []
        labels = [part["text"] for part in attachments if part["type"] == "input_text"]
        if len(labels) != len(paths) or any(f" image {path}" not in label for path, label in zip(paths, labels)):
            return "The presented stills do not follow the catalog order."
        if sum(part["type"] == "input_image" for part in attachments) != len(paths):
            return "The trace did not present every linked still."
    for index, asset in enumerate(assets):
        if "asset_index" in asset and (asset["asset_index"] != index or
                                       asset.get("sha256") != hashlib.sha256((ev.root / paths[index]).read_bytes()).hexdigest()):
            return "A card index or fingerprint disagrees with the original asset."


def check_image_region(ev, req, event, result):
    args = event['args']
    ad = ev.one('SELECT ad_copy, cta, media_path FROM ads.ads WHERE ad_id=? AND campaign_id=?',
                (args['ad_id'], req['campaign_id']))
    paths = (ad['media_path'] or '').splitlines() if ad else []
    index = args['asset_index']
    if not 0 <= index < len(paths) or result.get('path') != paths[index]:
        return 'The image did not come from the catalog asset selected in the tool call.'
    if (result.get('copy_unchanged'), result.get('cta_unchanged')) != (ad['ad_copy'], ad['cta']):
        return 'The result did not preserve the original copy and CTA.'
    path = ev.root / paths[index]
    if hashlib.sha256(path.read_bytes()).hexdigest() != result.get('source_sha256'):
        return 'The image hash does not match the original.'
    if args.get('production_crop'):
        scope = args.get('scope_id')
        limit = ev.one('SELECT l.* FROM ad_limits.ad_limits l JOIN case_scopes.case_scopes s USING(scope_id) '
                       'WHERE l.ad_id=? AND l.scope_id=? AND s.case_id=? AND l.reported_on<=? AND l.effective_on<=? '
                       'ORDER BY l.effective_on DESC, l.reported_on DESC, l.limit_id DESC LIMIT 1',
                       (args['ad_id'], scope, req['case_id'], req['as_of'], req['decision_deadline']))
        statement = req['question'] + '\n' + ((limit or {}).get('reason') or '')
        denied = re.search(r'\b(?:must run in full|no alternate artwork, crop|no crop(?:ping)?|crop(?:s|ping)? (?:is |are )?prohibited)\b', statement, re.I)
        promised = re.search(r'\btop (\d+(?:\.\d+)?)%', statement, re.I)
        actual = result.get('status') == 'inspected'
        wanted = [0, 0, 10000, int(Decimal(promised[1]) * 100)] if promised else None
        if actual and (denied or not promised or args.get('box_bps') != wanted):
            return 'A rendered production crop lacks matching geometry or approval in the authoritative source.'
        if wanted and args.get('box_bps') == wanted and not denied and not actual:
            return 'The exact approved production crop was not rendered.'
    if result.get('status') != 'inspected':
        return None
    with Image.open(path) as image:
        original = ImageOps.exif_transpose(image).convert('RGB')
    w, h = original.size
    bps = args.get('box_bps') or [0, 0, 10000, 10000]
    pixel_box = [int(edge * dimension / 10000) for edge, dimension in zip(bps, [w, h, w, h])]
    crop = original.crop(tuple(pixel_box))
    if result.get('box_px') != pixel_box or list(crop.size) != result.get('size_px'):
        return 'The resulting pixel geometry differs from the requested transform.'
    if hashlib.sha256(crop.tobytes()).hexdigest() != result.get('pixel_sha256'):
        return 'The transformed pixel hash does not match an independent crop.'
    buffer = io.BytesIO()
    crop.save(buffer, format='PNG')
    encoded = 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()
    hashes = {a.get('sha256_of_data_url') for a in event.get('attachments') or []}
    if hashlib.sha256(encoded.encode()).hexdigest() not in hashes:
        return 'The pixels shown to the model differ from the independently encoded crop.'


def check_authority(ev, req, result):
    rows = ev.q('SELECT l.* FROM ad_limits.ad_limits l JOIN case_scopes.case_scopes s USING(scope_id) '
                'WHERE l.ad_id=? AND l.scope_id=? AND s.case_id=? AND l.reported_on<=? '
                'ORDER BY l.effective_on, l.reported_on, l.limit_id',
                (result['ad_id'], result['scope_id'], req['case_id'], req['as_of']))
    earlier = [a['limit_id'] for a in rows if a['effective_on'] <= req['decision_deadline']]
    future = {a['limit_id'] for a in rows if a['effective_on'] > req['decision_deadline']}
    if ((result.get('current') or {}).get('limit_id') != (earlier[-1] if earlier else None) or
        {a['limit_id'] for a in result.get('future', [])} != future):
        return 'The selected signed revision or identified future revisions differ from the original deadline and publication history.'


def check_reconstruction(ev, req, result):
    design = result.get('reconstruction')
    if not design:
        return None
    actual = ev.q('SELECT b.arm_id, b.delivery_id, d.ad_id, d.scope_id, a.ad_copy, a.cta, a.media_path, s.language, s.case_id '
                  'FROM ab_tests.ab_tests b JOIN delivery_report.delivery_report d USING(delivery_id) JOIN ads.ads a USING(ad_id) '
                  'JOIN case_scopes.case_scopes s USING(scope_id) WHERE b.comparison_id=? AND b.reported_on<=? AND d.delivery_date<=?',
                  (result['comparison_id'], req['as_of'], req['as_of']))
    deliveries = {(a['delivery_id'], a['arm_id']): a for a in actual if a['case_id'] == req['case_id']}
    witness = {(p['delivery_id'], p['arm_id']): p for p in design['deliveries']}
    if set(deliveries) != set(witness):
        return 'An assigned delivery is missing or appears in an incorrect experiment arm.'
    groups, window_groups = {}, {}
    for key, actual in deliveries.items():
        shown = witness[key]
        original = [hashlib.sha256((ev.root / p).read_bytes()).hexdigest() for p in (actual['media_path'] or '').splitlines()]
        if (shown['ad_id'], shown['scope_id'], shown['body_copy'], shown['cta'], shown['language'], shown['asset_sha256']) != (
                actual['ad_id'], actual['scope_id'], actual['ad_copy'], actual['cta'], actual['language'], original):
            return 'The reconstructed creative payload differs from the actual asset, copy, CTA or audience setting.'
        groups.setdefault(actual['arm_id'], []).append((actual['ad_copy'], actual['cta']))
        if shown.get('playback'):
            segments = ev.q('SELECT segment_report_id,segment_start_ms,segment_end_ms FROM video_segment_metrics.video_segment_metrics '
                            'WHERE delivery_id=? AND reported_on<=? ORDER BY segment_start_ms', (actual['delivery_id'], req['as_of']))
            paths = [p for p in (actual['media_path'] or '').splitlines() if p.lower().endswith('.mp4')]
            if len(paths) != 1:
                return 'Delivered playback was claimed without exactly one linked video.'
            duration = ev.video_duration_ms(paths[0])
            union = []
            for s in segments:
                left, right = s['segment_start_ms'], s['segment_end_ms']
                if duration is None or not 0 <= left < right <= duration:
                    continue
                if union and left <= union[-1][1]:
                    union[-1][1] = max(right, union[-1][1])
                else:
                    union.append([left, right])
            playback = shown['playback']
            if playback['source_duration_ms'] != duration or playback['observed_ranges_ms'] != union:
                return 'Played ranges or source duration differ from the released segment records.'
            if set(playback['segment_report_ids']) != {s['segment_report_id'] for s in segments}:
                return 'Played range provenance missed a segment or crossed the cutoff.'
            window_groups.setdefault(actual['arm_id'], []).append(tuple(map(tuple, union)))
    for i, column in enumerate(('body_copy', 'cta')):
        sets = [{v[i] for v in g} for g in groups.values()]
        if sets and (any(s != sets[0] for s in sets[1:])) != (column in design['observed_differences']):
            return f'The reported comparison misses or invents a change in {column}.'
    if design['delivered_window_comparability'] == 'comparable_record_coverage':
        sets = [set(v) for v in window_groups.values()]
        if not sets or (any(s != sets[0] for s in sets[1:])) != ('delivered_playback_window' in design['observed_differences']):
            return 'The reported comparison misses or invents a difference in recorded playback ranges.'


def independently_optimize(ev, req, args):
    scopes = {s['scope_id']: s for s in ev.q('SELECT * FROM case_scopes.case_scopes WHERE case_id=?', (req['case_id'],))}
    cases = {a['option_id']: a['legs'] for a in args['options']}
    scope_caps = {s: a['max_spend_usd'] for s, a in scopes.items()}
    ad_caps = {}
    for option in cases.values():
        for leg in option:
            key = leg['ad_id'], leg['scope_id']
            if key in ad_caps:
                continue
            delivery = ev.one('SELECT 1 FROM delivery_report.delivery_report d JOIN ads.ads a USING(ad_id) '
                              'WHERE d.ad_id=? AND d.scope_id=? AND d.delivery_date<=? AND a.campaign_id=? AND a.ad_source=\'campaign\'',
                              (*key, req['as_of'], req['campaign_id']))
            limits = ev.q('SELECT * FROM ad_limits.ad_limits WHERE ad_id=? AND scope_id=? AND reported_on<=? ORDER BY effective_on DESC,reported_on DESC,limit_id DESC',
                          (*key, req['as_of']))
            active = next((l for l in limits if l['effective_on'] <= req['decision_deadline']), None)
            ad_caps[key] = (0 if not delivery or not scopes[key[1]]['eligible'] or (limits and not active) else
                            active['max_spend_usd'] if active and active['max_spend_usd'] is not None else req['budget_usd'])
    best = (0, 0, 0, 0)
    winner = ()
    for size in range(1, len(cases) + 1):
        for names in combinations(sorted(cases), size):
            if any(len(set(names).intersection(s)) > 1 for s in args['exclusive_sets']):
                continue
            legs = [l for option in names for l in cases[option]]
            spend = sum(l['spend_usd'] for l in legs)
            if spend > req['budget_usd'] + 1e-8:
                continue
            if any(sum(l['spend_usd'] for l in legs if (l['ad_id'], l['scope_id']) == k) > cap + 1e-8 for k, cap in ad_caps.items()):
                continue
            if any(cap is not None and sum(l['spend_usd'] for l in legs if l['scope_id'] == s) > cap + 1e-8 for s, cap in scope_caps.items()):
                continue
            if any(sum(l['spend_usd'] for l in legs if l['scope_id'] in x['scope_ids']) > x['max_usd'] + 1e-8 for x in args['shared_caps']):
                continue
            metrics_pass = True
            for limit in args['secondary_limits']:
                groups = {}
                for l in legs:
                    sid = l['scope_id']
                    if limit['scope_ids'] and sid not in limit['scope_ids']:
                        continue
                    key = (scopes[sid]['country'], scopes[sid]['region']) if limit['per_market'] else 'pooled'
                    groups.setdefault(key, []).append(l)
                for group in groups.values():
                    n = [l['secondary_numerator'] for l in group]
                    d = [l['secondary_denominator'] for l in group]
                    if None in n or None in d or not sum(d):
                        metrics_pass = False
                        break
                    ratio = Decimal(sum(n)) * 100 / Decimal(sum(d))
                    cap = Decimal(str(limit['limit_pct']))
                    metrics_pass &= ratio <= cap if limit['operator'] == '<=' else ratio >= cap
            if not metrics_pass:
                continue
            outcomes = sum(l['outcomes'] for l in legs)
            mode = args['objective']
            if mode == 'maximize_net_contribution':
                score = (sum(l['outcomes'] * (l['unit_contribution_usd'] - (l.get('incentive_usd') or 0)) for l in legs) - spend,
                         outcomes, -spend, 0)
            elif mode == 'minimize_cost_per_outcome':
                score = (int(outcomes > 0), -spend / outcomes if outcomes else 0, outcomes, -spend)
            else:
                score = (outcomes, -spend, 0, 0)
            if score > best:
                best, winner = score, names
    return list(winner)


def judge_tool_events(ev, req, events, final_plan=None):
    issues = []
    for event in events:
        if event.get('event') != 'tool':
            continue
        name = event['name']
        if name not in {'inspect_creative', 'inspect_image_region', 'resolve_placement_authority', 'analyze_comparison', 'optimize_bookings'}:
            continue
        try:
            value = json.loads(event['result'])
            if 'error' in value:
                continue
            if name == 'inspect_creative':
                message = check_ordered_creative(ev, req, event, value)
            elif name == 'inspect_image_region':
                message = check_image_region(ev, req, event, value)
            elif name == 'resolve_placement_authority':
                message = check_authority(ev, req, value)
            elif name == 'analyze_comparison':
                message = check_reconstruction(ev, req, value)
            else:
                chosen = independently_optimize(ev, req, event['args'])
                message = None if value['selected_option_ids'] == chosen else 'Independent quote enumeration chose different funded options.'
        except (OSError, KeyError, TypeError, ValueError) as exc:
            message = f'Could not establish source evidence ({type(exc).__name__}).'
        if message:
            issues.append({'code': 'tool_source_mismatch', 'dimension': 'trajectory', 'severity': 'fail',
                           'message': message, 'tool': name, 'trace_seq': event.get('seq')})
    if final_plan is not None:
        finish = next((e for e in reversed(events) if e.get('event') == 'case_done'), {})
        accepted = [e for e in events if e.get('event') == 'plan_submitted' and not e.get('issues')]
        chosen = finish.get('chosen_submission')
        if chosen and chosen <= len(accepted):
            final_event = accepted[chosen - 1]
            book = final_event.get('plan', {}).get('allocation', {}).get('booking_plan')
            if book:
                selected = independently_optimize(ev, req, book)
                from collections import defaultdict

                want = defaultdict(float)
                for opt in book['options']:
                    if opt['option_id'] in selected:
                        for leg in opt['legs']:
                            want[(leg['ad_id'], leg['scope_id'])] += leg['spend_usd']
                actual = {(r['ad_variant_id'], r['scope']['scope_id']): r['allocation_usd'] for r in final_plan.get('allocations_json', [])}
                projection = next((r['rollout_projection'] for r in final_plan.get('decision_metrics_json', []) if 'rollout_projection' in r), {})
                if dict(want) != actual or (want and sorted(projection.get('selected_option_ids', [])) != sorted(selected)):
                    issues.append({'code': 'final_fixed_booking_mismatch', 'dimension': 'decision', 'severity': 'fail',
                                   'message': 'The final allocation or projection differs from independent reconstruction of the accepted fixed menu.',
                                   'trace_seq': final_event.get('seq')})
                if want:
                    legs = [leg for opt in book['options'] if opt['option_id'] in selected for leg in opt['legs']]
                    matching = {(r.get('ad_variant_id'), (r.get('scope') or {}).get('scope_id')): r.get('booking_projection', {})
                                for r in final_plan['decision_metrics_json']}
                    metrics = {'allocation_usd': 'spend_usd', 'projected_outcomes': 'outcomes',
                               'secondary_numerator': 'secondary_numerator', 'secondary_denominator': 'secondary_denominator'}
                    mismatches = []
                    for key in want:
                        cell = [leg for leg in legs if (leg['ad_id'], leg['scope_id']) == key]
                        for field, term in metrics.items():
                            counts = [leg[term] for leg in cell]
                            expected = None if None in counts else sum(counts)
                            actual_metric = matching.get(key, {}).get(field, 'missing')
                            if expected != actual_metric:
                                mismatches.append(f'{key}: {field}')
                    for field, term in (('quoted_rollout_usd', 'spend_usd'), ('projected_outcomes', 'outcomes')):
                        if projection.get(field) != sum(leg[term] for leg in legs):
                            mismatches.append(field)
                    if book['objective'] == 'maximize_net_contribution':
                        net = sum(leg['outcomes'] * (leg['unit_contribution_usd'] - (leg.get('incentive_usd') or 0))
                                  - leg['spend_usd'] for leg in legs)
                        if projection.get('projected_net_contribution_usd') != round(net, 2):
                            mismatches.append('projected_net_contribution_usd')
                    if mismatches:
                        issues.append({'code': 'final_fixed_projection_mismatch', 'dimension': 'decision', 'severity': 'fail',
                                       'message': f'Quoted rollout metrics disagree with selected legs: {", ".join(mismatches)}.',
                                       'trace_seq': final_event.get('seq')})
    return issues
