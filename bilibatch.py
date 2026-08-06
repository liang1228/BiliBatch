"""
B站视频批量下载器 v1.0
UI 风格：Glassmorphism（仿 Quantum-Leap）
框架：customtkinter
"""
import hashlib, hmac, io, json, os, random, re, shutil, struct
import subprocess, sys, threading, time, urllib.parse, enum, dataclasses
from concurrent.futures import ThreadPoolExecutor, as_completed
import customtkinter as ctk
from tkinter import filedialog, messagebox
try:
    import requests
except ImportError:
    print("pip install requests"); sys.exit(1)

# ════════════════════════════════════════════════════════════
#  主题 & 色彩（Glassmorphism）
# ════════════════════════════════════════════════════════════

class GTheme:
    """Glassmorphism 主题，支持暗色/亮色模式"""
    _mode = "dark"

    # ── 暗色模式 ──
    _dark = {
        "BG_DEEP":  "#0a0a14", "BG_BASE": "#10101e", "BG_GLASS": "#1a1a30",
        "BG_GLASS2":"#222240", "BG_INPUT":"#16162a", "BG_HOVER":"#2a2a4a",
        "BORDER":   "#2d2d50", "BORDER_ACC":"#3a3a6a",
        "TXT":      "#e8e8f0", "TXT_DIM":"#8888aa", "TXT_MUTED":"#555570",
        "ACC":      "#00d2ff", "ACC2":"#0099ee", "ACC3":"#00ff88",
        "WARN":     "#ffaa00", "ERR":"#ff4466",
        "GLASS_BD": "#2a2a50",
    }

    # ── 亮色模式 ──
    _light = {
        "BG_DEEP":  "#f0f2f5", "BG_BASE": "#ffffff", "BG_GLASS": "#f8f9fb",
        "BG_GLASS2":"#eef0f4", "BG_INPUT":"#ffffff", "BG_HOVER":"#e8ecf0",
        "BORDER":   "#d0d5dd", "BORDER_ACC":"#b0b8c4",
        "TXT":      "#1a1d23", "TXT_DIM":"#555b66", "TXT_MUTED":"#8891a0",
        "ACC":      "#0088cc", "ACC2":"#0099ee", "ACC3":"#00aa55",
        "WARN":     "#dd8800", "ERR":"#dd2244",
        "GLASS_BD": "#d8dce4",
    }

    # 当前模式的值（类属性，通过 _apply 切换）
    BG_DEEP = BG_BASE = BG_GLASS = BG_GLASS2 = BG_INPUT = BG_HOVER = ""
    BORDER = BORDER_ACC = ""
    TXT = TXT_DIM = TXT_MUTED = ""
    ACC = ACC2 = ACC3 = ""
    WARN = YEL = ERR = ""
    GLASS_BD = ""

    @classmethod
    def apply(cls, mode: str):
        """切换主题模式: 'dark' 或 'light'"""
        cls._mode = mode
        theme = cls._dark if mode == "dark" else cls._light
        for k, v in theme.items():
            setattr(cls, k, v)
        cls.YEL = cls.WARN  # 别名
        # 同步 customtkinter 外观
        ctk.set_appearance_mode(mode)


# 初始化为暗色模式
GTheme.apply("dark")

# ════════════════════════════════════════════════════════════
#  常量 & 指纹工具（同 v1.2）
# ════════════════════════════════════════════════════════════

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
              "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": USER_AGENT, "Referer": "https://www.bilibili.com/", "Origin": "https://www.bilibili.com"}
MIXIN_KEY_ENC_TAB = [46,47,18,2,53,8,23,32,15,50,10,31,58,3,45,35,27,43,5,49,33,9,42,19,29,28,14,39,12,38,41,13,37,48,7,16,24,55,40,61,26,17,0,1,60,51,30,4,22,25,54,21,56,59,6,63,57,62,11,36,20,34,44,52]
QUALITY_MAP = {"最高画质":127,"4K":120,"1080P 高码率":116,"1080P":80,"720P":64,"480P":32,"360P":16}
_STATUS_ICON = {"waiting":"⏳","downloading":"⬇️","paused":"⏸","completed":"✅","failed":"❌","cancelled":"🚫","merging":"🔧"}

class _DebugStream:
    """把 print/stderr 同步到应用日志页，并按开关决定是否回显到终端。"""
    def __init__(self, app, original):
        self.app = app
        self.original = original
        self._buffer = ""

    def write(self, text):
        if text is None:
            return 0
        text = str(text)
        if not text:
            return 0
        if self.app._debug_console_enabled and self.original:
            try:
                self.original.write(text)
            except Exception:
                pass
        self._buffer += text.replace("\r\n", "\n").replace("\r", "\n")
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            if line.strip():
                self.app._append_debug_line(line)
        return len(text)

    def flush(self):
        if self._buffer.strip():
            self.app._append_debug_line(self._buffer)
            self._buffer = ""
        if self.original:
            try:
                self.original.flush()
            except Exception:
                pass

    def isatty(self):
        return bool(self.original and getattr(self.original, "isatty", lambda: False)())

    @property
    def encoding(self):
        return getattr(self.original, "encoding", "utf-8")

def _ts():  return int(time.time())
def _tms(): return int(time.time()*1000)
def _gen_uuid():
    import random; t=_ts()%100000; cs=list("123456789ABCDEF")+["10"]
    g=lambda n:"".join(random.choice(cs) for _ in range(n))
    return "-".join(g(p) for p in [8,4,4,4,12])+str(t).ljust(5,"0")+"infoc"
def _gen_b_lsid():
    import random
    return "".join(hex(random.randint(0,15))[2:].upper() for _ in range(8))+"_"+hex(_ts())[2:].upper()
def _rotl(x,k):
    b=bin(x)[2:].rjust(64,"0"); return int(b[k:]+b[:k],base=2)
def _mur3(src,seed):
    C1,C2,C3,C4=0x87C37B91114253D5,0x4CF5AD432745937F,0x52DCE729,0x38495AB5
    R1,R2,R3,M,MOD=27,31,33,5,1<<64; h1=h2=seed; p=0
    def fm(k):
        t=k^(k>>33); t=t*0xFF51AFD7ED558CCD%MOD; t=t^(t>>33)
        t=t*0xC4CEB9FE1A85EC53%MOD; return t^(t>>33)
    while True:
        d=src.read(16); p+=len(d)
        if len(d)==16:
            k1,k2=struct.unpack("<qq",d)
            h1^=_rotl(k1*C1%MOD,R2)*C2%MOD; h1=((_rotl(h1,R1)+h2)*M+C3)%MOD
            h2^=_rotl(k2*C2%MOD,R3)*C1%MOD; h2=((_rotl(h2,R2)+h1)*M+C4)%MOD
        elif len(d)==0:
            h1^=p; h2^=p; h1=(h1+h2)%MOD; h2=(h2+h1)%MOD
            h1=fm(h1); h2=fm(h2); return (h2<<64)|h1
        else:
            k1=k2=0
            for i in range(min(len(d),8)): k1^=int(d[i])<<(i*8)
            if len(d)>8:
                for i in range(8,len(d)): k2^=int(d[i])<<((i-8)*8)
            k1=_rotl(k1*C1%MOD,R2)*C2%MOD; h1^=k1
            if len(d)>8: k2=_rotl(k2*C2%MOD,R3)*C1%MOD; h2^=k2
def _bfp(key,seed=31):
    m=_mur3(io.BytesIO(key.encode("ascii")),seed); MOD=1<<64
    return f"{hex(m&(MOD-1))[2:]}{hex(m>>64)[2:]}"

# ════════════════════════════════════════════════════════════
#  下载项 & 状态
# ════════════════════════════════════════════════════════════

class DStatus(enum.Enum):
    WAITING="waiting"; DOWNLOADING="downloading"; MERGING="merging"
    PAUSED="paused"; COMPLETED="completed"; FAILED="failed"; CANCELLED="cancelled"

@dataclasses.dataclass
class DownloadItem:
    uid:int; bvid:str; title:str; safe_title:str
    page_name:str=""
    page_num:int=1
    cid:int=0
    status:DStatus=DStatus.WAITING; progress:float=0.0; speed:str=""
    size_str:str=""; error:str=""
    pause_ev:object=dataclasses.field(default_factory=threading.Event)
    cancel_ev:object=dataclasses.field(default_factory=threading.Event)
    def __post_init__(self): self.pause_ev.set()

# ════════════════════════════════════════════════════════════
#  Bilibili API 客户端
# ════════════════════════════════════════════════════════════

