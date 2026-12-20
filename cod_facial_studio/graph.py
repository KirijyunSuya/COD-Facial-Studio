# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile the adapted model to Blender simple-expression driver channels."""
import json, math, re
from pathlib import Path
from collections import defaultdict
from mathutils import Vector
import bpy
from .adapter import Adapter
wide= json.loads((Path(__file__).parent/"data/eye_wide.calibration.json").read_text("utf8"))["targets"]

def load(key):
    return json.loads((Path(__file__).parent/'data'/(key+'.calibration.json')).read_text('utf8'))

jaw, blink, brow, corners, lips, cheeks, nose = map(load,
    ('jaw_open','blink','brow','mouth_corner','lip','cheek','nose'))
channels = {**cheeks['channels'], **nose['channels']}
eyes = {'L':'j_eyeball_le','R':'j_eyeball_ri'}
names = set(jaw['targets']) | set(brow['targets']) | set(corners['targets']) | set(lips['targets']) | set(eyes.values())
for ts in blink['targets'].values(): names.update(ts)
for ch in channels.values(): names.update(ch['positive'])

def fmt(x):
    return format(x,'.10g')

def path(k): return '["'+k+'"]'

class Graph:
    def __init__(self,rig,params,adapter=None):
        self.rig = rig
        self.props = list(params)
        self.refs = {k:'v'+str(i) for i,k in enumerate(params)}
        self.jobs = []
        self.offsets = defaultdict(list)
        self.adapter=adapter or Adapter(rig,names)
        self.rot=self.adapter.local
        head=self.adapter.head
        y=self.adapter.y
        self.L=self.adapter.L
        x=y.cross(head('j_head')-head('j_neck')).normalized() if 'j_neck' in rig.data.bones else Vector((1,0,0))
        self.frame = (x,y,x.cross(y))
        self.compile(head)

    def node(self,expr):
        key='_cfs3_'+str(len(self.props))
        alias='v'+str(len(self.props))
        self.props.append(key)
        self.jobs.append((None,key,0,expr))
        return alias

    def total(self,terms):
        terms=list(terms)
        while len(terms)>6:
            terms=[self.node('+'.join(terms[:6]))]+terms[6:]
        return '+'.join(terms) or '0'

    def add(self,n,vec,gain):
        n=self.adapter.remap.get(n,n)
        if n not in self.adapter.targets:return
        v=self.rot[n] @ Vector(vec)
        for i,val in enumerate(v):
            if abs(val)>1e-10:
                self.offsets[n,i].append(fmt(val)+'*'+gain)

    def quat(self,n,axis,angle,axis2=None,angle2=None):
        # q2 @ q1, with axes in bone-local coordinates.
        if n not in self.adapter.targets:return
        v=self.rot[n] @ axis
        a=self.node('cos(0.5*('+angle+'))')
        b=self.node('sin(0.5*('+angle+'))')
        if axis2 is None:
            values=[a]+[fmt(t)+'*'+b for t in v]
        else:
            w=self.rot[n] @ axis2
            c=self.node('cos(0.5*('+angle2+'))')
            d=self.node('sin(0.5*('+angle2+'))')
            values=[f'{a}*{c}-{fmt(v.dot(w))}*{b}*{d}']
            values += [f'{fmt(i)}*{b}*{c}+{fmt(j)}*{d}*{a}+{fmt(k)}*{d}*{b}' for i,j,k in zip(v,w,w.cross(v))]
        for i,s in enumerate(values):self.jobs.append((n,'rotation_quaternion',i,s))

    def compile(self,head):
        X,Y,Z=(Vector(v) for v in ((1,0,0),(0,1,0),(0,0,1)))
        x,y,z=self.frame
        L=self.L
        r={k:self.node(f'min(1,max({-1 if k.startswith(("Gaze","Brow","MouthCorner","Nostril","Upper","Lower")) else 0},{a}))') for k,a in self.refs.items()}
        on=self.adapter.enabled
        for k in self.refs.keys()-on:r[k]='0'
        for k,limit in self.adapter.limits.items():
            if k in on:r[k]=self.node(fmt(limit)+'*'+r[k])
        pos=lambda a:f'max(0,{a})'
        neg=lambda a:f'max(0,-{a})'
        v=r['JawOpen']
        pivot=(head('j_jaw') if 'JawOpen' in on else Vector())+sum((w*t*L for w,t in zip(self.frame,jaw['pivot_offset'])),Vector())
        for n,(g,dx,dz) in jaw['targets'].items():
            if "JawOpen" not in on or n not in self.adapter.info.get("jaw_targets",self.adapter.targets):continue
            angle=fmt(math.radians(jaw['angle']*g))+'*'+v
            if g:
                p=head(n)-pivot
                self.add(n,p-y*y.dot(p),f'(cos({angle})-1)')
                self.add(n,y.cross(p),f'sin({angle})')
                self.quat(n,y,angle)
            self.add(n,(dx*x+dz*z)*L,v)
        for s,n in eyes.items():
            if "GazeX_"+s in on:self.quat(n,-Y,fmt(math.radians(16))+'*'+r['GazeY_'+s],Z,fmt(math.radians(24))+'*'+r['GazeX_'+s])
            raw=r['Blink_'+s]
            v=raw
            opening=self.node(f"{r['EyeWide_'+s]}*(1-{raw})")
            profile=self.adapter.profile
            side=0 if s=='L' else 1
            for pat,(wx,wz) in wide.items():
                bn=pat.replace('*','le' if s=='L' else 'ri')
                if "EyeWide_"+s in on:self.add(bn,(wx*X+wz*Z)*L*profile['wide'][side],opening)
                if profile['seal'][side] and 'Blink_'+s in on:
                    amount=-.81 if 'bot' not in bn else .19
                    self.add(bn,Z*profile['seal'][side]*amount*L,f'{v}*{v}*{v}')
            for bone,(dz,dx,deg,arc,roll) in blink['targets']['le' if s=='L' else 'ri'].items():
                if "Blink_"+s not in on:continue
                self.add(bone,(dz*Z+dx*X)*L,v)
                self.add(bone,X*(4*arc*L),f'{v}*(1-{v})')
                self.quat(bone,y,fmt(math.radians(deg))+'*'+v,X if roll else None,fmt(math.radians(roll))+'*'+v)
        for n,t in brow['targets'].items():
            u=self.node(self.total(f'{fmt(a)}*{pos(r[k])}-{fmt(b)}*{neg(r[k])}' for k,a,b in zip(brow['order'],t['up'],t['down']) if a or b))
            (a,b),(c,d)=t['positive'],t['negative']
            self.add(n,Z*L,u)
            self.add(n,X*L,f'({fmt(b)}*{pos(u)}-{fmt(d)}*{neg(u)})')
            if a or c:self.quat(n,Y,f'{fmt(a)}*{pos(u)}-{fmt(c)}*{neg(u)}')
        L*=self.adapter.mouth
        for n,t in corners['targets'].items():
            v=r['MouthCorner_'+t['side']]
            self.add(n,Vector(t['up'])*L,pos(v))
            self.add(n,Vector(t['down'])*L,neg(v))
        a,b,h,s,p=(r[k] for k in ('UpperLip','LowerLip','JawOpen','LipSeal','LipPucker'))
        A=self.node(f'0.045*{pos(a)}-0.037*{neg(a)}')
        B=self.node(f'0.038*{pos(b)}-0.052*{neg(b)}')
        if self.adapter.info.get('basic_lips'):
            # Keep reduced lip motions independent. Avoid inward travel at rest.
            A=self.node(f'max({A},-0.005-0.025*{h})')
            B=self.node(f'min({B},0.005+0.025*{h})')
        D=self.node(f'0.5*max(0,{B}-{A}-0.148*{h})')
        A=self.node(f'{A}+{D}')
        B=self.node(f'{B}-{D}')
        gains=[self.node(f'{part}*(1-{s})/{div}') for part,div in [(pos(A),.045),(neg(A),.037),(pos(B),.038),(neg(B),.052)]]+[s+'*'+h,s,p]
        up=pos(r['MouthCorner_R'])
        for n,rows in lips['targets'].items():
            for row,g in zip(rows,gains):self.add(n,Vector(row)*L,g)
            if n=='j_lip_top':self.add(n,Z*L*.0019,s+'*'+up)
            if n=='j_lip_bot_ri_2':self.add(n,Z*L,f'{up}*(0.006*{s}+0.007*{p})')
            if n.startswith(('j_lip_top_','j_lip_bot_')) and n.endswith('_3'):
                self.add(n,Z*L*(.0006 if 'bot' in n else -.0006),f'{s}*max(0,1-4*{h})')
            if n=='j_lip_bot_ri_3':self.add(n,Z*L*.002,f'{s}*{up}*min(1,2*{h})')
        L=self.L
        for k,t in channels.items():
            v=r[k]
            if k.startswith('CheekPuff'):v=pos(v+'-'+r[k.replace('Puff','Suck')])
            if k.startswith('CheekSuck'):v=pos(v+'-'+r[k.replace('Suck','Puff')])
            for sign,targets in t.items():
                g=(pos(v) if sign=='positive' else neg(v)) if 'negative' in t else v
                for n,vec in targets.items():self.add(n,Vector(vec)*L,g)
        for (n,i),terms in self.offsets.items():
            while sum(map(len,terms))+len(terms)>220:
                terms=[self.node('+'.join(terms[:4]))]+terms[4:]
            self.jobs.append((n,'location',i,self.total(terms)))
        if any(len(expr)>250 for *_,expr in self.jobs):raise ValueError('Driver length')

    def install(self,ctrl,created):
        for n,k,i,expr in self.jobs:
            if n:
                f=self.rig.pose.bones[n].driver_add(k,i)
                created.append((f.data_path,i))
            else:
                ctrl[k]=0.0
                f=ctrl.driver_add(path(k))
            driver=f.driver
            driver.type='SCRIPTED'
            for alias in sorted(set(re.findall(r'v[0-9]+',expr))):
                var=driver.variables.new()
                var.name=alias
                var.type='SINGLE_PROP'
                var.targets[0].id=ctrl
                var.targets[0].data_path=path(self.props[int(alias[1:])])
            driver.expression=expr
            if not driver.is_simple_expression:raise ValueError('Unsupported expression: '+expr)
