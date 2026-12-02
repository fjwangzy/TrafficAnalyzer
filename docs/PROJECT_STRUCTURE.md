> 2026-11-04 新增接收端三版本基准scripts/benchmark_egress_receiver.py、现场吞吐核对scripts/accept_pipeline_fps.py及缓存/批量写入/类别惩罚差分回归；完整.3候选与限制见FPS_RECEIVER_REGRESSION_20261104.md。

> 2026-11-04 新增scripts/benchmark_pipeline_transport.py与benchmark_association_gate.py、对应四进程视图/门控测试；实测与源码SHA记录于output/fps-optimization-20261104和FPS_OPTIMIZATION_LOCAL_VALIDATION_20261104.md。

# PROJECT_STRUCTURE.md — TrafficAnalyzer 当前项目结构

## 2026-12-01 PG轨迹导出

platform/app/services/trajectory_geojson.py负责只读快照查询、分批点读取及临时文件输出；trajectories API提供鉴权附件接口，Console轨迹研判提供单任务下载入口。platform/tests/test_trajectory_geojson.py及增量入库集成夹具覆盖导出。GeoJsonExportNode和SpatialFeatureSpool已从正式管道移除，仍保留历史独立工具测试。

## 2026-12-01 分模式分析工具

utils_local/flight_policy.py负责遥测模式策略，analytics_schedule.py负责处理帧调度及任务配置恢复，conflict_comparison.py仅供离线同车对事件窗口匹配。scripts/benchmark_analytics_modes.py复放固定检测输入，evaluate_conflict_cadence.py验证构造正例，collect_local_fps.py运行原生真实入口并隔离输出。新增回归test/test_analytics_modes.py和test/test_conflict_comparison.py；本机结果见FPS_MODES_VALIDATION_20261201.md。

## 2026-11-03 四进程与事件采样模块

services/PipelineEgress.py实现持久增量通道、只读发送帧、轨迹重建和归档worker；elements/RenderSnapshot.py为显示视图；nodes/EgressEvidenceNode.py保留图像owner并交付证据引用；utils_local/trajectory_sampling.py提供时间误差简化和全量统计摘要，track_message_codec.py提供大轨迹点数组的有界gzip传输，pipeline_processes.py管理故障清理。现有MissionTrajectoryArchive负责完整事实优先和最终采样；Platform沿用JSON字段入库、基于摘要聚合。检测入口仍为main_optimized.py；不是新增Platform微服务。测试与完整包说明见FOUR_PROCESS_SAMPLING_20261103.md。


## 2026-11-03 原生.2与轨迹IPC优化

GroundTrajectoryTrackerNode／TrackerInfoUpdateNode增加同值builtin坐标边界；test/native_trajectory_ipc_benchmark.py和native_track_scalar_equivalence.py复验完整历史传输及记录等价。新完整包说明/验证为NATIVE_DEPLOYMENT_2026.11.03.2.md、NATIVE_VALIDATION_2026.11.03.2.md；build_host_platform支持显式--readme/--validation-report，旧归档不覆盖。


## 2026-11-03 原生应用全量包

`deploy/native-platform/`包含统一traffic入口、现场配置/代理切换/监督进程/回退控制器及三spawn+共享内存runtime_smoke。`scripts/build_host_platform.py --native-release`从固定ARM64运行镜像生成完整独立应用包；`scripts/validate_native_release.py`派生根Compose隔离基础设施，`test/native_release_flow.py`验证原生私有运行库与真实DB/Console链路，控制器回归位于`test/test_native_platform.py`。现场操作见`docs/NATIVE_DEPLOYMENT.md`；不要求安装旧排查包或补丁。


## 2026-10-20 宿主Platform排查包

`scripts/build_host_platform.py`从固定ARM64镜像导出私有Python/CANN/动态库并校验依赖迁移基线；`deploy/host-platform/`保存原生加载器、FFmpeg入口和安装/检查/切换/回退控制器。`test/test_host_platform.py`覆盖路径映射、密码字面量、数据库IP变化拒绝及失败恢复顺序；现场操作见`docs/HOST_PLATFORM_RUNBOOK_20261020.md`。包不含模型/视频/生产凭据，安装后私有state记录现场连接与原Compose快照。