class BilibiliClient:
    def __init__(self,log_func=None):
        self.session=requests.Session(); self.session.headers.update(HEADERS)
        self.img_key=self.sub_key=""; self.log=log_func or print; self._ok=False
        self.sessdata=""  # 用户登录 cookie
        self._fetch_rate_lock=threading.Lock()
        self._next_fetch_at=0.0
    def init(self):
        """完整初始化（与原始仓库一致）：buvid3 + bili_ticket + ExClimbWuzhi + wbi keys"""
        if self._ok: return
        self.log("正在初始化...")
        # 1. buvid3
        spi=self.session.get("https://api.bilibili.com/x/frontend/finger/spi",timeout=10).json()["data"]
        for n,v in [("buvid3",spi["b_3"]),("buvid4",spi["b_4"]),("buvid_fp",_bfp(USER_AGENT)),
                     ("_uuid",_gen_uuid()),("b_lsid",_gen_b_lsid()),("b_nut",str(_ts())),
                     ("CURRENT_FNVAL","4048"),("CURRENT_QUALITY","0")]:
            self.session.cookies.set(n,v,domain=".bilibili.com",path="/")
        time.sleep(1)
        # 2. bili_ticket
        ts_val=_ts(); hs=hmac.new(b"XgwSnGZ1p",f"ts{ts_val}".encode(),hashlib.sha256).digest().hex()
        try:
            r=self.session.post("https://api.bilibili.com/bapis/bilibili.api.ticket.v1.Ticket/GenWebTicket",
                params={"key_id":"ec02","hexsign":hs,"context[ts]":str(ts_val),"csrf":""},timeout=10).json()
            if r.get("code")==0:
                self.session.cookies.set("bili_ticket",r["data"]["ticket"],domain=".bilibili.com",path="/")
                print("[init] bili_ticket OK")
        except Exception as e:
            print(f"[init] bili_ticket 失败: {e}")
        time.sleep(1)
        # 3. ExClimbWuzhi
        try:
            self.session.post("https://api.bilibili.com/x/internal/gaia-gateway/ExClimbWuzhi",
                json={"payload":json.dumps(self._ecwz(self.session.cookies.get("_uuid","")))},
                headers={**HEADERS,"Content-Type":"application/json"},timeout=10)
            print("[init] ExClimbWuzhi OK")
        except Exception as e:
            print(f"[init] ExClimbWuzhi 失败: {e}")
        time.sleep(1)
        # 4. wbi keys
        nav=self.session.get("https://api.bilibili.com/x/web-interface/nav",timeout=10).json()["data"]
        self.img_key=nav["wbi_img"]["img_url"].rsplit("/",1)[1].split(".")[0]
        self.sub_key=nav["wbi_img"]["sub_url"].rsplit("/",1)[1].split(".")[0]
        self._ok=True
        print("[init] 完成（4个API，每个间隔1s）")
    def _ecwz(self,uuid):
        return {"3064":1,"5062":str(_tms()),"03bf":"https%3A%2F%2Fwww.bilibili.com%2F","39c8":"333.1007.fp.risk",
                "34f1":"","d402":"","654a":"","6e7c":"1699x794","3c43":{"2673":0,"5766":32,"6527":0,"7003":1,"807e":1,
                "b8ce":USER_AGENT,"641c":0,"07a4":"zh-CN","1c57":32,"0bd0":20,"748e":[960,1707],"d61f":[912,1707],
                "fc9d":-480,"6aa9":"Asia/Shanghai","75b8":1,"3b21":1,"8a1c":0,"d52f":"not available","adca":"Win32",
                "80c9":[["Chrome PDF Viewer","PDF",[["application/pdf","pdf"]]]],
                "13ab":"EPQAAAAASUVORK5CYII=","bfe9":"//TgNIfAAAAAZJREFUAwBde+3wgcxEHQAAAABJRU5ErkJggg==",
                "a3c1":["extensions:ANGLE_instanced_arrays;EXT_blend_minmax"],
                "6bc5":"Google Inc. (NVIDIA)~ANGLE (NVIDIA, NVIDIA GeForce RTX 4060)",
                "ed31":0,"72bd":0,"097b":0,"52cd":[0,0,0],"a658":["Arial","Calibri","Consolas","Segoe UI","Tahoma"],
                "d02f":"124.04347527516074"},
                "54ef":json.dumps({"b_ut":"","home_version":"V8","in_new_ab":True,
                    "ab_version":{"for_ai_home_version":"V8"},"uniq_page_id":"1671272756362","is_modern":True}),
                "8b94":"","df35":uuid,"07a4":"zh-CN","5f45":None,"db46":0}
    def _enc_wbi(self,p):
        mk="".join((self.img_key+self.sub_key)[i] for i in MIXIN_KEY_ENC_TAB)[:32]
        p["wts"]=_ts(); p=dict(sorted(p.items()))
        p={k:"".join(c for c in str(v) if c not in "!'()*") for k,v in p.items()}
        q=urllib.parse.urlencode(p); p["w_rid"]=hashlib.md5((q+mk).encode()).hexdigest()
        return urllib.parse.urlencode(p)
    def get_user_name(self,mid):
        d=self.session.get(f"https://api.bilibili.com/x/web-interface/card?mid={mid}",timeout=10).json()
        return d["data"]["card"].get("name","未知") if d.get("code")==0 else "未知"
    def _build_search_params(self,pn,mid):
        return {"pn":pn,"ps":50,"tid":0,"special_type":"","order":"pubdate","mid":mid,"index":0,
                 "keyword":"","order_avoided":"true","platform":"web","web_location":"333.1387",
                 "dm_img_list":"[]","dm_img_str":"V2ViR0wgMS4wIChPcGVuR0wgRVMgMi4wIENocm9taXVtKQ",
                 "dm_cover_img_str":"QU5HTEUgKE5WSURJQSwgTlZJRElBIEdlRm9yY2UgUlRYIDQwNjAgTGFwdG9wIEdQVSAoMHgwMDAwMjhFMCkgRGlyZWN0M0QxMSB2c181XzAgcHNfNV8wLCBEM0QxMSlHb29nbGUgSW5jLiAoTlZJRElBKQ",
                 "dm_img_inter":'{"ds":[],"wh":[3688,4546,12],"of":[119,238,119]}'}

    def _fetch_one_page(self,pn,mid,page_size=50,max_retries=4):
        """拉取单页，带指数退避重试"""
        params=self._build_search_params(pn,mid)
        params["ps"]=page_size
        url=f"https://api.bilibili.com/x/space/wbi/arc/search?{self._enc_wbi(params)}"
        for att in range(max_retries):
            try:
                self._wait_fetch_slot()
                r=self.session.get(url,timeout=15)
                if r.status_code in (412,429):
                    self._set_fetch_cooldown(self._rate_limit_wait(r,att))
                    continue
                r.raise_for_status(); data=r.json()
                if data.get("code")!=0: return pn,[]
                return pn, data["data"]["list"]["vlist"]
            except requests.exceptions.HTTPError as e:
                if getattr(e.response,"status_code",None) in (412,429):
                    self._set_fetch_cooldown(self._rate_limit_wait(e.response,att)); continue
                if att<max_retries-1: self._set_fetch_cooldown(2.0)
            except Exception:
                if att<max_retries-1: self._set_fetch_cooldown(2.0)
        return pn,[]

    def _build_search_params(self, pn, mid):
        return {"pn": pn, "ps": 50, "tid": 0, "special_type": "", "order": "pubdate", "mid": mid, "index": 0,
                 "keyword": "", "order_avoided": "true", "platform": "web", "web_location": "333.1387",
                 "dm_img_list": "[]", "dm_img_str": "V2ViR0wgMS4wIChPcGVuR0wgRVMgMi4wIENocm9taXVtKQ",
                 "dm_cover_img_str": "QU5HTEUgKE5WSURJQSwgTlZJRElBIEdlRm9yY2UgUlRYIDQwNjAgTGFwdG9wIEdQVSAoMHgwMDAwMjhFMCkgRGlyZWN0M0QxMSB2c181XzAgcHNfNV8wLCBEM0QxMSlHb29nbGUgSW5jLiAoTlZJRElBKQ",
                 "dm_img_inter": '{"ds":[],"wh":[3688,4546,12],"of":[119,238,119]}'}

    def _wait_fetch_slot(self):
        """分页请求统一节流，避免连续访问触发 412。"""
        with self._fetch_rate_lock:
            wait=max(0.0,self._next_fetch_at-time.monotonic())
            if wait>0.05:
                print(f"[爬取] 请求节流，等待{wait:.1f}s...")
                time.sleep(wait)
            self._next_fetch_at=time.monotonic()+random.uniform(2.5,4.0)

    def _set_fetch_cooldown(self,seconds):
        with self._fetch_rate_lock:
            self._next_fetch_at=max(self._next_fetch_at,time.monotonic()+seconds)

    @staticmethod
    def _rate_limit_wait(response,attempt):
        """优先遵循 Retry-After；B站未返回时使用保守退避。"""
        headers=getattr(response,"headers",{}) or {}
        raw=headers.get("Retry-After")
        try:
            return min(120.0,max(5.0,float(raw)))
        except (TypeError,ValueError):
            return min(90.0,random.uniform(14.0,20.0)*(2**attempt))

    def _fetch_page(self, pn, mid, page_size=50, max_retries=6):
        """用主 session 拉取单页"""
        params = self._build_search_params(pn, mid)
        params["ps"] = page_size
        url = f"https://api.bilibili.com/x/space/wbi/arc/search?{self._enc_wbi(params)}"
        for att in range(max_retries):
            try:
                self._wait_fetch_slot()
                r = self.session.get(url, timeout=15)
                if r.status_code in (412,429):
                    wait=self._rate_limit_wait(r,att)
                    self._set_fetch_cooldown(wait)
                    label="412限流" if r.status_code==412 else "429限流"
                    print(f"[爬取] 第{pn}页 {label}，冷却{wait:.0f}s后重试{att+1}/{max_retries}")
                    continue
                r.raise_for_status()
                data = r.json()
                if data.get("code") != 0:
                    print(f"[爬取] 第{pn}页 API错误: code={data.get('code')}")
                    return pn, [], 0
                vlist = data["data"]["list"]["vlist"]
                total = data["data"]["page"]["count"]
                print(f"[爬取] 第{pn}页 ✓ {len(vlist)}个视频 (total={total})")
                return pn, vlist, total
            except Exception as e:
                print(f"[爬取] 第{pn}页 异常: {str(e)[:60]}")
                if att < max_retries - 1:
                    self._set_fetch_cooldown(min(20.0,3.0*(att+1)))
        print(f"[爬取] 第{pn}页 ✗ 失败")
        return pn, [], 0

    def get_video_list(self, mid, progress_cb=None, cancel_event=None):
        """爬取全部视频（单一 session，不创建 worker，与原始仓库一致）"""
        PAGE_SIZE = 50
        print(f"[爬取] 开始获取 UP主 {mid} 的视频列表...")
        if not self.sessdata:
            print("[爬取] 未检测到登录态，启用保守节流；设置 SESSDATA 可进一步减少 412")
        # 首页
        pn1_vlist = []
        pn1_total = 0
        for att in range(5):
            if cancel_event and cancel_event.is_set(): return []
            print(f"[爬取] 首页尝试 {att+1}/5...")
            pn1, pn1_vlist, pn1_total = self._fetch_page(1, mid, PAGE_SIZE, max_retries=2)
            if pn1_vlist:
                print(f"[爬取] 首页成功，共 {pn1_total} 个视频")
                break
            wait = 3.0 * (att + 1)
            print(f"[爬取] 首页失败，等待 {wait}s 后重试...")
            time.sleep(wait)
        if not pn1_vlist:
            raise RuntimeError("首页获取失败，请2~5分钟后再试（IP被限流）")
        if progress_cb:
            progress_cb(len(pn1_vlist), pn1_total)
        if pn1_total <= 0:
            pn1_total = len(pn1_vlist)
        if len(pn1_vlist) >= pn1_total:
            return pn1_vlist

        # 顺序拉取剩余页
        all_v = list(pn1_vlist)
        total_pages = -(-pn1_total // PAGE_SIZE)
        print(f"[爬取] 共 {total_pages} 页，顺序拉取第2~{total_pages}页...")
        for pn in range(2, total_pages + 1):
            if cancel_event and cancel_event.is_set(): break
            _, vlist, _ = self._fetch_page(pn, mid, PAGE_SIZE)
            if not vlist:
                raise RuntimeError(f"第{pn}页获取失败，疑似触发B站限流；已停止继续请求，请稍后重试")
            all_v.extend(vlist)
            if progress_cb:
                progress_cb(len(all_v), pn1_total)
        print(f"[爬取] 完成，共 {len(all_v)} 个视频")
        return all_v

    def get_cid(self,bvid):
        p={"bvid":bvid}; d=self.session.get(f"https://api.bilibili.com/x/web-interface/wbi/view?{self._enc_wbi(p)}",timeout=15).json()
        return d["data"].get("cid") if d.get("code")==0 else None

    def get_pages(self,bvid):
        """返回所有分P: list[dict]，每个 dict 含 cid, part, duration, page"""
        p={"bvid":bvid}
        d=self.session.get(f"https://api.bilibili.com/x/web-interface/wbi/view?{self._enc_wbi(p)}",timeout=15).json()
        if d.get("code")!=0: return []
        pages=d["data"].get("pages",[])
        if not pages:
            cid=d["data"].get("cid")
            if cid: pages=[{"cid":cid,"part":"","duration":0,"page":1}]
        return pages

    def get_play_url(self,bvid,cid,qn=80):
        p={"bvid":bvid,"cid":cid,"qn":qn,"fnver":0,"fnval":4048,"fourk":1,"platform":"web"}
        d=self.session.get(f"https://api.bilibili.com/x/player/wbi/playurl?{self._enc_wbi(p)}",
            timeout=15,headers={**HEADERS,"Referer":f"https://www.bilibili.com/video/{bvid}"}).json()
        if d.get("code")!=0: return None,None
        dash=d.get("data",{}).get("dash")
        if not dash: return None,None
        vs=dash.get("video",[]); aus=dash.get("audio",[])
        if not vs or not aus: return None,None
        vs.sort(key=lambda s:s.get("id",0),reverse=True); bv=vs[0]
        for s in vs:
            if s.get("id",0)<=qn: bv=s; break
        ba=max(aus,key=lambda s:s.get("bandwidth",0))
        return bv.get("baseUrl")or bv.get("base_url"), ba.get("baseUrl")or ba.get("base_url")
    def head_size(self,url,referer="https://www.bilibili.com/"):
        try:
            r=self.session.head(url,headers={**HEADERS,"Referer":referer},timeout=10,allow_redirects=True)
            cl=r.headers.get("content-length")or r.headers.get("Content-Length")
            return int(cl) if cl else 0
        except: return 0
    def download_stream(self,url,path,referer,progress_cb=None,cancel_event=None,pause_event=None):
        hdrs={**HEADERS,"Referer":referer,"Range":"bytes=0-"}
        r=self.session.get(url,headers=hdrs,stream=True,timeout=30); r.raise_for_status()
        total=int(r.headers.get("content-length",0)); dl=0; t0=time.time()
        with open(path,"wb") as f:
            for chunk in r.iter_content(chunk_size=1024*1024):
                if cancel_event and cancel_event.is_set(): return dl
                if pause_event:
                    while not pause_event.is_set():
                        if cancel_event and cancel_event.is_set(): return dl
                        time.sleep(0.2)
                if chunk:
                    f.write(chunk); dl+=len(chunk)
                    elapsed=time.time()-t0; speed=dl/elapsed if elapsed>0 else 0
                    if progress_cb and total: progress_cb(dl/total,speed,dl,total)
        return dl

# ════════════════════════════════════════════════════════════
#  Glassmorphism 卡片组件
# ════════════════════════════════════════════════════════════

class GlassCard(ctk.CTkFrame):
    """模拟毛玻璃效果的卡片容器"""
    def __init__(self, master, **kw):
        super().__init__(master,
            fg_color=GTheme.BG_GLASS,
            corner_radius=16,
            border_width=1,
            border_color=GTheme.GLASS_BD,
            **kw)

class GlassCard2(ctk.CTkFrame):
    """次级玻璃卡片"""
    def __init__(self, master, **kw):
        super().__init__(master,
            fg_color=GTheme.BG_GLASS2,
            corner_radius=12,
            border_width=1,
            border_color=GTheme.BORDER,
            **kw)

class AccentButton(ctk.CTkButton):
    """主强调按钮"""
    def __init__(self, master, **kw):
        super().__init__(master,
            fg_color=GTheme.ACC,
            hover_color="#00b8e0",
            text_color=GTheme.BG_DEEP,
            corner_radius=10,
            font=ctk.CTkFont(size=13, weight="bold"),
            height=36,
            **kw)

class SecondaryButton(ctk.CTkButton):
    """次级按钮"""
    def __init__(self, master, **kw):
        super().__init__(master,
            fg_color=GTheme.BG_GLASS2,
            hover_color=GTheme.BG_HOVER,
            text_color=GTheme.TXT,
            corner_radius=8,
            border_width=1,
            border_color=GTheme.BORDER,
            height=32,
            font=ctk.CTkFont(size=12),
            **kw)

class DangerButton(ctk.CTkButton):
    """危险按钮"""
    def __init__(self, master, **kw):
        super().__init__(master,
            fg_color=GTheme.ERR,
            hover_color="#dd3355",
            text_color="#ffffff",
            corner_radius=8,
            height=32,
            font=ctk.CTkFont(size=12),
            **kw)

class SuccessButton(ctk.CTkButton):
    def __init__(self, master, **kw):
        super().__init__(master,
            fg_color=GTheme.ACC3,
            hover_color="#00dd77",
            text_color=GTheme.BG_DEEP,
            corner_radius=8, height=32,
            font=ctk.CTkFont(size=12),
            **kw)

# ════════════════════════════════════════════════════════════
#  主应用
# ════════════════════════════════════════════════════════════

class BiliBatchApp:
    PAGE_SIZE = 50; MAX_CONCURRENT = 2

    def __init__(self):
        ctk.set_default_color_theme("dark-blue")
        self._load_theme_preference()
        self.root = ctk.CTk()
        self.root.title("BiliBatch")
        self.root.geometry("1100x820")
        self.root.minsize(950,700)
        self.root.configure(fg_color=GTheme.BG_DEEP)

        self._stdout_original = sys.stdout
        self._stderr_original = sys.stderr
        self._debug_console_enabled = self._read_debug_console_setting()
        self.debug_console_var = ctk.BooleanVar(value=self._debug_console_enabled)
        self._debug_stdout_stream = None
        self._debug_stderr_stream = None

        self.client = BilibiliClient(log_func=self.log)
        self.all_videos=[]; self.filtered_idxs=[]; self.selection={}; self.current_page=0
        self._search_after=None; self._uid_counter=0
        self.download_dir = ctk.StringVar(value=os.path.join(os.path.expanduser("~"),"Videos","Bilibili"))
        self.quality_var  = ctk.StringVar(value="最高画质")
        self.queue: list[DownloadItem]=[]
        self._queue_lock=threading.Lock()
        self._worker_threads: list[threading.Thread]=[]

        self._build_ui()
        self._install_debug_stream()
        self.root.protocol("WM_DELETE_WINDOW", self._close_app)
        self._apply_debug_console(self._debug_console_enabled, persist=False)
        self._find_ffmpeg()
        self._refresh_timer()

    # ── UI 构建 ──────────────────────────────────────────────

    def _build_ui(self):
        # 顶栏 - 毛玻璃风格
        header = GlassCard(self.root)
        header.pack(fill="x", padx=12, pady=(12,6))

        # 标题 + URL 输入行
        title_row = ctk.CTkFrame(header, fg_color="transparent")
        title_row.pack(fill="x", padx=16, pady=(12,6))
        ctk.CTkLabel(title_row, text="BiliBatch",
                     font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=GTheme.ACC).pack(side="left")
        ctk.CTkLabel(title_row, text="  v1.0",
                     font=ctk.CTkFont(size=11), text_color=GTheme.TXT_MUTED).pack(side="left")

        url_row = ctk.CTkFrame(header, fg_color="transparent")
        url_row.pack(fill="x", padx=16, pady=(0,12))
        ctk.CTkLabel(url_row, text="UP主", font=ctk.CTkFont(size=12),
                     text_color=GTheme.TXT_DIM, width=40).pack(side="left")
        self.url_entry = ctk.CTkEntry(url_row, placeholder_text="https://space.bilibili.com/...",
            height=36, corner_radius=10, fg_color=GTheme.BG_INPUT, border_color=GTheme.BORDER,
            text_color=GTheme.TXT, font=ctk.CTkFont(size=12))
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(4,8))
        self.url_entry.insert(0, "")
        AccentButton(url_row, text="获取视频", width=100, command=self._on_fetch).pack(side="left")
        self.info_lbl = ctk.CTkLabel(header, text="", font=ctk.CTkFont(size=11),
                                     text_color=GTheme.TXT_DIM)
        self.info_lbl.pack(padx=16, pady=(0,10), anchor="w")

        # 主体区域：左侧导航 + 右侧内容
        body = ctk.CTkFrame(self.root, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=(0,6))

        # 左侧导航
        sidebar = GlassCard(body, width=140)
        sidebar.pack(side="left", fill="y", padx=(0,8))
        sidebar.pack_propagate(False)

        self.nav_btns = {}
        nav_items = [("  视频列表", "list"), ("  下载管理", "queue"), ("  日志", "log"), ("  设置", "settings")]
        for i, (label, key) in enumerate(nav_items):
            btn = ctk.CTkButton(sidebar, text=label, anchor="w",
                fg_color="transparent", hover_color=GTheme.BG_HOVER,
                text_color=GTheme.TXT, corner_radius=10, height=38,
                font=ctk.CTkFont(size=12), command=lambda k=key: self._switch_page(k))
            btn.pack(fill="x", padx=8, pady=(12 if i==0 else 2,0))
            self.nav_btns[key] = btn

        # 右侧内容区
        self.content = ctk.CTkFrame(body, fg_color="transparent")
        self.content.pack(side="left", fill="both", expand=True)

        self.pages = {}
        self.pages["list"]  = self._page_list()
        self.pages["queue"] = self._page_queue()
        self.pages["log"]   = self._page_log()
        self.pages["settings"] = self._page_settings()
        self._load_cookie()  # 加载本地保存的 cookie
        self._switch_page("list")
        # 启动时若无 Cookie 自动弹出登录
        self.root.after(500, self._check_cookie_on_start)

    def _check_cookie_on_start(self):
        if not self.client.sessdata:
            self._start_qr_login()

    def _switch_page(self, key):
        for k, frame in self.pages.items():
            if k == key:
                frame.pack(fill="both", expand=True)
                self.nav_btns[k].configure(fg_color=GTheme.ACC2, text_color="#ffffff")
            else:
                frame.pack_forget()
                self.nav_btns[k].configure(fg_color="transparent", text_color=GTheme.TXT)

    # ── 页面：视频列表 ───────────────────────────────────────

    def _page_list(self):
        page = ctk.CTkFrame(self.content, fg_color="transparent")

        # 工具栏卡片
        toolbar = GlassCard(page)
        toolbar.pack(fill="x", pady=(0,6))
        t_in = ctk.CTkFrame(toolbar, fg_color="transparent")
        t_in.pack(fill="x", padx=12, pady=10)

        # 搜索
        self.search_var = ctk.StringVar()
        se = ctk.CTkEntry(t_in, placeholder_text="搜索标题...", textvariable=self.search_var,
            width=220, height=32, corner_radius=8, fg_color=GTheme.BG_INPUT,
            border_color=GTheme.BORDER, text_color=GTheme.TXT, font=ctk.CTkFont(size=11))
        se.pack(side="left"); se.bind("<KeyRelease>",self._on_search_key)
        SecondaryButton(t_in, text="清空", width=50, command=self._clear_search).pack(side="left", padx=4)
        self.filter_lbl = ctk.CTkLabel(t_in, text="", font=ctk.CTkFont(size=10),
                                        text_color=GTheme.ACC); self.filter_lbl.pack(side="left", padx=6)

        # 画质 & 目录
        ctk.CTkLabel(t_in, text="画质", font=ctk.CTkFont(size=11),
                     text_color=GTheme.TXT_DIM).pack(side="left", padx=(12,2))
        ctk.CTkOptionMenu(t_in, variable=self.quality_var, values=list(QUALITY_MAP.keys()),
            width=110, height=30, corner_radius=8,
            fg_color=GTheme.BG_GLASS2, button_color=GTheme.ACC2,
            text_color=GTheme.TXT, font=ctk.CTkFont(size=11)).pack(side="left", padx=4)

        # 右侧选择
        SecondaryButton(t_in, text="全选本页", width=75, command=self._sel_page_all).pack(side="right", padx=2)
        SecondaryButton(t_in, text="反选", width=50, command=self._sel_page_inv).pack(side="right", padx=2)
        SecondaryButton(t_in, text="全选", width=50, command=self._sel_all).pack(side="right", padx=2)

        # 视频列表卡片
        self.list_card = GlassCard(page)
        self.list_card.pack(fill="both", expand=True, pady=(0,6))
        self.video_frame = ctk.CTkFrame(self.list_card, fg_color="transparent")
        self.video_frame.pack(fill="both", expand=True, padx=6, pady=6)
        self.video_widgets = []

        # 底栏：选择计数 + 添加按钮
        # 这里不能再创建 GlassCard2：它与第二个 GlassCard 的 Tk 控件名会冲突。
        bottom = ctk.CTkFrame(page, fg_color=GTheme.BG_GLASS2, corner_radius=12,
                              border_width=1, border_color=GTheme.BORDER)
        bottom.pack(fill="x")
        b_in = ctk.CTkFrame(bottom, fg_color="transparent")
        b_in.pack(fill="x", padx=12, pady=8)
        self.sel_lbl = ctk.CTkLabel(b_in, text="已选 0 个", font=ctk.CTkFont(size=11),
                                     text_color=GTheme.TXT_DIM); self.sel_lbl.pack(side="left")
        ctk.CTkLabel(b_in, text="保存到", font=ctk.CTkFont(size=11),
                     text_color=GTheme.TXT_DIM).pack(side="left", padx=(16,4))
        ctk.CTkEntry(b_in, textvariable=self.download_dir, width=250, height=28,
            corner_radius=8, fg_color=GTheme.BG_INPUT, border_color=GTheme.BORDER,
            text_color=GTheme.TXT, font=ctk.CTkFont(size=10)).pack(side="left", padx=4)
        SecondaryButton(b_in, text="浏览", width=50,
                        command=self._browse).pack(side="left")
        AccentButton(b_in, text="＋ 添加到下载队列", width=160,
                     command=self._add_to_queue).pack(side="right")

        # 分页
        pg_row = ctk.CTkFrame(page, fg_color="transparent")
        pg_row.pack(fill="x", pady=(4,0))
        SecondaryButton(pg_row, text="◀", width=36, command=self._pg_prev).pack(side="left", padx=2)
        self.pg_lbl = ctk.CTkLabel(pg_row, text="第 1/1 页", font=ctk.CTkFont(size=11),
                                    text_color=GTheme.ACC); self.pg_lbl.pack(side="left", padx=8)
        SecondaryButton(pg_row, text="▶", width=36, command=self._pg_next).pack(side="left", padx=2)
        self.pg_jump_var = ctk.StringVar(value="1")
        ctk.CTkEntry(pg_row, textvariable=self.pg_jump_var, width=45, height=28,
            corner_radius=8, fg_color=GTheme.BG_INPUT, border_color=GTheme.BORDER,
            text_color=GTheme.TXT, font=ctk.CTkFont(size=11)).pack(side="left", padx=4)
        SecondaryButton(pg_row, text="跳", width=32, command=self._pg_jump).pack(side="left")

        return page

    # ── 页面：下载管理 ───────────────────────────────────────

    def _page_queue(self):
        page = ctk.CTkFrame(self.content, fg_color="transparent")

        # 工具栏
        toolbar = GlassCard(page)
        toolbar.pack(fill="x", pady=(0,6))
        t_in = ctk.CTkFrame(toolbar, fg_color="transparent")
        t_in.pack(fill="x", padx=12, pady=10)
        self.q_lbl = ctk.CTkLabel(t_in, text="队列: 0", font=ctk.CTkFont(size=12),
                                   text_color=GTheme.ACC); self.q_lbl.pack(side="left")
        DangerButton(t_in, text="全部取消", width=90, command=self._q_cancel_all).pack(side="right", padx=4)
        SecondaryButton(t_in, text="清空完成", width=80, command=self._q_clear_done).pack(side="right", padx=4)
        SecondaryButton(t_in, text="全部暂停", width=80, command=self._q_pause_all).pack(side="right", padx=4)
        SuccessButton(t_in, text="全部开始", width=80, command=self._q_start_all).pack(side="right", padx=4)

        # 队列列表
        q_card = GlassCard(page)
        q_card.pack(fill="both", expand=True)
        self.q_frame = ctk.CTkScrollableFrame(q_card,
            fg_color="transparent", scrollbar_button_color=GTheme.ACC2,
            scrollbar_button_hover_color=GTheme.ACC)
        self.q_frame.pack(fill="both", expand=True, padx=6, pady=6)

        return page

    # ── 页面：日志 ───────────────────────────────────────────

    def _page_log(self):
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        log_card = GlassCard(page)
        log_card.pack(fill="both", expand=True)
        self.log_box = ctk.CTkTextbox(log_card, fg_color=GTheme.BG_DEEP,
            text_color=GTheme.TXT_DIM, corner_radius=10, font=ctk.CTkFont(family="Consolas", size=11),
            border_width=1, border_color=GTheme.BORDER, state="disabled")
        self.log_box.pack(fill="both", expand=True, padx=8, pady=8)
        return page

    # ── 页面：设置 ───────────────────────────────────────────

    def _page_settings(self):
        page = ctk.CTkFrame(self.content, fg_color="transparent")

        # 主题切换
        theme_card = ctk.CTkFrame(page, fg_color=GTheme.BG_GLASS, corner_radius=16,
                                   border_width=1, border_color=GTheme.GLASS_BD)
        theme_card.pack(fill="x", padx=4, pady=4)
        tc_in = ctk.CTkFrame(theme_card, fg_color="transparent")
        tc_in.pack(fill="x", padx=16, pady=14)
        ctk.CTkLabel(tc_in, text="🎨 外观主题",
                      font=ctk.CTkFont(size=14, weight="bold"),
                      text_color=GTheme.ACC).pack(side="left")
        self._theme_btn = ctk.CTkButton(tc_in,
            text="☀️ 亮色模式" if GTheme._mode == "dark" else "🌙 暗色模式",
            fg_color=GTheme.ACC2, hover_color=GTheme.ACC,
            text_color="#ffffff", corner_radius=10, height=34,
            font=ctk.CTkFont(size=12), width=130,
            command=self._toggle_theme)
        self._theme_btn.pack(side="right")

        # Cookie 区域
        cookie_card = ctk.CTkFrame(page, fg_color=GTheme.BG_GLASS, corner_radius=16,
                                    border_width=1, border_color=GTheme.GLASS_BD)
        cookie_card.pack(fill="x", padx=4, pady=4)
        ctk.CTkLabel(cookie_card, text="🔑 Cookie（登录后可大幅提升限流配额）",
                      font=ctk.CTkFont(size=14, weight="bold"),
                      text_color=GTheme.ACC).pack(anchor="w", padx=16, pady=(14,4))
        ctk.CTkLabel(cookie_card, text="填写 SESSDATA 后，所有请求自动带上登录态，首页限流大幅减少",
                      font=ctk.CTkFont(size=11), text_color=GTheme.TXT_DIM
                      ).pack(anchor="w", padx=16)

        cookie_row = ctk.CTkFrame(cookie_card, fg_color="transparent")
        cookie_row.pack(fill="x", padx=16, pady=(8,4))
        self.cookie_var = ctk.StringVar()
        ctk.CTkEntry(cookie_row, textvariable=self.cookie_var, show="*",
            height=34, corner_radius=8, fg_color=GTheme.BG_INPUT, border_color=GTheme.BORDER,
            text_color=GTheme.TXT, font=ctk.CTkFont(size=11),
            placeholder_text="粘贴 SESSDATA...").pack(side="left", fill="x", expand=True)
        AccentButton(cookie_row, text="📱 扫码登录", width=100,
                       command=self._start_qr_login).pack(side="left", padx=(8,0))
        AccentButton(cookie_row, text="保存", width=60,
                     command=self._save_cookie).pack(side="left", padx=4)
        SecondaryButton(cookie_row, text="清除", width=50,
                        command=self._clear_cookie).pack(side="left", padx=4)
        self.cookie_status = ctk.CTkLabel(cookie_card, text="未设置", font=ctk.CTkFont(size=10),
                                           text_color=GTheme.WARN)
        self.cookie_status.pack(anchor="w", padx=16, pady=(0,4))

        # 调试终端 / 日志页
        debug_card = ctk.CTkFrame(page, fg_color=GTheme.BG_GLASS2, corner_radius=12,
                                  border_width=1, border_color=GTheme.BORDER)
        debug_card.pack(fill="x", padx=4, pady=4)
        ctk.CTkLabel(debug_card, text="🛠 调试终端与日志", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=GTheme.ACC2).pack(anchor="w", padx=16, pady=(12,4))
        ctk.CTkLabel(debug_card, text="关闭终端后，调试输出仍会保留在左侧「日志」页面。",
                     font=ctk.CTkFont(size=10), text_color=GTheme.TXT_DIM
                     ).pack(anchor="w", padx=16, pady=(0,6))
        debug_row = ctk.CTkFrame(debug_card, fg_color="transparent")
        debug_row.pack(fill="x", padx=16, pady=(0,10))
        ctk.CTkSwitch(debug_row, text="显示调试终端", variable=self.debug_console_var,
                      command=self._toggle_debug_console, onvalue=True, offvalue=False,
                      progress_color=GTheme.ACC, button_color=GTheme.TXT,
                      button_hover_color=GTheme.ACC2, text_color=GTheme.TXT,
                      font=ctk.CTkFont(size=11)).pack(side="left")
        SecondaryButton(debug_row, text="查看日志页", width=82,
                        command=lambda: self._switch_page("log")).pack(side="right")

        # 教程卡片
        guide = ctk.CTkFrame(page, fg_color=GTheme.BG_GLASS2, corner_radius=12,
                              border_width=1, border_color=GTheme.BORDER)
        guide.pack(fill="x", padx=4, pady=4)
        ctk.CTkLabel(guide, text="📖 如何获取 SESSDATA", font=ctk.CTkFont(size=13, weight="bold"),
                      text_color=GTheme.ACC2).pack(anchor="w", padx=16, pady=(12,6))
        steps = [
            "①  用浏览器打开 bilibili.com，确认已登录",
            "②  按 F12 打开开发者工具（DevTools）",
            "③  切换到「Application」（应用程序）标签页",
            "④  左侧找到 Cookies → https://www.bilibili.com",
            "⑤  在右侧列表中找到 SESSDATA 这一行",
            "⑥  双击 Value 列，全选复制其值",
            "⑦  粘贴到上方输入框，点「保存」",
        ]
        for step in steps:
            ctk.CTkLabel(guide, text=step, font=ctk.CTkFont(size=11),
                          text_color=GTheme.TXT, anchor="w").pack(anchor="w", padx=20, pady=1)
        ctk.CTkLabel(guide, text="⚠️  SESSDATA 是你的登录凭证，请勿分享给他人",
                      font=ctk.CTkFont(size=10, weight="bold"),
                      text_color=GTheme.WARN).pack(anchor="w", padx=16, pady=(8,4))
        ctk.CTkLabel(guide, text="Cookie 仅保存在本机，用于提高 API 请求配额，不会上传到任何服务器",
                      font=ctk.CTkFont(size=10), text_color=GTheme.TXT_MUTED).pack(anchor="w", padx=16, pady=(0,12))

        # 其他设置
        info = ctk.CTkFrame(page, fg_color=GTheme.BG_GLASS2, corner_radius=12,
                             border_width=1, border_color=GTheme.BORDER)
        info.pack(fill="x", padx=4, pady=4)
        ctk.CTkLabel(info, text="📌 关于限流", font=ctk.CTkFont(size=13, weight="bold"),
                      text_color=GTheme.ACC2).pack(anchor="w", padx=16, pady=(12,4))
        tips = [
            "• B站 API 有 IP 级别 + Cookie 级别的双重限流",
            "• 未登录时 IP 配额很低，几百个请求后会被 412 拦截",
            "• 登录后（填写 SESSDATA）配额提升约 5~10 倍",
            "• 被限流后需等待 2~5 分钟才能恢复",
            "• 本工具会自动检测限流并切换为串行+延迟模式",
        ]
        for tip in tips:
            ctk.CTkLabel(info, text=tip, font=ctk.CTkFont(size=11),
                          text_color=GTheme.TXT_DIM, anchor="w").pack(anchor="w", padx=20, pady=1)
        ctk.CTkLabel(info, text="", height=8).pack()  # 底部间距

        return page

    # ── 扫码登录 ─────────────────────────────────────────────

    def _start_qr_login(self):
        """打开扫码登录弹窗（居中、可关闭、纯 Python QR）"""
        import tkinter as _tk
        self._qr_cancel = False
        self._qr_win = _tk.Toplevel(self.root)
        win = self._qr_win
        win.title("B站扫码登录")
        win.configure(bg=GTheme.BG_DEEP)
        win.resizable(False, False)

        # 居中于主窗口
        W, H = 400, 500
        self.root.update_idletasks()
        px = self.root.winfo_x() + (self.root.winfo_width() - W) // 2
        py = self.root.winfo_y() + (self.root.winfo_height() - H) // 2
        win.geometry(f"{W}x{H}+{px}+{py}")
        win.transient(self.root)
        win.grab_set()

        # 标题
        ctk.CTkLabel(win, text="用 B站 App 扫码登录",
                      font=ctk.CTkFont(size=15, weight="bold"),
                      text_color=GTheme.ACC).pack(pady=(16,4))
        ctk.CTkLabel(win, text="扫码后自动获取 Cookie，无需手动复制",
                      font=ctk.CTkFont(size=11),
                      text_color=GTheme.TXT_DIM).pack()

        # 二维码 Canvas
        qr_outer = _tk.Frame(win, bg="#ffffff", width=300, height=300)
        qr_outer.pack(pady=12)
        qr_outer.pack_propagate(False)
        self._qr_canvas = _tk.Canvas(qr_outer, width=280, height=280, bg="#ffffff", highlightthickness=0)
        self._qr_canvas.pack(padx=10, pady=10, expand=True)

        # 状态
        self._qr_status = ctk.CTkLabel(win, text="正在获取二维码...",
                                        font=ctk.CTkFont(size=12), text_color=GTheme.YEL)
        self._qr_status.pack(pady=(4,6))

        # URL + 复制
        url_frame = ctk.CTkFrame(win, fg_color="transparent")
        url_frame.pack(fill="x", padx=16)
        self._qr_url_var = ctk.StringVar(value="")
        ctk.CTkEntry(url_frame, textvariable=self._qr_url_var, height=28, corner_radius=6,
            fg_color=GTheme.BG_INPUT, border_color=GTheme.BORDER,
            text_color=GTheme.TXT_DIM, font=ctk.CTkFont(size=9)).pack(side="left", fill="x", expand=True)
        SecondaryButton(url_frame, text="复制链接", width=65,
            command=lambda: (self.root.clipboard_clear(),
                             self.root.clipboard_append(self._qr_url_var.get()),
                             self._qr_status.configure(text="已复制链接到剪贴板"))
        ).pack(side="left", padx=4)

        # 关闭按钮
        SecondaryButton(win, text="关闭", width=80, command=self._close_qr_win).pack(pady=(10,12))

        win.protocol("WM_DELETE_WINDOW", self._close_qr_win)

        # 后台获取二维码
        threading.Thread(target=self._qr_init_thread, daemon=True).start()

    def _close_qr_win(self):
        self._qr_cancel = True
        if hasattr(self, "_qr_win") and self._qr_win:
            try: self._qr_win.grab_release()
            except: pass
            self._qr_win.destroy()
            self._qr_win = None
        self._qr_canvas = None

    def _draw_qr(self, canvas, matrix):
        """在 Canvas 上绘制 QR 码"""
        if not canvas or not matrix: return
        canvas.update_idletasks()
        canvas.delete("all")
        rows, cols = len(matrix), len(matrix[0])
        cw = max(canvas.winfo_width(), 280)
        ch = max(canvas.winfo_height(), 280)
        cell = max(1, min(cw // cols, ch // rows))
        x0 = (cw - cell * cols) // 2
        y0 = (ch - cell * rows) // 2
        for r, row in enumerate(matrix):
            for c, val in enumerate(row):
                if val:
                    canvas.create_rectangle(
                        x0 + c * cell, y0 + r * cell,
                        x0 + (c+1) * cell, y0 + (r+1) * cell,
                        fill="#000000", outline="")

    def _qr_init_thread(self):
        """后台获取二维码 + 生成矩阵（重调试 + 多 fallback）"""
        import requests as _req
        import traceback
        def safe_set_lbl(text):
            """错误信息显示在 status Label 上（Canvas 无法显示文字）"""
            safe_set_status(text, GTheme.WARN)

        def safe_set_status(text, color=None):
            """安全更新 status"""
            try:
                if color is None: color = GTheme.TXT
                if self._qr_status and self._qr_win and self._qr_win.winfo_exists():
                    self.root.after(0, lambda t=text, c=color: self._qr_status.configure(text=t, text_color=c))
            except Exception as ex:
                print(f"[QR] safe_set_status 失败: {ex}")

        try:
            print("[QR] 线程启动")
            safe_set_lbl("⏳ 正在连接B站...")
            print("[QR] 创建 session")
            session = _req.Session()
            session.headers["User-Agent"] = USER_AGENT

            print("[QR] 请求 generate API")
            safe_set_status("正在获取二维码...", GTheme.TXT_DIM)
            resp = session.get(
                "https://passport.bilibili.com/x/passport-login/web/qrcode/generate",
                timeout=15)
            print(f"[QR] 响应: status={resp.status_code}")

            if resp.status_code == 412:
                safe_set_status("⚠️ 被限流(412)，等待3秒后重试...", GTheme.WARN)
                time.sleep(3)
                resp = session.get(
                    "https://passport.bilibili.com/x/passport-login/web/qrcode/generate",
                    timeout=15)
                print(f"[QR] 重试响应: status={resp.status_code}")

            if resp.status_code != 200:
                safe_set_status(f"⚠️ 服务器返回 {resp.status_code}", GTheme.WARN)
                safe_set_lbl(f"❌ 无法获取二维码\nHTTP {resp.status_code}\n\n请切换到设置页手动粘贴\nSESSDATA 登录")
                return

            data = resp.json()
            print(f"[QR] API code={data.get('code')}")
            if data.get("code") != 0:
                safe_set_status(f"获取失败: {data.get('message','')}", GTheme.ERR)
                return

            qr_url = data["data"]["url"]
            qr_key = data["data"]["qrcode_key"]
            print(f"[QR] qr_key={qr_key[:12]}...")

            if self._qr_url_var:
                self.root.after(0, lambda u=qr_url: self._qr_url_var.set(u))

            # 渲染 QR（qrcode 库生成矩阵 + Canvas 绘制）
            try:
                from qrcode.main import QRCode
                from qrcode.constants import ERROR_CORRECT_L
                _qr = QRCode(version=None, error_correction=ERROR_CORRECT_L, box_size=1, border=1)
                _qr.add_data(qr_url)
                _qr.make(fit=True)
                matrix = _qr.get_matrix()
                print(f"[QR] 矩阵生成: {len(matrix)}x{len(matrix[0])}")
                self.root.after(200, lambda m=matrix: self._draw_qr(self._qr_canvas, m))
                safe_set_status("请用 B站 App 扫描二维码", GTheme.ACC)
            except Exception as ex:
                print(f"[QR] qrcode 导入失败: {ex}，尝试 qr_gen")
                try:
                    from qr_gen import generate_qr_matrix
                    matrix = generate_qr_matrix(qr_url)
                    self.root.after(200, lambda m=matrix: self._draw_qr(self._qr_canvas, m))
                    safe_set_status("请用 B站 App 扫描二维码", GTheme.ACC)
                except Exception as ex2:
                    print(f"[QR] qr_gen 也失败: {ex2}")
                    safe_set_status("⚠️ 二维码生成失败，请复制链接手动登录", GTheme.WARN)

            # 轮询
            print("[QR] 开始轮询扫码状态")
            self._qr_poll_loop(session, qr_key)

        except _req.exceptions.ConnectionError as e:
            print(f"[QR] 连接失败: {e}")
            safe_set_status("⚠️ 网络连接失败", GTheme.ERR)
            safe_set_lbl("❌ 网络连接失败\n\n无法连接B站服务器\n请检查网络后重试")
        except Exception as e:
            print(f"[QR] 未知错误: {e}")
            traceback.print_exc()
            safe_set_status(f"错误: {str(e)[:60]}", GTheme.ERR)
            safe_set_lbl(f"❌ 出错了: {str(e)[:80]}\n\n请手动粘贴 SESSDATA 登录")

    def _qr_poll_loop(self, session, qr_key):
        """轮询扫码状态（GET + query 参数，非 POST）"""
        import re as _re
        poll_url = f"https://passport.bilibili.com/x/passport-login/web/qrcode/poll?qrcode_key={qr_key}&source=main-fe-header"
        while not self._qr_cancel:
            try:
                resp = session.get(poll_url, timeout=10)
                if resp.status_code == 412:
                    print("[QR] poll 412 限流，等待 3s")
                    time.sleep(3); continue
                if resp.status_code != 200:
                    print(f"[QR] poll status={resp.status_code}"); time.sleep(2); continue
                d = resp.json().get("data", {})
                code = d.get("code", -1)
                print(f"[QR] 轮询 code={code}")
                if code == 0:
                    sd = ""
                    # 从 Set-Cookie 头提取
                    for hdr_val in resp.headers.get("Set-Cookie", "").split(","):
                        m = _re.search(r"SESSDATA=([^;]+)", hdr_val)
                        if m: sd = m.group(1)
                    # 从 session.cookies 提取
                    if not sd:
                        for c in session.cookies:
                            if c.name == "SESSDATA": sd = c.value; break
                    # 跟随 redirect URL
                    if not sd and d.get("url"):
                        try:
                            r2 = session.get(d["url"], timeout=10)
                            for c in session.cookies:
                                if c.name == "SESSDATA": sd = c.value; break
                        except: pass
                    print(f"[QR] SESSDATA 长度: {len(sd)}")
                    if sd:
                        self.root.after(0, lambda s=sd: self._qr_login_done(s))
                    else:
                        self.root.after(0, lambda: self._qr_status.configure(
                            text="登录成功但未获取到SESSDATA", text_color=GTheme.WARN))
                    return
                elif code == 86090:
                    self.root.after(0, lambda: self._qr_status.configure(
                        text="已扫码，请在手机上确认", text_color=GTheme.ACC))
                elif code == 86038:
                    self.root.after(0, lambda: self._qr_status.configure(
                        text="二维码已过期", text_color=GTheme.ERR))
                    return
            except Exception as e:
                print(f"[QR] 轮询异常: {e}")
            time.sleep(2)

    def _qr_login_done(self, sessdata):
        """扫码登录成功"""
        self.cookie_var.set(sessdata)
        self._apply_cookie(sessdata)
        self._save_cookie()
        if self._qr_status:
            self._qr_status.configure(text="✅ 登录成功！", text_color=GTheme.ACC3)
        self.cookie_status.configure(text="✅ 扫码登录成功", text_color=GTheme.ACC3)
        self.log("扫码登录成功，Cookie 已自动保存")
        self.root.after(1200, self._close_qr_win)

    def _settings_path(self):
        d = os.path.join(os.path.expanduser("~"), ".bili_downloader")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "settings.json")

    def _read_debug_console_setting(self):
        """读取调试终端开关；首次运行默认保持旧行为为开启。"""
        try:
            with open(self._settings_path(), "r", encoding="utf-8") as f:
                return bool(json.load(f).get("debug_console", True))
        except Exception:
            return True

    def _save_debug_console_setting(self, enabled):
        try:
            p = self._settings_path()
            data = {}
            if os.path.isfile(p):
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
            data["debug_console"] = bool(enabled)
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, p)
        except Exception:
            pass

    def _install_debug_stream(self):
        """把 print/stderr 接入应用日志页，同时保留终端回显能力。"""
        self._debug_stdout_stream = _DebugStream(self, self._stdout_original)
        self._debug_stderr_stream = _DebugStream(self, self._stderr_original)
        sys.stdout = self._debug_stdout_stream
        sys.stderr = self._debug_stderr_stream

    def _restore_debug_stream(self):
        if sys.stdout is self._debug_stdout_stream:
            sys.stdout = self._stdout_original
        if sys.stderr is self._debug_stderr_stream:
            sys.stderr = self._stderr_original

    def _append_log_line(self, line):
        def append():
            try:
                self.log_box.configure(state="normal")
                self.log_box.insert("end", line)
                self.log_box.see("end")
                self.log_box.configure(state="disabled")
            except Exception:
                stream = getattr(self, "_stdout_original", None)
                if stream:
                    try:
                        stream.write(line)
                        stream.flush()
                    except Exception:
                        pass
        try:
            if threading.current_thread() is threading.main_thread():
                append()
            else:
                self.root.after(0, append)
        except Exception:
            append()

    def _append_debug_line(self, msg):
        msg = str(msg).strip()
        if msg:
            self._append_log_line(f"[{time.strftime('%H:%M:%S')}] [DEBUG] {msg}\n")

    def _console_is_owned(self):
        """只隐藏由 EXE 自己创建的 console，避免误隐藏 PowerShell 窗口。"""
        if os.name != "nt":
            return False
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            count = kernel32.GetConsoleProcessList(None, 0)
            if count <= 0:
                return False
            pids = (ctypes.c_uint32 * count)()
            used = kernel32.GetConsoleProcessList(pids, count)
            return used == 1 and pids[0] == os.getpid()
        except Exception:
            return False

    def _apply_debug_console(self, enabled, persist=True):
        self._debug_console_enabled = bool(enabled)
        try:
            self.debug_console_var.set(self._debug_console_enabled)
        except Exception:
            pass
        if os.name == "nt" and self._console_is_owned():
            try:
                import ctypes
                hwnd = ctypes.windll.kernel32.GetConsoleWindow()
                if hwnd:
                    ctypes.windll.user32.ShowWindow(hwnd, 5 if self._debug_console_enabled else 0)
            except Exception:
                pass
        if persist:
            self._save_debug_console_setting(self._debug_console_enabled)

    def _toggle_debug_console(self):
        self._apply_debug_console(bool(self.debug_console_var.get()))
        state = "已开启" if self._debug_console_enabled else "已关闭"
        self.log(f"调试终端{state}；详细输出仍保留在“日志”页面")

    def _close_app(self):
        self._restore_debug_stream()
        self.root.destroy()

    # ── 主题管理 ─────────────────────────────────────────────

    def _theme_path(self):
        d = os.path.join(os.path.expanduser("~"), ".bili_downloader")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "theme.json")

    def _load_theme_preference(self):
        mode = "light"
        try:
            p = self._theme_path()
            if os.path.isfile(p):
                with open(p, "r") as f:
                    mode = json.load(f).get("mode", "dark")
        except: pass
        GTheme.apply(mode)
        self._theme_mode = mode

    def _toggle_theme(self):
        new_mode = "light" if GTheme._mode == "dark" else "dark"
        GTheme.apply(new_mode)
        self._theme_mode = new_mode
        # 保存
        try:
            with open(self._theme_path(), "w") as f:
                json.dump({"mode": new_mode}, f)
        except: pass
        # 切换后必须重建 UI
        self.root.configure(fg_color=GTheme.BG_DEEP)
        for widget in self.root.winfo_children():
            widget.destroy()
        self._build_ui()
        # 恢复视频列表
        if self.all_videos:
            self._refresh_page()
        # 更新主题按钮文本
        if hasattr(self, "_theme_btn"):
            self._theme_btn.configure(text="🌙 暗色模式" if new_mode == "light" else "☀️ 亮色模式")

    def _cookie_path(self):
        """Cookie 保存到用户主目录，exe 退出后不会被删除"""
        d = os.path.join(os.path.expanduser("~"), ".bili_downloader")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "cookie.json")

    def _load_cookie(self):
        """从本地文件加载 cookie"""
        try:
            p = self._cookie_path()
            if os.path.isfile(p):
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                sessdata = data.get("SESSDATA", "")
                if sessdata:
                    self.cookie_var.set(sessdata)
                    self._apply_cookie(sessdata)
                    self.cookie_status.configure(text="✅ 已加载本地 Cookie", text_color=GTheme.ACC3)
        except Exception:
            pass

    def _save_cookie(self):
        """保存 cookie 到本地并应用"""
        sessdata = self.cookie_var.get().strip()
        if not sessdata:
            messagebox.showinfo("提示", "请粘贴 SESSDATA 值"); return
        try:
            with open(self._cookie_path(), "w", encoding="utf-8") as f:
                json.dump({"SESSDATA": sessdata}, f)
            self._apply_cookie(sessdata)
            self.cookie_status.configure(text="✅ Cookie 已保存并生效", text_color=GTheme.ACC3)
            self.log("Cookie 已保存到: " + self._cookie_path())
        except Exception as e:
            self.cookie_status.configure(text=f"❌ 保存失败: {e}", text_color=GTheme.ERR)
            self.log(f"Cookie 保存失败: {e}")

    def _clear_cookie(self):
        """清除 cookie"""
        self.cookie_var.set("")
        try: os.remove(self._cookie_path())
        except: pass
        self.cookie_status.configure(text="已清除", text_color=GTheme.WARN)
        self.log("Cookie 已清除")

    def _apply_cookie(self, sessdata):
        """将 SESSDATA 应用到当前 client session 和所有后续 worker"""
        self.client.sessdata = sessdata
        self.client.session.cookies.set("SESSDATA", sessdata, domain=".bilibili.com", path="/")

    # ── 辅助 ─────────────────────────────────────────────────

    def _find_ffmpeg(self):
        base=getattr(sys,"_MEIPASS",os.path.dirname(os.path.abspath(__file__)))
        self.ffmpeg=next((c for c in [
            os.path.join(base,"ffmpeg.exe"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)),"Bili23-Downloader","Bili23-Downloader","bundle","ffmpeg.exe"),
            shutil.which("ffmpeg")] if c and os.path.isfile(c)),None)
        self.log(f"ffmpeg: {self.ffmpeg}" if self.ffmpeg else "警告: 未找到 ffmpeg")

    def log(self, msg):
        ts=time.strftime("%H:%M:%S"); line=f"[{ts}] {msg}\n"
        self._append_log_line(line)

    def _browse(self):
        d=filedialog.askdirectory(initialdir=self.download_dir.get())
        if d: self.download_dir.set(d)

    def _mid(self,url):
        m=re.search(r"/(\d+)",url); return m.group(1) if m else None

    def _fmt_play(self,n):
        if isinstance(n,str): return n
        return f"{n/10000:.1f}万" if n>=10000 else str(n)

    def _fmt_speed(self,bps):
        if bps>=1024*1024: return f"{bps/1024/1024:.1f} MB/s"
        if bps>=1024: return f"{bps/1024:.1f} KB/s"
        return f"{bps:.0f} B/s"

    def _fmt_size(self,b):
        if b>=1024**3: return f"{b/1024**3:.2f} GB"
        if b>=1024**2: return f"{b/1024**2:.1f} MB"
        if b>=1024:    return f"{b/1024:.1f} KB"
        return f"{b} B"

    # ── 搜索 ─────────────────────────────────────────────────

    def _on_search_key(self,e):
        if self._search_after: self.root.after_cancel(self._search_after)
        self._search_after=self.root.after(300,self._apply_filter)

    def _clear_search(self):
        self.search_var.set(""); self._apply_filter()

    def _apply_filter(self):
        kw=self.search_var.get().strip().lower()
        if kw:
            self.filtered_idxs=[i for i,v in enumerate(self.all_videos) if kw in v.get("title","").lower()]
            self.filter_lbl.configure(text=f"{len(self.filtered_idxs)}/{len(self.all_videos)}")
        else:
            self.filtered_idxs=list(range(len(self.all_videos))); self.filter_lbl.configure(text="")
        self.current_page=0; self._refresh_page()

    # ── 选择 ─────────────────────────────────────────────────

    def _page_global_idxs(self):
        s=self.current_page*self.PAGE_SIZE; e=min(s+self.PAGE_SIZE,len(self.filtered_idxs))
        return self.filtered_idxs[s:e]

    def _update_sel_label(self):
        try:
            cnt=sum(1 for v in self.selection.values() if v)
            self.sel_lbl.configure(text=f"已选 {cnt} 个")
        except: pass

    def _sel_page_all(self):
        for gi in self._page_global_idxs(): self.selection[gi]=True
        self._refresh_checks(); self._update_sel_label()

    def _sel_page_inv(self):
        for gi in self._page_global_idxs(): self.selection[gi]=not self.selection.get(gi,False)
        self._refresh_checks(); self._update_sel_label()

    def _sel_all(self):
        for gi in self.filtered_idxs: self.selection[gi]=True
        self._refresh_checks(); self._update_sel_label()

    def _sel_none(self):
        for gi in self.filtered_idxs: self.selection[gi]=False
        self._refresh_checks(); self._update_sel_label()

    # ── 分页 ─────────────────────────────────────────────────

    @property
    def _total_pages(self):
        return max(1,(len(self.filtered_idxs)+self.PAGE_SIZE-1)//self.PAGE_SIZE)

    def _pg_prev(self): self._goto_page(self.current_page-1)
    def _pg_next(self): self._goto_page(self.current_page+1)
    def _pg_jump(self):
        try: self._goto_page(int(self.pg_jump_var.get())-1)
        except: pass
    def _goto_page(self,p):
        p=max(0,min(p,self._total_pages-1))
        if p==self.current_page and self.video_widgets: return
        self.current_page=p; self._refresh_page()

    def _refresh_page(self):
        # 重建 scrollable frame
        try:
            if self.video_frame: self.video_frame.destroy()
        except: pass
        try:
            self.video_frame = ctk.CTkFrame(self.list_card, fg_color="transparent")
            self.video_frame.pack(fill="both", expand=True, padx=6, pady=6)
        except:
            return
        self.video_widgets = []
        if not self.all_videos:
            ph=ctk.CTkLabel(self.video_frame,text="暂无视频，请先获取",font=ctk.CTkFont(size=13),
                             text_color=GTheme.TXT_MUTED); ph.pack(pady=40)
            self.video_widgets.append(ph)
        else:
            # 用 scrollable 包裹内容
            import tkinter as _tk
            canvas = _tk.Canvas(self.video_frame, bg=GTheme.BG_GLASS, highlightthickness=0)
            scrollbar = _tk.Scrollbar(self.video_frame, orient="vertical", command=canvas.yview)
            self._inner_frame = ctk.CTkFrame(canvas, fg_color="transparent")
            self._inner_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
            window_id=canvas.create_window((0, 0), window=self._inner_frame, anchor="nw")
            canvas.configure(yscrollcommand=scrollbar.set)
            canvas.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window_id,width=event.width))
            def _on_mousewheel(event):
                canvas.yview_scroll(int(-1*(event.delta/120)), "units")
            canvas.bind_all("<MouseWheel>", _on_mousewheel)
            for gi in self._page_global_idxs():
                v=self.all_videos[gi]
                if gi not in self.selection: self.selection[gi]=True
                checked=self.selection.get(gi,True)
                try:
                    row=self._make_video_row(self._inner_frame,gi,v,checked)
                    row.pack(fill="x",pady=1); self.video_widgets.append(row)
                except: break
        try:
            self.pg_lbl.configure(text=f"第 {self.current_page+1}/{self._total_pages} 页  ({len(self.filtered_idxs)})")
            self.pg_jump_var.set(str(self.current_page+1))
        except: pass
        self._update_sel_label()

    def _make_video_row(self,parent,gi,v,checked):
        row=ctk.CTkFrame(parent, fg_color=GTheme.BG_GLASS2 if gi%2==0 else GTheme.BG_GLASS,
                          corner_radius=8, height=36)
        # 勾选
        var=ctk.BooleanVar(value=checked)
        cb=ctk.CTkCheckBox(row, text="", variable=var, width=28, height=28,
            fg_color=GTheme.ACC, hover_color=GTheme.ACC2, corner_radius=6,
            command=lambda: self._toggle_sel(gi,var))
        cb.pack(side="left", padx=(8,4), pady=4)
        # 序号
        ctk.CTkLabel(row, text=f"{gi+1}", width=35, font=ctk.CTkFont(size=10),
                     text_color=GTheme.TXT_MUTED).pack(side="left")
        # 标题
        ctk.CTkLabel(row, text=v.get("title",""), anchor="w", font=ctk.CTkFont(size=11),
                     text_color=GTheme.TXT).pack(side="left", fill="x", expand=True, padx=4)
        # 时长
        ctk.CTkLabel(row, text=v.get("length",""), width=55, font=ctk.CTkFont(size=10),
                     text_color=GTheme.TXT_DIM).pack(side="right", padx=4)
        # 播放
        ctk.CTkLabel(row, text=self._fmt_play(v.get("play",0)), width=65,
                     font=ctk.CTkFont(size=10), text_color=GTheme.TXT_DIM).pack(side="right", padx=4)
        # 日期
        date=time.strftime("%Y-%m-%d",time.localtime(v.get("created",0)))
        ctk.CTkLabel(row, text=date, width=90, font=ctk.CTkFont(size=10),
                     text_color=GTheme.TXT_MUTED).pack(side="right", padx=4)
        row._gi=gi; row._var=var
        return row

    def _toggle_sel(self,gi,var):
        self.selection[gi]=var.get(); self._update_sel_label()

    def _refresh_checks(self):
        for row in self.video_widgets:
            gi=getattr(row,"_gi",None)
            if gi is not None and hasattr(row,"_var"):
                row._var.set(self.selection.get(gi,False))

    # ── 获取视频 ─────────────────────────────────────────────

    def _on_fetch(self):
        mid=self._mid(self.url_entry.get().strip())
        if not mid: messagebox.showerror("错误","请输入有效的B站UP主空间链接"); return
        self.info_lbl.configure(text="正在获取...")
        cancel=threading.Event()
        def task():
            try:
                self.client.init()
                name=self.client.get_user_name(mid)
                def prog(c,t):
                    self.root.after(0,lambda:self.info_lbl.configure(text=f"{name} | {c}/{t}"))
                vids=self.client.get_video_list(mid,progress_cb=prog,cancel_event=cancel)
                self.all_videos=vids; self.selection={}
                self.root.after(0,lambda:self._fetch_done(name,len(vids)))
            except Exception as e:
                self.root.after(0, self._fetch_err, str(e))
        self._fetch_cancel=cancel; threading.Thread(target=task,daemon=True).start()

    def _fetch_done(self,name,cnt):
        self.info_lbl.configure(text=f"{name} | 共 {cnt} 个视频")
        self.log(f"获取到 {cnt} 个视频"); self.filtered_idxs=list(range(cnt)); self.current_page=0
        if cnt>0: self._refresh_page()
        else: self.info_lbl.configure(text=f"{name} | 未获取到视频")

    def _fetch_err(self,err):
        self.info_lbl.configure(text="获取失败"); self.log(f"错误: {err}"); messagebox.showerror("获取失败",err)

    # ── 下载队列 ─────────────────────────────────────────────

    def _next_uid(self): self._uid_counter+=1; return self._uid_counter

    def _add_to_queue(self):
        selected=[gi for gi,ok in self.selection.items() if ok]
        if not selected: messagebox.showinfo("提示","请先勾选视频"); return
        dl=self.download_dir.get(); os.makedirs(dl,exist_ok=True); added=0
        for gi in selected:
            v=self.all_videos[gi]; title=v.get("title",""); bvid=v.get("bvid","")
            # 获取所有分P
            try:
                pages=self.client.get_pages(bvid)
            except Exception:
                pages=[{"cid":0,"part":"","page":1}]
            if not pages: pages=[{"cid":0,"part":"","page":1}]
            total_pages=len(pages)
            for pg in pages:
                page_num=pg.get("page",1)
                part_name=pg.get("part","").strip()
                cid=pg.get("cid",0)
                if total_pages>1 and part_name:
                    disp_title=f"{title} - P{page_num}: {part_name}"
                    safe=re.sub(r'[<>:"/\\|?*]',"_",f"{title}_P{page_num}_{part_name}")[:120]
                elif total_pages>1:
                    disp_title=f"{title} - P{page_num}"
                    safe=re.sub(r'[<>:"/\\|?*]',"_",f"{title}_P{page_num}")[:100]
                else:
                    disp_title=title
                    safe=re.sub(r'[<>:"/\\|?*]',"_",title)[:100]
                if os.path.isfile(os.path.join(dl,f"{safe}.mp4")): continue
                if any(it.bvid==bvid and it.page_name==part_name and it.status not in (DStatus.FAILED,DStatus.CANCELLED) for it in self.queue): continue
                self.queue.append(DownloadItem(uid=self._next_uid(),bvid=bvid,title=disp_title,
                    safe_title=safe,page_name=part_name,page_num=page_num,cid=cid)); added+=1
        if added:
            self.log(f"已添加 {added} 个任务"); self._switch_page("queue"); self._refresh_queue(); self._start_workers()
        else: self.log("没有新任务可添加")

    def _start_workers(self):
        active=sum(1 for t in self._worker_threads if t.is_alive())
        for _ in range(max(0,self.MAX_CONCURRENT-active)):
            t=threading.Thread(target=self._worker_loop,daemon=True)
            self._worker_threads.append(t); t.start()

    def _worker_loop(self):
        while True:
            item=None
            with self._queue_lock:
                for it in self.queue:
                    if it.status==DStatus.WAITING and not it.cancel_ev.is_set(): item=it; break
            if not item: return
            item.status=DStatus.DOWNLOADING; self.root.after(0,self._refresh_queue)
            try: self._download_item(item)
            except Exception as e:
                if item.status!=DStatus.CANCELLED: item.status=DStatus.FAILED; item.error=str(e); self.log(f"✗ {item.safe_title}: {e}")
            finally: self.root.after(0,self._refresh_queue)

    def _download_item(self,item):
        dl=self.download_dir.get(); qn=QUALITY_MAP.get(self.quality_var.get(),127)
        ref=f"https://www.bilibili.com/video/{item.bvid}" if item.page_num<=1 else f"https://www.bilibili.com/video/{item.bvid}?p={item.page_num}"
        final=os.path.join(dl,f"{item.safe_title}.mp4")
        if os.path.isfile(final): item.status=DStatus.COMPLETED; item.progress=100; return
        if item.cancel_ev.is_set(): item.status=DStatus.CANCELLED; return
        cid=item.cid or self.client.get_cid(item.bvid)
        if not cid: raise RuntimeError("无法获取CID")
        if item.cancel_ev.is_set(): item.status=DStatus.CANCELLED; return
        vu,au=self.client.get_play_url(item.bvid,cid,qn)
        if not vu: raise RuntimeError("无下载链接")
        if item.cancel_ev.is_set(): item.status=DStatus.CANCELLED; return
        v_sz=self.client.head_size(vu,ref); a_sz=self.client.head_size(au,ref)
        total_sz=v_sz+a_sz
        if total_sz>0: item.size_str=self._fmt_size(total_sz)
        def vprog(p,speed,dl_sz,_):
            item.progress=p*40; item.speed=self._fmt_speed(speed)
            if v_sz: item.size_str=f"{self._fmt_size(dl_sz)}/{self._fmt_size(v_sz)}"
        def aprog(p,speed,dl_sz,_):
            item.progress=40+p*40
            if a_sz: item.size_str=f"{self._fmt_size(v_sz+dl_sz)}/{self._fmt_size(total_sz)}"
        tv=os.path.join(dl,f".tv_{item.uid}.m4s"); ta=os.path.join(dl,f".ta_{item.uid}.m4s")
        try:
            self.client.download_stream(vu,tv,ref,vprog,item.cancel_ev,item.pause_ev)
            if item.cancel_ev.is_set(): item.status=DStatus.CANCELLED; return
            self.client.download_stream(au,ta,ref,aprog,item.cancel_ev,item.pause_ev)
            if item.cancel_ev.is_set(): item.status=DStatus.CANCELLED; return
            item.status=DStatus.MERGING; item.progress=85; self.root.after(0,self._refresh_queue)
            if self.ffmpeg:
                r=subprocess.run([self.ffmpeg,"-y","-i",tv,"-i",ta,"-c","copy","-movflags","+faststart",final],
                    capture_output=True,creationflags=0x08000000)
                if r.returncode!=0: raise RuntimeError(f"ffmpeg: {r.stderr.decode(errors='ignore')[:120]}")
                for f in [tv,ta]:
                    try: os.remove(f)
                    except: pass
            else:
                shutil.move(tv,final)
                try: os.remove(ta)
                except: pass
            item.status=DStatus.COMPLETED; item.progress=100; item.speed=""
            item.size_str=self._fmt_size(os.path.getsize(final)); self.log(f"✓ {item.safe_title}")
        except:
            for f in [tv,ta]:
                try: os.remove(f)
                except: pass
            raise

    def _refresh_queue(self):
        for w in self.q_frame.winfo_children(): w.destroy()
        active=waiting=done=0
        for i,item in enumerate(self.queue):
            bg=GTheme.BG_GLASS2 if i%2==0 else GTheme.BG_GLASS
            row=ctk.CTkFrame(self.q_frame, fg_color=bg, corner_radius=8, height=52)
            row.pack(fill="x", pady=1); row.pack_propagate(False)
            # 状态图标
            icon=_STATUS_ICON.get(item.status.value,"")
            ctk.CTkLabel(row,text=icon,width=28,font=ctk.CTkFont(size=14)).pack(side="left",padx=(8,2),pady=4)
            # 标题 + 进度条
            mid_frame=ctk.CTkFrame(row,fg_color="transparent")
            mid_frame.pack(side="left",fill="both",expand=True,padx=4,pady=4)
            ctk.CTkLabel(mid_frame,text=item.title[:50],anchor="w",
                font=ctk.CTkFont(size=11),text_color=GTheme.TXT).pack(anchor="w")
            # 进度条
            pbar_frame=ctk.CTkFrame(mid_frame,fg_color="transparent",height=14)
            pbar_frame.pack(fill="x",pady=(2,0))
            pbar=ctk.CTkProgressBar(pbar_frame, width=250, height=6, corner_radius=3,
                fg_color=GTheme.BG_DEEP, progress_color=GTheme.ACC if item.status!=DStatus.FAILED else GTheme.ERR)
            pbar.set(item.progress/100); pbar.pack(side="left",fill="x",expand=True)
            # 百分比
            ctk.CTkLabel(pbar_frame,text=f"{item.progress:.0f}%",width=40,
                font=ctk.CTkFont(size=9),text_color=GTheme.TXT_MUTED).pack(side="left",padx=(4,0))
            # 右侧信息
            info_frame=ctk.CTkFrame(row,fg_color="transparent",width=180)
            info_frame.pack(side="right",padx=8,pady=4); info_frame.pack_propagate(False)
            # 状态
            stxt={"waiting":"等待中","downloading":"下载中","merging":"合并中","paused":"已暂停",
                   "completed":"已完成","failed":"失败","cancelled":"已取消"}[item.status.value]
            sclr={"waiting":GTheme.TXT_DIM,"downloading":GTheme.ACC,"merging":GTheme.ACC2,
                   "paused":GTheme.WARN,"completed":GTheme.ACC3,"failed":GTheme.ERR,"cancelled":GTheme.TXT_MUTED}[item.status.value]
            ctk.CTkLabel(info_frame,text=stxt,font=ctk.CTkFont(size=10),text_color=sclr).pack(anchor="e")
            # 速度 + 大小
            if item.speed: ctk.CTkLabel(info_frame,text=item.speed,font=ctk.CTkFont(size=9),text_color=GTheme.TXT_MUTED).pack(anchor="e")
            if item.size_str: ctk.CTkLabel(info_frame,text=item.size_str,font=ctk.CTkFont(size=9),text_color=GTheme.TXT_MUTED).pack(anchor="e")
            # 操作按钮
            act_frame=ctk.CTkFrame(row,fg_color="transparent")
            act_frame.pack(side="right",padx=4,pady=4)
            if item.status in (DStatus.DOWNLOADING,DStatus.MERGING):
                SecondaryButton(act_frame,text="⏸",width=28,command=lambda it=item:self._q_pause(it)).pack(side="left",padx=1)
                DangerButton(act_frame,text="✕",width=28,command=lambda it=item:self._q_cancel(it)).pack(side="left",padx=1)
            elif item.status==DStatus.PAUSED:
                SuccessButton(act_frame,text="▶",width=28,command=lambda it=item:self._q_resume(it)).pack(side="left",padx=1)
                DangerButton(act_frame,text="✕",width=28,command=lambda it=item:self._q_cancel(it)).pack(side="left",padx=1)
            elif item.status==DStatus.WAITING:
                DangerButton(act_frame,text="✕",width=28,command=lambda it=item:self._q_cancel(it)).pack(side="left",padx=1)
            elif item.status in (DStatus.FAILED,DStatus.CANCELLED):
                SecondaryButton(act_frame,text="🔄",width=28,command=lambda it=item:self._q_retry(it)).pack(side="left",padx=1)
                SecondaryButton(act_frame,text="✕",width=28,command=lambda it=item:self._q_remove(it)).pack(side="left",padx=1)
            elif item.status==DStatus.COMPLETED:
                SecondaryButton(act_frame,text="✕",width=28,command=lambda it=item:self._q_remove(it)).pack(side="left",padx=1)
            if item.status==DStatus.COMPLETED: done+=1
            elif item.status==DStatus.WAITING: waiting+=1
            elif item.status in (DStatus.DOWNLOADING,DStatus.MERGING): active+=1
        self.q_lbl.configure(text=f"队列: {len(self.queue)}  |  下载中 {active}  等待 {waiting}  已完成 {done}")

    def _q_pause(self,it):
        it.pause_ev.clear(); it.status=DStatus.PAUSED; self.log(f"⏸ {it.safe_title}"); self._refresh_queue()

    def _q_resume(self,it):
        it.pause_ev.set(); it.status=DStatus.DOWNLOADING; self.log(f"▶ {it.safe_title}"); self._refresh_queue()

    def _q_cancel(self,it):
        it.cancel_ev.set(); it.pause_ev.set(); it.status=DStatus.CANCELLED
        self.log(f"🚫 {it.safe_title}"); self._refresh_queue()

    def _q_retry(self,it):
        it.status=DStatus.WAITING; it.progress=0; it.error=""; it.pause_ev.set(); it.cancel_ev.clear()
        self.log(f"🔄 {it.safe_title}"); self._refresh_queue(); self._start_workers()

    def _q_remove(self,it):
        it.cancel_ev.set(); it.pause_ev.set(); self.queue.remove(it); self._refresh_queue()

    def _q_pause_all(self):
        for it in self.queue:
            if it.status in (DStatus.DOWNLOADING,DStatus.MERGING,DStatus.WAITING):
                it.pause_ev.clear()
                if it.status!=DStatus.WAITING: it.status=DStatus.PAUSED
        self.log("全部暂停"); self._refresh_queue()

    def _q_start_all(self):
        for it in self.queue:
            if it.status==DStatus.PAUSED: it.pause_ev.set(); it.status=DStatus.DOWNLOADING
        self.log("全部开始"); self._refresh_queue(); self._start_workers()

    def _q_cancel_all(self):
        for it in list(self.queue): it.cancel_ev.set(); it.pause_ev.set(); it.status=DStatus.CANCELLED
        self.log("全部取消"); self._refresh_queue()

    def _q_clear_done(self):
        before=len(self.queue)
        self.queue=[i for i in self.queue if i.status!=DStatus.COMPLETED]
        self.log(f"已清理 {before-len(self.queue)} 个"); self._refresh_queue()

    def _refresh_timer(self):
        if any(it.status in (DStatus.DOWNLOADING,DStatus.MERGING) for it in self.queue): self._refresh_queue()
        self.root.after(1000,self._refresh_timer)

    def run(self):
        self.root.mainloop()

if __name__=="__main__":
    BiliBatchApp().run()
