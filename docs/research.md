# 사전 조사 (2026-12-22)

> 웹 검색 결과의 **제목·요약 수준**만 확인했고, 각 페이지 전문은 읽지 않았습니다. 가격·기능은 시점에 따라 달라질 수 있으므로 발표 전날(12/28)에 원문을 다시 조회해 반영합니다.

## 1. 경쟁 서비스 (기존 해결 방식과 한계)

### 해외 펫캠
| 서비스 | 확인된 기능 (검색 요약 기준) | 비고 |
|---|---|---|
| Furbo | 짖음 알림, 양방향 음성, 움직임 추적. 유료 AI 플랜(Furbo Nanny)에서 활동·휴식 알림, 이상 행동 알림(예: 계속 짖음) | AI 기능 일부는 구독 필요 |
| Petcube | 짖음/야옹 구분, 반려동물·사람 구분 알림 | 구독 없이 소리·움직임 알림 |
| TP-Link Tapo | 사람·반려동물·차량 움직임 알림, 개 짖는 소리 감지 | 월 요금 없음 (모델별 상이) |
| PetLibro 신형 카메라 | AI가 반려동물의 움직임을 설명 | 2025-06 보도 |

출처: [CNN Underscored](https://amp.cnn.com/cnn/cnn-underscored/reviews/best-pet-cameras), [Furbo 플랜](https://www.furbo.com/plans), [Furbo Nanny 기능](https://furbo.com/ca/pages/furbo-nanny-features), [Hepper 비교](https://articles.hepper.com/furbo-vs-petcube-bites-2-pet-cameras/), [TechCrunch](https://techcrunch.com/2025/06/27/petlibros-new-smart-camera-uses-ai-to-describe-your-pets-movements-and-its-adorable)

### 국내 서비스
| 서비스 | 확인된 내용 (검색 요약 기준) |
|---|---|
| 림피드 '킨포라' | AI 펫캠. 긁기·구토 등 20여 가지 행동 인식, 영상과 소리를 함께 분석, 행동 시작·종료 시점 파악 |
| 펫페오톡 '도기보기' | AI 펫캠. 앱 누적 다운로드 15만 건, 유료 이용자 2,000명 돌파(기사 기준), 디지털 행동 바이오마커 개발 계획 |
| 베로AI | AI 목줄(음성·후각 센서)로 상태 분석. 영상 중심이 아님 |
| 에이아이포펫 | 사진으로 눈·피부·치아·관절 이상 징후 분석. 행동 인식과 다름 |

출처: [림피드 모델 공개](https://www.koreancenter.or.kr/news/articleView.html?idxno=1454125), [킨포라 20여 행동](https://www.venturesquare.net/1101830/), [킨포라 출시](https://www.unicornfactory.co.kr/article/2026072808390639735), [도기보기 유료 2,000명](https://www.unicornfactory.co.kr/article/2026052614404714158), [펫페오톡 인터뷰](https://www.asiae.co.kr/en/article/2026032513123761557)

### 이 조사가 기획서에 주는 의미
- **이미 반려동물 행동 분석 AI 펫캠이 존재합니다.** 기획서에서 "기존 서비스가 못 한다"고 주장하면 안 됩니다. 이 프로젝트는 상용 제품과의 경쟁이 아니라, **공개 데이터(AI Hub)로 직접 학습한 모델의 성능을 검증하는 학습·검증 프로젝트**로 위치를 정리해야 합니다.
- 상용 서비스는 이미 소리까지 함께 분석하는 경우가 있습니다. 이번 프로젝트는 영상만 사용하는 한계가 있습니다.
- 차별점으로 주장할 수 있는 부분은 "공개 데이터셋 13종 행동 분류의 모델 A·B 비교와 오류 분석을 정량적으로 공개"하는 정도입니다. 상용 서비스 대비 우수성은 주장하지 않습니다.
- 비용 모델: Furbo는 AI 기능을 구독으로 제공하는 것으로 보입니다. 가격은 출처마다 달라 이 조사에서는 확정하지 않았고, 기획서에는 가격을 적지 않습니다.

## 2. 관련 논문과 기술 사례

| 논문 | 방법 | 이 프로젝트와의 관련 |
|---|---|---|
| Atif et al., 2023, [Behavior-Based Video Summarization System for Dog Health and Welfare Monitoring](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10054391/) (Sensors) | 잘라낸 개 이미지와 optical flow에서 EfficientNetV2로 특징 추출 → LSTM으로 행동 인식. 정적(앉기·자기) vs 동적(걷기·점프) 행동 | **CNN 특징 + 시계열 모델** 구조의 직접적인 선행 사례. 하루 영상 요약이라는 목표도 유사 |
| Kim & Moon, 2022, [Dog Behavior Recognition Based on Multimodal Data from a Camera and Wearable Device](https://doaj.org/article/7fe53f7ce57b4b5f9a37cc0330be6a5e) (Applied Sciences) | 카메라+웨어러블 센서 융합. CNN, LSTM, CNN-LSTM 비교에서 CNN-LSTM이 가장 좋았다고 보고됨 | 단일 모델 vs 시계열 결합 비교의 근거. 단, 웨어러블 센서를 쓰는 점이 다름 |
| Zhu et al., 2023, [Dog pain estimation from video](https://webspace.science.uu.nl/~salah006/zhu23acii.pdf) (ACII) | 몸 키포인트+RGB 2-stream, LSTM | 통증 추정이므로 이 프로젝트 범위(진단 금지) 밖. 키포인트 활용 아이디어만 참고 |
| Pérez & Toler-Franklin, 2023, [CNN-Based Action Recognition and Pose Estimation for Classifying Animal Behavior from Videos: A Survey](https://arxiv.org/pdf/2301.06187) | 동물 행동 인식 서베이 | 기술 대안 비교(3D CNN, 포즈 기반 등) 참고 |

- **GRU를 직접 사용한 논문은 이번 검색에서 찾지 못했습니다.** 선행 사례는 LSTM 중심입니다. 따라서 GRU 선택의 근거는 "LSTM보다 단순하고 파라미터가 적다"는 일반 성질로 설명하고, 실제로 LSTM보다 나은지는 주장하지 않습니다. (필요하면 LSTM 비교를 선택 실험으로 추가)
- 논문의 성능 수치는 데이터·조건이 달라 우리 결과와 직접 비교하지 않습니다.

## 3. 채용공고 (기술 요구 사항)

| 공고 | 확인된 내용 (검색 요약 기준) |
|---|---|
| [로켓펀치 영상처리·컴퓨터비전/딥러닝 연구원](https://www.rocketpunch.com/en-GB/jobs/148026) | 업무에 Action Recognition 포함, PyTorch 프로젝트 경험·논문 구현 경험. 석사 이상 또는 경력 3년 이상 요구 |
| [알체라 행동인식 채용(2021)](https://ee.kaist.ac.kr/wp-content/uploads/drupal/%5B공고문%5D%202021년%20알체라%20병역특례%20인재%20채용_행동인식%20분야.docx) | 행동인식을 연구 분야로 소개. 2021년 자료이므로 현재 채용 여부는 모름 |
| [원티드 공고 예시](https://www.wanted.co.kr/wd/376405) 등 | Python 기반 딥러닝 구현·학습 경험(PyTorch), CNN·Transformer 이해 |
| 원티드 일부 공고 | PyTorch 모델의 ONNX 변환·양자화·경량화, TensorRT·ONNX·CUDA·Jetson 기반 추론 최적화 우대 |

- 행동 인식을 직접 명시한 공고는 드물고, 대부분 일반 컴퓨터 비전 공고입니다.
- 공통 요구는 **PyTorch 학습 경험, 비디오·이미지 모델 개발 경험, 추론 최적화(ONNX 등)** 입니다. 이 프로젝트의 ONNX 실험은 선택 항목이지만, 시간이 남으면 채용 요구와 연결되는 항목입니다.
- 공고의 마감 여부와 세부 요구사항은 지원 시점에 원문으로 확인하는 정보이며, 이 조사에서는 공통 요구 경향만 참고했습니다.

## 4. TIPS·THE VC 사례

- 검색에서 확인된 항목: [딥테크 팁스 선정, 2029년까지 15억원 R&D 지원](https://www.venturesquare.net/1103860/) 기사는 있으나 **어느 기업인지, 이 프로젝트와 관련이 있는지 확인하지 못했으므로 사례로 쓰지 않습니다.**
- 림피드, 펫페오톡 등 국내 스타트업의 투자·지원 이력은 [NextUnicorn 페이지](https://www.nextunicorn.kr/company/ce71873567747bd7)와 TIPS(https://jointips.or.kr/network/startups), THE VC(https://thevc.kr/)에서 직접 조회해야 합니다. 이번에는 조회하지 않았습니다.
- 개인정보·보안 이슈: 가정 내 카메라의 해킹·사생활 침해 위험이 업계에서 제기된다는 언급이 있었습니다. 근거가 검색 요약 수준이라 기획서에서는 "개인정보 보호 위험이 있다"는 일반 서술로만 사용합니다.

## 6. "내 반려견 vs 다른 반려견 행동 비교" 기능 조사 (2026-12-22)

> 사용자 제안 기능. 검색 결과 요약 기준이며 전문은 읽지 않았습니다.

### 6.1 기존 서비스
| 서비스 | 확인된 내용 | 입력 방식 |
|---|---|---|
| Whistle | 같은 나이·견종·크기의 다른 Whistle 반려견과 활동·휴식 수준 비교 ([Business Insider](https://businessinsider.in/wearable-activity-monitor-whistle-tells-you-how-your-pup-stacks-up-against-other-pups/articleshow/27985981.cms), 오래된 기사. 2026년 현재 판매·지원 여부는 확인 못함) | 목걸이형 웨어러블 |
| Fi | 같은 견종·같은 주·전체 Fi 반려견과 활동 순위 비교. Fi 자체 2026 보고서(2026-12-17)에서 "비슷한 체중의 Fi 반려견 대비 시바견 긁기 +30%" 등을 제시 ([Morningstar/Business Wire](https://www.morningstar.com/news/business-wire/20261217428442/this-year-in-dogs-fi-releases-its-inaugural-annual-trends-review)). 자사 마케팅 자료 | 목걸이형 웨어러블 |
| 국내 앱(페보, 텔레파시, Puppydoc, Doggy Time, PawView) | 같은 견종·또래 평균과 비교한다는 기능은 확인되지 않음. 견종은 목표 설정·권장 기준에 사용 | 앱·디바이스 |
| AI 펫캠(Furbo, PETLIBRO 등) | 다른 개체와의 행동 비교·커뮤니티 기준 기능은 검색에서 찾지 못함 | 카메라 |

- **정리**: 개체 간 비교는 **웨어러블 서비스에서 존재**하고, 카메라 기반 서비스에서는 이번 검색으로 확인하지 못했습니다. "카메라 기반 서비스에는 없다"고 단정하지는 않습니다.
- 이 기능의 전제는 해당 서비스들이 **다수 사용자의 누적 데이터**를 보유한다는 점입니다.

### 6.2 선행 연구·특허
- 반려견 개체별 기준선(baseline)을 설정해 이탈을 감지하고, 필요하면 나이·크기·견종·성별로 가까운 일반 기준선을 쓰는 방식이 특허에 서술되어 있습니다. (특허이며 동료 평가 연구가 아님)
- 2025년 연구(24마리 혼합견)에서 크고 무거운 개는 움직임 빈도가 낮고 패턴이 안정적이며, 작은 개는 빈도가 높고 변동이 크다고 보고되었습니다. 체중 기준이며 견종 기준이 아닙니다. ([PMC12076518](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12076518/))
- 견종 평균 활동량 기준값을 제시한 논문은 이번 검색에서 찾지 못했습니다.

### 6.3 이 프로젝트에서의 구현 가능성
| 필요 조건 | 현재 상태 |
|---|---|
| 같은 방법으로 측정한 다른 개체들의 행동 통계(기준 집단) | **없음**. 서비스 사용자 데이터가 쌓여야 함 |
| AI Hub 데이터로 대체 가능한가 | **불가**. AI Hub는 영상마다 행동 1개를 골라 모은 데이터라 클래스별 영상 수(걷기 946건 vs 마운팅 52건)는 수집 설계의 결과이지 개 일상의 행동 비율이 아님. 영상도 13~31초 클립이라 하루 시간 배분을 알 수 없음 |
| 견종·나이별 층화 | 한 층당 충분한 개체 수가 필요. Validation의 (견종,성별,나이,중성화) 조합 472개는 조합당 영상 중앙값 3건 |
| 모델 오류의 영향 | 분류기가 견종·외형에 따라 다르게 틀리면 "다른 개와 다르다"는 결과가 **모델 편향**일 수 있음 |
| 개인정보·동의 | 다른 사용자 영상 통계를 쓰려면 동의·익명화가 필요. 후보 6(로컬 분석)과 충돌 가능 |

- **결론**: 12/29 MVP에서는 **구현할 수 없습니다.** 가짜 기준 집단을 만들어 보여주면 사용자를 오도할 수 있으므로 시연에도 쓰지 않습니다.
- 대안: 이미 기획에 있는 **본인 과거 기록 대비 비교(제안 5, 7일 기준선)**. 선행 특허에서도 개체별 기준선이 기본입니다.
- 향후 확장: 사용자 동의를 받은 익명 통계를 모아 견종·크기별 기준 집단을 만든 뒤 제공. 이때는 층화에 필요한 개체 수와 분류 오류의 편향을 먼저 검증해야 합니다.

## 5. 후속 확인 목록
- [ ] Furbo·Petcube·Tapo 공식 페이지에서 기능·가격 재확인
- [ ] 림피드·펫페오톡 공식 소개 페이지에서 행동 종류와 입력(영상/소리) 확인
- [ ] TIPS, THE VC에서 반려동물 AI 기업 사례 직접 조회
- [ ] GRU 사용 사례 추가 검색, 또는 LSTM 비교 실험 여부 결정
- [ ] 논문 전문을 읽고 데이터 규모·평가 방식 확인


## 7. 행동 해석·보호자 조치 안내 기능 조사
| 서비스 | 확인된 내용 |
|---|---|
| Furbo Nanny | Nanny Chat으로 행동·건강·훈련 AI 상담(반려동물 전문 자료 검색 기반 답변). Instant Update에서 이상행동의 가능한 원인과 진정 조언 제공 |
| 킨포라 | 행동 인식, 건강 관련 변화 분석, 영양제·레시피·생활 가이드. 행동별 심리 설명과 대처 지침 제공 여부는 공개 자료에서 확인되지 않음 |
| PETLIBRO Scout | 행동 기록, AI 영상 설명, 일일 요약, Tobi AI 어시스턴트. 행동의 의미와 단계별 조치를 자동 연결하는 기능은 공식 자료에서 확인되지 않음 |
| Petcube | 반려동물 정보·건강 이력 기반 AI 상담, 카메라 없이 이용 가능 |

- 행동 해석과 보호자 조언은 경쟁 서비스에 이미 있어 독자적 기능으로 주장하지 않습니다.
