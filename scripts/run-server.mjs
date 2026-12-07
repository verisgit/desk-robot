// Runs something in server/ with the venv's Python, in UTF-8 mode (Windows Python otherwise reads and prints
// text as cp1252, which broke the dashboard page).
//
//   node scripts/run-server.mjs launcher   the dashboard (http://localhost:8766/), stopping a leftover one first
//   node scripts/run-server.mjs brain      the brain server on its own, in this terminal
//   node scripts/run-server.mjs test       the unit tests
import { execSync, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const server = join(dirname(fileURLToPath(import.meta.url)), "..", "server");
const win = process.platform === "win32";
const port = Number(process.env.ROCKY_DASHBOARD_PORT || 8766);

const commands = {
  launcher: ["launcher.py"],
  brain: ["-m", "brain.main"],
  test: ["-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"],
};
const what = process.argv[2];
if (!commands[what]) {
  console.error(`usage: node scripts/run-server.mjs ${Object.keys(commands).join(" | ")}`);
  process.exit(2);
}

const python = join(server, ".venv", ...(win ? ["Scripts", "python.exe"] : ["bin", "python"]));
if (!existsSync(python)) {
  console.error(`No server/.venv yet (looked for ${python}). Set up the brain server first: see the README.`);
  process.exit(1);
}

// A launcher left running (an earlier terminal, another session) holds the port: stop it, and the brain it started.
function stopLeftover() {
  try {
    if (win) {
      const pids = execSync(
        `powershell -NoProfile -Command "(Get-NetTCPConnection -LocalPort ${port} -State Listen -ErrorAction SilentlyContinue).OwningProcess"`,
        { encoding: "utf8" }).split(/\s+/).filter(Boolean);
      for (const pid of new Set(pids)) {
        execSync(`taskkill /PID ${pid} /T /F`, { stdio: "ignore" });
        console.log(`Stopped a leftover dashboard (pid ${pid}).`);
      }
    } else {
      const pids = execSync(`lsof -ti tcp:${port} -sTCP:LISTEN || true`, { encoding: "utf8" }).split(/\s+/).filter(Boolean);
      for (const pid of pids) {
        process.kill(Number(pid), "SIGTERM");
        console.log(`Stopped a leftover dashboard (pid ${pid}).`);
      }
    }
  } catch {
    // nothing there, or not ours to stop: the launcher says so itself if the port is still taken
  }
}

if (what === "launcher") stopLeftover();

const child = spawn(python, ["-X", "utf8", ...commands[what], ...process.argv.slice(3)], {
  cwd: server,
  stdio: "inherit",
  env: { ...process.env, PYTHONUTF8: "1" },
});
process.on("SIGINT", () => {});   // Ctrl+C goes to Python too: let it shut the brain down, then leave with its code
child.on("exit", (code, signal) => process.exit(code ?? (signal ? 1 : 0)));
