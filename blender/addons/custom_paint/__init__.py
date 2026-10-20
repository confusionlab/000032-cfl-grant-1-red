# Custom Paint Pipeline. Derived vendor UI remains credited under its original GPL license.
from . import vendor,ui,guides,interaction,crowd,roi
def register():
    vendor.register()
    roi.register()
    ui.register()
    guides.register()
    interaction.register()
    crowd.register()
def unregister():
    crowd.unregister()
    interaction.unregister()
    guides.unregister()
    ui.unregister()
    vendor.unregister()
    roi.unregister()
