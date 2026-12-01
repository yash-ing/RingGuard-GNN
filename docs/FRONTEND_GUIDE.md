# RingGuard-GNN frontend guide

This guide explains the React investigation console as it is implemented in this repository: how to navigate it, what each visible control does, which API supplies the data, and whether an action changes persistent state.

> **Use limitation:** The app displays generated synthetic transactions and research-model outputs. A risk score or heuristic group is not proof of fraud or wrongdoing and is not an AML/compliance decision. The app is designed for local single-user research, not public deployment.

## 1. How the frontend is built

The UI is a small React/TypeScript application:

- `frontend/src/main.tsx` contains hash routing, typed API calls, page components, event handlers, and the interactive SVG network.
- `frontend/src/types.ts` describes API response shapes used by the UI.
- `frontend/src/styles.css` provides layout, responsive behavior, and visual states.
- `frontend/index.html` is the Vite entry page; the production build is served by FastAPI from `frontend/dist` when that directory exists.

Navigation uses URL hashes, such as `#/overview`, `#/transactions`, or `#/accounts/ACC_0001`. It does not use a routing package. The app fetches JSON from the same origin using browser `fetch`; during local development, Vite proxies API requests to FastAPI. It does not store a logged-in user or an API token.

When a route changes, the app clears route-specific data and starts a new request. It guards against an older request overwriting newer route data. While waiting it shows a loading state; if the request fails it shows an error with **Retry** and **Return to overview**. Successful empty lists show a page-specific empty message.

### Data and persistence at a glance

| UI view/action | Data source | Does it save anything? |
|---|---|---|
| Overview, transaction list/details, account directory/profiles, ring explorer/details | FastAPI investigation endpoints, backed by generated CSV tables, selected-model test scores, report metadata, and retrospective graph/feature calculations. | No. These screens are read-only. |
| Model lab | `GET /model/info`, backed by the local `metrics.json` report written during training. | No. The screen does not retrain models or change the selected model. |
| Review queue | `GET /v1/reviews`, backed by SQLAlchemy `reviews` table (SQLite by default). | Reading is read-only. Editing occurs on a transaction detail page and persists when **Save review** succeeds. |
| Score transaction | `GET /model/info` for form context, then `POST /v1/predict/transaction` for a score. Historical synthetic rows, local model artifacts, and the training scaler supply context. | No. A new prediction returns `persisted: false`; it is not inserted into the transaction table or review database. |

The data source and API contracts are described in [API.md](./API.md), [DATABASE.md](./DATABASE.md), and [DATA-CONTRACT.md](./DATA-CONTRACT.md).

## 2. Global navigation and shared controls

### Sidebar

The brand/logo and each navigation item are hash links:

1. **Overview** → `#/overview`
2. **Transactions** → `#/transactions`
3. **Accounts** → `#/accounts`
4. **Ring explorer** → `#/rings`
5. **Review queue** → `#/reviews`
6. **Model lab** → `#/models`
7. **Score transaction** → `#/predict`

The active section is highlighted. The **API reference** link opens `/docs` in a new browser tab, which is FastAPI's generated Swagger UI. “Research workspace”, “Synthetic dataset”, “LOCAL RESEARCH”, the `RG` avatar, and “Research mode” are labels, not account/session controls; there is no sign-in or user profile feature.

On narrow screens the sidebar is collapsed. Click the top-left **Open navigation** menu button to reveal it; click the dark scrim outside the sidebar (the button is announced as **Close navigation**) or choose a destination to dismiss it.

### Top bar

- **Refresh current page** re-runs the request for the active route. It does not regenerate the dataset or retrain a model.
- The breadcrumb identifies the current section.
- The current page footer reiterates that the data are synthetic and the app is not an AML compliance decision system.

### Common table and link behavior

- Transaction IDs open transaction detail. Account IDs in transaction tables open the corresponding account profile.
- Where a page shows a group ID, it links to ring detail; ring members link to account profiles.
- “Risk” colors and high/low labels compare a score with the selected model's saved threshold. They are model UI categories, not factual findings.
- Dates are rendered in UTC. Amounts are formatted as USD.

## 3. Page-by-page walkthrough

### 3.1 Overview — `#/overview`

