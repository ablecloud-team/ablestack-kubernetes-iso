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

# Epic #2197 Kubernetes 선택형 CSI ISO

[상위 Epic #2197](https://github.com/ablecloud-team/ablestack-cloud/issues/2197)의 CSI ISO 생산과 산출물 검증을 이 저장소에서 담당한다.

## 입력 계약

- 동일한 공식 CSI 릴리즈에서 profile, manifest, snapshot CRD와 체크섬을 받는다. driver와 sidecar는 profile이 지정한 digest로 고정한다.
- Kubernetes patch 버전과 CSI 지원 범위, `linux/amd64` 아키텍처 및 Mold SHA256 인증 프로파일을 검증한다.
- 기본 CKS ISO와 CSI 포함 ISO를 프로파일 식별자와 등록 메타데이터로 구분한다. 자격증명은 ISO 입력에서 제외한다.

## 릴리즈 검증

ISO를 독립적으로 추출해 profile·manifest·CRD의 체크섬과 컨테이너 이미지 digest를 재검증한다. 격리된 containerd에서 필요한 이미지를 가져오는 과정과 외부 이미지 다운로드 없이 사용할 수 있는지 확인한다.

검증한 ISO의 고정 URL, SHA-256, 지원 버전 및 아키텍처를 Mold에 전달한다. 192 대역에서 새 ISO를 등록하고 CSI를 선택해 클러스터를 만들며, 각 노드의 드라이버 등록과 두 RWO 백엔드의 PVC 동작을 확인한다.