## 2026-10-19 Kafka离线诊断工具

`deploy/intranet/diagnose_kafka.py`为宿主机直接执行的独立单文件工具，通过现有部署入口在
Platform服务网络执行自身的只读探针；`KAFKA_DIAGNOSIS.md`包含一次采集、Java CLI对照及分支处理。
不改变应用启动路径、认证参数、业务消费组或offset；回归见`test/test_kafka_diagnostics.py`。

## 2026-10-19 全量打包与源码更新指南

`docs/RELEASE_PACKAGING_GUIDE.md`记录本地全量构建/封包、解压部署和源码prepare/apply/rollback。`package --app-source`内嵌经校验的app-package，发布根`application/app`从首次启动只读挂到`/app`；`source-compose.yaml`继续作为唯一源码挂载定义。全量包包含离线镜像及私有env，模型/视频只带清单；后续源码包不含镜像/私有env。

## 2026-10-18 宿主源码版与日志

- `utils_local/runtime_logging.py`：标准logging格式、轮转、脱敏及低频阶段等待诊断。
- `deploy/intranet/source-compose.yaml`、`upgrade_source.py`、`source_check.py`、`run_logged.py`：源码只读挂载、校验/切换/恢复、只读版本检查和容器日志采集。
- `deploy/intranet/console-runtime/entrypoint.sh`：Console只读资源的运行时配置生成、Nginx日志与轮转。
- `scripts/build_intranet_release.py app-package`：复用固定镜像生成可运行源码升级包，与原source准备包区分；原私有env、模型、视频和数据不进入包。

`deploy/intranet/console-image/start.sh`与`console-image-2026.10.18.3.yaml`用于独立Console镜像更新；只操作Console，不修改现有发布文件、不创建备份。旧console-fix为历史静态补充方式，当前交付改为镜像。

## 2026-10-17 内网临时数据库交付

`deploy/intranet/database/`保存ARM64数据库Dockerfile、扩展/schema初始化和来源SHA；
`compose.postgres.yaml`为根Compose+内网覆盖的最后一层，生成四服务发布拓扑。
`backup-db.sh`提供私有备份，`HIGHGO_CUTOVER.md`说明后续HG迁移；完整包另含.env.hg与docker-compose.hg.yaml。
`dist/traffic-analyzer-2026.10.17-intranet.3-linux-arm64.tar.gz`包含四个离线镜像和全部检查脚本，模型/视频归档独立复用。

> 当前状态：2026-08-05。本文描述 canonical 运行代码及 ADR-031 隔离的 Replay V2 shadow；已退役资产仅在“历史与保留边界”中列出。

## 1. 顶层结构

```text
TrafficAnalyzer/
├── run_platform.py                # Platform 根启动入口，本机与统一镜像共用
├── main_optimized.py              # 唯一生产检测入口：reader+detection / tracker+stats+kafka / show+save+flask
├── main.py                        # 本机调试入口，不作为生产入口
├── docker-compose.yaml            # 唯一本机完整 canonical 拓扑
├── Dockerfile                     # Platform + 检测器统一 CPU-compatible 镜像
├── Dockerfile.detector            # 独立检测器可构建备份，不进入 canonical Compose
├── requirements.txt               # 根检测管道依赖
├── configs/                       # Hydra、道路/车道与检测配置
├── elements/                      # FrameElement、TrackElement、EOF sentinel
├── nodes/                         # 检测、跟踪、标定、统计、冲突、Kafka 与展示节点
├── services/                      # 遥测源与 canonical Nginx/Kafka 辅助配置
├── utils_local/                   # 几何、轨迹、车道、单应性、运动补偿与冲突两图内容寻址保存工具
├── byte_tracker/                  # ByteTrack 实现
├── platform/                      # FastAPI 单体、Alembic、road9/TimescaleDB 访问与测试
├── console2/                      # React/Vite 正式前端
├── test/                          # 根检测、契约、脚本式回归与运行态 E2E
├── scripts/                       # ADR-019、重建、性能/soak/故障演练与原生 MPS 九源验收脚本
├── docs/                          # current-state 契约、ADR、任务与验收证据
└── test_videos/                   # 本机大文件视频/SRT/Cloud JSON 资产（通常不进 Git）
```

