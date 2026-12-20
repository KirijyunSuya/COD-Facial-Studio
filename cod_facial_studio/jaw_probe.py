# SPDX-License-Identifier: GPL-3.0-or-later
"""Validation for reduced jaw rigs. All distances in interocular units."""
import numpy as np
from mathutils.bvhtree import BVHTree

def select(a):
    from .graph import jaw
    valid=set()
    for n in jaw['targets']:
        if n.startswith(('j_nasolabial','j_lip_top_','bone_')):continue
        e=a.evidence.get(n)
        if not e or not e['direct'] or e['count']<3:continue
        issue=a.info['issues'].get(n)
        if issue:
            if issue!='位置或蒙皮区域异常' or not n.startswith(('j_jaw_','j_chin','j_lowergum','j_lip_bot')):continue
            x,y,z=e['center']
            if not (-2.5<z<-.55 and abs(y)<1.35 and abs(x)<1.1):continue
            if ('_le_' in n and y<.08) or ('_ri_' in n and y>-.08):continue
        valid.add(n)
    if not {'j_lowergum','j_lip_bot','j_chin'}<=valid:return set()
    if not all(any(t.startswith('j_jaw_'+s+'_') for t in valid) for s in ('le','ri')):return set()
    return valid

def masks(meshes):
    groups={};spans=[];edges=[];offset=0
    for o in meshes:
        lookup={g.index:g.name for g in o.vertex_groups if g.name.startswith(('j_jaw_','j_chin','j_lip_bot','j_lip_top','j_lowergum','j_uppergum','j_mouthcorner','j_tongue_'))}
        m=o.data
        for v in m.vertices:
            for g in v.groups:
                if g.group in lookup and g.weight>.06:
                    groups.setdefault(lookup[g.group],[]).append(offset+v.index)
        ed=np.empty(2*len(m.edges),dtype='i');m.edges.foreach_get('vertices',ed)
        edges.append(ed.reshape(-1,2)+offset)
        spans.append((offset,offset+len(m.vertices),o))
        offset+=len(m.vertices)
    return {k:np.asarray(v) for k,v in groups.items()},spans,np.vstack(edges)

