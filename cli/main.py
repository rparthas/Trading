import argparse
import sys

from data.performance import PortfolioPerformanceCalculator
from data.portfolio import PortfolioAccount

def _print_json(data: dict) -> None:
    import json
    print(json.dumps(data, indent=2, default=str))

def cmd_paper_performance(args: argparse.Namespace) -> int:
    """Generate a portfolio performance report.

    Metrics include initial capital, cash, long/short market value,
    total equity, realized/unrealized P&L, returns (daily, cumulative,
    CAGR, max drawdown), exposures, and transaction/borrowing costs.
    Results can be exported as JSON or CSV and reconciled with the ledger.
    """
    from data.performance import PortfolioPerformanceCalculator

    portfolio = getattr(args, "portfolio", None) or "primary-paper"
    include_historical = bool(getattr(args, "historical", False))

    # Determine output format. --json / --csv take precedence over --format.
    output_format = getattr(args, "format", "text")
    if getattr(args, "json", False):
        output_format = "json"
    elif getattr(args, "csv", False):
        output_format = "csv"

    try:
        calc = PortfolioPerformanceCalculator(portfolio)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: failed to build performance report: {exc}", file=sys.stderr)
        return 1

    if output_format == "json":
        _print_json(calc.to_json(include_historical=include_historical))
        return 0
    if output_format == "csv":
        print(calc.to_csv(include_historical=include_historical))
        return 0

    # Text report
    from data.portfolio import PortfolioAccount
    account = PortfolioAccount(portfolio)
    core = calc.from_account(account)
    recon = calc.reconcile()
    print(f"Portfolio performance report — {portfolio}")
    print(f"  Snapshot date:       {core['snapshot_date']}")
    print(f"  Initial capital:     {core['initial_capital']:.2f}")
    print(f"  Cash:                {core['cash']:.2f}")
    print(f"  Long market value:   {core['long_mv']:.2f}")
    print(f"  Short liability:     {core['short_liability']:.2f}")
    print(f"  Total equity:        {core['total_equity']:.2f}")
    print(f"  Realized P&L:        {core['realized_pnl']:.2f}")
    print(f"  Unrealized P&L:      {core['unrealized_pnl']:.2f}")
    print(f"  Transaction costs:   {core['transaction_costs']:.2f}")
    print(f"  Borrowing costs:     {core['borrowing_costs']:.2f}")
    print(f"  Gross exposure:      {core['gross_exposure']:.2f}")
    print(f"  Net exposure:        {core['net_exposure']:.2f}")
    print(f"  Ledger reconciled:   {recon['reconciled']}")
    if include_historical:
        print(f"  Cumulative returns:  {calc.cumulative_returns():.4f}%")
        print(f"  CAGR:                {calc.cagr():.4f}%")
        dd = calc.max_drawdown()
        print(f"  Max drawdown:        {dd['max_drawdown']:.4f}")
    return 0