生产统一镜像把 Platform 与检测代码写入 `/app`，Compose 仅将 `weights/` 和 `test_videos/`
只读挂载到同名目录。Mac 开发态直接从工作树启动原生 Platform；两种模式下检测器都由
Pipeline API/Mission 在 Platform 所在环境按需启动，不随 Platform 自动运行。NVIDIA GPU
暴露仍是外部部署门禁。

## 2. 检测管道

`main_optimized.py` 组织三进程拓扑，`FrameElement` 逐节点富化，`VideoEndBreakElement` 必须沿全链透传：

```text
VideoReader
  → DetectionNode
  → ImageMotionEstimationNode
  → GroundTrajectoryTrackerNode
  → HomographyCalibrationNode
  → MotionCompensationNode
  → FlightGeoReferenceNode
  → PostTrackingWorldProjectionNode
  → TrackerInfoUpdateNode
  → SpeedEstimationNode
  → DirectionFlowNode
  → LaneDetectionNode
  → LaneAnalysisNode
  → TrajectoryNode
  → RoadMapMatchingNode
  → AutoLaneInferenceNode
  → ConflictDetectionNode
  → CalcStatisticsNode
  → KafkaProducerNode
  → ShowNode
  → VideoSaverNode / TccEvidencePublisherNode / FlaskServerVideoNode
```

关键目录：

| 路径 | 责任 |
|---|---|
| `elements/` | 帧、轨迹与 EOF 数据结构 |
| `nodes/VideoReader.py` | MP4/RTSP、固定 Runtime Road Map Bundle、SRT/JSON/MQTT 遥测注入；启用遥测时 fail-fast |
| `nodes/DetectionNode.py` | 当前 `hover_cruise_v1` 的 YOLO11-only 检测节点，输出已校验的 `detected_*` 与检测几何诊断 |
| `utils_local/detection_geometry.py` | 新旧profile共享的MPS安全bbox裁剪、字段对齐和非法几何过滤边界 |
| `utils_local/detection_tracking_evaluation.py` | 纯函数聚合 Stats/Track Complete/生命周期审计，输出检测→跟踪工程覆盖、分段和寿命口径；不冒充正式精度 |
| `utils_local/image_motion.py`、`nodes/ImageMotionEstimationNode.py` | 排除检测框后的背景 LK/RANSAC 图像运动估计；输出唯一关联 warp，不读取遥测/H |
| `nodes/GroundTrajectoryTrackerNode.py` | 地理参考之前的纯图像 ByteTrack，输出兼容 `tracked_*`/`id_list` 和显示轨迹；含离线 shadow |
| `nodes/FlightGeoReferenceNode.py` | ByteTrack 后计算逐帧绝对 pixel→ENU，并分别生成 geo/road/TCC 能力门禁 |
| `nodes/PostTrackingWorldProjectionNode.py` | 图像关联后立即分配稳定 `track_id`，唯一执行逐帧去畸变与可空 ENU/GCJ-02 投影；地图/地理质量不控制生命周期 |
| `nodes/TrackerInfoUpdateNode.py` | 累积所有成熟图像轨迹及同索引像素/时间/帧号/可空世界点；关联结束或 EOF 只发一次完成事件 |
| `nodes/DetectionTrackingNodes.py` | 仅 `hover_only_legacy` 回滚使用的旧 YOLO+ByteTrack 组合节点 |
| `nodes/HomographyCalibrationNode.py`、`nodes/MotionCompensationNode.py` | pixel→ENU、GCJ-02 展示坐标与无人机运动补偿 |
| `nodes/RoadMapMatchingNode.py` | 基于 `lane_verified` 车道面、航向、拓扑和连续性的正式匹配 |
| `nodes/Lane*`、`nodes/AutoLaneInferenceNode.py` | 视觉/自动候选，仅辅助质量检查，不覆盖已发布地图 |
| `nodes/ConflictDetectionNode.py` | 路径交点 TTC/PET、同一时空占用与证据评分 |
| `nodes/KafkaProducerNode.py` | live 生成 canonical Topic；`replay_v2` 生成稳定 SourceProfile-scoped V2 Topic、瘦 Stats 与封存 journey |
| `nodes/TccEvidencePublisherNode.py` | 等待真实 `ShowNode.frame_result`，固化原图/检测器输出后按同一 live/V2 profile Topic 选择器可靠发布 TCC；证据侧禁止重绘 |
| `services/MissionTrajectoryArchive.py` | 外部 durable segment spool、自然 EOF 原子封存、保守 ReID、冻结速度、行为派生和事件保真采样 |
| `utils_local/replay_topics.py` | V2 稳定 Topic、消费者正则和消费者组唯一命名边界 |
| `scripts/run_replay_v2_acceptance.py` | 五源原生 MPS 串行验收、自然 EOF、Kafka/V2 PG 对账、canonical offset 防串线与容量/延迟盘点 |
| `scripts/accept_xqh_hover_departure.py` | xqh MPS全尾段、检测几何、三类轨迹对齐、坐标残差、显示和EOF工程门禁 |
| `scripts/compare_xqh_bytetrack.py` | xqh 400–430s 同检测输入的新旧 ByteTrack 关联密度、碎片 ID、寿命与 Mahalanobis shadow 门禁 |
| `scripts/build_xqh_trajectory_comparison.py` | 从历史异常帧与最终生产ShowNode帧生成确定性前后对比图 |
| `services/TelemetrySubscriber.py` | DJI Cloud API MQTT 实时遥测 |
| `services/TelemetryFileReader.py` | JSON/TXT 离线遥测 |
| `services/SrtTelemetryParser.py` | DJI SRT 帧级遥测，严格 offset/tolerance |

