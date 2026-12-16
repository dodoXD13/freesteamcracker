#!/usr/bin/env python3
"""FreeSteamCracker — paste an App ID or a Steam store link."""

import ctypes, json, os, re, shutil, subprocess, sys, tempfile, threading, time
import traceback, urllib.error, urllib.parse, urllib.request, winreg, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}

SOURCES = [
    "steamtoolsapp/ManifestHub",
    "manilua-hub/ManifestHub3",
    "steamtools-games/ManifestHub3",
    "Steam-lua/ManifestHub",
    "onlydead796/ManifestHub",
    "Luoyanglaok/ManifestHub3",
    "SteamAutoCracks/ManifestHub",
]
SFF_REPO = "Midrags/SFF"
STEAM64 = 76561197960265728
WORKERS = 16
DLC_CAP = 40
APPNAME = "FreeSteamCracker"

TTY = bool(getattr(sys.stdout, "isatty", lambda: False)())
Y, G, R, D, X = ("\033[93m", "\033[92m", "\033[91m", "\033[2m", "\033[0m") if TTY else ("",) * 5

HOME = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "freesteamcracker"
STATE, NAMES, APPLIST, SRCCACHE = (HOME / "state.json", HOME / "names.json",
                                   HOME / "applist.json", HOME / "sources.json")
SCRIPT = Path(sys.argv[0]).resolve() if sys.argv and Path(sys.argv[0]).is_file() else Path.cwd() / "freesteamcracker.py"
LOG = SCRIPT.parent / "freesteamcracker.log"
POOL = ThreadPoolExecutor(max_workers=WORKERS)
DEAD = set()

ENGINES = {
    "LumaCore": {"repo": "drappula/LumaCore", "dlls": ["dwmapi.dll", "LumaCore.dll"],
                 "marker": "lumacore", "fb": "LumaCore"},
    "BetterSteamTools": {"repo": "madoiscool/BetterSteamTools",
                         "dlls": ["dwmapi.dll", "xinput1_4.dll", "OpenSteamTool.dll"],
                         "marker": "opensteamtool", "fb": None},
}
ORDER = list(ENGINES)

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
        subprocess.run(["cmd", "/c", "cls"], shell=False)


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
        sys.exit("Run as a saved .py file, not Thonny's inline mode.")
    if ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, subprocess.list2cmdline(sys.argv), os.getcwd(), 1) <= 32:
        sys.exit("UAC cancelled.")
    sys.exit(0)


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
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return None
    m = re.search(r'"steam\.exe","(\d+)"', out, re.I)
    return m.group(1) if m else None


def scan():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe", "/M"],
                             capture_output=True, text=True, timeout=25).stdout.lower()
    except Exception:
        return False
    return any(e["marker"] in out for e in ENGINES.values())


def loaded():
    p = pid()
    if not p:
        return False
    st = jload(STATE)
    if st.get("pid") == p and st.get("loaded"):
        return True
    if not scan():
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


def steam():
    c = []
    for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
        try:
            with winreg.OpenKey(hive, key) as k:
                for n in ("SteamPath", "InstallPath"):
                    try:
                        c.append(Path(winreg.QueryValueEx(k, n)[0]))
                    except OSError:
                        pass
        except OSError:
            pass
    c += [Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam",
          Path(r"C:\Program Files\Steam")]
    for p in c:
        try:
            if (p / "steam.exe").is_file():
                return p.resolve()
        except OSError:
            pass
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


def api(url):
    return json.loads(http(url).decode())


def why(e):
    if isinstance(e, urllib.error.HTTPError):
        return {404: "not found", 403: "rate limit", 429: "rate limit",
                500: "server error"}.get(e.code, f"HTTP {e.code}")
    return str(e)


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
    subprocess.Popen([str(st / "steam.exe")], cwd=str(st))
    until(lambda: bool(pid()), 45)


def cache_dir(st):
    return st / "appcache" / "librarycache"


def clear_cache(st):
    c = cache_dir(st)
    if c.is_dir():
        for f in c.iterdir():
            try:
                if f.is_file():
                    f.unlink()
            except OSError:
                pass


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
    info = st / "appcache" / "appinfo.vdf"
    if info.is_file():
        try:
            if pat.search(info.read_bytes().decode("latin-1")):
                return True
        except OSError:
            pass
    return False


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
    tmp.write_bytes(data)
    os.replace(tmp, path)


def resolve(a):
    """First source with a real lua wins. Dead repos are skipped for the session."""
    cache = jload(SRCCACHE)
    order = list(SOURCES)
    if a in cache and cache[a] in order:
        order.remove(cache[a])
        order.insert(0, cache[a])
    for repo in order:
        if repo in DEAD:
            continue
        try:
            t = api(f"https://api.github.com/repos/{repo}/git/trees/{a}?recursive=1")
        except urllib.error.HTTPError as e:
            if e.code in (404, 409):
                continue
            DEAD.add(repo)
            continue
        except Exception:
            DEAD.add(repo)
            continue
        files = [n for n in t.get("tree", []) if n.get("type") == "blob"]
        if not files or not any(n["path"].lower().endswith(".lua") for n in files):
            continue
        if cache.get(a) != repo:
            cache[a] = repo
            jsave(SRCCACHE, cache)
        return repo, files
    return None, None


def place(st, a, repo, files, spin=None):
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


def complete(st, e):
    return all((st / d).is_file() for d in ENGINES[e]["dlls"])


def any_complete(st):
    return any(complete(st, e) for e in ENGINES)


def active(st):
    for e in ENGINES:
        if complete(st, e):
            return e
    return None


