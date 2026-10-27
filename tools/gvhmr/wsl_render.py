"""Process-local WSL renderer adapter; upstream inference and files stay intact."""
import os
import platform


def egl_context(moderngl):
    try:
        return moderngl.create_standalone_context(backend='egl')
    except Exception:
        return moderngl.create_standalone_context(backend='egl', libegl='libEGL.so.1', libgl='libGL.so.1')


def configure():
    if 'microsoft' not in platform.release().lower(): return False
    os.environ.setdefault('GALLIUM_DRIVER', 'd3d12')
    os.environ.setdefault('MESA_D3D12_DEFAULT_ADAPTER_NAME', 'NVIDIA')
    from gvhmr.utils.vis import renderer_gl
    if not callable(getattr(renderer_gl, '_standalone_context', None)):
        raise RuntimeError('The pinned GVHMR renderer API changed; review the WSL EGL adapter')
    # An initial GLX attempt can abort Xlib instead of raising a Python error
    # after the diagnostic EGL context. Select EGL explicitly for this worker.
    renderer_gl._standalone_context = egl_context
    return True
