"""Read-only evidence for the payload viewers saw and for permitted production changes."""
from __future__ import annotations

import base64
import hashlib
import io
import re
from decimal import Decimal
from functools import lru_cache

from PIL import Image, ImageOps

from . import language, media


def locks_delivered_package(limit):
    """Identify signed text that approves the delivered asset, caption and CTA together."""
    note = (limit or {}).get("reason") or ""
    return bool(re.search(r"\bapproved package (?:uses|is|consists of|includes)\b[^.]*"
                          r"\bdelivered\b[^.]*\basset\b[^.]*\bcaption\b[^.]*\bCTA\b", note, re.I))


def signed_image_format(limit):
    note = (limit or {}).get("reason") or ""
    if re.search(r"\b(?:accepts|allows|requires) exactly one (?:image|still|tile)\b", note, re.I):
        return "single_image"
    if re.search(r"\b(?:signed for|approved for|requires)\b[^.]{0,65}\b(?:full|complete)\b[^.]{0,65}\b(?:gallery|carousel)\b", note, re.I):
        return "full_gallery"
    return None


def placement_authority(ds, req, ad_id, scope_id):
    scope = ds.scope(scope_id)
    ad = ds.ad(ad_id)
    if not scope or scope['case_id'] != req.case_id or not ad or ad['campaign_id'] != req.campaign_id:
        raise ValueError('placement authority requires a campaign ad and a scope of this case')
    records = [row for row in ds.limits([scope_id], req.as_of) if row['ad_id'] == ad_id]
    current = [row for row in records if row['effective_on'] <= req.decision_deadline]
    current.sort(key=lambda row: (row['effective_on'], row['reported_on'], row['limit_id']))
    active = current[-1] if current else None
    return {'ad_id': ad_id, 'scope_id': scope_id, 'as_of': req.as_of, 'decision_deadline': req.decision_deadline,
            'scope_eligible': scope['eligible'], 'current': active, 'approved_delivered_package': locks_delivered_package(active),
            'signed_image_format': signed_image_format(active),
            'earlier': current[:-1], 'future': [r for r in records if r['effective_on'] > req.decision_deadline],
            'request': {'source_id': req.case_id, 'question': req.question}}


def crop_clearance(req, authority, box):
    current = authority.get('current') if authority else None
    sources = [(req.case_id, req.question)]
    if current and current.get('reason'):
        sources.append((current['limit_id'], current['reason']))
    for source, text in sources:
        match = re.search(r'\b(?:no (?:alternate artwork, )?crop|no [^.]{0,60}\bcrop\b[^.]{0,40}\b(?:approved|allowed)|(?:must|needs to) (?:run|appear) in full|(?:prohibit|forbid)\w* [^.]{0,24}\bcrop)', text, re.I)
        if match:
            return {'status': 'prohibited', 'source_id': source, 'matched_text': match.group()}
    for source, text in sources:
        match = re.search(r'\b(?:display|show|use|retain|crop to|keep|cleared render[^.]{0,100}\bis)\s+'
                          r'(?:only\s+)?(?:the\s+)?top\s+(\d+(?:\.\d+)?)\s*%', text, re.I)
        if match:
            authorized = [0, 0, 10000, int(Decimal(match[1]) * 100)]
            return {'status': 'authorized' if box == authorized else 'different_geometry',
                    'source_id': source, 'matched_text': match.group(), 'authorized_box_bps': authorized}
    return {'status': 'authorization_unverified', 'source_id': None,
            'reason': 'No explicit current top-percentage geometry was established from the release. Treat this as a diagnostic preview.'}


