# SPDX-License-Identifier: GPL-3.0-or-later
"""IW9 semantic binding. Cache contains numeric evidence only, never Blender IDs."""
import bpy,json,hashlib,struct,math
from pathlib import Path
from mathutils import Matrix,Vector
from collections import defaultdict
DATA=Path(__file__).parent/'data'
profiles=json.loads((DATA/'profiles.json').read_text('utf8'))
regions=json.loads((DATA/'regions.json').read_text('utf-8-sig'))
VERSION='0.4.3-jaw1'
CACHE={}
def dependencies():
    from .graph import eyes,blink,wide,brow,corners,jaw,lips,channels
    deps={'JawOpen':set(jaw['targets'])}
    for s,n in eyes.items():
        side='le' if s=='L' else 'ri'
        for axis in 'XY':deps['Gaze'+axis+'_'+s]={n}
        deps['Blink_'+s]=set(blink['targets'][side])
        deps['EyeWide_'+s]={k.replace('*',side) for k in wide}
        deps['MouthCorner_'+s]={k for k,t in corners['targets'].items() if t['side']==s}
    for i,k in enumerate(brow['order']):
        deps[k]={n for n,t in brow['targets'].items() if t['up'][i] or t['down'][i]}
    for k,t in channels.items():deps[k]=set().union(*t.values())
    for k,cols in [('UpperLip',[0,1]),('LowerLip',[2,3]),('LipSeal',range(6)),('LipPucker',[6])]:
        deps[k]={n for n,rows in lips['targets'].items() if any(any(rows[i]) for i in cols)}
    return deps

def skin(rig,names,digest,stats):
    sums=defaultdict(Vector);weights=defaultdict(float)
    for obj in sorted(bpy.context.scene.objects,key=lambda o:o.name):
        if obj.type!='MESH':continue
        mods=[m for m in obj.modifiers if m.type=='ARMATURE' and m.object==rig and m.use_vertex_groups and m.show_viewport]
        if not mods:continue
        groups={g.index:g.name for g in obj.vertex_groups if g.name in names}
        if not groups:continue
        mat=rig.matrix_world.inverted()@obj.matrix_world
        digest.update(repr((obj.name,obj.data.name,len(obj.data.vertices),groups,[tuple(row) for row in mat])).encode())
        digest.update(repr((len(obj.data.edges),len(obj.data.polygons),[(m.type,m.show_viewport) for m in obj.modifiers])).encode())
        for v in obj.data.vertices:
            for g in v.groups:
                if g.group not in groups or g.weight<=0:continue
                n=groups[g.group]
                weights[n]+=g.weight
                p=mat@v.co
                sums[n]+=p*g.weight
                st=stats.setdefault(n,[0,0.,0.,0.,0.,0.])
                st[0]+=1;st[1]+=g.weight;st[2]=max(st[2],g.weight)
                for i in range(3):st[3+i]+=p[i]**2*g.weight
                digest.update(struct.pack('<II4f',v.index,g.group,g.weight,*v.co))
    return {n:p/weights[n] for n,p in sums.items()}

