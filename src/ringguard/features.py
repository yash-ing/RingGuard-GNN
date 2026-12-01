"""Strict historical feature engine; equal timestamps are processed as a batch."""
from collections import defaultdict
from itertools import groupby
from math import log1p
import numpy as np
import pandas as pd
from .data import DAY, START

FEATURES = ['log_amount','hour_sin','hour_cos','weekend','merchant','web','atm','location_changed',
            'sender_out_1h','sender_out_24h','sender_out_7d','receiver_in_1h','receiver_in_24h',
            'sender_amount_24h','receiver_amount_24h','sender_unique_7d','receiver_unique_7d',
            'sender_average','receiver_average','amount_deviation','minutes_since_receive',
            'sender_in_degree','sender_out_degree','receiver_in_degree','receiver_out_degree',
            'reciprocal','two_hop_return','accounts_per_device','accounts_per_ip']
TABULAR = 21


class History:
    def __init__(self):
        self.out = defaultdict(list)
        self.inc = defaultdict(list)
        self.devices = defaultdict(set)
        self.ips = defaultdict(set)
        self.locations = defaultdict(set)
        self.out_neighbors = defaultdict(set)
        self.in_neighbors = defaultdict(set)

    def vector(self, event: dict) -> np.ndarray:
        s,r,t,a = event['sender_id'],event['receiver_id'],int(event['timestamp']),float(event['amount'])
        o,i = self.out[s],self.inc[r]
        o7 = [x for x in o if x[0]>=t-7*DAY]
        i7 = [x for x in i if x[0]>=t-7*DAY]
        o24 = [x for x in o7 if x[0]>=t-DAY]
        i24 = [x for x in i7 if x[0]>=t-DAY]
        avg = float(np.mean([x[2] for x in o])) if o else 0.
        std = float(np.std([x[2] for x in o])) if len(o)>1 else 0.
        last_in = self.inc[s][-1][0] if self.inc[s] else None
        hour = (t%DAY)/3600
        vals = [log1p(a),np.sin(hour*2*np.pi/24),np.cos(hour*2*np.pi/24),int(((t-START)//DAY)%7>=5),
                int(event['transaction_type']=='merchant'),int(event['channel']=='web'),int(event['channel']=='atm'),
                int(bool(self.locations[s]) and event['location_id'] not in self.locations[s]),
                sum(x[0]>=t-3600 for x in o24),len(o24),len(o7),sum(x[0]>=t-3600 for x in i24),len(i24),
                log1p(sum(x[2] for x in o24)),log1p(sum(x[2] for x in i24)),len({x[1] for x in o7}),len({x[1] for x in i7}),
                log1p(avg),log1p(np.mean([x[2] for x in i]) if i else 0.),np.clip((a-avg)/max(std,avg*.1,1),-20,20) if o else 0.,
                log1p(min((t-last_in)/60,10080)) if last_in is not None else log1p(10080),
                len(self.in_neighbors[s]),len(self.out_neighbors[s]),len(self.in_neighbors[r]),len(self.out_neighbors[r]),
                int(s in self.out_neighbors[r]),len(self.out_neighbors[r]&self.in_neighbors[s]),
                len(self.devices[event['device_id']]-{s}),len(self.ips[event['ip_id']]-{s})]
        return np.asarray(vals,dtype=np.float32)

    def update(self,event:dict) -> None:
        s,r,t,a = event['sender_id'],event['receiver_id'],int(event['timestamp']),float(event['amount'])
        self.out[s].append((t,r,a)); self.inc[r].append((t,s,a))
        self.out_neighbors[s].add(r); self.in_neighbors[r].add(s)
        self.devices[event['device_id']].add(s); self.ips[event['ip_id']].add(s); self.locations[s].add(event['location_id'])


def build_features(df:pd.DataFrame) -> np.ndarray:
    if not df.timestamp.is_monotonic_increasing:
        raise ValueError('Events must be sorted')
    state = History(); vectors=[]
    for _, group in groupby(df.to_dict('records'),key=lambda x:x['timestamp']):
        batch=list(group)
        vectors.extend(state.vector(row) for row in batch)
        for row in batch: state.update(row)
    return np.stack(vectors)


def reasons(v:np.ndarray) -> list[str]:
    f=dict(zip(FEATURES,map(float,v)))
    result=[]
    if f['minutes_since_receive']<np.log1p(30): result.append('Sender received funds within the previous 30 minutes.')
    if f['sender_out_1h']>=2: result.append(f"{int(f['sender_out_1h'])} previous outgoing transfers in one hour.")
    if f['receiver_in_24h']>=2: result.append(f"Receiver had {int(f['receiver_in_24h'])} incoming transfers in the previous day.")
    if f['accounts_per_device']>0: result.append(f"Device previously used by {int(f['accounts_per_device'])} other accounts.")
    if f['accounts_per_ip']>1: result.append(f"IP previously used by {int(f['accounts_per_ip'])} other accounts.")
    if f['two_hop_return']>0 or f['reciprocal']: result.append('Historical links create a possible circular money flow.')
    if f['location_changed']: result.append('Location differs from observed sender history.')
    if f['amount_deviation']>2: result.append('Amount exceeds historical sender average substantially.')
    return result or ['No configured behavioral trigger fired; review the model score and context.']
