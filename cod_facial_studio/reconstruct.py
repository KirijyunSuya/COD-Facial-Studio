# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded reconstruction on temporary Blender objects. No external services."""
import bpy,json,math
import numpy as np
from contextlib import contextmanager
from copy import copy,deepcopy
from mathutils import Vector
from .adapter import Adapter,dependencies,regions,VERSION
from .graph import names
from .core import create,controller,active
KEY='_cfs_reconstruction_042'
ORDER=['CheekPuff_L','CheekPuff_R','CheekSuck_L','CheekSuck_R','UpperLip','LowerLip','JawOpen','LipPucker']
LIPS=('UpperLip','LowerLip')

def roles(k,required):
    out={}
    for n in required:
        role='cooperative'
        if k.startswith(('CheekPuff','CheekSuck')):
            role=('primary' if n.endswith(('_le','_ri')) else 'cooperative') if '_puff_' in n else 'contour'
        elif k in LIPS:
            prefix='j_lip_top' if k=='UpperLip' else 'j_lip_bot'
            if n==prefix:role='primary'
            elif n.startswith(prefix):role='cooperative'
            elif 'mouthcorner' in n or 'nasolabial' in n:role='contour'
            elif n in ('j_upperlip','j_underlip'):role='optional'
            else:role='contact'
        elif k=='JawOpen':
            if n in ('j_lowergum','j_chin','j_jaw_le_2','j_jaw_ri_2'):role='primary'
            elif 'inside' in n or 'lip_top' in n:role='contact'
            elif 'nasolabial' in n or 'mouthcorner' in n:role='contour'
            elif n.startswith('bone_'):role='optional'
        elif k=='LipPucker':
            if n in ('j_lip_top','j_lip_bot'):role='primary'
            elif 'inside' in n:role='contact'
            elif 'nasolabial' in n:role='contour'
        elif k.startswith('Brow'):
            role='primary' if n.startswith('j_brow') and n.endswith('_3') else 'contour'
        elif k.startswith(('Blink','EyeWide')):
            role='optional' if 'bulge' in n else 'primary' if 'lid_' in n else 'cooperative'
        elif k.startswith('MouthCorner'):
            role='primary' if 'mouthcorner' in n else 'contour'
        elif k.startswith(('CheekRaise','Nose','Nostril')):
            role='primary' if n.endswith('_1') and 'nasolabial' not in n else 'cooperative'
        else:role='primary'
        out[n]=role
    return out

def alternatives(a,n):
    # A candidate must have measurable skin extent and matching handedness.
    candidates=[]
    for t,e in a.evidence.items():
        if t in names or not e['direct'] or e['count']<8 or e['max']<.05 or not .008<e['spread']<.8:continue
        if ('_le' in n and e['center'][1]<.05) or ('_ri' in n and e['center'][1]>-.05):continue
        if n in ('j_lip_top','j_lip_bot') and abs(e['center'][1])>.15:continue
        score=min((Vector(e['center'])-Vector(row[3:])).length+.6*(Vector(e['pos'])-Vector(row[:3])).length for row in regions[n])
        if score<.29:candidates.append((score,t))
    candidates.sort()
    return candidates[:2]

def propose(a,k):
    required=dependencies()[k]
    parts=roles(k,required)
    issues=a.info['issues']
    bad=required & issues.keys()
    good=required-bad
    plan=dict(roles=parts,missing=sorted(bad),alias={},risk=[],limit=.55,tests=[])
    for n in sorted(bad):
        if issues[n]=='位置或蒙皮区域异常' and n in a.evidence:
            e=a.evidence[n]
            if e['count']>=8 and e['max']>.05 and .008<e['spread']<.8 and e['direct'] and min((Vector(e['center'])-Vector(row[3:])).length for row in regions[n])<.42:
                plan['risk'].append(n);good.add(n)
        if parts[n]!='primary' or n in good or issues[n]!='缺骨':continue
        matches=alternatives(a,n)
        if matches and (len(matches)==1 or matches[1][0]-matches[0][0]>.07):
            t=matches[0][1]
            if t not in plan['alias'].values():plan['alias'][n]=t;good.add(n)
    if k=='JawOpen':
        from .jaw_probe import select
        good=select(a)
        if not good:return None
        plan.update(alias={},limit=.65,risk=sorted(good & issues.keys()),omitted=sorted(required-good))
    elif any(role=='primary' and n not in good for n,role in parts.items()):return None
    if k.startswith('Cheek') and sum('puff' in n for n in good)<2:return None
    if k in LIPS:
        prefix='j_lip_top_' if k=='UpperLip' else 'j_lip_bot_'
        if not all(any(n.startswith(prefix+s) for n in good) for s in ('le','ri')):return None
        plan['limit']=.42
    if k=='LipPucker':plan['limit']=.32
    if not good:return None
    plan['bones']=sorted(plan['alias'].get(n,n) for n in good)
    plan['coverage']={n:a.evidence[n] for n in plan['bones']}
    return plan

