import { defineConfig, Plugin } from "vite";
import react from "@vitejs/plugin-react";

function autoStartFastApiBackend(): Plugin {
  return {
    name: "esms-auto-start-backend",
    apply: "serve",
    async configureServer(server) {
      const g = globalThis as Record<string, any>;
      const env = (globalThis as any).process?.env ?? {};
      if (env.VITEST || g.__esmsVitest || g.__esmsBackendStarted) {
        return;
      }

      const netMod: any = await import("node:net" as string);
      const httpMod: any = await import("node:http" as string);
      const isListening = await new Promise<boolean>((resolve) => {
        const sock = new netMod.Socket();
        sock.setTimeout(600);
        sock.once("connect", () => {
          sock.destroy();
          resolve(true);
        });
        sock.once("error", () => resolve(false));
        sock.once("timeout", () => {
          sock.destroy();
          resolve(false);
        });
        sock.connect(8000, "127.0.0.1");
      });

      if (isListening) {
        const hasSettingsRoute = await new Promise<boolean>((resolve) => {
          const req = httpMod.get("http://127.0.0.1:8000/api/openapi.json", (res: any) => {
            if (res.statusCode !== 200) {
              res.resume();
              resolve(true);
              return;
            }
            let body = "";
            res.setEncoding("utf8");
            res.on("data", (chunk: string) => {
              body += chunk;
            });
            res.on("end", () => {
              try {
                const spec = JSON.parse(body);
                resolve(Boolean(spec?.paths?.["/api/leagues/{league_id}/settings"]));
              } catch {
                resolve(true);
              }
            });
          });
          req.setTimeout(1000, () => {
            req.destroy();
            resolve(true);
          });
          req.on("error", () => resolve(true));
        });
        if (!hasSettingsRoute) {
          console.warn(
            "[esms] AVISO: El backend en 127.0.0.1:8000 es una instancia anterior sin /api/leagues/{league_id}/settings. Detén ese uvicorn y reinicia npm run dev."
          );
        }
        return;
      }

      const cpMod: any = await import("node:child_process" as string);
      const pathMod: any = await import("node:path" as string);
      const urlMod: any = await import("node:url" as string);
      const fsMod: any = await import("node:fs" as string);

      const here = pathMod.dirname(urlMod.fileURLToPath(import.meta.url));
      const repoRoot = pathMod.resolve(here, "../..");
      const isWin = (globalThis as any).process?.platform === "win32";
      const venvPython = isWin
        ? pathMod.join(repoRoot, ".venv", "Scripts", "python.exe")
        : pathMod.join(repoRoot, ".venv", "bin", "python");
      const dbPath = pathMod.join(repoRoot, "esms_dev.db").replace(/\\/g, "/");
      const apiSrcDir = pathMod.join(repoRoot, "apps", "api", "src");
      const packagesDir = pathMod.join(repoRoot, "packages");

      const uvicornArgs = [
        "uvicorn",
        "esms_api.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
        "--reload",
        "--reload-dir",
        apiSrcDir,
        "--reload-dir",
        packagesDir,
      ];
      const cmd = fsMod.existsSync(venvPython) ? venvPython : "uv";
      const args = fsMod.existsSync(venvPython) ? ["-m", ...uvicornArgs] : ["run", ...uvicornArgs];

      const isHealthy = () =>
        new Promise<boolean>((resolve) => {
          const req = httpMod.get("http://127.0.0.1:8000/api/health", (res: any) => {
            res.resume();
            resolve(res.statusCode === 200);
          });
          req.setTimeout(500, () => {
            req.destroy();
            resolve(false);
          });
          req.on("error", () => resolve(false));
        });

      let procExited = false;
      const launch = () => {
        g.__esmsBackendStarted = true;
        const proc = cpMod.spawn(cmd, args, {
          cwd: repoRoot,
          stdio: "inherit",
          env: {
            ...(globalThis as any).process?.env,
            DATABASE_URL:
              (globalThis as any).process?.env?.DATABASE_URL ||
              `sqlite+aiosqlite:///${dbPath}`,
          },
        });
        let stopped = false;
        const stopBackend = () => {
          if (stopped || procExited || !proc?.pid) return;
          stopped = true;
          g.__esmsBackendStarted = false;
          try {
            if ((globalThis as any).process?.platform === "win32") {
              cpMod.spawnSync("taskkill", ["/PID", String(proc.pid), "/T", "/F"], {
                stdio: "ignore",
              });
            } else {
              proc.kill("SIGTERM");
            }
          } catch {
            // ignore shutdown errors
          }
        };
        server?.httpServer?.once("close", stopBackend);
        (globalThis as any).process?.once("exit", stopBackend);
        proc.on("error", (err: any) => {
          procExited = true;
          g.__esmsBackendStarted = false;
          console.warn("[esms] No se pudo iniciar uvicorn automáticamente:", err?.message || err);
        });
        proc.on("exit", () => {
          procExited = true;
          g.__esmsBackendStarted = false;
        });
      };

      launch();

      const deadline = Date.now() + 15000;
      while (!procExited && Date.now() < deadline) {
        if (await isHealthy()) {
          break;
        }
        await new Promise((resolve) => setTimeout(resolve, 150));
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), autoStartFastApiBackend()],
  server: {
    port: 5173,
    proxy: {
      "/api/ws": {
        target: "ws://127.0.0.1:8000",
        ws: true,
      },
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        configure: (proxy: any) => {
          proxy.on("error", (_err: any, _req: any, res: any) => {
            if (res && typeof res.writeHead === "function" && !res.headersSent) {
              res.writeHead(503, { "Content-Type": "application/json" });
              res.end(
                JSON.stringify({
                  detail:
                    "El servidor API (127.0.0.1:8000) no responde. Comprueba que FastAPI/uvicorn esté activo.",
                })
              );
            }
          });
        },
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          "react-vendor": ["react", "react-dom"],
          "icons-vendor": ["lucide-react"],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test/setup.ts",
  },
});
