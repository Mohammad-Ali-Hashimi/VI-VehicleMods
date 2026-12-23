"""The source car: triangles with material, texture colour, bone and its opening part."""
import json,struct,numpy as np,os
from PIL import Image
from collections import Counter
CT={5120:np.int8,5121:np.uint8,5122:np.int16,5123:np.uint16,5125:np.uint32,5126:np.float32};NC={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}
class Glb:
    def __init__(s,path):
        raw=open(path,'rb').read(); n=struct.unpack('<I',raw[12:16])[0]; s.g=json.loads(raw[20:20+n]); s.b=np.frombuffer(raw,np.uint8)[28+n:]
    def acc(s,i):
        a=s.g["accessors"][i];v=s.g["bufferViews"][a["bufferView"]];dt,nc=np.dtype(CT[a["componentType"]]),NC[a["type"]]
        off=v.get("byteOffset",0)+a.get("byteOffset",0);st=v.get("byteStride",dt.itemsize*nc)
        idx=off+np.arange(a["count"])[:,None]*st+np.arange(dt.itemsize*nc)[None]
        o=np.frombuffer(s.b[idx].tobytes(),dt).reshape(a["count"],nc)
        return o/np.iinfo(dt).max if a.get("normalized") else o
def tex_of(m):
    t={x["parameter"]:x["texture"] for x in m.get("extras",{}).get("rage",{}).get("textures",[])}
    return t.get("DiffuseTex") or t.get("DiffuseSampler") or ""

import trimesh
from trimesh.ray.ray_pyembree import RayMeshIntersector
def render(P,T,col,eye,tgt,w=1200,h=700,fov=30,out=None,up=(0,0,1),cull=False):
    """P verts, T tris, col per tri rgb 0..1"""
    m=trimesh.Trimesh(P,T,process=False); R=RayMeshIntersector(m)
    f=np.array(tgt,float)-eye; f/=np.linalg.norm(f); r=np.cross(f,up); r/=np.linalg.norm(r); u=np.cross(r,f)
    s=np.tan(np.radians(fov/2)); x=(np.arange(w)+.5)/w*2-1; y=1-(np.arange(h)+.5)/h*2
    X,Y=np.meshgrid(x*s*w/h,y*s); d=f+X[...,None]*r+Y[...,None]*u; d=d.reshape(-1,3); d/=np.linalg.norm(d,axis=1)[:,None]
    o=np.tile(np.array(eye,float),(len(d),1)); hit=R.intersects_first(o,d)
    img=np.ones((len(d),3))*.55; k=hit>=0; n=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); n/=np.linalg.norm(n,axis=1)[:,None]+1e-12
    nn=n[hit[k]]; lam=np.abs((nn*np.array([.3,.25,.92])/np.linalg.norm([.3,.25,.92])).sum(1)); face=np.abs((nn*d[k]).sum(1))
    back=(nn*d[k]).sum(1)>0
    c=col[hit[k]]*(0.25+0.45*lam+0.4*face)[:,None]
    if cull: c[back]=[.9,0,.9]
    img[k]=c
    im=Image.fromarray((np.clip(img,0,1)*255).astype(np.uint8).reshape(h,w,3))
    if out: im.save(out)
    return im
def sheet(ims,cols,out):
    w,h=ims[0].size; S=Image.new('RGB',(w*cols,h*((len(ims)+cols-1)//cols)))
    for i,m in enumerate(ims): S.paste(m,((i%cols)*w,(i//cols)*h))
    S.save(out,quality=88)
