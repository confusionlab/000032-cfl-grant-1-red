import { spawn } from "node:child_process";
import { open, mkdir, readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const url = "http://127.0.0.1:5180/mocap.html";
const config = JSON.parse(
  await readFile(path.join(repo, "local/mocap-config.json"), "utf8").catch(
    () => {
      throw new Error(
        "Configure the private collection first; see docs/motion-library.md.",
      );
    },
  ),
);
async function ready() {
  try {
    const r = await fetch("http://127.0.0.1:5180/api/mocap/catalog", {
      signal: AbortSignal.timeout(2000),
    });
    const data = await r.json();
    return (
      data.schema === "dance-library-1" &&
      path.resolve(data.library) === path.resolve(config.library)
    );
  } catch {
    return false;
  }
}
if (!(await ready())) {
  await mkdir(path.join(repo, "local"), { recursive: true });
  const out = await open(path.join(repo, "local/motion-library.log"), "a");
  const err = await open(
    path.join(repo, "local/motion-library-error.log"),
    "a",
  );
  const child = spawn(
    process.execPath,
    [path.join(repo, "tools/mocap-server.mjs")],
    {
      cwd: repo,
      detached: true,
      windowsHide: true,
      stdio: ["ignore", out.fd, err.fd],
    },
  );
  child.on("error", (error) => {
    console.error(error);
    process.exitCode = 1;
  });
  child.unref();
  await out.close();
  await err.close();
  const deadline = Date.now() + 30000;
  while (!(await ready())) {
    if (Date.now() > deadline)
      throw new Error(
        "Motion Library did not start. Check local/motion-library-error.log.",
      );
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
}
if (!process.argv.includes("--no-browser")) {
  let chrome;
  if (process.platform === "win32") {
    for (const base of [
      process.env.ProgramFiles,
      process.env["ProgramFiles(x86)"],
      process.env.LOCALAPPDATA,
    ].filter(Boolean)) {
      const candidate = path.join(base, "Google/Chrome/Application/chrome.exe");
      try {
        await stat(candidate);
        chrome = candidate;
        break;
      } catch {}
    }
    const child = chrome
      ? spawn(chrome, [url], {
          detached: true,
          windowsHide: true,
          stdio: "ignore",
        })
      : spawn("cmd.exe", ["/d", "/c", "start", "", url], {
          detached: true,
          windowsHide: true,
          stdio: "ignore",
        });
    child.unref();
  } else {
    const child = spawn(
      process.platform === "darwin" ? "open" : "xdg-open",
      [url],
      { detached: true, stdio: "ignore" },
    );
    child.unref();
  }
}
console.log(`Motion Library: ${url}`);
