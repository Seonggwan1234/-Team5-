import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // 백엔드 연결 시: VITE_USE_MOCK=false 로 두고 아래 주소를 서버 주소로 바꾸세요
    proxy: { "/api": "http://localhost:8000" },
  },
});
