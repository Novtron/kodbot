"""
ابزارهای مشترک تست (بدون اتصال به اینترنت): ضبط فراخوانی‌های Bot API بله و سازنده‌ی آپدیت‌ها.
پیش از این ماژول، tests/_bootstrap.py را import کنید.

    from tests._fakes import BaleRecorder, msg, cb, doc_msg, callback_datas
    rec = BaleRecorder()
    with rec.patch():
        app.process_update(msg(111, "/start"))
    rec.payloads("sendMessage")
"""
from contextlib import contextmanager
from unittest import mock


class FakeResponse:
    status_code = 200

    def __init__(self, data, status_code=200):
        self._data = data
        self.status_code = status_code

    def json(self):
        return self._data


class BaleRecorder:
    """جایگزین requests.post / requests.get برای Bot API؛ همه‌ی فراخوانی‌ها را ثبت می‌کند.
    responses: {method: dict | callable(payload) -> dict} برای پاسخ سفارشی هر متد."""

    def __init__(self, responses=None):
        self.calls = []
        self.responses = dict(responses or {})

    def _reply(self, method, payload):
        r = self.responses.get(method)
        if callable(r):
            r = r(payload)
        if r is not None:
            return FakeResponse(r)
        if method == "getChatMember":
            return FakeResponse({"ok": True, "result": {"status": "member"}})
        return FakeResponse({"ok": True, "result": {"message_id": 1, "chat": {"id": 0}}})

    def post(self, url, json=None, data=None, files=None, timeout=None, **kw):
        method = url.rsplit("/", 1)[-1]
        payload = json if json is not None else data
        self.calls.append((method, payload))
        return self._reply(method, payload)

    def get(self, url, params=None, timeout=None, **kw):
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, params))
        return FakeResponse({"ok": True, "result": []})

    def methods(self):
        return [m for m, _ in self.calls]

    def payloads(self, method):
        return [p for m, p in self.calls if m == method]

    def texts(self, chat_id=None):
        return [p.get("text", "") for m, p in self.calls
                if m in ("sendMessage", "editMessageText") and (chat_id is None or p.get("chat_id") == chat_id)]

    @contextmanager
    def patch(self):
        from kodbot.bale import client as bale_client
        with mock.patch.object(bale_client.requests, "post", self.post), \
                mock.patch.object(bale_client.requests, "get", self.get):
            yield self


def msg(uid, text):
    return {"update_id": 1, "message": {
        "message_id": 1, "text": text, "chat": {"id": uid, "type": "private"},
        "from": {"id": uid, "username": "u%d" % uid, "first_name": "F", "last_name": "L"}}}


def doc_msg(uid, file_id="FILE", file_name="code.py", file_size=10):
    return {"update_id": 1, "message": {
        "message_id": 1, "chat": {"id": uid, "type": "private"},
        "document": {"file_id": file_id, "file_name": file_name, "file_size": file_size},
        "from": {"id": uid, "username": "u%d" % uid, "first_name": "F", "last_name": "L"}}}


def cb(uid, data):
    return {"update_id": 1, "callback_query": {
        "id": "cb", "data": data, "from": {"id": uid, "username": "u%d" % uid},
        "message": {"message_id": 7, "chat": {"id": uid}}}}


def callback_datas(markup):
    out = []
    for row in (markup or {}).get("inline_keyboard", []):
        for btn in row:
            out.append(btn.get("callback_data"))
    return out
