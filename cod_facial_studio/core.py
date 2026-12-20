# SPDX-License-Identifier: GPL-3.0-or-later
import bpy,json
from .graph import Graph,names,eyes,path

GROUPS={
 '视线': [('GazeX','水平'),('GazeY','垂直')],
 '眼睑': [('Blink','闭眼'),('EyeWide','睁大')],
 '眉毛': [('BrowInner','内眉'),('BrowMid','中眉'),('BrowOuter','外眉')],
 '脸颊': [('CheekRaise','抬颊'),('CheekPuff','鼓腮'),('CheekSuck','缩腮')],
 '鼻部': [('NoseSneer','提鼻'),('NostrilFlare','鼻翼')],
 '嘴角': [('MouthCorner','嘴角')],
 '下颌': [('JawOpen','张嘴')],
 '唇部': [('UpperLip','上唇'),('LowerLip','下唇'),('LipSeal','闭唇'),('LipPucker','噘嘴')]}
SINGLE={'JawOpen','UpperLip','LowerLip','LipSeal','LipPucker'}
def pair(k):return [k] if k in SINGLE else [k+'_R',k+'_L']
def group(g):return [a for k,_ in GROUPS[g] for a in pair(k)]
def minimum(k):return -1. if k.startswith(('Gaze','Brow','MouthCorner','Nostril','Upper','Lower')) else 0.
PARAMS=[k for g in GROUPS for k in group(g)]
CONTROLLER_VERSION='0.4.3'
TAG='CFS_020'
def controller(rig):
    return rig.get(TAG) if rig and rig.type=='ARMATURE' else None
def active(ctx):
    o=ctx.active_object
    if o and o.type=='ARMATURE':return o
    if o and o.get('_version') in ('0.2.0','0.3.0','0.4.0','0.4.2',CONTROLLER_VERSION):
        return next((r for r in ctx.scene.objects if controller(r)==o),None)
    if o and o.parent and o.parent.type=='ARMATURE':return o.parent
    if o and o.type=='MESH' and o.find_armature():return o.find_armature()
    rigs=[r for r in ctx.scene.objects if r.type=='ARMATURE' and controller(r)]
    return rigs[0] if len(rigs)==1 else None

def create(rig,scene,adapter=None):
    if not rig or rig.type!='ARMATURE' or rig.library or rig.mode=='EDIT':raise ValueError('请选择本地 IW9 骨架或蒙皮网格，退出编辑模式')
    if TAG in rig:raise ValueError('已有控制器或同名属性')
    bones=rig.pose.bones
    from .adapter import Adapter
    adapter=adapter or Adapter(rig,names)
    if not adapter.enabled:raise ValueError('没有安全通道，请查看兼容性诊断')
    targets=adapter.targets
    for n in targets:
        b=bones[n]
        if b.rotation_mode!='QUATERNION' or len(b.constraints) or max(abs(x) for x in b.location)>1e-6 or max(abs(x-y) for x,y in zip(b.rotation_quaternion,(1,0,0,0)))>1e-6 or max(abs(x-1) for x in b.scale)>1e-6:
            raise ValueError('请先恢复中性四元数姿态并检查约束 '+n)
    ad=rig.animation_data
    paths={bones[n].path_from_id() for n in targets}
    if ad:
        if any(f.data_path.split('].')[0]+']' in paths for f in ad.drivers):raise ValueError('面部已有驱动')
        acts=[ad.action]+[s.action for t in ad.nla_tracks for s in t.strips if hasattr(s,'action')]
        for action in filter(None,acts):
            for layer in action.layers:
                for strip in layer.strips:
                    if any(f.data_path.split('].')[0]+']' in paths for bag in strip.channelbags for f in bag.fcurves):
                        raise ValueError('面部已有动画，请使用中性副本')
    graph=Graph(rig,PARAMS,adapter)
    ctrl=bpy.data.objects.new('CFS • '+graph.adapter.name,None)
    created=[]
    try:
        scene.collection.objects.link(ctrl)
        ctrl.empty_display_size=.001
        ctrl.hide_select=False
        ctrl.hide_render=True
        ctrl['_version']=CONTROLLER_VERSION
        record(ctrl,adapter)
        ctrl['_character']=graph.adapter.name
        ctrl['_had_animation']=bool(ad)
        for k in PARAMS:
            ctrl[k]=0.
            ctrl.id_properties_ui(k).update(min=minimum(k),max=1.,default=0.,precision=3,description=k)
        ctrl['_rest_values']=json.dumps({n:[list(rig.pose.bones[n].location),list(rig.pose.bones[n].rotation_quaternion)] for n in targets})
        graph.install(ctrl,created)
        ctrl['_owned']=json.dumps(created)
        rig[TAG]=ctrl
        ctrl.update_tag()
        rig.update_tag()
        return ctrl
    except Exception:
        for p,i in created:rig.driver_remove(p,i)
        if TAG in rig:del rig[TAG]
        bpy.data.objects.remove(ctrl,do_unlink=True)
        raise

