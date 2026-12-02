import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const simulatorScript = fileURLToPath(new URL("./src/AppGUIMutex.py", import.meta.url));

function pythonSimulator() {
  let processHandle;

  const start = () => {
    if (processHandle && processHandle.exitCode === null) {
      return () => {};
    }

    processHandle = spawn(
      process.env.PYTHON || "python3",
      [simulatorScript, "--serve", "--host", "127.0.0.1", "--port", "4174"],
      { stdio: "inherit" },
    );

    processHandle.on("error", (error) => {
      console.error(`Unable to start the Python simulator: ${error.message}`);
    });
    processHandle.on("exit", (code, signal) => {
      if (code !== 0 && code !== null) {
        console.error(`Python simulator exited with code ${code}.`);
      } else if (signal && signal !== "SIGTERM") {
        console.error(`Python simulator stopped by ${signal}.`);
      }
      processHandle = undefined;
    });

    return () => {
      const child = processHandle;
      processHandle = undefined;
      if (child && child.exitCode === null) {
        child.kill();
      }
    };
  };

  return {
    name: "python-simulator",
    configureServer(server) {
      if (
        server.config.mode === "test" ||
        process.env.VITEST === "true" ||
        process.argv.some((argument) => argument.includes("vitest"))
      ) {
        return;
      }
      const stop = start();
      server.httpServer?.once("close", stop);
    },
    configurePreviewServer(server) {
      const stop = start();
      server.httpServer?.once("close", stop);
    },
  };
}

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), pythonSimulator()],
  server: {
    host: "0.0.0.0",
    port: 3000,
    strictPort: true,
    proxy: {
      "/api": "http://127.0.0.1:4174",
    },
  },
  preview: {
    host: "0.0.0.0",
    proxy: {
      "/api": "http://127.0.0.1:4174",
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
  },
})
