"""Baseline-first model training, validation calibration and chronological evaluation."""
import hashlib
import json
import logging
import math
import os
import time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import torch
from lightgbm import LGBMClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score,roc_auc_score,precision_score,recall_score,f1_score,brier_score_loss,precision_recall_curve
from sklearn.preprocessing import StandardScaler
from .data import generate,temporal_split,save_table,START,WEEK
from .features import build_features,FEATURES,TABULAR
from .graph import EdgeGNN,snapshots
from .settings import seed_all

LOG=logging.getLogger(__name__)


def rule(x:np.ndarray) -> np.ndarray:
    f={k:x[:,i] for i,k in enumerate(FEATURES)}
    return np.clip(.05+.23*(f['minutes_since_receive']<np.log1p(30))+.20*(f['sender_out_1h']>=1)+.15*(f['receiver_in_24h']>=2)+.16*(f['accounts_per_device']>=1)+.1*(f['accounts_per_ip']>=2)+.1*f['location_changed'],0,1)


def metrics(y:np.ndarray,p:np.ndarray,threshold:float) -> dict:
    y=np.asarray(y); p=np.asarray(p); pred=p>=threshold
    out={'count':int(len(y)),'positives':int(y.sum()),'pr_auc':float(average_precision_score(y,p)) if y.sum() else None,'roc_auc':float(roc_auc_score(y,p)) if len(np.unique(y))>1 else None,'precision':float(precision_score(y,pred,zero_division=0)),'recall':float(recall_score(y,pred,zero_division=0)),'f1':float(f1_score(y,pred,zero_division=0)),'brier':float(brier_score_loss(y,p)),'threshold':float(threshold),'alerts':int(pred.sum()),'false_positives':int((pred&(y==0)).sum())}
    order=np.argsort(-p,kind='stable')
    for pct in (1,5,10):
        k=max(1,math.ceil(len(y)*pct/100)); hits=int(y[order[:k]].sum()); out[f'recall_at_{pct}pct']=hits/max(1,int(y.sum())); out[f'precision_at_{pct}pct']=hits/k
    return out


def logits(p:np.ndarray) -> np.ndarray:
    p=np.clip(p,1e-6,1-1e-6); return np.log(p/(1-p)).reshape(-1,1)


def calibrate(p:np.ndarray,cal:LogisticRegression) -> np.ndarray:
    return cal.predict_proba(logits(p))[:,1]


def threshold_for(y,p):
    precision,recall,thresholds=precision_recall_curve(y,p)
    if not len(thresholds): return .5
    f1=2*precision[:-1]*recall[:-1]/np.maximum(precision[:-1]+recall[:-1],1e-10); return float(thresholds[np.argmax(f1)])


def gnn_predict(model,graphs,x):
    model.eval(); p=np.zeros(len(x),dtype=float)
    with torch.no_grad():
        for g in graphs: p[g.indices]=model(g,torch.from_numpy(x[g.indices])).sigmoid().numpy()
    return p


def train_gnn(kind,graphs,x,y,tr,va,epochs,seed):
    seed_all(seed); model=EdgeGNN(kind,x.shape[1]); opt=torch.optim.AdamW(model.parameters(),lr=.006)
    pos=float(y[tr].sum()); loss_fn=torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor((tr.sum()-pos)/max(1,pos),dtype=torch.float32)); best_ap=-1.; best=None
    for _ in range(epochs):
        model.train()
        for g in graphs:
            if not tr[g.indices].all(): continue
            opt.zero_grad(); pred=model(g,torch.from_numpy(x[g.indices])); loss=loss_fn(pred,torch.tensor(y[g.indices],dtype=torch.float32)); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(),5.); opt.step()
        pv=gnn_predict(model,[g for g in graphs if va[g.indices].all()],x); ap=average_precision_score(y[va],pv[va])
        if ap>best_ap: best_ap=ap; best={k:v.detach().clone() for k,v in model.state_dict().items()}
    assert best is not None; model.load_state_dict(best); return model


