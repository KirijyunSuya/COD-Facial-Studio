# SPDX-License-Identifier: GPL-3.0-or-later
"""Screen-space 2D board. No mesh widgets or handler-based rig evaluation."""
from .core import CONTROLLER_VERSION
import bpy,blf,gpu
from gpu_extras.batch import batch_for_shader
from .ui import available,current,edit,linked,write,key,settings,minimum,PARAMS

boards={}
def slots():
    for side,sg in [('_R',-1),('_L',1)]:
        at=lambda dx:174+sg*dx
        for n,d in [('Outer',132),('Mid',86),('Inner',40)]:
            yield at(d),99,40,60,'Brow'+n+side,{'Inner':'内眉','Mid':'中眉','Outer':'外眉'}[n]
        yield at(71),172,98,72,'GazeX'+side,'视线'
        yield at(138),172,30,72,'Blink'+side,'眼睑'
        for k,d,name in [('CheekRaise',136,'抬颊'),('NoseSneer',77,'提鼻'),('NostrilFlare',27,'鼻翼')]:
            yield at(d),249,43,65,k+side,name
        for k,d,name in [('CheekPuff',137,'鼓腮'),('CheekSuck',89,'缩腮'),('MouthCorner',40,'嘴角')]:
            yield at(d),323,42,65,k+side,name
    for i,(k,label) in enumerate([('UpperLip','上唇'),('LowerLip','下唇'),('LipSeal','闭唇'),('LipPucker','噘嘴'),('JawOpen','张嘴')]):
        yield 44+i*65,402,54,76,k,label

def axes(k):
    if k.startswith('Blink'):return [k,k.replace('Blink','EyeWide')]
    return [k,k.replace('GazeX','GazeY')] if k.startswith('GazeX') else [k]
def close(board):
    if board.token in boards and boards[board.token] is board:
        bpy.types.SpaceView3D.draw_handler_remove(board.handle,'WINDOW')
        del boards[board.token]
        try:board.area.tag_redraw()
        except ReferenceError:pass

