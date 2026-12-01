import { defineConfig } from 'vite';
export default defineConfig({server:{proxy:{'/v1':'http://127.0.0.1:8000','/model':'http://127.0.0.1:8000','/ready':'http://127.0.0.1:8000','/health':'http://127.0.0.1:8000','/docs':'http://127.0.0.1:8000','/openapi.json':'http://127.0.0.1:8000'}},build:{target:'es2022'}});
