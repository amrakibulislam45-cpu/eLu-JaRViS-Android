"""
AI Coding Assistant.

- Generates / explains / fixes / optimizes / documents code with the AI model.
- Creates whole multi-file projects inside the app-private workspace.
- Offers a restricted Python preview interpreter; full external language runtimes
  require a separate sandbox and are not bundled into this mobile APK.
"""
import ast
import json
import math
import operator
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from .. import config
from . import llm


class CodeError(Exception):
    pass


LANGS = {
    "python": {"ext": ".py", "run": lambda f, d: ["python3", f.name]},
    "javascript": {"ext": ".js", "run": lambda f, d: ["node", f.name]},
    "bash": {"ext": ".sh", "run": lambda f, d: ["bash", f.name]},
    "c": {"ext": ".c", "compile": lambda f, d: [_cc("c"), f.name, "-o", "prog", "-lm"], "run": lambda f, d: ["./prog"]},
    "cpp": {"ext": ".cpp", "compile": lambda f, d: [_cc("cpp"), f.name, "-o", "prog"], "run": lambda f, d: ["./prog"]},
    "java": {"ext": ".java", "compile": lambda f, d: ["javac", f.name], "run": lambda f, d: ["java", f.stem]},
}
INSTALL_HINT = {"python": "pkg install python", "javascript": "pkg install nodejs", "c": "pkg install clang",
                "cpp": "pkg install clang", "java": "pkg install openjdk-17", "bash": "(built-in)"}


def _cc(kind):
    if kind == "c":
        return shutil.which("clang") and "clang" or shutil.which("gcc") and "gcc" or "clang"
    return shutil.which("clang++") and "clang++" or shutil.which("g++") and "g++" or "clang++"


def available_runtimes():
    # The APK includes CPython through Chaquopy. To avoid executing untrusted code
    # with the app's private permissions, only the constrained Python preview is enabled.
    return {"python": True, "javascript": False, "bash": False, "c": False, "cpp": False, "java": False}