class Adapter:
    def __init__(self,rig,names,force=False,generic=False,omit_eye_reference=False,cached=True):
        b=rig.data.bones
        parent=b.get('j_head')
        if not parent or abs(rig.matrix_world.to_3x3().determinant())<1e-15:
            raise ValueError('缺少 j_head 或对象缩放不可逆')
        x,y,z=parent.matrix_local.to_3x3().col
        basis=Matrix((-y,-z,x)).transposed().to_quaternion().normalized()
        self.identity=abs(basis.w)>.9999999
        if self.identity:basis=Matrix.Identity(3).to_quaternion()
        h=lambda n:b[n].head_local
        self.head=lambda n:h(n).copy() if self.identity else basis.inverted()@(h(n)-parent.head_local)
        head=self.head
        def pair(n):
            a,c=n+'_le',n+'_ri'
            if a in b and c in b and b[a].parent==parent and b[c].parent==parent:
                d=head(a)-head(c)
                if d.length>1e-6 and d.normalized().y>.95:return d,(head(a)+head(c))*.5
            return None,None
        eye,origin=pair('j_eyeball')
        mouth,mid=pair('j_mouthcorner')
        self.direct=eye is not None and not omit_eye_reference
        if not self.direct:
            if mouth is None:raise ValueError('眼距及嘴角间距均不可用，无法定标')
            # Validated 0.775–0.81 mouth/IPD on the five source heads.
            eye=mouth/.8
            origin=mid+Vector((-.31,0,1.1))*eye.length
        self.L=L=eye.length
        self.y=eye.normalized()
        sig=[(h(k)-parent.head_local).length/L for k in ('j_eyeball_le','j_eyeball_ri','j_mouthcorner_le','j_chin') if k in b]
        hits=[k for k,v in profiles.items() if len(sig)==4 and max(abs(x-y) for x,y in zip(v['signature'],sig))<.003]
        known=not generic and self.direct and len(hits)==1 and names<=set(b.keys())
        self.name=hits[0] if known else 'Adaptive'
        self.profile=profiles[self.name] if known else dict(seal=[0.,0.],wide=[1.,1.])
        if not known:
            for i,s in enumerate(('le','ri')):
                top,bot='j_eye_lid_top_'+s+'_1','j_eye_lid_bot_'+s
                if top in b and bot in b:self.profile['seal'][i]=min(.085,max(0.,.85*((head(top)-head(bot)).z/L-.21)))
        digest=hashlib.sha256(repr((VERSION,self.direct,self.profile,self.name,rig.data.name,tuple(rig.matrix_world.to_scale()),regions)).encode())
        pool={t.name for t in parent.children_recursive if t.use_deform}
        self.basis=basis
        self.origin=h('j_head')+basis@(origin-head('j_head'))
        for n in sorted(pool|names|{'j_head','j_jaw','j_neck'}):
            if n in b:
                t=b[n]
                digest.update(repr((n,t.parent.name if t.parent else '',t.use_deform,t.use_local_location,t.use_connect,[tuple(row) for row in t.matrix_local])).encode())
        stats={}
        centers=skin(rig,pool,digest,stats)
        self.evidence={}
        for n,c in centers.items():
            st=stats[n]
            spread=sum(max(0,st[3+i]/st[1]-c[i]**2) for i in range(3))**.5/L
            self.evidence[n]=dict(count=st[0],mass=st[1],max=st[2],spread=spread,
                center=list(basis.inverted()@(c-self.origin)/L),pos=list(basis.inverted()@(h(n)-self.origin)/L),
                direct=b[n].parent==parent and not b[n].use_connect and b[n].use_local_location)
        self.remap={};self.limits={}
        if not known:
            for i,s in enumerate(('le','ri')):
                top,bot='j_eye_lid_top_'+s+'_1','j_eye_lid_bot_'+s
                if top in centers and bot in centers:
                    gap=(basis.inverted()@(centers[top]-centers[bot])).z/L
                    self.profile['seal'][i]=min(.135,self.profile['seal'][i]+max(0.,gap-.33)*1.7)
        self.id=digest.hexdigest()
        self.local={n:(b[n].matrix_local.to_quaternion().inverted()@basis).normalized() for n in pool|names if n in b}
        if not force and self.id in CACHE:
            self.info=CACHE[self.id]
        else:
            errors={}
            for n in names:
                if n not in b:errors[n]='缺骨'
                elif b[n].parent!=parent or b[n].use_connect or not b[n].use_local_location:errors[n]='父级或平移空间异常'
                elif not b[n].use_deform or n not in centers:errors[n]='无有效权重'
                else:
                    pos=(head(n)-origin)/L
                    cen=(basis.inverted()@(centers[n]-h('j_head'))+head('j_head')-origin)/L
                    values=tuple(pos)+tuple(cen)
                    if not all(math.isfinite(v) for v in values) or min(max(abs(x-y) for x,y in zip(values,row)) for row in regions[n])>.26:
                        errors[n]='位置或蒙皮区域异常'
            width=mouth.length if mouth is not None else None
            cheek=('j_cheek_le_3','j_cheek_ri_3')
            span=(head(cheek[0])-head(cheek[1])).length if all(n in b for n in cheek) else None
            height=(head('j_chin')-origin).length if 'j_chin' in b else None
            distances={}
            for side in ('le','ri'):
                a,c='j_eye_lid_top_'+side+'_1','j_eye_lid_bot_'+side
                if a in b and c in b:distances[side]=(head(a)-head(c)).z
            states={};targets=set()
            # Signed coordinates are checked against the corresponding side.
            # Do not infer brow numbering by mirroring the opposite side.
            for n in names-errors.keys():
                if n.startswith(('j_eye','j_mouthcorner','j_cheek','j_lip_')):
                    tokens=n.split('_')
                    sign=1 if 'le' in tokens else -1 if 'ri' in tokens else 0
                    if sign and ((head(n)-origin).y*sign < -.04*L or (basis.inverted()@(centers[n]-h('j_head'))+head('j_head')-origin).y*sign < -.05*L):
                        errors[n]='左右区域冲突'
            for k,required in dependencies().items():
                bad=sorted(required & errors.keys())
                reason=', '.join(errors[n]+' '+n for n in bad[:2])
                side='le' if k.endswith('_L') else 'ri'
                reduced=False
                if k.startswith(('Blink','EyeWide')):
                    reduced=bad==['j_eyelidbulge_'+side]
                if k.startswith('Brow'):
                    primary='j_brow_'+side+'_'+str(1+['Inner','Mid','Outer'].index(k[4:-2]))
                    reduced=primary not in errors and 'j_brow_'+side+'_3' not in b and all(n.startswith(('j_forehead','j_furrow','j_brow_'+side+'_3')) for n in bad)
                if k.startswith('MouthCorner'):
                    reduced=set(bad)=={t.replace('*',side) for t in ['j_lip_top_*_3','j_lip_top_*_4','j_lip_bot_*_3','j_nasolabial_*_2','j_nasolabial_*_4']}
                reduced=reduced and all(n not in b or (n.startswith('j_furrow_') and errors[n]=='位置或蒙皮区域异常') for n in bad)
                status='Full' if known else 'Adapted'
                if bad and not reduced:
                    status='Experimental' if required-errors.keys() else 'Unavailable'
                elif bad:reason='精简 · '+reason
                elif not known:reason='通用空间转换'
                if k.startswith(('Blink','EyeWide','Gaze')) and (not self.direct or 'j_eyeball_'+side in errors):
                    status,reason='Unavailable','缺可靠眼球参考'
                if k.startswith(('Blink','EyeWide')) and not .07<distances.get(side,0)/L<.38:
                    status,reason='Unavailable','眼睑参考异常'
                if k=='JawOpen' and ('j_jaw' not in b or 'j_neck' not in b or self.y.cross(head('j_head')-head('j_neck')).length<L*.01):
                    status,reason='Unavailable','下颌枢轴或颈部参考异常'
                if k.startswith('Brow') and primary in errors:status='Unavailable'
                if k.startswith('CheekRaise') and 'j_cheek_'+side+'_1' in errors:status='Unavailable'
                if k.startswith('MouthCorner') and 'j_mouthcorner_'+side in errors:status='Unavailable'
                if k=='JawOpen' and (any(n in errors for n in ('j_lowergum','j_chin','j_jaw_le_2','j_jaw_ri_2')) or ('j_jaw' in b and (b['j_jaw'].parent!=parent or (head('j_jaw')-origin).length>3*L))):
                    status,reason='Unavailable','下颌参考或主骨异常'
                if status in ('Full','Adapted'):targets.update(required-errors.keys())
                states[k]=[status,reason]
            self.info=dict(version=VERSION,id=self.id,profile=self.name,seal=self.profile['seal'],states=states,targets=sorted(targets),issues=errors,scale=L,source='eyes' if self.direct else 'mouth',mouth=width,face_width=span,eye_to_chin=height,lids=distances,object_scale=list(rig.matrix_world.to_scale()))
            if len(CACHE)>=24:CACHE.clear()
            CACHE[self.id]=self.info
        from copy import deepcopy
        self.info=deepcopy(self.info)
        self.enabled={k for k,v in self.info['states'].items() if v[0] in ('Full','Adapted')}
        self.targets=set(self.info['targets'])
        self.mouth=1 if known or not self.info['mouth'] else max(.85,min(1.15,self.info['mouth']/L/.803))
        self.info['weighted_candidates']=len(self.evidence)
        if cached:
            from .reconstruct import restore
            restore(self,rig)
