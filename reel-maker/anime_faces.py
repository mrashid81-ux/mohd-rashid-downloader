"""Turn real-looking swapped faces into soft anime faces (AnimeGANv2 face_paint_512_v2).
Usage: python3 anime_faces.py FRAMES_DIR   (edits every PNG in place)"""
import sys, glob, cv2, numpy as np, torch
sys.path.insert(0, '/opt/animegan/animegan2-pytorch')
from model import Generator
from insightface.app import FaceAnalysis
G = Generator().eval()
G.load_state_dict(torch.load('/opt/animegan/animegan2-pytorch/weights/face_paint_512_v2.pt', map_location='cpu'))
A = FaceAnalysis(name='buffalo_l', providers=['CPUExecutionProvider']); A.prepare(ctx_id=-1, det_size=(640, 640), det_thresh=0.3)
STRENGTH = 0.4  # how much anime look (0..1)

def style(img):
    x = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).float() / 127.5 - 1
    with torch.no_grad(): y = G(x[None])[0]
    y = ((y.clamp(-1, 1) + 1) * 127.5).permute(1, 2, 0).numpy().astype(np.uint8)
    return cv2.cvtColor(y, cv2.COLOR_RGB2BGR)

for p in sorted(glob.glob(sys.argv[1] + '/*.png')):
    im = cv2.imread(p); out = im.copy(); H, W = im.shape[:2]
    for f in A.get(im):
        x0, y0, x1, y1 = f.bbox; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; s = max(x1 - x0, y1 - y0) * 1.6
        X0, Y0, X1, Y1 = [int(v) for v in (max(0, cx - s / 2), max(0, cy - s / 2), min(W, cx + s / 2), min(H, cy + s / 2))]
        crop = im[Y0:Y1, X0:X1]; h, w = crop.shape[:2]
        st = cv2.resize(style(cv2.resize(crop, (512, 512))), (w, h))
        st = cv2.addWeighted(st, STRENGTH, cv2.bilateralFilter(crop, 9, 60, 9), 1 - STRENGTH, 0)
        m = np.zeros((h, w), np.float32)
        cv2.ellipse(m, (int(cx - X0), int(cy - Y0)), (int((x1 - x0) * 0.62), int((y1 - y0) * 0.7)), 0, 0, 360, 1, -1)
        m = cv2.GaussianBlur(m, (0, 0), max(3, w / 25))[..., None]
        out[Y0:Y1, X0:X1] = (st * m + crop * (1 - m)).astype(np.uint8)
    cv2.imwrite(p, out)