## 3. Platform 单体

```text
platform/
├── alembic/
│   └── versions/                  # 当前唯一 head：20260728_0020
├── alembic_replay_v2/             # 独立版本表/迁移轨道，当前 head：20260805_rv2_0003
├── app/
│   ├── main.py                    # lifespan、路由、strict readiness、HLS 受控挂载、WebSocket
│   ├── core/
│   │   ├── config.py              # local/uat/production 配置和 UAT fail-closed 校验
│   │   ├── pipeline_options.py    # frame_stride 默认值、范围与启动期统一校验
│   │   └── database.py            # road9、Alembic、async session
│   ├── middleware/auth.py         # REST Bearer + 媒体/WS HttpOnly Cookie + active-user 回查
│   ├── api/v1/                    # auth、dashboard、survey、mission、pipeline、video、enforcement 等
│   ├── kafka/
│   │   ├── consumer.py            # earliest、手动 offset、持久化后可恢复 dispatch
│   │   └── ws_manager.py          # 只允许 subscribe/unsubscribe，拒绝客户端 publish
│   ├── models/                    # 所有自建表使用 `uav_` 前缀
│   ├── schemas/                   # Pydantic 输入/输出合同
│   └── services/
│       ├── metric_store.py        # inbox、事实、死信、dispatch 状态机
│       ├── replay_v2_metric_store.py # 只写 uav_replay_v2_* 的事务消费适配器
│       ├── replay_repository.py   # sealed Mission 列表与 T+ 窗口查询
│       ├── audit_service.py       # `uav_audit_logs` 持久审计
│       ├── pipeline_manager.py    # 子进程/端口/资产/RTSP allowlist 与生命周期
│       ├── runtime_capabilities.py# trajectory/geo/road/tcc 四层运行能力与原因规范化
│       ├── survey_service.py      # 测绘、证据、量算、六项复核门禁
│       ├── mission_orchestrator.py# Mission/Pipeline 调度和终态同步
│       ├── road_context.py        # 路口级 lane_verified 地图选择与纯Lane/Link Runtime Bundle
│       └── ...                    # dashboard、alert、enforcement 等领域模块
├── tests/                         # 单元、契约和显式 PostgreSQL/TimescaleDB integration
├── pyproject.toml                 # 应用与 dev 依赖、Ruff/pytest 配置
```

