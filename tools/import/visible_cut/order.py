import numpy as np,meshoptimizer as mo,subprocess,glob,sys,donor

ROOM=dict(hi={'paintdoor':31984,'trimdoor':83888,'lamps':21232,'int_b':62656,'lens_r':12960,'lens_f':4224,'glass':9808,'paint':157264,'trim_b':129072,'trim_a':218608,'int_a':52400},mid={'paintdoor':16864,'trimdoor':38912,'lamps':9056,'int_b':34272,'lens_r':2080,'lens_f':3488,'glass':7488,'paint':90128,'trim_b':78608,'trim_a':142816,'int_a':26192},l1={'paintdoor':4768,'trimdoor':11248,'lamps':2144,'int_b':9392,'lens_r':1088,'lens_f':896,'glass':2032,'paint':17632,'trim_b':29616,'trim_a':38256,'int_a':7520},low={'body':15648,'lens':240,'glass':560})
ROOM=donor.J.get('room',ROOM)
def bytag(idx,tag): return idx[np.argsort(tag[idx[:,0]],kind='stable')]
def fifo(idx,nv,c):
    d=np.zeros(idx.size,np.uint32); mo.optimize_vertex_cache_fifo(d,idx.reshape(-1).astype(np.uint32),vertex_count=nv,cache_size=c); return d.reshape(-1,3)
def strip(idx,nv):
    d=np.zeros(idx.size,np.uint32); mo.optimize_vertex_cache_strip(d,idx.reshape(-1).astype(np.uint32),vertex_count=nv); return d.reshape(-1,3)
def vc(idx,nv):
    d=np.zeros(idx.size,np.uint32); mo.optimize_vertex_cache(d,idx.reshape(-1).astype(np.uint32),vertex_count=nv); return d.reshape(-1,3)
