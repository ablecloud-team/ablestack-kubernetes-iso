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
"""Build a version-locked Mold CKS payload without changing host container services."""
import argparse
import datetime
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.parse

import yaml

from release_support import validate_autoscaler_production_qualification
from release_support import csi_release_lock
from validate import amd64_image_manifest

HERE = Path(__file__).resolve().parent
MAX_ISO_BYTES = 2 * 1024**3


def run(args, **kwargs):
    return subprocess.check_output([str(x) for x in args], text=True, **kwargs).strip()


def registry(args):
    for attempt in range(4):
        try:
            return subprocess.check_output(args)
        except subprocess.CalledProcessError:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def safe_path(value):
    p = PurePosixPath(value)
    if p.is_absolute() or not p.parts or '..' in p.parts or '\\' in value:
        raise ValueError('unsafe payload path: ' + value)
    return str(p)


def check_recipe(recipe):
    if recipe.get('schema') != 1 or recipe.get('architecture') != 'amd64':
        raise ValueError('only schema 1 and validated amd64 recipes are supported')
    if not re.fullmatch(r'1\.(34|35|36|37|38)\.\d+', recipe['kubernetes_version']):
        raise ValueError('supported Kubernetes minor must match the pinned AutoScaler minor')
    if not re.fullmatch(r'[a-z0-9-]+', recipe['profile']):
        raise ValueError('invalid profile')
    required = {'k8s/kubeadm', 'k8s/kubelet', 'k8s/kubectl', 'network.yaml', 'headlamp.yaml', 'provider.yaml', 'autoscaler.yaml', 'cni/cni-plugins-amd64.tgz', 'cri-tools/crictl-linux-amd64.tar.gz', 'etcd/etcd-linux-amd64.tar.gz'}
    if recipe['features'].get('csi'):
        required.update({'manifest.yaml', 'snapshot-crds.yaml', 'csi-profile.json'})
        if recipe['profile'] != 'mold-cks-csi' or 'csi' not in recipe['components']:
            raise ValueError('CSI payload requires the explicit optional profile and internal component')
    elif recipe['profile'] == 'mold-cks-csi' or 'csi' in recipe['components']:
        raise ValueError('basic profile cannot claim CSI component support')
    paths = [safe_path(f['path']) for f in recipe['files']]
    if len(paths) != len(set(paths)) or not required.issubset(paths):
        raise ValueError('duplicate paths or mandatory payload missing')
    for f in recipe['files']:
        url = urllib.parse.urlparse(f['url'])
        if url.scheme != 'https' or url.username or url.password or url.query or url.fragment:
            raise ValueError('source must be a public HTTPS URL without credentials')
        if any(x in url.path.split('/') for x in ('main', 'master', 'latest', 'latest_release')):
            raise ValueError('mutable source reference is forbidden')
        if not re.fullmatch('[a-f0-9]{64}', f['sha256']):
            raise ValueError('missing locked SHA256')
    refs = [x['reference'] for x in recipe['images']]
    for x in recipe['images']:
        if not re.fullmatch(r'[^\s]+@sha256:[a-f0-9]{64}', x['reference']):
            raise ValueError('image digest is required')
    if len(refs) != len(set(refs)):
        raise ValueError('duplicate image')
    for component in ('provider', 'autoscaler') + (('csi',) if recipe['features'].get('csi') else ()):
        c = recipe['components'][component]
        if c['api_signature'] != 'HMAC-SHA256' or c['image'] not in refs or not re.fullmatch('[a-f0-9]{40}', c['source_sha']):
            raise ValueError('unapproved Mold component or missing provenance')
    files_by_path = {f['path']: f for f in recipe['files']}
    for name in ('provider', 'autoscaler'):
        component = recipe['components'][name]
        manifest = files_by_path[name + '.yaml']
        expected_manifest = 'https://raw.githubusercontent.com/' + component['source_repository'] + '/' + component['manifest_sha'] + '/' + component['manifest_path']
        if component['manifest_sha'] != component['source_sha'] or manifest['url'] != expected_manifest:
            raise ValueError('component manifest source lock mismatch: ' + name)
        for suffix in ('.json', '-go-modules.txt'):
            source = files_by_path.get('provenance/' + name + suffix)
            if not source:
                raise ValueError('component provenance payload missing: ' + name)
            tag = urllib.parse.urlparse(source['url']).path.split('/releases/download/')
            if len(tag) != 2:
                raise ValueError('component provenance must use an immutable release asset: ' + name)
            release_tag = tag[1].split('/')[0]
            if component.get('artifact_tag') and (release_tag != component['artifact_tag'] or tag[0] != '/' + component.get('artifact_repository', '') or urllib.parse.urlparse(source['url']).hostname != 'github.com'):
                raise ValueError('component release provenance source lock mismatch: ' + name)
            if release_tag.startswith('mold-test-'):
                expected_tag = 'mold-test-' + component['source_sha'][:12]
                if name == 'autoscaler':
                    expected_tag += '-k8s' + component['kubernetes_minor']
                if release_tag != expected_tag:
                    raise ValueError('component candidate provenance source lock mismatch: ' + name)
    if recipe['features'].get('provider_ownership_v1') and 'ownership-v1' not in recipe['components']['provider'].get('features', []):
        raise ValueError('Provider ownership marker requires verified component support')
    minor='.'.join(recipe['kubernetes_version'].split('.')[:2])
    if recipe['components']['autoscaler'].get('kubernetes_minor','1.34') != minor:
        raise ValueError('Kubernetes/AutoScaler minor mismatch')
    identity = recipe['components']['autoscaler'].get('customization_files', {}).get('mold_worker_identity.go', '')
    if not re.fullmatch('[a-f0-9]{64}', identity):
        raise ValueError('AutoScaler worker identity customization provenance is required')
    sdk = recipe['components']['provider']['sdk']
    if not sdk['version'] or not re.fullmatch('[a-f0-9]{40}', sdk['source_sha']):
        raise ValueError('Provider SDK provenance is required')
    auto = recipe['components']['autoscaler']
    if minor == '1.38':
        archive = auto.get('archive', {})
        prefix = 'https://github.com/' + auto['artifact_repository'] + '/releases/download/' + auto['artifact_tag']
        if (archive.get('url') != prefix + '/image-amd64.oci.tar'
                or not re.fullmatch('[a-f0-9]{64}', archive.get('sha256', ''))):
            raise ValueError('missing locked AutoScaler archive')
    validate_autoscaler_production_qualification(recipe)
    csi_release_lock(recipe)


