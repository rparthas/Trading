# **Trading Algorithm Research & Red-Team Platform**

Architecture finalized
CLI-first
Paper trading only

The finalized architecture will use:

| Decision            | Final choice                          |
| ------------------- | ------------------------------------- |
| Initial capital     | ₹5,00,000                             |
| Universe            | NIFTY 100                             |
| Trading directions  | Long and short                        |
| Trading timeframe   | Daily EOD                             |
| Interface           | Python CLI                            |
| Execution           | Automated paper trading               |
| Short-selling model | Synthetic short positions             |
| Database            | SQLite                                |
| Scheduler           | macOS launchd                         |
| Experiments         | Isolated experimental portfolios      |
| Strategy changes    | Explicitly versioned, never automatic |

The product boundary is important: this is a research simulator, not a brokerage execution system. Long and short signals can both be evaluated, but short positions are initially synthetic. The simulator must not imply that every simulated short is executable in the Indian cash market.

## **1. Final architecture**

**Daily EOD scheduler / Manual CLI**

**Trading Orchestrator**

Data validation → Position refresh → Pending fills → Scan → Orders → Reporting

**Strategy Engine**

Long/short signals, indicators, patterns, qualification

**Portfolio Engine**

Capital, exposure, risk, synthetic execution

**SQLite — Persistent State**

Main paper portfolio + independent experiment portfolios + audit trail

**Research & Red-Team Layer**

Walk-forward tests, regime analysis, performance attribution, adversarial scenarios

**Architectural constraint:** The existing Python strategy and data modules remain the starting point. We should not introduce Rust, Tauri, FastAPI, or a new UI as part of this initiative.

The existing Streamlit interface can remain temporarily for historical comparison, but the CLI becomes the authoritative operational entry point.

## **2. GitHub issue backlog**

All implementation issues have been created as GitHub issues under the repository. Issues are organized into six epics and five milestones:

### Recommended labels

- `epic:foundation` — CLI and research platform foundation
- `epic:paper-trading` — Paper trading and portfolio simulation
- `epic:automation` — EOD automation and operational reliability
- `epic:analytics` — Portfolio and strategy analytics
- `epic:red-team` — Red-team and experimental research
- `epic:reliability` — Operational quality and research reporting

### Milestones

| Milestone                    | Issues | Exit condition                           |
| ---------------------------- | ------ | ---------------------------------------- |
| M1: Paper Trading Foundation | 1–8    | Correctly simulate long and short trades |
| M2: EOD Automation           | 9–12   | Reliable unattended daily execution      |
| M3: Performance Analytics    | 13–15  | Complete performance attribution         |
| M4: Red-Team Research        | 16–21  | Reproducible isolated experiments        |
| M5: Research Reliability     | 22–25  | Auditable, continuously evaluated system |

### Issue overview

- **Issue 0:** Remove Streamlit UI and Retire the Legacy Dashboard (epic:foundation, P0)
- **Issues 1–8:** Foundation (epic:foundation, epic:paper-trading)
- **Issues 9–12:** Automation (epic:automation)
- **Issues 13–15:** Analytics (epic:analytics)
- **Issues 16–21:** Red-Team Research (epic:red-team)
- **Issues 22–25:** Reliability (epic:reliability)

Each issue includes scope, implementation guidance, dependencies, and testable acceptance criteria. See the GitHub repository for full details.

## **3. Definition of done — project-wide engineering requirements**

| Area            | Requirement                                                 |
| --------------- | ----------------------------------------------------------- |
| Testing         | Unit, integration and regression tests                      |
| Determinism     | Identical data and configuration produce identical results  |
| Accounting      | Ledger reconciliation after every state transition          |
| Auditability    | Every signal, order, fill and exit is traceable             |
| Reproducibility | Every run records data, configuration and strategy versions |
| Safety          | No real brokerage integration                               |
| Reliability     | Safe retries and interrupted-run recovery                   |
| Research        | Experiments cannot mutate primary portfolio                 |
| Observability   | Structured logs and machine-readable reports                |

