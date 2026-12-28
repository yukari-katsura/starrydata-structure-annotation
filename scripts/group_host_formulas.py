#!/usr/bin/env python
"""Write host formulas with mixed sites grouped: Bi0.5Sb1.5Te3 -> (Bi,Sb)2Te3.

build_annotated_samples.py calls grouped_labels() to fill host_formula_grouped.
Run directly, this writes a review sheet with the status and certainty of every
name to taxonomy/host_formula_grouped_draft.csv. A name entered there under
your_formula replaces the generated one at the next build, and is kept when the
sheet is rewritten.

The site templates (T) are general crystal-chemistry rules, not refinements.
Elements share brackets when the ledger records them as a solid solution or
when the composition only fits the prototype with them on one site. Element
order inside brackets is fixed (ORDER), not by amount.

Usage:  python scripts/group_host_formulas.py
"""

import itertools
import json
import os
import re

import pandas as pd

_P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANN = os.path.join(_P, 'data', 'annotated') + os.sep
SHEET = ANN + 'taxonomy/host_formula_grouped_draft.csv'
KEY = ['host_system', 'prototype_id']

W=lambda s:set(s.split())
RE=W('La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Y Sc');AE=W('Ca Sr Ba');AK=W('Li Na K Rb Cs');AN=W('Th U Np Pu')
TM=W('Ti Zr Hf V Nb Ta Cr Mo W Mn Re Fe Ru Os Co Rh Ir Ni Pd Pt Cu Ag Au Zn Cd Hg');CH=W('Te Se S');PN=W('Bi Sb As P');TT=W('Si Ge Sn Pb');TR=W('Al Ga In');HAL=W('F Cl Br I')
LATE=W('Fe Co Ni Cu Ru Rh Pd Os Ir Pt Au Ag Zn')
ORDER={e:i for i,e in enumerate('La Ce Pr Nd Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Y Sc Th U Np Pu Li Na K Rb Cs Ca Sr Ba Mg Ti Zr Hf V Nb Ta Cr Mo W Mn Re Fe Ru Os Co Rh Ir Ni Pd Pt Cu Ag Au Zn Cd Hg Al Ga In Tl Bi Sb As P Si Ge Pb Sn Te Se S O F Cl Br I'.split())}
def s(n,a,b=(),loose=False): return (n,set(a),set(b),loose)
BP=(TM-W('Ag Au Hg Cd'))|TR|W('Mg Sn Sb Ge Si')
AP=RE|AE|(AK-W('Li'))|W('Pb Bi Tl')
OX=W('O F')
ABO3=[s(1,AP,'Li Ag Cd'.split(),True),s(1,BP,RE|W('Bi Pb Ca Li')),s(3,OX|W('Cl Br I S N H'),(),True)]
MXc=[s(1,W('Pb Sn Ge Ag Sb Bi Cd Mn Mg Eu Yb Na K Cu In Tl Zn Cr')|AE|RE),s(1,CH)]
def MX2(x,m=None): return [[s(1,m or (TM|RE|AN|AE)),s(2,x)]]
CL=TM|TR|TT|PN
T={
'perovskite':[ABO3],'hexagonal_perovskite_polytype':[ABO3],
'double_perovskite':[[s(2,AP,(),True),s(2,BP,RE|W('Bi Ca Li')),s(6,OX,(),True)]],
'brownmillerite':[[s(2,AP),s(2,BP),s(5,OX)]],
'layered_double_perovskite':[[s(1,RE),s(1,AE),s(2,BP),s(5.5,OX,(),True)]],
'ruddlesden_popper':[[s(n+1,AP),s(n,BP),s(3*n+1,OX,(),False)] for n in(1,2,3)],
'tetradymite':[[s(2,W('Bi Sb As In Ga Tl')|RE),s(3,CH)]],'stibnite':[[s(2,PN|RE),s(3,CH)]],
'half_heusler':[[s(1,W('Ti Zr Hf V Nb Ta Mg Mn Ca Th U')|RE),s(1,LATE),s(1,TT|PN,TR)]],
'full_heusler':[[s(2,LATE|W('Mn'),W('Cr V')),s(1,W('Ti Zr Hf V Nb Ta Cr Mn Mo W')|RE,W('Fe')),s(1,TR|TT|PN)]],
'antifluorite':[[s(2,W('Mg Mn Li Zn Ca')),s(1,TT|W('Sb Bi As P Al Ga In'))]],
'clathrate_i':[[s(8,AE|RE|AK),s(46,CL)],[s(46,CL),s(8,W('I Br Cl'))]],
'clathrate_viii':[[s(8,AE|RE|AK),s(46,CL)]],'clathrate_ii':[[s(24,AE|RE|AK),s(136,CL)]],
'cu2se_superionic':[[s(2,W('Cu Ag Li Na Ni Zn')),s(1,CH)]],'ag2se_naumannite':[[s(2,W('Cu Ag')),s(1,CH)]],
'diamond_cubic':[[s(1,W('C Si Ge Sn'),W('B Al Ga P As Sb'))]],'trigonal_te':[[s(1,CH)]],'a7_rhombohedral':[[s(1,W('Bi Sb As'))]],'beta_sn_a5':[[s(1,W('Sn Sb Bi'))]],
'caal2si2_zintl':[[s(3,W('Mg Zn Cd Mn')),s(2,PN)],[s(1,AE|RE|W('Na K Mg')),s(2,W('Mg Zn Cd Mn Al Cu Ag')),s(2,PN)]],
'thcr2si2_122':[[s(1,RE|AE|AK|AN|W('Tl')),s(2,TM),s(2,TT|PN|CH|TR|W('B'))]],
'skutterudite':[[s(1,W('Fe Co Ni Ru Rh Os Ir Pt Pd Mn Cr')),s(3,TT|PN|CH)]],
'filled_skutterudite':[[s(1,RE|AE|AK|W('In Tl Ga Th U'),(),True),s(4,W('Fe Co Ni Ru Rh Os Ir Pt Pd Mn Cr')),s(12,TT|PN|CH)],[s(1,W('Fe Co Ni Ru Rh Os Ir Pt Pd Mn Cr')),s(3,TT|PN|CH)]],
'zrcusias_1111':[[s(1,RE|W('Bi Th Ca Sr U')),s(1,TM),s(1,PN|CH),s(1,W('O F H N'),(),True)]],
'spinel':[[s(1,W('Mg Mn Fe Co Ni Cu Zn Cd Hg Li')),s(2,W('Cr Fe Co Mn Al Ga In Ti V Rh Ni Sn')),s(4,W('O S Se Te'))]],
'th3p4':[[s(3,RE|AE|AN|W('Pb')),s(4,CH|PN)],[s(4,RE|AE),s(3,PN)]],
'chalcopyrite':[[s(1,W('Cu Ag Zn Cd')),s(1,W('In Ga Al Fe Tl Ge Sn')),s(2,CH|PN)]],
'rocksalt_nitride_carbide':[[s(1,TM|RE|AN),s(1,W('C N O'),(),True)]],
'rocksalt_oxide':[[s(1,TM|W('Mg')|AE|RE),s(1,W('O'))]],
'naxcoo2_layered':[[s(1,AK|AE|W('Ag'),(),True),s(1,W('Co Rh Ru Ni Fe Mn Cu')),s(2,W('O'))]],
'alpha_nafeo2_layered':[[s(1,AK|W('Ag')),s(1,(TM-W('Ag'))|TR|W('Mg Sn')),s(2,CH|W('O'))]],
'delafossite':[[s(1,W('Cu Ag Pd Pt')),s(1,(TM-W('Cu Ag Pd Pt'))|TR|RE|W('Mg')),s(2,W('O'))]],
'pyrochlore':[[s(2,RE|AE|W('Bi Pb Tl Cd In')),s(2,TM|W('Sn Sb Ge'),()),s(7,OX,(),True)]],
'ir3ge7':[[s(3,TM),s(7,TT|PN|CH|TR)]],
'bis2_layered':[[s(1,RE|W('Sr')),s(1,OX),s(1,W('Bi Sb Pb')),s(2,CH)],[s(1,RE),s(1,W('O')),s(1,W('Bi')),s(2,CH)]],
'hms_chimney_ladder':[[s(1,TM),s(1.75,TT|TR,(),True)]],
'fluorite_oxide':[[s(1,RE|AN|W('Zr Hf Ti')),s(2,OX,(),True)]],'bixbyite':[[s(2,RE|TR|W('Sn Mn Fe Zn Ni')),s(3,W('O'))]],
'znsb_cdsb':[[s(1,W('Zn Cd')),s(1,PN)]],'fese_pbo':[[s(1,W('Fe Co Ni Mn Cu')),s(1,CH)]],
'b20_fesi':[[s(1,TM),s(1,TT|TR)]],'nias':[[s(1,TM),s(1,CH|PN)]],
'laves_phase':[[s(1,RE|AN|AE|W('Zr Hf Ti')),s(2,TM|TR|W('Mg'))]],
'aube5':[[s(1,RE|AN),s(5,TM|TR)]],'cacu5':[[s(1,RE|AN|AE),s(5,TM|TR)]],
'stannite_kesterite':[[s(2,W('Cu Ag')),s(1,W('Zn Cd Hg Fe Mn Co Ni Mg')),s(1,TT),s(4,CH)]],
'gd5si4_type':[[s(5,RE),s(4,TT|PN|TR)]],
}
for p in('rocksalt','gete_rhombohedral','layered_ges','cmcm_snse_ht'):T[p]=[MXc]
for p in('sphalerite','wurtzite'):T[p]=[[s(1,W('Zn Cd Hg Al Ga In Mn Be Mg Fe Co Cu')),s(1,CH|PN|W('N O'))]]
for p in('cu3au_l12','ni3sn_d019'):T[p]=[[s(1,RE|AN|AE),s(3,TM|TR|TT)]]
for p in('cdi2_1t','mos2_2h','mote2_1t_prime'):T[p]=MX2(CH,TM|W('Sn'))
for p in('pyrite','marcasite'):T[p]=MX2(CH|PN|TT,TM)
for p in('crsi2_c40','tisi2_c54','beta_fesi2','srsi2_chiral'):T[p]=MX2(TT|TR,TM|AE)
for p in('rutile','anatase'):T[p]=MX2(W('O F'),TM|TR|W('Sn Ge Sb'))
NOSITE=W('quasicrystal_approximant solid_solution_alloy high_entropy_alloy metallic_glass amorphous amorphous_igzo liquid_metal composite_multiphase unresolved unresolved_crystalline')
KEEPINT=W('rocksalt gete_rhombohedral layered_ges double_perovskite')   # an integer ratio here is a named compound (AgSbTe2) or an ordered cell
FAM=[RE,AE|W('Eu Yb'),AK,W('Ti Zr Hf'),W('V Nb Ta'),W('Cr Mo W'),W('Mn Fe Co Ni Cu Zn Mg'),W('Fe Ru Os'),W('Co Rh Ir'),W('Ni Pd Pt'),W('Cu Ag Au'),W('Zn Cd Hg'),TR,TT,PN,CH,HAL]
TOK=re.compile(r'([A-Z][a-z]?)(\d*\.?\d*)')
TOL=.06;MAXD=.40
def near(x,t=.05): return round(x)>=1 and abs(x-round(x))<=t*round(x)
def num(x):
    if near(x): x=round(x)
    return '' if x==1 else f'{x:.2f}'.rstrip('0').rstrip('.')
