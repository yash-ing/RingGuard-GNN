"""Application configuration and reproducible seeds."""
import logging
import os
import random
from pathlib import Path
import numpy as np
import torch


def workspace() -> Path:
    return Path(os.environ.get("RINGGUARD_WORKSPACE", "data/workspace")).resolve()


def seed_all(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(2)


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
