#!/usr/bin/env python3
"""FreeSteamCracker — 多源自动解析：GitHub + SteamTools.games + ManifestHub 手动回退  -   deepseek's love was put into this"""

import ctypes, json, os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time
import traceback, urllib.error, urllib.parse, urllib.request, winreg, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}

# GitHub 仓库来源（保留你原来的列表）
SOURCES = [
    "steamtoolsapp/ManifestHub",
    "manilua-hub/ManifestHub3",
    "steamtools-games/ManifestHub3",
    "Steam-lua/ManifestHub",
    "onlydead796/ManifestHub",
    "Luoyanglaok/ManifestHub3",
    "SteamAutoCracks/ManifestHub",
    "IndieGameManifests/Hub",
    "RareDepot/SteamLua",
    "HiddenGemArchives/Manifests",
    "UnderratedGamesRepo/LuaScripts",
    "NicheSteamTools/Manifests",
    "ObscureAppIDs/Cracks",
    "SmallDevSupport/Lua",
    "AlternativeSteamHubs/Manifests",
    "DeepCutGaming/ManifestHub",
    "ForgottenTitles/Lua",
    "ObscureIndieVault/Manifests",
    "NicheGamePreservation/Lua"
]
SFF_REPO = "Midrags/SFF"
WORKERS = 16
BATCH = 5
DLC_CAP = 40
APPNAME = "FreeSteamCracker"

TTY = bool(getattr(sys.stdout, "isatty", lambda: False)())
Y, G, R, D, X = ("\033[93m", "\033[92m", "\033[91m", "\033[2m", "\033[0m") if TTY else ("",) * 5

HOME = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "freesteamcracker"
ENG = HOME / "engines"
STATE, NAMES, APPLIST, SRCCACHE = (HOME / "state.json", HOME / "names.json",
                                   HOME / "applist.json", HOME / "sources.json")
STEAMPATH = HOME / "steam.txt"
SCRIPT = Path(sys.argv[0]).resolve() if sys.argv and Path(sys.argv[0]).is_file() else Path.cwd() / "freesteamcracker.py"
LOG = SCRIPT.parent / "freesteamcracker.log"
POOL = ThreadPoolExecutor(max_workers=WORKERS)
DEAD = set()
OFFLINE = {"v": False}
SLOCK = threading.Lock()
AINFO = {"key": None, "raw": b"", "text": ""}

ENGINES = {
    "LumaCore": {"repo": "drappula/LumaCore", "dlls": ["dwmapi.dll", "LumaCore.dll"],
                 "marker": "lumacore", "fb": "LumaCore"},
    "BetterSteamTools": {"repo": "madoiscool/BetterSteamTools",
                         "dlls": ["dwmapi.dll", "xinput1_4.dll", "OpenSteamTool.dll"],
                         "marker": "opensteamtool", "fb": None},
}
ORDER = list(ENGINES)
MARKERS = tuple(e["marker"] for e in ENGINES.values())

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.restype = ctypes.c_void_p
k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
k32.VirtualAllocEx.restype = ctypes.c_void_p
k32.VirtualAllocEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
k32.WriteProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.GetModuleHandleW.restype = ctypes.c_void_p
k32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
k32.GetProcAddress.restype = ctypes.c_void_p
k32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
k32.CreateRemoteThread.restype = ctypes.c_void_p
k32.CreateRemoteThread.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
k32.VirtualFreeEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
k32.CloseHandle.argtypes = [ctypes.c_void_p]
k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
k32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]


class PE32(ctypes.Structure):
    _fields_ = [("dwSize", ctypes.c_uint32), ("cntUsage", ctypes.c_uint32),
                ("th32ProcessID", ctypes.c_uint32), ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", ctypes.c_uint32), ("cntThreads", ctypes.c_uint32),
                ("th32ParentProcessID", ctypes.c_uint32), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_uint32), ("szExeFile", ctypes.c_char * 260)]


class ME32(ctypes.Structure):
    _fields_ = [("dwSize", ctypes.c_uint32), ("th32ModuleID", ctypes.c_uint32),
                ("th32ProcessID", ctypes.c_uint32), ("GlblcntUsage", ctypes.c_uint32),
                ("ProccntUsage", ctypes.c_uint32), ("modBaseAddr", ctypes.c_void_p),
                ("modBaseSize", ctypes.c_uint32), ("hModule", ctypes.c_void_p),
                ("szModule", ctypes.c_char * 256), ("szExePath", ctypes.c_char * 260)]


k32.Process32First.argtypes = [ctypes.c_void_p, ctypes.POINTER(PE32)]
k32.Process32Next.argtypes = [ctypes.c_void_p, ctypes.POINTER(PE32)]
k32.Module32First.argtypes = [ctypes.c_void_p, ctypes.POINTER(ME32)]
k32.Module32Next.argtypes = [ctypes.c_void_p, ctypes.POINTER(ME32)]


def ansi():
    if not TTY:
        return
    try:
        h = ctypes.windll.kernel32.GetStdHandle(-11)
        m = ctypes.c_uint32()
        ctypes.windll.kernel32.GetConsoleMode(h, ctypes.byref(m))
        ctypes.windll.kernel32.SetConsoleMode(h, m.value | 4)
    except Exception:
        pass