def parse(f):
    if 'X' in f: return None
    m=re.fullmatch(r'(?:[A-Z][a-z]?\d*\.?\d*)+',f)
    if not m: return None
    a={}
    for e,n in TOK.findall(f): a[e]=a.get(e,0)+(float(n) if n not in('','.') else 1.)
    return a if all(e in ORDER or e in('B','C','N','H') for e in a) and min(a.values())>0 else None
def site(es): return '('+','.join(es)+')' if len(es)>1 else es[0]
def template(a,tpl):
    """best assignment -> (cost, err, exact, scaled sums, element lists)"""
    els=list(a);best=[]
    opts=[[(i,0 if e in x[1] else 1) for i,x in enumerate(tpl) if e in x[1] or e in x[2]] for e in els]
    if not all(opts): return []
    tot=sum(a.values());ideal=sum(x[0] for x in tpl)
    for combo in itertools.product(*opts):
        g=[[] for _ in tpl]
        for e,(i,_) in zip(els,combo): g[i].append(e)
        if not all(g): continue
        am=[sum(a[e] for e in x) for x in g];cost=sum(c for _,c in combo)
        res=None
        for k in [tot/ideal]+[am[i]/tpl[i][0] for i in range(len(tpl)) if not tpl[i][3]]:
            d=[abs(am[i]/k-tpl[i][0])/tpl[i][0] for i in range(len(tpl))]
            bad=[i for i in range(len(tpl)) if d[i]>TOL]
            if not bad: r=(0,cost,max(d),k)
            elif all(tpl[i][3] and d[i]<=MAXD for i in bad): r=(1,cost,max(d),k)
            else: continue
            if res is None or r<res: res=r
        if res: best.append((res,g,[x/res[3] for x in am]))
    return sorted(best,key=lambda b:b[0])
