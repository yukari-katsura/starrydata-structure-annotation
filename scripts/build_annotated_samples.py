#!/usr/bin/env python
"""Join the annotation ledger back onto compositions and samples.

The ledger is keyed by host_system, which is a grouping key rather than
something you can query a sample by. This resolves it down:

    family_assignments.jsonl  (host system)
      -> df_compositions      (composition -> host_system)
      -> df_samples           (SID, sample_id -> composition)

and while doing so it applies each host's dopant roles to the actual minor
elements of each composition, which turns a role into a doping level.

Output:
    data/annotated/df_annotated_compositions.parquet
    data/annotated/df_annotated_samples.parquet
    data/annotated/by_family/<prototype_id>.parquet
    data/annotated/validation/holdout_comparison.csv

Usage:  python scripts/build_annotated_samples.py
"""

import json
import os
import re

import pandas as pd

from group_host_formulas import grouped_labels

_P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANN = os.path.join(_P, 'data', 'annotated') + os.sep
LEDGER = ANN + 'annotations/family_assignments.jsonl'
TAX = ANN + 'taxonomy/prototypes_seed_v3.json'
PROPOSED = ANN + 'taxonomy/prototypes_proposed.jsonl'
COMPS = ANN + 'input/df_compositions.parquet'
SAMPLES = os.path.join(_P, 'data', 'processed', 'df_samples.parquet')


def load_ledger():
    return {r['host_system']: r
            for r in (json.loads(l) for l in open(LEDGER) if l.strip())}


def resolve_dopants(rec, dopant_fracs, host_fracs):
    """Apply a host's dopant roles to one composition's minor elements.

    Returns (list of resolved dopants, list of elements the host has no role for).

    site_fraction is the doping level that actually means something: the
    dopant's share of the sublattice it substitutes into, not of the whole
    formula. Na in Pb0.98Na0.02Te is 1% of the formula but 2% of the cation
    site, and it is the latter that sets the carrier count.
    """
    roles = {d['element']: d for d in rec.get('dopant_roles', [])}
    out, unresolved = [], []
    for el, frac in dopant_fracs.items():
        r = roles.get(el)
        if r is None:
            unresolved.append(el)
            continue
        sub = r.get('substitutes_for')
        site_frac = None
        if sub and host_fracs.get(sub):
            site_frac = round(frac / (frac + host_fracs[sub]), 6)
        out.append({
            'element': el,
            'role': r['role'],
            'substitutes_for': sub,
            'atomic_fraction': round(frac, 6),
            'site_fraction': site_frac,
            'confidence': r.get('confidence'),
        })
    out.sort(key=lambda d: -d['atomic_fraction'])
    return out, unresolved


_PLAIN = re.compile(r'(?:[A-Z][a-z]?\d*\.?\d*)+')
_TOKEN = re.compile(r'([A-Z][a-z]?)(\d*\.?\d*)')


def mp_entry_lookup():
    """mp_id -> (Materials Project formula, space group number), from the tracked reference index.

    Read from df_structure_refs.parquet rather than the raw MP snapshot, which
    is not redistributed, so the build still runs without it.
    """
    rf = pd.read_parquet(ANN + 'input/df_structure_refs.parquet',
                         columns=['source', 'mp_id', 'formula_raw',
                                  'spacegroup_number'])
    rf = rf[(rf.source != 'tedesignlab') & rf.mp_id.notna()]
    return {r.mp_id: (r.formula_raw, r.spacegroup_number) for r in rf.itertuples()}


# Largest atomic-fraction difference at which a composition still counts as an
# MP entry's stoichiometry. Switching to a new entry needs the tighter limit:
# neighbouring homologues such as Sr3Ru2O7 and Sr4Ru3O10 are only 0.015 apart.
SWITCH_TOL = 0.014
EXACT_TOL = 0.001   # Ti5O9 and Ti6O11 are 0.004 apart
KEEP_TOL = 0.02
# Above this, unplaced elements are too much of the formula to guess a site for:
# (La,Sr,Pr,Y,Sm)FeO3 would otherwise pass for Fe2O3.
MAX_LOOSE = 0.08
# Too large for a transition-metal or metalloid site. BaFe12O19 has nearly the
# Fe:O ratio of Fe2O3, so the ratio alone cannot rule hematite out.
LARGE_CATIONS = set('Na K Rb Cs Ca Sr Ba Y La Ce Pr Nd Sm Eu Gd Tb Dy Ho Er Tm '
                    'Yb Lu Pb'.split())


