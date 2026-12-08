from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


_TWO_PLACES = Decimal("0.01")


def _decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return number if number.is_finite() else None


def _rounded(value: Decimal) -> Decimal:
    return value.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def calculate_margin(
    profit,
    revenue,
) -> Decimal | None:
    """Return a profit margin percentage, or None for invalid operands."""
    profit_value = _decimal(profit)
    revenue_value = _decimal(revenue)
    if profit_value is None or revenue_value is None or revenue_value <= 0:
        return None
    return _rounded(profit_value / revenue_value * Decimal("100"))


def calculate_gross_margin(gross_profit, revenue) -> Decimal | None:
    return calculate_margin(gross_profit, revenue)


def calculate_operating_margin(operating_income, revenue) -> Decimal | None:
    return calculate_margin(operating_income, revenue)


def calculate_net_profit_margin(net_income, revenue) -> Decimal | None:
    return calculate_margin(net_income, revenue)


def calculate_absolute_change(start_value, end_value) -> Decimal | None:
    start = _decimal(start_value)
    end = _decimal(end_value)
    if start is None or end is None:
        return None
    return _rounded(end - start)


def calculate_percentage_change(start_value, end_value) -> Decimal | None:
    """Calculate change over the absolute starting value; zero has no rate."""
    start = _decimal(start_value)
    end = _decimal(end_value)
    if start is None or end is None or start == 0:
        return None
    return _rounded((end - start) / abs(start) * Decimal("100"))


def calculate_current_ratio(current_assets, current_liabilities) -> Decimal | None:
    assets = _decimal(current_assets)
    liabilities = _decimal(current_liabilities)
    if assets is None or liabilities is None or liabilities <= 0:
        return None
    return _rounded(assets / liabilities)


def calculate_debt_to_equity(total_debt, shareholders_equity) -> Decimal | None:
    debt = _decimal(total_debt)
    equity = _decimal(shareholders_equity)
    if debt is None or equity is None or equity <= 0:
        return None
    return _rounded(debt / equity)


def calculate_segment_revenue_contribution(
    segment_revenue,
    total_revenue,
) -> Decimal | None:
    return calculate_margin(segment_revenue, total_revenue)


def calculate_quick_ratio(cash, short_term_investments, receivables, current_liabilities):
    assets = sum(
        (value for value in map(_decimal, (cash, short_term_investments, receivables)) if value is not None),
        Decimal("0"),
    )
    liabilities = _decimal(current_liabilities)
    if liabilities is None or liabilities <= 0:
        return None
    return _rounded(assets / liabilities)


def calculate_cash_ratio(cash, short_term_investments, current_liabilities):
    cash_value = _decimal(cash)
    investments = _decimal(short_term_investments)
    liabilities = _decimal(current_liabilities)
    if cash_value is None or investments is None or liabilities is None or liabilities <= 0:
        return None
    return _rounded((cash_value + investments) / liabilities)


def calculate_working_capital(current_assets, current_liabilities):
    assets = _decimal(current_assets)
    liabilities = _decimal(current_liabilities)
    if assets is None or liabilities is None:
        return None
    return _rounded(assets - liabilities)


def calculate_debt_to_assets(total_debt, total_assets):
    debt = _decimal(total_debt)
    assets = _decimal(total_assets)
    if debt is None or assets is None or assets <= 0:
        return None
    return _rounded(debt / assets * Decimal("100"))


def calculate_equity_to_assets(shareholders_equity, total_assets):
    equity = _decimal(shareholders_equity)
    assets = _decimal(total_assets)
    if equity is None or assets is None or assets <= 0:
        return None
    return _rounded(equity / assets * Decimal("100"))


def calculate_net_debt(total_debt, cash):
    debt = _decimal(total_debt)
    cash_value = _decimal(cash)
    if debt is None or cash_value is None:
        return None
    return _rounded(debt - cash_value)


