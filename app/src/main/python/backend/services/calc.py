"""
Calculator (safe - never uses eval()), unit conversion and financial formulas.
Works fully offline.
"""
import ast
import math
import operator
import re

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


class CalcError(Exception):
    pass


_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS = {
    "sqrt": math.sqrt, "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x), "abs": abs, "round": round,
    "sin": lambda x: math.sin(math.radians(x)), "cos": lambda x: math.cos(math.radians(x)),
    "tan": lambda x: math.tan(math.radians(x)), "asin": lambda x: math.degrees(math.asin(x)),
    "acos": lambda x: math.degrees(math.acos(x)), "atan": lambda x: math.degrees(math.atan(x)),
    "sinr": math.sin, "cosr": math.cos, "tanr": math.tan,
    "log": math.log10, "ln": math.log, "log2": math.log2, "exp": math.exp,
    "fact": math.factorial, "factorial": math.factorial, "floor": math.floor, "ceil": math.ceil,
    "gcd": math.gcd, "lcm": math.lcm, "max": max, "min": min, "pow": pow,
    "nCr": math.comb, "nPr": math.perm,
}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 10000:
            raise CalcError("ঘাত অনেক বড়")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        args = [_eval(a) for a in node.args]
        if node.func.id in ("fact", "factorial") and args and args[0] > 3000:
            raise CalcError("সংখ্যা অনেক বড়")
        return _FUNCS[node.func.id](*args)
    raise CalcError("অবৈধ এক্সপ্রেশন")


def normalize(expr: str) -> str:
    e = expr.translate(BN_DIGITS)
    e = e.replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**").replace(",", "")
    e = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", r"(\1/100*\2)", e, flags=re.I)
    e = re.sub(r"(\d+(?:\.\d+)?)%", r"(\1/100)", e)
    e = re.sub(r"√\s*(\d+(?:\.\d+)?)", r"sqrt(\1)", e)
    return e.strip()


def calculate(expr: str):
    e = normalize(expr)
    if not e or len(e) > 300:
        raise CalcError("এক্সপ্রেশন খালি বা অনেক বড়")
    try:
        tree = ast.parse(e, mode="eval")
        result = _eval(tree)
    except ZeroDivisionError:
        raise CalcError("শূন্য দিয়ে ভাগ করা যায় না")
    except (SyntaxError, TypeError, ValueError, OverflowError) as ex:
        raise CalcError(f"হিসাব করা যায়নি: {ex}")
    if isinstance(result, float):
        if result.is_integer() and abs(result) < 1e15:
            result = int(result)
        else:
            result = round(result, 10)
    return result


def looks_like_math(text: str) -> bool:
    t = normalize(text)
    return bool(re.fullmatch(r"[\d\s\.\+\-\*/\(\)%a-z_]*\d[\d\s\.\+\-\*/\(\)%a-z_]*", t)) and bool(
        re.search(r"[\+\-\*/%]|\b(sqrt|sin|cos|tan|log|ln|fact)\b", t))


# ---------------- Units ----------------
UNITS = {
    "length": {"m": 1, "km": 1000, "cm": 0.01, "mm": 0.001, "mi": 1609.344, "mile": 1609.344, "yd": 0.9144,
               "ft": 0.3048, "foot": 0.3048, "feet": 0.3048, "in": 0.0254, "inch": 0.0254, "nmi": 1852},
    "mass": {"kg": 1, "g": 0.001, "mg": 1e-6, "lb": 0.45359237, "pound": 0.45359237, "oz": 0.0283495,
             "ton": 1000, "maund": 37.3242, "mon": 37.3242, "ser": 0.933, "tola": 0.0116638},
    "volume": {"l": 1, "liter": 1, "ml": 0.001, "gal": 3.78541, "gallon": 3.78541, "cup": 0.24, "m3": 1000},
    "area": {"m2": 1, "km2": 1e6, "ft2": 0.092903, "sqft": 0.092903, "acre": 4046.86, "hectare": 10000,
             "ha": 10000, "bigha": 1337.8, "katha": 66.89, "decimal": 40.4686, "shotangsho": 40.4686},
    "speed": {"m/s": 1, "km/h": 0.277778, "kmh": 0.277778, "mph": 0.44704, "knot": 0.514444},
    "data": {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4},
    "time": {"s": 1, "sec": 1, "min": 60, "h": 3600, "hour": 3600, "day": 86400, "week": 604800,
             "year": 31557600},
}


def convert_unit(value: float, frm: str, to: str):
    frm, to = frm.lower().strip(), to.lower().strip()
    temps = {"c", "f", "k", "celsius", "fahrenheit", "kelvin"}
    if frm in temps and to in temps:
        f, t = frm[0], to[0]
        c = value if f == "c" else (value - 32) * 5 / 9 if f == "f" else value - 273.15
        res = c if t == "c" else c * 9 / 5 + 32 if t == "f" else c + 273.15
        return {"value": value, "from": frm, "to": to, "result": round(res, 6), "category": "temperature"}
    for cat, table in UNITS.items():
        if frm in table and to in table:
            res = value * table[frm] / table[to]
            return {"value": value, "from": frm, "to": to, "result": round(res, 8), "category": cat}
    raise CalcError(f"'{frm}' থেকে '{to}' রূপান্তর সমর্থিত নয়")


# ---------------- Finance ----------------
def emi(principal: float, annual_rate: float, months: int):
    r = annual_rate / 12 / 100
    if r == 0:
        m = principal / months
    else:
        m = principal * r * (1 + r) ** months / ((1 + r) ** months - 1)
    total = m * months
    return {"emi": round(m, 2), "total_payment": round(total, 2), "total_interest": round(total - principal, 2)}


def compound_interest(principal: float, annual_rate: float, years: float, n: int = 12):
    amount = principal * (1 + annual_rate / 100 / n) ** (n * years)
    return {"amount": round(amount, 2), "interest": round(amount - principal, 2)}


def percentage(part: float, whole: float):
    if whole == 0:
        raise CalcError("মোট শূন্য হতে পারে না")
    return round(part / whole * 100, 4)


def percent_change(old: float, new: float):
    if old == 0:
        raise CalcError("পুরোনো মান শূন্য")
    return round((new - old) / old * 100, 4)
