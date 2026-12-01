"""Local research API; run on loopback unless protected by an authenticated gateway."""
import logging
import os
import time
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,HTTPException,Query,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse,Response,FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,ConfigDict
from prometheus_client import CollectorRegistry,Counter,Histogram,generate_latest,CONTENT_TYPE_LATEST
from ringguard.data import Transaction
from ringguard.investigation import transaction
from ringguard.predictor import Predictor
from ringguard.reviews import Reviews
from ringguard.settings import workspace

LOG=logging.getLogger('ringguard.api')

class ReviewInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    status:Literal['open','reviewing','resolved','dismissed']
    note:str=Field(max_length=2000)


def create_app(root:Path|None=None) -> FastAPI:
    root=root or workspace(); api=FastAPI(title='RingGuard-GNN',version='0.1.0',description='Synthetic fraud research; risk signals are not legal conclusions.')
    origins=os.environ.get('RINGGUARD_ORIGINS','http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000').split(',')
    api.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','PUT'],allow_headers=['Content-Type'],allow_credentials=False)
    registry=CollectorRegistry(); requests=Counter('ringguard_requests_total','HTTP requests',['status'],registry=registry); latency=Histogram('ringguard_request_seconds','HTTP latency',registry=registry)
    @lru_cache(maxsize=1)
    def predictor(): return Predictor(root)
    @lru_cache(maxsize=1)
    def reviews(): return Reviews(root)
    def service():
        try: return predictor()
        except FileNotFoundError: raise HTTPException(503,'Run ringguard prepare before starting investigations') from None
    def inv(): return service().investigation
    @api.middleware('http')
    async def middleware(request:Request,call_next):
        start=time.perf_counter(); rid=str(uuid.uuid4())
        if request.method in ('POST','PUT','DELETE','PATCH') and request.headers.get('origin') and request.headers['origin'] not in origins:
            response=JSONResponse({'detail':'Origin not permitted'},status_code=403)
        else:
            try: response=await call_next(request)
            except Exception:
                LOG.exception('request_failed id=%s',rid); response=JSONResponse({'detail':'Internal service error'},status_code=500)
        elapsed=time.perf_counter()-start; latency.observe(elapsed); requests.labels(str(response.status_code)).inc(); response.headers['X-Request-ID']=rid; response.headers['X-Content-Type-Options']='nosniff'; response.headers['X-Frame-Options']='DENY'; response.headers['Referrer-Policy']='no-referrer'; response.headers['Cache-Control']='no-store'; return response
    @api.get('/health')
    def health(): return {'status':'ok','version':'0.1.0'}
    @api.get('/ready')
    def ready(): return {'status':'ready','model':service().name}
    @api.get('/metrics',include_in_schema=False)
    def metrics(): return Response(generate_latest(registry),media_type=CONTENT_TYPE_LATEST)
    @api.get('/model/info')
    def model_info(): return service().report
    @api.get('/v1/overview')
    def overview(): return inv().overview()
    @api.get('/v1/transactions')
    def transactions(q:str=Query('',max_length=80),risk:Literal['all','high','low']='all',page:int=Query(1,ge=1,le=10000),limit:int=Query(25,ge=1,le=100),sort:Literal['risk','recent']='risk'):
        i=inv(); d=i.scored
        if q:
            q=q.upper(); d=d[d.transaction_id.str.contains(q,regex=False)|d.sender_id.str.contains(q,regex=False)|d.receiver_id.str.contains(q,regex=False)]
        if risk=='high': d=d[d.risk_score>=i.threshold]
        if risk=='low': d=d[d.risk_score<i.threshold]
        d=d.sort_values('risk_score' if sort=='risk' else 'timestamp',ascending=False); items=d.iloc[(page-1)*limit:page*limit]
        return {'total':len(d),'page':page,'limit':limit,'items':[transaction(r,i.threshold) for r in items.to_dict('records')]}
    @api.get('/v1/transactions/{tid}')
    def tx(tid:str):
        try: return inv().tx(tid)
        except KeyError: raise HTTPException(404,'Transaction not found') from None
    @api.get('/v1/accounts')
    def accounts(q:str=Query('',max_length=40),page:int=Query(1,ge=1),limit:int=Query(25,ge=1,le=100)):
        i=inv(); ids=sorted((a for a in i.network if q.upper() in a),key=lambda a:(-i.risk.get(a,0.),a)); return {'total':len(ids),'page':page,'limit':limit,'items':[{'account_id':a,'risk_score':i.risk.get(a,0.),'risk_level':'high' if i.risk.get(a,0.)>=i.threshold else 'low','degree':i.network.degree(a)} for a in ids[(page-1)*limit:page*limit]]}
    @api.get('/v1/accounts/{aid}/risk')
    def account(aid:str):
        try: return inv().account(aid)
        except KeyError: raise HTTPException(404,'Account not found') from None
    @api.get('/v1/rings')
    def rings(): return {'items':inv().rings,'evaluation':inv().ring_metrics}
    @api.get('/v1/rings/{rid}')
    def ring(rid:str):
        try: return inv().ring(rid)
        except KeyError: raise HTTPException(404,'Ring not found') from None
    @api.post('/v1/predict/transaction')
    def predict(tx:Transaction):
        try: return service().predict(tx)
        except ValueError as e: raise HTTPException(422,str(e)) from None
    @api.get('/v1/reviews')
    def list_reviews(): return {'items':reviews().list()}
    @api.put('/v1/reviews/{tid}')
    def save_review(tid:str,body:ReviewInput):
        if tid not in inv().byid.index: raise HTTPException(404,'Transaction not found')
        return reviews().set(tid,body.status,body.note)
    dist=Path(__file__).resolve().parents[1]/'frontend'/'dist'
    if dist.is_dir():
        api.mount('/assets',StaticFiles(directory=dist/'assets'),name='assets')
        @api.get('/',include_in_schema=False)
        def index(): return FileResponse(dist/'index.html')
    return api

app=create_app()
