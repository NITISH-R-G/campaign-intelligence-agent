"""Evaluate fixed booking quotes without prorating their money or outcome counts."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR
from itertools import combinations


def _decimal(value):
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError('numeric booking inputs must be finite')
    return number


def _money(value):
    number = _decimal(value)
    if number < 0 or number != number.quantize(Decimal('.01')):
        raise ValueError('money must be nonnegative and in whole cents')
    return number


def projection(historical_spend, historical_outcomes, booking_spend, contribution_per_outcome,
               incentive_per_outcome, incremental_cost, round_down):
    base, budget = _money(historical_spend), _money(booking_spend)
    count = _decimal(historical_outcomes)
    if base <= 0 or count < 0:
        raise ValueError('projection requires positive historical spend and a nonnegative confirmed count')
    expected = count * budget / base
    if round_down:
        expected = expected.to_integral_value(rounding=ROUND_FLOOR)
    unit = _decimal(contribution_per_outcome) - _money(incentive_per_outcome) if contribution_per_outcome is not None else None
    expenses = budget + _money(incremental_cost)
    value = expected * unit - expenses if unit is not None else None
    return {'projected_outcomes': float(expected), 'proportional_unrounded': float(count * budget / base),
            'net_contribution_usd': float(value) if value is not None else None,
            'outcome_cost_usd': float(expenses / expected) if expected else None,
            'outcomes_per_historical_dollar': float(count / base),
            'break_even_outcomes': float(expenses / unit) if unit is not None and unit > 0 else None,
            'required_contribution_per_outcome_usd': float(expenses / expected + _money(incentive_per_outcome)) if expected else None,
            'sensitivity_one_outcome_usd': float(unit) if unit is not None else None,
            'rounding': 'floor' if round_down else 'none'}


def optimize(ds, req, options, exclusive_sets, shared_caps, secondary_limits, objective):
    """Exact enumeration of the short signed option menus. The caller supplies the quote fields and scope of each rule."""
    from .compute import limit_in_force

    if not 1 <= len(options) <= 16 or len({q['option_id'] for q in options}) != len(options):
        raise ValueError('provide 1–16 uniquely named booking options')
    by_id = {q['option_id']: q for q in options}
    scopes = {s['scope_id']: s for s in ds.scopes(req.case_id)}
    ads = {a['ad_id'] for a in ds.campaign_ads(req.campaign_id, 'campaign')}
    deliveries = {(d['ad_id'], d['scope_id']) for d in ds.deliveries(req.case_id, req.as_of)}
    limits = ds.limits(list(scopes), req.as_of)
    opts = {}
    for oid, opt in by_id.items():
        if not opt['legs']:
            raise ValueError(f'{oid} has no fixed placement legs')
        legs = []
        for leg in opt['legs']:
            key = (leg['ad_id'], leg['scope_id'])
            if key[0] not in ads or key[1] not in scopes:
                raise ValueError(f'{oid} contains a cell outside this campaign or case')
            amount = _money(leg['spend_usd'])
            projected = _decimal(leg['outcomes'])
            num, den = leg['secondary_numerator'], leg['secondary_denominator']
            if amount <= 0 or projected < 0 or (num is None) != (den is None) or (num is not None and not 0 <= num <= den):
                raise ValueError(f'{oid} has invalid quoted spend or projected counts')
            contribution = leg.get('unit_contribution_usd')
            if objective == 'maximize_net_contribution' and contribution is None:
                raise ValueError(f'{oid} needs signed per-outcome contribution for a net-value objective')
            net = (projected * (_decimal(contribution) - _money(leg.get('incentive_usd') or 0)) - amount
                   if contribution is not None else None)
            legs.append((key, amount, projected, num, den, net))
        opts[oid] = legs
    normalized_exclusions = [set(group) for group in exclusive_sets]
    if any(len(g) < 2 or not g <= by_id.keys() for g in normalized_exclusions):
        raise ValueError('each mutually exclusive set must name at least two supplied options')
    budget = _money(req.budget_usd)
    shared = [(set(c['scope_ids']), _money(c['max_usd'])) for c in shared_caps]
    if any(not s or not s <= scopes.keys() for s, _ in shared):
        raise ValueError('shared cap scope IDs must belong to this case')
    if not secondary_limits:
        raise ValueError('provide the request-approved scope of its secondary limit')
    checks = []
    for rule in secondary_limits:
        scope_ids = set(rule['scope_ids']) or set(scopes)
        if not scope_ids <= scopes.keys() or rule['operator'] not in {'<=', '>='} or not 0 <= _decimal(rule['limit_pct']) <= 100:
            raise ValueError('invalid secondary metric constraint')
        groups = [scope_ids] if not rule['per_market'] else [
            {sid for sid in scope_ids if (scopes[sid]['country'], scopes[sid]['region']) == key}
            for key in sorted({(scopes[sid]['country'], scopes[sid]['region']) for sid in scope_ids}, key=str)]
        checks.extend((rule, group) for group in groups)
    by_cell = {}
    for key in {leg[0] for legs in opts.values() for leg in legs}:
        revisions = [r for r in limits if (r['ad_id'], r['scope_id']) == key]
        active = limit_in_force(revisions, req.decision_deadline, 'in_force_at_deadline')
        by_cell[key] = (Decimal(0) if revisions and not active else
                        _money(active['max_spend_usd']) if active and active['max_spend_usd'] is not None else budget,
                        active['limit_id'] if active else None)

    def evaluate(names):
        if any(len(set(names) & group) > 1 for group in normalized_exclusions):
            return None, 'mutually_exclusive'
        legs = [leg for name in names for leg in opts[name]]
        spend, outcomes = sum(x[1] for x in legs), sum(x[2] for x in legs)
        if spend > budget:
            return None, 'budget'
        scope_spend, cell_totals = defaultdict(Decimal), {}
        for key, amount, count, n, d, net in legs:
            if not scopes[key[1]]['eligible'] or key not in deliveries:
                return None, 'unavailable_cell'
            scope_spend[key[1]] += amount
            tot = cell_totals.setdefault(key, [Decimal(0), Decimal(0), 0, 0, False])
            tot[0] += amount
            tot[1] += count
            tot[2] += n or 0
            tot[3] += d or 0
            tot[4] |= n is None
        if any(v[0] > by_cell[key][0] for key, v in cell_totals.items()):
            return None, 'current_ad_cap'
        if any(scopes[s]['max_spend_usd'] is not None and v > _money(scopes[s]['max_spend_usd']) for s, v in scope_spend.items()):
            return None, 'scope_cap'
        if any(sum(scope_spend[s] for s in ids) > cap for ids, cap in shared):
            return None, 'shared_cap'
        rates = []
        for rule, ids in checks:
            active = [x for k, x in cell_totals.items() if k[1] in ids]
            if not active:
                continue
            num, den = sum(x[2] for x in active), sum(x[3] for x in active)
            if not den or any(x[4] for x in active):
                return None, 'missing_secondary_counts'
            cap = _decimal(rule['limit_pct'])
            passed = 100 * num <= cap * den if rule['operator'] == '<=' else 100 * num >= cap * den
            rates.append({'scope_ids': sorted(ids), 'numerator': num, 'denominator': den, 'rate_pct': 100 * num / den,
                          'limit_pct': float(cap), 'operator': rule['operator'], 'per_market': rule['per_market']})
            if not passed:
                return None, 'market_secondary_limit' if rule['per_market'] else 'pooled_secondary_limit'
        net = sum(x[5] for x in legs) if all(x[5] is not None for x in legs) else None
        if objective == 'maximize_net_contribution':
            score = (net, outcomes, -spend)
        elif objective == 'minimize_cost_per_outcome':
            score = (int(bool(outcomes)), -(spend / outcomes) if outcomes else 0, outcomes, -spend)
        else:
            score = (outcomes, -spend)
        return (score, cell_totals, rates, spend, outcomes, net), None

    if objective not in {'maximize_outcomes', 'maximize_net_contribution', 'minimize_cost_per_outcome'}:
        raise ValueError('unknown booking objective')
    best, _ = evaluate(())
    winning = ()
    rejected = defaultdict(int)
    evaluated = 0
    for length in range(1, len(opts) + 1):
        for names in combinations(sorted(opts), length):
            evaluated += 1
            candidate, reason = evaluate(names)
            if reason:
                rejected[reason] += 1
            elif candidate[0] > best[0]:
                best, winning = candidate, names
    _, cells, rates, spend, outcomes, net = best
    chosen = [{'ad_id': key[0], 'scope_id': key[1], 'allocation_usd': float(t[0]), 'projected_outcomes': float(t[1]),
               'secondary_numerator': None if t[4] else t[2], 'secondary_denominator': None if t[4] else t[3],
               'limit_id': by_cell[key][1]} for key, t in sorted(cells.items())]
    return {'selected_option_ids': list(winning), 'allocations': chosen, 'all_cells': chosen, 'problems': [],
            'unallocated_budget_usd': float(budget - spend), 'quoted_rollout_usd': float(spend),
            'projected_outcomes': float(outcomes), 'projected_net_contribution_usd': None if net is None else float(net),
            'secondary_checks': rates, 'evaluated_combinations': evaluated, 'rejections_by_constraint': dict(rejected),
            'sources': list(dict.fromkeys(by_id[k]['source_id'] for k in winning)), 'input_options': options,
            'limit_policy': 'in_force_at_deadline'}
