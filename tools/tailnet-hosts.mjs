import { execFileSync } from 'node:child_process';

/** Allow only this connected machine's exact MagicDNS hostname. No wildcard
 * tailnet hosts, and no dependency on Tailscale for ordinary localhost work.
 */
export function tailnetHosts(readStatus = () => execFileSync(
  process.platform === 'win32' ? 'tailscale.exe' : 'tailscale',
  ['status', '--json'],
  { encoding: 'utf8', timeout: 2000, stdio: ['ignore', 'pipe', 'ignore'] },
)) {
  try {
    const status = JSON.parse(readStatus());
    if (status.BackendState !== 'Running') return [];
    const name = String(status.Self?.DNSName ?? '').toLowerCase().replace(/\.$/, '');
    if (!/^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.[a-z0-9-]+\.ts\.net$/.test(name)) return [];
    return [name];
  } catch {
    return [];
  }
}
