"""Daily expense tracking, income, monthly budget and summaries (for charts)."""
import time
from datetime import datetime

from .. import database as db


def add(amount: float, kind: str = "expense", category: str = "other", note: str = "", spent_at: float = None):
    if amount <= 0:
        raise ValueError("পরিমাণ শূন্যের বেশি হতে হবে")
    if kind not in ("expense", "income"):
        raise ValueError("kind must be expense or income")
    return db.execute("INSERT INTO expenses(kind,amount,category,note,spent_at,created_at) VALUES(?,?,?,?,?,?)",
                      (kind, float(amount), category.strip().lower() or "other", note, spent_at or time.time(),
                       time.time()))


def delete(eid: int):
    db.execute("DELETE FROM expenses WHERE id=?", (eid,))


def month_range(month: str = None):
    month = month or datetime.now().strftime("%Y-%m")
    y, m = map(int, month.split("-"))
    start = datetime(y, m, 1).timestamp()
    end = datetime(y + (m == 12), (m % 12) + 1, 1).timestamp()
    return month, start, end


def list_month(month: str = None):
    month, s, e = month_range(month)
    return db.query("SELECT * FROM expenses WHERE spent_at>=? AND spent_at<? ORDER BY spent_at DESC", (s, e))


def set_budget(month: str, amount: float):
    db.execute("INSERT INTO budgets(month,amount) VALUES(?,?) ON CONFLICT(month) DO UPDATE SET amount=excluded.amount",
               (month, float(amount)))


def summary(month: str = None):
    month, s, e = month_range(month)
    rows = list_month(month)
    income = sum(r["amount"] for r in rows if r["kind"] == "income")
    expense = sum(r["amount"] for r in rows if r["kind"] == "expense")
    by_cat = {}
    by_day = {}
    for r in rows:
        if r["kind"] != "expense":
            continue
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + r["amount"]
        d = datetime.fromtimestamp(r["spent_at"]).strftime("%d")
        by_day[d] = by_day.get(d, 0) + r["amount"]
    b = db.query_one("SELECT amount FROM budgets WHERE month=?", (month,))
    budget = b["amount"] if b else None
    alert = None
    if budget:
        used = expense / budget * 100
        if used >= 100:
            alert = f"বাজেট শেষ! ({used:.0f}% খরচ হয়েছে)"
        elif used >= 80:
            alert = f"সতর্কতা: বাজেটের {used:.0f}% খরচ হয়ে গেছে"
    return {"month": month, "income": round(income, 2), "expense": round(expense, 2),
            "balance": round(income - expense, 2), "budget": budget,
            "budget_left": round(budget - expense, 2) if budget else None, "alert": alert,
            "by_category": dict(sorted(by_cat.items(), key=lambda x: -x[1])),
            "by_day": dict(sorted(by_day.items())), "count": len(rows)}