def apply_plan(a,k,p):
    if k=='JawOpen':a.info['jaw_targets']=p['bones']
    a.remap.update(p['alias'])
    a.limits[k]=p['limit']
    a.targets.update(p['bones'])
    a.enabled.add(k)
    a.info['targets']=sorted(a.targets)
    if k in LIPS:a.info['basic_lips']=True
    a.info['states'][k]=['Adapted','重建 · '+format(p['limit'],'.0%')+(' · 接触补偿受限' if k in LIPS else '')]

def restore(a,rig):
    data=json.loads(rig.get(KEY,'{}'))
    if data.get('id')!=a.id or data.get('version')!=VERSION:return
    for k,p in data['plans'].items():
        if k not in ORDER or k in a.enabled:continue
        if p.get('passed'):
            q=propose(a,k)
            if q and p['bones']==q['bones'] and p['alias']==q['alias'] and 0<p['limit']<=q['limit']:
                apply_plan(a,k,p)
        elif p.get('preview'):
            a.info['states'][k]=['Experimental',p['reason']]
        elif p.get('tests'):
            a.info['states'][k][1]+=' · '+p['reason']
    a.info['limits']=a.limits

def isolated(a):
    b=copy(a)
    for key in ('info','remap','enabled','limits','targets'):setattr(b,key,deepcopy(getattr(a,key)))
    return b

@contextmanager
def sandbox(r,a,visual=False):
    scene=bpy.context.scene
    objects=[]
    try:
        clone=r.copy();objects.append(clone)
        clone.animation_data_clear()
        scene.collection.objects.link(clone)
        meshes=[]
        for obj in list(scene.objects):
            if obj.type!='MESH' or not any(g.name in a.evidence for g in obj.vertex_groups):continue
            mods=[m for m in obj.modifiers if m.type=='ARMATURE' and m.object==r and m.show_viewport]
            if not mods:continue
            if sum(len(t.data.vertices) for t in meshes)+len(obj.data.vertices)>400000:raise ValueError('验证网格预算超限')
            o=obj.copy();objects.append(o);o.animation_data_clear()
            world=obj.matrix_world.copy()
            scene.collection.objects.link(o)
            if o.parent==r:o.parent=clone
            o.matrix_world=world
            for m in mods:o.modifiers[m.name].object=clone
            o.hide_viewport=False;o.hide_render=True;o.hide_set(False)
            meshes.append(o)
        if not meshes:raise ValueError('未找到可验证的蒙皮')
        if visual:
            shift=r.matrix_world.to_3x3()@(a.basis@Vector((0,3.2*a.L,0)))
            clone.matrix_world.translation+=shift
            for o in meshes:
                if o.parent!=clone:o.matrix_world.translation+=shift
        ctrl=create(clone,scene,a);objects.append(ctrl)
        bpy.context.view_layer.update()
        yield clone,meshes,ctrl
    finally:
        for o in reversed(objects):
            if o.name in bpy.data.objects:bpy.data.objects.remove(o,do_unlink=True)
        bpy.context.view_layer.update()

def coords(r,meshes,a):
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    points=[]
    for obj in meshes:
        e=obj.evaluated_get(dg);verts=e.data.vertices
        if len(verts)!=len(obj.data.vertices):raise ValueError('存在拓扑变化修改器，停止探测')
        xyz=np.empty(len(verts)*3,dtype='f');verts.foreach_get('co',xyz)
        mat=np.array(r.matrix_world.inverted()@e.matrix_world)
        points.append((xyz.reshape(-1,3)@mat[:3,:3].T+mat[:3,3]-np.array(a.origin))@np.array(a.basis.to_matrix())/a.L)
    return np.vstack(points)

