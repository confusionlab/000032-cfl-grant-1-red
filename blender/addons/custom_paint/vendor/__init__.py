import bpy
from . import Datas
from . import Panels
from . import Operators
from . import Menus


modules = [Datas, Panels, Operators, Menus]


def register():
    for module in modules:
        module.register()


def unregister():
    for module in reversed(modules):
        module.unregister()


if __name__ == "__main__":
    register()
