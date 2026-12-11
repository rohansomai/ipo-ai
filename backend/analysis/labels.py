"""Row-label rules: which printed line is which calc.py item. Data, kept apart from the parser.

Labels are matched after clean_label(): lower-case, list markers such as '(i)' and note references removed.
Per statement the first rule that matches a label wins. For single-value metrics the rule with the lowest
`priority` number among all matching lines wins; `accumulate` rules add every matching line up in calc.py
(the metric ends in _part). `sign` flips a printed figure, e.g. cash paid for capex is printed in brackets.

Corporate (Ind AS) layouts only. Banks, NBFCs and insurers print different statements and need their own rules.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    metric: str
    pattern: re.Pattern
    priority: int = 1
    accumulate: bool = False
    sign: int = 1


def R(metric, pattern, priority=1, accumulate=False, sign=1):
    return Rule(metric, re.compile(pattern), priority, accumulate, sign)


PL = [
    R("revenue", r"^(total )?revenue from operations"),
    R("other_income", r"^other income$"),
    R("total_income", r"^total income"),
    # singular and plural ("Cost of material consumed", "Cost of raw material and components consumed") and the bracketed
    # "(Increase)/ decrease in inventories" all count; missing the first one made cost of goods negative (Phase 7a)
    R("cogs_part", r"^(cost of (raw )?(materials?|goods|stores|food|components?)|purchases? of (stock|traded|goods|raw)|"
                   r"changes? in inventories|direct (expenses|costs)|\(?(increase|decrease)\)?.* in inventories)", accumulate=True),
    R("employee_cost", r"^employee benefits? expense"),
    R("finance_cost", r"^(finance|financial) (costs?|charges)"),
    # "amortisation" and "amortization", "Depreciation / Amortization", and a bare "Depreciation" (Phase 7c: five issues missed it)
    R("depreciation", r"^depreciation(,? and| ?/) ?amorti[sz]", priority=1),
    R("depreciation", r"^depreciation( expenses?)?$", priority=2),
    R("other_expenses", r"^other expenses$"),
    R("total_expenses", r"^total expenses"),
    # profit before the one-off line: EBITDA is built from this, so a one-off gain or loss (Integris, June 2025 quarter: exceptional gain 2,362.18 million) does not move it
    R("pbt_pre", r"^(restated )?(profit|\(loss\)|loss)[\w/() ]* before (exceptional items? (and|&) tax|tax (and|&) exceptional items?)(?!.*share of)"),
    R("pbt", r"^(restated )?(profit|\(loss\)|loss)[\w/() ]* before tax(?!.*exceptional)", priority=1),
    R("pbt", r"^(restated )?(profit|loss)[\w/() ]* before (exceptional items and )?tax", priority=2),
    R("tax", r"^total (income )?tax expenses?", priority=1),
    R("tax", r"^tax expenses?$", priority=2),
    R("current_tax", r"^current tax"),
    R("deferred_tax", r"^deferred tax(?!.* on above)"),
    R("pat", r"^(restated )?profit(/\(loss\))? for the (period|year)(?!.*attributable)", priority=1),
    R("pat", r"^(restated )?(profit|loss)[\w/() ]* for the (period|year)(?!.*attributable)", priority=2),
    R("pat", r"^(restated )?(net )?profit after tax$", priority=3),
    R("pat", r"^(restated )?(net )?profit\s*/?\s*\(loss\)\s*after tax(?: \([ivx+\- ]+\))?$", priority=3),   # "(vii) Restated Profit / (Loss) after Tax (v - vi)"
    R("eps_diluted", r"^diluted"),
]

BS = [
    R("receivables", r"^trade receivables"),
    R("inventory", r"^inventories$"),
    R("payables_part", r"^(total outstanding dues|trade payables? ?(-|:)? ?total)", accumulate=True),
    R("payables", r"^trade payables$", priority=2),
    R("total_assets", r"^total assets"),
    R("current_assets", r"^total current assets"),
    R("net_ppe", r"^property, plant and equipments?"),
    R("cwip", r"^capital work.in.progress"),
    R("net_worth", r"^total equity$"),
    R("net_worth", r"^total shareholders?'?s?'? (funds?|equity)$", priority=2),
    R("cash", r"^cash and cash equivalents"),
    R("total_debt_part", r"^((long|short)[- ]term )?borrowings", accumulate=True),
    R("lease_liabilities_part", r"^lease liabilities", accumulate=True),
]

CF = [
    R("cfo", r"^net cash (flows? )?(generated from|from|used in|\(used in\)|provided by|generated|flow)?.*operating activities"),
    R("capex_part", r"^(purchase|payments?|acquisition)s? (of|for) (property, plant|tangible|fixed assets|capital expenditure|"
                    r"intangible|capital work)|^capital expenditure on", accumulate=True, sign=-1),
    R("dividends_paid", r"^dividends? paid", sign=-1),
    R("interest_paid", r"^interest (paid|and finance charges paid)", sign=-1),
]

RULES = {"pl": PL, "bs": BS, "cf": CF}
