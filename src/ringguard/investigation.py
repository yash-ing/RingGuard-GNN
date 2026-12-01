"""Investigation analytics over the held-out scoring window, not training labels."""
from collections import defaultdict
from datetime import datetime,timezone
import numpy as np
import networkx as nx
import pandas as pd
from .features import FEATURES,reasons


def iso(ts): return datetime.fromtimestamp(int(ts),timezone.utc).isoformat().replace('+00:00','Z')


def transaction(row:dict,threshold:float) -> dict:
    score=row.get('risk_score')
    score=float(score) if score is not None and pd.notna(score) else None
    return {k:row[k] for k in ('transaction_id','sender_id','receiver_id','amount','currency','device_id','ip_id','location_id','merchant_id','channel','transaction_type')}|{'timestamp':iso(row['timestamp']),'risk_score':score,'risk_level':('high' if score>=threshold else 'low') if score is not None else 'unscored'}


def graph_payload(rows:pd.DataFrame,accounts=None,threshold:float=.5) -> dict:
    edges=[]; risks=defaultdict(float)
    for r in rows.itertuples(index=False):
        score=float(r.risk_score) if pd.notna(r.risk_score) else None
        if score is not None:
            risks[r.sender_id]=max(risks[r.sender_id],score); risks[r.receiver_id]=max(risks[r.receiver_id],score)
        edges.append({'id':r.transaction_id,'source':r.sender_id,'target':r.receiver_id,'amount':float(r.amount),'risk_score':score,'timestamp':iso(r.timestamp)})
    ids=set(accounts or [])|set(rows.sender_id)|set(rows.receiver_id)
    return {'threshold':threshold,'nodes':[{'id':i,'risk_score':risks[i]} for i in sorted(ids)],'edges':edges}


def discover(scored:pd.DataFrame,threshold:float) -> list[dict]:
    alerts=scored[scored.risk_score>=threshold]; g=nx.DiGraph(); g.add_edges_from(zip(alerts.sender_id,alerts.receiver_id)); groups=[]
    for component in nx.weakly_connected_components(g):
        if len(component)<3: continue
        sub=g.subgraph(component)
        groups.extend(nx.community.louvain_communities(sub.to_undirected(),seed=42) if len(component)>40 else [component])
    rings=[]
    for members in groups:
        if len(members)<3: continue
        rows=alerts[alerts.sender_id.isin(members)&alerts.receiver_id.isin(members)]
        if len(rows)<2: continue
        sub=nx.DiGraph(); sub.add_edges_from(zip(rows.sender_id,rows.receiver_id)); motifs=[]
        if max(dict(sub.in_degree()).values())>=2: motifs.append('fan-in')
        if max(dict(sub.out_degree()).values())>=2: motifs.append('fan-out')
        if not nx.is_directed_acyclic_graph(sub): motifs.append('cycle')
        if any(sub.in_degree(n)>0 and sub.out_degree(n)>0 for n in sub): motifs.append('chain')
        shared_dev=int((rows.groupby('device_id').sender_id.nunique()>1).sum()); shared_ip=int((rows.groupby('ip_id').sender_id.nunique()>1).sum())
        if shared_dev: motifs.append('shared device')
        if shared_ip: motifs.append('shared IP')
        incoming=defaultdict(list); rapid=0
        for r in rows.sort_values('timestamp').itertuples():
            if any(0<r.timestamp-t<=1800 for t in incoming[r.sender_id]): rapid+=1
            incoming[r.receiver_id].append(r.timestamp)
        if rapid: motifs.append('rapid pass-through')
        risk=float(rows.risk_score.mean()); density=nx.density(sub); duration=int(rows.timestamp.max()-rows.timestamp.min())
        score=.65*risk+.15*min(1,len(motifs)/5)+.1*min(1,shared_dev+shared_ip)+.1*min(1,rapid/max(1,len(rows)))
        rings.append({'risk_score':float(score),'mean_transaction_risk':risk,'member_count':len(members),'transaction_count':len(rows),'total_amount':float(rows.amount.sum()),'density':float(density),'duration_seconds':duration,'motifs':motifs,'shared_devices':shared_dev,'shared_ips':shared_ip,'members':sorted(members),'transaction_ids':rows.transaction_id.tolist(),'first_seen':iso(rows.timestamp.min()),'last_seen':iso(rows.timestamp.max())})
    rings.sort(key=lambda r:(-r['risk_score'],r['members']))
    return [r|{'ring_id':f'RING_{i+1:04d}'} for i,r in enumerate(rings)]


def evaluate_rings(rings:list[dict],scored:pd.DataFrame) -> dict:
    truth=[set(g.sender_id)|set(g.receiver_id) for _,g in scored[scored.ring_id!=''].groupby('ring_id')]; found=[set(r['members']) for r in rings]
    def match(a,b): return len(a&b)/len(a|b)>=.30
    return {'ground_truth_rings':len(truth),'detected_rings':len(found),'ring_recall_jaccard_0_30':sum(any(match(a,b) for b in found) for a in truth)/max(1,len(truth)), 'ring_precision_jaccard_0_30':sum(any(match(a,b) for a in truth) for b in found)/max(1,len(found)), 'member_recall':len(set().union(*truth)&set().union(*found))/max(1,len(set().union(*truth)))}