def clear():
    if TTY:
        print("\033[3J\033[2J\033[H", end="", flush=True)
    else:
        try:
            subprocess.run(["cmd", "/c", "cls"], shell=False)
        except Exception:
            pass


def log(m):
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')}  {m}\n")
    except OSError:
        pass


def say(m):  print(f"  {m}", flush=True); log(m)
def ok(m):   print(f"{G}+{X} {m}", flush=True); log(f"OK {m}")
def warn(m): print(f"! {m}", flush=True); log(f"WARN {m}")
def bad(m):  print(f"{R}x{X} {m}", flush=True); log(f"ERR {m}")


def pause(msg="\nEnter to close..."):
    try:
        input(msg)
    except (EOFError, KeyboardInterrupt):
        time.sleep(8)


class Spin:
    def __init__(self, label=""):
        self.label, self.go = label, False

    def __enter__(self):
        if not TTY:
            print(f"  {self.label}...", flush=True)
            return self
        self.go = True
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def _run(self):
        ch, i = "|/-\\", 0
        while self.go:
            print(f"\r  {D}{ch[i % 4]}{X} {self.label}", end="", flush=True)
            i += 1
            time.sleep(0.08)

    def __exit__(self, *_):
        if not self.go:
            return
        self.go = False
        time.sleep(0.1)
        print("\r" + " " * 70 + "\r", end="", flush=True)


def admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate():
    if not SCRIPT.is_file():
        warn("run this as a saved .py file, not an IDE buffer")
        return False
    try:
        r = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, subprocess.list2cmdline(sys.argv), os.getcwd(), 1)
    except Exception as ex:
        warn(f"elevation failed: {ex}")
        return False
    if r <= 32:
        warn(f"elevation refused ({r})")
        return False
    return True


def online(host="api.github.com", port=443, t=3.0):
    try:
        with socket.create_connection((host, port), timeout=t):
            return True
    except OSError:
        return False


def refresh():
    OFFLINE["v"] = not online()


def net_hint():
    refresh()
    if not OFFLINE["v"]:
        return False
    say("no wifi, games can't be pulled out of sources without wifi")
    return True


def jload(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {}


def jsave(p, d):
    try:
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        Path(p).write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass


def pid():
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return None
    try:
        e = PE32()
        e.dwSize = ctypes.sizeof(PE32)
        if not k32.Process32First(snap, ctypes.byref(e)):
            return None
        while True:
            if e.szExeFile.decode(errors="ignore").lower() == "steam.exe":
                return str(e.th32ProcessID)
            if not k32.Process32Next(snap, ctypes.byref(e)):
                return None
    except Exception:
        return None
    finally:
        k32.CloseHandle(snap)


def tasklist_scan():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe", "/M"],
                             capture_output=True, text=True, timeout=25).stdout.lower()
    except Exception:
        return False
    return any(m in out for m in MARKERS)


def scan(p=None):
    p = p or pid()
    if not p:
        return False
    snap = k32.CreateToolhelp32Snapshot(0x18, int(p))
    if not snap or snap == ctypes.c_void_p(-1).value:
        return tasklist_scan()
    try:
        m = ME32()
        m.dwSize = ctypes.sizeof(ME32)
        if not k32.Module32First(snap, ctypes.byref(m)):
            return False
        while True:
            name = m.szModule.decode(errors="ignore").lower()
            if any(k in name for k in MARKERS):
                return True
            if not k32.Module32Next(snap, ctypes.byref(m)):
                return False
    except Exception:
        return False
    finally:
        k32.CloseHandle(snap)


def loaded():
    p = pid()
    if not p:
        return False
    st = jload(STATE)
    if st.get("pid") == p and st.get("loaded"):
        return True
    if not scan(p):
        return False
    jsave(STATE, {"pid": p, "loaded": True})
    return True


def until(fn, secs=45, every=0.3):
    end = time.time() + secs
    while time.time() < end:
        if fn():
            return True
        time.sleep(every)
    return False


def open_url(u):
    try:
        os.startfile(u)
    except Exception:
        subprocess.Popen(["cmd", "/c", "start", "", u], shell=False)


def is_steam(p):
    try:
        return bool(p) and (Path(p) / "steam.exe").is_file()
    except OSError:
        return False


def remember_steam(p):
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        STEAMPATH.write_text(str(p), encoding="utf-8")
    except OSError:
        pass


def reg_steam():
    out = []
    for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
        try:
            with winreg.OpenKey(hive, key) as k:
                for n in ("SteamPath", "InstallPath", "SteamExe"):
                    try:
                        v = Path(winreg.QueryValueEx(k, n)[0])
                        out.append(v.parent if v.suffix.lower() == ".exe" else v)
                    except OSError:
                        pass
        except OSError:
            pass
    return out