def measure(k,sign,base,v,edges,mask):
    delta=v-base
    size=np.linalg.norm(delta,axis=1)
    x,y,z=base.T
    if k.startswith('Cheek'):
        side=1 if k.endswith('_L') else -1
        roi=(y*side>.42)&(z<-.18)&(z>-1.95)&(x>-.8)
        component=delta[:,1]*side*(-1 if 'Suck' in k else 1)
        outside=(y*side<-.08)|(z>.05)|(z<-2.5)
    else:
        roi=(abs(y)<.72)&(x>.06)&(z<-.58)&(z>-2.25)
        component=delta[:,0] if k=='LipPucker' else delta[:,2]*sign
        outside=(abs(y)>1.12)|(z>-.25)|(z<-2.65)
    target=roi&mask
    strength=float(np.percentile(component[target],85)) if target.any() else 0.
    spill=float(size[outside].max(initial=0))
    i,j=edges.T
    length=np.linalg.norm(base[i]-base[j],axis=1)
    changed=(length>.001)&((size[i]+size[j])>.0001)
    scale=np.linalg.norm(v[i[changed]]-v[j[changed]],axis=1)/length[changed]
    stretch=float(scale.max(initial=1))
    collapse=float(scale.min(initial=1))
    valid=bool(np.isfinite(size).all() and changed.any() and target.sum()>=8 and strength>.0004 and (component[target]>.00015).mean()>.35 and spill<max(.001,strength*.20) and stretch<2 and collapse>.25 and size.max()<.22)
    return dict(ok=valid,direction=strength,count=int(target.sum()),spill=spill,stretch=stretch,min_edge=collapse,peak=float(size.max()))

def probe(r,a,k,p):
    trial=isolated(a);apply_plan(trial,k,p)
    with sandbox(r,trial) as (clone,meshes,c):
        base=coords(clone,meshes,a)
        selected={p['alias'].get(n,n) for n,v in p['roles'].items() if v=='primary'}

        mask=[];edges=[]
        for obj in meshes:
            data=obj.data;idx={g.index for g in obj.vertex_groups if g.name in selected}
            array=np.empty(len(data.edges)*2,dtype='i');data.edges.foreach_get('vertices',array)
            edges.append(array.reshape(-1,2)+len(mask))
            mask.extend(any(g.group in idx and g.weight>.08 for g in v.groups) for v in data.vertices)
        for sign in ([1,-1] if k in LIPS else [1]):
            c[k]=float(sign);c.update_tag()
            stat=measure(k,sign,base,coords(clone,meshes,a),np.vstack(edges),np.asarray(mask))
            c[k]=0.;c.update_tag()
            stat['restore']=float(abs(coords(clone,meshes,a)-base).max())
            stat['ok']=stat['ok'] and stat['restore']<1e-5
            p['tests'].append(stat)
        return all(t['ok'] for t in p['tests'][-(2 if k in LIPS else 1):])

def rebuild(r):
    if not r or r.type!='ARMATURE' or r.library or r.mode!='OBJECT' or controller(r):raise ValueError('请在未生成控制器的中性本地骨架对象上运行')
    a=Adapter(r,names,force=True,cached=False)
    plans={}
    if set(ORDER)<=a.enabled:
        r[KEY]=json.dumps(dict(version=VERSION,id=a.id,plans=plans))
        return
    for k in ORDER:
        if k in a.enabled:continue
        p=propose(a,k)
        if not p:continue
        if k=='JawOpen':
            b=r.data.bones
            if 'j_jaw' not in b or 'j_neck' not in b or b['j_jaw'].parent!=b['j_head'] or (b['j_jaw'].head_local-a.origin).length>3*a.L or a.y.cross(a.head('j_head')-a.head('j_neck')).length<a.L*.01:continue
        yield k
        plans[k]=p
        if k=='JawOpen':
            from .jaw_probe import probe as check_open
            ok=check_open(r,a,p)
            if not ok and '拉伸' in p['tests'][-1]['reason']:
                yield k
                p['limit']=.48
                ok=check_open(r,a,p)
            p.update(passed=ok,preview=False,reason='牙列、唇缘、轮廓通过' if ok else p['tests'][-1]['reason'])
            if ok:apply_plan(a,k,p)
            continue
        ok=probe(r,a,k,p)
        if not ok and any(t['stretch']>=2 or t['min_edge']<=.25 for t in p['tests']):
            p['limit']*=.5
            yield k
            ok=probe(r,a,k,p)
        # Never infer oral contacts or aesthetic quality from displacement alone.
        review=k=='LipPucker' or p['alias'] or p['risk']
        if k.startswith('Cheek') and any(p['roles'][n]=='cooperative' for n in p['missing']):review=True
        p['passed']=bool(ok and not review)
        p['preview']=bool(ok and review)
        p['reason']='局部响应通过，接触或替代关系待目检' if p['preview'] else '通过' if p['passed'] else '数值保护未通过'
        if not ok and any(t['spill']>=max(.001,t['direction']*.2) for t in p['tests']):
            p['reason']='非目标区域位移超限'
        if p['passed']:apply_plan(a,k,p)
    if controller(r) or Adapter(r,names,cached=False).id!=a.id:raise ValueError('骨架或蒙皮已变化，请重新分析')
    r[KEY]=json.dumps(dict(version=VERSION,id=a.id,plans=plans),ensure_ascii=False,allow_nan=False)