Platform 唯一数据库是 PostgreSQL connection database `road9` + TimescaleDB。当前 Alembic 单 head 为 `20260728_0020`，`uav_message_inbox` 记录事实处理和可恢复派发状态。

## 4. Console2

```text
console2/
├── index.html                     # `zh-CN` 正式页面元数据
├── nginx.conf                     # 8GB 上限、API/WS/HLS 代理、安全头与缓存策略
├── vite.config.mjs                # 业务域 lazy chunk、vendor 分组与 bundle budget
└── src/
    ├── RouterApp.jsx              # 路由、认证守卫、ErrorBoundary、lazy pages
    ├── App.jsx                    # 实时监测；暂停冻结 WS/REST/可见时间
    ├── auth/AuthContext.jsx       # REST token 与媒体 Cookie 会话生命周期
    ├── hooks/useWebSocket.js      # Cookie 鉴权 WebSocket，不在 URL 携带 token
    ├── lib/api.js                 # REST 客户端与统一错误处理
    ├── lib/amap.js                # 高德 JS API 2.0 Loader 与运行时配置
    ├── config/features.js         # UAT 默认关闭 Demo 治理
    ├── components/                # AppShell、地图、共享可访问组件
    │   └── ReplayStage.jsx        # sealed Mission 的地图/像素平面、sample-and-hold 与 gap 隐藏
    └── pages/                     # dashboard、survey、mission、insight、enforcement、admin
```

`IntegrationPage.jsx` 与正式管理页面物理分离；默认 `VITE_ENABLE_DEMO_GOVERNANCE=false` 时不进入可执行 UAT 能力和构建 chunk。

## 5. 本机 canonical 拓扑

根 `docker-compose.yaml` 是生产发布的唯一完整拓扑；Apple Silicon 开发态由
`scripts/mac_local_platform.sh` 原生启动 Platform：

| Service | 端口 | 责任 |
|---|---:|---|
| `road9` | 5432 | PostgreSQL + TimescaleDB，稳定卷 `traffic_road9_data` |
| `kafka` | 9092 | Apache Kafka KRaft |
| `platform` | 8000 | FastAPI 单体 |
| `console2` | 8009 | React SPA及API/WS/媒体代理 |
| `init-db`（内网覆盖） | 无 | 一次性迁移，成功后Platform启动 |
| `kafka-ui` | profile `ops` | 可选运维 UI |
| detector | 本地子进程 | Mac 开发使用原生 arm64/MPS；内网生产容器使用Linux amd64/310P3（其余发布档按显式配置） |
| `nvidia-mps` | profile `gpu-only` | 可选 NVIDIA CUDA Multi-Process Service；不是 Apple Metal/MPS |

不得新增第二套完整 Compose、旧 PostgreSQL、旧/实验 TimescaleDB、InfluxDB/Telegraf/Grafana 运行服务或旧 Topic fallback。

## 6. 验证与发布门禁

