# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from bpy.props import StringProperty, BoolProperty, FloatProperty
from .core import *

def settings(ctx):return ctx.window_manager.cfs_ui
def current(ctx):return controller(active(ctx))
def key(ctrl,keys,scene):
    for k in keys:
        if not available(ctrl,k):continue
        ctrl.keyframe_insert(data_path=path(k),frame=scene.frame_current+scene.frame_subframe,group='COD Facial Studio')

def linked(ctx,k):
    st=settings(ctx)
    if k.endswith(('_L','_R')) and (st.gaze if k.startswith('Gaze') else st.symmetry):
        return [k,k[:-1]+('L' if k.endswith('R') else 'R')]
    return [k]

def write(ctx,ctrl,changes,auto=True):
    changes={k:v for k,v in changes.items() if available(ctrl,k)}
    for k,x in changes.items():ctrl[k]=float(max(minimum(k),min(1,x)))
    ctrl.update_tag()
    if auto and ctx.scene.tool_settings.use_keyframe_insert_auto:key(ctrl,changes,ctx.scene)
    for a in ctx.screen.areas if ctx.screen else []:
        if a.type in {'VIEW_3D','DOPESHEET_EDITOR','GRAPH_EDITOR'}:a.tag_redraw()

def edit(ctx,ctrl,changes,auto=True):
    write(ctx,ctrl,{n:v for k,v in changes.items() for n in linked(ctx,k)},auto)

def number(k):
    def get(self):
        c=current(bpy.context)
        return c.get(k,0.) if c else 0.
    def set_value(self,v):
        c=current(bpy.context)
        if c:edit(bpy.context,c,{k:v})
    return FloatProperty(name=k,description=k,min=minimum(k),max=1.,precision=3,step=1,get=get,set=set_value,options={'SKIP_SAVE'})

class CFS_Settings(bpy.types.PropertyGroup):
    symmetry:BoolProperty(name='左右对称',description='编辑同名通道时同时设置左右两侧',default=False)
    gaze:BoolProperty(name='双眼联动',description='双眼使用相同视线方向',default=True)
    tab:bpy.props.EnumProperty(items=[(str(i),g,g) for i,g in enumerate(GROUPS)],default='1',name='区域')
for k in PARAMS:CFS_Settings.__annotations__['value_'+k]=number(k)

class CFS_OT_manage(bpy.types.Operator):
    bl_idname='cfs.manage'
    bl_label='生成或移除面部控制器'
    bl_options={'REGISTER','UNDO'}
    upgrade:BoolProperty(default=False)
    delete:BoolProperty(default=False)
    def invoke(self,ctx,event):
        if self.upgrade:return ctx.window_manager.invoke_confirm(self,event,title='升级至 P0.4.3？',message='建议先另存副本。0.4.x 保留原驱动。新增张嘴需在中性副本重新适配并生成。')
        if self.delete:return ctx.window_manager.invoke_confirm(self,event,title='移除面部控制器？',message='还原中性姿态。已创建的关键帧动作将保留为独立动作。')
        return self.execute(ctx)
    def execute(self,ctx):
        try:
            r=active(ctx)
            if self.upgrade:migrate(r)
            elif self.delete:remove(r)
            else:create(r,ctx.scene)
            ctx.view_layer.update()
        except Exception as ex:
            self.report({'ERROR'},str(ex));return {'CANCELLED'}
        return {'FINISHED'}

class CFS_OT_action(bpy.types.Operator):
    bl_idname='cfs.action'
    bl_label='面部参数操作'
    bl_options={'UNDO'}
    mode:StringProperty()
    scope:StringProperty()
    def execute(self,ctx):
        c=current(ctx)
        if not c:return {'CANCELLED'}
        keys=PARAMS if self.scope=='ALL' else group(self.scope) if self.scope in GROUPS else linked(ctx,self.scope)
        if self.mode in ('WIDE','BLINK'):
            prefix='Blink' if self.mode=='BLINK' else 'EyeWide'
            write(ctx,c,{k:float(k.startswith(prefix)) for k in keys})
        elif self.mode=='KEY':key(c,keys,ctx.scene)
        elif self.mode=='ZERO':write(ctx,c,dict.fromkeys(keys,0.))
        elif self.mode.startswith(('UP','DOWN')):
            side=self.mode.partition('_')[2]
            edit(ctx,c,{k:(1 if self.mode.startswith('UP') else -1) for k in keys if k.endswith(side)})
        return {'FINISHED'}

def action(row,mode,scope,label,icon='NONE'):
    op=row.operator('cfs.action',text=label,icon=icon)
    op.mode=mode;op.scope=scope

