import bpy

from . import Layers
from . import Performance_Mode

modules = [
    Layers,
    Performance_Mode
]


def register():
    for module in modules:
        module.register()


def unregister():
    for module in reversed(modules):
        module.unregister()


if __name__ == "__main__":
    register()