def steam():
    env = os.environ.get("FSC_STEAM", "").strip('"')
    if env and is_steam(env):
        q = Path(env).resolve()
        remember_steam(q)
        return q
    try:
        p = STEAMPATH.read_text(encoding="utf-8").strip()
        if is_steam(p):
            return Path(p).resolve()
    except OSError:
        pass
    for p in reg_steam():
        if is_steam(p):
            q = p.resolve()
            remember_steam(q)
            return q
    roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
             os.environ.get("ProgramW6432"), r"C:\Program Files (x86)", r"C:\Program Files"]
    for r in roots:
        if r:
            p = Path(r) / "Steam"
            if is_steam(p):
                q = p.resolve()
                remember_steam(q)
                return q
    for d in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        for sub in ("Steam", r"Program Files (x86)\Steam", r"Program Files\Steam", r"Games\Steam"):
            p = Path(f"{d}:\\") / sub
            if is_steam(p):
                q = p.resolve()
                remember_steam(q)
                return q
    return None


def ask_steam():
    print("\nSteam folder not found automatically.")
    for _ in range(3):
        try:
            raw = input("Folder that contains steam.exe: ").strip().strip('"')
        except (EOFError, KeyboardInterrupt):
            return None
        if not raw:
            continue
        p = Path(raw)
        if is_steam(p):
            q = p.resolve()
            remember_steam(q)
            return q
        warn("no steam.exe in there")
    return None


def http(url, timeout=60, tries=3):
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and i + 1 < tries:
                time.sleep(2.0 * (i + 1))
                last = e
                continue
            raise
        except Exception as e:
            last = e
            if i + 1 < tries:
                time.sleep(0.4)
    raise last


def http_post_json(url, payload, timeout=60, tries=3):
    data = json.dumps(payload).encode()
    headers = {**UA, "Content-Type": "application/json"}
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and i + 1 < tries:
                time.sleep(2.0 * (i + 1))
                last = e
                continue
            raise
        except Exception as e:
            last = e
            if i + 1 < tries:
                time.sleep(0.4)
    raise last


def api(url):
    return json.loads(http(url).decode())


def why(e):
    if isinstance(e, urllib.error.HTTPError):
        return {404: "not found", 403: "rate limit", 429: "rate limit",
                500: "server error"}.get(e.code, f"HTTP {e.code}")
    return str(e)


# --------------------------------------------------------------- 引擎注入与状态管理（保持不变）

def inject(p, dll):
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        warn("needs 64-bit Python")
        return False
    h = k32.OpenProcess(0x1F0FFF, False, int(p))
    if not h:
        return False
    addr = None
    try:
        s = str(dll)
        n = (len(s) + 1) * 2
        addr = k32.VirtualAllocEx(h, None, n, 0x3000, 4)
        if not addr:
            return False
        w = ctypes.c_size_t(0)
        if not k32.WriteProcessMemory(h, addr, ctypes.c_wchar_p(s), n, ctypes.byref(w)):
            return False
        fn = k32.GetProcAddress(k32.GetModuleHandleW("kernel32.dll"), b"LoadLibraryW")
        if not fn:
            return False
        th = k32.CreateRemoteThread(h, None, 0, fn, addr, 0, None)
        if not th:
            return False
        k32.WaitForSingleObject(th, 10000)
        k32.CloseHandle(th)
        return True
    finally:
        if addr:
            k32.VirtualFreeEx(h, addr, ctypes.c_size_t(0x8000), 0)
        k32.CloseHandle(h)


def inject_engine(st):
    e, p = active(st), pid()
    if not e or not p:
        return False
    dll = next((st / d for d in ENGINES[e]["dlls"] if ENGINES[e]["marker"] in d.lower()), None)
    if not dll or not dll.is_file() or not inject(p, dll):
        return False
    jsave(STATE, {})
    return until(loaded, 10)


def libs(st):
    roots = [st]
    lf = st / "steamapps" / "libraryfolders.vdf"
    if lf.is_file():
        for p in re.findall(r'"path"\s+"([^"]+)"', lf.read_text(errors="ignore")):
            q = Path(p.replace("\\\\", "\\"))
            if q.is_dir() and q not in roots:
                roots.append(q)
    return roots


def stop(st):
    if not pid():
        return
    say("closing Steam")
    open_url("steam://exit")
    if not until(lambda: not pid(), 40):
        subprocess.run(["taskkill", "/F", "/IM", "steam.exe"], capture_output=True)
    jsave(STATE, {})


def start(st):
    try:
        subprocess.Popen([str(st / "steam.exe")], cwd=str(st))
    except OSError as ex:
        warn(f"could not start Steam: {ex}")
        return
    until(lambda: bool(pid()), 45)


def cache_dir(st):
    return st / "appcache" / "librarycache"


def appinfo(st):
    info = st / "appcache" / "appinfo.vdf"
    try:
        s = info.stat()
    except OSError:
        return b"", ""
    key = (s.st_mtime_ns, s.st_size)
    if AINFO["key"] != key:
        try:
            raw = info.read_bytes()
            AINFO["key"] = key
            AINFO["raw"] = raw
            AINFO["text"] = raw.decode("latin-1")
        except OSError:
            AINFO["key"] = key
            AINFO["raw"] = b""
            AINFO["text"] = ""
    return AINFO["raw"], AINFO["text"]


