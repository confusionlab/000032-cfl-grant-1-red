import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isHardwareRenderer } from '../src/gpu.ts';

test('hardware capture rejects software and unidentified WebGL renderers', () => {
  for (const name of ['ANGLE (Google, Vulkan (SwiftShader Device))', 'llvmpipe (LLVM 18)', 'Microsoft Basic Render Driver', 'ANGLE (Microsoft, WARP)', 'WebKit WebGL']) assert.equal(isHardwareRenderer(name), false, name);
  for (const name of ['ANGLE (NVIDIA, NVIDIA GeForce RTX 5090 Direct3D11)', 'AMD Radeon(TM) Graphics', 'ANGLE (Intel, Intel UHD Graphics Direct3D11)', 'Apple M4']) assert.equal(isHardwareRenderer(name), true, name);
});