def download(file, target, cache):
    digest = file['sha256']
    cached = cache / digest
    if not cached.exists():
        partial = cache / (digest + '.part-' + str(os.getpid()))
        try:
            run(['curl', '--fail', '--location', '--retry', '3', '--retry-all-errors', '--http1.1', '--connect-timeout', '30', '--max-time', '300', '--silent', '--show-error', '--proto', '=https', '--proto-redir', '=https', file['url'], '--output', partial])
            if sha256(partial) != digest:
                raise ValueError('download checksum mismatch: ' + file['path'])
            partial.replace(cached)
        finally:
            partial.unlink(missing_ok=True)
    if sha256(cached) != digest:
        raise ValueError('cached source checksum mismatch: ' + file['path'])
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cached, target)


def copy_docker_manifest(reference, raw, archive, alias):
    """Wrap Docker V2 manifest bytes without changing the upstream image digest."""
    manifest = json.loads(raw)
    digest = reference.split('@sha256:')[1]
    with tempfile.TemporaryDirectory(prefix='mold-docker-image-') as temporary:
        source = Path(temporary)
        registry(['skopeo', 'copy', '--preserve-digests', 'docker://' + reference, 'dir:' + temporary])
        if (source / 'manifest.json').read_bytes() != raw:
            raise ValueError('Docker source manifest changed during copy')
        with tarfile.open(archive, 'w') as output:
            def add_bytes(name, data):
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                output.addfile(entry, io.BytesIO(data))

            descriptor = {'mediaType': manifest['mediaType'], 'digest': 'sha256:' + digest, 'size': len(raw),
                          'annotations': {'org.opencontainers.image.ref.name': alias}}
            add_bytes('index.json', json.dumps({'schemaVersion': 2, 'manifests': [descriptor]}).encode())
            add_bytes('oci-layout', b'{"imageLayoutVersion":"1.0.0"}')
            add_bytes('blobs/sha256/' + digest, raw)
            members = {entry['digest']: entry for entry in [manifest['config'], *manifest['layers']]}
            for ref, member in members.items():
                if not re.fullmatch(r'sha256:[a-f0-9]{64}', ref):
                    raise ValueError('invalid Docker blob digest')
                hex_digest = ref.split(':')[1]
                path = source / hex_digest
                entry = tarfile.TarInfo('blobs/sha256/' + hex_digest)
                entry.size = path.stat().st_size
                if entry.size != member['size'] or sha256(path) != hex_digest:
                    raise ValueError('Docker blob does not match the upstream manifest')
                with path.open('rb') as data:
                    output.addfile(entry, data)


