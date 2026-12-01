"""CLI for reproducible training and serving."""
import argparse
import json
from pathlib import Path
from .settings import workspace,configure_logging


def main():
    p=argparse.ArgumentParser(prog='ringguard'); sub=p.add_subparsers(dest='command',required=True)
    prep=sub.add_parser('prepare',help='Generate data, train all models, and evaluate'); prep.add_argument('--config',type=Path); prep.add_argument('--seed',type=int); prep.add_argument('--events',type=int); prep.add_argument('--weeks',type=int); prep.add_argument('--epochs',type=int); prep.add_argument('--mlflow',action='store_true'); sub.add_parser('report',help='Read measured evaluation report')
    args=p.parse_args(); configure_logging()
    if args.command=='prepare':
        from .training import prepare
        cfg={'seed':42,'events':12000,'weeks':18,'epochs':8,'track':False}
        if args.config:
            loaded=json.loads(args.config.read_text()); unknown=set(loaded)-set(cfg)
            if unknown: p.error('Unknown config keys: '+', '.join(sorted(unknown)))
            cfg.update(loaded)
        for key in ('seed','events','weeks','epochs'):
            if getattr(args,key) is not None: cfg[key]=getattr(args,key)
        if args.mlflow: cfg['track']=True
        if not 1 <= cfg['epochs'] <= 500: p.error('epochs must be between 1 and 500')
        print(json.dumps(prepare(workspace(),cfg['seed'],cfg['events'],cfg['weeks'],cfg['epochs'],cfg['track']),indent=2))
    elif args.command=='report': print((workspace()/'metrics.json').read_text())

if __name__=='__main__': main()
