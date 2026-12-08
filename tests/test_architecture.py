"""
تست‌های معماری (ایستا): بدون import کردن کد برنامه، ساختار پکیج را بررسی می‌کنند.

- همه‌ی ماژول‌ها قابل کامپایل هستند و docstring دارند.
- هیچ import دوری (circular import) بین ماژول‌های kodbot وجود ندارد.
- قواعد لایه‌بندی رعایت شده است (هیچ لایه‌ای از لایه‌ی بالاتر import نمی‌کند).
- تنظیمات قابل‌تغییر در زمان اجرا هرگز با from-import یا global استفاده نمی‌شوند.
- شرط‌های مسیرهای دامنه‌ها هم‌پوشانی ندارند (پس ترتیب دامنه‌ها روی رفتار اثری ندارد).

اجرا:  python -m unittest discover -s tests -v
"""
import ast
import os
import unittest

try:
    from tests import _bootstrap  # noqa: F401
except ImportError:
    import _bootstrap  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "kodbot")

MUTABLE_SETTINGS = {"ADMIN_IDS", "PAYMENT_TOKEN", "CHANNEL_USERNAME", "INVITE_BASE", "REQUIRED_INVITES"}

# لایه‌ها از پایین به بالا؛ هر ماژول فقط می‌تواند از لایه‌ی هم‌سطح یا پایین‌تر import کند.
LAYERS = [
    ("kodbot.core.logger", 0),
    ("kodbot.config", 1),
    ("kodbot.utils", 1),
    ("kodbot.core", 2),
    ("kodbot.db", 3),
    ("kodbot.bale", 4),
    ("kodbot.media", 4),
    ("kodbot.access", 5),
    ("kodbot.ui", 6),
    ("kodbot.services", 7),
    ("kodbot.handlers", 8),
    ("kodbot.tasks", 9),
    ("kodbot.app", 10),
]


def layer_of(mod):
    best = None
    for prefix, level in LAYERS:
        if mod == prefix or mod.startswith(prefix + "."):
            if best is None or len(prefix) > len(best[0]):
                best = (prefix, level)
    return best[1] if best else None


def iter_modules():
    for root, _dirs, files in os.walk(PKG):
        for f in files:
            if f.endswith(".py"):
                path = os.path.join(root, f)
                rel = os.path.relpath(path, ROOT)[:-3].replace(os.sep, ".")
                if rel.endswith(".__init__"):
                    rel = rel[: -len(".__init__")]
                yield rel, path


def parse_all():
    out = {}
    for mod, path in iter_modules():
        with open(path, encoding="utf-8") as fh:
            out[mod] = (path, ast.parse(fh.read(), path))
    return out