def calculate_interest_coverage(operating_income, interest_expense):
    income = _decimal(operating_income)
    expense = _decimal(interest_expense)
    if income is None or expense is None or expense == 0:
        return None
    return _rounded(income / abs(expense))


def calculate_free_cash_flow(operating_cash_flow, capital_expenditure):
    cash_flow = _decimal(operating_cash_flow)
    expenditure = _decimal(capital_expenditure)
    if cash_flow is None or expenditure is None:
        return None
    return _rounded(cash_flow + expenditure)


def calculate_compound_annual_growth_rate(start_value, end_value, years):
    start = _decimal(start_value)
    end = _decimal(end_value)
    duration = _decimal(years)
    if (
        start is None
        or end is None
        or duration is None
        or start <= 0
        or end <= 0
        or duration <= 0
    ):
        return None
    return _rounded(((end / start) ** (Decimal("1") / duration) - 1) * Decimal("100"))


def calculate_margin_change(start_profit, start_revenue, end_profit, end_revenue):
    start_margin = calculate_margin(start_profit, start_revenue)
    end_margin = calculate_margin(end_profit, end_revenue)
    if start_margin is None or end_margin is None:
        return None
    return _rounded(end_margin - start_margin)


CALCULATION_REGISTRY = {
    "absolute_change": calculate_absolute_change,
    "percentage_change": calculate_percentage_change,
    "year_over_year_growth": calculate_percentage_change,
    "quarter_over_quarter_growth": calculate_percentage_change,
    "compound_annual_growth_rate": calculate_compound_annual_growth_rate,
    "gross_profit_margin": calculate_gross_margin,
    "operating_profit_margin": calculate_operating_margin,
    "net_profit_margin": calculate_net_profit_margin,
    "gross_margin_change": calculate_margin_change,
    "operating_margin_change": calculate_margin_change,
    "net_margin_change": calculate_margin_change,
    "current_ratio": calculate_current_ratio,
    "quick_ratio": calculate_quick_ratio,
    "cash_ratio": calculate_cash_ratio,
    "working_capital": calculate_working_capital,
    "debt_to_equity": calculate_debt_to_equity,
    "debt_to_assets": calculate_debt_to_assets,
    "equity_to_assets": calculate_equity_to_assets,
    "net_debt": calculate_net_debt,
    "interest_coverage": calculate_interest_coverage,
    "free_cash_flow": calculate_free_cash_flow,
    "free_cash_flow_margin": calculate_margin,
    "operating_cash_flow_margin": calculate_margin,
    "segment_revenue_contribution": calculate_segment_revenue_contribution,
    "company_comparison": calculate_absolute_change,
}