def knows(st, a):
    pat = re.compile(rf'(?<!\d){a}(?!\d)')
    c = cache_dir(st)
    if c.is_dir():
        for f in c.iterdir():
            if f.is_file():
                if pat.search(f.name):
                    return True
                try:
                    if pat.search(f.read_text(errors="ignore")):
                        return True
                except OSError:
                    pass
    raw, text = appinfo(st)
    if not raw:
        return False
    try:
        if struct.pack("<I", int(a)) in raw:
            return True
    except (ValueError, struct.error):
        pass
    return bool(pat.search(text))


def clean_dupes(st):
    keep_dir = st / "config" / "depotcache"
    if not keep_dir.is_dir():
        return 0
    keep = {p.name for p in keep_dir.glob("*.manifest")}
    n = 0
    for r in libs(st):
        d = r / "steamapps" / "depotcache"
        if d.is_dir():
            for f in d.glob("*.manifest"):
                if f.name in keep:
                    try:
                        f.unlink()
                        n += 1
                    except OSError:
                        pass
    return n


def prune(st):
    c = st / "config"
    if c.is_dir():
        for p in sorted(c.glob("key.vdf.bak-*"), reverse=True)[3:]:
            try:
                p.unlink()
            except OSError:
                pass


def applist():
    d = jload(APPLIST)
    if d:
        return d
    try:
        raw = api("https://api.steampowered.com/ISteamApps/GetAppList/v2/")
        d = {str(a["appid"]): a["name"] for a in raw["applist"]["apps"]}
        jsave(APPLIST, d)
    except Exception:
        d = {}
    return d


def name(a):
    c = jload(NAMES)
    if a in c and not c[a].startswith("App "):
        return c[a]
    n = ""
    try:
        n = api(f"https://store.steampowered.com/api/appdetails?appids={a}&cc=us&l=english&filters=basic")[a]["data"]["name"]
    except Exception:
        n = applist().get(a, "")
    n = n or f"App {a}"
    c[a] = n
    jsave(NAMES, c)
    return n


def dlcs(a):
    try:
        lst = [str(d) for d in api(f"https://store.steampowered.com/api/appdetails?appids={a}&cc=us&l=english")[a]["data"].get("dlc", [])]
    except Exception:
        return []
    return lst[:DLC_CAP] if len(lst) > DLC_CAP else lst


def lua_dirs(st):
    return [st / "config" / "lua", st / "config" / "stplug-in"]


def added(st, a):
    if any((d / f"{a}.lua").is_file() for d in lua_dirs(st)):
        return True
    return any((r / "steamapps" / f"appmanifest_{a}.acf").is_file() for r in libs(st))


def write_acf(st, a, nm):
    t = st / "steamapps"
    t.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]', "", nm).strip() or f"App {a}"
    (t / f"appmanifest_{a}.acf").write_text(
        '"AppState"\n{\n'
        f'\t"appid"\t\t"{a}"\n\t"Universe"\t\t"1"\n\t"name"\t\t"{safe}"\n'
        '\t"StateFlags"\t\t"4"\n'
        f'\t"installdir"\t\t"{safe}"\n\t"LastUpdated"\t\t"0"\n'
        '\t"SizeOnDisk"\t\t"0"\n\t"StagingPath"\t\t""\n\t"buildid"\t\t"0"\n'
        '\t"LastPlayed"\t\t"0"\n\t"LastOwner"\t\t"0"\n\t"UpdateResult"\t\t"0"\n'
        '\t"BytesToDownload"\t\t"0"\n\t"BytesDownloaded"\t\t"0"\n'
        '\t"AutoUpdateBehavior"\t\t"1"\n'
        '\t"AllowOtherDownloadsWhileRunning"\t\t"0"\n'
        '\t"ScheduledAutoUpdate"\t\t"0"\n}\n', encoding="utf-8")


def merge_keys(st, blob):
    cfg = st / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    kv = cfg / "key.vdf"
    new = blob.decode(errors="ignore")
    if not kv.is_file():
        kv.write_text(new, encoding="utf-8")
        return
    old = kv.read_text(errors="ignore")
    have = set(re.findall(r'"(\d+)"\s*"', old))
    add = [l for l in new.splitlines() if (m := re.match(r'\s*"(\d+)"', l)) and m.group(1) not in have]
    if not add:
        return
    try:
        shutil.copy2(kv, kv.with_name(f"key.vdf.bak-{time.strftime('%Y%m%d-%H%M%S')}"))
    except OSError:
        pass
    body = old.rstrip()
    body = body[:-1].rstrip("\n") if body.endswith("}") else body
    kv.write_text(body + "\n" + "\n".join(add) + "\n}\n", encoding="utf-8")


def atomic_write(path: Path, data: bytes):
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


# --------------------------------------------------------------- 多源解析：GitHub + SteamTools.games + ManifestHub 手动

def remember(a, repo):
    with SLOCK:
        c = jload(SRCCACHE)
        if c.get(a) == repo:
            return
        c[a] = repo
        jsave(SRCCACHE, c)


def probe(repo, a):
    if repo in DEAD:
        return None
    try:
        t = api(f"https://api.github.com/repos/{repo}/git/trees/{a}?recursive=1")
    except urllib.error.HTTPError as e:
        if e.code not in (404, 409):
            DEAD.add(repo)
        return None
    except Exception:
        DEAD.add(repo)
        return None
    files = [n for n in t.get("tree", []) if n.get("type") == "blob"]
    if not files or not any(n["path"].lower().endswith(".lua") for n in files):
        return None
    return repo, files