def prepare(root:Path,seed:int=42,n:int=12000,weeks:int=18,epochs:int=8,track:bool=False) -> dict:
    root.mkdir(parents=True,exist_ok=True); seed_all(seed)
    df=generate(seed,n,weeks); x=build_features(df); y=df.is_fraud.to_numpy(); tr,va,te=temporal_split(df,weeks)
    save_table(df,root/'transactions'); save_table(pd.DataFrame(x,columns=FEATURES).assign(transaction_id=df.transaction_id),root/'features')
    scaler=StandardScaler().fit(x[tr]); z=scaler.transform(x).astype(np.float32); joblib.dump(scaler,root/'scaler.joblib')
    results=[]; scores={}; val_ranking={}; thresholds={}; dataset_hash=hashlib.sha256((root/'transactions.csv').read_bytes()).hexdigest()
    if track:
        import mlflow
        mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI',str(root/'mlruns'))); mlflow.set_experiment('RingGuard-GNN')
    unseen=(df.sender_id.str[4:].astype(int)>=1100)|(df.receiver_id.str[4:].astype(int)>=1100)

    def record(name,p,seconds,latency,model,cols):
        cal=LogisticRegression(max_iter=500).fit(logits(p[va]),y[va]); prob=calibrate(p,cal); threshold=threshold_for(y[va],prob[va]); thresholds[name]=threshold
        val_ranking[name]=float(average_precision_score(y[va],prob[va])); scores[name]=prob
        res={'model':name,'validation_pr_auc':val_ranking[name],'training_seconds':round(seconds,3),'inference_ms_per_event':round(latency,4),**metrics(y[te],prob[te],threshold)}
        res['inductive']=metrics(y[te&unseen],prob[te&unseen],threshold) if (te&unseen).any() else None
        res['weekly']=[{'week':int(w),**metrics(y[te&((df.timestamp-START)//WEEK==w)],prob[te&((df.timestamp-START)//WEEK==w)],threshold)} for w in sorted(set(((df.timestamp[te]-START)//WEEK).tolist()))]
        res['ring_type_recall']={kind:float((prob[te&(df.pattern==kind)]>=threshold).mean()) for kind in sorted(set(df.pattern[te])-{'normal'})}
        results.append(res); meta={'name':name,'columns':cols,'calibrator':cal,'threshold':threshold}
        if isinstance(model,EdgeGNN): torch.save(model.state_dict(),root/f'{name}.pt'); meta['weights']=f'{name}.pt'
        elif model is not None: joblib.dump(model,root/f'{name}.joblib'); meta['weights']=f'{name}.joblib'
        joblib.dump(meta,root/f'{name}-meta.joblib'); LOG.info('%s: validation AP %.4f; test AP %.4f',name,res['validation_pr_auc'],res['pr_auc'])
        if track:
            with mlflow.start_run(run_name=name):
                mlflow.log_params({'seed':seed,'dataset_hash':dataset_hash,'model':name,'weeks':weeks,'epochs':epochs,'train_end':START+int(weeks*.60)*WEEK,'validation_end':START+int(weeks*.78)*WEEK})
                mlflow.log_metrics({k:v for k,v in res.items() if isinstance(v,(float,int))}); mlflow.log_artifact(str(root/f'{name}-meta.joblib'))
                if 'weights' in meta: mlflow.log_artifact(str(root/meta['weights']))
                mlflow.log_artifact(str(root/'scaler.joblib'))
    start=time.perf_counter(); p=rule(x); record('rules',p,0,(time.perf_counter()-start)*1000/len(x),None,len(FEATURES))
    baselines=[('logistic',LogisticRegression(max_iter=800,class_weight='balanced',random_state=seed),TABULAR),('random_forest',RandomForestClassifier(n_estimators=100,min_samples_leaf=5,class_weight='balanced',random_state=seed,n_jobs=2),TABULAR),('lightgbm',LGBMClassifier(n_estimators=100,num_leaves=24,class_weight='balanced',verbosity=-1,random_state=seed,n_jobs=2),TABULAR),('lightgbm_graph',LGBMClassifier(n_estimators=100,num_leaves=24,class_weight='balanced',verbosity=-1,random_state=seed,n_jobs=2),len(FEATURES))]
    for name,model,cols in baselines:
        start=time.perf_counter(); model.fit(z[tr,:cols],y[tr]); duration=time.perf_counter()-start; start=time.perf_counter(); p=model.predict_proba(z[:,:cols])[:,1]; latency=(time.perf_counter()-start)*1000/len(x); record(name,p,duration,latency,model,cols)
    homogeneous=snapshots(df); hetero=snapshots(df,True)
    for kind in ('graphsage','gat','heterogeneous','temporal'):
        graphs=hetero if kind=='heterogeneous' else homogeneous; start=time.perf_counter(); model=train_gnn(kind,graphs,z,y,tr,va,epochs,seed); duration=time.perf_counter()-start; start=time.perf_counter(); p=gnn_predict(model,graphs,z); latency=(time.perf_counter()-start)*1000/len(x); record(kind,p,duration,latency,model,len(FEATURES))
    chosen=max(val_ranking,key=val_ranking.get)
    report={'seed':seed,'dataset_hash':dataset_hash,'total_events':len(df),'accounts':len(set(df.sender_id)|set(df.receiver_id)),'train_count':int(tr.sum()),'validation_count':int(va.sum()),'test_count':int(te.sum()),'train_end':START+int(weeks*.60)*WEEK,'validation_end':START+int(weeks*.78)*WEEK,'weeks':weeks,'epochs':epochs,'selected_model':chosen,'models':results,'threshold':thresholds[chosen],'dataset':'Synthetic USD transactions','tracking_enabled':track}
    scored=df.loc[te,['transaction_id']].copy(); scored['risk_score']=scores[chosen][te]; save_table(scored,root/'scores'); (root/'metrics.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(9,5)); ax.barh([r['model'] for r in results],[r['pr_auc'] for r in results]); ax.set(xlim=(0,1),xlabel='Held-out average precision (PR-AUC)'); fig.tight_layout(); fig.savefig(root/'comparison.png'); plt.close(fig)
    return report
