"""Load trusted local training artifacts and score a single new event as of its timestamp."""
from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd
import torch
from .data import Transaction,read_table
from .features import History,FEATURES,reasons
from .graph import EdgeGNN,snapshot,week_cutoff
from .training import rule,calibrate
from .investigation import Investigation
from .settings import seed_all


class Predictor:
    def __init__(self,root:Path):
        seed_all(42); self.root=root; self.report=json.loads((root/'metrics.json').read_text()); self.df=read_table(root/'transactions'); self.name=self.report['selected_model']; self.meta=joblib.load(root/f'{self.name}-meta.joblib'); self.scaler=joblib.load(root/'scaler.joblib'); self.model=None
        if self.name in ('graphsage','gat','heterogeneous','temporal'):
            self.model=EdgeGNN(self.name,len(FEATURES)); self.model.load_state_dict(torch.load(root/self.meta['weights'],map_location='cpu',weights_only=True)); self.model.eval()
        elif self.name!='rules': self.model=joblib.load(root/self.meta['weights'])
        self.investigation=Investigation(self.df,read_table(root/'features'),read_table(root/'scores'),self.report)

    def predict(self,tx:Transaction):
        event=tx.event(); t=event['timestamp']; hist=self.df[self.df.timestamp<t]
        if t<self.report['validation_end']: raise ValueError('Prediction timestamp must be at or after the validation cutoff')
        if event['transaction_id'] in set(self.df.transaction_id): raise ValueError('Use the transaction lookup for an existing transaction ID')
        state=History()
        for row in hist.to_dict('records'): state.update(row)
        v=state.vector(event); z=self.scaler.transform(v.reshape(1,-1)).astype(np.float32)
        if self.name=='rules': raw=rule(v.reshape(1,-1))
        elif isinstance(self.model,EdgeGNN):
            g=snapshot(hist,pd.DataFrame([event]),week_cutoff(t),self.name=='heterogeneous')
            with torch.no_grad(): raw=self.model(g,torch.from_numpy(z)).sigmoid().numpy()
        else: raw=self.model.predict_proba(z[:,:self.meta['columns']])[:,1]
        score=float(calibrate(np.asarray(raw),self.meta['calibrator'])[0]); threshold=self.meta['threshold']
        return {'transaction_id':tx.transaction_id,'risk_score':score,'risk_level':'high' if score>=threshold else 'low','threshold':threshold,'model_version':self.name+'-v1','reasons':reasons(v),'explanation_type':'heuristic historical evidence; not causal attribution','historical_events':len(hist),'persisted':False}
