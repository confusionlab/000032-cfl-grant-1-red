import { defineConfig } from "vite";
import { resolve } from "node:path";
import { tailnetHosts } from './tools/tailnet-hosts.mjs';
import { projectStoragePlugin } from './tools/project-store.mjs';
import { geometryCachePlugin } from './tools/geometry-cache.mjs';
import { blenderRefreshPlugin } from './tools/blender-refresh.mjs';
import { cameraClipPlugin } from './tools/camera-clips.mjs';
export default defineConfig({
  plugins:[projectStoragePlugin(),geometryCachePlugin(),blenderRefreshPlugin(),cameraClipPlugin(),{
    name:'manual-refresh-source-invalidation',
    configureServer(server){
      const source=resolve('src').replaceAll('\\','/')+'/';
      const invalidate=(file:string)=>{if(file.replaceAll('\\','/').startsWith(source))server.environments.client.moduleGraph.invalidateAll();};
      // HMR remains disabled, but a manual refresh must get a consistent source
      // graph rather than a mixture of cached and newly transformed modules.
      server.watcher.on('change',invalidate);server.watcher.on('add',invalidate);
      server.httpServer?.once('close',()=>{server.watcher.off('change',invalidate);server.watcher.off('add',invalidate);});
    },
  }],
  server: {
    allowedHosts: tailnetHosts(),
    // Heavy GPU scenes and unsaved artistic settings should survive code edits.
    // Refresh the review tab explicitly after changing renderer code.
    hmr: false,
    watch: {
      ignored: [
        "**/public/animation/**",
        "**/local/**",
        "**/artifacts/**",
        "**/public/oil-research/**",
      ],
    },
  },
  build: {
    rollupOptions: {
      input: {
        studio: resolve("index.html"),
        animation: resolve("animation.html"),
        mocap: resolve("mocap.html"),
        duets: resolve("duets.html"),
        cameraReview: resolve("camera-review.html"),
        cameraStills: resolve("camera-stills.html"),
        cameraClipRender: resolve("camera-clip-render.html"),
        oilLab: resolve("oil-lab.html"),
        calibration: resolve("calibration.html"),
        postCalibration: resolve("post-calibration.html"),
      },
    },
  },
});
