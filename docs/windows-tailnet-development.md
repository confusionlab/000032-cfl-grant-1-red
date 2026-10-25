# PC-wide development access from iPhone

Windows supports the same direct host-and-port URLs as macOS. Two conditions
must both hold: the server listens on its Tailscale address, and Windows Firewall
allows that traffic. A localhost-only listener cannot be reached just by changing
the URL on another device.

## One-time setup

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

## Future projects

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