ORDERED=W('bscco_cuprate ybco_cuprate hg_tl_1212_cuprate')   # Ca, Sr, Ba and RE sit on different sites
AXSKIP={'Bi-Ca-Cu-O-Sr','Ca-Cu-La-O'}   # the ledger notes say these pairs do not share a site
def group(host,proto,f,axis):
    if host in AXSKIP: axis=[]
    a=parse(f)
    if a is None: return f,'kept: formula not handled','',''
    dec=any(not near(x,1e-6) for x in a.values())
    ax=[e for e in axis if e in a]; hasax=len(ax)>1
    if proto in NOSITE: return f,('kept: no defined sites' if dec or hasax else 'unchanged'),'',''
    if not dec and not hasax: return f,'unchanged','',''
    for tpl in T.get(proto,[]):
        b=template(a,tpl)
        if not b: continue
        (lvl,cost,err,k),g,am=b[0]
        rivals=[x for x in b[1:] if x[0][:2]==(lvl,cost)]
        parts=[];merged=False
        # amounts per formula unit, scaled by the sites that have no vacancies
        tight=[i for i in range(len(tpl)) if not tpl[i][3]]
        k2=sum(sum(a[e] for e in g[i]) for i in tight)/sum(tpl[i][0] for i in tight)
        fit=lambda k:sum(abs(sum(a[e] for e in g[i])/k/tpl[i][0]-1)<=.05 for i in range(len(tpl)))
        if lvl:   # vacancies: use the scale that leaves most sites at their ideal amount
            k2=max([k2]+[sum(a[e] for e in g[i])/tpl[i][0] for i in range(len(tpl))],key=lambda k:(fit(k),k==k2))
        act=[sum(a[e] for e in x)/k2 for x in g]
        ints=[tpl[i][0] if not tpl[i][3] and not lvl else
              (tpl[i][0] if float(tpl[i][0]).is_integer() and abs(act[i]-tpl[i][0])<=.05*tpl[i][0] else act[i]) for i in range(len(tpl))]
        q=1
        samefam=lambda x:any(set(x)<=fm for fm in FAM)
        keep=[proto in KEEPINT and len(x)>1 and all(near(a[e],1e-6) and near(a[e]/min(a[y] for y in x),1e-6) for e in x)
              and not samefam(x) and not(hasax and set(ax)<=set(x)) for x in g]
        if any(keep):
            # use the formula's own unit so AgSb(Se,Te)2 stays readable
            u=min(a[e] for i,x in enumerate(g) if keep[i] for e in x); q=1
            scale=[sum(a[e] for e in x)/u for x in g]
            ints=scale
        for i,x in enumerate(g):
            x=sorted(x,key=lambda e:ORDER.get(e,99))
            if keep[i]:
                parts+= [e+num(a[e]/u) for e in x]
            else:
                parts.append(site(x)+num(ints[i]/q)); merged|=len(x)>1
        if not merged: break
        out=''.join(parts)
        if out[0]=='(' and out[-1]==')' and len(g)==1: pass
        conf='high' if hasax and lvl==0 else 'medium'
        note=''
        if rivals: conf='low';note='Another site assignment fits equally well.'
        if cost: conf='low';note=(note+' An element sits on a less usual site.').strip()
        if hasax and not any(set(ax)<=set(x) for x in g):
            conf='low';note=(note+f' Recorded mixing pair {"/".join(ax)} is not on one site here.').strip()
        if lvl or any(not near(v/q) for v in ints): 
            return out,'grouped, one site amount not an integer',conf if conf=='low' else 'medium',note
        return out,'grouped',conf,note
    # fallback: same-family elements whose sum is an integer
    fams=([set(ax)] if hasax else [])+[x for x in FAM if not(proto in ORDERED and x&(AE|RE))]; used=set();groups=[]
    for i,fam in enumerate(fams):
        m=[e for e in a if e in fam and e not in used and (not near(a[e],.06) or (i==0 and hasax))]
        if len(m)>1 and near(sum(a[e] for e in m)) and sum(a[e] for e in m)<=20: groups.append((m,i==0 and hasax)); used|=set(m)
    if not groups:
        return f,('kept: site unclear' if hasax or sum(not near(x,1e-6) for x in a.values())>1 else 'kept: single non-integer element'),'',''
    if not hasax: conf='low'
    else: conf='medium' if groups[0][1] else 'low'
    parts=[];done=set()
    for e in a:
        if e in done: continue
        m=next((m for m,_ in groups if e in m),[e]);done|=set(m)
        parts.append(site(sorted(m,key=lambda x:ORDER.get(x,99)))+num(sum(a[x] for x in m)) if len(m)>1 else e+('' if a[e]==1 else f'{a[e]:g}'))
    out=''.join(parts)
    return out,('grouped' if not re.search(r'\d\.\d',out) else 'grouped, one site amount not an integer'),conf,'Same-family elements whose amounts add to an integer; no site rule for this structure type.'


