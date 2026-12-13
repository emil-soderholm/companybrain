// Kokoaa Reactin ja Tailwindin sekä välittää kehityksen API-pyynnöt FastAPIlle.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Suhteelliset tiedostopolut toimivat sekä Electronissa että Nginxillä.
export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