class CFS_OT_board(bpy.types.Operator):
    bl_idname='cfs.board'
    bl_label='二维控制板'
    bl_description='拖动手柄，右键归零，I 插帧，Esc 关闭'
    def invoke(self,ctx,event):
        self.area=ctx.area
        self.token=ctx.area.as_pointer()
        if self.token in boards:
            close(boards[self.token]);return {'FINISHED'}
        c=current(ctx)
        if not c or c.get('_version')!=CONTROLLER_VERSION:return {'CANCELLED'}
        self.id=c.session_uid
        self.reg=next(x for x in ctx.area.regions if x.type=='WINDOW')
        self.drag='';self.hover='';self.dx=0;self.dy=0
        self.handle=bpy.types.SpaceView3D.draw_handler_add(self.draw_board,(),'WINDOW','POST_PIXEL')
        boards[self.token]=self
        ctx.window_manager.modal_handler_add(self);ctx.area.tag_redraw()
        return {'RUNNING_MODAL'}
    def cancel(self,ctx):close(self)
    def frame(self):
        reg=self.reg
        left=sum(r.width for r in self.area.regions if r.type=='TOOLS')
        right=sum(r.width for r in self.area.regions if r.type=='UI')
        self.scale=min(bpy.context.preferences.system.ui_scale,(reg.height-82)/505,max(.25,(reg.width-left-right-12)/348))
        s=self.scale=max(.25,self.scale)
        self.x=max(left+4,min(reg.width-right-348*s,left+12+self.dx))
        self.y=min(reg.height-60,max(505*s,reg.height-68+self.dy))
    def draw_board(self):
        ctx=bpy.context
        if ctx.area!=self.area or ctx.region!=self.reg:return
        c=current(ctx)
        if not c or c.session_uid!=self.id:return
        self.frame()
        s=self.scale
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        def rect(x,y,w,h,col):
            a=self.x+x*s;b=self.y-y*s
            pts=((a,b),(a+w*s,b),(a+w*s,b-h*s),(a,b-h*s))
            batch=batch_for_shader(shader,'TRIS',{'pos':pts},indices=((0,1,2),(2,3,0)))
            shader.bind();shader.uniform_float('color',col);batch.draw(shader)
        white=(.93,.96,1,1);muted=(.65,.73,.8,1);teal=(.26,.89,.72,1);gold=(1,.71,.35,1)
        def label(x,y,t,col=white,size=12):
            blf.size(0,max(7,round(size*s)))
            blf.color(0,*col)
            blf.position(0,self.x+x*s-blf.dimensions(0,t)[0]/2,self.y-y*s,0)
            blf.draw(0,t)
        st=settings(ctx)
        gpu.state.blend_set('ALPHA')
        try:
            rect(0,0,348,501,(.05,.075,.105,.97))
            rect(0,0,348,34,(.10,.16,.21,1))
            label(85,22,'COD   /   '+c.get('_character','').upper(),teal,14)
            label(327,23,'×',white,19)
            label(88,57,'R    角色右',muted);label(260,57,'角色左    L',muted)
            for x,y,w,h,k,name in slots():
                if not any(available(c,n) for n in axes(k)):
                    label(x,y,name+' ×',(.5,.51,.55,1),10)
                    continue
                active=k in (self.hover,self.drag)
                color=gold if active else teal
                rect(x-w/2,y-h/2,w,h,(.15,.23,.28,1) if active else (.10,.145,.19,1))
                label(x,y+h/2-6,name,color if active else muted,11)
                cy=y-8;span=h/2-17
                if k.startswith('Gaze'):
                    rect(x-w/2+8,cy,w-16,1,muted);rect(x,cy-span,1,2*span,muted)
                    px=x+c[k]*(w/2-8);py=cy-c[axes(k)[1]]*span
                    rect(px-5,py-5,10,10,color)
                else:
                    rect(x-1,cy-span,2,span*2,muted)
                    v=(1+c[axes(k)[1]]-c[k])*.5 if k.startswith('Blink') else (c[k]-minimum(k))/(1-minimum(k))
                    rect(x-8,cy+span-v*2*span-3,16,6,color)
            for i,(text,on) in enumerate([('左右对称',st.symmetry),('联动视线',st.gaze),('全部插帧',False),('归零',False)]):
                rect(10+83*i,449,79,26,(.1,.33,.3,1) if on else (.14,.2,.26,1))
                label(49+83*i,467,text,teal if on else white)
            k=self.drag or self.hover
            label(174,492,'   '.join(n+' %.3f'%c[n] for n in axes(k)) if k else '拖动调节    右键归零    I 插帧    Esc 关闭',muted,11)
        finally:gpu.state.blend_set('NONE')
    def modal(self,ctx,event):
        c=current(ctx)
        if boards.get(self.token)!=self or not c or c.session_uid!=self.id or ctx.area!=self.area:
            close(self);return {'FINISHED'}
        self.frame()
        x=(event.mouse_x-self.reg.x-self.x)/self.scale
        y=(self.y+self.reg.y-event.mouse_y)/self.scale
        press=event.value=='PRESS'
        if event.type=='ESC' and press:
            if self.drag and self.drag!='move':write(ctx,c,self.before,False)
            close(self);return {'FINISHED'}
        if self.drag:
            if event.type=='MOUSEMOVE':
                if self.drag=='move':
                    self.dx=self.start[0]+event.mouse_x-self.mx;self.dy=self.start[1]+event.mouse_y-self.my
                else:
                    k=self.drag;speed=.2 if event.shift else 1.
                    v=(event.mouse_y-self.my)*speed/self.scale
                    if k.startswith('Blink'):
                        a,b=axes(k)
                        value=self.before[b]-self.before[a]+2*v/(self.height-34)
                        edit(ctx,c,{a:max(0,-value),b:max(0,value)},False)
                    elif len(axes(k))==2:
                        a,b=axes(k)
                        edit(ctx,c,{a:self.before[a]+(event.mouse_x-self.mx)*speed/(self.scale*41),b:self.before[b]+v/19},False)
                    else:
                        edit(ctx,c,{k:self.before[k]+v*(1-minimum(k))/(self.height-34)},False)
                self.area.tag_redraw()
            elif event.type=='LEFTMOUSE' and event.value=='RELEASE':
                if self.drag!='move':
                    if ctx.scene.tool_settings.use_keyframe_insert_auto:key(c,self.before,ctx.scene)
                    bpy.ops.ed.undo_push(message='COD Face • '+self.drag)
                self.drag=''
            return {'RUNNING_MODAL'}
        hit=next((v for v in slots() if any(available(c,n) for n in axes(v[4])) and abs(v[0]-x)<=v[2]/2 and abs(v[1]-y)<=v[3]/2),None)
        k=hit[4] if hit else ''
        if k!=self.hover:self.hover=k;self.area.tag_redraw()
        if not (0<=x<=348 and 0<=y<=501) or not press:return {'PASS_THROUGH'}
        if k and event.type in {'I','RIGHTMOUSE'}:
            targets=[n for a in axes(k) for n in linked(ctx,a)]
            if event.type=='I':key(c,targets,ctx.scene)
            else:write(ctx,c,dict.fromkeys(targets,0.))
            bpy.ops.ed.undo_push(message='COD Face')
        elif event.type=='LEFTMOUSE':
            self.mx=event.mouse_x;self.my=event.mouse_y
            if y<34:
                if x>303:close(self);return {'FINISHED'}
                self.drag='move';self.start=(self.dx,self.dy)
            elif k:
                self.drag=k;self.height=hit[3]
                self.before={n:c[n] for a in axes(k) for n in linked(ctx,a)}
            elif 449<=y<=475:
                idx=int((x-10)//83);st=settings(ctx)
                if idx==0:st.symmetry=not st.symmetry
                if idx==1:st.gaze=not st.gaze
                if idx==2:key(c,PARAMS,ctx.scene)
                if idx==3:write(ctx,c,dict.fromkeys(PARAMS,0.))
                if idx in (2,3):bpy.ops.ed.undo_push(message='COD Face')
                self.area.tag_redraw()
        else:return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}
