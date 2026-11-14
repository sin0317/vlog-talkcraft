"""vlog-talkcraft 核心：配置、草稿加解密、读写、索引、路径

所有脚本都从这里取路径，不要在业务脚本里写死目录。
"""
import ctypes, json, os, re, subprocess, sys, uuid
from ctypes import c_void_p, c_char, c_char_p, c_size_t, c_bool, POINTER, Structure, Union

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ROOT = r'D:\Program Files\JianyingPro Drafts'
DEFAULT_IDX = os.path.expandvars(
    r'%LOCALAPPDATA%\JianyingPro\User Data\Projects\com.lveditor.draft\root_meta_info.json')

# ────────────────────────── 配置 ──────────────────────────


def load_project(path=None):
    """project.json：本片的全部工程参数。不传则找当前目录的 project.json。"""
    p = path or os.path.join(os.getcwd(), 'project.json')
    if not os.path.exists(p):
        sys.exit(f'找不到 project.json：{p}\n先用 scripts/inspect.py 生成一份。')
    cfg = json.load(open(p, encoding='utf-8'))
    cfg['_path'] = p
    cfg['_dir'] = os.path.dirname(os.path.abspath(p))
    cfg.setdefault('draft_root', DEFAULT_ROOT)
    cfg.setdefault('index_path', DEFAULT_IDX)
    cfg.setdefault('fps', 30)
    cfg.setdefault('width', 1920)
    cfg.setdefault('height', 1080)
    cfg.setdefault('brand', {})
    return cfg


def work(cfg, name='work'):
    """工程内的工作目录，所有中间产物都放这里。"""
    d = os.path.join(cfg['_dir'], name)
    os.makedirs(d, exist_ok=True)
    return d


def path(cfg, name):
    return os.path.join(work(cfg), name)


# ────────────────────────── 加解密 ──────────────────────────

K_DEC = ("?decrypt@EncryptUtils@lvve@@QEAA?AV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@"
         "AEBV34@0AEA_N@Z")
K_ENC = ("?encrypt@EncryptUtils@lvve@@QEAA?AV?$basic_string@DU?$char_traits@D@std@@V?$allocator@D@2@@std@@"
         "AEBV34@@Z")
K_EN = "?enable@EncryptUtils@lvve@@QEAAX_N@Z"


class _U(Union):
    _fields_ = [('small', c_char * 16), ('ptr', c_char_p)]


class _MS(Structure):
    _fields_ = [('data', _U), ('size', c_size_t), ('capacity', c_size_t)]


_dll = None


def _lib(cfg):
    global _dll
    if _dll is None:
        dllpath = cfg.get('dji_dll')
        if not dllpath or not os.path.exists(dllpath):
            sys.exit('project.json 缺 dji_dll（剪映安装目录下的 videoeditor.dll）')
        _dll = ctypes.WinDLL(dllpath)
        _dll.__dec = getattr(_dll, K_DEC); _dll.__dec.restype = POINTER(_MS)
        _dll.__dec.argtypes = [c_void_p, POINTER(_MS), POINTER(_MS), POINTER(_MS), POINTER(c_bool)]
        _dll.__enc = getattr(_dll, K_ENC); _dll.__enc.restype = POINTER(_MS)
        _dll.__enc.argtypes = [c_void_p, POINTER(_MS), POINTER(_MS)]
        _dll.__ena = getattr(_dll, K_EN); _dll.__ena.restype = None
        _dll.__ena.argtypes = [c_void_p, c_bool]
    return _dll


def _mk(v):
    s = _MS(); s.capacity = 15
    if len(v) < 16:
        s.data.small = v + b'\0' * (16 - len(v)); s.size = len(v); return s, None
    b = ctypes.create_string_buffer(v, len(v))
    s.data.ptr = ctypes.cast(b, c_char_p); s.size = len(v); s.capacity = len(v); return s, b


def _take(s):
    return bytes(s.data.small)[:s.size] if s.capacity < 16 else ctypes.string_at(s.data.ptr, s.size)


def read_json(cfg, p):
    """剪映的草稿/元信息都是加密的，统一走这里。"""
    d = _lib(cfg)
    raw = open(p, 'rb').read()
    try:
        i, _ = _mk(raw); pr, _ = _mk(b'{}'); o = _MS(); o.capacity = 15; ok = c_bool(False)
        d.__dec(None, ctypes.byref(o), ctypes.byref(i), ctypes.byref(pr), ctypes.byref(ok))
        return json.loads(_take(o).decode('utf-8'))
    except Exception:
        return json.loads(raw.decode('utf-8'))   # 明文草稿（少见）


def write_json(cfg, p, obj):
    d = _lib(cfg)
    b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
    d.__ena(None, True)
    i, _ = _mk(b); o = _MS(); o.capacity = 15
    d.__enc(None, ctypes.byref(o), ctypes.byref(i))
    open(p, 'wb').write(_take(o))


# ────────────────────────── 草稿 ──────────────────────────


def draft_dir(cfg, name):
    return os.path.join(cfg['draft_root'], name)


def load(name, cfg, base='draft_content.json'):
    return read_json(cfg, os.path.join(draft_dir(cfg, name), base))


def material_map(d):
    """id → 素材对象（跨 videos/audios/texts…）。"""
    out = {}
    for kind, arr in d.get('materials', {}).items():
        if isinstance(arr, list):
            for x in arr:
                if isinstance(x, dict) and 'id' in x:
                    out[x['id']] = x
    return out


def main_segments(d):
    """第一条视频轨＝主画面。"""
    for t in d['tracks']:
        if t['type'] == 'video' and t['segments']:
            return t['segments']
    return []


def duration(d):
    return d.get('duration', 0) / 1e6


def tc(t, ms=True):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f'{h:02d}:{m:02d}:{s:06.3f}'.replace('.', ',') if ms else f'{m:02d}:{s:04.1f}'


def jianying_running():
    try:
        r = subprocess.run(['tasklist'], capture_output=True, text=True, errors='ignore')
        return 'jianying' in (r.stdout or '').lower()
    except Exception:
        return False


def register(cfg, name, timeline_id=None):
    """把草稿登记进剪映索引，让它出现在草稿列表里。"""
    idx = cfg['index_path']
    if not os.path.exists(idx):
        return 0
    d = json.loads(open(idx, 'rb').read().decode('utf-8', 'ignore'))
    dd = draft_dir(cfg, name)
    rows = d.setdefault('all_draft_store', [])
    for x in rows:
        if os.path.normcase(x.get('draft_fold_path', '')) == os.path.normcase(dd):
            return 0
    rows.append({
        'draft_id': str(uuid.uuid4()).upper(),
        'draft_name': name,
        'draft_fold_path': dd,
        'draft_json_file': os.path.join(dd, 'draft_content.json'),
        'draft_cover': os.path.join(dd, 'draft_cover.jpg'),
        'draft_root_path': cfg['draft_root'],
        'tm_duration': 0, 'tm_video_duration': 0,
        'create_time': 0, 'modify_time': 0,
        'last_open_time': 0, 'draft_type': '',
        'draft_removable': True, 'draft_timeline_material': [], 'draft_settings': {},
    })
    open(idx, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False))
    return 1
