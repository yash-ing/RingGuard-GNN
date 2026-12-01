import torch
from ringguard.data import generate,START,WEEK
from ringguard.graph import snapshot,EdgeGNN
from ringguard.features import FEATURES


def test_snapshot_cutoff_and_models():
    d=generate(5,1000,10); cutoff=START+WEEK; candidates=d[(d.timestamp>=cutoff)&(d.timestamp<cutoff+WEEK)]
    g=snapshot(d,candidates,cutoff); clean=snapshot(d[d.timestamp<cutoff],candidates,cutoff)
    assert torch.equal(g.edge_index,clean.edge_index)
    assert g.edge_index.shape[1]==2*(d.timestamp<cutoff).sum()
    assert torch.equal(g.x,clean.x)
    for kind in ['graphsage','gat','heterogeneous','temporal']:
        graph=snapshot(d,candidates,cutoff,kind=='heterogeneous'); model=EdgeGNN(kind,len(FEATURES)); out=model(graph,torch.zeros((len(candidates),len(FEATURES))))
        assert out.shape==(len(candidates),) and torch.isfinite(out).all(); out.mean().backward()