class _SafePythonPreview:
    """Small AST interpreter: no imports, attributes, filesystem, network or OS calls."""
    BINOPS = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }
    CMPOPS = {
        ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
        ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
        ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
        ast.Is: operator.is_, ast.IsNot: operator.is_not,
    }
    UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Not: operator.not_}

    def __init__(self, stdin="", timeout=2):
        self.vars = {}
        self.output = []
        self.input_lines = iter(str(stdin).splitlines())
        self.started = time.monotonic()
        self.timeout = max(0.2, min(float(timeout), 3.0))
        self.steps = 0
        self.max_steps = 20000
        self.max_items = 5000
        self.builtins = {
            "abs": abs, "all": all, "any": any, "bool": bool, "dict": dict,
            "divmod": divmod, "enumerate": enumerate, "filter": filter,
            "float": float, "int": int, "len": len, "list": list,
            "max": max, "min": min, "pow": pow, "range": self._range,
            "reversed": reversed, "round": round, "set": set, "sorted": sorted,
            "str": str, "sum": sum, "tuple": tuple, "zip": zip,
            "chr": chr, "ord": ord, "hex": hex, "bin": bin, "oct": oct,
            "sqrt": math.sqrt, "floor": math.floor, "ceil": math.ceil,
            "sin": math.sin, "cos": math.cos, "tan": math.tan, "log": math.log,
            "pi": math.pi, "e": math.e, "True": True, "False": False, "None": None,
            "print": self._print, "input": self._input,
        }

    def tick(self):
        self.steps += 1
        if self.steps > self.max_steps or time.monotonic() - self.started > self.timeout:
            raise TimeoutError("নিরাপদ Python preview-এর execution limit অতিক্রম করেছে")

    def _range(self, *args):
        r = range(*args)
        if len(r) > self.max_items:
            raise ValueError(f"range সর্বোচ্চ {self.max_items} item পর্যন্ত")
        return r

    def _print(self, *values, sep=" ", end="\n"):
        if len(self.output) < 200:
            text = str(sep).join(str(v) for v in values) + str(end)
            self.output.append(text[:20000])
        return None

    def _input(self, prompt=""):
        if prompt:
            self._print(prompt, end="")
        return next(self.input_lines, "")

    def _guard(self, value):
        if isinstance(value, (str, bytes, list, tuple, dict, set)) and len(value) > 100000:
            raise ValueError("ফলাফল খুব বড়; 100,000 item/character-এর সীমা")
        return value

    def expr(self, node):
        self.tick()
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (str, bytes, int, float, bool, type(None))):
                return node.value
            raise ValueError("এই constant type অনুমোদিত নয়")
        if isinstance(node, ast.Name):
            if node.id.startswith("__"):
                raise ValueError("দ্বৈত underscore name অনুমোদিত নয়")
            if node.id in self.vars:
                return self.vars[node.id]
            if node.id in self.builtins:
                return self.builtins[node.id]
            raise NameError(f"'{node.id}' সংজ্ঞায়িত নয়")
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            values = [self.expr(x) for x in node.elts]
            if len(values) > self.max_items:
                raise ValueError("Container item limit অতিক্রম করেছে")
            return self._guard(values if isinstance(node, ast.List) else tuple(values) if isinstance(node, ast.Tuple) else set(values))
        if isinstance(node, ast.Dict):
            if len(node.keys) > self.max_items:
                raise ValueError("Dictionary item limit অতিক্রম করেছে")
            return self._guard({self.expr(k): self.expr(v) for k, v in zip(node.keys, node.values)})
        if isinstance(node, ast.BinOp):
            left, right = self.expr(node.left), self.expr(node.right)
            op = self.BINOPS.get(type(node.op))
            if op is None:
                raise ValueError("এই arithmetic operator অনুমোদিত নয়")
            if isinstance(node.op, ast.Pow) and isinstance(right, (int, float)) and abs(right) > 1000:
                raise ValueError("Power limit অতিক্রম করেছে")
            return self._guard(op(left, right))
        if isinstance(node, ast.UnaryOp):
            op = self.UNARY.get(type(node.op))
            if op is None:
                raise ValueError("এই unary operator অনুমোদিত নয়")
            return op(self.expr(node.operand))
        if isinstance(node, ast.BoolOp):
            values = node.values
            if isinstance(node.op, ast.And):
                result = self.expr(values[0])
                for v in values[1:]:
                    if not result: return result
                    result = self.expr(v)
                return result
            result = self.expr(values[0])
            for v in values[1:]:
                if result: return result
                result = self.expr(v)
            return result
        if isinstance(node, ast.Compare):
            left = self.expr(node.left)
            for op_node, comp in zip(node.ops, node.comparators):
                right = self.expr(comp)
                op = self.CMPOPS.get(type(op_node))
                if op is None: raise ValueError("এই comparison operator অনুমোদিত নয়")
                if not op(left, right): return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return self.expr(node.body if self.expr(node.test) else node.orelse)
        if isinstance(node, ast.Subscript):
            value = self.expr(node.value)
            if isinstance(node.slice, ast.Slice):
                sl = slice(self.expr(node.slice.lower) if node.slice.lower else None,
                           self.expr(node.slice.upper) if node.slice.upper else None,
                           self.expr(node.slice.step) if node.slice.step else None)
            else:
                sl = self.expr(node.slice)
            if not isinstance(value, (str, bytes, list, tuple, dict)):
                raise ValueError("শুধু string/list/tuple/dict index করা যায়")
            return self._guard(value[sl])
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise ValueError("শুধু অনুমোদিত built-in function call করা যায়")
            name = node.func.id
            fn = self.builtins.get(name)
            if fn is None or name.startswith("__"):
                raise ValueError(f"'{name}' function অনুমোদিত নয়")
            args = [self.expr(x) for x in node.args]
            kwargs = {}
            for kw in node.keywords:
                if kw.arg is None or kw.arg.startswith("__"):
                    raise ValueError("Dynamic keyword argument অনুমোদিত নয়")
                kwargs[kw.arg] = self.expr(kw.value)
            if name == "print" and set(kwargs) - {"sep", "end"}:
                raise ValueError("print-এর শুধু sep/end option সমর্থিত")
            if name == "input" and len(args) > 1:
                raise ValueError("input-এর একটি prompt পর্যন্ত সমর্থিত")
            return self._guard(fn(*args, **kwargs))
        if isinstance(node, ast.JoinedStr):
            parts = []
            for value in node.values:
                if isinstance(value, ast.Constant): parts.append(str(value.value))
                elif isinstance(value, ast.FormattedValue): parts.append(str(self.expr(value.value)))
                else: raise ValueError("এই f-string format অনুমোদিত নয়")
            return "".join(parts)
        if isinstance(node, ast.FormattedValue):
            return str(self.expr(node.value))
        raise ValueError(f"এই syntax নিরাপদ preview-তে সমর্থিত নয়: {node.__class__.__name__}")

    def stmt(self, node):
        self.tick()
        if isinstance(node, ast.Expr):
            self.expr(node.value); return
        if isinstance(node, ast.Assign):
            value = self.expr(node.value)
            for target in node.targets:
                if not isinstance(target, ast.Name) or target.id.startswith("__"):
                    raise ValueError("শুধু সাধারণ variable-এ assignment সমর্থিত")
                self.vars[target.id] = value
            return
        if isinstance(node, ast.AnnAssign):
            if not isinstance(node.target, ast.Name): raise ValueError("শুধু সাধারণ variable সমর্থিত")
            self.vars[node.target.id] = self.expr(node.value) if node.value else None; return
        if isinstance(node, ast.AugAssign):
            if not isinstance(node.target, ast.Name) or node.target.id not in self.vars:
                raise ValueError("Augmented assignment-এর আগে variable তৈরি করুন")
            op = self.BINOPS.get(type(node.op))
            if op is None: raise ValueError("এই operator অনুমোদিত নয়")
            self.vars[node.target.id] = self._guard(op(self.vars[node.target.id], self.expr(node.value))); return
        if isinstance(node, ast.If):
            block = node.body if self.expr(node.test) else node.orelse
            for child in block: self.stmt(child)
            return
        if isinstance(node, ast.For):
            if not isinstance(node.target, ast.Name) or node.target.id.startswith("__"):
                raise ValueError("for loop-এর target সাধারণ variable হতে হবে")
            values = self.expr(node.iter)
            if not isinstance(values, (range, list, tuple, str, bytes, set, dict)):
                raise ValueError("for loop-এ bounded list/range ব্যবহার করুন")
            if len(values) > 2000: raise ValueError("একটি loop-এ সর্বোচ্চ 2,000 iteration")
            for value in values:
                self.tick(); self.vars[node.target.id] = value
                try:
                    for child in node.body: self.stmt(child)
                except _SafeBreak: break
                except _SafeContinue: continue
            for child in node.orelse: self.stmt(child)
            return
        if isinstance(node, ast.While):
            count = 0
            while self.expr(node.test):
                count += 1
                if count > 2000: raise TimeoutError("while loop 2,000 iteration অতিক্রম করেছে")
                try:
                    for child in node.body: self.stmt(child)
                except _SafeBreak: break
                except _SafeContinue: continue
            for child in node.orelse: self.stmt(child)
            return
        if isinstance(node, ast.Break): raise _SafeBreak()
        if isinstance(node, ast.Continue): raise _SafeContinue()
        if isinstance(node, ast.Pass): return
        raise ValueError(f"এই statement নিরাপদ preview-তে সমর্থিত নয়: {node.__class__.__name__}")

    def run(self, source):
        if len(source) > 20000:
            raise ValueError("Code size সর্বোচ্চ 20,000 character")
        tree = ast.parse(source or "", mode="exec")
        for node in tree.body:
            self.stmt(node)
        return "".join(self.output)[:20000]


