#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorkBuddy 网页读取 —— 可分发的极简 GUI(带搜索框)。
不内置任何密钥、不开任何调试端口: 运行时用 WorkBuddy 自带的程序以 Node 模式(ELECTRON_RUN_AS_NODE)
现场调用其原生凭据模块, 取出【本机当前登录账号】的 token, 再调用 WorkBuddy 的网页读取接口返回正文。
别人装了并登录 WorkBuddy 即可直接用。"""
import os, re, sys, json, uuid, glob, subprocess, threading
import urllib.request, urllib.error

ENDPOINT = "https://www.workbuddy.cn"
WEBFETCH_PATH = "/agenttool/v1/webfetch"
AGENTIC_SEARCH_PATH = "/agenttool/v1/agentic_search"
_NOWIN = 0x08000000 if os.name == "nt" else 0   # CREATE_NO_WINDOW
_TOK = {"token": None, "uid": ""}


def _base_dir():
    # PyInstaller onefile: 数据解压在 sys._MEIPASS
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def agent_path():
    return os.path.join(_base_dir(), "wb_extract.js")


def _run_ps(cmd):
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=25, creationflags=_NOWIN)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def find_workbuddy_app_exe():
    """定位 WorkBuddy Electron 主程序(Windows: WorkBuddy-app.exe; macOS: WorkBuddy.app/Contents/MacOS/Electron)。"""
    if sys.platform == "darwin":
        for app in (
            "/Applications/WorkBuddy.app/Contents/MacOS/Electron",
            os.path.expanduser("~/Applications/WorkBuddy.app/Contents/MacOS/Electron"),
        ):
            if os.path.exists(app):
                return app
        return None
    # 1) 正在运行的进程 ExecutablePath(用户场景: 已打开 WorkBuddy, 最可靠)
    p = _run_ps("Get-CimInstance Win32_Process -Filter \"Name='WorkBuddy-app.exe'\" "
                "| Select-Object -First 1 -ExpandProperty ExecutablePath")
    if p and os.path.exists(p):
        return p
    # 2) 从注册表拿启动器路径, 推导版本目录
    launcher = None
    for cmd in [
        "(Get-ItemProperty 'HKCU:\\Software\\Classes\\Applications\\WorkBuddy.exe\\shell\\open\\command' "
        "-ErrorAction SilentlyContinue).'(default)'",
        "(Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*' "
        "-ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like '*WorkBuddy*' } "
        "| Select-Object -First 1 -ExpandProperty DisplayIcon)",
    ]:
        v = _run_ps(cmd)
        m = re.search(r'([A-Za-z]:\\[^"\r\n,]*?WorkBuddy\.exe)', v or "")
        if m:
            launcher = m.group(1)
            break
    roots = []
    if launcher:
        roots.append(os.path.dirname(launcher))
    la = os.environ.get("LOCALAPPDATA", "")
    if la:
        roots.append(os.path.join(la, "Programs", "WorkBuddy"))
    for root in roots:
        vdir = os.path.join(root, "versions")
        if os.path.isdir(vdir):
            cands = glob.glob(os.path.join(vdir, "*", "WorkBuddy-app.exe"))
            if cands:
                return sorted(cands)[-1]
        direct = os.path.join(root, "WorkBuddy-app.exe")
        if os.path.exists(direct):
            return direct
    return None


def extract_token(force=False):
    if _TOK["token"] and not force:
        return _TOK["token"], _TOK["uid"]
    exe = find_workbuddy_app_exe()
    if not exe:
        raise RuntimeError("没找到 WorkBuddy 程序，请确认本机已安装并登录 WorkBuddy。")
    env = dict(os.environ)
    env["ELECTRON_RUN_AS_NODE"] = "1"   # 纯 Node 模式: 不开窗口、不开调试端口
    r = subprocess.run([exe, agent_path()],
                       capture_output=True, text=True, timeout=60,
                       creationflags=_NOWIN, env=env)
    out = (r.stdout or "").strip()
    d = None
    try:
        d = json.loads(out)
    except Exception:
        m = re.search(r'\{"ok".*\}', out)   # 容错: 万一前面有杂输出
        if m:
            try:
                d = json.loads(m.group(0))
            except Exception:
                d = None
    if d is None:
        raise RuntimeError("提取 token 失败:" + (out or (r.stderr or ""))[:300])
    if not d.get("ok"):
        raise RuntimeError("提取 token 失败:" + str(d.get("err")))
    _TOK["token"], _TOK["uid"] = d["token"], d.get("uid", "")
    return _TOK["token"], _TOK["uid"]


def webfetch(url, prompt, timeout=20, retry=True):
    url = (url or "").strip()
    if url and not url.startswith(("http://", "https://")):
        url = "http://" + url
    tok, uid = extract_token()
    rid = uuid.uuid4().hex
    headers = {
        "Accept": "application/json", "Content-Type": "application/json;charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest", "User-Agent": "CodeBuddy/1.0.0",
        "Authorization": "Bearer " + tok, "X-User-Id": uid, "X-Wb-Uid": uid,
        "X-Agent-Intent": "craft", "X-Agent-Runtime": "cli", "X-Product": "",
        "X-IDE-Type": "workbuddy-desktop", "X-IDE-Name": "WorkBuddy", "X-IDE-Version": "1.0.0",
        "X-Conversation-ID": str(uuid.uuid4()), "X-Conversation-Request-ID": rid,
        "X-Conversation-Message-ID": uuid.uuid4().hex, "X-Request-ID": rid, "X-Root-Request-ID": rid,
    }
    body = json.dumps({"url": url, "format": "markdown", "prompt": prompt,
                       "timeout": timeout, "max_length": 100000}).encode("utf-8")
    req = urllib.request.Request(ENDPOINT + WEBFETCH_PATH, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 绕过本机代理
    try:
        with opener.open(req, timeout=timeout + 15) as r:
            j = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and retry:        # token 可能过期 -> 重新提取一次
            extract_token(force=True)
            return webfetch(url, prompt, timeout, retry=False)
        raise RuntimeError("HTTP %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
    if j.get("code"):
        raise RuntimeError("接口返回错误:%s" % (j.get("msg") or j.get("code")))
    title = j.get("title") or ""
    return (("# " + title + "\n\n") if title else "") + (j.get("content") or "")


def _looks_like_url(s):
    """判断输入是网址还是搜索问题。含空格/中文 => 当作问题搜索。"""
    s = (s or "").strip()
    if s.startswith(("http://", "https://")):
        return True
    if any(ch.isspace() for ch in s):
        return False
    return ("." in s) and all(ord(c) < 128 for c in s) and bool(
        re.match(r"^[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+$", s))


def agentic_search(query, on_progress=None, timeout=300, retry=True):
    """不填网址、只给问题时: 调 WorkBuddy 的联网深度研究(domain_search, SSE 流式),
    返回综合答案(含参考来源)。"""
    tok, uid = extract_token()
    headers = {
        "Content-Type": "application/json", "Authorization": "Bearer " + tok,
        "X-Conversation-Request-ID": uuid.uuid4().hex,
    }
    body = json.dumps({"query": query, "search_mode": 2, "stream": True,
                       "biz_via": "public"}).encode("utf-8")
    req = urllib.request.Request(ENDPOINT + AGENTIC_SEARCH_PATH, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 绕过本机代理
    try:
        resp = opener.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and retry:
            extract_token(force=True)
            return agentic_search(query, on_progress, timeout, retry=False)
        raise RuntimeError("HTTP %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
    synthesis, event, data_lines = "", None, []
    try:
        for bline in resp:
            line = bline.decode("utf-8", "replace").rstrip("\r\n")
            if line == "":
                data = "\n".join(data_lines)
                if event == "tool_call":
                    try:
                        if on_progress: on_progress("🔍 正在检索:" + (json.loads(data).get("tool") or ""))
                    except Exception: pass
                elif event == "tool_result":
                    try:
                        j = json.loads(data); ic = j.get("items_count"); st = j.get("status")
                        if on_progress:
                            on_progress(("✅ %s 返回 %s 条结果" % (j.get("tool"), ic)) if (st == "OK" and ic is not None)
                                        else ("✅ %s 完成" % j.get("tool") if st == "OK" else "⚠️ %s:%s" % (j.get("tool"), st)))
                    except Exception: pass
                elif event == "done":
                    try:
                        synthesis = (json.loads(data).get("synthesis") or {}).get("content") or ""
                    except Exception: pass
                event, data_lines = None, []
                continue
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].lstrip(" "))
    finally:
        try: resp.close()
        except Exception: pass
    if not synthesis:
        raise RuntimeError("搜索未返回结果(可能超时或该问题无结果)")
    return synthesis


# ---------- GUI ----------
class App:
    def __init__(self, root):
        self.root = root
        root.title("WorkBuddy 网页读取 / 联网搜索")
        root.geometry("880x640")
        top = ttk.Frame(root, padding=10); top.pack(fill="x")
        ttk.Label(top, text="网址/问题:").pack(side="left")
        self.url = ttk.Entry(top); self.url.pack(side="left", fill="x", expand=True, padx=6)
        self.url.insert(0, "www.guixi.gov.cn")
        self.url.bind("<Return>", lambda e: self.go())
        self.btn = ttk.Button(top, text="读取/搜索", command=self.go); self.btn.pack(side="left")
        pf = ttk.Frame(root, padding=(10, 0)); pf.pack(fill="x")
        ttk.Label(pf, text="要求(仅读网页时):").pack(side="left")
        self.prompt = ttk.Entry(pf); self.prompt.pack(side="left", fill="x", expand=True, padx=6)
        self.prompt.insert(0, "提取并返回该网页的主要正文内容")
        self.status = ttk.Label(root, text="就绪 · 填网址=读网页;直接输入问题=联网深度搜索。首次会自动取登录凭证(不开调试端口)",
                                anchor="w", padding=(12, 4), foreground="#666")
        self.status.pack(fill="x")
        self.out = scrolledtext.ScrolledText(root, wrap="word", font=("Consolas", 10))
        self.out.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def set_status(self, t, color="#666"):
        self.status.config(text=t, foreground=color); self.root.update_idletasks()

    def go(self):
        text = self.url.get().strip()
        if not text:
            self.set_status("请输入网址,或直接输入要搜索的问题", "#c33")
            return
        prompt = self.prompt.get().strip() or "提取并返回该网页的主要正文内容"
        is_url = _looks_like_url(text)
        self.btn.config(state="disabled"); self.out.delete("1.0", "end")
        if is_url:
            self.set_status("读取网页中…（首次会先获取账号凭证，约数秒）", "#0a6")
        else:
            self.set_status("联网深度搜索中…（多源研究，可能数十秒到几分钟）", "#0a6")

        def prog(msg):
            self.root.after(0, lambda: self.set_status(msg, "#0a6"))

        def work():
            try:
                md = webfetch(text, prompt) if is_url else agentic_search(text, on_progress=prog)
                self.root.after(0, lambda: self.done(md))
            except Exception as e:
                msg = str(e)
                self.root.after(0, lambda: self.fail(msg))
        threading.Thread(target=work, daemon=True).start()

    def done(self, md):
        self.out.insert("1.0", md or "(无内容)")
        self.set_status("完成", "#0a6"); self.btn.config(state="normal")

    def fail(self, msg):
        self.out.insert("1.0", "出错:\n" + msg)
        self.set_status("出错:" + msg[:90], "#c33"); self.btn.config(state="normal")


def _selftest():
    import tempfile, traceback
    out = os.path.join(tempfile.gettempdir(), "wb_selftest.txt")
    try:
        exe = find_workbuddy_app_exe()
        md = webfetch("www.guixi.gov.cn", "列出主要栏目")
        res = {"ok": True, "exe": exe, "len": len(md), "head": md[:120]}
    except Exception as e:
        res = {"ok": False, "err": str(e), "trace": traceback.format_exc()[-800:]}
    with open(out, "w", encoding="utf-8") as f:
        f.write(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res.get("ok") else 1)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:]).strip()
        if _looks_like_url(query):
            print(webfetch(query, "提取并返回该网页的主要正文内容"))
        else:
            print(agentic_search(query, on_progress=lambda m: print(m, file=sys.stderr)))
        sys.exit(0)
    import tkinter as tk
    from tkinter import ttk, scrolledtext
    root = tk.Tk()
    try:
        from tkinter import font as _f
        _f.nametofont("TkDefaultFont").configure(family="Microsoft YaHei UI", size=10)
    except Exception:
        pass
    App(root)
    root.mainloop()