def remove(rig):
    ctrl=controller(rig)
    if not ctrl or ctrl.get('_version')!=CONTROLLER_VERSION:raise ValueError('未找到本版控制器')
    if ctrl.children:raise ValueError('控制对象下有额外子对象，请先检查')
    if any(r!=rig and controller(r)==ctrl for r in bpy.data.objects if r.type=='ARMATURE'):raise ValueError('多个骨架引用同一控制器，请先检查副本')
    owned={tuple(x) for x in json.loads(ctrl['_owned'])}
    ad=rig.animation_data
    found={(f.data_path,f.array_index):f for f in ad.drivers} if ad else {}
    for k in owned:
        f=found.get(k)
        if not f or not len(f.driver.variables) or any(v.targets[0].id!=ctrl for v in f.driver.variables):
            raise ValueError('驱动已在外部改动，停止移除')
    saved=json.loads(ctrl['_rest_values'])
    originals={rig.pose.bones[n].path_from_id(k):v for n,pair_values in saved.items() for k,v in zip(('location','rotation_quaternion'),pair_values)}
    if any(p not in originals for p,i in owned):raise ValueError('骨骼名称不匹配')
    for p,i in owned:
        rig.driver_remove(p,i)
        rig.path_resolve(p)[i]=originals[p][i]
    if ctrl.animation_data and ctrl.animation_data.action:
        ctrl.animation_data.action.use_fake_user=True
    if not ctrl['_had_animation'] and ad and not ad.action and not ad.drivers and not ad.nla_tracks:rig.animation_data_clear()
    del rig[TAG]
    bpy.data.objects.remove(ctrl,do_unlink=True)
    rig.update_tag()

def record(ctrl,adapter):
    ctrl['_config']=json.dumps(adapter.info,ensure_ascii=False)
    ctrl['_enabled']=' '+ ' '.join(sorted(adapter.enabled))+' '

def available(ctrl,k):return ' '+k+' ' in ctrl.get('_enabled','')

