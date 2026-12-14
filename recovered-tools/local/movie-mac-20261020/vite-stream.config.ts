import { defineConfig, mergeConfig } from 'vite';
import original from '../../vite.config';
export default mergeConfig(original, defineConfig({server:{proxy:{'/animation/':{target:'http://127.0.0.1:5179',changeOrigin:false,timeout:300000,proxyTimeout:300000}}}}));
