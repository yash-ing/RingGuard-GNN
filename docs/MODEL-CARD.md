# Model card — RingGuard reference release

**Intended use:** educational synthetic research and human exploration of graph risk signals. **Not intended:** deployment for credit, AML reporting, legal conclusions, account blocking, real customer profiling, or automated adverse decisions. No real transaction data used.

**Data:** 12,738 generated USD events, 1,200 accounts, seed 42, 18 weeks. 7,171 train; 2,810 validation; 2,757 test. Test labels isolated from fitting. Reference model selection: `temporal` (time-decayed weekly GraphSAGE-style encoder). Validation AP 0.8092; test AP 0.7557. LightGBM+graph test AP 0.7584. Model comparison does not prove graph superiority. See `reports/reference-metrics.json` for complete metrics including inductive results.

**Risk score:** calibrated synthetic transaction score; high-risk classification uses validation F1 threshold. Account score is maximum incident test transaction risk, not a separately trained account probability. Ring score is a heuristic composite, not probability. Reasons are deterministic historical indicators, not causal model attribution. Some predictions round to 100%; this does not imply certainty.

**Limitations:** generated motifs may be easier than actual laundering patterns; no demographic fairness, independent external validation, robustness to adversarial behavior, privacy analysis or operational validation. Weekly snapshots trade freshness for compute. No SHAP, GNNExplainer, entity-type ablation, or production model promotion gate in this release. Never import untrusted model artifacts; regenerate locally.