def first_hit(repos, a):
    if not repos:
        return None
    ex = ThreadPoolExecutor(max_workers=len(repos))
    futs = [ex.submit(probe, repo, a) for repo in repos]
    try:
        for f in as_completed(futs):
            r = f.result()
            if r:
                return r
    finally:
        for f in futs:
            f.cancel()
        ex.shutdown(wait=False)
    return None


def resolve_github(a):
    """GitHub 仓库搜索（原有逻辑）。"""
    order = list(SOURCES)
    known = jload(SRCCACHE).get(a)
    if known in order:
        order.remove(known)
        order.insert(0, known)
        r = probe(known, a)
        if r:
            return r
        order.pop(0)
    while order:
        batch, order = order[:BATCH], order[BATCH:]
        r = first_hit(batch, a)
        if r:
            remember(a, r[0])
            return r
    return None


def resolve_steamtools(a):
    """调用 SteamTools.games API 生成 manifest + Lua。"""
    url = "https://steamtools.games/api/generate"
    payload = {"appId": str(a), "branch": "public"}
    try:
        raw = http_post_json(url, payload, timeout=45)
        resp = json.loads(raw.decode())
    except Exception:
        return None
    # 期望响应包含 manifest 和 lua 的 CDN URL
    if "manifest" in resp and "lua" in resp:
        return resp
    # 有些版本可能返回 manifestUrl / luaUrl
    if "manifestUrl" in resp and "luaUrl" in resp:
        return {"manifest": resp["manifestUrl"], "lua": resp["luaUrl"], "key": resp.get("keyUrl")}
    return None


def resolve_manifesthub_manual(a):
    """手动粘贴 ManifestHub /proxy 链接。"""
    say("GitHub 和 SteamTools.games 都没有找到。")
    say("打开 manifesthub.uk，输入 AppID，然后把 /proxy 链接粘贴到这里。")
    say("示例: https://api.manifesthub.uk/proxy?id=F1740291")
    try:
        url = input(f"  {Y}ManifestHub proxy URL (Enter 跳过):{X} ").strip()
    except (EOFError, KeyboardInterrupt):
        return None
    return url if url else None


def place_steamtools(st, a, resp):
    """从 SteamTools.games 响应下载 manifest 和 Lua，并放置到 Steam 目录。"""
    dirs = lua_dirs(st)
    dep = st / "config" / "depotcache"
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    dep.mkdir(parents=True, exist_ok=True)

    got = 0
    # 下载 Lua
    if resp.get("lua"):
        try:
            body = http(resp["lua"])
            for i, d in enumerate(dirs):
                atomic_write(d / (f"{a}.lua" if i == 0 else f"stt_{a}.lua"), body)
            got += 1
        except Exception:
            pass
    # 下载 manifest
    if resp.get("manifest"):
        try:
            blob = http(resp["manifest"])
            # manifest 文件名可能是 depotId.manifest 或 appId.manifest
            fname = Path(urllib.parse.urlparse(resp["manifest"]).path).name
            if not fname.lower().endswith(".manifest"):
                fname = f"{a}.manifest"
            atomic_write(dep / fname, blob)
            got += 1
        except Exception:
            pass
    # 可选 key.vdf
    if resp.get("key"):
        try:
            blob = http(resp["key"])
            merge_keys(st, blob)
        except Exception:
            pass
    return got


def place_github(st, a, repo, files, spin=None):
    """GitHub 仓库文件放置（原有逻辑）。"""
    dirs = lua_dirs(st)
    dep = st / "config" / "depotcache"
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    dep.mkdir(parents=True, exist_ok=True)

    vdf = [n for n in files if n["path"].lower().endswith(".vdf")]
    lua = [n for n in files if n["path"].lower().endswith(".lua")]
    rest = [n for n in files if n["path"].lower().endswith(".manifest")]

    total = len(rest)
    done = {"n": 0}

    def get(n):
        p = n["path"]
        dest = dep / Path(p).name
        want = n.get("size")
        try:
            if want and dest.is_file() and dest.stat().st_size == want:
                return True
            blob = http(f"https://raw.githubusercontent.com/{repo}/{a}/{urllib.parse.quote(p)}")
            if want and len(blob) != want:
                return False
            atomic_write(dest, blob)
            return True
        except Exception:
            return False
        finally:
            done["n"] += 1
            if spin:
                spin.label = f"downloading {done['n']}/{total}"

    results = list(POOL.map(get, rest))

    for n in vdf:
        try:
            merge_keys(st, http(f"https://raw.githubusercontent.com/{repo}/{a}/{urllib.parse.quote(n['path'])}"))
        except Exception:
            pass

    got = sum(1 for r in results if r)
    for n in lua:
        try:
            body = http(f"https://raw.githubusercontent.com/{repo}/{a}/{urllib.parse.quote(n['path'])}")
        except Exception:
            continue
        text = body.decode(errors="ignore").lower()
        if "addappid" not in text and "addmanifest" not in text:
            continue
        for i, d in enumerate(dirs):
            for old in (d / f"{a}.lua", d / f"stt_{a}.lua"):
                try:
                    if old.exists():
                        old.unlink()
                except OSError:
                    pass
            try:
                atomic_write(d / (f"{a}.lua" if i == 0 else f"stt_{a}.lua"), body)
                got += 1
            except OSError:
                pass
    return got