class _SafeBreak(Exception): pass
class _SafeContinue(Exception): pass


def run_code(code: str, language: str, stdin: str = "", timeout: int = 20) -> dict:
    language = language.lower().replace("c++", "cpp").replace("js", "javascript") \
        if language.lower() in ("c++", "js") else language.lower()
    if language != "python":
        raise CodeError(f"{language} runtime এই APK-তে bundled নয়। Python safe preview চালু; অন্য ভাষার কোড generate/debug/project আকারে তৈরি করা যাবে।")
    t0 = time.monotonic()
    result = {"language": "python", "compile_output": "Safe Python preview · imports/files/network/system access disabled",
              "stdout": "", "stderr": "", "exit_code": None, "time_ms": 0, "timed_out": False}
    try:
        runner = _SafePythonPreview(stdin=stdin, timeout=min(max(int(timeout), 1), 3))
        result["stdout"] = runner.run(str(code or ""))
        result["exit_code"] = 0
    except (SyntaxError, ValueError, TypeError, NameError, ZeroDivisionError, OverflowError, TimeoutError, Exception) as e:
        result["stderr"] = str(e) or e.__class__.__name__
        result["exit_code"] = 1
        result["timed_out"] = isinstance(e, TimeoutError)
    result["time_ms"] = int((time.monotonic() - t0) * 1000)
    return result


SYSTEM = ("You are the coding engine of eLu JaRViS, a senior full-stack engineer. Write complete, correct, "
          "runnable code with no placeholders. Explain in Bangla when explanation is requested, code comments "
          "can be English.")