**What you see:** KPI cards for scored test transactions, alerts, high-risk accounts, and detected groups; a daily volume/alert timeline; a score histogram; selected model and test AP; and a short priority-alert table.

**Click-by-click:**

1. Choose **Overview** in the sidebar (or click the brand). The page loads `GET /v1/overview`.
2. Hover a point on **Activity over time** to see a tooltip with the day, transaction count, and alert count. The volume and alert series use independent scales, each labelled with its own maximum. This chart is display-only; it is not a date filter.
3. Read **Score distribution** as counts by score band. It is also display-only and does not change the ledger.
4. Click **Review transactions** or **All transactions** to open the transaction ledger.
5. Click **Compare models** to open the Model lab.
6. Click a transaction ID or account ID in **Priority alerts** to open that detail page/profile.

**Where the numbers come from:** The overview is calculated from held-out scored transactions plus the local evaluation report. “High-risk accounts” counts accounts whose maximum held-out incident score reaches the model threshold. “Detected groups” counts heuristic connected alert communities. The displayed AP is held-out test average precision, not a claim about real transaction performance.

### 3.2 Transactions — `#/transactions`

**What you see:** A paginated ledger of scored test-period transactions, including transaction ID, sender → receiver, amount, UTC time, and risk signal.

**Search, filters, and sort:**

1. Type an ID fragment in **Search transaction or account…**. The query checks transaction ID, sender ID, and receiver ID using a case-insensitive substring match.
2. Click **Search** or press Enter to submit the text query. The page resets to page 1.
3. Choose **All risk levels**, **High risk**, or **Low risk**. Changing this selector fetches immediately and uses the selected model's saved threshold.
4. Choose **Highest risk** or **Most recent**. Changing the sort fetches immediately. These are the only transaction-list sort choices.
5. Use **Previous** and **Next** to page through results. The UI requests 20 rows per page and disables a button when that direction is unavailable.
6. Click a transaction ID to inspect it. Click either account ID in the “From → To” column to open that account profile.

The list comes from `GET /v1/transactions`; filtering and sorting are performed by the API over scored test events. It does not expose a user-configurable threshold, date range, amount filter, or export button.

### 3.3 Transaction detail — `#/transactions/{transaction_id}`

**What you see:** The event's time, selected-model score and risk band, amount, sender/receiver, historical network, heuristic evidence, review form, metadata, and prior related activity.

**Click-by-click:**