def sff(folder, dll):
    try:
        for i in api(f"https://api.github.com/repos/{SFF_REPO}/contents/{folder}"):
            if i.get("name", "").lower() == dll.lower() and i.get("download_url"):
                return http(i["download_url"])
    except Exception:
        pass
    return None


def install_engine(st, only=None):
    for e in ([only] if only else ORDER):
        d = ENGINES[e]
        say(f"installing {e}")
        try:
            rel = api(f"https://api.github.com/repos/{d['repo']}/releases/latest")
        except Exception as ex:
            warn(f"{e}: {why(ex)}")
            continue
        zips = [a for a in rel.get("assets", []) if a["name"].lower().endswith(".zip")]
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
            pairs = []
            stamp = time.strftime("%Y%m%d-%H%M%S")
            for x in d["dlls"]:
                dst = st / x
                if dst.exists():
                    try:
                        shutil.copy2(dst, st / f"{x}.bak-{stamp}")
                    except OSError:
                        pass
                pairs.append((found[x.lower()], dst))
            try:
                for s, t in pairs:
                    shutil.copy2(s, t)
            except PermissionError:
                stop(st)
                for s, t in pairs:
                    shutil.copy2(s, t)
            jsave(STATE, {})
            ok(f"{e} installed")
            return True
        except Exception as ex:
            warn(f"{e}: {why(ex)}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return False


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


def ready(st):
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


def add(st, a):
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_name = ex.submit(name, a)
        f_dlc = ex.submit(dlcs, a)
        repo, files = resolve(a)
        nm = f_name.result()
        dl = f_dlc.result()

    print(f"{Y}  {a} — {nm}{X}")

    if not files:
        bad("not in any source")
        try:
            subprocess.run("clip", input=a, text=True, shell=True, timeout=10)
            say("id copied — manifesthub.uk or manifestlua.blog")
        except Exception:
            pass
        return False
    if repo != SOURCES[0]:
        say(f"source: {repo}")

    preflight(st, files)

    with Spin("downloading") as sp:
        got = place(st, a, repo, files, sp)
    if got == 0:
        bad("nothing downloaded")
        return False
    if not any((d / f"{a}.lua").is_file() for d in lua_dirs(st)):
        bad("lua missing - no licence possible")
        return False

    if until(lambda: knows(st, a), 4):
        if (n := clean_dupes(st)):
            say(f"{n} duplicate copy(ies) removed")
        prune(st)
        ok("in library")
        if dl:
            add_dlcs(st, dl)
        return True

    if not loaded():
        say("injector not loaded")
        if not inject_engine(st):
            stop(st)
            start(st)
            until(loaded, 45)
        if until(lambda: knows(st, a), 6):
            if (n := clean_dupes(st)):
                say(f"{n} duplicate copy(ies) removed")
            prune(st)
            ok("in library")
            if dl:
                add_dlcs(st, dl)
            return True

    say("writing library entry directly")
    write_acf(st, a, nm)
    if until(lambda: knows(st, a), 6):
        if (n := clean_dupes(st)):
            say(f"{n} duplicate copy(ies) removed")
        prune(st)
        ok("in library")
        if dl:
            add_dlcs(st, dl)
        return True

    ok("added — restart Steam if the tile isn't there")
    if dl:
        add_dlcs(st, dl)
    return True


def add_dlcs(st, lst):
    todo = [d for d in lst if not added(st, d)]
    if not todo:
        return
    for i, d in enumerate(todo, 1):
        try:
            repo, f = resolve(d)
            if f:
                place(st, d, repo, f)
        except Exception:
            pass
        print(f"\r  {D}DLC {i}/{len(todo)}{X}", end="", flush=True)
    print()
    clean_dupes(st)
    prune(st)


# --------------------------------------------------------------- input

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


def screen(account, counter):
    clear()
    print(f"{Y}{APPNAME}{X}  {D}{account}  {counter}{X}\n")


def main():
    if os.name != "nt":
        sys.exit("Windows only.")
    ansi()
    if not admin():
        print("elevating...", flush=True)
        elevate()

    st = steam()
    if not st:
        sys.exit("Steam not found.")

    account = "?"
    lu = st / "config" / "loginusers.vdf"
    if lu.is_file():
        for sid, blk in re.findall(r'"(\d{17})"\s*\{([^}]*)\}', lu.read_text(errors="ignore"), re.S):
            if re.search(r'"MostRecent"\s+"1"', blk):
                p = re.search(r'"PersonaName"\s+"([^"]*)"', blk)
                account = f"{p.group(1) if p else '?'} [{int(sid) - STEAM64}]"
                break

    clear()
    print(f"{Y}{APPNAME}{X}  {D}{account}{X}")
    with Spin("starting engine"):
        if not ready(st):
            warn("no injector — adds may fail")

    a_ok = a_bad = 0
    while True:
        screen(account, f"+{a_ok}  fail {a_bad}")
        try:
            raw = input(f"{Y}App ID:{X} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue

        ids = [i for i in (extract(t) for t in re.split(r"[,\s]+", raw)) if i]
        if not ids:
            clear()
            print(f"{Y}{APPNAME}{X}  {D}{account}{X}\n")
            bad(f"no app id in: {raw}")
            input(f"\n{D}enter{X} ")
            continue

        clear()
        print(f"{Y}{APPNAME}{X}  {D}{account}{X}\n")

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
        input(f"\n{D}enter for next{X} ")

    print(f"\n{a_ok} added, {a_bad} failed. Log: {LOG}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print(f"{R}crash{X}")
        traceback.print_exc()
        log(traceback.format_exc())
        input("\nEnter to close...")