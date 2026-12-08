"""
ابزار مقایسه‌ی رفتاری (Regression) نسخه‌ی قدیمی تک‌فایلی با نسخه‌ی ماژولار.

هر دو نسخه با یک دنباله‌ی یکسان از آپدیت‌های بله (همه‌ی callbackها و همه‌ی stateهای
شناخته‌شده، برای مدیر و کاربر عادی) اجرا می‌شوند؛ درخواست‌های HTTP به بله ضبط می‌شوند
(هیچ درخواستی به اینترنت نمی‌رود) و در پایان این‌ها مقایسه می‌شوند:
  - دنباله‌ی فراخوانی‌های Bot API برای هر آپدیت
  - محتوای کامل دیتابیس و schema
  - مقدار نهایی تنظیمات قابل‌تغییر در زمان اجرا

استفاده (از ریشه‌ی پروژه):
    python tools/parity_check.py /path/to/kodbot_poro_max_legacy.py

هر نسخه در یک پروسه‌ی جدا و با DATA_DIR موقت اجرا می‌شود؛ به دیتابیس واقعی دست نمی‌زند.
توجه: پس از رفع باگ‌های ممیزی (جدول‌ها/ستون‌های جدید، پیام‌های خطای جدید، دسترسی‌های سخت‌گیرانه‌تر)
تفاوت با نسخه‌ی قدیمی «مورد انتظار» است؛ خروجی را به‌عنوان گزارش تفاوت بخوانید و هر تفاوت را با
فهرست تغییرات رفتاری عمدی (FOUNDATION_API §16 و گزارش‌های رفع) تطبیق دهید.
"""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MUTS = ["ADMIN_IDS", "PAYMENT_TOKEN", "CHANNEL_USERNAME", "INVITE_BASE", "REQUIRED_INVITES"]
TS = re.compile(r"\d{8}_\d{6}|\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?|\d{2}:\d{2}:\d{2}|\b1[6-9]\d{8}(\.\d+)?\b")


def route_values(legacy_src):
    """مقادیر callback و state را از روترهای نسخه‌ی قدیمی استخراج می‌کند."""
    tree = ast.parse(legacy_src)
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}

    def chain(func):
        node, out = fns[func].body[-1], []
        while isinstance(node, ast.If):
            out.append(node.test)
            node = node.orelse[0] if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If) else None
        return out

    def atoms(test):
        if isinstance(test, ast.BoolOp):
            return atoms(test.values[0])
        if isinstance(test, ast.Compare):
            c = test.comparators[0]
            if isinstance(test.ops[0], ast.Eq) and isinstance(c, ast.Constant):
                return [("eq", c.value)]
            if isinstance(test.ops[0], ast.In):
                return [("eq", e.value) for e in c.elts]
        if isinstance(test, ast.Call) and getattr(test.func, "attr", "") == "startswith":
            return [("pre", test.args[0].value)]
        return []

    cbs, states = [], set()
    for t in chain("handle_callback_query"):
        for k, v in atoms(t):
            cbs += [v] if k == "eq" else [v + "1", v + "1:free:monthly"]
    for t in chain("handle_message"):
        for k, v in atoms(t):
            states.add(v)
    return cbs, sorted(states) + ["unknown_state"]


def scenario(cbs, states):
    def msg(uid, text):
        return {"update_id": 1, "message": {"message_id": 1, "text": text, "chat": {"id": uid, "type": "private"},
                                            "from": {"id": uid, "username": "u", "first_name": "F%d" % uid, "last_name": "L"}}}

    def cb(uid, data):
        return {"update_id": 1, "callback_query": {"id": "cb1", "data": data, "from": {"id": uid, "username": "u"},
                                                   "message": {"message_id": 77, "chat": {"id": uid}}}}
    s = [msg(111, "/start"), msg(222, "/start"), msg(333, "/start 222"), msg(222, "/help"), msg(222, "/menu")]
    s += [cb(111, v) for v in cbs] + [cb(222, v) for v in cbs]
    for st in states:
        for uid in (111, 222):
            s += [["SET_STATE", uid, st], msg(uid, "5"), ["SET_STATE", uid, st], msg(uid, "@chan_x https://example.com")]
    s += [["SET_STATE", 111, "admin_change_channel"], msg(111, "newchannel"), cb(111, "admin_settings"),
          ["SET_STATE", 111, "admin_change_required_invites"], msg(111, "3"), msg(333, "/start"),
          ["SET_STATE", 111, "admin_change_invite_base"], msg(111, "https://ble.ir/other?start="), cb(222, "my_invite"),
          ["SET_STATE", 111, "admin_add_manager"], msg(111, "333"), cb(333, "admin_panel")]
    return s