def kodbot_imports(tree, modules):
    deps = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("kodbot"):
            for alias in node.names:
                sub = f"{node.module}.{alias.name}"
                deps.add(sub if sub in modules else node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("kodbot"):
                    deps.add(alias.name)
    return deps


class ArchitectureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = parse_all()
        cls.graph = {m: kodbot_imports(t, cls.modules) - {m} for m, (_p, t) in cls.modules.items()}

    def test_every_module_has_docstring(self):
        missing = [m for m, (_p, t) in self.modules.items() if not ast.get_docstring(t)]
        self.assertEqual(missing, [])

    def test_no_circular_imports(self):
        graph = self.graph
        index, low, stack, on_stack, cycles = {}, {}, [], set(), []
        counter = [0]

        def strong(v):
            index[v] = low[v] = counter[0]
            counter[0] += 1
            stack.append(v)
            on_stack.add(v)
            for w in graph.get(v, ()):
                if w not in graph:
                    continue
                if w not in index:
                    strong(w)
                    low[v] = min(low[v], low[w])
                elif w in on_stack:
                    low[v] = min(low[v], index[w])
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1:
                    cycles.append(sorted(comp))

        for v in graph:
            if v not in index:
                strong(v)
        self.assertEqual(cycles, [], f"circular imports: {cycles}")

    def test_layering(self):
        violations = []
        for mod, deps in self.graph.items():
            lm = layer_of(mod)
            if lm is None:
                continue
            for dep in deps:
                ld = layer_of(dep)
                if ld is not None and ld > lm:
                    violations.append(f"{mod} -> {dep}")
        self.assertEqual(violations, [])

    def test_mutable_settings_are_accessed_through_module(self):
        bad = []
        for mod, (_p, tree) in self.modules.items():
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module == "kodbot.config.settings":
                    names = {a.name for a in node.names} & MUTABLE_SETTINGS
                    if names:
                        bad.append(f"{mod}: from-import {sorted(names)}")
                if isinstance(node, ast.Global) and set(node.names) & MUTABLE_SETTINGS:
                    bad.append(f"{mod}: global {node.names}")
                if (isinstance(node, ast.Name) and node.id in MUTABLE_SETTINGS
                        and mod != "kodbot.config.settings"):
                    bad.append(f"{mod}: bare name {node.id} (line {node.lineno})")
        self.assertEqual(bad, [])

    def test_module_size_is_reasonable(self):
        too_big = []
        for mod, (path, _t) in self.modules.items():
            with open(path, encoding="utf-8") as fh:
                n = sum(1 for _ in fh)
            if n > 800:
                too_big.append((mod, n))
        self.assertEqual(too_big, [])


def _condition_atoms(test):
    """شرط یک شاخه‌ی مسیر را به اتم‌های (eq|pre, مقدار) تبدیل می‌کند؛ ... and is_admin(...) نادیده گرفته می‌شود."""
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        return _condition_atoms(test.values[0])
    if isinstance(test, ast.Compare):
        comp = test.comparators[0]
        if isinstance(test.ops[0], ast.Eq):
            return [("eq", comp.value)]
        if isinstance(test.ops[0], ast.In):
            return [("eq", e.value) for e in comp.elts]
    if isinstance(test, ast.Call) and getattr(test.func, "attr", "") == "startswith":
        return [("pre", test.args[0].value)]
    raise AssertionError("unsupported route condition: " + ast.unparse(test))


def _chain_length(node):
    n = 1
    while len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
        node = node.orelse[0]
        n += 1
    return n


def _overlap(a, b):
    (ka, va), (kb, vb) = a, b
    if ka == "eq" and kb == "eq":
        return va == vb
    if ka == "eq":
        return va.startswith(vb)
    if kb == "eq":
        return vb.startswith(va)
    return va.startswith(vb) or vb.startswith(va)


class RouteTableTests(unittest.TestCase):
    def collect(self, func_name):
        routes_dir = os.path.join(PKG, "handlers", "routes")
        per_domain = {}
        for f in sorted(os.listdir(routes_dir)):
            if not f.endswith(".py") or f in ("__init__.py", "base.py"):
                continue
            with open(os.path.join(routes_dir, f), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name == func_name:
                    # زنجیره‌ی مسیرها طولانی‌ترین if/elif بدنه است (نه اولین if)، تا guardهای ابتدای تابع
                    # (مثلاً دروازه‌ی deny-by-default مدیر) تست را نشکنند.
                    chain = max((s for s in node.body if isinstance(s, ast.If)), key=_chain_length)
                    atoms = []
                    while True:
                        atoms.append(_condition_atoms(chain.test))
                        if len(chain.orelse) == 1 and isinstance(chain.orelse[0], ast.If):
                            chain = chain.orelse[0]
                        else:
                            break
                    per_domain[f[:-3]] = atoms
        return per_domain

    def _assert_no_cross_domain_overlap(self, func_name):
        per_domain = self.collect(func_name)
        self.assertTrue(per_domain)
        clashes = []
        domains = sorted(per_domain)
        for i, d1 in enumerate(domains):
            for d2 in domains[i + 1:]:
                for a_list in per_domain[d1]:
                    for b_list in per_domain[d2]:
                        for a in a_list:
                            for b in b_list:
                                if _overlap(a, b):
                                    clashes.append((d1, a, d2, b))
        self.assertEqual(clashes, [])

    def test_callback_routes_do_not_overlap_between_domains(self):
        self._assert_no_cross_domain_overlap("route_callback")

    def test_state_routes_do_not_overlap_between_domains(self):
        self._assert_no_cross_domain_overlap("route_state")


if __name__ == "__main__":
    unittest.main()
