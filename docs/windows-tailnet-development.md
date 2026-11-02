# Windows web access over Tailscale

## Recommended for the paint app: private HTTPS

On Windows, from this checkout:

```powershell
# Start the app and configure its private HTTPS address:
pnpm dev:tailnet

# If the app is already running on localhost:5173, attach HTTPS to it:
pnpm share:tailnet
```

Open the **Private Tailscale HTTPS** URL printed by the launcher on the other
device. Connect that device to the same tailnet. This works over other Wi-Fi
networks or cellular; the device does not need to be on the PC's home network.
The PC must be awake, connected to Tailscale, and running the app.

The reusable launcher now supports `-Https`, `-HttpsPort` (default 8443), and
`-Attach`. It discovers the live machine hostname and proxies a loopback Vite
server through [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve).
The backend stays at `127.0.0.1:5173`. The browser gets HTTPS, including a secure
context for clipboard and cache APIs. Vite permits only the exact connected
machine's MagicDNS hostname, with localhost remaining usable when Tailscale is
unavailable. No public Funnel, LAN listener, router forwarding or administrator
firewall change is needed for this mode.

An occupied HTTPS port is retained if it belongs to another application. On
this PC the existing HTTPS service on 443 remains intact; the paint app uses
8443. `-Attach` checks the backend project and its Host header before sharing it.
The proxy configuration persists in Tailscale, but does not start Vite after a
reboot: run `pnpm dev:tailnet` again when the app is not running. To stop sharing
only this endpoint, run `tailscale serve --https=8443 off`; do not reset all
Serve configuration, which would remove other applications.

For other Vite projects, or after installing the reusable launcher:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File "$env:USERPROFILE\.local\bin\tailnet-dev.ps1" -Https -Port 5173
# Inspect the discovered URL without changing anything:
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\Start-TailnetDev.ps1 -Https -Check
```

Studio parameters now autosave to the shared PC Google Drive file described in
[project-storage.md](project-storage.md). Localhost and HTTPS clients use that
same bank; old browser styles migrate on refresh. Raster caches remain local
to the browser. **Save preset / Load preset** remains available for portable
copies. The main Studio's PNG downloads work in the
viewing browser. The separate workstation-only video/still capture sinks still
use their local capture workflows; serving the Studio does not move those
Windows processes onto a phone.

Verified on 2026-11-03: the Windows PC served the page and complete camera
manifest over valid HTTPS to both the Mac mini and MacBook Pro through their
live SSH/Tailscale connections. Both remote manifest SHA-256 values matched the
PC's source file. The existing port-443 proxy was retained. A real iPhone Safari
session is not part of this verification.

The build and all 75 project tests passed. The full RTX 5090 browser workflow
also passed using the HTTPS address, including paint thumbnails, controls,
copy/paste, bank transfer, cache persistence and narrow-screen layout. Private
evidence is in `local/tailnet-access/verification.json` and
`local/camera-review/e2e/2026-11-02T15-42-09-673Z/report.json`.

## Alternative: direct HTTP on the Tailscale interface

Windows supports the same direct host-and-port URLs as macOS. Two conditions
must both hold: the server listens on its Tailscale address, and Windows Firewall
allows that traffic. A localhost-only listener cannot be reached just by changing
the URL on another device.

### One-time setup for direct HTTP

In **PowerShell as Administrator**, from this checkout:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\Setup-TailnetDev.ps1 -Install
```

This creates a persistent, idempotent firewall rule for inbound TCP ports
1024–65535 **on the Tailscale interface only**, from Tailscale IPv4/IPv6 ranges.
It applies across projects and server runtimes. It does not change Tailscale ACLs,
enable Funnel, or add a public/LAN firewall rule. Existing rules remain intact.
The rule survives PC restarts. `RemoteSigned` applies only to this process; it
does not change the saved machine or user execution policy. The setup also installs a reusable Vite launcher
at `~/.local/bin/tailnet-dev.ps1`, preserving a backup if updating an older copy.
Run as the same Windows user (administrator elevation), not a different account.

If existing firewall permissions already allow your server, install just the
launcher without elevation:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\Setup-TailnetDev.ps1 -Install -LauncherOnly
```

Check status without administrator privileges:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\Setup-TailnetDev.ps1
```

### Direct HTTP for other projects

From any installed Vite project, in normal PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File "$env:USERPROFILE\.local\bin\tailnet-dev.ps1" -Port 5173
```

The launcher discovers this PC's current Tailscale IP/name, binds only to the
Tailscale IPv4 address and permits that exact hostname in Vite. It prints the
URL to open on both PC and iPhone. Use `-Preview` to serve an existing Vite build,
or `-Check` to print the discovered URLs without starting anything. It does not
edit the project's configuration or change its saved package scripts.

For a different framework, launch that server with its host/bind option set to
the Tailscale address and permit the PC's exact hostname if it validates Host.
No additional firewall rule is needed for TCP development ports after setup.
The launcher does not make localhost-only servers reachable automatically.

Both devices need Tailscale connected; the PC and development server must be
running. HTTP is sufficient for normal pages. Browser features that require a
secure context still need HTTPS. Apps with hardcoded localhost API URLs or CORS
rules need their API addresses configured separately for mobile use.

To remove just this firewall rule, run as Administrator:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\tools\Setup-TailnetDev.ps1 -Remove
```

The initial agent session installed the launcher and verified the review page
over the tailnet hostname from the Mac mini on port 5184 using existing Node
firewall permissions. The dedicated general firewall rule still required
administrator approval. This verifies Windows-to-Mac connectivity, not an actual
iPhone Safari load or every possible server runtime.
