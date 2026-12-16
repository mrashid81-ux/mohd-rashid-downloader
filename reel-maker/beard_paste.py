"""Face swappers drop facial hair. This pastes the real beard/moustache/mouth area from MAN_PHOTO onto every male face.
Usage: python3 beard_paste.py MAN_PHOTO FRAMES_DIR   (edits PNGs in place)"""
import sys, glob, cv2, numpy as np
from insightface.app import FaceAnalysis
A=FaceAnalysis(name='buffalo_l',providers=['CPUExecutionProvider'],allowed_modules=['detection','landmark_2d_106','genderage']);A.prepare(ctx_id=-1,det_size=(640,640),det_thresh=0.3)
src=cv2.imread(sys.argv[1]); sf=max(A.get(src),key=lambda f:f.bbox[2]-f.bbox[0])
def lab_match(a,b,m):
    a=cv2.cvtColor(a,cv2.COLOR_BGR2LAB).astype(np.float32); b=cv2.cvtColor(b,cv2.COLOR_BGR2LAB).astype(np.float32); w=m[...,0]>0.5
    for c in range(3):
        ma,sa=a[...,c][w].mean(),a[...,c][w].std()+1; mb,sb=b[...,c][w].mean(),b[...,c][w].std()+1
        k=1.0 if c==0 else 0.7
        a[...,c]=a[...,c]-ma+mb*k+ma*(1-k)
    return cv2.cvtColor(np.clip(a,0,255).astype(np.uint8),cv2.COLOR_LAB2BGR)
def paste(im):
    out=im.copy()
    for f in A.get(im):
        if f.sex!='M': continue
        M,_=cv2.estimateAffinePartial2D(sf.landmark_2d_106.astype(np.float32),f.landmark_2d_106.astype(np.float32),method=cv2.LMEDS)
        w=cv2.warpAffine(src,M,(im.shape[1],im.shape[0]),flags=cv2.INTER_LANCZOS4)
        L=f.landmark_2d_106; m=np.zeros(im.shape[:2],np.float32)
        jaw=L[0:33]; nose_y=L[86][1] if len(L)>86 else f.kps[2][1]
        top=f.kps[2][1]-0.15*(f.kps[3][1]-f.kps[2][1])  # a bit above nose tip
        pts=np.vstack([jaw[jaw[:,1]>=top], [[f.kps[3][0]+ (f.kps[4][0]-f.kps[3][0])*1.4, top],[f.kps[3][0]-(f.kps[4][0]-f.kps[3][0])*0.4, top]]]).astype(np.int32)
        cv2.fillConvexPoly(m,cv2.convexHull(pts),1)
        s=max(3,(f.bbox[2]-f.bbox[0])/18); m=cv2.GaussianBlur(cv2.erode(m,np.ones((int(s),int(s)))),(0,0),s)[...,None]
        w=lab_match(w,im,np.repeat(m,3,2))
        out=(w*m+out*(1-m)).astype(np.uint8)
    return out
import os
for p in sorted(glob.glob(sys.argv[2]+'/*.png')):
    cv2.imwrite(p,paste(cv2.imread(p)))