def inspect(base,v,m):
    groups,spans,edges=m
    delta=v-base
    mag=np.linalg.norm(delta,axis=1)
    x,y,z=base.T
    def ids(n):return groups.get(n,np.empty(0,dtype=int))
    def side(s):return np.unique(np.concatenate([ids('j_jaw_'+s+'_'+str(i)) for i in [1,2,3]]))
    lower,upper=ids('j_lowergum'),ids('j_uppergum')
    lip,top=ids('j_lip_bot'),ids('j_lip_top')
    if min(map(len,[lower,upper,lip,top,ids('j_chin')]))<5:return dict(ok=False,reason='牙列或唇缘参考不足')
    # Pick the facial surface, not a detached tooth or a beard card.
    def subset(idx,lo,hi):return idx[(idx>=lo)&(idx<hi)]
    lo,hi,obj=max(spans,key=lambda q:(len(subset(ids('j_chin'),*q[:2]))>0, len(subset(lip,*q[:2])), len(subset(top,*q[:2]))))
    mid=float(np.median(y[lower]))
    def center(idx):
        t=subset(idx,lo,hi)
        return t[abs(y[t]-mid)<.15]
    l,t=center(lip),center(top)
    if min(len(l),len(t))<3:return dict(ok=False,reason='无法定位中央唇缘')
    def rim(idx,sign):
        front=idx[x[idx]>np.percentile(x[idx],35)]
        return front[sign*z[front]>=np.percentile(sign*z[front],65)]
    bot,up=rim(l,1),rim(t,-1)
    if not len(bot) or not len(up):return dict(ok=False,reason='唇缘不足')
    def down(idx):return -float(np.median(delta[idx,2])) if len(idx) else 0.
    def contour(idx):
        t=subset(idx,lo,hi)
        t=t[(z[t]<np.median(z[lower])+.08)&(abs(y[t])<1.25)]
        return down(t)
    chin=contour(ids('j_chin'))
    left,right=[contour(side(s)) for s in ('le','ri')]
    teeth=down(lower);fixed=float(mag[upper].max())
    sep=down(bot)-down(up)
    # Only exempt a peripheral lower-face point if it actually carries jaw weights.
    linked=np.zeros(len(v),bool)
    for idx in [side('le'),side('ri'),ids('j_chin')]:linked[idx]=True
    outside=(z>-.25)|(z<-2.65)|((abs(y)>1.12)&~(linked&(z<-.55)&(abs(y)<1.5)))
    spill=float(mag[outside].max(initial=0))
    i,j=edges.T
    length=np.linalg.norm(base[i]-base[j],axis=1)
    changed=(length>.001)&((mag[i]+mag[j])>.0001)
    ratio=np.linalg.norm(v[i[changed]]-v[j[changed]],axis=1)/length[changed]
    stretch=float(ratio.max(initial=1));shrink=float(ratio.min(initial=1))
    # Tiny lip-corner edges can have high ratios even on the reference rig.
    # Check both spatial extent and absolute excess, retaining raw maxima.
    if not ratio.size:return dict(ok=False,reason='无有效变化边')
    high=float(np.percentile(ratio,99.9))
    excess=float(((ratio-2)*length[changed]).max(initial=0))
    # Frontal rays through the actual mouth opening on the same skin object.
    polys=[p.vertices[:] for p in obj.data.polygons]
    ref=float(min(np.median(x[bot]),np.median(x[up])))
    h=float((np.median(z[bot])+np.median(z[up]))/2)
    def aperture(pts):
        tree=BVHTree.FromPolygons(pts[lo:hi],polys)
        gaps=[]
        for yy in (mid-.05,mid,mid+.05):
            run=-1;best=0
            for zz in np.arange(h-.30,h+.11,.004):
                hit=tree.ray_cast((ref+1,yy,zz),(-1,0,0),1.14)[0]
                if hit is not None:
                    if run>=0:best=max(best,run)
                    run=0
                elif run>=0:run+=1
            gaps.append(best*.004)
        return float(np.median(gaps))
    closed=aperture(base);opened=aperture(v)
    tests={'下牙下降':.04<teeth<.27,'上牙稳定':fixed<.001,'唇缘分离':sep>.025,
        '可见开口':opened-closed>.015,'下巴随动':.22*teeth<chin<1.65*teeth,
        '左右轮廓':min(left,right)>.002 and abs(left-right)<.45*teeth,
        '非目标区域':spill<max(.003,.16*teeth),'拉伸':high<2 and excess<.009 and shrink>.25,
        '位移范围':np.isfinite(v).all() and mag.max()<.32}
    return dict(ok=bool(all(tests.values())),reason='、'.join(k for k,b in tests.items() if not b),
        lower=teeth,upper=fixed,lip_gain=sep,chin=chin,left=left,right=right,spill=spill,
        stretch=stretch,p999=high,excess=excess,min_edge=shrink,closed=closed,opened=opened,skin=obj.name,tongue=down(ids('j_tongue_0')))

def probe(r,a,p):
    from .reconstruct import isolated,apply_plan,sandbox,coords
    trial=isolated(a);apply_plan(trial,'JawOpen',p)
    with sandbox(r,trial) as (clone,meshes,c):
        base=coords(clone,meshes,a)
        m=masks(meshes)
        c['JawOpen']=1.;c.update_tag()
        stat=inspect(base,coords(clone,meshes,a),m)
        c['JawOpen']=0.;c.update_tag()
        stat['restore']=float(abs(coords(clone,meshes,a)-base).max())
        stat['limit']=p['limit']
        if not stat['restore']<1e-5:stat.update(ok=False,reason='复位失败')
        p['tests'].append(stat)
        return stat['ok']