class CFS_OT_adapt(bpy.types.Operator):
    bl_idname='cfs.adapt'
    bl_label='自动适配 · 重建驱动'
    bl_options={'UNDO','BLOCKING'}
    clear:bpy.props.BoolProperty(default=False)
    preview:bpy.props.StringProperty(default='')
    timer=None
    handle=None
    iterator=None

    def execute(self,ctx):
        r=active(ctx)
        try:
            if not r or controller(r) or r.library or r.mode!='OBJECT':raise ValueError('请选择未生成控制器的本地骨架，使用物体模式')
            if self.clear:
                from .adapter import CACHE
                CACHE.clear()
                if KEY in r:del r[KEY]
            elif self.preview:return {'CANCELLED'}
            else:
                for k in rebuild(r):pass
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'},str(e));return {'CANCELLED'}

    def invoke(self,ctx,event):
        if self.clear:return self.execute(ctx)
        try:
            r=active(ctx)
            if not r or controller(r) or r.mode!='OBJECT' or r.library:raise ValueError('请先选择中性本地骨架')
            if self.preview:
                a=Adapter(r,names)
                d=json.loads(r.get(KEY,'{}'))
                if d.get('id')!=a.id:raise ValueError('请重新适配')
                p=d['plans'][self.preview]
                if not p.get('preview'):return {'CANCELLED'}
                apply_plan(a,self.preview,p)
                h=sandbox(r,a,True)
                clone,meshes,ctrl=h.__enter__()
                self.handle=h
                ctrl[self.preview]=1.;ctrl.update_tag()
                ctx.area.header_text_set('旁侧副本 · '+self.preview+'  |  Esc / 回车结束预览')
            else:
                self.iterator=rebuild(r)
                self.timer=ctx.window_manager.event_timer_add(.12,window=ctx.window)
                ctx.area.header_text_set('准备自动适配 · Esc 取消')
            ctx.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except Exception as e:
            self.cancel(ctx);self.report({'ERROR'},str(e));return {'CANCELLED'}

    def cancel(self,ctx):
        if self.timer:ctx.window_manager.event_timer_remove(self.timer);self.timer=None
        if self.iterator:self.iterator.close();self.iterator=None
        if self.handle:self.handle.__exit__(None,None,None);self.handle=None
        if ctx.area:ctx.area.header_text_set(None);ctx.area.tag_redraw()

    def modal(self,ctx,event):
        if event.type in {'ESC','RIGHTMOUSE'} or (self.handle and event.type in {'RET','NUMPAD_ENTER'}):
            self.cancel(ctx);return {'CANCELLED'}
        if self.handle and event.type in {'MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE','MOUSEMOVE'}:return {'PASS_THROUGH'}
        if self.iterator and event.type=='TIMER':
            try:
                label=next(self.iterator)
                ctx.area.header_text_set('自动适配 · '+label+'  |  Esc 取消')
            except StopIteration:
                self.cancel(ctx);self.report({'INFO'},'已完成，查看诊断后生成控制器');return {'FINISHED'}
            except Exception as e:
                self.cancel(ctx);self.report({'ERROR'},str(e));return {'CANCELLED'}
        return {'RUNNING_MODAL'}
