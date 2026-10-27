"""Exercise CUDA kernels (not just device discovery) and save measured evidence."""
import argparse
import json
from pathlib import Path
import platform
import torch
import torchvision


def check():
    from wsl_render import configure
    configure()
    if not torch.cuda.is_available(): raise RuntimeError('WSL cannot run CUDA. Check the Windows driver and WSL2 GPU mapping.')
    capability = torch.cuda.get_device_capability(0)
    if capability != (12, 0): raise RuntimeError(f'Expected RTX 5090 / sm_120, got {capability}')
    if 'sm_120' not in torch.cuda.get_arch_list(): raise RuntimeError('The selected PyTorch wheel lacks Blackwell sm_120 kernels')
    torch.manual_seed(4)
    value = torch.randn(128, 128)
    result = value.cuda() @ value.cuda().T
    torch.cuda.synchronize()
    # Compare at ordinary fp32 precision, without enabling TF32 or modifying app defaults.
    error = (result.cpu() - value @ value.T).abs().max().item()
    if not torch.isfinite(result).all() or error > .002: raise RuntimeError(f'CUDA matrix check failed: {error}')
    convolution = torch.nn.Conv2d(3, 8, 3).cuda()(torch.randn(1, 3, 64, 64, device='cuda'))
    keep = torchvision.ops.nms(torch.tensor([[0., 0, 10, 10], [1., 1, 9, 9]], device='cuda'),
                               torch.tensor([.9, .8], device='cuda'), .5)
    if not torch.isfinite(convolution).all() or keep.tolist() != [0]: raise RuntimeError('CUDA conv/NMS check failed')
    torch.cuda.synchronize()
    result = {'status': 'verified', 'platform': platform.platform(), 'python': platform.python_version(),
              'torch': torch.__version__, 'torchvision': torchvision.__version__, 'cudaRuntime': torch.version.cuda,
              'gpu': torch.cuda.get_device_name(0), 'capability': list(capability),
              'vramBytes': torch.cuda.get_device_properties(0).total_memory,
              'compiledArchitectures': torch.cuda.get_arch_list(),
              'checks': ['fp32 matmul vs CPU', 'cuDNN convolution', 'torchvision CUDA NMS'],
              'maxMatmulDifference': error}
    try:
        import moderngl
        context = moderngl.create_standalone_context(backend='egl')
        result['eglRenderer'] = context.info['GL_RENDERER']
        result['eglVendor'] = context.info['GL_VENDOR']
        context.release()
    except Exception as exception:
        result['eglPending'] = str(exception)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = check()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