def assist(task: str, code: str = "", language: str = "", action: str = "generate") -> str:
    instructions = {
        "generate": "নিচের চাহিদা অনুযায়ী সম্পূর্ণ কোড লিখুন। কোড ```language ব্লকে দিন, তারপর সংক্ষেপে কীভাবে চালাতে হবে বলুন।",
        "explain": "নিচের কোডটি লাইন-বাই-লাইন সহজ বাংলায় ব্যাখ্যা করুন।",
        "debug": "নিচের কোডের সব bug ও error খুঁজে বের করুন, কারণ ব্যাখ্যা করুন, তারপর সংশোধিত সম্পূর্ণ কোড দিন।",
        "optimize": "কোডটি দ্রুত, পরিষ্কার ও নিরাপদ করুন। কী পরিবর্তন করেছেন তার তালিকা দিন এবং সম্পূর্ণ নতুন কোড দিন।",
        "test": "এই কোডের জন্য পূর্ণাঙ্গ unit test লিখুন (Python হলে unittest, JS হলে node:test/assert)।",
        "document": "এই কোডের জন্য README স্টাইলে ডকুমেন্টেশন ও docstring/comment সহ কোড দিন।",
        "review": "Senior reviewer হিসেবে কোড রিভিউ করুন: bug, security, performance, readability - প্রতিটির জন্য নির্দিষ্ট পরামর্শ।",
        "add_feature": "কোডে নিচের নতুন ফিচার/ফাংশন যোগ করুন এবং সম্পূর্ণ আপডেট করা কোড দিন।",
        "sql": "নিচের চাহিদার জন্য SQL schema/query লিখুন এবং ব্যাখ্যা দিন।",
        "architecture": "এই সফটওয়্যারের জন্য আর্কিটেকচার, ফোল্ডার স্ট্রাকচার, ডাটাবেস ডিজাইন ও API ডিজাইন তৈরি করুন।",
    }
    prompt = instructions.get(action, instructions["generate"])
    if language:
        prompt += f"\nভাষা: {language}"
    if task:
        prompt += f"\n\nচাহিদা/প্রশ্ন:\n{task}"
    if code:
        prompt += f"\n\nকোড:\n```{language}\n{code[:30000]}\n```"
    return llm.ask(prompt, system=SYSTEM, temperature=0.2)


def extract_code_blocks(text: str):
    return [{"language": (m.group(1) or "").strip().lower(), "code": m.group(2)}
            for m in re.finditer(r"```([\w+#-]*)\n(.*?)```", text, re.S)]


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w\-]+", "_", name).strip("_")[:50] or f"project_{int(time.time())}"


def create_project(idea: str, name: str = "") -> dict:
    prompt = (
        "Create a complete, runnable software project for this idea. Reply with ONLY valid JSON, no markdown, "
        'in this exact format: {"name": "short_name", "description": "...", "run": "command to run", '
        '"files": [{"path": "relative/path.ext", "content": "full file content"}]}. '
        "Include a README.md (in Bangla) with setup/run steps for the intended target platform. "
        "Keep it dependency-light. Idea:\n" + idea)
    raw = llm.ask(prompt, system=SYSTEM, temperature=0.2)
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise CodeError("AI সঠিক প্রজেক্ট ফরম্যাট দেয়নি, আবার চেষ্টা করুন")
    try:
        data = json.loads(m.group(0))
    except ValueError as e:
        raise CodeError(f"AI-এর JSON পড়া যায়নি: {e}")
    pname = _safe_name(name or data.get("name", "project"))
    root = config.WORKSPACE_DIR / pname
    root.mkdir(parents=True, exist_ok=True)
    written = []
    for f in data.get("files", []):
        rel = Path(f.get("path", "")).as_posix().lstrip("/")
        if not rel or ".." in rel.split("/"):
            continue
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f.get("content", ""), encoding="utf-8")
        written.append(rel)
    return {"project": pname, "path": str(root), "description": data.get("description", ""),
            "run": data.get("run", ""), "files": written}


def list_projects():
    out = []
    for p in sorted(config.WORKSPACE_DIR.iterdir()):
        if p.is_dir() and not p.name.startswith("jarvis_run_"):
            files = [str(f.relative_to(p)) for f in p.rglob("*") if f.is_file()]
            out.append({"name": p.name, "files": files[:200], "count": len(files)})
    return out


def project_file(project: str, path: str, content: str = None):
    root = (config.WORKSPACE_DIR / _safe_name(project)).resolve()
    f = (root / path).resolve()
    if root not in f.parents:
        raise CodeError("অবৈধ পাথ")
    if content is None:
        return f.read_text(encoding="utf-8", errors="replace")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content, encoding="utf-8")
    return "saved"


def zip_project(project: str) -> Path:
    root = config.WORKSPACE_DIR / _safe_name(project)
    if not root.is_dir():
        raise CodeError("প্রজেক্ট পাওয়া যায়নি")
    out = config.GENERATED_DIR / f"{root.name}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in root.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(root.parent))
    return out


def run_project_tests(project: str, timeout: int = 120) -> dict:
    root = config.WORKSPACE_DIR / _safe_name(project)
    if not root.is_dir():
        raise CodeError("প্রজেক্ট পাওয়া যায়নি")
    return {"command": "not available in embedded mobile runtime", "exit_code": None,
            "output": "Project files and ZIP export are available. Running full project test suites requires a dedicated sandbox/runtime, which is not included in this APK.",
            "passed": False}