def inspect_locked_archive(archive, digest):
    with tarfile.open(archive, 'r:') as package:
        descriptor, = json.load(package.extractfile('index.json'))['manifests']
        if descriptor['digest'] != 'sha256:' + digest:
            raise ValueError('image source manifest digest mismatch')

        def blob(reference):
            if not re.fullmatch(r'sha256:[a-f0-9]{64}', reference):
                raise ValueError('invalid OCI blob reference')
            digest = reference.split(':')[1]
            member = package.getmember('blobs/sha256/' + digest)
            if not member.isfile():
                raise ValueError('invalid OCI blob entry')
            contents = package.extractfile(member).read()
            if hashlib.sha256(contents).hexdigest() != digest:
                raise ValueError('corrupt OCI blob')
            return contents

        manifest = amd64_image_manifest(descriptor, blob)
        config = json.loads(blob(manifest['config']['digest']))
        return {
            'Architecture': config['architecture'], 'Os': config['os'],
            'Labels': config.get('config', {}).get('Labels', {}),
        }


def rewrite_images(node, replacements):
    if isinstance(node, dict):
        for key, value in list(node.items()):
            if key == 'image' and isinstance(value, str):
                if value not in replacements:
                    raise ValueError('unlocked manifest image: ' + value)
                node[key] = replacements[value]
                node['imagePullPolicy'] = 'IfNotPresent'
            else:
                rewrite_images(value, replacements)
    elif isinstance(node, list):
        for value in node:
            rewrite_images(value, replacements)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recipe', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--cache', type=Path, default=Path(os.environ.get('XDG_CACHE_HOME', str(Path.home() / '.cache'))) / 'mold-kubernetes-iso')
    parser.add_argument('--development', action='store_true', help='allow dirty source; never eligible for Release')
    args = parser.parse_args()
    recipe_bytes = args.recipe.read_bytes()
    recipe = json.loads(recipe_bytes)
    check_recipe(recipe)
    if not re.fullmatch(r'r[1-9][0-9]*', args.revision):
        raise ValueError('revision must be r1, r2, ...')
    source = run(['git', 'rev-parse', 'HEAD'], cwd=HERE)
    dirty = bool(run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=HERE))
    if dirty and not args.development:
        raise ValueError('Release build requires committed source; use --development for local preflight')
    for command in ('curl', 'skopeo', 'xorriso', 'cosign', 'go', 'containerd', 'ctr'):
        if not shutil.which(command):
            raise ValueError('missing build tool: ' + command)
    args.cache.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    version = recipe['kubernetes_version']
    name = f"kubernetes-v{version}-{recipe['profile']}-amd64-{args.revision}-{source[:8]}" + ('-local' if args.development else '')
    iso = args.output / (name + '.iso')
    if iso.exists():
        raise ValueError('immutable output already exists: ' + str(iso))
    with tempfile.TemporaryDirectory(prefix='mold-iso-') as temporary:
        payload = Path(temporary) / 'payload'
        payload.mkdir()
        replacements = {x['original']: x['reference'] for x in recipe['images']}
        for file in recipe['files']:
            target = payload / safe_path(file['path'])
            download(file, target, args.cache)
            if target.suffix == '.yaml':
                docs = list(yaml.safe_load_all(target.read_text()))
                # CSI profile JSON binds these exact source bytes. Its manifests
                # already contain locked digests; preserve their checksum contract.
                if not (recipe['features'].get('csi') and file['path'] in ('manifest.yaml', 'snapshot-crds.yaml')):
                    rewrite_images(docs, replacements)
                    target.write_text(yaml.safe_dump_all(docs, sort_keys=False))
            if file['path'] in ('k8s/kubeadm', 'k8s/kubelet', 'k8s/kubectl'):
                target.chmod(0o755)
        if recipe['features'].get('provider_ownership_v1'):
            provider = recipe['components']['provider']
            provenance = json.loads((payload / 'provenance/provider.json').read_text())
            if provenance.get('source_sha') != provider['source_sha'] or provenance.get('image') != provider['image'] or 'ownership-v1' not in provenance.get('features', []):
                raise ValueError('Provider ownership provenance mismatch')
            marker = {'schemaVersion': 1, 'providerSource': provider['source_sha'], 'providerImage': provider['image'], 'sdkSource': provider['sdk']['source_sha']}
            (payload / 'provider-ownership-v1.json').write_text(json.dumps(marker, sort_keys=True) + '\n')
        for binary_name in ('kubeadm', 'kubelet', 'kubectl'):
            run(['cosign', 'verify-blob', '--certificate', payload / ('k8s/' + binary_name + '.cert'), '--signature', payload / ('k8s/' + binary_name + '.sig'), '--certificate-identity', 'krel-staging@k8s-releng-prod.iam.gserviceaccount.com', '--certificate-oidc-issuer', 'https://accounts.google.com', payload / ('k8s/' + binary_name)])
        core = run([payload / 'k8s/kubeadm', 'config', 'images', 'list', '--kubernetes-version=v' + version]).splitlines()
        if set(core) != set(recipe['core_images']):
            raise ValueError('locked core images differ from exact kubeadm version')
        image_dir = payload / 'docker'
        image_dir.mkdir()
        images = []
        for image in recipe['images']:
            reference = image['reference']
            digest = reference.split('@sha256:')[1]
            print('Including ' + reference, flush=True)
            archive = image_dir / (digest + '.tar')
            component = next((c for c in recipe['components'].values() if c.get('image') == reference), None)
            locked_archive = component and component.get('archive')
            if locked_archive:
                download(dict(locked_archive, path=component['binary'] + '.oci.tar'), archive, args.cache)
                info = inspect_locked_archive(archive, digest)
            else:
                source_image = 'docker://' + reference
                raw = registry(['skopeo', 'inspect', '--retry-times', '3', '--raw', source_image])
                if hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError('image source manifest digest mismatch')
                info = json.loads(registry(['skopeo', 'inspect', '--no-tags', '--retry-times', '3', source_image]))
            if info['Architecture'] != 'amd64' or info['Os'] != 'linux':
                raise ValueError('wrong image architecture: ' + reference)
            if component and (info.get('Labels', {}).get('org.opencontainers.image.revision') != component['source_sha'] or info.get('Labels', {}).get('io.ablestack.api-signature') != 'HMAC-SHA256'):
                raise ValueError('component image/source/signature provenance mismatch')
            if not locked_archive:
                is_index = 'manifests' in json.loads(raw)
                archive_suffix = '.oci-index.tar' if is_index else '.oci.tar'
                cached = args.cache / (digest + archive_suffix)
                if not cached.exists():
                    partial = args.cache / (cached.name + '.part-' + str(os.getpid()))
                    alias = image.get('import_alias', image['original'])
                    try:
                        if json.loads(raw).get('mediaType') == 'application/vnd.docker.distribution.manifest.v2+json':
                            copy_docker_manifest(reference, raw, partial, alias)
                        else:
                            copy_options = ['--all'] if is_index else []
                            registry(['skopeo', 'copy', '--preserve-digests', *copy_options, 'docker://' + reference,
                                      'oci-archive:' + str(partial) + ':' + alias])
                        partial.replace(cached)
                    finally:
                        partial.unlink(missing_ok=True)
                shutil.copyfile(cached, archive)
            images.append(dict(image, path=str(archive.relative_to(payload)), sha256=sha256(archive)))
        (payload / 'docker/images.list').write_text(''.join(Path(x['path']).name+' '+x['reference'].split('@')[0]+'\n' for x in images))
        (payload / 'kubelet.service').write_text('[Unit]\nDescription=kubelet: Kubernetes Node Agent\nDocumentation=https://kubernetes.io/docs/\nWants=network-online.target\nAfter=network-online.target\n\n[Service]\nExecStart=/opt/bin/kubelet\nRestart=always\nStartLimitInterval=0\nRestartSec=10\n\n[Install]\nWantedBy=multi-user.target\n')
        (payload / '10-kubeadm.conf').write_text('[Service]\nEnvironment="KUBELET_KUBECONFIG_ARGS=--bootstrap-kubeconfig=/etc/kubernetes/bootstrap-kubelet.conf --kubeconfig=/etc/kubernetes/kubelet.conf"\nEnvironment="KUBELET_CONFIG_ARGS=--config=/var/lib/kubelet/config.yaml"\nEnvironmentFile=-/var/lib/kubelet/kubeadm-flags.env\nEnvironmentFile=-/etc/default/kubelet\nExecStart=\nExecStart=/opt/bin/kubelet $KUBELET_KUBECONFIG_ARGS $KUBELET_CONFIG_ARGS $KUBELET_KUBEADM_ARGS $KUBELET_EXTRA_ARGS\n')
        files = {str(p.relative_to(payload)): sha256(p) for p in sorted(payload.rglob('*')) if p.is_file()}
        manifest = dict(schema=1, kubernetes_version=version, architecture='amd64', profile=recipe['profile'], revision=args.revision, source_sha=source, source_repository=os.environ.get('GITHUB_REPOSITORY', 'dhslove/ablestack-kubernetes-iso'), development=args.development, recipe_sha256=hashlib.sha256(recipe_bytes).hexdigest(), components=recipe['components'], features=recipe['features'], images=images, files=files)
        (payload / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        bom = {'bomFormat':'CycloneDX', 'specVersion':'1.6', 'version':1, 'components':[]}
        for file in recipe['files']:
            bom['components'].append({'type':'file', 'name':file['path'], **({'version':file['version']} if file.get('version') else {}), 'hashes':[{'alg':'SHA-256','content':files[file['path']]}], 'externalReferences':[{'type':'distribution','url':file['url']}]})
        for image in images:
            bom['components'].append({'type':'container', 'name':image['original'], 'version':image['reference'].split('@')[1], 'hashes':[{'alg':'SHA-256','content':image['reference'].split(':')[-1]}]})
        (payload / 'sbom.cdx.json').write_text(json.dumps(bom, indent=2) + '\n')
        checksums = ''.join(sha256(p) + '  ' + str(p.relative_to(payload)) + '\n' for p in sorted(payload.rglob('*')) if p.is_file())
        (payload / 'SHA256SUMS').write_text(checksums)
        epoch = run(['git', 'show', '-s', '--format=%ct', source], cwd=HERE)
        for p in payload.rglob('*'):
            os.utime(p, (int(epoch), int(epoch)))
        os.utime(payload, (int(epoch), int(epoch)))
        stamp = datetime.datetime.fromtimestamp(int(epoch), datetime.timezone.utc).strftime('%Y%m%d%H%M%S') + '00'
        run(['xorriso', '-as', 'mkisofs', '--modification-date=' + stamp, '--set_all_file_dates', stamp, '-quiet', '-V', 'CDROM', '-uid', '0', '-gid', '0', '-J', '-R', '-iso-level', '3', '-o', iso, payload], env=dict(os.environ, TZ='UTC'))
        if iso.stat().st_size >= MAX_ISO_BYTES:
            iso.unlink()
            raise ValueError('ISO exceeds GitHub Release 2 GiB asset limit')
        shutil.copyfile(payload / 'manifest.json', args.output / (name + '.manifest.json'))
        shutil.copyfile(payload / 'sbom.cdx.json', args.output / (name + '.sbom.cdx.json'))
    # A separate reader extracts the completed ISO and does not use the staging directory.
    run(['python3', HERE / 'validate.py', '--iso', iso, '--recipe', args.recipe, '--report', args.output / (name + '.validation.json')])
    report_path=args.output / (name + '.validation.json')
    report=json.loads(report_path.read_text())
    report['source_repository']=os.environ.get('GITHUB_REPOSITORY', 'dhslove/ablestack-kubernetes-iso')
    report['build_run']='https://github.com/'+os.environ['GITHUB_REPOSITORY']+'/actions/runs/'+os.environ['GITHUB_RUN_ID'] if os.environ.get('GITHUB_RUN_ID') else 'local'
    report_path.write_text(json.dumps(report,indent=2)+'\n')
    digest = sha256(iso)
    (args.output / (name + '.sha256')).write_text(digest + '  ' + iso.name + '\n')
    (args.output / (name + '.registration.json')).write_text(json.dumps({'name':name, 'kubernetesversion':version, 'arch':'x86_64', 'checksum':'{SHA-256}' + digest, 'filename':iso.name, 'mincpunumber':2, 'minmemory':2048, 'minimum_resources_basis':'Mold supported-version API minimum; cluster node offerings require separate sizing', 'download_url':None, 'source_repository':os.environ.get('GITHUB_REPOSITORY', 'dhslove/ablestack-kubernetes-iso'), 'source_sha':source, 'release_eligible':not args.development}, indent=2)+'\n')
    print(json.dumps({'iso':str(iso), 'bytes':iso.stat().st_size, 'sha256':digest, 'source_sha':source}))


if __name__ == '__main__':
    main()
