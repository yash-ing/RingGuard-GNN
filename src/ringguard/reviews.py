"""Persistent local investigation notes; SQLAlchemy supports SQLite and PostgreSQL."""
from datetime import datetime,timezone
from pathlib import Path
import os
from sqlalchemy import create_engine,MetaData,Table,Column,String,Text,DateTime,select,insert,update
from sqlalchemy.exc import IntegrityError


class Reviews:
    def __init__(self,root:Path):
        root.mkdir(parents=True,exist_ok=True); url=os.environ.get('RINGGUARD_DATABASE_URL',f'sqlite:///{(root/"reviews.db").as_posix()}'); self.engine=create_engine(url,pool_pre_ping=True)
        self.metadata=MetaData(); self.table=Table('reviews',self.metadata,Column('transaction_id',String(80),primary_key=True),Column('status',String(20),nullable=False),Column('note',Text,nullable=False),Column('updated_at',DateTime(timezone=True),nullable=False)); self.metadata.create_all(self.engine)

    def list(self):
        with self.engine.connect() as conn: return [dict(r) for r in conn.execute(select(self.table).order_by(self.table.c.updated_at.desc())).mappings()]

    def set(self,tid,status,note):
        values={'transaction_id':tid,'status':status,'note':note,'updated_at':datetime.now(timezone.utc)}
        try:
            with self.engine.begin() as conn:
                if not conn.execute(update(self.table).where(self.table.c.transaction_id==tid).values(**values)).rowcount: conn.execute(insert(self.table).values(**values))
        except IntegrityError:
            with self.engine.begin() as conn: conn.execute(update(self.table).where(self.table.c.transaction_id==tid).values(**values))
        return values
