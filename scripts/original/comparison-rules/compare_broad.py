"""Report frozen broad-bank votes from complete per-case audits, without fitting."""
import argparse,csv,json,math
from pathlib import Path
A=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_text())
def number(x):
 try:v=float(x)
 except (TypeError,ValueError):return math.inf
 return v if math.isfinite(v) and v>=0 else math.inf
def quantile(values,p):
 values=sorted(values);i=(len(values)-1)*p;l=math.floor(i);u=math.ceil(i)
 if l==u:return values[l]
 return math.inf if math.isinf(values[u]) else values[l]*(u-i)+values[u]*(i-l)
def dist(values):return {'N':len(values),'Q25':quantile(values,.25),'median':quantile(values,.5),'Q75':quantile(values,.75)}
def rmse_vote(a,b):
 def wins(x,y):
  if not math.isfinite(x['median']) or not math.isfinite(x['Q75']):return False
  if math.isinf(y['median']):return True
  return y['median']>0 and x['median']<=.9*y['median'] and x['Q75']<=1.1*y['Q75']
 return 1 if wins(a,b) else -1 if wins(b,a) else 0
def possible_votes(a,b,mode):
 if mode=='prediction_only':return [rmse_vote(a['error'],b['error'])]
 values=set()
 for x in range(a['recovered'],a['recovered']+a['unknown']+1):
  for y in range(b['recovered'],b['recovered']+b['unknown']+1):
   if x==y==0:
    values.add(rmse_vote(a['error'],b['error']))
    if a['unknown'] or b['unknown']:values.add(0)
   else:values.add((x>y)-(x<y))
 return sorted(values)
def severe(a,b,mode):
 reasons=[]
 if b['valid']-a['valid']>=2:reasons.append('valid_outputs_drop_at_least_2_of_5')
 if mode=='recovery_first' and b['recovered']>=4 and a['recovered']+a['unknown']<=1:reasons.append('recovery_drop_from_at_least4_to_at_most1')
 eligible=mode=='prediction_only' or (a['recovered']+a['unknown']==b['recovered']+b['unknown']==0)
 if eligible and a['error']['median']>2*b['error']['median'] and sum(x>y for x,y in zip(a['seed_errors'],b['seed_errors']))>=4:reasons.append('median_error_more_than_double_and4_paired_worse')
 return reasons
def train_std(task):
 with (Path(task['request']['data'])/'train.csv').open() as f:v=[float(x['target']) for x in csv.DictReader(f)]
 mean=math.fsum(v)/len(v);return math.sqrt(math.fsum((x-mean)**2 for x in v)/len(v))
def task_summary(task,rows,seeds,budget,split):
 errors=[];states=[];valid=[];components={}
 for comp in task['components']:
  component_rows=[]
  for seed in seeds:
   key=(comp['id'],seed,budget)
   if key not in rows:raise ValueError(f'Missing planned audit row: {key}')
   r=rows[key];score=r.get('raw_scores',{}).get('validation_score' if split=='development' else 'test_score',{})
   err=number(score.get('rmse'))
   if 'rmse' not in score:err=math.sqrt(number(score.get('mse')))
   case_valid=math.isfinite(err) if split=='development' else bool(r.get('valid_output'))
   if not case_valid:err=math.inf
   component_rows.append({'seed':seed,'error':err,'recovery':r['recovery_status'],'valid':case_valid})
  components[comp['id']]=component_rows
 for i,seed in enumerate(seeds):
  rs=[components[c['id']][i] for c in task['components']];valid.append(all(x['valid'] for x in rs))
  states.append('recovered' if all(x['recovery']=='recovered' for x in rs) else 'not_recovered' if any(x['recovery']=='not_recovered' for x in rs) else 'no_truth' if all(x['recovery']=='no_truth' for x in rs) else 'unknown')
  if task['family']!='ode':errors.append(rs[0]['error'])
  else:
   scaled=[]
   for c,r in zip(task['components'],rs):
    s=train_std(c);scaled.append(r['error']/s if s>0 else 0. if r['error']==0 else math.inf)
   errors.append(math.hypot(*scaled)/math.sqrt(len(scaled)))
 return {'N':len(seeds),'recovered':states.count('recovered'),'unknown':states.count('unknown'),'valid':sum(valid),'seed_order':seeds,'seed_recovery':states,'seed_errors':errors,'error':dist(errors),'metric':'system_train_std_NRMSE' if task['family']=='ode' else 'raw_RMSE','components':components}
def strict(x):
 if isinstance(x,float) and not math.isfinite(x):return 'Infinity' if x>0 else 'NaN'
 if isinstance(x,dict):return {k:strict(v) for k,v in x.items()}
 if isinstance(x,list):return [strict(v) for v in x]
 return x
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--split',choices=['development','confirmation'],required=True);ap.add_argument('--role',action='append',required=True,help='role=directory containing per-case seeds.jsonl');ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
 bank=read(A/'protocol/mini-bank.json');modes=read(A/'protocol/EVALUATION_MODES.json')['tasks'];seeds=bank['development_seeds' if args.split=='development' else 'confirmation_seeds'];budgets=[300] if args.split=='development' else [300,1200];roles={}
 expected={(c['id'],s,t) for task in bank['tasks'] for c in task['components'] for s in seeds for t in budgets}
 for spec in args.role:
  role,path=spec.split('=',1);rows={}
  for p in Path(path).rglob('seeds.jsonl'):
   for line in p.read_text().splitlines():
    r=json.loads(line);key=(r['task_id'],r['seed'],int(r['budget_seconds']));assert key in expected and key not in rows and r['role']==role and r['split_role']==args.split,(role,key,p);rows[key]=r
  assert set(rows)==expected,(role,len(rows),len(expected));roles[role]=rows
 report={'split':args.split,'selection_metric':'validation_RMSE' if args.split=='development' else 'test_RMSE','budgets':{},'acceptance_claim':False,'scope':'24-task mixed recovery/prediction sample; not a full-bank proof'}
 for budget in budgets:
  groups=[]
  for task in bank['tasks']:
   summaries={role:task_summary(task,rows,seeds,budget,args.split) for role,rows in roles.items()};mode=modes[task['task_id']]['mode'];votes={}
   if 'candidate' in summaries:
    for opponent in ['frozen_r6','pysr']:
     if opponent in summaries:votes[opponent]=possible_votes(summaries['candidate'],summaries[opponent],mode)
   groups.append({'task_id':task['task_id'],'family':task['family'],'mode':mode,'roles':summaries,'candidate_possible_votes':votes,'severe_vs_r6':severe(summaries['candidate'],summaries['frozen_r6'],mode) if args.split=='confirmation' and all(k in summaries for k in ['candidate','frozen_r6']) else []})
  net={op:{'lower':sum(min(g['candidate_possible_votes'][op]) for g in groups),'upper':sum(max(g['candidate_possible_votes'][op]) for g in groups)} for op in ['frozen_r6','pysr'] if all(op in g['candidate_possible_votes'] for g in groups)}
  report['budgets'][str(budget)]={'tasks':groups,'candidate_net_vote_intervals':net}
 args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(strict(report),indent=2,allow_nan=False)+'\n');print(json.dumps({'split':args.split,'budgets':{b:r['candidate_net_vote_intervals'] for b,r in report['budgets'].items()}}))
if __name__=='__main__':main()
