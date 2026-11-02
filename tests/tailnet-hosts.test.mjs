import test from 'node:test';
import assert from 'node:assert/strict';
import { tailnetHosts } from '../tools/tailnet-hosts.mjs';

test('Vite permits only the live machine exact connected tailnet hostname', () => {
  const status = (DNSName, BackendState = 'Running') => () => JSON.stringify({ BackendState, Self: { DNSName } });
  assert.deepEqual(tailnetHosts(status('Workstation.tailfixture.ts.net.')), ['workstation.tailfixture.ts.net']);
  assert.deepEqual(tailnetHosts(status('workstation.tailfixture.ts.net', 'Stopped')), []);
  for (const name of ['*.ts.net', '.ts.net', 'example.com', 'pc.tailfixture.ts.net:8443', 'pc.tailfixture.ts.net/path']) {
    assert.deepEqual(tailnetHosts(status(name)), []);
  }
  assert.deepEqual(tailnetHosts(() => { throw new Error('Not installed'); }), []);
  assert.deepEqual(tailnetHosts(() => 'not JSON'), []);
});