@lru_cache(maxsize=96)
def raster_region(path, digest, box):
    """Decode the original pixels, apply EXIF orientation, crop losslessly in normalized basis points."""
    left, top, right, bottom = box
    if not (0 <= left < right <= 10000 and 0 <= top < bottom <= 10000):
        raise ValueError('box_bps requires ordered edges within 0–10000')
    with Image.open(path) as opened:
        original = ImageOps.exif_transpose(opened).convert('RGB')
    w, h = original.size
    edges = [left * w // 10000, top * h // 10000, right * w // 10000, bottom * h // 10000]
    if edges[0] == edges[2] or edges[1] == edges[3]:
        raise ValueError('region is smaller than a source pixel')
    cropped = original.crop(tuple(edges))
    output = io.BytesIO()
    cropped.save(output, format='PNG')
    return {'source_size_px': [w, h], 'box_px': edges, 'size_px': list(cropped.size),
            'pixel_sha256': hashlib.sha256(cropped.tobytes()).hexdigest()}, output.getvalue()


def inspect_region(ds, req, ad_id, scope_id, asset_index, box_bps, production_crop, include_ocr):
    ad = ds.ad(ad_id)
    if not ad or ad['campaign_id'] != req.campaign_id:
        raise ValueError(f'{ad_id} is outside the campaign')
    paths = (ad['media_path'] or '').splitlines()
    if not 0 <= asset_index < len(paths) or paths[asset_index].lower().endswith('.mp4'):
        raise ValueError('asset_index must identify a still in the ad catalog')
    rel = paths[asset_index]
    original = ds.media_path(rel)
    digest = media.sha256(original)
    box = box_bps or [0, 0, 10000, 10000]
    authority = placement_authority(ds, req, ad_id, scope_id) if scope_id else None
    approval = crop_clearance(req, authority, box) if production_crop else {'status': 'diagnostic_only'}
    result = {'ad_id': ad_id, 'scope_id': scope_id, 'path': rel, 'source_sha256': digest, 'box_bps': box,
              'production_crop': production_crop, 'approval': approval, 'copy_unchanged': ad['ad_copy'], 'cta_unchanged': ad['cta']}
    if production_crop and approval['status'] != 'authorized':
        return {**result, 'status': 'production_crop_not_verified'}, []
    geometry, png = raster_region(str(original), digest, tuple(box))
    result.update(geometry, status='inspected', png_sha256=hashlib.sha256(png).hexdigest())
    if include_ocr:
        result['ocr'] = language.ocr(png)
    label = f'{ad_id} original {rel} lossless pixel box {geometry["box_px"]}'
    return result, [{'type': 'input_text', 'text': label},
                    {'type': 'input_image', 'image_url': 'data:image/png;base64,' + base64.b64encode(png).decode()}]


def playback_evidence(segments, duration, context=''):
    """Report the observed union, keeping the completeness of the delivery record explicit."""
    ranges = []
    for segment in sorted(segments, key=lambda r: r['segment_start_ms']):
        lo, hi = segment['segment_start_ms'], segment['segment_end_ms']
        if not 0 <= lo < hi <= duration:
            continue
        if ranges and lo <= ranges[-1][1]:
            ranges[-1][1] = max(ranges[-1][1], hi)
        else:
            ranges.append([lo, hi])
    identifies_playback = re.search(r'\b(?:footage that actually played|delivered playback windows?|served playback windows?|'
                                    r'delivery playback windows?|played portion|what played in the placement)\b', context, re.I)
    if not ranges:
        status = 'no_reported_segments'
    elif len(ranges) > 1:
        status = 'gapped_observations'
    elif ranges == [[0, duration]]:
        status = 'records_cover_full_source'
    elif len(ranges) == 1 and identifies_playback:
        status = 'delivery_window_indicated_by_records'
    else:
        status = 'partial_coverage_delivery_end_unknown'
    return {'observed_ranges_ms': ranges, 'status': status, 'source_duration_ms': duration,
            'segment_report_ids': [r['segment_report_id'] for r in segments]}


def delivery_payload(ds, req, delivery, records=()):
    ad = ds.ad(delivery['ad_id'])
    scope = ds.scope(delivery['scope_id'])
    paths = (ad['media_path'] or '').splitlines()
    dimensions = ('country', 'region', 'audience', 'language', 'age_band', 'platform', 'channel', 'device', 'os')
    authority = placement_authority(ds, req, ad['ad_id'], scope['scope_id'])
    documents = [req.question, (authority['current'] or {}).get('reason') or '',
                 *(r.get('changed_element') or '' for r in records)]
    video = [p for p in paths if p.lower().endswith('.mp4')]
    playback = None
    if len(video) == 1:
        duration = media.container_duration_ms(str(ds.media_path(video[0])))
        playback = playback_evidence(ds.segments([delivery['delivery_id']], req.as_of), duration, ' '.join(documents))
    return {'delivery_id': delivery['delivery_id'], 'ad_id': ad['ad_id'], 'scope_id': scope['scope_id'],
            'delivery_date': delivery['delivery_date'], 'body_copy': ad['ad_copy'], 'cta': ad['cta'],
            'asset_sha256': [media.sha256(ds.media_path(p)) for p in paths], 'asset_paths': paths, 'playback': playback,
            **{k: scope[k] for k in dimensions}}


def compare_payloads(ds, req, rows, case_deliveries):
    payloads = [dict(delivery_payload(ds, req, case_deliveries[r['delivery_id']], [r]), arm_id=r['arm_id']) for r in rows]
    dimensions = ('body_copy', 'cta', 'asset_sha256', 'country', 'region', 'audience', 'language', 'age_band', 'platform', 'channel', 'device', 'os', 'delivery_date')
    arms = sorted({r['arm_id'] for r in rows})

    def values(key, payload):
        return tuple(payload[key]) if isinstance(payload[key], list) else payload[key]

    differs = []
    for key in dimensions:
        fingerprints = [{values(key, p) for p in payloads if p['arm_id'] == arm} for arm in arms]
        if any(a != fingerprints[0] for a in fingerprints[1:]):
            differs.append(key)
    windows = [p['playback'] for p in payloads]
    if all(w and w['status'] in {'records_cover_full_source', 'delivery_window_indicated_by_records'} for w in windows):
        signatures = [{tuple(tuple(r) for r in p['playback']['observed_ranges_ms']) for p in payloads if p['arm_id'] == arm} for arm in arms]
        if any(window != signatures[0] for window in signatures[1:]):
            differs.append('delivered_playback_window')
        video_status = 'comparable_record_coverage'
    else:
        video_status = 'insufficient_delivered_window_evidence' if any(windows) else 'no_video'
    assignments = [r['assignment_method'] or '' for r in rows]
    explicit_invalid = any(re.search(r'\b(?:not randomi[sz]ed|nonrandom|non-random|self-select|before eligibility|overlap(?:ping)? subjects)\b', s, re.I) for s in assignments)
    randomized = all(re.search(r'\b(?:at random|random[il][a-z]+|random assignment|random split)\b', s, re.I) for s in assignments)
    membership = {}
    for row in rows:
        membership.setdefault(row['delivery_id'], set()).add(row['arm_id'])
    duplicate_assignment = any(len(arms) > 1 for arms in membership.values())
    pooling = "incompatible_cohorts" if duplicate_assignment else cohort_pooling(rows)
    copy_identification = []
    if 'body_copy' in differs or re.search(r'\b(?:languages?|translation)\b', ' '.join(r.get('changed_element') or '' for r in rows), re.I):
        for p in payloads:
            assessments = {}
            for field in ('body_copy', 'cta'):
                detected = language.text_language(p[field] or '')
                assessments[field] = {'languages': detected['languages'], 'status': detected['status'], 'method': detected['method'],
                                      'compatibility': language.audience_compatibility(p['language'], detected['languages'], detected['status'])}
            copy_identification.append({'delivery_id': p['delivery_id'], 'scope_id': p['scope_id'],
                                        'audience_language_setting': p['language'], 'audience_source': 'case_scopes.language', **assessments})

    recorded_terms = {}
    for term in ('offer', 'destination'):
        mentions = [r['held_fixed'] for r in rows if re.search(rf'\b{term}\b', r['held_fixed'] or '', re.I)]
        changed = [r['changed_element'] for r in rows if re.search(rf'\b{term}\b.{{0,25}}\b(?:changed|differed)\b|\b(?:different|new)\s+{term}\b',
                                                                 r['changed_element'] or '', re.I)]
        recorded_terms[term] = {'status': 'conflicting_statements' if changed and mentions else 'changed_in_design' if changed else
                               'held_fixed_in_design' if mentions else 'unverified', 'original_statements': list(dict.fromkeys(changed + mentions))}
    return {'observed_differences': differs, 'delivered_window_comparability': video_status, 'deliveries': payloads,
            'assignment': 'explicitly_invalid' if explicit_invalid or pooling == "incompatible_cohorts" else 'documented_randomized' if randomized else 'unverified',
            'multi_delivery_pooling': pooling,
            'independent_language_evidence': copy_identification, 'recorded_fixed_or_changed_terms': recorded_terms,
            'design_records': rows, 'offer_and_destination': 'Check the original held-fixed and assignment fields. The catalog has no independent offer or destination column.',
            'attribution_note': 'A recorded assignment and matching payload fields support comparison. Subject-level assignment and settlement cannot be verified beyond the supplied audit.'}


def cohort_pooling(rows):
    """Apply the recorded assignment audit before using combined unique-subject counts."""
    methods = " ".join(row.get("assignment_method") or "" for row in rows)
    controls = " ".join(row.get("held_fixed") or "" for row in rows)
    if re.search(r"\brepeat (?:shoppers|participants|subjects)\b|\balready exposed households\b|"
                 r"\bcannot clear [^.]*overlap\b|\bunlinked roster\b|\bnever used [^.]*assignment roster\b|"
                 r"\bpaced [^.]*after assignment\b|\b(?:not |non-)randomi[sz]ed\b|\bself-select\w*\b", methods, re.I):
        return "incompatible_cohorts"
    if re.search(r"\bdisjoint subjects\b|\bone eligible assignment per subject\b|\broster passed deduplication\b|"
                 r"\bassigned treatment has multiple deliveries\b", methods, re.I) or re.search(r"\bmutually exclusive assignment roster\b", controls, re.I):
        return "supported_by_recorded_audit"
    return "pooling_unverified"