def corrections():
    """{(host_system, prototype_id): (your_formula, your_comment)} from the sheet."""
    if not os.path.exists(SHEET):
        return {}
    d = pd.read_csv(SHEET, encoding='utf-8-sig', keep_default_na=False, dtype=str)
    return {(r.host_system, r.prototype_id): (r.your_formula.strip(), r.your_comment)
            for r in d.itertuples() if r.your_formula.strip() or r.your_comment}


def grouped_labels(dfc, ledger):
    """{(host_system, prototype_id): (formula, status, certainty, note)}.

    dfc is the composition table with host_formula already filled.
    """
    free = dfc[(dfc.n_dopants == 0) & (dfc.unresolved_dopants.fillna('') == '')]
    free = free.sort_values('n_samples', ascending=False, kind='stable')
    alt = {k: list(v) for k, v in free.groupby(KEY).composition}
    out = {}
    for r in dfc.dropna(subset=KEY + ['host_formula']).drop_duplicates(KEY).itertuples():
        key = (r.host_system, r.prototype_id)
        ax = (ledger[r.host_system].get('solid_solution_axis') or {}).get('elements') or []
        o = group(*key, r.host_formula, ax)
        if o[1] == 'kept: site unclear':
            # The representative composition is an odd one; try the others.
            for c in alt.get(key, []):
                p = parse(c)
                if not p or set(p) != set(r.host_system.split('-')):
                    continue
                q = group(*key, c, ax)
                if q[1] == 'grouped' and q[2] != 'low' and 'no site rule' not in q[3]:
                    o = (q[0], q[1], 'medium',
                         (q[3] + f' Based on {c}, because the current host formula '
                                 'does not fit.').strip())
                    break
        out[key] = o
    for key, (f, _) in corrections().items():
        if f and key in out:
            out[key] = (f, 'corrected by hand', 'high', '')
    return out