def migrate(rig):
    """Keep the same control ID, action slot, NLA and keyed property paths."""
    import re
    c=controller(rig)
    if not c or c.get('_version') not in ('0.2.0','0.3.0','0.4.0','0.4.2') or rig.library or c.library:
        raise ValueError('请选择本地旧版 控制器')
    if sum(controller(o)==c for o in bpy.data.objects if o.type=='ARMATURE')!=1:
        raise ValueError('存在共享控制对象，已停止迁移')
    if c.get('_version') in ('0.4.0','0.4.2'):
        # Preserve the old graph in place, including disabled/keyed channels.
        owned={tuple(x) for x in json.loads(c['_owned'])}
        if not rig.animation_data or not owned<={(f.data_path,f.array_index) for f in rig.animation_data.drivers} or any(k not in c for k in PARAMS):
            raise ValueError('旧驱动不完整，停止升级')
        c['_version']=CONTROLLER_VERSION
        return
    graph=Graph(rig,PARAMS)
    if graph.adapter.enabled!=set(PARAMS) or graph.adapter.name=='Adaptive':raise ValueError('旧版目标发生变化，保留原动画，停止升级')
    if c.get('_version')=='0.3.0':
        # Graph and ID paths on the three legacy rigs are unchanged.
        if not rig.animation_data or any(k not in c for k in PARAMS):raise ValueError('旧控制器不完整')
        owned={tuple(a) for a in json.loads(c['_owned'])}
        expected={(rig.pose.bones[n].path_from_id(k),i) for n,k,i,_ in graph.jobs if n}
        if expected!=owned or not owned<={(f.data_path,f.array_index) for f in rig.animation_data.drivers}:raise ValueError('旧驱动通道不一致，保留原状')
        record(c,graph.adapter)
        c['_version']=CONTROLLER_VERSION
        return
    if not c.animation_data or not rig.animation_data or any(k not in c for k in PARAMS if not k.startswith('EyeWide')):
        raise ValueError('旧控制器不完整')
    if any(k.startswith(('_cfs3_','EyeWide')) for k in c.keys()):
        raise ValueError('新通道同名冲突')
    old={tuple(a) for a in json.loads(c['_owned'])}
    found={(f.data_path,f.array_index):f for f in rig.animation_data.drivers}
    needed={(rig.pose.bones[n].path_from_id(k),i) for n,k,i,_ in graph.jobs if n}
    if not old<=found.keys() or (needed-old)&found.keys():
        raise ValueError('外部驱动冲突，已停止迁移')
    if any(rig.pose.bones[n].rotation_mode!='QUATERNION' or rig.pose.bones[n].constraints for n in names):
        raise ValueError('目标姿态通道存在冲突')
    # Do not claim any additional transform channel edited by the user.
    if not needed<=old:
        ad=rig.animation_data
        acts=[ad.action]+[s.action for t in ad.nla_tracks for s in t.strips if hasattr(s,'action')]
        for act in filter(None,acts):
            for layer in act.layers:
                for strip in layer.strips:
                    if any((f.data_path,f.array_index) in needed-old for b in strip.channelbags for f in b.fcurves):
                        raise ValueError('新增通道已有动画')
    saved=json.loads(c['_rest_values'])
    neutral={rig.pose.bones[n].path_from_id(k):v for n,pair_values in saved.items() for k,v in zip(('location','rotation_quaternion'),pair_values)}
    if any(p not in neutral for p,i in old|needed) or any(abs(rig.path_resolve(p)[i]-neutral[p][i])>1e-6 for p,i in needed-old):
        raise ValueError('通道已修改，已停止迁移')
    backup={}
    for k in old:
        f=found[k]
        if f.mute or not f.driver.is_simple_expression or not f.driver.variables or any(v.type!='SINGLE_PROP' or v.targets[0].id!=c for v in f.driver.variables):
            raise ValueError('旧驱动已修改，已停止迁移')
        backup[k]=(f.driver.expression,[(v.name,v.targets[0].data_path) for v in f.driver.variables])
    helpers=[k for k in c.keys() if re.fullmatch('_cfs[0-9]+',k)]
    created=[]
    try:
        for k in ('EyeWide_L','EyeWide_R'):
            c[k]=0.
            c.id_properties_ui(k).update(min=0.,max=1.,default=0.,precision=3)
        for p,i in old:
            rig.driver_remove(p,i)
            rig.path_resolve(p)[i]=neutral[p][i]
        graph.install(c,created)
    except Exception:
        for p,i in created:rig.driver_remove(p,i)
        for k in list(c.keys()):
            if k.startswith('_cfs3_'):c.driver_remove(path(k));del c[k]
            elif k in ('EyeWide_L','EyeWide_R'):del c[k]
        for (p,i),(expr,items) in backup.items():
            if rig.animation_data.drivers.find(p,index=i):continue
            d=rig.driver_add(p,i).driver
            d.type='SCRIPTED'
            for name,target in items:
                v=d.variables.new();v.name=name;v.type='SINGLE_PROP'
                v.targets[0].id=c;v.targets[0].data_path=target
            d.expression=expr
        raise
    c['_owned']=json.dumps(created)
    c['_character']=graph.adapter.name
    c['_version']=CONTROLLER_VERSION
    record(c,graph.adapter)
    for k in helpers:
        c.driver_remove(path(k))
        del c[k]
    c.update_tag();rig.update_tag()
