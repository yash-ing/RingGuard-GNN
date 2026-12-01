from datetime import datetime,timezone
import pytest
from fastapi.testclient import TestClient
from ringguard.training import prepare
from ringguard.predictor import Predictor
from ringguard.data import Transaction
from app.api import create_app


@pytest.fixture(scope='module')
def client(tmp_path_factory):
    root=tmp_path_factory.mktemp('model')
    prepare(root,seed=42,n=1000,weeks=10,epochs=2)
    return TestClient(create_app(root)),root


def test_overview_and_navigation(client):
    c,root=client
    assert c.get('/ready').status_code==200
    assert c.get('/health').headers['x-request-id']
    summary=c.get('/v1/overview').json(); assert summary['total_events']>1000
    report=c.get('/model/info').json(); assert len(report['models'])==9
    assert 0<=summary['pr_auc']<=1
    page=c.get('/v1/transactions?limit=2').json(); assert len(page['items'])==2
    tx=page['items'][0]; detail=c.get('/v1/transactions/'+tx['transaction_id']).json()
    assert detail['reasons']; assert detail['graph']['nodes']; assert all(x['timestamp']<tx['timestamp'] for x in detail['history'])
    assert c.get('/v1/accounts/'+tx['sender_id']+'/risk').status_code==200
    rings=c.get('/v1/rings').json()['items']
    if rings: assert c.get('/v1/rings/'+rings[0]['ring_id']).status_code==200
    assert c.get('/v1/transactions/NO_SUCH').status_code==404
    assert c.get('/v1/transactions?limit=101').status_code==422


def test_prediction_and_review(client):
    c,root=client; p=Predictor(root); report=p.report
    payload={'transaction_id':'NEW_TEST','sender_id':'ACC_1102','receiver_id':'ACC_0001','amount':150,'timestamp':datetime.fromtimestamp(report['validation_end']+3600,timezone.utc).isoformat(),'device_id':'DEV_TEST','ip_id':'IP_TEST','location_id':'LOC_01'}
    response=c.post('/v1/predict/transaction',json=payload); assert response.status_code==200,response.text
    score=response.json()['risk_score']; assert 0<=score<=1
    assert p.predict(Transaction.model_validate(payload))['risk_score']==pytest.approx(score)
    assert c.post('/v1/predict/transaction',json=payload|{'amount':-1}).status_code==422
    assert c.post('/v1/predict/transaction',json=payload|{'timestamp':'2020-01-01T00:00:00Z'}).status_code==422
    tid=c.get('/v1/transactions?limit=1').json()['items'][0]['transaction_id']
    assert c.put('/v1/reviews/'+tid,json={'status':'reviewing','note':'Synthetic review'}).status_code==200
    assert c.get('/v1/reviews').json()['items'][0]['note']=='Synthetic review'
    assert c.put('/v1/reviews/'+tid,json={'status':'resolved','note':'Updated'}).status_code==200
    assert c.get('/v1/reviews').json()['items'][0]['note']=='Updated'
    assert c.put('/v1/reviews/'+tid,json={'status':'invalid','note':''}).status_code==422
    assert c.put('/v1/reviews/'+tid,headers={'Origin':'https://untrusted.invalid'},json={'status':'open','note':''}).status_code==403
    assert c.get('/metrics').status_code==200


def test_unprepared(tmp_path):
    c=TestClient(create_app(tmp_path)); assert c.get('/ready').status_code==503
