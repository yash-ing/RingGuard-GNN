"""Historical graph snapshots and typed message passing implemented in PyTorch."""
from dataclasses import dataclass
import math
import numpy as np
import pandas as pd
import torch
from torch import nn
from .data import WEEK, START

NODE_TYPES = ('ACC','DEV','IP','MER','LOC')
NODE_DIM = 11

@dataclass
class Snapshot:
    cutoff: int
    ids: list[str]
    x: torch.Tensor
    edge_index: torch.Tensor
    relation: torch.Tensor
    weight: torch.Tensor
    pair: torch.Tensor
    indices: np.ndarray

    def as_pyg(self):
        from torch_geometric.data import Data
        return Data(x=self.x,edge_index=self.edge_index,edge_type=self.relation,edge_weight=self.weight)


def week_cutoff(t:int) -> int:
    return START+((t-START)//WEEK)*WEEK


def snapshot(history:pd.DataFrame,candidates:pd.DataFrame,cutoff:int,heterogeneous:bool=False) -> Snapshot:
    hist=history[history.timestamp<cutoff]
    ids=set(candidates.sender_id)|set(candidates.receiver_id)|set(hist.sender_id)|set(hist.receiver_id)
    if heterogeneous:
        for field in ('device_id','ip_id','merchant_id','location_id'):
            ids.update(v for v in hist[field] if v!='MER_NONE')
    ordered=sorted(ids); mapping={v:i for i,v in enumerate(ordered)}
    x=np.zeros((len(ordered),NODE_DIM),dtype=np.float32)
    for i,v in enumerate(ordered): x[i,6+NODE_TYPES.index(v.split('_')[0])]=1
    edges=[]; rel=[]; weights=[]
    def link(a,b,k,w):
        edges.extend(((a,b),(b,a))); rel.extend((k,k+1)); weights.extend((w,w))
    for row in hist.itertuples(index=False):
        a,b=mapping[row.sender_id],mapping[row.receiver_id]; age=(cutoff-row.timestamp)/WEEK; w=math.exp(-min(age,100)/4)
        x[a,0]+=1; x[b,1]+=1; x[a,2]+=row.amount; x[b,3]+=row.amount
        if age<=1: x[a,4]+=1; x[b,5]+=1
        link(a,b,0,w)
        if heterogeneous:
            for k,v in enumerate((row.device_id,row.ip_id,row.merchant_id,row.location_id)):
                if v=='MER_NONE': continue
                c=mapping[v]; x[c,1]+=1; link(a,c,2+2*k,w)
    x[:,:6]=np.log1p(x[:,:6]); pair=np.array([[mapping[s],mapping[r]] for s,r in zip(candidates.sender_id,candidates.receiver_id)],dtype=np.int64).reshape(-1,2)
    return Snapshot(cutoff,ordered,torch.from_numpy(x),torch.tensor(edges,dtype=torch.long).reshape(-1,2).T.contiguous(),torch.tensor(rel,dtype=torch.long),torch.tensor(weights,dtype=torch.float32),torch.from_numpy(pair),candidates.index.to_numpy())


def snapshots(df:pd.DataFrame,heterogeneous:bool=False) -> list[Snapshot]:
    return [snapshot(df,rows,int(cutoff),heterogeneous) for cutoff,rows in df.groupby(df.timestamp.map(week_cutoff),sort=True)]


class MeanLayer(nn.Module):
    def __init__(self,inp:int,out:int,typed:bool=False):
        super().__init__(); self.self_lin=nn.Linear(inp,out); self.typed=typed
        self.neighbor=nn.ModuleList([nn.Linear(inp,out,bias=False) for _ in range(10 if typed else 1)])

    def forward(self,x:torch.Tensor,g:Snapshot,temporal:bool=False) -> torch.Tensor:
        src,dst=g.edge_index; z=self.self_lin(x)
        if not src.numel(): return z
        for i,linear in enumerate(self.neighbor):
            mask=g.relation==i if self.typed else torch.ones_like(src,dtype=torch.bool)
            a,b=src[mask],dst[mask]; weights=g.weight[mask] if temporal else torch.ones_like(a,dtype=x.dtype)
            out=x.new_zeros((len(x),x.size(1))); den=x.new_zeros(len(x))
            out.index_add_(0,b,x[a]*weights[:,None]); den.index_add_(0,b,weights)
            z=z+linear(out/den.clamp_min(1e-8)[:,None])
        return z / math.sqrt(len(self.neighbor)+1)


class AttentionLayer(nn.Module):
    def __init__(self,inp:int,out:int,heads:int=2):
        super().__init__(); self.heads=heads; self.width=out//heads; self.proj=nn.Linear(inp,heads*self.width,bias=False)
        self.a_src=nn.Parameter(torch.empty(heads,self.width)); self.a_dst=nn.Parameter(torch.empty(heads,self.width))
        nn.init.xavier_uniform_(self.a_src); nn.init.xavier_uniform_(self.a_dst); self.bias=nn.Parameter(torch.zeros(out))

    def forward(self,x:torch.Tensor,g:Snapshot) -> torch.Tensor:
        h=self.proj(x).reshape(len(x),self.heads,self.width); nodes=torch.arange(len(x),device=x.device); src,dst=g.edge_index
        src=torch.cat((src,nodes)); dst=torch.cat((dst,nodes)); idx=dst[:,None].expand(-1,self.heads)
        scores=torch.nn.functional.leaky_relu((h[src]*self.a_src).sum(-1)+(h[dst]*self.a_dst).sum(-1),.2)
        maxes=x.new_full((len(x),self.heads),-torch.inf); maxes.scatter_reduce_(0,idx,scores.detach(),reduce='amax',include_self=True)
        exp=(scores-maxes[dst]).exp(); den=x.new_zeros((len(x),self.heads)); den.scatter_add_(0,idx,exp); alpha=exp/den[dst].clamp_min(1e-8)
        out=x.new_zeros((len(x),self.heads,self.width)); out.index_add_(0,dst,h[src]*alpha[:,:,None]); return out.flatten(1)+self.bias


class EdgeGNN(nn.Module):
    """Two-layer inductive encoder plus directed transaction decoder."""
    def __init__(self,kind:str,features:int,hidden:int=24):
        super().__init__(); self.kind=kind
        if kind=='gat':
            self.first=AttentionLayer(NODE_DIM,hidden); self.second=AttentionLayer(hidden,hidden)
        else:
            self.first=MeanLayer(NODE_DIM,hidden,kind=='heterogeneous'); self.second=MeanLayer(hidden,hidden,kind=='heterogeneous')
        self.norm=nn.LayerNorm(hidden); self.dropout=nn.Dropout(.12)
        self.decoder=nn.Sequential(nn.Linear(2*hidden+features,hidden*2),nn.ReLU(),nn.Dropout(.12),nn.Linear(hidden*2,1))

    def encode(self,g:Snapshot) -> torch.Tensor:
        if self.kind=='gat':
            h=self.first(g.x,g); return self.second(self.dropout(self.norm(h).relu()),g).relu()
        h=self.first(g.x,g,self.kind=='temporal'); return self.second(self.dropout(self.norm(h).relu()),g,self.kind=='temporal').relu()

    def forward(self,g:Snapshot,edge_features:torch.Tensor) -> torch.Tensor:
        h=self.encode(g); s,r=g.pair.T; return self.decoder(torch.cat((h[s],h[r],edge_features),1)).squeeze(1)
