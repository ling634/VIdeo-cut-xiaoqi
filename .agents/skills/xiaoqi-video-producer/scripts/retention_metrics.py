"""Compute exploratory retention comparisons from manually recorded real analytics. No network or publishing."""
import argparse, json, math, statistics
from pathlib import Path


def number(value, name, rate=False):
    if value is None:return None
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value < 0:
        raise ValueError('Expected a finite nonnegative number: '+name)
    if rate and value > 1:raise ValueError('Rates must be fractions from 0 to 1: '+name)
    return value


def metrics(row):
    plays=number(row.get('plays'),'plays')
    before=number(row.get('retentionBeforeEnd'),'retentionBeforeEnd',True)
    after=number(row.get('retentionAfter3s'),'retentionAfter3s',True)
    result=dict(entrySurvival=after/before if before and after is not None else None,
         completionRate=number(row.get('completionRate'),'completionRate',True),
         averageWatchSeconds=number(row.get('averageWatchSeconds'),'averageWatchSeconds'))
    for field in ['followersGained','saves','learningComments']:
        value=number(row.get(field),field)
        result[field+'Per1000']=value/plays*1000 if plays and value is not None else None
    return result


def compare(data,window):
    if window not in ('24h','7d'):raise ValueError('Use the same 24h or 7d window for every note')
    groups={};pending=[]
    notes=data['notes']
    if len(notes)!=6:raise ValueError('The first round requires exactly six slots')
    for note in notes:
        pair=note['pair'];variant=note['variant']
        if variant not in ('A','B') or variant in groups.setdefault(pair,{}):
            raise ValueError('Each pair needs one A and one B')
        row=note.get('measurements',{}).get(window)
        measured=metrics(row) if row is not None else None
        groups[pair][variant]=measured
        if not note.get('noteId') or measured is None or any(v is None for v in measured.values()):
            pending.append(note['slot'])
    if len(groups)!=3 or any(set(v)!= {'A','B'} for v in groups.values()):
        raise ValueError('Use three matched A/B pairs')
    if pending:return dict(status='pending_data',window=window,pendingSlots=pending,decision='Do not infer improvement from missing or zero-denominator data')
    deltas=[{k:pair['B'][k]-pair['A'][k] for k in pair['A']} for pair in groups.values()]
    positive=sum(d['entrySurvival']>0 for d in deltas);negative=sum(d['entrySurvival']<0 for d in deltas)
    winner='B' if positive>=2 else 'A' if negative>=2 else None
    direction=1 if winner=='B' else -1
    oriented=[{k:v*direction for k,v in d.items()} for d in deltas]
    declines={k:sum(d[k]<0 for d in oriented) for k in ['followersGainedPer1000','learningCommentsPer1000']}
    hollow=sum(d['completionRate']>0 and d['averageWatchSeconds']<0 and d['followersGainedPer1000']<0 for d in oriented)
    decision='repeat_six_before_adoption' if winner and max(declines.values())<2 and hollow<2 else 'revise_or_collect_more'
    return dict(status='exploratory_only',window=window,entryWinner=winner,decision=decision,
         medianDifference_B_minus_A={k:statistics.median(d[k] for d in deltas) for k in deltas[0]},
         pairsFavoringB=positive,pairsFavoringA=negative,guardrailDecliningPairs=declines if winner else None,
         completionOnlyGainPairs=hollow if winner else None,
         limitations='Matched new materials are not randomized identical-content A/B tests; no causal or platform-distribution claim')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--window',choices=['24h','7d'],default='24h')
    a=p.parse_args();result=compare(json.loads(a.input.read_text(encoding='utf-8-sig')),a.window)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
