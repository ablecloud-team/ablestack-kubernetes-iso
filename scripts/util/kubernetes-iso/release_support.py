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


CSI_RELEASE_ASSETS = {
    'manifest.yaml': 'manifest.yaml',
    'snapshot-crds.yaml': 'snapshot-crds.yaml',
    'csi-profile.json': 'profile.json',
    'provenance/csi-SHA256SUMS': 'SHA256SUMS',
    'provenance/csi.json': 'provenance.json',
    'provenance/csi-image-version.json': 'image-version.json',
    'provenance/csi-rwo-qualification.json': 'rwo-qualification-192.json',
}


def csi_release_lock(document, required=False):
    if not document['features'].get('csi'):
        return None

    component = document['components']['csi']
    repository = component.get('artifact_repository')
    tag = component.get('artifact_tag')
    if not tag:
        if required or component.get('archive'):
            raise ValueError('CSI Release requires a validated storage qualification and release asset lock')
        return None

    qualification = document['features'].get('csi_qualification', {})
    version = document['kubernetes_version']
    if (qualification.get('status') != 'PASS'
            or qualification.get('kubernetes_version') != version
            or qualification.get('architecture') != 'amd64'
            or component.get('architecture') != 'amd64'
            or qualification.get('source_sha') != component['source_sha']
            or qualification.get('image') != component['image']
            or not qualification.get('evidence_urls')):
        raise ValueError('CSI Release requires matching version, amd64 image and storage qualification')
    if (repository != component['source_repository']
            or not re.fullmatch(r'(ablecloud-team|dhslove)/ablestack-kubernetes-csi', repository or '')
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', tag)
            or tag in ('main', 'master', 'latest')
            or component.get('sdk', {}).get('module') != 'github.com/ablecloud-team/ablestack-mold-go/v2'
            or 'candidate_module' in component['sdk']):
        raise ValueError('CSI Release requires a fixed release tag and official SDK')

    prefix = f'https://github.com/{repository}/releases/download/{tag}/'
    if 'archive' in component:
        archive = component['archive']
        if (not isinstance(archive, dict) or archive.get('url') != prefix + 'csi-image.oci.tar'
                or not re.fullmatch(r'[a-f0-9]{64}', archive.get('sha256', ''))):
            raise ValueError('CSI OCI archive must come from the same release with a locked checksum')
    if isinstance(document.get('files'), list):
        files = {item['path']: item for item in document['files']}
        for path, asset in CSI_RELEASE_ASSETS.items():
            if files.get(path, {}).get('url') != prefix + asset:
                raise ValueError('CSI asset must come from the same release: ' + path)

    return {
        'repository': repository, 'tag': tag, 'source_sha': component['source_sha'],
        'image': component['image'], 'kubernetes_version': version,
    }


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
    for path, asset in CSI_RELEASE_ASSETS.items():
        if asset != 'SHA256SUMS' and hashlib.sha256((root / path).read_bytes()).hexdigest() != sums.get(asset):
            raise ValueError('CSI Release asset checksum mismatch: ' + asset)

    component = recipe['components']['csi']
    archive = component.get('archive')
    if archive:
        path = root / 'docker' / (lock['image'].split('@sha256:')[1] + '.tar')
        expected = archive['sha256']
        if (sums.get('csi-image.oci.tar') != expected or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != expected):
            raise ValueError('CSI Release OCI archive checksum mismatch')

    profile = json.loads((root / 'csi-profile.json').read_text())
    provenance = json.loads((root / 'provenance/csi.json').read_text())
    version = json.loads((root / 'provenance/csi-image-version.json').read_text())
    proof = json.loads((root / 'provenance/csi-rwo-qualification.json').read_text())
    if not (profile.get('binarySource') == provenance.get('sourceSHA') == version.get('gitCommit')
            == proof.get('source') == lock['source_sha']
            and profile.get('driverImage') == provenance.get('driverImage') == lock['image']
            and profile.get('sourceRepository') == provenance.get('sourceRepository') == lock['repository']
            and profile.get('buildRun') == provenance.get('buildRun') == proof.get('buildRun') == component['build_run']
            and profile.get('apiSignature') == provenance.get('apiSignature') == 'HmacSHA256'
            and profile.get('sdk') == provenance.get('sdk') == component['sdk']
            and version.get('platform') == provenance.get('architecture') == 'linux/amd64'):
        raise ValueError('CSI Release source, SDK, platform or image evidence mismatch')

    images = profile.get('images', {})
    backends = proof.get('backends', {})
    required_images = {item['reference'] for item in recipe['images']}
    if (proof.get('kubernetesVersion') != 'v' + lock['kubernetes_version']
            or proof.get('driverVersion') != version
            or images != proof.get('images') or len(set(images.values())) != 8
            or lock['image'] not in images.values() or not set(images.values()).issubset(required_images)
            or profile.get('files') != proof.get('files')
            or set(backends) != {'gfs2', 'rbd'}
            or not all(backend.get('deleteReclaimed') is True and backend.get('retainedAfterPvcDeletion') is True
                       for backend in backends.values())):
        raise ValueError('CSI Release image lock or GFS2/RBD runtime qualification mismatch')

    return lock
