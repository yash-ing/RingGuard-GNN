"""Seeded synthetic events, validated contracts and chronological splits."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DAY = 86400
WEEK = DAY * 7
START = int(datetime(2025, 1, 6, tzinfo=timezone.utc).timestamp())
ACCOUNT_COUNT = 1200
PATTERNS = ('chain', 'fan_in', 'fan_out', 'pass_through', 'cycle', 'shared_device', 'shared_ip', 'location')


class Transaction(BaseModel):
    """Current event only; labels are not part of the inference contract."""
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    transaction_id: str = Field(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9_-]+$')
    timestamp: datetime
    sender_id: str = Field(pattern=r'^ACC_[0-9]{4,8}$')
    receiver_id: str = Field(pattern=r'^ACC_[0-9]{4,8}$')
    amount: float = Field(gt=0, le=1e9)
    currency: Literal['USD'] = 'USD'
    transaction_type: Literal['transfer', 'merchant'] = 'transfer'
    channel: Literal['mobile', 'web', 'atm'] = 'mobile'
    device_id: str = Field(pattern=r'^DEV_[A-Za-z0-9_-]{1,30}$')
    ip_id: str = Field(pattern=r'^IP_[A-Za-z0-9_-]{1,30}$')
    merchant_id: str = Field(default='MER_NONE', pattern=r'^MER_[A-Za-z0-9_-]{1,30}$')
    location_id: str = Field(pattern=r'^LOC_[A-Za-z0-9_-]{1,30}$')

    @field_validator('timestamp')
    @classmethod
    def aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError('Timestamp must include a UTC offset')
        return value.astimezone(timezone.utc)

    @model_validator(mode='after')
    def distinct_accounts(self):
        if self.sender_id == self.receiver_id:
            raise ValueError('Sender and receiver must differ')
        return self

    def event(self) -> dict:
        return self.model_dump() | {'timestamp': int(self.timestamp.timestamp())}


def acc(i: int) -> str:
    return f'ACC_{i:04d}'


def generate(seed: int = 42, n: int = 12000, weeks: int = 18) -> pd.DataFrame:
    """Generate background and independently injected labeled motifs; no label enters features."""
    if n < 1000 or weeks < 10:
        raise ValueError('Use at least 1000 background events and 10 weeks')
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    test_start = int(weeks * .78) * WEEK

    def add(t: int, s: int, r: int, amount: float, *, ring='', pattern='', device=None, ip=None, location=None, merchant=False):
        rows.append(dict(timestamp=START + int(t), sender_id=acc(s), receiver_id=acc(r), amount=round(float(amount), 2),
                         currency='USD', transaction_type='merchant' if merchant else 'transfer',
                         channel=str(rng.choice(['mobile','web','atm'], p=[.65,.30,.05])),
                         device_id=device or f'DEV_{s:04d}', ip_id=ip or f'IP_{s//3:04d}',
                         merchant_id=f'MER_{r:04d}' if merchant else 'MER_NONE', location_id=location or f'LOC_{s%12:02d}',
                         is_fraud=int(bool(ring)), ring_id=ring, pattern=pattern or 'normal'))

    # Accounts 1100..1199 are reserved before generation for unseen-node evaluation.
    for t in rng.integers(0, weeks * WEEK, n):
        limit = ACCOUNT_COUNT if t >= test_start else 1100
        s, r = rng.choice(limit, 2, replace=False)
        merchant = bool(rng.random() < .3)
        add(t, int(s), int(r), max(1, rng.lognormal(4.7, 1.25)), merchant=merchant,
            device=f'DEV_{int(s):04d}' if rng.random() < .96 else f'DEV_{int(rng.integers(0,limit)):04d}')
    for w in range(weeks):
        for j, kind in enumerate(PATTERNS):
            # Disjoint members within each week; some genuinely unseen accounts in test.
            pool = np.arange(1100,1200) if w >= int(weeks*.78) and j % 3 == 0 else np.arange(100,1100)
            members = rng.choice(pool, 6, replace=False).tolist()
            rid = f'TRUTH_{w:02d}_{j:02d}'
            t = w * WEEK + int(rng.integers(DAY, 5*DAY))
            a,b,c,d,e,f = members
            edges = {'chain': [(a,b),(b,c),(c,d),(d,e),(e,f)],
                     'fan_in': [(x,f) for x in members[:-1]],
                     'fan_out': [(a,x) for x in members[1:]],
                     'pass_through': [(a,b),(b,c),(d,b),(b,e),(f,b)],
                     'cycle': list(zip(members,members[1:]+members[:1])),
                     'shared_device': [(a,b),(c,d),(e,f),(b,c),(d,e)],
                     'shared_ip': [(a,b),(c,d),(e,f),(b,c),(d,e)],
                     'location': [(a,b),(b,c),(c,d),(d,e),(e,f)]}[kind]
            # Deliberately overlapping normal/fraud amount distributions.
            base = max(15, rng.lognormal(5.2,1.0))
            for k,(s,r) in enumerate(edges):
                add(t+k*int(rng.integers(40,240)),s,r,base*rng.uniform(.85,1.15),ring=rid,pattern=kind,
                    device=f'DEV_SHARED_{w}_{j}' if kind=='shared_device' else None,
                    ip=f'IP_SHARED_{w}_{j}' if kind=='shared_ip' else None,
                    location=f'LOC_{(s+5)%12:02d}' if kind=='location' else None)
    df = pd.DataFrame(rows).sort_values('timestamp',kind='stable').reset_index(drop=True)
    df.insert(0,'transaction_id',[f'TXN_{i:06d}' for i in range(len(df))])
    return validate(df)


def validate(df: pd.DataFrame) -> pd.DataFrame:
    required = set(Transaction.model_fields) | {'is_fraud','ring_id','pattern'}
    if not required.issubset(df.columns) or df.empty:
        raise ValueError('Missing columns or empty dataset')
    if df[list(required)].isna().any().any() or df.transaction_id.duplicated().any():
        raise ValueError('Missing values or duplicate transaction IDs')
    if not df.is_fraud.isin([0,1]).all() or not (df.is_fraud.eq(1)==df.ring_id.ne('')).all():
        raise ValueError('Invalid ground-truth labels')
    for row in df.to_dict('records'):
        payload = {k:row[k] for k in Transaction.model_fields}
        payload['timestamp'] = datetime.fromtimestamp(int(payload['timestamp']),timezone.utc)
        Transaction.model_validate(payload)
    return df.sort_values('timestamp',kind='stable').reset_index(drop=True)


def temporal_split(df: pd.DataFrame, weeks: int = 18) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    t = df.timestamp.to_numpy()
    train_end = START + int(weeks*.60)*WEEK
    val_end = START + int(weeks*.78)*WEEK
    return t<train_end, (t>=train_end)&(t<val_end), t>=val_end


def save_table(df: pd.DataFrame, path: Path) -> None:
    """CSV always available; Parquet additionally emitted when installed."""
    df.to_csv(path.with_suffix('.csv'),index=False)
    try:
        df.to_parquet(path.with_suffix('.parquet'),index=False)
    except ImportError:
        pass


def read_table(path: Path) -> pd.DataFrame:
    return pd.read_csv(path.with_suffix('.csv'),keep_default_na=False)