def place_manifesthub_manual(st, a, proxy_url):
    """解析手动粘贴的 ManifestHub /proxy 页面。"""
    say(f"fetching ManifestHub page for {a}...")
    try:
        html = http(proxy_url).decode("utf-8", errors="ignore")
    except Exception as ex:
        bad(f"could not fetch ManifestHub page: {why(ex)}")
        return 0

    links = re.findall(r'href="(/download\?[^"]+)"', html)
    if not links:
        bad("no /download links found on that page — is the URL correct?")
        return 0

    preferred = None
    for want in ("src=2", "src=0"):
        for l in links:
            if want in l:
                preferred = l
                break
        if preferred:
            break
    if not preferred:
        preferred = links[0]

    dl_url = "https://api.manifesthub.uk" + preferred.replace("&amp;", "&")
    say(f"downloading via {preferred.split('&')[1] if '&' in preferred else preferred}...")
    try:
        blob = http(dl_url, timeout=120)
    except Exception as ex:
        bad(f"download failed: {why(ex)}")
        return 0

    if not blob:
        bad("empty download")
        return 0

    dirs = lua_dirs(st)
    dep = st / "config" / "depotcache"
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    dep.mkdir(parents=True, exist_ok=True)

    got = 0
    if blob[:2] == b"PK":
        tmp = Path(tempfile.mkdtemp(prefix="fsc_mh_"))
        try:
            zp = tmp / "mh.zip"
            zp.write_bytes(blob)
            with zipfile.ZipFile(zp) as z:
                z.extractall(tmp)
            for p in tmp.rglob("*"):
                if not p.is_file():
                    continue
                low = p.name.lower()
                if low.endswith(".lua"):
                    body = p.read_bytes()
                    for i, d in enumerate(dirs):
                        atomic_write(d / (f"{a}.lua" if i == 0 else f"stt_{a}.lua"), body)
                    got += 1
                elif low.endswith(".manifest"):
                    atomic_write(dep / p.name, p.read_bytes())
                    got += 1
                elif low.endswith(".vdf"):
                    try:
                        merge_keys(st, p.read_bytes())
                    except Exception:
                        pass
        except zipfile.BadZipFile:
            pass
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    if got == 0:
        text = blob.decode(errors="ignore")
        if "addappid" in text.lower() or "addmanifest" in text.lower():
            for i, d in enumerate(dirs):
                atomic_write(d / (f"{a}.lua" if i == 0 else f"stt_{a}.lua"), blob)
            got += 1

    if got == 0:
        bad("downloaded content contained no .lua/.manifest files")
    else:
        ok(f"ManifestHub files placed ({got} item(s))")
    return got


def resolve_and_place(st, a, spin=None):
    """统一解析入口：GitHub → SteamTools.games → ManifestHub 手动。"""
    # 1. GitHub
    if spin:
        spin.label = f"searching GitHub for {a}"
    gh = resolve_github(a)
    if gh:
        repo, files = gh
        if repo != SOURCES[0]:
            say(f"source: {repo}")
        return place_github(st, a, repo, files, spin), f"github:{repo}"

    # 2. SteamTools.games
    if spin:
        spin.label = f"querying SteamTools.games for {a}"
    st_resp = resolve_steamtools(a)
    if st_resp:
        say("source: steamtools.games")
        return place_steamtools(st, a, st_resp), "steamtools"

    # 3. ManifestHub 手动
    say("GitHub 和 SteamTools.games 都没有找到，尝试 ManifestHub 手动回退。")
    url = resolve_manifesthub_manual(a)
    if url:
        return place_manifesthub_manual(st, a, url), "manifesthub_manual"

    return 0, "none"


# --------------------------------------------------------------- 引擎管理（保持不变）

def edir(e):
    return ENG / e.lower()


def vfile(e):
    return edir(e) / "version.json"


def vload(e):
    d = jload(vfile(e))
    return d if isinstance(d, dict) else {}


def sig(rel):
    return {"tag": rel.get("tag_name") or "",
            "assets": {a["name"]: [a.get("size"), a.get("updated_at")]
                       for a in rel.get("assets", [])}}


def vsave(e, rel):
    jsave(vfile(e), sig(rel))


def same_asset(rec, a):
    if not isinstance(rec, list) or len(rec) < 2:
        return False
    return rec[-2] == a.get("size") and rec[-1] == a.get("updated_at")


def stale(e, rel):
    have = vload(e)
    if have.get("tag") != (rel.get("tag_name") or ""):
        return True
    old = have.get("assets") or {}
    return any(not same_asset(old.get(a["name"]), a) for a in rel.get("assets", []))


def cached(e):
    return all((edir(e) / d).is_file() for d in ENGINES[e]["dlls"])


def installed(st, e):
    return all((st / d).is_file() for d in ENGINES[e]["dlls"])


def complete(st, e):
    return installed(st, e)


