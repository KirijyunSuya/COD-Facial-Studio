# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {
    "name":"COD Facial Studio",
    "author":"COD Facial Studio",
    "version":(0,4,3),
    "blender":(5,2,0),
    "location":"3D Viewport > Sidebar > COD Face",
    "description":"Adaptive IW9 facial board, gaze and animation channels",
    "category":"Rigging",
}
import bpy
# Blender reuses submodules on in-process legacy add-on upgrades.
import sys
if not hasattr(bpy.types,'CFS_PT_panel'):
    for part in ('ui','board','core','graph','adapter','reconstruct','jaw_probe'):
        sys.modules.pop(__name__+'.'+part,None)
from .reconstruct import CFS_OT_adapt
from .ui import CFS_Settings,CFS_OT_manage,CFS_OT_diagnose,CFS_OT_action,CFS_PT_panel
from .board import CFS_OT_board,boards,close

classes=(CFS_Settings,CFS_OT_adapt,CFS_OT_manage,CFS_OT_diagnose,CFS_OT_action,CFS_OT_board,CFS_PT_panel)
def register():
    for cls in classes:bpy.utils.register_class(cls)
    bpy.types.WindowManager.cfs_ui=bpy.props.PointerProperty(type=CFS_Settings)

def unregister():
    for board in list(boards.values()):close(board)
    del bpy.types.WindowManager.cfs_ui
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
