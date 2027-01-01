<!--
Licensed to the Apache Software Foundation (ASF) under one
or more contributor license agreements. See the NOTICE file
distributed with this work for additional information
regarding copyright ownership. The ASF licenses this file
to you under the Apache License, Version 2.0 (the
"License"); you may not use this file except in compliance
with the License. You may obtain a copy of the License at
http://www.apache.org/licenses/LICENSE-2.0
Unless required by applicable law or agreed to in writing,
software distributed under the License is distributed on an
"AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
KIND, either express or implied. See the License for the
specific language governing permissions and limitations
under the License.
-->

# ABLESTACK Kubernetes ISO

Mold Europa에서 사용하는 Kubernetes 바이너리·컨테이너 이미지·설치 매니페스트를 버전별 ISO로 만드는 전용 저장소입니다. Cloud 전체 빌드와 독립적으로 ISO를 생성·검증하고, GitHub Release의 고정 URL에서 다운로드하거나 Mold에 URL로 등록할 수 있습니다. 노드 OS를 설치하는 부팅 ISO가 아니므로 Kubernetes 노드 템플릿은 별도로 준비합니다.

- 공식 소스와 Release: [ablecloud-team/ablestack-kubernetes-iso](https://github.com/ablecloud-team/ablestack-kubernetes-iso), 기본 브랜치 `main`
- Mold 소비 코드: [ablecloud-team/ablestack-cloud](https://github.com/ablecloud-team/ablestack-cloud)의 `ablestack-europa`

이 문서는 공식 저장소를 clone하거나 자신의 계정/조직으로 fork한 사용자를 위한 안내입니다. 직접 clone하면 `origin`은 공식 저장소이고, fork를 clone하면 `origin`은 자신의 저장소, `upstream`은 공식 저장소입니다. 공식 소스를 사용한 Local 빌드와 사용자 fork의 빌드 산출물은 별도의 출처로 기록합니다.

## 지원 recipe와 구성요소

profile은 `mold-cks`, 빌드 아키텍처는 `amd64`, Mold 등록 아키텍처는 `x86_64`입니다.

| Kubernetes | 내부 AutoScaler 원본 | Calico | recipe |
| --- | --- | --- | --- |
| 1.34.2 | 1.34.5 + Mold 패치 | 3.32.2 | [JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.34.2-amd64.json) |
| 1.34.9 | 1.34.5 + Mold 패치 | 3.32.2 | [JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.34.9-amd64.json) |
| 1.34.12 | 1.34.5 + Mold 패치 | 3.32.2 | [JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.34.12-amd64.json) |
| 1.35.9 | 1.35.2 + Mold 패치 | 3.33.0 | [JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.35.9-amd64.json) |
| 1.35.12 | 1.35.2 + Mold 패치 | 3.33.0 | [JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.35.12-amd64.json) |
| 1.36.5 | 1.36.1 + Mold 패치 | 3.33.0 | [JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.36.5-amd64.json) |
| 1.36.8 | 1.36.1 + Mold 패치 | 3.33.0 | [JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.36.8-amd64.json) |
| 1.37.1 | 고정 1.37 commit + Mold 패치; Mold 프로덕션 검증 PASS | 3.33.0 | [프로덕션 판정 JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.37.1-amd64.json) |
| 1.37.4 | 고정 1.37 commit + Mold 패치 | 3.33.0 | [JSON](scripts/util/kubernetes-iso/recipes/kubernetes-1.37.4-amd64.json) |
| 1.38.0 | 4fa7fe2c6568 개발 소스 + Mold 패치, 고정 빌드 운영 검증 통과 | 3.33.0 | [CSI 레시피](scripts/util/kubernetes-iso/recipes/kubernetes-1.38.0-mold-cks-csi-amd64.json) |

Provider·AutoScaler에는 Mold API의 **HMAC-SHA256** 인증을 적용한 내부 컴포넌트를 사용합니다. recipe에 SDK/source SHA·이미지 digest·빌드 출처를 고정합니다. AutoScaler는 Kubernetes minor에 맞는 원본과 내부 패치를 조합합니다. CSI는 PVC/PV 데이터 볼륨 관리가 필요한 클러스터에서 명시적으로 선택하는 별도 `mold-cks-csi` 프로파일입니다. 내부 HMAC-SHA256 CSI의 GFS2 실환경 시험은 진행했으며 공식 source/SDK 및 프로파일별 qualification·게시 단계는 기본 ISO와 별도로 관리합니다.

**1.37.1 AutoScaler는 Mold 내 프로덕션 레벨로 판정했습니다.** 실제 자동 확장·축소·controller 재시작 및 노드 생명주기 검증에 근거한 [2026-10-07 사용자 판정](https://github.com/ablecloud-team/ablestack-cloud/issues/1228#issuecomment-6038989411)을 두 프로파일의 `features.autoscaler_qualification`에 production/PASS로 기록했습니다. 외부 원본은 고정 개발 commit이므로 `components.autoscaler.baseline_status=development-candidate` 출처 표기는 보존합니다. publisher는 stable 원본 또는 정확한 source·binary baseline·image digest·커스터마이징 해시·patch/minor·architecture·증거 URL에 묶인 Mold 프로덕션 판정을 인정합니다. 새 이미지나 다른 버전에 판정을 자동 적용하지 않습니다. 전체 lifecycle·CSI qualification, 공식 component/SDK 출처 및 immutable tag 조건은 각각 검사합니다.

## 공식 Release 다운로드

릴리스별 프로필과 리비전을 확인하세요. 파일명과 태그에 Kubernetes 버전, 프로파일, 리비전, 빌드 소스가 표시됩니다.

| 구분 | 프로파일 | Kubernetes 버전 | 리비전 |
| --- | --- | --- | --- |
| 기존 기본 ISO 갱신 | `mold-cks` | 1.34.2, 1.34.9, 1.34.12, 1.35.9, 1.36.5, 1.37.1 | `r2` |
| 최신 패치 추가 | `mold-cks` | 1.35.12, 1.36.8, 1.37.4 | `r1` |
| CSI 포함 ISO 추가 | `mold-cks-csi` | 1.37.1 | `r1` |
| CSI v1.0 및 1.38 호환 프로필 ([복원 시험 결과](https://github.com/ablecloud-team/ablestack-kubernetes-iso/issues/7#issuecomment-8269619007)) | `mold-cks-csi` | 1.34.2, 1.34.9, 1.34.12, 1.35.9, 1.35.12, 1.36.5, 1.36.8, 1.37.1, 1.37.4, 1.38.0 | `r2` |

Kubernetes 1.34 계열 ISO는 기존 환경 호환용입니다. Kubernetes의 지원 종료일은 2026년 10월 27일입니다. [Kubernetes 공식 지원 상태](https://kubernetes.io/releases/1.34/)


빌드 없이 ISO를 사용하려면 공식 저장소의 [Releases](https://github.com/ablecloud-team/ablestack-kubernetes-iso/releases)에서 원하는 Kubernetes 버전의 게시된 Release와 assets를 선택합니다. 해당 버전의 Release가 아직 게시되지 않았다면 아래 Local 빌드 또는 Actions 검증 산출물을 사용합니다.

태그는 `k8s-v<version>-<profile>-amd64-<revision>-<source8>`, 파일 기본 이름은 `kubernetes-v<version>-<profile>-amd64-<revision>-<source8>`입니다. `source8`은 ISO를 만든 commit SHA의 앞 8자리입니다. 사용하려는 Release의 실제 tag를 입력하여 다운로드합니다.

```bash
set -euo pipefail
ISO_REPOSITORY=ablecloud-team/ablestack-kubernetes-iso
read -r -p 'Releases 페이지에서 선택한 실제 tag: ' TAG
[[ "$TAG" =~ ^k8s-v[0-9]+\.[0-9]+\.[0-9]+-mold-cks(-csi)?-amd64-r[1-9][0-9]*-[a-f0-9]{8}$ ]]
NAME="kubernetes-${TAG#k8s-}"
BASE_URL="https://github.com/${ISO_REPOSITORY}/releases/download/${TAG}"
mkdir -p "$HOME/work/iso-download/$TAG"
cd "$HOME/work/iso-download/$TAG"
for FILE in "$NAME.iso" "$NAME.sha256" "$NAME.registration.json" SHA256SUMS; do
  curl --fail --location --retry 3 "$BASE_URL/$FILE" -o "$FILE"
done
sha256sum --check "$NAME.sha256"
sha256sum --check --ignore-missing SHA256SUMS
jq '{name, kubernetesversion, arch, download_url, checksum, mincpunumber, minmemory}' \
  "$NAME.registration.json"
```

`ISO_REPOSITORY`는 다운로드할 Release가 게시된 저장소입니다. 사용자 저장소에 별도로 게시한 Release를 받을 때는 자신의 `<owner>/ablestack-kubernetes-iso`로 변경합니다. 이름이나 현재 branch HEAD에서 다운로드 경로를 추정하지 말고 Release의 실제 tag와 `registration.json`을 확인합니다. Mold에는 영구 `releases/download/` URL을 사용하며 redirect 뒤의 만료되는 CDN 주소를 저장하지 않습니다.

## Local 환경 준비

Linux/WSL의 `x86_64` 환경에서 빌드합니다. Windows 사용자는 **WSL ext4** 작업 디렉터리를 사용하고 source·cache·산출물을 `/mnt/c`에 두지 않습니다.

- Git, curl, jq, skopeo, xorriso, Python 3 및 PyYAML
- Go **1.26.8**: Actions와 같은 버전으로 설치하고 `go`가 PATH에 있도록 설정
- setup 스크립트가 checksum을 검증하여 설치하는 cosign **2.4.3**, containerd/ctr **1.7.28**
- Actions 제어와 PR 생성 시 GitHub CLI `gh` 및 GitHub 인증

OS 패키지는 Linux 배포판의 패키지 관리자로 준비합니다. setup 스크립트는 Go와 OS 패키지를 설치하지 않습니다. 빌드 중 공식 바이너리·이미지·서명 검증 서비스에 접근할 수 있어야 합니다.

### 공식 저장소를 직접 clone

```bash
set -euo pipefail
mkdir -p "$HOME/work"
cd "$HOME/work"
git clone --branch main https://github.com/ablecloud-team/ablestack-kubernetes-iso.git
cd ablestack-kubernetes-iso
export GITHUB_REPOSITORY=ablecloud-team/ablestack-kubernetes-iso
git remote -v
```

업데이트할 때는 자신의 변경을 먼저 보존한 뒤 `main`에서 `git pull --ff-only origin main`을 실행합니다. 특정 공식 Release와 같은 소스를 사용할 때는 그 Release의 tag를 fetch한 뒤 checkout합니다.

### 자신의 저장소로 fork한 뒤 clone

GitHub 공식 저장소 화면에서 **Fork**로 자신의 계정 또는 조직에 `ablestack-kubernetes-iso`를 생성합니다. 아래 `FORK_OWNER`에는 실제 fork 소유자를 입력합니다.

```bash
set -euo pipefail
read -r -p '자신의 fork GitHub 계정/조직명: ' FORK_OWNER
: "${FORK_OWNER:?fork 소유자를 입력하세요}"
mkdir -p "$HOME/work"
cd "$HOME/work"
git clone --branch main "https://github.com/${FORK_OWNER}/ablestack-kubernetes-iso.git"
cd ablestack-kubernetes-iso
git remote add upstream https://github.com/ablecloud-team/ablestack-kubernetes-iso.git
export GITHUB_REPOSITORY="${FORK_OWNER}/ablestack-kubernetes-iso"
git remote -v
```

fork의 `main`을 공식 코드와 동기화하려면 작업 변경을 먼저 보존한 뒤 다음을 실행합니다. fast-forward가 불가능하면 로컬 commit/branch 상태를 확인해 통합합니다.

```bash
git fetch upstream
git switch main
git merge --ff-only upstream/main
git push origin main
```

빌드 결과의 `source_repository`는 **실제로 빌드하는 저장소**여야 합니다. Local 실행에서는 위 `GITHUB_REPOSITORY`를 명시적으로 설정하고 새 셸에서도 다시 설정합니다. Actions에서는 GitHub가 실행 저장소 값을 제공합니다. 현재 builder는 이 환경 변수가 없으면 지정된 시험 저장소를 기본값으로 사용하므로 공식 clone/fork 모두 이 값을 설정해야 출처가 정확히 기록됩니다.

두 방식 중 하나로 clone한 다음, 저장소 루트에서 도구를 준비합니다.

```bash
set -euo pipefail
: "${GITHUB_REPOSITORY:?clone한 저장소의 owner/name을 먼저 설정하세요}"
go version
python3 -c 'import yaml; print(yaml.__version__)'
scripts/util/kubernetes-iso/setup-tools.sh "$HOME/work/mold-iso-tools"
export PATH="$HOME/work/mold-iso-tools:$HOME/work/mold-iso-tools/bin:$PATH"
sudo install -d -m 0711 /run/containerd
python3 -m unittest discover -s scripts/util/kubernetes-iso/tests -v
```

`/run/containerd` 준비는 현재 Linux 세션에서 필요합니다. 검증기는 임시 root/state/socket을 가진 격리 daemon으로 이미지를 import하며 기존 containerd 서비스·socket을 사용하지 않습니다.

## ISO 생성과 독립 재검증

저장소 루트에서 실행합니다. Release용 빌드는 추적 파일의 변경을 먼저 commit해야 합니다. 현재 HEAD와 `GITHUB_REPOSITORY`가 산출물 provenance에 기록됩니다. AutoScaler manifest는 실제 ServiceAccount에 연결된 storage·DRA informer의 get/list/watch 권한도 검사합니다. DRA 3종(ResourceClaim, ResourceSlice, DeviceClass)과 VolumeAttachment는 명시적인 읽기 전용 권한을 요구하며, 쓰기·wildcard 권한은 거부합니다.

```bash
set -euo pipefail
: "${GITHUB_REPOSITORY:?clone한 저장소의 owner/name을 먼저 설정하세요}"
VERSION=1.34.12
REVISION=r1
SOURCE8=$(git rev-parse --short=8 HEAD)
RECIPE="scripts/util/kubernetes-iso/recipes/kubernetes-${VERSION}-amd64.json"
OUTPUT="$HOME/work/iso-output/${VERSION}/${REVISION}-${SOURCE8}"
scripts/util/create-kubernetes-binaries-iso.sh \
  --recipe "$RECIPE" --output "$OUTPUT" --revision "$REVISION"
NAME="kubernetes-v${VERSION}-mold-cks-amd64-${REVISION}-${SOURCE8}"
(
  cd "$OUTPUT"
  sha256sum --check "$NAME.sha256"
)
python3 scripts/util/kubernetes-iso/validate.py \
  --iso "$OUTPUT/$NAME.iso" --recipe "$RECIPE" \
  --report "$OUTPUT/independent-validation.json"
jq '{status, containerd_import, iso_sha256, bytes}' "$OUTPUT/independent-validation.json"
jq '{source_repository, source_sha, release_eligible}' "$OUTPUT/$NAME.registration.json"
```

생성기는 빌드 후 ISO를 다시 추출하여 독립 검증을 자동 실행합니다. 위 `validate.py` 명령은 산출물을 다시 검사하는 방법입니다. CDROM label·필수 payload·파일 checksum·실제 Kubernetes 실행 버전/amd64 ELF·공식 바이너리 서명·YAML·OCI blob/layer digest·내부 Go 바이너리 source/SDK 및 격리 containerd import를 검사합니다. `status=PASS`와 `containerd_import.status=PASS`를 모두 확인합니다.

다운로드 cache 기본 위치는 `$XDG_CACHE_HOME/mold-kubernetes-iso`, 환경 변수가 없으면 `~/.cache/mold-kubernetes-iso`입니다. `--cache <ext4 디렉터리>`로 변경할 수 있습니다. 이미 같은 출력 파일이 존재하면 덮어쓰지 않습니다. 기존 산출물을 재사용하거나 새 revision(`r2` 등)/별도 출력 디렉터리를 사용합니다.

미커밋 소스의 사전 확인은 같은 빌드 명령에 `--development`를 추가합니다. 이때 파일명에는 `-local`이 붙고 `release_eligible=false`가 기록되므로 publisher가 Release 게시를 거부합니다. 임의 버전 문자열만 바꿔 빌드할 수 없으며 새 버전은 공식 바이너리 checksum·이미지 digest·minor별 내부 컴포넌트가 고정된 recipe부터 추가해야 합니다.

## GitHub Actions로 빌드·검증

공식 저장소 또는 자신의 fork에서 **Actions → Mold Kubernetes ISO → Run workflow**를 선택합니다. fork에서 Actions가 비활성 상태라면 Actions 탭에서 먼저 활성화합니다. 수동 실행에는 저장소의 실행 권한과 기본 브랜치의 `workflow_dispatch` 정의가 필요합니다. [GitHub 수동 실행 안내](https://docs.github.com/actions/managing-workflow-runs/manually-running-a-workflow), [fork의 workflow 동작](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)을 참고합니다.

- `version`: recipe에 포함된 Kubernetes patch 버전 한 개
- `revision`: `r1`, `r2` 등 산출물 revision
- `publish`: 일반 clone/fork 사용자는 **false**로 빌드·검증 산출물을 생성

GitHub CLI 예시입니다. 공식 저장소에 실행 권한이 없으면 `ISO_REPOSITORY`를 자신의 fork로 변경하고 해당 저장소에서 실행합니다. 작업 브랜치를 검사할 때는 `--ref`를 그 브랜치명으로 바꿉니다.

```bash
ISO_REPOSITORY=ablecloud-team/ablestack-kubernetes-iso
gh workflow run kubernetes-iso.yml \
  --repo "$ISO_REPOSITORY" --ref main \
  -f version=1.34.12 -f revision=r1 -f publish=false
gh run list --repo "$ISO_REPOSITORY" --workflow kubernetes-iso.yml --limit 5
read -r -p '확인할 실제 Actions run ID: ' RUN_ID
gh run watch "$RUN_ID" --repo "$ISO_REPOSITORY" --exit-status
gh run download "$RUN_ID" --repo "$ISO_REPOSITORY" \
  --name kubernetes-1.34.12-mold-cks-amd64 \
  --dir "$HOME/work/iso-artifacts/$RUN_ID/1.34.12"
```

각 버전의 artifact 이름은 `kubernetes-<version>-<profile>-amd64`이며 보존 기간은 **7일**입니다. artifact ZIP/Actions 페이지 URL은 Mold에 등록할 ISO 직접 다운로드 주소가 아닙니다. Local 또는 Actions 산출물은 검증한 ISO 파일을 사용하고, URL 등록에는 공개 Release나 접근 가능한 다운로드 서버의 고정 ISO 주소를 준비합니다.

빌드 경로를 변경한 PR은 기본 ISO 아홉 버전과 선택형 CSI 레시피가 있는 여섯 버전을 검증합니다. 일반 branch push 자동 실행은 [workflow](.github/workflows/kubernetes-iso.yml)의 `on.push.branches`/`paths` 필터를 따르므로 임의 fork 브랜치에서 자동 실행된다고 가정하지 않습니다.

현재 `publish=true`의 trial 자동 게시와 `publish.py --mode origin-trial`은 코드에 지정된 검증 저장소만 지원합니다. **임의 사용자 fork의 Release 자동 게시를 지원하는 옵션이 아닙니다.** 자신의 fork에서는 `publish=false`로 검증하고 artifact를 받습니다. 공식 게이트를 통과하는 tag 게시와 publisher 권한은 아래 유지관리 절차를 따릅니다.

## 산출물

기본 이름은 `kubernetes-v<version>-<profile>-amd64-<revision>-<source8>`입니다.

| 파일 | 용도 |
| --- | --- |
| `<name>.iso` | Mold에 등록할 바이너리 ISO, CDROM label, 2 GiB 미만 |
| `<name>.sha256` | ISO 파일 SHA256 확인 |
| `<name>.manifest.json` | recipe/source SHA, 내부 컴포넌트, 이미지 및 payload provenance |
| `<name>.sbom.cdx.json` | CycloneDX payload 구성 목록 |
| `<name>.validation.json` | 독립 검증 결과와 ISO hash/크기 |
| `<name>.registration.json` | Mold 등록용 URL·버전·아키텍처·checksum·최소 리소스 |
| `<name>.notes.ko.md`, `SHA256SUMS` | publisher가 생성하는 Release 설명과 assets 전체 체크섬 |

게시 전 `registration.json.download_url`은 `null`입니다. 공식 publisher는 게시 시 실제 URL을 기록합니다. 별도 다운로드 서버를 사용한다면 게시한 ISO 파일의 실제 URL과 검증한 checksum을 Mold에 입력합니다. SBOM은 payload 구성 목록으로, 모든 컨테이너의 OS/전이 패키지 취약점 검사 결과를 뜻하지 않습니다. 도구 버전·OCI archive envelope가 다르면 환경 사이의 ISO 전체 hash가 달라질 수 있으므로 각 산출물의 실제 checksum으로 검증합니다.

## Mold에 등록

관리자 계정으로 **이미지 → 쿠버네티스 ISO → 쿠버네티스 버전 추가**에서 등록합니다. Kubernetes 지원 버전 등록 경로(`addKubernetesSupportedVersion`)를 사용합니다. 대상 zone과 아래 값을 확인합니다.

| Mold 입력 / API 필드 | `registration.json` 값 |
| --- | --- |
| 이름 / `name` | 릴리즈의 `registration.json.name` 권장; version/profile/arch/revision/source를 구분하는 표시 이름 |
| Kubernetes 버전 / `semanticversion` | `kubernetesversion`, 예: `1.34.12` |
| ISO URL / `url` | 게시된 `download_url` 또는 자신이 제공하는 실제 고정 ISO URL |
| 체크섬 / `checksum` | `{SHA-256}` + ISO SHA256 hex |
| 아키텍처 / `arch` | `x86_64` |
| 최소 CPU / `mincpunumber` | `2` |
| 최소 메모리 / `minmemory` | `2048` MiB |

이름은 표시용이므로 변경할 수 있으며 Kubernetes 버전이나 CSI 활성화를 결정하지 않습니다. UI에서는 이름이 필수입니다. URL 등록 API에서 생략하면 `v<semanticversion>` 또는 `v<semanticversion>-<Zone 이름>`을 생성하지만, 기본·CSI·revision을 구분하려면 릴리즈의 권장 이름을 그대로 사용합니다. 예: `kubernetes-v1.34.12-mold-cks-amd64-r1-b55ee065`. 등록 중 내부 ISO 이름에 `-Kubernetes-Binaries-ISO`가 붙으므로255자 저장 한도를 고려해 입력 이름은231자 이내의 간결한 이름을 권장합니다. 시스템 VM 예약 이름과 혼동하는 이름을 피합니다. 이름 중복 방지보다 선택한 지원 버전 UUID·별도 `semanticversion`·URL·checksum의 대응 관계가 중요합니다.

CPU 2/RAM 2048 MiB는 지원 버전 API 등록 최소값입니다. 실제 control-plane/worker/etcd 노드 offering은 별도 용량 설계가 필요합니다. secondary storage 다운로드 방식으로 등록할 때는 `directdownload=false`를 사용합니다. Local 파일은 UI의 **로컬에서 Kubernetes 버전 추가** 업로드 경로로 등록할 수도 있습니다.

GitHub asset 주소는 **HTTP 302 redirect**를 반환합니다. 다운로드 전 Mold 전역 설정의 기존 `store.download.follow.redirects` 값을 기록하고, GitHub URL 다운로드 기간에는 `true`로 설정합니다. 이 설정은 전체 store 다운로드에 영향을 줍니다. 다운로드 완료 후 운영 정책에 맞게 기존 값을 복원하고 재조회합니다.

등록 요청 후 ISO 다운로드 **Ready/100%**, 버전의 사용 가능 상태 및 secondary 실제 파일의 SHA256을 함께 확인합니다. ISO 파일 checksum은 API 인증의 HMAC-SHA256과 별개입니다. ISO Ready는 클러스터 생성 및 Provider/AutoScaler 동작 검증을 대신하지 않습니다.

클러스터 배포 전에는 노드 템플릿의 커널 **5.10 이상** 및 CNI 모듈/네트워크 준비를 확인합니다. Mold API 주소와 기본 Pod CIDR이 겹치는 환경에서는 클러스터 생성 시 게스트·서비스·관리 네트워크와 겹치지 않는 `podcidr`를 지정합니다. 폐쇄망에서도 추가 워커가 해당 클러스터의 Kubernetes API 엔드포인트(TCP 6443)에 접근할 수 있어야 합니다. 설치·확장·업그레이드에서 내부 매니페스트와 digest 이미지 참조를 유지하는 계약은 [상세 빌드·소비 절차](scripts/util/kubernetes-iso/README.ko.md)를 참고합니다.

## 유지관리자: 공식 Release 게시

공식 게이트는 [publisher](scripts/util/kubernetes-iso/publish.py)가 검사합니다.

1. SDK·Provider·AutoScaler의 공식 source/릴리즈와 이미지 digest를 recipe에 반영합니다. 공식 SDK를 실제 링크한 Provider를 빌드하고 공식 component Release에 출처를 고정합니다. Origin에서 검증한 동일 AutoScaler image/바이너리를 승격할 경우 `build_source_repository`와 원래 build_run/provenance는 보존합니다. 실제 빌드 출처를 Upstream으로 바꾸어 기록하지 않습니다.
2. minor별 stable AutoScaler 또는 검증한 정확한 빌드의 Mold 프로덕션 판정을 확보하고 Provider LB/VPC·AutoScaler·노드 생명주기 실환경 검증을 완료합니다. recipe의 `runtime_qualification`에 `PASS`와 증거 URL을 기록합니다.
3. ISO 구현과 recipe를 공식 저장소 `main`에 병합합니다. Mold 소비 변경의 최종 브랜치는 Cloud `ablestack-europa`입니다.
4. **Actions → Official Kubernetes ISO Release**에서 `main`, 대상 patch, 프로파일, 리비전을 선택합니다. `version=all`은 선택한 프로필의 10개 버전, `version=latest-patches`는 1.35.12, 1.36.8, 1.37.4, 1.38.0을 지정한 리비전으로 게시합니다. CSI 포함 ISO는 대상 패치별 스토리지 검증이 완료된 경우에만 발행합니다.

```bash
gh workflow run release-iso.yml \
  --repo ablecloud-team/ablestack-kubernetes-iso --ref main \
  -f version=1.37.4 -f profile=mold-cks -f revision=r1
```

기존 tag push 경로도 유지합니다. 같은 source에 여러 버전 tag가 붙을 수 있으므로 publisher는 게시할 정확한 `refs/tags/<tag>`가 source SHA를 가리키는지 검사합니다.

publisher는 ISO 한 개, 독립 검증 PASS, producer 저장소·현재 HEAD·정확한 tag 일치, `upstream/main` ancestry와 위 승격 조건을 요구합니다. 직접 publisher를 실행하는 유지관리자는 `upstream` remote를 공식 저장소로 설정하고 `GITHUB_REPOSITORY=ablecloud-team/ablestack-kubernetes-iso`로 생성한 산출물과 해당 source checkout을 사용해야 합니다. Actions의 공식 게시 경로가 이 설정을 수행합니다.

교체본은 새 리비전과 불변 태그로 게시합니다. 게시 후 인증 없는 전체 ISO 다운로드와 SHA-256 대조까지 수행합니다. 전체 lifecycle/CSI qualification이 `pending`이거나 공식 component/SDK 조건이 충족되지 않으면 공식 게시가 차단됩니다. 개발 원본 commit 기반 AutoScaler도 정확한 빌드에 묶인 Mold production/PASS 판정을 충족하면 AutoScaler 출처만을 이유로 차단하지 않습니다.

## 기여와 문제 해결

fork의 작업 브랜치에서 변경하고 검증한 뒤 자신의 `origin`에 push하고 공식 저장소의 `main`으로 PR을 만듭니다. 새 Kubernetes 버전은 바이너리 checksum·이미지 digest·minor별 내부 컴포넌트 provenance와 검증 증거를 함께 추가합니다.

| 증상 | 확인 및 처리 |
| --- | --- |
| `source_repository`가 자신의 저장소와 다름 | Local 빌드 전 `GITHUB_REPOSITORY=<실제 owner>/ablestack-kubernetes-iso` 설정 |
| `missing build tool` / PyYAML import 오류 | OS 패키지·Go 설치, setup 스크립트 실행, PATH 확인 |
| `Release build requires committed source` | 추적 파일 변경을 commit하거나 Local 사전 확인에 `--development` 사용 |
| checksum·서명·digest 검증 실패 | 다운로드 상태와 고정 recipe를 조사하고 실패 원인 해결 후 재시도 |
| `immutable output already exists` / `immutable Release already exists` | 기존 산출물 사용 또는 새 revision/출력 디렉터리 선택 |
| `source HEAD mismatch` | 빌드한 commit과 게시 checkout의 HEAD 일치 여부 확인 |
| fork Actions가 실행되지 않음 | Actions 활성화·기본 브랜치의 workflow·branch/path 필터·실행 권한 확인 |
| fork에서 `publish=true`로 Release가 생기지 않음 | 일반 fork는 자동 게시 대상이 아님; `publish=false` 검증 artifact 사용 |
| Mold 다운로드에서 302 거부 | 영구 URL 사용 및 다운로드 중 `store.download.follow.redirects=true` 확인 |
| 공식 qualification/component gate 실패 | stable 원본 또는 Mold 프로덕션 판정·공식 컴포넌트·실환경 PASS·공식 main 병합 조건 충족 후 재빌드 |

구현 계약은 [상세 문서](scripts/util/kubernetes-iso/README.ko.md), 설계는 [ISO 이슈 #1228](https://github.com/ablecloud-team/ablestack-cloud/issues/1228) 및 [생명주기 Epic #1227](https://github.com/ablecloud-team/ablestack-cloud/issues/1227)을 참고합니다. 특정 시험 저장소·시험 Release·31번 환경의 검증 이력은 [별도 검증 보고서](docs/validation/iso-registration-20261006.md)에 보관합니다. Provider runtime 결과는 [실행 보고서](docs/validation/runtime-provider-20261006.md), 발견한 워커 복구 준비 절차는 [유지보수 검증 문서](docs/validation/worker-maintenance-20261006.md)를 참고합니다.

## Mold Europa 검증 환경

이 저장소의 ISO는 **Mold Europa / Cloud `ablestack-europa`**를 대상으로 검증했습니다. 31번 KVM·amd64/x86_64·GFS2 Primary 환경에서 지원6버전의 배포·앱/데이터·Provider LB/VPC·minor별 AutoScaler 및 노드 생명주기를 확인했습니다. [버전별 실환경 기록](https://github.com/ablecloud-team/ablestack-cloud/blob/c169d9a203f49ce07e038297873bc3c24cd8ffb4/docs/operations/kubernetes-lifecycle/qualification-20261007.md)과 [공식 ISO6종의 build/게시·공개 GET/hash](https://github.com/ablecloud-team/ablestack-cloud/issues/1228#issuecomment-6042447470)를 연결합니다. 공식 SDK 신규 Provider의 빌드/race·기존 구현 내용 동일성과 AutoScaler 동일 image/binary digest를 근거로 승격했습니다. 이번 최종 ISO6개를 모두 fresh 클러스터에 다시 배포한 시험으로 확대하지 않습니다.

## 선택형 CSI ISO 프로파일

CSI 포함 ISO는 Actions의 `profile=mold-cks-csi`로 선택합니다. 10개 버전 모두 [CSI v1.0](https://github.com/ablecloud-team/ablestack-kubernetes-csi/releases/tag/v1.0)의 공식 OCI 파일, 설치 매니페스트, CRD, SDK 및 사이드카를 사용합니다. 1.38.0은 [추가 호환 프로필](https://github.com/ablecloud-team/ablestack-kubernetes-csi/pull/8)과 [검증한 AutoScaler](https://github.com/ablecloud-team/autoscaler/releases/tag/mold-k8s1.38-r1-6d6bc1d5e0e3)를 함께 사용합니다. [버전별 검증 범위와 제약](scripts/util/kubernetes-iso/README.ko.md#csi-v10-검증-범위)을 확인하세요.

검증 전에는 `csi_qualification.status=PENDING`으로 두고 [ISO #7](https://github.com/ablecloud-team/ablestack-kubernetes-iso/issues/7)에 해당 패치의 신규 설치 결과를 기록합니다. 31번 RBD·GFS2와 22번 RBD에서 Worker 이동, Retain 및 Delete를 확인하고 SharedFS 시험을 마친 뒤에만 정식 발행을 진행합니다. 마이너별 대표 패치에서 확장, 스냅샷 복원 및 지연 생성 후 자동 재시도를 확인합니다. 기존 r1 결과는 새 ISO의 증거로 사용하지 않습니다.

Upstream을 clone하거나 fork한 저장소에서는 아래 recipe를 사용해 CSI ISO를 빌드할 수 있습니다. `--revision`과 source SHA가 산출물 식별자에 포함되므로 이미 등록한 ISO를 덮어쓰지 않습니다.

```bash
scripts/util/create-kubernetes-binaries-iso.sh \
  --recipe scripts/util/kubernetes-iso/recipes/kubernetes-1.37.1-mold-cks-csi-amd64.json \
  --output /home/ablecloud/work/iso-output --revision r1
```

새 Provider의 `ownership-v1` 기능은 ISO에 포함된 component provenance와 이미지/source 검증을 통과한 경우에만 표시됩니다. Mold backend에는 public IP `allocationgeneration`과 조건부 IP 반환 기능이 필요합니다. 구버전 ISO의 장기 시험 클러스터는 재등록·업그레이드하지 않고, 새 ISO는 별도 클러스터에서 시험합니다.


### 기본 ISO와 CSI의 차이

기본 `mold-cks`는 Kubernetes bootstrap/CNI·Provider·AutoScaler·Headlamp에 필요한 payload입니다. CSI는 애플리케이션 PVC/PV용 Mold 데이터 볼륨 생성·attach·확장·snapshot/복원·Retain/Delete를 담당하며 추가 API 권한·스토리지 정책과 controller/node 드라이버를 요구합니다. 노드 VM의 ROOT를 GFS2 Primary에 배치하는 것과 별개입니다. 기본 클러스터에서 필수로 설치하지 않고 데이터 볼륨 관리가 필요한 클러스터에서 명시적으로 선택합니다.

2026-10-08 공식 ISO6종은 `mold-cks` 프로파일입니다. 정식 Mold SDK를 사용하는 [CSI 드라이버·GFS2 배포 bundle](https://github.com/ablecloud-team/ablestack-kubernetes-csi/releases/tag/mold-csi-r1-a135d6fc75fd)의 공식 source/이미지/Release 승격을 완료했습니다. bundle에는 manifest·snapshot CRD·profile.json·이미지 archive·바이너리와 SHA256SUMS가 포함됩니다. 기본 ISO로 배포한 클러스터에 별도 설치하려면 해당 드라이버 Release의 자격증명/권한 및 설치 절차를 따릅니다. 선택형 CSI ISO의 recipe는 기존 시험 payload를 고정하므로 이 신규 드라이버 Release 게시와 개별 CSI ISO qualification·게시 상태를 구분합니다. CSI를 미구현 기능 또는 SHA256 감사 이전으로 설명하지 않습니다. 이름에 csi를 추가하거나 기본 ISO에 `enablecsi=true`만 전달해도 CSI payload를 사용할 수 없습니다.

### CSI 설치 및 PVC 사용

1. 같은 Kubernetes patch의 `mold-cks-csi` ISO를 별도 이름/URL/checksum으로 등록합니다. Mold 자동 설치에는 공식 승격/qualification 완료 후 게시된 CSI ISO Release를 사용합니다. 현재 recipe/Origin trial은 시험용입니다.
2. 클러스터 생성에서 해당 CSI ISO를 선택하고 **고급 설정 → CSI 활성화**(`enablecsi=true`)를 켭니다. Europa backend는 ISO의 내부 bundle·checksum·immutable image digest/HMAC-SHA256 profile을 확인하여 CSI controller/node 및 snapshot CRD를 설치합니다. Mold가 관리하는 cloudstack-secret을 사용합니다.
3. GFS2 Primary에 실제 매칭되는 shared/custom disk offering UUID를 StorageClass의 `csi.cloudstack.apache.org/disk-offering-id`에 설정합니다. CLVM/CLVM_NG는 사용하지 않습니다. 노드 compute offering의 ROOT 배치와 PVC 데이터 disk offering의 배치를 각각 확인합니다.
4. 아래 StorageClass를 만들고 PVC의 `storageClassName: mold-gfs2-retain`을 지정해 앱 Pod에 mount합니다. `WaitForFirstConsumer`에서는 소비 Pod가 스케줄될 때 provisioning하므로 PVC만 생성한 Pending은 실패를 뜻하지 않습니다. Retain은 PVC 삭제 후 데이터 보존·수동 회수이고 Delete는 실제 볼륨 삭제로 연결됩니다. [StorageClass](https://kubernetes.io/docs/concepts/storage/storage-classes/), [PV/PVC](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)의 정책을 용도에 맞게 선택합니다.

```yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: mold-gfs2-retain
provisioner: csi.cloudstack.apache.org
parameters:
  csi.cloudstack.apache.org/disk-offering-id: "<GFS2-Primary-shared-custom-disk-offering-UUID>"
volumeBindingMode: WaitForFirstConsumer
allowVolumeExpansion: true
reclaimPolicy: Retain
```

5. `kubectl get csidrivers`, controller Deployment/node DaemonSet의 Ready, PVC Bound·Pod mount 및 실제 Mold volume의 GFS2 배치·데이터 checksum을 확인합니다. 확장/snapshot·복원/재연결/Retain·Delete는 storage runtime qualification 증거와 함께 확인합니다.

CSI 프로파일의 ISO 파일 검증과 실제 스토리지 검증은 각각 수행합니다. 해당 Kubernetes minor에서 생성·attach·확장·이동·snapshot/restore·Retain/Delete·실패 후 재시도를 통과하고 이슈 증거를 기록하기 전에는 공식 Release의 CSI qualification을 PASS로 올릴 수 없습니다. StorageClass에는 대상 Mold RBD 또는 GFS2 스토리지에 맞는 Europa 디스크 오퍼링을 지정해야 합니다. 1.37.1 AutoScaler의 Mold production/PASS 판정은 기본·CSI 프로파일에 동일하게 적용합니다. CSI 스토리지 qualification과 Upstream 공식 Release의 나머지 조건은 각각 검사합니다.

공식 component source/SDK와 검증된 바이너리 승격 범위는 [공식 릴리즈 검증 기록](docs/validation/official-release-20261008.md)을 참고합니다.