| 路径 | 说明 |
|---|---|
| `.github/workflows/uat-code-gates.yml` | Platform/Console 测试、构建预算、Ruff、canonical 契约、ADR strict、whitespace |
| `test/` | 根级 pytest、脚本式管道回归与运行态 E2E；分类和执行方式见 `test/README.md` |
| `scripts/audit_adr019_retirement.py` | current-state 静态合同与本机证据审计 |
| `scripts/validate_adr019_local_retirement.py` | canonical 容器、road9、Topic、旧存储隔离与恢复/soak 证据 |
| `test/test_pipeline_inter_xqh.py` | 真实 4K MP4 + DJI SRT 的 56 项管道回归 |
| `scripts/run_native_mps_replays.py` | Apple Silicon 原生 MPS 多源检测、Kafka 直采、轨迹/TCC 诊断与断点续跑 |
| `scripts/run_replay_v2_acceptance.py` | 隔离 Replay V2 五源回放、稳定 Topic、PG/Kafka/canonical offset、消息/存储/延迟门禁 |
| `scripts/analyze_detection_tracking_coverage.py` | 只读分析既有回放 JSON，生成 `uav.detection-tracking-evaluation/v1` |
| `platform/scripts/inventory_trajectory_replay.py` | 清理前按固定 SourceProfile 只读盘点 canonical 轨迹、统计、冲突、遥测、证据和 Inbox 影响范围 |
| `platform/scripts/build_demo_channelized_maps.py` | YCX 按需只读导入、九源影像配准、四路口质量门禁和不可变地图发布 |
| `platform/scripts/finalize_demo_replay_batches.py` | 对账后创建 completed Mission，并固化视频/遥测/模型哈希与地图 lineage |
| `platform/scripts/verify_gcj02_demo_replays.py` | 默认九源/100 条严格对账；也支持显式 SourceProfile 和最小样本数的技术演示抽检，始终执行旧坐标拒绝与 GCJ-02/ENU 一致性检查 |
| `scripts/mac_local_platform.sh` | 以用户级 launchd 启停原生 macOS Platform，并强制检测子进程使用 MPS |
| `docs/test_report_five_source_trajectory_tcc_full_flow_20260721.md` | 五源轨迹检测、Console 回放、TCC 三图证据全流程验收 |
| `docs/test_report_five_source_regression_20260725.md` | 五源原生 MPS 自然 EOF、Kafka/road9 对账、控制面与真实浏览器整体回归 |
| `docs/runbook_trajectory_data_reset_and_replay.md` | GCJ-02 数据清理、渠化地图发布、MPS 重跑、样本验收、对账门禁与单源回滚 Runbook |
| `docs/runbook_hover_cruise_tracking.md` | 巡航/悬停融合的本机运行、xqh 验收、质量诊断、回滚与生产数据门禁 Runbook |
| `docs/UAT_FULL_REVIEW_2026-07-17.md` | 发布前全量审查、修复状态和延期门禁 |

## 7. 历史与保留边界

- `services/influxdb_data` 只按 ADR-019 retention manifest 保留 7 天，禁止挂载、读取、迁移或校验内容；到期清理只能使用固定 allowlist 脚本。
- `traffic-fly-console` 已退出运行、Compose、Nginx 和发布构建；当前工作树中的删除属于用户既有状态，本轮不恢复、不提交兼容层。
- 旧 Grafana、Telegraf、InfluxDB、旧 Platform 微服务和无 `uav_` 前缀 Topic/channel 只可出现在明确标记的历史文档或审计证据中。
- Docker/镜像 pin、SBOM/签名、共享 UAT secret/TLS/SASL、容器最小权限/healthcheck 属于下一阶段门禁；本文不把它们标记为已完成。
## 2026-07-23 巡航跟踪模块

