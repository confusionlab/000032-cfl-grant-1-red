# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only link inspection and the shared Send decision used by UI and jobs."""
import json
from pathlib import Path


def inspect(home):
    receipt = Path(home)/'current.json'
    if not receipt.is_file():
        return {'current': None, 'file': None, 'exists': False, 'backup_exists': False}
    try:
        current = json.loads(receipt.read_text(encoding='utf-8'))
        if (not isinstance(current, dict) or not isinstance(current.get('revision'), str)
                or not current['revision'] or not isinstance(current.get('source_signature'), str)):
            raise ValueError('Invalid fields')
    except (ValueError, TypeError) as exc:
        raise ValueError('The selection link is unreadable; restore current.json from backup.') from exc
    root = Path(current['revision'])
    return {'current': current, 'file': str(root/'Animation.casc'),
            'exists': (root/'Animation.casc').is_file(), 'backup_exists': (root/'snapshot.blend').is_file()}


def send_plan(link, signature, policy):
    current = link['current']
    if current is None:
        return {'action': 'prepare', 'reason': 'first', 'label': 'Create Cascadeur project',
                'detail': 'No linked file for this selection.'}
    if not link['exists']:
        return {'action': 'prepare', 'reason': 'missing', 'label': 'Create new revision',
                'detail': 'Linked file missing; create a new one.'}
    if current.get('keyframe_policy') != policy:
        return {'action': 'prepare', 'reason': 'upgrade', 'label': 'Create new revision',
                'detail': 'Authored-key update; old file kept.'}
    if signature is None:
        return {'action': 'checking', 'reason': 'checking', 'label': 'Send to Cascadeur',
                'detail': 'Checking whether Blender animation changed...'}
    legacy = current.get('signature_version') != 'pose-v1'
    matches = {current.get('source_signature'), current.get('applied_signature')} if legacy else {
        current.get('export_signature'), current.get('applied_export_signature')}
    if signature not in matches:
        return {'action': 'prepare', 'reason': 'changed', 'label': 'Create new revision',
                'detail': 'Blender blocking changed; file kept.'}
    if not link['backup_exists']:
        return {'action': 'blocked', 'reason': 'backup', 'label': 'Transfer backup missing',
                'detail': 'Restore snapshot.blend before reuse.'}
    return {'action': 'open', 'reason': 'same', 'label': 'Open existing in Cascadeur',
            'detail': 'Reuse this file and preserve Cascadeur animation edits.'}
