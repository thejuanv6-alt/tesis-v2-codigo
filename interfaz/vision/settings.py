from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT.parent / 'runs_obb'

_model_file = ROOT / 'modelos_path.txt'
if _model_file.is_file():
    _custom = _model_file.read_text(encoding='utf-8-sig').strip()
    if _custom: MODELS = Path(_custom).expanduser()
CONFIG = ROOT / 'config' / 'settings.json'
OUTPUT = ROOT / 'resultados'
NAMES = {0: 'baterias_litio', 1: 'cilindricas', 2: 'cuadrada'}
DEFAULT = dict(model='', source='Cámara', camera=0, file='', conf=.25, iou=.45,
               imgsz=320, device='0', thickness=2, labels=True, confidence=True,
               center=True, angle=True, mirror=False, rotation=0, classes=[0,1,2],
               roi_enabled=False, roi_points=[], roi_crop=True, roi_show=True,
               roi_center=True, roi_overlap=80, size_filter=False, min_length=10,
               max_length=180, process_zoom=1., view_zoom=1., view_roi=False)

def load():
    try:
        data = json.loads(CONFIG.read_text(encoding='utf-8'))
        return {**DEFAULT, **{k:v for k,v in data.items() if k in DEFAULT}}
    except (OSError, ValueError, AttributeError):
        return DEFAULT.copy()

def save(data):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(CONFIG)

def models():
    return sorted(MODELS.rglob('best.pt')) if MODELS.exists() else []