class Investigation:
    def __init__(self,df:pd.DataFrame,features:pd.DataFrame,scores:pd.DataFrame,report:dict):
        self.report=report; self.threshold=report['threshold']; self.all=df.merge(scores,on='transaction_id',how='left'); self.scored=self.all[self.all.risk_score.notna()].copy(); self.features=features.set_index('transaction_id'); self.rings=discover(self.scored,self.threshold); self.ring_metrics=evaluate_rings(self.rings,self.scored)
        self.byid=self.all.set_index('transaction_id',drop=False)
        self.risk=pd.concat([self.scored[['sender_id','risk_score']].rename(columns={'sender_id':'id'}),self.scored[['receiver_id','risk_score']].rename(columns={'receiver_id':'id'})]).groupby('id').risk_score.max().to_dict()
        self.network=nx.Graph(); self.network.add_edges_from(zip(self.all.sender_id,self.all.receiver_id))

    def overview(self):
        a=self.scored; alerts=a[a.risk_score>=self.threshold]; chosen=next(r for r in self.report['models'] if r['model']==self.report['selected_model']); daily=a.assign(day=a.timestamp.map(lambda t:iso(t)[:10]),alert=a.risk_score>=self.threshold).groupby('day').agg(volume=('transaction_id','size'),alerts=('alert','sum')).reset_index().to_dict('records')
        return {'total_events':self.report['total_events'],'scored_events':len(a),'alerts':len(alerts),'alert_rate':len(alerts)/len(a),'high_risk_accounts':sum(v>=self.threshold for v in self.risk.values()),'rings':len(self.rings),'selected_model':self.report['selected_model'],'threshold':self.threshold,'pr_auc':chosen['pr_auc'],'daily':daily,'ring_metrics':self.ring_metrics,'risk_histogram':[{'label':f'{i*10}-{(i+1)*10}%','count':int(n)} for i,n in enumerate(np.histogram(a.risk_score,bins=np.linspace(0,1,11))[0])],'top_alerts':[transaction(r,self.threshold) for r in alerts.nlargest(6,'risk_score').to_dict('records')]}

    def tx(self,tid):
        if tid not in self.byid.index: raise KeyError(tid)
        r=self.byid.loc[tid].to_dict(); out=transaction(r,self.threshold); v=self.features.loc[tid,FEATURES].to_numpy(float)
        prior=self.all[self.all.timestamp<r['timestamp']]; rel=prior[(prior.sender_id.isin([r['sender_id'],r['receiver_id']]))|(prior.receiver_id.isin([r['sender_id'],r['receiver_id']]))].tail(16)
        # Prior context only; the focal edge is displayed distinctly.
        neigh=set(rel.sender_id)|set(rel.receiver_id)|{r['sender_id'],r['receiver_id']}; more=prior[prior.sender_id.isin(neigh)|prior.receiver_id.isin(neigh)].tail(32); context=pd.concat([rel,more,self.all[self.all.transaction_id==tid]]).drop_duplicates('transaction_id')
        return out|{'model_version':self.report['selected_model']+'-v1','reasons':reasons(v),'explanation_type':'heuristic historical evidence (not causal attribution)','features':dict(zip(FEATURES,map(float,v))),'history':[transaction(x,self.threshold) for x in rel.iloc[::-1].to_dict('records')],'graph':graph_payload(context,threshold=self.threshold),'rings':[x['ring_id'] for x in self.rings if tid in x['transaction_ids']]}

    def account(self,aid):
        rows=self.all[(self.all.sender_id==aid)|(self.all.receiver_id==aid)]
        if rows.empty: raise KeyError(aid)
        one=set(self.network.neighbors(aid)); two=set().union(*(set(self.network.neighbors(n)) for n in one))-one-{aid}
        incoming=rows[rows.receiver_id==aid]; outgoing=rows[rows.sender_id==aid]; recent=rows.tail(25); nearby=set(recent.sender_id)|set(recent.receiver_id); context=self.all[self.all.sender_id.isin(nearby)|self.all.receiver_id.isin(nearby)].tail(35); context=pd.concat([context,recent]).drop_duplicates('transaction_id')
        return {'account_id':aid,'risk_score':self.risk.get(aid,0.),'risk_level':'high' if self.risk.get(aid,0.)>=self.threshold else 'low','risk_definition':'maximum held-out transaction score, not an account probability','inbound':len(incoming),'outbound':len(outgoing),'inbound_amount':float(incoming.amount.sum()),'outbound_amount':float(outgoing.amount.sum()),'one_hop':len(one),'two_hop':len(two),'one_hop_high_risk':sum(self.risk.get(n,0)>=self.threshold for n in one),'two_hop_high_risk':sum(self.risk.get(n,0)>=self.threshold for n in two),'devices':sorted(set(outgoing.device_id)),'ips':sorted(set(outgoing.ip_id)),'graph':graph_payload(context,[aid],self.threshold),'history':[transaction(r,self.threshold) for r in rows.tail(60).iloc[::-1].to_dict('records')],'rings':[r['ring_id'] for r in self.rings if aid in r['members']]}

    def ring(self,rid):
        ring=next((r for r in self.rings if r['ring_id']==rid),None)
        if ring is None: raise KeyError(rid)
        rows=self.scored[self.scored.transaction_id.isin(ring['transaction_ids'])]
        return ring|{'graph':graph_payload(rows,ring['members'],self.threshold),'transactions':[transaction(r,self.threshold) for r in rows.to_dict('records')],'evidence':f"{ring['transaction_count']} alerts among {ring['member_count']} accounts. Motifs are heuristic structural signals, not proof of wrongdoing."}