def stoich_distance(site_fracs, formula):
    """Largest atomic-fraction difference between a composition and a formula."""
    ref = {}
    # expand groups such as Zn(FeO2)2
    flat = re.sub(r'\(([^()]*)\)(\d*)', lambda m: ''.join(
        f'{e}{float(n or 1) * float(m.group(2) or 1):g}'
        for e, n in _TOKEN.findall(m.group(1))), formula)
    for el, n in _TOKEN.findall(flat):
        ref[el] = ref.get(el, 0.0) + float(n or 1)
    a, b = sum(site_fracs.values()), sum(ref.values())
    return max(abs(site_fracs.get(e, 0) / a - ref.get(e, 0) / b)
               for e in set(site_fracs) | set(ref))


def choose_mp_entry(key, host_mp, site_fracs, unplaced, alt, mp):
    """Pick the mp_id for a row whose prototype is not its host's.

    site_fracs has dopants added to the element they replace; without that,
    SrTi0.8Nb0.2O3 looks Ti-poor. unplaced holds elements with no
    recorded site; their total is tried on each site in turn, and left out.
    Returns (mp_id, status).
    """
    loose = sum(unplaced.values())

    def dist(m):
        trials = [site_fracs] + [dict(site_fracs, **{e: x + loose})
                                 for e, x in site_fracs.items()
                                 if 0 < loose <= MAX_LOOSE]
        return min(stoich_distance(t, mp[m][0]) for t in trials)

    if key in alt['parent_framework']:
        return host_mp, 'parent_framework'
    if LARGE_CATIONS & set(unplaced) and not LARGE_CATIONS & set(site_fracs):
        return None, 'no_entry'
    d_host = dist(host_mp) if host_mp else 9
    tol = SWITCH_TOL
    if key in alt['exact']:
        # An element of unknown site leaves the ratio too uncertain here.
        tol = -1 if unplaced else EXACT_TOL
    best = min(((dist(m), m) for m in alt['entries'].get(key, [])), default=(9, None))
    if best[0] <= tol and best[0] < d_host:
        return best[1], 'match'
    if d_host <= KEEP_TOL:
        # The composition fits the host's entry, so the prototype is in doubt.
        return host_mp, 'prototype_suspect'
    return None, 'no_entry'


def strip_dopants(formula, dopants):
    """Drop minor elements, snapping amounts within 5% of an integer to it."""
    out = ''
    for el, amt in _TOKEN.findall(formula):
        if el in dopants:
            continue
        x = float(amt) if amt not in ('', '.') else 1.0
        if round(x) >= 1 and abs(x - round(x)) <= 0.05 * round(x):
            x = round(x)
        out += el + ('' if x == 1 else f'{x:g}')
    return out


def add_host_formulas(dfc, comp):
    """Give each (host_system, prototype_id) group a readable formula.

    host_system is an element list, which does not say what the material is.
    The formula is the most-measured dopant-free composition in the group, as
    the literature writes it. Groups where every composition is doped use the
    most-measured one with its dopants removed. It is a representative label:
    in a solid solution it is one member, not each sample's own composition.
    """
    dop = {r.composition: set(json.loads(r.dopant_fracs)) if r.dopant_fracs else set()
           for r in comp.itertuples()}
    label = {}
    order = dfc.sort_values(['n_samples', 'composition'], ascending=[False, True],
                            kind='stable')
    for key, g in order.groupby(['host_system', 'prototype_id']):
        els = set(key[0].split('-'))
        free = [r for r in g.itertuples() if not dop[r.composition]]
        r = free[0] if free else next(g.itertuples())
        plain = (_PLAIN.fullmatch(r.composition)
                 and {e for e, _ in _TOKEN.findall(r.composition)}
                 == els | dop[r.composition])
        f = r.composition if plain else r.reduced_formula
        label[key] = ((f, 'undoped_composition') if free else
                      (strip_dopants(f, dop[r.composition]), 'dopants_removed'))
    got = [label[k] for k in zip(dfc.host_system, dfc.prototype_id)]
    at = dfc.columns.get_loc('host_system') + 1
    dfc.insert(at, 'host_formula', [f for f, _ in got])
    dfc.insert(at + 1, 'host_formula_source', [src for _, src in got])
    return dfc