1. Open a row from the transaction ledger or priority-alert table. The app loads `GET /v1/transactions/{tid}` and `GET /v1/reviews`; if no review exists yet it initializes an unsaved form with status `open` and an empty note.
2. Click **← Transactions** to return to the ledger.
3. Click **Sender profile** or **Receiver profile** to open the account page. Click a listed ring ID to open that group.
4. Use the **Historical network** controls described in [Graph interactions](#4-graph-interactions).
5. In **Review decision**, choose one of `Open`, `Reviewing`, `Resolved`, or `Dismissed`. Type or edit a note (maximum 2,000 characters).
6. Click **Save review**. While saving, the button reads **Saving…** and is disabled. On success, the page displays “Review saved to the investigation log.” The app sends `PUT /v1/reviews/{tid}` with the status and note. This upserts the row in the local SQLAlchemy-backed review table. Errors appear in the same status area; they are not reported as a successful save.
7. Click a linked transaction or account in **Prior related activity** to continue investigation.

The detail data are supplied by the investigation service from the generated table, saved test scores, saved threshold, and historical feature table. The graph is a bounded retrospective context around the event, showing the focal transfer with strictly prior related events; it is not a production real-time graph. Evidence strings are deterministic indicators, not causal explanations of the model. The event metadata panel lists device, IP, location, merchant, and channel.

### 3.4 Accounts — `#/accounts`

**What you see:** A directory with account ID, number of connected accounts, and maximum incident risk.

**Click-by-click:**

1. Choose **Accounts** in the sidebar. The app calls `GET /v1/accounts` with page, page size, and the current search term.
2. Type an account ID or fragment in **Search account ID…**.
3. Click **Search** or press Enter; the directory filters account IDs by substring and returns to page 1.
4. Use **Previous** and **Next** to page. The current UI page size is 20.
5. Click an account ID to open its profile.

The API sorts accounts by maximum incident risk (then ID) and reports graph degree. There is no separate sort or risk filter on this screen.

### 3.5 Account profile — `#/accounts/{account_id}`

**What you see:** The account's risk signal, inbound/outbound event counts and amounts, one-hop and two-hop neighbor counts, a recent retrospective network, connected entity IDs, associated groups, and transaction history.

**Click-by-click:**

1. Open an account from the directory or a transaction page. The app loads `GET /v1/accounts/{aid}/risk`.
2. Click **← Accounts** to return to the directory.
3. Use the network zoom, labels, node selection, and **Open account** action as described below.
4. Click a detected group ID in **Connected entities** to open ring detail.
5. Click transaction IDs and account IDs in **Transaction history** to continue navigating.

The account “risk” is explicitly a retrospective maximum of the held-out transaction scores incident to the account, not a separately trained or calibrated account probability. The history/network includes retrospective events, including context that may not itself have a test score. The directory's connected-account count is graph degree; the profile's inbound/outbound counts are transaction counts.

### 3.6 Ring explorer — `#/rings`

**What you see:** Counts and synthetic evaluation summaries, followed by ranked heuristic suspicious-community cards. Cards show group ID, heuristic score, member/alert counts, total amount, and detected motif tags.

**Click-by-click:**

1. Choose **Ring explorer** in the sidebar. The app calls `GET /v1/rings`.
2. Read **Synthetic ring recall** and **Synthetic member recovery** as evaluation measures against generator labels. Ring recall uses a Jaccard overlap criterion of at least 0.30; these are synthetic evaluation metrics, not real-world discovery accuracy.
3. Click **Investigate group** (or anywhere on a group card) to open ring detail.

The cards are already ranked by a heuristic composite score. The page has no search, filter, sort, or threshold control. A group can be absent because no qualifying component was found at the current model threshold. Shared entities and motif tags are contextual signals, not evidence that members committed wrongdoing.

### 3.7 Ring detail — `#/rings/{ring_id}`

**What you see:** Time range, heuristic group score, member/alert counts, total synthetic USD alert amount, mean transaction risk, directed money-flow graph, structural evidence, member accounts, and alert transactions.

**Click-by-click:**

1. Open a card from the Ring explorer. The app calls `GET /v1/rings/{rid}`.
2. Click **← Ring explorer** to return.
3. Interact with the network using the graph controls below.
4. Click a member account to open its profile.
5. Click an ID in **Group transactions** to open its transaction detail; account IDs in the table also link to profiles.

The graph and table are built from scored alert transactions assigned to the detected group. The structural evidence (motifs, shared devices/IPs, and directed density) is heuristic. The group's displayed risk score is a composite, not a probability.

### 3.8 Review queue — `#/reviews`

**What you see:** Saved transaction review records ordered by update time, with status, note, and timestamp.

**Click-by-click:**

1. Choose **Review queue** in the sidebar. The app loads `GET /v1/reviews`.
2. Click a transaction ID to open the transaction detail and edit its review.
3. If the queue is empty, choose **Browse transactions** to find an event.

This page is read-only: it has no inline status selector, note editor, delete action, or filter. Review changes are made and saved on transaction detail. Records are persisted in the configured SQLAlchemy database (SQLite by default), not in the generated transaction CSV.

### 3.9 Model lab — `#/models`

**What you see:** Train/validation/test counts, a test average-precision bar chart, a comparison table, weekly walk-forward results, and dataset/run metadata.

**Click-by-click:**

1. Choose **Model lab** in the sidebar or click **Compare models** from Overview. The app loads `GET /model/info`.
2. Compare models on the same held-out test period. The table includes validation AP, test AP, ROC AUC, F1, recall at 5%, Brier score, unseen-account AP, and training time.
3. Inspect weekly AP values. The graph history advances by week while model weights stay fixed.
4. Read the selected model's “Serving” marker and the dataset hash/seed/tracking state.

The screen has no retrain, model-selection, parameter, or export control. Candidate selection happened during training using validation average precision; the test metrics are reported afterward. AP here is the project's average-precision convention for “PR-AUC.” Validation is reused for calibration/threshold/model selection and may be optimistic. A winning number on one synthetic test split does not establish real-world usefulness or GNN superiority.

### 3.10 Score transaction — `#/predict`

**What you see:** A form for a new synthetic event and a result panel.

**Form fields:** `transaction_id`, `timestamp`, `sender_id`, `receiver_id`, `amount`, `device_id`, `ip_id`, `location_id`, `merchant_id`, `channel`, and `transaction_type`. Currency is sent as `USD` automatically. The channel selector offers `mobile`, `web`, and `atm`; transaction type offers `transfer` and `merchant`. Example values are prefilled, but they are examples, not guarantees of validity for every workspace/configuration.

**Click-by-click:**

1. Choose **Score transaction** in the sidebar. The page loads `GET /model/info` for the serving-model label and validation cutoff.
2. Enter a unique event ID, a timestamp with a UTC offset at or after the reported validation cutoff, distinct account IDs, a positive finite amount no greater than the API's maximum, and IDs matching the API's expected patterns.
3. Select a channel and transaction type.
4. Click **Run risk inference**. The button changes to **Scoring…** while `POST /v1/predict/transaction` runs. The browser sends the form as JSON and converts amount to a number.
5. On success, read score, high/low threshold category, model version, count of historical events, heuristic reasons, and threshold. The result explicitly says the event was not persisted.
6. If validation or model scoring fails, the error is displayed on the form. Common causes include missing/invalid IDs, missing timezone offset, same sender and receiver, invalid amount, reused transaction ID, or timestamp before the validation cutoff.

This feature scores a one-off request against locally loaded artifacts and the generated history strictly earlier than its timestamp. It does not add the request to history, save it to the review queue, or update model weights. See [API.md](./API.md) for the full input restrictions. Do not treat a high score—even one displayed as 100% after rounding—as certainty.

## 4. Graph interactions

The graph control is the same React `Network` component on transaction detail, account profile, and ring detail.

- **Zoom out (−):** decreases displayed scale by 0.2, down to 0.6.
- **Percentage/reset button:** shows the current zoom percentage; click it to reset zoom to 100%.
- **Zoom in (+):** increases displayed scale by 0.2, up to 2.0.
- **Hide labels / Show labels:** toggles account ID suffix labels next to nodes.
- **Select a node:** click a circle, or focus it and press Enter/Space. The selected node is highlighted; unrelated edges are dimmed. A footer shows the selected account.
- **Open account:** click the footer link to navigate to the selected account profile. When no node has been selected, the focused node supplied by the current page is used.
- **Hover a node or edge:** browser SVG title text shows the node's ID/score or the directed source → target and amount.

Nodes are arranged by a deterministic radial layout, with the supplied focus (or highest-risk node) in the center. Node color compares its incident risk score to the graph threshold; edge color compares an edge's transaction score to that threshold. Graphs are SVG summaries, not a geographic or force-directed layout.

**Limitations:** There is no drag/pan, edge selection, edge click-through, multi-select, graph search, graph export, or dynamic graph filtering. Clicking a node does not open its profile automatically; use **Open account**. Transaction graph context is a bounded historical context plus focal transfer; account and ring graphs are retrospective. Ring graphs contain that group's scored alert edges. The graph's risk coloring is not a ground-truth label.

## 5. Error and empty states

- Every data-backed route displays a loading message while its request is pending.
- A failed load shows **Could not load this view**, the API error, **Retry**, and **Return to overview**.
- Empty transaction/account lists and empty ring results show explanatory empty-state messages.
- An empty review queue has a **Browse transactions** link.
- Review-save and prediction errors are shown near their forms; a failed action does not become a success-shaped result.
- API validation is authoritative. The browser form only applies basic required/number controls on prediction and a character limit on review note; it does not duplicate every Pydantic pattern/time check.

## 6. Important boundaries

Implemented: React hash navigation, API-backed views, transaction/account/group links, query/filter/sort/pagination on the stated lists, accessible node selection, zoom/label toggles, review upsert, and transient online scoring.

Not implemented: login, user/role management, public deployment protections, queue filters, custom model thresholds, model retraining from the UI, data upload, review deletion/audit history, real-time streaming, alert enforcement, or persistent prediction history. The local API is unauthenticated; keep it on loopback and follow [SECURITY.md](./SECURITY.md). The UI's synthetic risk output is a research signal only, not proof of real fraud.

For end-to-end testing suggestions and environment-specific verification limitations, see [TESTING.md](./TESTING.md) and [TEST-REPORT.md](./TEST-REPORT.md).