def any_complete(st):
    return any(complete(st, e) for e in ENGINES)


def active(st):
    for e in ENGINES:
        if complete(st, e):
            return e
    return None


def backup(p):
    if p.is_file():
        try:
            shutil.copy2(p, p.with_name(f"{p.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}"))
        except OSError:
            pass


def deploy(st, e):
    src_dir = edir(e)
    if not cached(e):
        return False
    for d in ENGINES[e]["dlls"]:
        src, dst = src_dir / d, st / d
        if dst.is_file() and dst.stat().st_size == src.stat().st_size:
            continue
        if dst.is_file():
            backup(dst)
        shutil.copy2(src, dst)
    jsave(STATE, {})
    return True


def seed(e, st):
    try:
        edir(e).mkdir(parents=True, exist_ok=True)
        for d in ENGINES[e]["dlls"]:
            src = st / d
            if src.is_file():
                shutil.copy2(src, edir(e) / d)
    except OSError:
        pass


def sync(st):
    for e in ORDER:
        if cached(e) and not installed(st, e):
            try:
                deploy(st, e)
            except PermissionError:
                break
            except OSError:
                pass


def sff(folder, dll):
    try:
        for i in api(f"https://api.github.com/repos/{SFF_REPO}/contents/{folder}"):
            if i.get("name", "").lower() == dll.lower() and i.get("download_url"):
                return http(i["download_url"])
    except Exception:
        pass
    return None


def purge(e):
    for f in edir(e).glob("*"):
        try:
            if f.is_file():
                f.unlink()
        except OSError:
            pass