CALCULATION_SPECS = {
    "absolute_change": {
        "operands": ["selected_metric"],
        "periods": 2,
        "unit": "reported_unit",
        "description": "Difference between two compatible reporting periods.",
    },
    "percentage_change": {
        "operands": ["selected_metric"],
        "periods": 2,
        "unit": "%",
        "description": "Percentage change between two compatible periods.",
    },
    "year_over_year_growth": {
        "operands": ["selected_metric"],
        "periods": 2,
        "unit": "%",
        "description": "Growth versus the prior year.",
    },
    "quarter_over_quarter_growth": {
        "operands": ["selected_metric"],
        "periods": 2,
        "unit": "%",
        "description": "Growth versus the preceding quarter.",
    },
    "compound_annual_growth_rate": {
        "operands": ["selected_metric"],
        "periods": 2,
        "unit": "%",
        "description": "Annualized growth across at least two years.",
    },
    "gross_profit_margin": {
        "operands": ["gross_profit", "total_revenue"],
        "periods": 1,
        "unit": "%",
        "description": "Gross profit divided by total revenue.",
    },
    "operating_profit_margin": {
        "operands": ["operating_income", "total_revenue"],
        "periods": 1,
        "unit": "%",
        "description": "Operating income divided by total revenue.",
    },
    "net_profit_margin": {
        "operands": ["net_income", "total_revenue"],
        "periods": 1,
        "unit": "%",
        "description": "Net income divided by total revenue.",
    },
    "gross_margin_change": {
        "operands": ["gross_profit", "total_revenue"],
        "periods": 2,
        "unit": "percentage_points",
        "description": "Change in gross profit margin between two periods.",
    },
    "operating_margin_change": {
        "operands": ["operating_income", "total_revenue"],
        "periods": 2,
        "unit": "percentage_points",
        "description": "Change in operating margin between two periods.",
    },
    "net_margin_change": {
        "operands": ["net_income", "total_revenue"],
        "periods": 2,
        "unit": "percentage_points",
        "description": "Change in net margin between two periods.",
    },
    "current_ratio": {
        "operands": ["current_assets", "current_liabilities"],
        "periods": 1,
        "unit": "ratio",
        "description": "Current assets divided by current liabilities.",
    },
    "quick_ratio": {
        "operands": ["cash_and_equivalents", "short_term_investments", "accounts_receivable", "current_liabilities"],
        "periods": 1,
        "unit": "ratio",
        "description": "Cash, short-term investments, and receivables divided by current liabilities.",
    },
    "cash_ratio": {
        "operands": ["cash_and_equivalents", "short_term_investments", "current_liabilities"],
        "periods": 1,
        "unit": "ratio",
        "description": "Cash and short-term investments divided by current liabilities.",
    },
    "working_capital": {
        "operands": ["current_assets", "current_liabilities"],
        "periods": 1,
        "unit": "reported_unit",
        "description": "Current assets less current liabilities.",
    },
    "debt_to_equity": {
        "operands": ["total_debt", "shareholders_equity"],
        "periods": 1,
        "unit": "ratio",
        "description": "Explicitly reported total debt divided by equity.",
    },
    "debt_to_assets": {
        "operands": ["total_debt", "total_assets"],
        "periods": 1,
        "unit": "%",
        "description": "Explicitly reported total debt divided by total assets.",
    },
    "equity_to_assets": {
        "operands": ["shareholders_equity", "total_assets"],
        "periods": 1,
        "unit": "%",
        "description": "Shareholders' equity divided by total assets.",
    },
    "net_debt": {
        "operands": ["total_debt", "cash_and_equivalents"],
        "periods": 1,
        "unit": "reported_unit",
        "description": "Explicitly reported total debt less cash and equivalents.",
    },
    "interest_coverage": {
        "operands": ["operating_income", "interest_expense"],
        "periods": 1,
        "unit": "ratio",
        "description": "Operating income divided by absolute interest expense.",
    },
    "free_cash_flow": {
        "operands": ["operating_cash_flow", "capital_expenditure"],
        "periods": 1,
        "unit": "reported_unit",
        "description": "Operating cash flow plus reported capital expenditure cash flow.",
    },
    "free_cash_flow_margin": {
        "operands": ["operating_cash_flow", "capital_expenditure", "total_revenue"],
        "periods": 1,
        "unit": "%",
        "description": "Free cash flow divided by total revenue.",
    },
    "operating_cash_flow_margin": {
        "operands": ["operating_cash_flow", "total_revenue"],
        "periods": 1,
        "unit": "%",
        "description": "Operating cash flow divided by total revenue.",
    },
    "segment_revenue_contribution": {
        "operands": ["segment_revenue", "total_revenue"],
        "periods": 1,
        "unit": "%",
        "description": "Segment revenue divided by consolidated revenue.",
    },
    "historical_trend": {
        "operands": ["selected_metric"],
        "periods": 1,
        "unit": "reported_unit",
        "description": "Reported values across available periods.",
    },
    "company_comparison": {
        "operands": ["selected_metric"],
        "periods": 1,
        "unit": "reported_unit",
        "description": "Compare companies on the same reporting basis.",
    },
}