- `utils_local/flight_motion.py`：共享飞行状态机与速度/航向派生。
- `nodes/DetectionNode.py`：仅 YOLO 检测。
- `utils_local/image_motion.py`、`nodes/ImageMotionEstimationNode.py`：只从背景图像估计 previous→current warp。
- `nodes/GroundTrajectoryTrackerNode.py`：地理参考前的纯图像 ByteTrack、图像 ID/显示历史，以及默认关闭的离线 legacy shadow 对比报告。
- `nodes/FlightGeoReferenceNode.py`、`nodes/PostTrackingWorldProjectionNode.py`：ByteTrack后基于当前帧视频/SRT矩阵生成世界事实与分层质量；PostProjection是唯一坐标转换所有者，不得读取路网门禁或反馈修改图像ID。
- `test/test_speed_estimation_coordinate_contract.py`：锁定所有profile仅消费逐帧ENU、当前H不重投历史且禁止像素速度回退。
- `utils_local/cruise_evaluation.py`、`scripts/evaluate_cruise_tracking.py`：未来外部项目提供批准真值时的可选只读评测入口；本项目不生成、预标注或审核真值。
- `utils_local/cruise_acceptance_package.py`：只读校验外部资产、内容哈希、Mission/帧 lineage、拍摄包线和真值来源，不构成人工标注工作包。
- `docs/templates/cruise-acceptance-package-v1.json`：仅供未来外部批准真值接入时参考的只读输入示例；不作为本项目采集、预标注、标注分派或复核工作流。
- `docs/generated/xqh-current-cruise-evidence-*.json`：当前 xqh 负样本的内容寻址包和生产证据缺口，不代表准确率通过。
- `scripts/accept_xqh_hover_departure.py`：真实 xqh 840s–EOF 的 MPS 工程验收，输出性能、飞行阶段、正式质量隔离、shadow、EOF 与可视证据；明确不替代带真值生产准确率门禁。
- `scripts/compare_xqh_bytetrack.py`：每个采样帧只执行一次 YOLO，将相同检测输入交给固定提交基线与当前 tracker；默认门禁中心密度相对基线、碎片 ID 和观测寿命，并明确不计算 IDF1/HOTA。
- `scripts/validate_adr019_local_retirement.py`、`scripts/audit_adr019_retirement.py`：本机实时拓扑证据与 ADR-019 strict 10/10 审计。
- `test/test_adr019_runtime_evidence.py`：ADR-019 当前拓扑、历史清库证据和严格审计组合回归。
- `platform/scripts/backfill_cruise_registration_lineage.py`：从指定 selected capture frame 与 verified lanes dry-run/回填 visual registration 位姿、相机哈希和地图覆盖；不修改 H、车道或发布状态。
- `platform/alembic/versions/20260723_0019_cruise_tracking.py`：FlightSegment、profile 与运行质量谱系。
- `docs/runbook_hover_cruise_tracking.md`：当前阶段长期运维、自动化工程验收与精度非声明边界入口。

# 2026-07 路口渠化项目化扩展

- `platform/app/services/intersection_video_discovery.py`：1Hz 悬停发现、WGS84→GCJ-02 坐标边界与候选距离置信度。
- `platform/app/api/v1/calibration.py`：路口项目、统一视频接入/确认、工作台聚合与标定检查接口。
- `platform/alembic/versions/20260722_0018_intersection_video_ingestion.py`：项目、接入任务、分段绑定和检查审计迁移。
- `console2/src/pages/IntersectionProjectPages.jsx`：项目库、双入口向导、项目工作台和接入确认。
- `console2/src/lib/channelizedEditorGeometry.js`：固定影像姿态矩阵、曲线采样、编辑历史、parameterized/freeform 模型、四进口模板及正式 Feature 生成。
- `platform/app/services/channelized_editor_geometry.py`：服务端姿态组合、尺度归一矩阵一致性校验和旧请求兼容边界。
- `platform/tests/test_channelized_editor_geometry.py`：姿态/逆变换、类型化模型、Feature 类型和错误矩阵拒绝回归。
- `platform/tests/test_channelized_map_editor_api.py`：拟合接口的姿态重算、几何拒绝、Feature 持久化、发布不可变及服务端派生来源链回归。
- `docs/ROAD_ANNOTATION_UPGRADE_ACCEPTANCE_20260803.md`：两期计划的逐项验收矩阵、崇华路实证、自动化门禁与精度边界。

## 内网发布新增入口（2026-10-15）

