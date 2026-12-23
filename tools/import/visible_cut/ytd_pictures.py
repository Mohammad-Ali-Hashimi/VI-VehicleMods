"""Save every texture of an add-on's .ytd as <name>.png, the input ../atlas.py and cut.py (folder tex) want.

    python tools/import/visible_cut/ytd_pictures.py <file.ytd> <out folder>

For the newer .ytd layout (version 5), which the add-ons in use have: width and height at +0x18 of a texture, the DXGI format at +0x1f, the
pixels' place at +0x38. ../ytd_texture.py reads the older one."""
import sys,struct,zlib,io,os
from PIL import Image
def size(f): return (0x200<<(f&15))*sum(((f>>s)&m)<<k for k,(s,m) in enumerate([(27,1),(26,1),(25,1),(24,1),(17,127),(11,63),(7,15),(5,3),(4,1)]))
def dds(fcc,w,h,d):
    cc=struct.pack('<4s',fcc); return b'DDS '+struct.pack('<7I44x',124,0x81007,h,w,len(d),0,1)+struct.pack('<2I4s5I',32,4,cc,0,0,0,0,0)+struct.pack('<5I',0x1000,0,0,0,0)+d
def main(f,out):
    b=open(f,'rb').read(); m,v,sf,gf=struct.unpack('<4s3I',b[:16]); raw=zlib.decompress(b[16:],-15); vs=size(sf); V,G=raw[:vs],raw[vs:]; os.makedirs(out,exist_ok=True); n=0
    P=lambda o:struct.unpack_from('<Q',V,o)[0]-0x50000000
    items=P(0x30); cnt=struct.unpack_from('<H',V,0x38)[0]
    for i in range(cnt):
        t=P(items+8*i); np_=P(t+0x28); name=V[np_:np_+64].split(b'\0')[0].decode(); w,h=struct.unpack_from('<2H',V,t+0x18); fm=V[t+0x1f]; o=struct.unpack_from('<Q',V,t+0x38)[0]-0x60000000
        L=((w+3)//4)*((h+3)//4)*16
        if fm in(87,88,91): im=Image.frombytes('RGBA',(w,h),G[o:o+w*h*4],'raw','BGRA')
        elif fm in(28,29): im=Image.frombytes('RGBA',(w,h),G[o:o+w*h*4])
        elif fm in(71,72): im=Image.open(io.BytesIO(dds(b'DXT1',w,h,G[o:o+L//2]))).convert('RGBA')
        elif fm in(74,75): im=Image.open(io.BytesIO(dds(b'DXT3',w,h,G[o:o+L]))).convert('RGBA')
        elif fm in(77,78): im=Image.open(io.BytesIO(dds(b'DXT5',w,h,G[o:o+L]))).convert('RGBA')
        elif fm==80: im=Image.open(io.BytesIO(dds(b'ATI1',w,h,G[o:o+L//2]))).convert('RGBA')
        elif fm==83: im=Image.open(io.BytesIO(dds(b'ATI2',w,h,G[o:o+L]))).convert('RGBA')
        elif fm==61: im=Image.frombytes('L',(w,h),G[o:o+w*h]).convert('RGBA')
        else: print('skip',name,fm,w,h); continue
        im.save(f'{out}/{name.lower()}.png'); n+=1
    print(f,cnt,'textures',n,'saved')
if __name__=="__main__": main(*sys.argv[1:])