CHILD = r'''
import concurrent.futures, json, os, random, sys, threading, sqlite3
mode, target, data_dir, scen_path = sys.argv[1:5]
os.environ.update({"DATA_DIR": data_dir, "BOT_TOKEN": "PARITY_TOKEN", "ADMIN_IDS": "111"})
import requests
calls = []
class R:
    status_code = 200
    def __init__(s, d): s._d = d
    def json(s): return s._d
def post(url, json=None, data=None, files=None, timeout=None, **kw):
    m = url.rsplit("/", 1)[-1]
    calls.append([m, json if json is not None else {"data": data, "files": sorted((files or {}).keys())}])
    if m == "getChatMember": return R({"ok": True, "result": {"status": "member"}})
    return R({"ok": True, "result": {"message_id": 1000 + len(calls), "chat": {"id": 0}}})
def get(url, *a, **kw):
    calls.append(["HTTP_GET", url]); r = R({}); r.status_code = 404; return r
requests.post, requests.get, requests.head = post, get, get
import time; time.sleep = lambda s: None
pending = []
if mode == "legacy":
    g = {"__name__": "kodbot_legacy"}
    exec(compile(open(target, encoding="utf-8").read(), target, "exec"), g)
    api = g
else:
    sys.path.insert(0, target)
    from kodbot import app
    from kodbot.core import background
    from kodbot.db import schema, user_state
    from kodbot.config import settings, paths
    from kodbot.services import pricing
    # the background pool keeps idle worker threads alive: wait for submitted jobs instead of joining workers
    _ex = getattr(background, "_executor", None)
    if _ex is not None:
        _orig_submit = _ex.submit
        def _tracked_submit(fn, *a, **k):
            fut = _orig_submit(fn, *a, **k)
            pending.append(fut)
            return fut
        _ex.submit = _tracked_submit
    api = {"process_update": app.process_update, "init_db": schema.init_db, "set_state": user_state.set_state,
           "load_saved_prices_into_plans": pricing.load_saved_prices_into_plans, "DB_PATH": paths.DB_PATH}
api["init_db"](); api["load_saved_prices_into_plans"](); random.seed(12345)
out = []
for step in json.load(open(scen_path, encoding="utf-8")):
    if isinstance(step, list):
        api["set_state"](step[1], step[2], {"req_id": 1, "user_id": 222, "target_id": 222, "plan_key": "free",
                                            "duration": "monthly", "bot_id": 1, "project_id": 1})
        continue
    calls.clear()
    api["process_update"](step)
    if pending:
        concurrent.futures.wait(list(pending), timeout=15)
        pending.clear()
    for t in threading.enumerate():
        if t is not threading.current_thread() and not t.name.startswith("kodbot-bg"):
            t.join(timeout=15)
    out.append(sorted(json.dumps(c, ensure_ascii=False, sort_keys=True, default=str) for c in calls))
if mode == "legacy":
    sett = {k: g[k] for k in %r}
else:
    sett = {k: getattr(settings, k) for k in %r}
conn = sqlite3.connect(api["DB_PATH"])
db = {t: [list(r) for r in conn.execute("SELECT * FROM " + t)] for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")}
schema_rows = [list(r) for r in conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")]
print("@@RESULT@@" + json.dumps({"updates": out, "db": db, "schema": schema_rows, "settings": sett}, ensure_ascii=False, default=str))
''' % (MUTS, MUTS)


def run_child(mode, target, scen_path):
    data_dir = tempfile.mkdtemp(prefix="parity_%s_" % mode)
    p = subprocess.run([sys.executable, "-c", CHILD, mode, target, data_dir, scen_path],
                       capture_output=True, text=True, encoding="utf-8", timeout=1800)
    marker = [l for l in p.stdout.splitlines() if l.startswith("@@RESULT@@")]
    if not marker:
        raise SystemExit(f"{mode} run failed:\n{p.stderr[-4000:]}")
    text = marker[-1][len("@@RESULT@@"):].replace(data_dir, "<DATA>")
    return json.loads(TS.sub("<TS>", text))


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    legacy = os.path.abspath(sys.argv[1])
    src = open(legacy, encoding="utf-8").read()
    cbs, states = route_values(src)
    scen = scenario(cbs, states)
    scen_path = os.path.join(tempfile.mkdtemp(), "scenario.json")
    json.dump(scen, open(scen_path, "w", encoding="utf-8"), ensure_ascii=False)
    a = run_child("legacy", legacy, scen_path)
    b = run_child("new", ROOT, scen_path)
    diffs = [i for i, (x, y) in enumerate(zip(a["updates"], b["updates"])) if x != y]
    report = {
        "updates": len(a["updates"]),
        "api_calls": sum(len(x) for x in a["updates"]),
        "updates_with_different_behaviour": len(diffs) + abs(len(a["updates"]) - len(b["updates"])),
        "db_equal": a["db"] == b["db"],
        "schema_equal": a["schema"] == b["schema"],
        "settings_equal": a["settings"] == b["settings"],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    for i in diffs[:5]:
        print(f"\n--- update #{i} ---\nlegacy: {a['updates'][i][:5]}\nnew:    {b['updates'][i][:5]}")
    ok = report["updates_with_different_behaviour"] == 0 and report["db_equal"] and report["schema_equal"] and report["settings_equal"]
    print("\nPARITY: OK" if ok else "\nPARITY: DIFFERENCES FOUND")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
