# Data contract

Generated `transactions.csv` has one unique synthetic ID per transaction: transaction_id, Unix UTC timestamp, sender_id, receiver_id, amount (positive finite USD), currency, transaction_type (transfer/merchant), channel (mobile/web/atm), device_id, ip_id, merchant_id, location_id, is_fraud (0/1), ring_id (empty for normal), pattern. The label and truth ring/pattern are exclusively evaluation/training targets; never inputs. Account IDs range from ACC_0000 to ACC_1199 in default generation; the last 100 are reserved before training/validation. All identifiers are synthetic. Background events include peer-to-peer and merchant payments; each week injects chain, fan-in, fan-out, pass-through, cycle, shared-device, shared-IP and location motifs. The generator is deterministic for a fixed seed and size; it is not a statistically representative financial simulator.

Feature vector (`features.py`, order is contract):

- Current event: log amount; hour sine/cosine; weekend; merchant/web/ATM flags; location novelty against prior sender history.
- Prior windows: sender out and receiver in counts at 1h/24h, sender count at 7d; log 24h amounts; unique counterparties in 7d; log lifetime average amounts, clipped sender amount deviation, log minutes since most recent incoming transfer (capped at seven days).
- Structural: four prior directed unique degrees, reciprocal prior link, two-hop return paths, distinct other prior device/IP users.

All historical features use timestamp strictly less than the event time. Same-timestamp rows use shared pre-batch state, then update. Graph snapshots include only timestamps strictly less than the week start. The current event supplies edge features but is never a message-passing edge. Normalization fit on training only. No ground-truth ring ID or pattern in input. Additional blueprint feature fields such as account age, location distance, multi-currency and separate account/entity metadata tables are not implemented.
