#!/usr/bin/env python3
# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements. See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership. The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License. You may obtain a copy of the License at
# http://www.apache.org/licenses/LICENSE-2.0
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied. See the License for the
# specific language governing permissions and limitations
# under the License.
"""Keep upstream provenance separate from exact Mold production qualification."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse


def validate_autoscaler_production_qualification(document):
    qualification = document['features'].get('autoscaler_qualification')
    if qualification is None:
        return None
    component = document['components']['autoscaler']
    version = document['kubernetes_version']
    minor = '.'.join(version.split('.')[:2])
    if not isinstance(qualification, dict):
        raise ValueError('Mold AutoScaler qualification must be a record')
    if (qualification.get('status') != 'PASS' or qualification.get('support_level') != 'production'
            or qualification.get('product') != 'Mold'):
        raise ValueError('Mold AutoScaler production qualification requires production/PASS')
    if (qualification.get('kubernetes_version') != version
            or qualification.get('kubernetes_minor') != minor
            or component.get('kubernetes_minor') != minor
            or qualification.get('architecture') != document['architecture']
            or component.get('architecture') != document['architecture']):
        raise ValueError('Mold AutoScaler qualification version/architecture mismatch')
    for field in ('source_sha', 'binary_source_sha', 'image', 'api_signature', 'customization_files'):
        if not component.get(field) or qualification.get(field) != component[field]:
            raise ValueError('Mold AutoScaler qualification source/image/customization mismatch: ' + field)
    if (component['api_signature'] != 'HMAC-SHA256'
            or not re.fullmatch('[a-f0-9]{40}', component['source_sha'])
            or not re.fullmatch('[a-f0-9]{40}', component['binary_source_sha'])
            or not re.fullmatch(r'[^\s]+@sha256:[a-f0-9]{64}', component['image'])):
        raise ValueError('Mold AutoScaler qualification requires immutable SHA256 provenance')
    files = component['customization_files']
    if (not {'client.go', 'mold_worker_identity.go'}.issubset(files)
            or not all(isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)
                       for value in files.values())):
        raise ValueError('Mold AutoScaler qualification requires locked customization hashes')
    urls = qualification.get('evidence_urls')
    if not isinstance(urls, list) or not urls:
        raise ValueError('Mold AutoScaler qualification requires evidence URLs')
    for url in urls:
        parsed = urlparse(url) if isinstance(url, str) else None
        if (parsed is None or parsed.scheme != 'https' or not parsed.hostname
                or parsed.username or parsed.password):
            raise ValueError('Mold AutoScaler qualification requires public HTTPS evidence URLs')
    return qualification


def autoscaler_release_basis(document):
    qualification = validate_autoscaler_production_qualification(document)
    component = document['components']['autoscaler']
    if component['kubernetes_minor'] != '.'.join(document['kubernetes_version'].split('.')[:2]):
        raise ValueError('Kubernetes/AutoScaler minor mismatch')
    if component.get('baseline_status') == 'stable':
        return 'upstream-stable'
    if qualification:
        return 'mold-production-qualified'
    raise ValueError('official Release requires a stable baseline or exact Mold production qualification')


def validate_runtime_qualification(document):
    qualification = document['features'].get('runtime_qualification', {})
    if qualification.get('status') != 'PASS' or not qualification.get('evidence_urls'):
        raise ValueError('official Release requires documented node lifecycle runtime qualification')
    if (qualification.get('kubernetes_version') != document['kubernetes_version']
            or qualification.get('architecture') != document['architecture']):
        raise ValueError('runtime qualification version/architecture mismatch')
    for name in ('provider', 'autoscaler'):
        component = document['components'][name]
        lock = qualification.get('components', {}).get(name, {})
        for field in ('source_sha', 'image'):
            if lock.get(field) != component[field]:
                raise ValueError('runtime qualification component lock mismatch: ' + name + '/' + field)
        if component.get('sdk') and lock.get('sdk_source_sha') != component['sdk']['source_sha']:
            raise ValueError('runtime qualification SDK lock mismatch: ' + name)
    equivalence = qualification.get('provider_equivalence', {})
    if (qualification.get('method') != 'runtime-and-source-equivalence'
            or not re.fullmatch('[a-f0-9]{40}', equivalence.get('runtime_source_sha', ''))
            or not re.fullmatch('[a-f0-9]{40}', equivalence.get('runtime_sdk_source_sha', ''))):
        raise ValueError('runtime qualification requires documented Provider/SDK source equivalence')
    for url in qualification['evidence_urls']:
        parsed = urlparse(url) if isinstance(url, str) else None
        if (parsed is None or parsed.scheme != 'https' or not parsed.hostname
                or parsed.username or parsed.password):
            raise ValueError('runtime qualification requires public HTTPS evidence URLs')
    return qualification


# v1.0 publishes build metadata. Storage evidence belongs to the exact ISO
# candidate, so trial builds must work before any runtime verdict exists.
CSI_PIN = json.loads(Path(__file__).with_name('csi-v1.0.json').read_text())
CSI_138_PROFILE = {
    'path': 'csi-profile.json',
    'url': ('https://raw.githubusercontent.com/ablecloud-team/ablestack-kubernetes-csi/'
            '6266c758e7590e9e5593985ef51523c54e84cf61/deploy/profiles/v1.0-k8s138-amd64/profile.json'),
    'sha256': '8bdcb730d145b37f1f6af0dd2c3b29ff0c81b6d49f1eee18affd809665293eaa',
}


def csi_files(version):
    if not version.startswith('1.38.'):
        return CSI_PIN['files']
    return [dict(f, path='provenance/csi-v1.0-profile.json') if f['path'] == 'csi-profile.json' else f
            for f in CSI_PIN['files']] + [CSI_138_PROFILE]


def csi_release_lock(document, required=False):
    if not document['features'].get('csi'):
        if document.get('profile') == 'mold-cks-csi' or 'csi' in document['components']:
            raise ValueError('CSI profile mismatch')
        return None
    component = document['components']['csi']
    if component != CSI_PIN['component'] or document['profile'] != 'mold-cks-csi':
        raise ValueError('CSI component or OCI archive differs from the official release')
    version = document['kubernetes_version']
    files = document['files']
    for item in csi_files(version):
        path = item['path']
        if isinstance(files, list):
            if [f for f in files if f['path'] == path] != [item]:
                raise ValueError('CSI asset must come from the same release: ' + path)
        elif files.get(path) != item['sha256']:
            raise ValueError('CSI manifest checksum mismatch: ' + path)
    if not all(any(item.items() <= image.items() for image in document['images']) for item in CSI_PIN['images']):
        raise ValueError('CSI driver or sidecar digest mismatch')

    q = document['features'].get('csi_qualification', {})
    if (q.get('kubernetes_version') != version or q.get('architecture') != 'amd64'
            or document['architecture'] != 'amd64' or q.get('source_sha') != component['source_sha']
            or q.get('image') != component['image']):
        raise ValueError('CSI qualification version, source or image mismatch')
    if required or q.get('status') != 'PENDING':
        if q.get('status') != 'PASS' or not q.get('evidence_urls'):
            raise ValueError('CSI Release requires validated storage qualification')
        trial = q.get('minor_validation', {})
        if (q.get('release_blocker') or not isinstance(trial, dict)
                or trial.get('version') not in ('1.34.12', '1.35.12', '1.36.8', '1.37.1', '1.38.0')
                or trial['version'].rsplit('.', 1)[0] != version.rsplit('.', 1)[0]
                or trial.get('evidence') not in q['evidence_urls']
                or not all(trial.get(k) is True for k in ('expanded', 'snapshotRestored', 'automaticRetry'))):
            raise ValueError('CSI runtime evidence missing for minor snapshot restore, retry or expansion')
        for env, backends in {'31': ('gfs2', 'rbd'), '22': ('rbd',)}.items():
            for backend in backends:
                proof = q.get('environments', {}).get(env, {}).get(backend, {})
                if not all(proof.get(key) is True for key in (
                        'deleteReclaimed', 'retainedAfterPvcDeletion', 'workerReconnect')):
                    raise ValueError('CSI storage evidence missing for ' + env + '/' + backend)
        for env in ('31', '22'):
            evidence = q['environments'][env]
            if not all(evidence.get(key) is True for key in (
                    'europaOfferings', 'scaleUp', 'scaleDown', 'autoscalerRestart',
                    'sharedFSReconnect', 'csiRestart', 'freshInstall')):
                raise ValueError('incomplete ISO runtime validation for ' + env)
        if not all(re.fullmatch(r'https://github.com/ablecloud-team/ablestack-kubernetes-iso/issues/7#issuecomment-[0-9]+', url)
                   for url in q['evidence_urls']):
            raise ValueError('CSI runtime evidence must reference the ISO qualification')
    return dict(repository=component['artifact_repository'], tag=component['artifact_tag'],
                source_sha=component['source_sha'], image=component['image'], kubernetes_version=version)


def validate_csi_release_payload(recipe, root):
    lock = csi_release_lock(recipe)
    if lock is None:
        return None
    sums = {}
    for line in (root / 'provenance/csi-SHA256SUMS').read_text().splitlines():
        match = re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9._-]+)', line)
        if not match or match[2] in sums:
            raise ValueError('invalid or duplicate CSI Release checksum entry')
        sums[match[2]] = match[1]
    component = recipe['components']['csi']
    archive = component['archive']
    path = 'docker/' + lock['image'].split('@sha256:')[1] + '.tar'
    for item in csi_files(lock['kubernetes_version']) + [dict(archive, path=path)]:
        file = root / item['path']
        asset = item['url'].rsplit('/', 1)[1]
        if (not file.is_file() or ('size' in item and file.stat().st_size != item['size'])
                or hashlib.sha256(file.read_bytes()).hexdigest() != item['sha256']
                or (item != CSI_138_PROFILE and asset != 'SHA256SUMS' and sums.get(asset) != item['sha256'])):
            raise ValueError('CSI Release asset checksum mismatch: ' + asset)
    profile = json.loads((root / 'csi-profile.json').read_text())
    if lock['kubernetes_version'].startswith('1.38.'):
        original = json.loads((root / 'provenance/csi-v1.0-profile.json').read_text())
        if profile != dict(original, kubernetesMinors=['1.38'], qualification='iso-runtime-candidate'):
            raise ValueError('CSI 1.38 extension must preserve v1.0 payload')
    provenance = json.loads((root / 'provenance/csi.json').read_text())
    version = json.loads((root / 'provenance/csi-image-version.json').read_text())
    if not (profile.get('binarySource') == provenance.get('sourceSHA') == version.get('gitCommit') == lock['source_sha']
            and profile.get('driverImage') == provenance.get('driverImage') == lock['image']
            and profile.get('sourceRepository') == provenance.get('sourceRepository') == lock['repository']
            and profile.get('buildRun') == provenance.get('buildRun') == component['build_run']
            and profile.get('apiSignature') == provenance.get('apiSignature') == 'HmacSHA256'
            and profile.get('sdk') == provenance.get('sdk') == component['sdk']
            and version.get('platform') == provenance.get('architecture') == 'linux/amd64'
            and profile.get('driverVersion') == provenance.get('driverVersion') == version.get('driverVersion') == lock['tag']
            and lock['kubernetes_version'].rsplit('.', 1)[0] in profile['kubernetesMinors']
            and set(profile['images'].values()) == {i['reference'] for i in CSI_PIN['images']}):
        raise ValueError('CSI Release source, SDK, platform or image evidence mismatch')
    return lock