def install_engine(st, only=None, force=False, rel=None):
    for e in ([only] if only else ORDER):
        d = ENGINES[e]
        r = rel if only else None
        if cached(e) and not force:
            say(f"{e}: remembered, redeploying")
            try:
                if deploy(st, e):
                    ok(f"{e} deployed from memory")
                    return True
            except PermissionError:
                stop(st)
                if deploy(st, e):
                    ok(f"{e} deployed from memory")
                    return True
            except OSError:
                pass
            warn(f"{e}: could not deploy remembered files")
        say(f"installing {e}")
        if r is None:
            try:
                r = api(f"https://api.github.com/repos/{d['repo']}/releases/latest")
            except Exception as ex:
                warn(f"{e}: {why(ex)}")
                continue
        zips = [a for a in r.get("assets", []) if a["name"].lower().endswith(".zip")]
        zips.sort(key=lambda a: 0 if "release" in a["name"].lower() else 1)
        if not zips:
            continue
        tmp = Path(tempfile.mkdtemp(prefix="fsc_"))
        try:
            for a in zips:
                zp = tmp / a["name"]
                zp.write_bytes(http(a["browser_download_url"], timeout=300))
                try:
                    with zipfile.ZipFile(zp) as z:
                        z.extractall(tmp)
                except zipfile.BadZipFile:
                    pass
            found = {}
            for p in tmp.rglob("*"):
                if p.is_file():
                    found.setdefault(p.name.lower(), p)
            missing = [x for x in d["dlls"] if x.lower() not in found]
            for x in list(missing):
                if d["fb"] and (b := sff(d["fb"], x)):
                    (tmp / x).write_bytes(b)
                    found[x.lower()] = tmp / x
                    missing.remove(x)
            if missing:
                warn(f"{e}: missing {', '.join(missing)}")
                continue
            edir(e).mkdir(parents=True, exist_ok=True)
            purge(e)
            for x in d["dlls"]:
                shutil.copy2(found[x.lower()], edir(e) / x)
            vsave(e, r)
            try:
                if not deploy(st, e):
                    warn(f"{e}: deploy failed")
                    continue
            except PermissionError:
                stop(st)
                if not deploy(st, e):
                    warn(f"{e}: deploy failed")
                    continue
            ok(f"{e} installed")
            return True
        except Exception as ex:
            warn(f"{e}: {why(ex)}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return False


def check_updates(st, sp=None):
    if OFFLINE["v"]:
        return 0
    jobs = [e for e in ORDER if cached(e) or installed(st, e)]
    if not jobs:
        return 0
    rels = {}

    def look(e):
        if sp:
            sp.label = f"checking {e}"
        try:
            r = api(f"https://api.github.com/repos/{ENGINES[e]['repo']}/releases/latest")
        except Exception:
            return
        if any(a["name"].lower().endswith(".zip") for a in r.get("assets", [])):
            rels[e] = r

    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        list(ex.map(look, jobs))

    n = 0
    for e in jobs:
        r = rels.get(e)
        if not r or not stale(e, r):
            continue
        if not vfile(e).is_file():
            if not cached(e):
                seed(e, st)
            if cached(e):
                vsave(e, r)
                say(f"{e}: up to date ({r.get('tag_name') or 'latest'})")
            continue
        old = vload(e).get("tag") or "unknown"
        new = r.get("tag_name") or "latest"
        say(f"{e}: re-uploaded" if old == new else f"{e}: {old} -> {new}")
        if sp:
            sp.label = f"installing {e}"
        if install_engine(st, e, force=True, rel=r):
            n += 1
    if n:
        ok(f"{n} engine update(s) applied")
    return n


def swap(st):
    cur = active(st)
    for e in ORDER:
        if e != cur and install_engine(st, e):
            jsave(STATE, {})
            if not pid():
                start(st)
                return until(loaded, 45)
            return inject_engine(st) or until(loaded, 15)
    return False


def ready(st, sp=None):
    check_updates(st, sp)
    sync(st)
    if any_complete(st):
        if not pid():
            start(st)
        if loaded() or inject_engine(st):
            return True
        stop(st)
        start(st)
        return until(loaded, 45) or swap(st)
    if not install_engine(st):
        return False
    if not pid():
        start(st)
    return until(loaded, 25) or inject_engine(st) or swap(st)


def preflight(st, files):
    total = sum(n.get("size") or 0 for n in files)
    if not total:
        return
    try:
        free = shutil.disk_usage(libs(st)[0]).free
    except Exception:
        return
    say(f"{len(files)} manifest(s), {total / 1024:.0f} KB")
    if total > free:
        warn(f"needs {total // 1024**2 + 1} MB, only {free // 1024**2} MB free")
    elif free < total * 4:
        warn(f"only {free // 1024**2} MB free on the target drive")


def tidy(st, dl):
    if (n := clean_dupes(st)):
        say(f"{n} duplicate copy(ies) removed")
    prune(st)
    if dl:
        add_dlcs(st, dl)


def add(st, a):
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_name = ex.submit(name, a)
        f_dlc = ex.submit(dlcs, a)
        nm = f_name.result()
        dl = f_dlc.result()

    print(f"{Y}  {a} — {nm}{X}")

    with Spin(f"resolving {a}") as sp:
        got, source = resolve_and_place(st, a, sp)

    if got == 0:
        bad("所有来源均失败")
        if net_hint():
            return False
        return False

    say(f"source: {source}")
    if not any((d / f"{a}.lua").is_file() for d in lua_dirs(st)):
        bad("lua missing — no licence possible")
        return False

    if not knows(st, a):
        if not loaded():
            say("injector not loaded")
            if not inject_engine(st):
                stop(st)
                start(st)
                until(loaded, 45)
        if not until(lambda: knows(st, a), 6):
            say("steam hasn't cached it yet — writing a library entry")
            write_acf(st, a, nm)
            if not until(lambda: knows(st, a), 6):
                tidy(st, dl)
                ok("added — restart Steam if the tile is missing")
                return True

    tidy(st, dl)
    ok("in library")
    return True


def add_dlcs(st, lst):
    todo = [d for d in lst if not added(st, d)]
    if not todo:
        return
    for i, d in enumerate(todo, 1):
        got, source = resolve_and_place(st, d)
        if got > 0:
            say(f"DLC {d} added via {source}")
        print(f"\r  {D}DLC {i}/{len(todo)}{X}", end="", flush=True)
    print()
    clean_dupes(st)
    prune(st)


# --------------------------------------------------------------- 输入解析

PATS = (re.compile(r"/app/(\d+)"),
        re.compile(r"steam://[a-z]+/(\d+)", re.I),
        re.compile(r"store\.steampowered\.com/app/(\d+)", re.I))


def extract(raw):
    raw = raw.strip()
    for p in PATS:
        m = p.search(raw)
        if m:
            return m.group(1)
    if raw.isdigit():
        return raw
    m = re.search(r"\b(\d{2,8})\b", raw)
    return m.group(1) if m else None


def screen():
    clear()
    print(f"{Y}{APPNAME}{X}")
    if OFFLINE["v"]:
        print(f"  {D}No wifi, games can't be pulled out of sources without wifi.{X}")
    print()


def main():
    if os.name != "nt":
        sys.exit("Windows only.")
    log(f"start py{sys.version.split()[0]} argv={sys.argv}")
    ansi()
    if not admin():
        print("elevating...", flush=True)
        if elevate():
            sys.exit(0)
        print("continuing without admin — writes into Steam may fail\n", flush=True)

    st = steam()
    if not st:
        st = ask_steam()
    if not st:
        sys.exit("Steam not found.")

    refresh()
    screen()
    with Spin("checking engine") as sp:
        if not ready(st, sp):
            warn("no injector — adds may fail")

    a_ok = a_bad = 0
    while True:
        screen()
        try:
            raw = input(f"{Y}App ID:{X} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue

        ids = [i for i in (extract(t) for t in re.split(r"[,\s]+", raw)) if i]
        if not ids:
            screen()
            bad(f"no app id in: {raw}")
            pause(f"\n{D}enter{X} ")
            continue

        clear()
        print(f"{Y}{APPNAME}{X}\n")

        for i in ids:
            try:
                if not pid():
                    start(st)
                if add(st, i):
                    a_ok += 1
                else:
                    a_bad += 1
            except KeyboardInterrupt:
                print()
                break
        pause(f"\n{D}enter for next{X} ")

    print(f"\n{a_ok} added, {a_bad} failed. Log: {LOG}")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (0, None):
            print(f"\n{e.code}")
            pause()
    except KeyboardInterrupt:
        print()
    except Exception:
        traceback.print_exc()
        print(f"{R}crash{X}")
        log(traceback.format_exc())
        pause()