class CFS_OT_diagnose(bpy.types.Operator):
    bl_idname='cfs.diagnose'
    bl_label='兼容性诊断 · 重新分析'
    def invoke(self,ctx,event):
        from .adapter import Adapter
        try:
            r=active(ctx)
            if not r:raise ValueError('请选择骨架')
            a=Adapter(r,names,force=True)
            self.info=a.info
            c=controller(r)
            self.stale=bool(c and json.loads(c.get('_config','{}')).get('id')!=a.id)
        except Exception as ex:
            self.report({'ERROR'},str(ex));return {'CANCELLED'}
        return ctx.window_manager.invoke_props_dialog(self,width=670)
    def draw(self,ctx):
        l=self.layout
        d=self.info
        l.label(text=d['profile']+'   '+d['id'][:12]+'   '+d['source']+'  '+format(d['scale'],'.5g'))
        if self.stale:l.label(text='配置已变化。先备份，在中性副本中移除并重新生成。',icon='ERROR')
        for status in ('Full','Adapted','Experimental','Unavailable'):
            keys=[k for k,v in d['states'].items() if v[0]==status]
            if not keys:continue
            l.label(text=status+'  ·  '+str(len(keys)))
            for i in range(0,len(keys),4):l.label(text='   '.join(keys[i:i+4]))
        reasons={}
        for k,(st,reason) in d['states'].items():
            if reason and reason!='通用空间转换':reasons.setdefault(reason,[]).append(k)
        for reason,ks in reasons.items():l.label(text=', '.join(ks)+' · '+reason)
    def execute(self,ctx):return {'FINISHED'}

class CFS_PT_panel(bpy.types.Panel):
    bl_idname='CFS_PT_panel'
    bl_label='COD Facial Studio'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='COD Face'
    def draw(self,ctx):
        l=self.layout;r=active(ctx);c=controller(r)
        l.operator('cfs.diagnose',icon='VIEWZOOM')
        if not c:
            l.label(text='IW9 Adaptive  •  0.4.3')
            l.label(text='选择中性骨架或蒙皮网格')
            if r:
                from .reconstruct import KEY
                row=l.row(align=True)
                row.operator('cfs.adapt',text='自动适配 / 重算')
                row.operator('cfs.adapt',text='清缓存 · 默认').clear=True
                if KEY in r:
                    plans=json.loads(r[KEY])['plans']
                    l.label(text='上次重建通过 '+str(sum(bool(p.get('passed')) for p in plans.values()))+' 项')
                    for k,p in plans.items():
                        if p.get('preview'):l.operator('cfs.adapt',text='预览 · '+k).preview=k
            l.label(text='精简骨架请先自动适配以验证张嘴')
            l.operator('cfs.manage',text='生成面部控制器',icon='ADD')
            return
        if c.get('_version') in ('0.2.0','0.3.0','0.4.0','0.4.2'):
            l.label(text='旧版控制器，请先另存副本')
            l.operator('cfs.manage',text='升级控制器至 P0.4.3').upgrade=True
            return
        st=settings(ctx)
        l.label(text='可用通道  '+str(len(c.get('_enabled','').split()))+' / '+str(len(PARAMS)))
        l.label(text=c.get('_character','')+'  •  '+r.name,icon='ARMATURE_DATA')
        row=l.row();row.scale_y=1.4;row.operator('cfs.board',text='打开二维控制板',icon='WINDOW')
        row=l.row(align=True);row.prop(st,'symmetry',toggle=True);row.prop(st,'gaze',toggle=True)
        row=l.row(align=True);action(row,'KEY','ALL','全部插帧','KEY_HLT');action(row,'ZERO','ALL','全部归零','LOOP_BACK')
        l.separator()
        grid=l.grid_flow(columns=2,even_columns=True,align=True)
        grid.prop(st,'tab',expand=True)
        g=list(GROUPS)[int(st.tab)]
        box=l.box()
        row=box.row(align=True);action(row,'KEY',g,'本组插帧');action(row,'ZERO',g,'本组归零')
        if g=='唇部' and json.loads(c.get('_config','{}')).get('basic_lips'):
            box.label(text='基础升降限幅 · 接触补偿受限',icon='INFO')
        if g=='眼睑':
            row=box.row(align=True)
            for op,label in [('WIDE','双眼睁大'),('BLINK','双眼闭合')]:action(row,op,g,label)
        if g=='眉毛':
            for mode,label in [('UP','抬升'),('DOWN','下压')]:
                row=box.row(align=True)
                for suffix,side in [('_R','右眉'),('','双眉'),('_L','左眉')]:action(row,mode+suffix,g,side+label)
        for prefix,label in GROUPS[g]:
            for k in pair(prefix):
                row=box.row(align=True)
                row.enabled=available(c,k)
                side='左 ' if k.endswith('_L') else '右 ' if k.endswith('_R') else ''
                row.prop(st,'value_'+k,text=side+label,slider=True)
                action(row,'KEY',k,'','KEY_HLT')
                action(row,'ZERO',k,'','LOOP_BACK')
        l.label(text='右键板上手柄归零 · I 插帧')
        if ctx.scene.tool_settings.use_keyframe_insert_auto:l.label(text='自动插帧已开启',icon='REC')
        l.separator()
        l.operator('cfs.manage',text='移除控制器',icon='TRASH').delete=True