def main():
    d = pd.read_parquet(ANN + 'df_annotated_compositions.parquet')
    d = d[d.record_type == 'assignment'] if 'record_type' in d else d
    led = {r['host_system']: r for r in
           (json.loads(l) for l in open(ANN + 'annotations/family_assignments.jsonl')
            if l.strip())}
    smp = pd.read_parquet(ANN + 'df_annotated_samples.parquet', columns=KEY)
    g = (d.drop_duplicates(KEY)[KEY + ['prototype_name', 'host_formula']]
          .merge(smp.groupby(KEY).size().rename('n_samples').reset_index(), on=KEY)
          .sort_values(['n_samples'] + KEY, ascending=[False, True, True]))
    lab, mine = grouped_labels(d, led), corrections()
    keys = list(zip(g.host_system, g.prototype_id))
    for i, c in enumerate(['host_formula_grouped', 'status', 'certainty', 'note']):
        g[c] = [lab[k][i] for k in keys]
    for i, c in enumerate(['your_formula', 'your_comment']):
        g[c] = [mine.get(k, ('', ''))[i] for k in keys]
    g.to_csv(SHEET, index=False, encoding='utf-8-sig')
    print(g.groupby('status').n_samples.agg(['size', 'sum']))
    print(f'  -> {SHEET}  ({len(g)} rows)')


if __name__ == '__main__':
    main()
