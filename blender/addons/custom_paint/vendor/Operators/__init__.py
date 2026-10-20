import bpy


from . import Add_Layer
from . import Init_Layer
from . import Remove_Layer
from . import Reset
from . import Toggle_Paint_Filter
from . import Assign_Selected
from . import Unassign_Selected
from . import Reorder_Layer
from . import Select_Filter
from . import Select_Objects
from . import Unassign_Object
from . import Save_Preset
from . import Load_Preset

modules = [
    Add_Layer,
    Init_Layer,
    Remove_Layer,
    Reset,
    Toggle_Paint_Filter,
    Assign_Selected,
    Unassign_Selected,
    Reorder_Layer,
    Select_Filter,
    Select_Objects,
    Unassign_Object,
    Save_Preset,
    Load_Preset,
]


def register():
    for module in modules:
        module.register()


def unregister():
    for module in modules:
        module.unregister()


if __name__ == "__main__":
    register()