def tedl_lookup():
    """(reduced_formula, spacegroup) -> tedl_id, and a formula-only fallback.

    Matching on formula AND space group means the descriptors belong to the
    structure actually assigned. Where only the formula matches, the entry is
    still linked but marked so, because a descriptor computed for a different
    polymorph is a different physical quantity -- LaVO4 appears twice in
    TEDesignLab, at sg 14 and sg 141, with band gaps of 3.50 and 3.15 eV.
    """
    path = ANN + 'input/df_tedl_entries.parquet'
    if not os.path.exists(path):
        return {}, {}, None
    d = pd.read_parquet(path)

    # Starrydata compositions are doped -- Pb0.98Na0.02Te -- while TEDesignLab
    # entries are stoichiometric parents -- PbTe. Exact formula matching links
    # almost nothing, so the link runs through the host system: a doped PbTe
    # sample inherits the descriptors computed for the PbTe parent, which is
    # the physically meaningful association anyway.
    refs = ANN + 'input/df_structure_refs.parquet'
    exact, byhost = {}, {}
    if os.path.exists(refs):
        rf = pd.read_parquet(refs)
        rf = rf[(rf.source == 'tedesignlab') & rf.host_system.notna()]
        icsd_to_id = dict(zip(d.icsd_id, d.tedl_id))
        for r in rf.itertuples():
            tid = icsd_to_id.get(r.icsd_id)
            if not tid:
                continue
            if r.spacegroup_number == r.spacegroup_number:
                exact[(r.host_system, int(r.spacegroup_number))] = tid
            byhost.setdefault(r.host_system, []).append(tid)
    return exact, byhost, d


