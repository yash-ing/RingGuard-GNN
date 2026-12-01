import numpy as np
import pandas as pd
from ringguard.data import generate, temporal_split
from ringguard.features import build_features, FEATURES


def test_reproducible_and_split():
    a=generate(42,1000,10); b=generate(42,1000,10)
    pd.testing.assert_frame_equal(a,b)
    tr,va,te=temporal_split(a,10)
    assert tr.sum()+va.sum()+te.sum()==len(a)
    assert a[tr].timestamp.max()<a[va].timestamp.min()<a[te].timestamp.min()
    assert not any(int(x.split('_')[1])>=1100 for x in a[tr].sender_id)


def test_future_and_same_timestamp_leakage():
    df=generate(2,1000,10).iloc[:12].copy()
    x=build_features(df)
    assert np.array_equal(x[:6],build_features(df.iloc[:6]))
    a=df.iloc[0].copy(); b=a.copy(); b.transaction_id='NEW'; c=b.copy(); c.timestamp+=1
    same=pd.DataFrame([a,b,c]); f=build_features(same)
    assert np.array_equal(f[0],f[1]); assert f[2,FEATURES.index('sender_out_1h')]==2
    same.loc[0,'is_fraud']=1-same.loc[0,'is_fraud']
    assert np.array_equal(f,build_features(same))