- `deploy/intranet/`：根 Compose 薄覆盖、生产 Dockerfile、现场操作/预检/初始化、Topic ACL、无密码模板。
- `deploy/highgo-reference/`：参考项目国密连接资料及完整 x86_64 驱动归档；构建只将其中 19 个 libpq/依赖库装入 AMD64 生产镜像。
- `utils_local/ascend_detector.py`：pyACL YOLO11 OM 后端与资源清单校验。
- `scripts/build_intranet_release.py`、`scripts/convert_ascend_models.py`：固定版本镜像构建/打包与独立模型转换。
- `docs/DEPLOYMENT_INTRANET.md`、`docs/DEPLOYMENT_INTRANET_VALIDATION.md`：部署操作与本次验证边界。
- `console2/src/lib/minemap.js`：内网SDK加载及共享覆盖物边界，支持工作台、轨迹回放和渠化/正射影像预览；`amap.js`按运行配置选择生产MineMap或本地高德。

2026-10-16内网交付：`deploy/intranet/compose-bootstrap.sh`提供离线首次准备；发布根`docker-compose`入口、生成的单Compose及私有`.env`支持解压后启动。Console内置代理统一8009，独立Nginx服务已移除；生产YCX同库xinchan、schema road11，只读。

2026-10-17：platform/app/core/doris_connection.py提供外部Doris SELECT；timeseries.py集中实现显式幂等超表转换；
scripts/build_intranet_repair.py构建含私有Doris配置、离线PyMySQL和当前Console静态文件的累计现场修复，不在现场构建/下载。

2026-10-17 ADR-038：`platform/app/core/doris_connection.py` 统一外部SELECT/版本/WKT；
`platform/app/services/ycx_road_import.py`、`dashboard_situation.py` 仅读Doris路网/指标；
`platform/tests/test_doris_live.py` 提供显式开启的公网只读对账，输出 `.runtime/doris-validation.json`。
瀚高连接适配保留给应用写链路及历史离线审计，不作为运行时路网/路况fallback。

2026.10.17-intranet.2：deploy/intranet/CHECK_TOOLS.md列出离线校验、导入、预检、初始化、状态/日志与ACL工具；
db_readonly_checks.sql提供新生产目标ycx_prod.drone的DBA只读检查，topic_acl.py同时进入ARM64镜像。


## 2026-11-04 增量轨迹后续工程验证

运行期短窗口关系、按受影响窗口的分页聚合、源片段摘要对账、生产路网关闭四进程的ACK后历史裁剪、GeoJSON落盘导出及固定Topic显式初始化/只读检查已实现。Replay迁移head更新为20261104_rv2_0007，所有运行态需验证共享回执/Replay迁移。普通启动不DDL、不创建Topic；旧数据与旧Topic保留。验证范围、历史隔离清理事故和未完成的现场/故障验收详见[增量轨迹进度](INCREMENTAL_TRAJECTORIES_20261104.md)；完整包按2026.11.04.2验收候选交付，不宣称已达到现场30%FPS目标。

2026-11-05诊断工具：`scripts/run_fps_audit.py`调用真实四进程入口并留存输入/源码清单与进程资源；`scripts/summarize_fps_audit.py`汇总窗口；`utils_local/detection_trace.py`供单进程节点剖析固定检测输入。完整口径见[FPS回归审计](FPS_REGRESSION_AUDIT_20261105.md)。

## 2026-11-06 客户验收工具

- scripts/seed_customer_acceptance.py：本机专用、幂等追加测绘与执法操作场景，并写独立来源CSV；不会清库或改生产配置。
- scripts/rebuild_egress_points.py：可信本机journal的只读校验及向新目录派生恢复，不发布Kafka事实。
- test/test_customer_acceptance_regressions.py：方向派生、点块完整性及受控恢复边界。

2026-11-13：utils_local/model_outputs.py提供模型输出投影；console2/src/components/ModelOutputs.jsx显示换道及执法输出；scripts/validate_model_outputs.py验证本机旧身份兼容及新增输出，构造输入在output/model-outputs-20261113/验收数据来源记录.csv独立记录。

2026-11-13：utils_local/trajectory_lanes.py提供独立于路网的稳定轨迹车道带模型，LaneChangeDetectionNode与完整/增量Mission归档共享算法；scripts/validate_trajectory_lane_outputs.py提供有界本机Kafka→PG→Replay→页面验证及独立构造来源记录。