def main():
    led = load_ledger()
    tedl_exact, tedl_byhost, tedl_tbl = tedl_lookup()
    if tedl_tbl is not None:
        print(f'TEDesignLab feature entries: {len(tedl_tbl)}')
    # Per-composition prototypes from apply_composition_splits.py override the
    # host-level label wherever a mixed host has been split by stoichiometry.
    splits = {}
    sp = ANN + 'annotations/composition_assignments.parquet'
    if os.path.exists(sp):
        d = pd.read_parquet(sp)
        splits = {r.composition: (r.prototype_id, r.confidence, r.matched,
                                  getattr(r, 'assignment_id', None),
                                  getattr(r, 'determined_at', 'composition'))
                  for r in d.itertuples()}
        print(f'Composition-level splits available for {len(splits)} compositions')
    # Proposed prototypes are in use before review, so they need names too. A
    # seed entry wins where both exist.
    tax = {p['id']: p for p in (json.loads(l) for l in open(PROPOSED) if l.strip())}
    tax.update({p['id']: p for p in json.load(open(TAX))['prototypes']})
    print(f'Ledger: {len(led)} host systems annotated')

    comp_all = pd.read_parquet(COMPS)
    ro_by_host = {}
    _ro = ANN + 'annotations/reference_only_hosts.parquet'
    if os.path.exists(_ro):
        ro_by_host = {r.host_system: r._asdict()
                      for r in pd.read_parquet(_ro).itertuples()}
    comp = comp_all[comp_all.host_system.isin(led)].copy()
    print(f'Compositions under an annotated host: {len(comp)} / 27456')

    mp = mp_entry_lookup()
    alt = json.load(open(ANN + 'annotations/prototype_mp_entries.json'))
    rows = []
    for r in comp.itertuples():
        rec = led[r.host_system]
        try:
            dop = json.loads(r.dopant_fracs) if r.dopant_fracs else {}
            hf = json.loads(r.host_fracs) if r.host_fracs else {}
        except Exception:
            dop, hf = {}, {}
        resolved, unresolved = resolve_dopants(rec, dop, hf)
        phases = rec.get('phases') or []
        first = phases[0] if phases else {}
        proto = rec['prototype_id']
        split_conf, split_rule, cpa_id, det_at = None, None, None, None
        if r.composition in splits:
            proto, split_conf, split_rule, cpa_id, det_at = splits[r.composition]
        spans, mp_status = bool(rec.get('spans_transition')), None
        if first.get('mp_id'):
            mp_status = 'match'
        # A composite keeps its matrix phase's structure on purpose, so without
        # an mp_id only rows relabelled by a composition split are revisited.
        if (first.get('prototype_id') and first['prototype_id'] != proto
                and (first.get('mp_id') or r.composition in splits)):
            sites = dict(hf)
            for d in resolved:
                if d['substitutes_for'] in sites:
                    sites[d['substitutes_for']] += d['atomic_fraction']
            key = f'{r.host_system}|{proto}'
            new, mp_status = choose_mp_entry(
                key, first.get('mp_id'), sites,
                {e: dop[e] for e in unresolved}, alt, mp)
            if new is None or new != first.get('mp_id'):
                # The host's space group and transition go with its mp_id.
                first = {'prototype_id': proto,
                         'spacegroup_number': (int(mp[new][1]) if new else
                                               alt['spacegroups'].get(key)),
                         'mp_id': new, 't_min_K': None, 't_max_K': None,
                         'transition_K': None,
                         'confidence': split_conf or rec['confidence']}
                phases, spans = [first], False
        # link to a TEDesignLab feature vector where one exists
        tedl_id, tedl_match = None, None
        sg = first.get('spacegroup_number')
        if sg is not None:
            tedl_id = tedl_exact.get((r.host_system, int(sg)))
            if tedl_id:
                tedl_match = 'host+spacegroup'
        if not tedl_id and r.host_system in tedl_byhost:
            cands = tedl_byhost[r.host_system]
            tedl_id = cands[0]
            tedl_match = ('host only' if len(set(cands)) == 1
                          else f'host only ({len(set(cands))} entries; sg unmatched)')
        rows.append({
            'composition': r.composition,
            'tedl_id': tedl_id,
            'tedl_match': tedl_match,
            'reduced_formula': r.reduced_formula,
            'host_system': r.host_system,
            'prototype_id': proto,
            'prototype_name': tax.get(proto, {}).get('display_name', proto),
            'structural_class': tax.get(proto, {}).get('structural_class'),
            'structural_subclass': tax.get(proto, {}).get('structural_subclass'),
            # Properties of the prototype, on axes independent of its geometry.
            # A null aperiodic means not reviewed, not "periodic".
            'zintl': tax.get(proto, {}).get('zintl'),
            'aperiodic': tax.get(proto, {}).get('aperiodic'),
            # Lowest-temperature phase: what the sample is at room temperature.
            'spacegroup_number': first.get('spacegroup_number'),
            'mp_id': first.get('mp_id'),
            'mp_formula': mp[first['mp_id']][0] if first.get('mp_id') else None,
            'mp_id_status': mp_status,
            'confidence': split_conf or rec['confidence'],
            'split_rule': split_rule,
            # which record actually decided this sample's structure
            'assignment_id': cpa_id or rec.get('assignment_id'),
            'host_assignment_id': rec.get('assignment_id'),
            'determined_at': det_at or rec.get('determined_at'),
            # A mixed host carries one label for several real structures, so
            # the composition-level prototype is provisional until split.
            'needs_composition_split': bool(rec.get('is_mixed')) and r.composition not in splits,
            'alt_prototype_ids': ','.join(rec.get('alt_prototype_ids') or []),
            'spans_transition': spans,
            'n_phases': len(phases),
            'phases_json': json.dumps(phases) if phases else None,
            'n_dopants': len(resolved),
            'dopants_json': json.dumps(resolved) if resolved else None,
            'dopant_elements': ','.join(d['element'] for d in resolved),
            'max_site_fraction': max((d['site_fraction'] for d in resolved
                                      if d['site_fraction'] is not None), default=None),
            'unresolved_dopants': ','.join(unresolved),
            'is_solid_solution': rec.get('solid_solution_axis') is not None,
            'axis_x_minor': r.axis_x_minor,
            'n_samples': r.n_samples,
            'n_papers': r.n_papers,
            'holdout_hand_label': r.holdout_hand_label,
            'form': getattr(r, 'form', None),
            'chunk': rec.get('chunk'),
        })
    dfc = add_host_formulas(pd.DataFrame(rows), comp)
    # Same label with mixed sites bracketed: (Bi,Sb)2Te3 for Bi0.5Sb1.5Te3.
    grouped = grouped_labels(dfc, led)
    dfc.insert(dfc.columns.get_loc('host_formula') + 1, 'host_formula_grouped',
               [grouped[k][0] for k in zip(dfc.host_system, dfc.prototype_id)])
    dfc.to_parquet(ANN + 'df_annotated_compositions.parquet', index=False, engine='pyarrow')
    n_t = int(dfc.tedl_id.notna().sum())
    n_ex = int((dfc.tedl_match == 'host+spacegroup').sum())
    print(f'  {n_t} compositions link to a TEDesignLab entry '
          f'({n_ex} on host+spacegroup)')
    print(f'  -> df_annotated_compositions.parquet  ({len(dfc)} rows)')

    # --- reference-only hosts ------------------------------------------------
    # Hosts with a structure reference but no family assignment. They carry an
    # mp_id and possibly a tedl_id, and prototype_id stays null: a reference is
    # not a classification and must not be joined as though it were.
    ro_path = ANN + 'annotations/reference_only_hosts.parquet'
    if os.path.exists(ro_path):
        ro = pd.read_parquet(ro_path)
        # reference_only_hosts.parquet is a snapshot: a host listed there may
        # have been classified by a later chunk. A composition that now carries
        # an assignment must not also appear as reference-only, or it is counted
        # twice and every sample of it is duplicated in the sample-level join.
        assigned = set(dfc.composition)
        ro_rows = []
        skipped = 0
        for r in comp_all[comp_all.host_system.isin(ro.host_system)].itertuples():
            b = ro_by_host.get(r.host_system)
            if b is None:
                continue
            if r.composition in assigned:
                skipped += 1
                continue
            ro_rows.append({
                'composition': r.composition, 'reduced_formula': r.reduced_formula,
                'host_system': r.host_system, 'prototype_id': None,
                'prototype_name': None, 'structural_class': None,
                'structural_subclass': None, 'zintl': None, 'aperiodic': None,
                'spacegroup_number': b['spacegroup_number'], 'mp_id': b['mp_id'],
                'tedl_id': b['tedl_id'], 'tedl_match': b['tedl_match'],
                'confidence': None, 'record_type': 'reference_only',
                'determined_at': 'not_assigned', 'is_authoritative': False,
                'n_samples': r.n_samples, 'n_papers': r.n_papers,
                'holdout_hand_label': r.holdout_hand_label,
                'form': getattr(r, 'form', None),
            })
        if ro_rows:
            dfc = pd.concat([dfc.assign(record_type='assignment'),
                             pd.DataFrame(ro_rows)], ignore_index=True)
            print(f'  + {len(ro_rows)} reference-only compositions '
                  f'({len(ro)} hosts, no prototype assigned)')
        if skipped:
            print(f'    {skipped} compositions dropped from the reference-only '
                  f'pass: they have since been assigned')

    # --- sample level --------------------------------------------------------
    smp = pd.read_parquet(SAMPLES, columns=['SID', 'sample_id', 'sample_name',
                                            'composition', 'DOI', 'title', 'year',
                                            'journal_short'])
    dfs = smp.merge(dfc.drop(columns=['n_samples', 'n_papers']),
                    on='composition', how='inner')
    dfs.to_parquet(ANN + 'df_annotated_samples.parquet', index=False, engine='pyarrow')
    print(f'  -> df_annotated_samples.parquet  ({len(dfs)} rows, '
          f'{dfs.SID.nunique()} papers)')

    # --- per-family shards ---------------------------------------------------
    outdir = ANN + 'by_family' + os.sep
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir):
        if f.endswith('.parquet'):
            os.remove(outdir + f)
    for proto, g in dfs.groupby('prototype_id'):
        safe = re.sub(r'[^A-Za-z0-9_.-]', '_', proto)
        g.to_parquet(f'{outdir}{safe}.parquet', index=False, engine='pyarrow')
    print(f'  -> by_family/  ({dfs.prototype_id.nunique()} family shards)')

    # --- what the join bought ------------------------------------------------
    # the ML-ready subset: samples carrying a computed feature vector
    ml = dfs[dfs.tedl_id.notna()]
    if len(ml):
        mlx = dfs[dfs.tedl_match == 'host+spacegroup']
        ml.to_parquet(ANN + 'df_tedl_linked_samples.parquet', index=False, engine='pyarrow')
        print(f'\n  -> df_tedl_linked_samples.parquet  ({len(ml)} samples, '
              f'{ml.tedl_id.nunique()} distinct TEDesignLab entries)')
        print(f'     of which structure-matched (host+spacegroup): {len(mlx)}')

    print(f'\nSamples resolved to a structure : {len(dfs)} / 52027 '
          f'({len(dfs)/52027*100:.1f}%)')
    print(f'  with an mp_id                 : {int(dfs.mp_id.notna().sum())}')
    print(f'  needing composition-level split: {int(dfs.needs_composition_split.sum())}')
    print(f'  spanning a phase transition    : {int(dfs.spans_transition.sum())}')
    print(f'  with at least one dopant       : {int((dfs.n_dopants > 0).sum())}')
    unres = dfs[dfs.unresolved_dopants != '']
    print(f'  carrying an unresolved element : {len(unres)}')

    # --- holdout comparison --------------------------------------------------
    v = dfc[dfc.holdout_hand_label.notna()].copy()
    tab = (v.groupby(['prototype_id', 'holdout_hand_label'])['n_samples']
             .sum().reset_index().sort_values('n_samples', ascending=False))
    tab.to_csv(ANN + 'validation/holdout_comparison.csv', index=False)
    print(f'\nHoldout comparison: {len(v)} compositions carry a curator label '
          f'({int(v.n_samples.sum())} samples)')
    print(f'  -> validation/holdout_comparison.csv  ({len(tab)} prototype/label pairs)')
    print('  largest pairings:')
    for r in tab.head(8).itertuples():
        print(f'    {r.n_samples:6d}  {r.prototype_id:22s} <- "{r.holdout_hand_label}"')


if __name__ == '__main__':
    main()
