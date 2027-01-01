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
import copy
import importlib.util
import hashlib
import json
from pathlib import Path
import sys
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from release_support import autoscaler_release_basis, validate_autoscaler_production_qualification, validate_runtime_qualification
from release_support import csi_release_lock, validate_csi_release_payload

spec = importlib.util.spec_from_file_location('iso_publish', HERE / 'publish.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class ProductionQualification(unittest.TestCase):
    def setUp(self):
        self.recipe = json.loads((HERE / 'recipes/kubernetes-1.37.1-amd64.json').read_text())

    def test_qualified_internal_build_preserves_development_provenance(self):
        self.assertEqual(autoscaler_release_basis(self.recipe), 'mold-production-qualified')
        self.assertEqual(self.recipe['components']['autoscaler']['baseline_status'], 'development-candidate')

    def test_stable_baseline_does_not_require_internal_override(self):
        r = json.loads((HERE / 'recipes/kubernetes-1.34.2-amd64.json').read_text())
        self.assertEqual(autoscaler_release_basis(r), 'upstream-stable')

    def test_development_baseline_without_qualification_is_rejected(self):
        del self.recipe['features']['autoscaler_qualification']
        with self.assertRaisesRegex(ValueError, 'stable baseline or exact Mold'):
            autoscaler_release_basis(self.recipe)

    def test_changed_build_or_platform_cannot_reuse_production_acceptance(self):
        changes = {'kubernetes_version':'1.37.2', 'kubernetes_minor':'1.36', 'architecture':'arm64',
                   'source_sha':'0'*40, 'binary_source_sha':'0'*40,
                   'image':'example.com/autoscaler@sha256:'+'0'*64,
                   'api_signature':'HMAC-SHA1', 'customization_files':{}}
        for field, value in changes.items():
            with self.subTest(field=field):
                r = copy.deepcopy(self.recipe)
                r['features']['autoscaler_qualification'][field] = value
                with self.assertRaises(ValueError):
                    validate_autoscaler_production_qualification(r)

    def test_changed_component_must_be_requalified(self):
        for field, value in {'source_sha':'0'*40, 'architecture':'arm64', 'image':'example.com/as@sha256:'+'0'*64,
                             'customization_files':{'client.go':'0'*64}}.items():
            with self.subTest(field=field):
                r = copy.deepcopy(self.recipe)
                r['components']['autoscaler'][field] = value
                with self.assertRaises(ValueError):
                    autoscaler_release_basis(r)

    def test_missing_failed_or_nonproduction_decision_is_rejected(self):
        for field, value in [('status','pending'), ('status','FAIL'), ('support_level','development'), ('product','Other'),
                             ('evidence_urls',[]), ('evidence_urls','https://example.com'),
                             ('evidence_urls',['http://example.com']),
                             ('evidence_urls',['https://user:password@example.com'])]:
            with self.subTest(field=field, value=value):
                r = copy.deepcopy(self.recipe)
                r['features']['autoscaler_qualification'][field] = value
                with self.assertRaises(ValueError):
                    autoscaler_release_basis(r)

    def test_csi_profile_uses_the_same_autoscaler_decision(self):
        csi = json.loads((HERE / 'recipes/kubernetes-1.37.1-mold-cks-csi-amd64.json').read_text())
        self.assertEqual(autoscaler_release_basis(csi), 'mold-production-qualified')
        self.assertEqual(csi['features']['autoscaler_qualification'], self.recipe['features']['autoscaler_qualification'])

    def assert_official_publish_still_rejects(self, manifest, message):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            name = 'kubernetes-v1.37.1-mold-cks-amd64-r1-12345678'
            (root / (name+'.iso')).write_bytes(b'fixture')
            (root / (name+'.manifest.json')).write_text(json.dumps(manifest))
            (root / (name+'.validation.json')).write_text(json.dumps({'status':'PASS','containerd_import':{'status':'PASS'}}))
            (root / (name+'.registration.json')).write_text(json.dumps({
                'release_eligible':True, 'source_repository':'ablecloud-team/ablestack-kubernetes-iso',
                'source_sha':'1'*40}))
            argv = ['publish.py','--directory',str(root),'--repository','ablecloud-team/ablestack-kubernetes-iso','--mode','official']
            with patch.object(sys,'argv',argv), patch.object(publisher,'run',return_value='1'*40), \
                 patch.object(publisher.subprocess,'run',side_effect=AssertionError('must not publish or mutate refs')):
                with self.assertRaisesRegex(ValueError,message):
                    publisher.main()

    def test_internal_autoscaler_acceptance_does_not_skip_lifecycle_gate(self):
        r = copy.deepcopy(self.recipe)
        r['features']['runtime_qualification'] = {'status':'pending', 'evidence_urls':[]}
        self.assert_official_publish_still_rejects(r,'node lifecycle runtime qualification')

    def test_internal_autoscaler_acceptance_does_not_skip_csi_gate(self):
        r = json.loads((HERE / 'recipes/kubernetes-1.37.1-mold-cks-csi-amd64.json').read_text())
        r['features']['runtime_qualification'] = {'status':'PASS','evidence_urls':['https://example.com/runtime']}
        r['features'].pop('csi_qualification')
        self.assert_official_publish_still_rejects(r,'CSI qualification version, source or image mismatch')

    def test_internal_autoscaler_acceptance_does_not_skip_component_or_sdk_promotion(self):
        r = copy.deepcopy(self.recipe)
        r['components']['provider']['sdk']['candidate_module'] = 'github.com/dhslove/ablestack-mold-go/v2'
        self.assert_official_publish_still_rejects(r,'promoted Upstream component sources and SDK')

    def test_official_csi_release_checks_sdk_source_from_profile(self):
        recipe = json.loads((HERE / 'recipes/kubernetes-1.37.1-mold-cks-csi-amd64.json').read_text())
        components = recipe['components']

        def api(path):
            if '/compare/' in path:
                return {'behind_by': 0, 'total_commits': 0, 'files': []}
            if '/releases/tags/' in path:
                return {'draft': False, 'prerelease': False}
            if '/commits/' in path:
                tag = path.rsplit('/', 1)[-1]
                if '/ablestack-mold-go/' in path:
                    sdk = components['csi']['sdk']
                    self.assertEqual(tag, sdk['version'])
                    return {'sha': sdk['source']}
                return {'sha': next(c['source_sha'] for c in components.values() if c['artifact_tag'] == tag)}
            return {'default_branch': 'main'}

        with patch.object(publisher, 'api', side_effect=api):
            publisher.verify_official_components(recipe)
            recipe['components']['provider']['sdk']['source_sha'] = '0' * 40
            with self.assertRaisesRegex(ValueError, 'official SDK tag source mismatch'):
                publisher.verify_official_components(recipe)

    def test_all_csi_recipes_match_release(self):
        bases = sorted((HERE / 'recipes').glob('kubernetes-*[0-9]-amd64.json'))
        self.assertGreaterEqual(len(bases), 9)
        for base in bases:
            recipe = json.loads(base.with_name(base.name.replace('-amd64', '-mold-cks-csi-amd64')).read_text())
            with self.subTest(base=base.name):
                lock = csi_release_lock(recipe)
                self.assertEqual(lock['tag'], 'v1.0')
                self.assertEqual(lock['kubernetes_version'], json.loads(base.read_text())['kubernetes_version'])
                self.assertEqual(lock['source_sha'], '30b4e17d679a7cef712958c31301eab47e7e72ab')

    def test_csi_rejects_stale_image_missing_file_wrong_evidence_and_corrupt_hash(self):
        recipe = json.loads((HERE / 'recipes/kubernetes-1.37.1-mold-cks-csi-amd64.json').read_text())
        for key in ('source_sha', 'image', 'artifact_tag', 'build_run'):
            changed = copy.deepcopy(recipe)
            changed['components']['csi'][key] = 'stale'
            with self.assertRaises(ValueError):
                csi_release_lock(changed)
        for key in ('sha256', 'size', 'url'):
            changed = copy.deepcopy(recipe)
            changed['components']['csi']['archive'][key] = 'invalid'
            with self.assertRaises(ValueError):
                csi_release_lock(changed)
            changed = copy.deepcopy(recipe)
            changed['files'][-1][key] = 'invalid'
            with self.assertRaises(ValueError):
                csi_release_lock(changed)
        for key in ('files', 'images'):
            changed = copy.deepcopy(recipe)
            changed[key].pop()
            with self.assertRaises(ValueError):
                csi_release_lock(changed)

    def test_csi_notes_describe_verified_scope_only(self):
        for version in ('1.34.2', '1.37.1', '1.38.0'):
            registration = dict(name='test', kubernetesversion=version)
            proof = dict(status='PENDING', evidence_urls=['https://example.org/validation'])
            manifest = dict(features=dict(csi=True, csi_qualification=proof))
            self.assertNotIn('워커 2 → 3', publisher.registration_usage_notes(registration, manifest))
            proof['status'] = 'PASS'
            notes = publisher.registration_usage_notes(registration, manifest)
            self.assertIn(proof['evidence_urls'][0], notes)
            self.assertIn('워커 2 → 3', notes)
            self.assertEqual('NVMe/TCP 동시 사용' in notes, version != '1.34.2')
            manifest['features']['csi'] = False
            self.assertNotIn(proof['evidence_urls'][0], publisher.registration_usage_notes(registration, manifest))

    def test_csi_138_requires_both_original_and_extension(self):
        recipe = json.loads((HERE / 'recipes/kubernetes-1.38.0-mold-cks-csi-amd64.json').read_text())
        csi_release_lock(recipe)
        for path in ('provenance/csi-v1.0-profile.json', 'csi-profile.json'):
            for mutation in ('remove', 'duplicate', 'corrupt'):
                with self.subTest(path=path, mutation=mutation):
                    changed = copy.deepcopy(recipe)
                    files = changed['files']
                    entry = next(item for item in files if item['path'] == path)
                    if mutation == 'remove':
                        files.remove(entry)
                    elif mutation == 'duplicate':
                        files.append(entry.copy())
                    else:
                        entry['sha256'] = '0' * 64
                    with self.assertRaisesRegex(ValueError, 'CSI asset'):
                        csi_release_lock(changed)

    def test_trial_cannot_publish_without_exact_storage_results(self):
        recipe = json.loads((HERE / 'recipes/kubernetes-1.37.1-mold-cks-csi-amd64.json').read_text())
        q = recipe['features']['csi_qualification']
        q.update(status='PENDING', evidence_urls=[], environments={})
        csi_release_lock(recipe)
        with self.assertRaises(ValueError):
            csi_release_lock(recipe, required=True)
        q.update(status='PASS', evidence_urls=['https://github.com/ablecloud-team/ablestack-kubernetes-iso/issues/7#issuecomment-123'])
        q['minor_validation']['evidence'] = q['evidence_urls'][0]
        result = dict(workerReconnect=True, deleteReclaimed=True, retainedAfterPvcDeletion=True)
        q['environments'] = {'31': {'rbd': result, 'gfs2': result}, '22': {'rbd': result}}
        for env in q['environments'].values():
            env.update(europaOfferings=True, scaleUp=True, scaleDown=True, autoscalerRestart=True,
                       sharedFSReconnect=True, csiRestart=True, freshInstall=True)
        csi_release_lock(recipe, required=True)
        for field, bad in [('version', '1.38.0'), ('expanded', False), ('snapshotRestored', False),
                           ('automaticRetry', False), ('evidence', '')]:
            changed = copy.deepcopy(recipe)
            changed['features']['csi_qualification']['minor_validation'][field] = bad
            with self.assertRaisesRegex(ValueError, 'CSI runtime evidence'):
                csi_release_lock(changed, required=True)
        for key in ('scaleUp', 'scaleDown', 'autoscalerRestart', 'europaOfferings'):
            changed = copy.deepcopy(recipe)
            changed['features']['csi_qualification']['environments']['22'][key] = False
            with self.assertRaises(ValueError):
                csi_release_lock(changed, required=True)
        for env, backend in [('31', 'gfs2'), ('31', 'rbd'), ('22', 'rbd')]:
            changed = copy.deepcopy(recipe)
            del changed['features']['csi_qualification']['environments'][env][backend]
            with self.assertRaises(ValueError):
                csi_release_lock(changed, required=True)
        changed = copy.deepcopy(recipe)
        changed['features']['csi_qualification']['evidence_urls'] = [
            'https://github.com/ablecloud-team/ablestack-kubernetes-iso/issues/192#issuecomment-123']
        with self.assertRaisesRegex(ValueError, 'CSI runtime evidence'):
            csi_release_lock(changed, required=True)
        q['kubernetes_version'] = '1.37.2'
        with self.assertRaises(ValueError):
            csi_release_lock(recipe)

    def test_runtime_promotion_is_bound_to_version_components_and_sdk(self):
        validate_runtime_qualification(self.recipe)
        for name, field in [('provider','source_sha'), ('provider','image'), ('autoscaler','image')]:
            r = copy.deepcopy(self.recipe)
            r['features']['runtime_qualification']['components'][name][field] = 'stale'
            with self.assertRaisesRegex(ValueError,'component lock mismatch'):
                validate_runtime_qualification(r)
        r = copy.deepcopy(self.recipe)
        r['features']['runtime_qualification']['kubernetes_version'] = '1.37.2'
        with self.assertRaisesRegex(ValueError,'version/architecture'):
            validate_runtime_qualification(r)
        r = copy.deepcopy(self.recipe)
        r['components']['provider']['sdk']['source_sha'] = '0'*40
        with self.assertRaisesRegex(ValueError,'SDK lock mismatch'):
            validate_runtime_qualification(r)

    def test_multiple_version_tags_at_one_source_are_allowed_exactly(self):
        with tempfile.TemporaryDirectory() as temporary:
            subprocess.run(['git','init','--quiet',temporary],check=True)
            previous=os.getcwd()
            try:
                os.chdir(temporary)
                subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.com','commit','--allow-empty','-m','fixture','--quiet'],check=True)
                source=publisher.run(['git','rev-parse','HEAD'])
                for tag in ['k8s-v1.34.2-mold-cks-amd64-r1-'+source[:8], 'k8s-v1.37.1-mold-cks-amd64-r1-'+source[:8]]:
                    subprocess.run(['git','tag',tag],check=True)
                    publisher.verify_immutable_tag(source,tag)
                with self.assertRaisesRegex(ValueError,'immutable tag mismatch'):
                    publisher.verify_immutable_tag('0'*40,tag)
            finally:
                os.chdir(previous)


if __name__ == '__main__':
    unittest.main()
