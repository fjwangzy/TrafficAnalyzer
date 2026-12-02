> 2026-11-04 .2接收端性能修复：磁盘完整轨迹配128点有界尾部缓存，旧水位回查；同增量包验证后批量落盘，journal/ACK/双EOF不变。关联类别惩罚按64行批量计算。详见FPS_RECEIVER_REGRESSION_20261104.md；现场3 FPS未验收。

> 2026-11-04 本机优化：P2通过freeze_egress_views一次冻结元数据，再分P3最小显示与P4原业务事实视图；P4在P3交接前已同步编码成独立bytes。保持原水位恢复/ACK/双EOF。位置门控仅批量执行同一二维计算，数值边界/异常保留原路径。详见FPS_OPTIMIZATION_LOCAL_VALIDATION_20261104.md。

> 2026-11-04 原生全量包增加console/html、nginx.conf与容器入口资源；Console容器/服务继续使用现场镜像，traffic在原配置快照后自动只读挂载本版资源，运行配置在容器可写目录生成。失败恢复原挂载/入口；Platform及检测器仍原生运行，数据库/消息契约与迁移门禁保持。

# ARCHITECTURE.md — TrafficAnalyzer 系统架构

## 2026-12-01 空间导出移至PG查询端

正式三worker及四worker入口移除GeoJsonExportNode/SpatialFeatureSpool派生导出，结束轨迹不再为GeoJSON累计驻留。Platform的PostgresTrajectoryGeoJSON按路口和Mission在只读一致性快照中分批读取既有轨迹点，生成临时文件并流式下载；不读取worker磁盘、不改变可靠归档和Kafka→PG链路。旧导出工具仅作历史独立测试保留。见PG_GEOJSON_EXPORT_20261201.md。

## 2026-12-01 分模式分析与调度

ImageMotionEstimationNode内的FlightModePolicy先分类遥测，FlightGeoReferenceNode复用FrameElement.flight_phase_snapshot，避免重复推进状态。auto_hover_off仅关闭视觉估计和关联warp，保留相邻参考图、地理锚点/位移及当前世界投影；telemetry_pose质量依据显式记录。该候选策略尚未通过真实xqh身份一致性门槛，默认always_visual。

TrackerInfoUpdateNode维护处理帧调度；位置/时间/轨迹/类别原始观测逐帧记录，派生投票、速度和冲突按独立间隔执行，默认均1。冲突执行帧强制刷新依赖；新轨迹按对象刷新，模式/质量/时间边界刷新。原生三进程手停优先通过reader EOF排空。生产换道开关同时控制在线和归档，Mission冻结配置供恢复。无新进程、Topic或DDL；见FPS_MODES_VALIDATION_20261201.md。

## 2026-11-03 Mac三进程显示边界有界化

Mac/MPS仍为reader、tracker、show三个worker。tracker完成全部业务计算、GeoJSON与Kafka/归档后，通过PipelineEgress.freeze_display_frame创建独立FrameElement显示快照，沿用图像共享内存及EOF。只复制ShowNode需要的轨迹ID、道路/速度标签、成熟资格、30点像素尾迹及显示association字段；保留帧级冲突/执法待发信封。分析端完整历史及归档不裁剪。四worker的通用freeze_frame仍保留统计所需元数据与坐标尾部；display_only仅供已完成分析的显示边界。详见LOCAL_FPS_REGRESSION_20261103.md。


## 2026-11-03 生产四进程与增量/快照边界

main_optimized.py按PIPELINE_EGRESS_ENABLED启用第四worker；生产原生新包默认true，Mac/MPS默认false。services/PipelineEgress.py负责tracker/show两路哈希序号包、fsync持久ACK、每批1024新增点/32批有界队列、事实与证据合流及双EOF。elements/RenderSnapshot.py为独立只读尾迹视图；显示帧不引用实时TrackElement，图像仍走原共享内存。nodes/EgressEvidenceNode.py在图像owner中编码原图/真实Show输出，仅传内容地址描述；第四进程验证文件/hash后发布。后台任何worker故障导致整管道失败，未确认数据不宣称送达，保留journal/incomplete并清理本管道Linux nonce前缀SHM；正常结束须等待归档和关键发送排空。

历史event-faithful/v2在第四进程先完整推导速度/事件/排队，再受时间插值误差约束采样。均值/P85用同UTC五分钟桶的完整速度精确频数摘要，复用TrackEvent.sampling JSON，平台聚合不再读取稀疏点速度，回放接口过滤内部摘要。仅新任务固化策略；消费异常优先最新的策略不变。完整行为与验证见FOUR_PROCESS_SAMPLING_20261103.md。


## 2026-11-03 完整轨迹IPC标量规范化

FrameElement的检测框在GroundTrajectoryTrackerNode边界输出Python int，TrackerInfoUpdateNode保留原运算顺序并将持久像素历史结果存为Python float，避免每帧完整历史在Queue feeder中逐NumPy标量归约。没有裁剪历史或改变三进程/数据契约、ID、H/ENU计算和质量门禁。进程级CPU包含后台feeder，阶段名不等同CPU归属；现场日志与队列对照见NATIVE_IPC_PERFORMANCE_20261103.md。


## 2026-11-03 生产Platform与检测器原生运行

新的完整原生ARM64包以独立Python3.11/CANN9用户态运行库启动Platform，Platform继续通过LocalPipelineExecutor拉起main_optimized.py三进程管道。native-platform控制器保存现场私有配置、原应用/Console代理快照，使用Linux subreaper监督进程及所有带本包归属标识的检测子进程；跨session停止及崩溃残留检查避免双写。Console仍在原容器，通过共享bridge访问宿主Platform；检测MJPEG只监听127.0.0.1，鉴权API/WS/媒体合同不变。数据库地址每次启动重新解析并核验实际DB_NAME/DB_SCHEMA和两个head；生产普通启动不执行DDL。详见NATIVE_DEPLOYMENT.md；现场NPU与性能待评估。


## 2026-10-20 用户授权的宿主 Platform 对照排查

新增独立原生排查包：Platform和其main_optimized.py子进程使用原ARM64镜像同版Python3.11/CANN9私有运行库直接在宿主运行，Console及数据库仍在Docker；Kafka/Doris沿用现场连接。宿主通过现有bridge IP访问数据库，Console代理至宿主bridge网关8000，不开放DB端口。入口保留DB/schema/head、认证/模型门禁及日志，切换失败尝试恢复原应用；显式init-db与普通启动分开。用户宿主UOS Server20/Python3.12.12不作系统Python升级或替换。短期排查例外不改变Mac原生MPS或原正式Compose；详见HOST_PLATFORM_RUNBOOK_20261020.md，现场NPU/兼容性/性能待验收。

## 2026-10-19 .4候选标签局部渲染

ShowNode沿用TCC徽标的ROI混合方式，仅复制/混合候选标签背景，避免每个候选重复处理整张4K帧；ROI包含原矩形右下端点，框、字、尾迹、透明度、顺序及原地输出不变。imshow=False时不再缩放未使用的本地窗口图，frame_result仍保留原分辨率供保存/证据/MJPEG。三worker、数值库线程、模型及抽帧配置不变；ARM像素等价、性能与累计.4包验证见DEPLOYMENT_INTRANET_VALIDATION.md，现场0.9FPS的新主瓶颈仍待新日志。

## 2026-10-19 .3就绪日志与小矩阵边界

VideoServer在Hydra配置后创建pipeline.video生命周期logger，只在真实监听socket已绑定并启动线程后报告MJPEG_READY；覆盖Platform沿用旧disabled启动参数的情形。Platform/子进程分别记录startup_contract/ready_contract=20261019.3，不改就绪门禁。二维影子门控保留Cholesky并以两行前代替代逐轨迹trtrs，避免小矩阵线程调度；数学距离、影子计数、正式关联与四维/正式Kalman更新保持。详情见DEPLOYMENT_INTRANET_VALIDATION.md。

## 2026-10-19 Hydra禁用视频就绪logger修复

Platform及Replay V2验收入口使用`hydra/job_logging=stdout`，随后由现有`configure_runtime_logging`统一格式和脱敏。Hydra的`disabled`模式会禁用导入时已创建的节点logger；仅重设root级别不能恢复，Linux fork还会继承该状态，导致VideoServer监听后无法发送MJPEG_READY。`none`模式也不会恢复先前被hydra_logging禁用的logger。保留真实就绪标记与超时门禁，不以进程存活或阶段完成代替就绪。详见DEPLOYMENT_INTRANET_VALIDATION.md。

## 2026-10-19 跟踪计算分段CPU诊断

ByteTrack沿用StageMonitor报告预测、距离矩阵、影子Mahalanobis及当前行/小矩阵求解、正式Kalman更新和分配后端；不改变正式关联/影子门禁。采样日志增加进程CPU时间、线程/亲和/配额与cgroup-v2限流累计计数；缺失诊断数据不得中断业务。watchdog在快速嵌套子阶段中仍可报告已慢的父阶段，退出状态区分completed/failed/interrupted。用户同基线更新选择直接复制宿主源码与校验清单，依赖/迁移变化仍走新的完整运行时发布。详见DEPLOYMENT_INTRANET.md。

## 2026-10-19 检测器就绪信号与共享内存所有权

Platform在完整脱敏后的stdout输入内识别MJPEG_READY，再保留4000字符诊断尾部；避免日志突发导致有效标记被尾部截断，真实就绪/120秒超时边界不变。POSIX父进程在创建三worker前启动resource_tracker，fork子进程共享清理注册表；reader/tracker只关闭句柄、show最后unlink，异常退出保留原清理机制。详见DEPLOYMENT_INTRANET.md。

## 2026-10-19 全量发布从首次启动挂宿主源码

全量封包将经校验的app-package置于`application/`，根Compose与内网/数据库/源码覆盖共同渲染为单文件；Platform与init-db均只读挂载`application/app`，Console静态资源同版。原有离线导入、资源校验、预检及显式init-db顺序保留，依赖与迁移基线记录在新ARM64镜像和APP_RELEASE中。后续prepare/apply复用原部署根，首次源码回退返回全量包基线；指南见RELEASE_PACKAGING_GUIDE.md。

## 2026-10-19 首页登记视频定位独立于路网

首页静态视频图标从登记来源的真实遥测取得录制位置，作为实时/最后遥测及路口坐标之外的显示定位依据。
生产ROAD_FEATURES_ENABLED=false和空RoadContext快照均不应隐藏具备真实录制位置的视频；停止检测只改变状态。
该位置在线程中由已有SRT/JSON读取器解析并缓存，不参与管道投影/地图匹配，也不自动恢复生产路网读取。
详见`WORKBENCH_SOURCE_MARKERS_20261019.md`。

## 2026-10-19 消费异常最新数据降级

正式与回放统一取消历史运输offset门禁。公共KafkaConsumerService在记录处理/提交异常时切受影响分区最新位置，
无记录上下文的解码/消费异常处理当前分配分区；broker不可达使用既有有界退避重连，重连后切最新。
正常记录继续事务入库后广播，异常位置与恢复offset保留日志，跳过积压不自动补回；完整性声明必须反映降级缺口。
此为用户明确选择的可用性优先规则，schema身份、鉴权及地理/道路质量门禁不放宽。

## 2026-10-19 本地回放消费恢复

MJPEG和Kafka指标是独立输出。回放Topic重建后的offset复用曾被inbox运输唯一约束阻塞，导致有视频无指标。
Replay V2改用message_id+内容哈希维护幂等，运输位置改普通索引，保留历史与原始offset；无需清库或跳消息。
独立迁移`20261019_rv2_0005`及真实页面验证见`MONITORING_INGESTION_RECOVERY_20261019.md`。

## 2026-10-18 内网应用源码与日志边界（ADR-041）

内网源码版复用固定ARM64运行时镜像，宿主`app/releases/<版本>/app`完整只读挂到`/app`；Platform与init-db共享同版源码，模型/视频与数据分别沿用独立挂载。Console静态资源和模板只读，启动生成内容使用容器内可写目录。源码切换只重建Platform/Console，不自动迁移数据库；依赖和迁移基线变化阻止源码升级。
Python标准logging负责时间/级别/PID/Pipeline/logger、凭据过滤及轮转。Platform作为检测器每个Pipeline文件的唯一轮转所有者，持续排空子进程stdout/stderr并保留docker输出；三个worker不竞争写同一轮转文件。低频阶段BEGIN/WAIT/END覆盖初始化、Ascend执行/NMS、分析、队列与显示输出。宿主日志根为DATA_ROOT/logs，容器TRAFFIC_LOG_DIR=/var/log/traffic-analyzer。部署过程及Nginx日志单独落盘。详见DEPLOYMENT_INTRANET.md。

## 2026-10-18 生产媒体与地图边界

生产Console通过同源鉴权`/api/v1/video/camera/{camera_id}`访问Platform，再由Platform代理容器内检测器端口；Mac开发保留注册的直连MJPEG。
MineMap CSS不得覆盖项目画布绝对定位；SDK/样式/服务/瓦片服务可显式分域配置，CSP和请求边界仅允许这些origin，无默认公网fallback。

## 2026-10-17 生产临时数据库（ADR-039）

intranet.3复用根Compose及两层内网覆盖，在同机运行ARM64 PostgreSQL17.10/PostGIS3.6.4/TimescaleDB2.28.2。
无人机写入ycx_prod.drone；Doris统一只读外部路网/路况。数据库无宿主端口，DATA_ROOT/postgres持久化；先数据库健康，再预检/init-db/应用。
主.env使用临时PG，.env.hg和docker-compose.hg.yaml保留HG目标；后续切换须备份与数据迁移对账。原生Mac road9/MPS边界不变。

> 2026-07-16 本机开发环境已按 ADR-019 完成纯净切换。本文中的旧链路段落仅是历史设计记录；
> 当前实现以根 `docker-compose.yaml`、Alembic `20260728_0020` 和 canonical `uav_*` 契约为准。

## 系统总览

TrafficAnalyzer 是智慧交通大项目下的无人机 AI 交通分析子系统。核心功能是从视频流
（MP4 文件或 RTSP 实时流）中检测车辆、跟踪轨迹、计算道路与车道指标、识别冲突和
形成可复核事件。目标态由无人机平台前端提供实时态势与历史查询，不再依赖 Grafana。

### 架构状态说明

- **本机已实施**：PostgreSQL 连接数据库固定为 `road9`，启用 TimescaleDB 扩展；
  无人机平台消息名和平台自建物理表名统一以 `uav_` 开头；废弃
  Kafka → Telegraf → InfluxDB → Grafana 链路。
- **数据边界**：不迁移任何旧 PostgreSQL、实验 TimescaleDB、InfluxDB 或 Kafka 历史数据；
  新 `road9` 仅由 migration 和管理员 seed 初始化，业务与时序事实从空数据开始。
- **生产边界**：本机实施不关闭生产镜像、秘密、TLS/SASL、HA、容量和 RPO/RTO 门禁。

```
┌─────────────────────────────────────────────────────────┐
│                    视频源（MP4/RTSP/摄像头）                │
└─────────────────────┬───────────────────────────────────┘
                      │ cv2.VideoCapture
                      ▼
┌─────────────────────────────────────────────────────────┐
│                   VideoReader (生成器)                    │
│  逐帧产出 FrameElement(source, frame, timestamp)         │
│  注入遥测数据 + 可选的固定 Runtime Road Map Bundle        │
└─────────────────────┬───────────────────────────────────┘
                      │ FrameElement
                      ▼
┌─────────────────────────────────────────────────────────┐
│                    DetectionNode                          │
│  YOLO11 检测 → detected_xyxy/conf/cls/model lineage      │
└─────────────────────┬───────────────────────────────────┘
                      │ FrameElement（带检测结果）
                      ▼
┌─────────────────────────────────────────────────────────┐
│             ImageMotionEstimationNode                    │
│  排除目标框的背景 LK/RANSAC previous→current 图像 warp     │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             GroundTrajectoryTrackerNode                  │
│  纯图像 ByteTrack：视觉补偿后 IoU + 类别软约束 + 真实时间   │
│  此边界禁止读取 H / ENU / 遥测 / 地图覆盖                  │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│ HomographyCalibration + MotionCompensation               │
│  按视频尺寸、相机参数与当前遥测生成逐帧 pixel→world ENU      │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│ FlightGeoReference + PostTrackingWorldProjection         │
│  稳定 track_id + 当前帧视频/SRT矩阵世界投影                 │
│  地理/路网质量变化不得结束、丢弃或拆分图像轨迹                │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             TrackerInfoUpdateNode                        │
│  维护 buffer_tracks 字典（TrackElement）                  │
│  车辆底部接地点 + 30帧业务类别滚动投票 + 逐帧轨迹累积       │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             SpeedEstimationNode                          │
│  带时间戳的 ENU 轨迹回归→车速(km/h)，不重复扣无人机速度    │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             DirectionFlowNode                            │
│  ENU 航向→左转/直行/右转/掉头分类+排队检测                │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             LaneDetectionNode（模型驱动，可选）           │
│  YOLO 分割模型检测车道标线/路面，仅产生候选几何           │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             LaneAnalysisNode（数据驱动）                  │
│  消费已验证匹配结果；候选几何不能覆盖发布地图              │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             TrajectoryNode                               │
│  输出 trajectory_enu_m + trajectory_gcj02               │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             RoadMapMatchingNode                         │
│  lane_verified 车道面 + 横距 + 航向 + 拓扑 + 历史连续性  │
│  有地图时输出正式匹配；无地图时透传检测/像素跟踪结果       │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             AutoLaneInferenceNode（轨迹驱动）             │
│  自动发现车道中心线和方向，仅输出质量辅助候选              │
│  不覆盖已发布地图，不生成正式 Lane ID                     │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             ConflictDetectionNode（默认启用）             │
│             LaneChangeDetectionNode（原始轨迹线）          │
│             EnforcementDetectionNode（冻结候选规则）       │
│  右转/左转机非 near-miss 证据漏斗 + 冲突点 ENU/GCJ-02 输出 │
│  同帧输出标定/轨迹/配对/预测/证据/去重/事件诊断漏斗         │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             CalcStatisticsNode                           │
│  cars_amount + roads_activity                            │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             KafkaProducerNode                            │
│  uav_statistics_{n} / uav_track_complete_{n}              │
│  uav_conflicts_{n} / uav_telemetry_{n}                     │
│  uav_enforcement_clues_{n} / uav_enforcement_clue          │
│  含方向流量/车道统计/车速/无人机位置/正式冲突计数与 TCC 诊断│
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│             ShowNode (supervision 库)                    │
│  圆角边框+ID+已验证渠化几何+车速标签+方向流量+轨迹尾迹   │
│  +候选质量辅助叠层+FPS                                   │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌──────────────────────────┐  ┌──────────────────────────┐
│  VideoSaverNode（可选）    │  │ FlaskServerVideoNode     │
│  写入 MP4 文件             │  │ MJPEG 流 → /video        │
└──────────────────────────┘  └──────────────────────────┘
```

## 进程模型（4 种入口）

### main.py — 单进程顺序模式

- **用途**：调试、理解管道逻辑
- **特点**：所有节点在同一进程内顺序执行
- **缺点**：YOLO 推理阻塞后续节点，吞吐量最低

### main_optimized.py — 三进程并行模式（唯一生产入口）

- **进程 1**：VideoReader + DetectionNode（CPU 读取 + GPU/MPS YOLO 推理，仅输出检测）
- **进程 2**：ImageMotion + GroundTrajectoryTracker(ByteTrack image-only) + Homography + MotionCompensation + FlightGeoReference + PostTrackingWorldProjection + TrackerInfoUpdate + Speed + Direction + Lane/Map + Conflict + CalcStatistics + KafkaProducer（CPU 密集）
- **进程 3**：ShowNode + VideoSaver + FlaskServer（渲染 + IO）
- **队列**：`FRAME_QUEUE_MAXSIZE` 默认 8，进程间通过 `multiprocessing.Queue` 传递 FrameElement；可按目标环境容量显式调整
- **健康检查**：下游进程通过 `get(timeout=10)` + `is_alive()` 检测上游崩溃并自动退出
- **为什么这样设计**：将 GPU 推理、CPU 计算、IO 操作分离到不同进程，利用多核并行
- **运动补偿位置**：MotionCompensationNode 在进程 2 中，位于 HomographyCalibrationNode 之后
- **历史**：整合了旧版 `main_stream_optimized.py`（2 进程 RTSP v1）和 `main_stream_optimized_v2.py`（2 进程 RTSP v2 + 健康检查）的特性

## 数据路径（本机 canonical 实现）

```
Backend (KafkaProducerNode)
  │ uav_statistics_{n} / uav_stats
  │ uav_track_complete_{n} / uav_track_complete
  │ uav_conflicts_{n} / uav_conflict
  │ uav_telemetry_{n} / uav_telemetry
  ▼
Apache Kafka KRaft
  │
  ▼
Platform Consumer (platform/app/kafka/consumer.py)
  │ 校验 canonical envelope / msg_type / message_id
  │ uav_message_inbox + 事实表同事务写入
  │ 成功后手动提交 Kafka offset
  │
  ▼
road9 / TimescaleDB
  │
  ├── REST 历史查询
  └── WebSocket uav_* channel → Console2

PipelineManager (platform/app/services/pipeline_manager.py)
  │ 管理检测管道生命周期
  │ POST /api/v1/pipelines → 启动子进程(python main_optimized.py)
  │ DELETE /api/v1/pipelines/{id} → SIGTERM → 10s → SIGKILL
  │ 后台监控任务: 每5s检查进程存活状态，return_code=0 记为 stopped，非零记为 error
  ▼
检测管道子进程: GPU推理 + CPU计算 + Kafka输出
```

上述路径是仓库当前实现。`Telegraf → InfluxDB → Grafana` 已按 ADR-019 从本机运行态、
依赖和部署中删除；后文出现该链路时仅是历史快照，不允许临时恢复、迁移核验或新增兼容。

### canonical 当前态：Kafka + PostgreSQL/TimescaleDB + 无人机平台

```text
无人机 AI 检测管道
  │
  ├── uav_statistics_{camera_id}       （周期态势指标）
  ├── uav_track_complete_{camera_id}   （完成轨迹）
  ├── uav_conflicts_{camera_id}        （冲突事件）
  └── uav_telemetry_{camera_id}        （无人机遥测）
          │
          ▼
Kafka（异步传输与削峰；Topic / msg_type 均以 uav_ 开头）
          │
          ▼
Platform Consumer（校验、幂等、路网 ID 关联、持久化）
          │
          ├── PostgreSQL database: road9
          │     ├── TimescaleDB hypertables
          │     │     ├── uav_traffic_metrics
          │     │     ├── uav_system_metrics
          │     │     ├── uav_telemetry_metrics
          │     │     ├── uav_track_points
          │     │     └── uav_conflict_events
          │     └── 事件与业务表
          │           ├── uav_message_inbox（消费幂等基线）
          │           ├── uav_drones / uav_video_sources / uav_telemetry_sources
          │           ├── uav_flight_plans / uav_missions / uav_pipelines
          │           ├── uav_track_events / uav_ai_events
          │           ├── uav_event_outbox / uav_event_delivery_attempts
          │           ├── uav_event_feedback / uav_dead_letters
          │           └── uav_evidence_packages / uav_evidence_items
          │
          ├── REST 历史查询 / 聚合查询
          └── WebSocket 实时广播
                ├── uav_intersection:{intersection_id}
                ├── uav_alerts
                ├── uav_alerts:{intersection_id}
                ├── uav_system
                ├── uav_telemetry:{drone_id}
                └── uav_calibration
                         │
                         ▼
                       console2
```

目标态约束：

- PostgreSQL 连接参数中的 `DB_NAME` 固定选择 `road9`；`road9` 是 database，不能自动解释成
  schema。旧 `ycx`/`road10` 调查结果只作为历史调查证据，不能覆盖本决策。
- TimescaleDB 与普通 PostgreSQL 表位于同一 `road9` 数据库，统一事务、权限、备份与审计；
  指标、遥测、轨迹点和冲突事件进入 canonical hypertable，轨迹摘要、AI 事件、可靠投递、
  反馈、死信和证据元数据进入 canonical 普通业务表。
- `uav_traffic_metrics` 统一通过 `grain_type`、`grain_key` 表达指标粒度：
  `grain_type` 取 `intersection`、`link`、`lane`，`grain_key` 分别保存对应的权威
  `inter_id`、`link_id`、`lane_id`。
- 历史态势读模型使用 `uav_traffic_metrics` 已类型化列做轻量投影，并按请求
  `granularity` 在应用层每桶保留最后一个观测；审计 `payload` 不进入批量查询，只允许为
  最后一个返回点补读 TCC 诊断。这样趋势轮询不会把活动轨迹、标注快照等大对象反序列化进
  Platform 进程。
- `uav_message_inbox` 是长期 canonical 消费幂等表，不是迁移期临时表。Consumer 必须在
  同一 PostgreSQL 事务内先登记 `(source_system, message_id)` 唯一记录、校验 payload hash，
  再写事实数据并回填 fact references/status；同时保留 Topic、partition、offset。其保留期
  必须覆盖系统允许的最大消息重放窗口。
- TimescaleDB hypertable 的唯一键因分区约束需要包含时间列，只能作为第二层防重；不得用它
  代替 `uav_message_inbox` 的跨时间消息幂等判断。
- 所有无人机平台拥有的 Kafka Topic、`msg_type`、WebSocket channel 和物理表名必须以
  `uav_` 开头。示例中的复数形式是目标契约，落库与接口文档必须保持一致。
- camera-scoped Topic 必须由统一 builder 使用“消息类别 + 显式 `camera_id`”生成；builder
  负责校验 `camera_id` 并选择 canonical 模板。禁止从一个 Topic 名通过字符串替换推导
  另一个 Topic，避免相似词、前后缀或自定义配置导致误路由。
- `track_complete`、`conflict`、AI event 和证据引用属于不可静默丢失数据。生产侧必须先写
  持久化 spool/outbox 再进入内存发送队列，只有收到 Kafka/下游确认后才清理；队列满、
  进程崩溃或 send 失败必须可重试和可告警。周期指标仅在契约明确允许有损时才可丢弃，且
  必须通过 `uav_system_metrics` 上报预期、已发/已收、丢弃量和 coverage。
- Kafka Consumer 必须关闭 auto commit。只有 `uav_message_inbox` 与全部事实数据在同一
  PostgreSQL 事务成功提交后，才可手动提交对应 offset；数据库失败时不提交，使消息能够
  重放。数据库已提交但 offset 尚未提交时的重复消费由 inbox 幂等吸收。
- Platform 每次 poll 至多取一条 canonical 消息，并给单条持久化最多 30 分钟的 poll 间隔。密集
  `uav_stats` 会在同一事务展开大量 Timescale 点；该设置避免事务尚未完成时 consumer group
  rebalance，但不改变数据库提交后才提交 offset 的顺序，也不放宽消息大小或 schema 契约。
- schema 或消息身份冲突属于永久错误：Consumer 先把原始 payload、hash、Topic、partition、
  offset 和原因耐久写入 `uav_message_dead_letters`，成功后才提交 offset；隔离写入失败仍 seek
  原 offset。该入站隔离表与 EventDelivery 的 `uav_dead_letters` 各自独立。
- `road9` 中既有的共享路网主数据、PostgreSQL 系统目录和 TimescaleDB 扩展内部对象不属于
  无人机平台自建表，不强制重命名；无人机平台只读引用时必须保存路网版本和权威 ID。
- 不再为 Grafana 或 InfluxDB 新增查询、面板、measurement 或兼容字段；可视化统一由
  `console2` 通过平台 REST/WebSocket 获取。
- 无人机档案、数据源、FlightPlan、Mission 和 Pipeline 期望状态必须持久化到 `road9`；
  当前内存 `DRONES/MISSIONS`、PID、进程句柄、打开的视频流和帧缓存只属于迁移/运行态，
  不得作为重启恢复真源。
- 规划统一事件总线使用 `uav_ai_events`，主平台回执使用 `uav_ai_event_feedback`；在其合同
  冻结前，现有分场景 Topic 继续承担检测管道内部传输，但迁移后的名称必须带 `uav_`。

#### 历史数据边界（不执行迁移）

下列内容只记录为什么旧数据不能安全回填。本机切换已决定不迁移、不备份、不核验旧内容，
因此运行时不提供转换器、兼容消费或迁移隔离表：

- `statistics` 类 point 的 `time` 可能是 Telegraf/InfluxDB 写入时刻，不必然等于视频帧
  观测时刻；`conflict` 类 point 也可能只保留 Consumer 写入时刻，而非冲突发生时刻。
- `track_complete` 历史数据存在把视频流相对秒误当 Unix 秒转换的风险，可能形成靠近
  Unix epoch（1970 年）的伪时间。此类值不得直接进入 `uav_track_events` 或
  `uav_track_points` 的业务时间列。
- 历史方案曾要求每条迁移记录保留 `source_time_raw`、`source_time_semantics` 和 `time_quality`；
  该方案已取消，本机不会生成此类迁移记录。
  `source_time_semantics` 至少区分 `event_time`、`write_time`、`stream_relative`、
  `unknown`；`time_quality` 至少区分 `verified`、`inferred`、`invalid`、`unknown`。
- 只有能由原消息字段、任务起始时间、视频时间轴或其他可审计证据证明的时间，才可写入
  `observed_at`/`occurred_at`。无法证明时，旧 `time` 只作为 `ingested_at`/原始审计信息，
  不得冒充业务发生时间。
- 异常轨迹先进入隔离区；仅当任务开始时间与流相对秒的组合关系可证明时才允许重建，且
  必须记录重建方法和 `time_quality=inferred`。无法重建的记录保留隔离，不参与业务时序
  聚合、轨迹排序或事件 SLA 计算。
- 历史 `statistics` 可能同时经 Telegraf 和 Platform Consumer 写入。两条路径不是两份独立
  观测，迁移时必须按 source writer、原 Topic/partition/offset、message ID 或可审计指纹
  识别重复；不能把两边记录简单相加。缺少可靠关联键时，应选择并记录权威来源，将另一侧
  仅用于对账，并降低迁移质量标记。

上述内容是已取消的历史迁移风险分析，不再形成回填任务、转换器或对账门禁；本机新库从
空数据开始，任何旧时间字段都不会进入 `road9`。

旧资产只保留 7 天且不再挂载。到期后通过
`scripts/purge_adr019_legacy_storage.py` 的固定 allowlist、到期校验和显式确认人工清理；
严禁把这些资产导入新 `road9`。

根 `Dockerfile` 是 Platform 与检测器的统一镜像：Platform 包、Alembic、
`main_optimized.py`、检测节点、配置和遥测实现一并写入 `/app`。镜像构建安装
`platform/pipeline-requirements.txt`，并通过 `platform/pipeline-constraints.txt` 锁定
`numpy<2`、`torch==2.2.2` 和 `torchvision==0.17.2`。权重与视频不进入镜像，Compose
只读挂载到 `/app/weights` 和 `/app/test_videos`；`PIPELINE_PROJECT_ROOT=/app`。镜像和根
Compose 只用于生产发布，不是 Mac 开发启动入口。
生产 Compose 固定 `DEPLOYMENT_MODE=production`，并要求显式提供数据库密码、JWT secret、
管理员初始密码与 CORS allowlist；开发默认凭据不能进入容器发布态。

Platform 启动只初始化 PipelineManager，不自动创建检测任务。Pipeline API 或 Mission 调度
只依赖 `start / inspect / stop` 执行 seam；`LocalPipelineExecutor` 在 Platform 所在操作系统
创建 `main_optimized.py` 进程组。Apple Silicon 开发态 Platform 与检测器都运行于原生
macOS arm64；生产发布态二者都运行于 Linux 容器，不跨主机委派。启动命令追加
`hydra/job_logging=disabled`；检测器 stdout/stderr 持续 drain 并保留尾部用于异常诊断。multiprocessing
子进程若发现 `FileHandler` 目标不可写，会移除 file handler 并降级到 console。

旧的独立检测器构建定义保存在 `Dockerfile.detector`，仅作为可构建备份，不属于 canonical
Compose。Docker Desktop 普通 Linux 容器不具备 macOS Metal/MPS 后端，不能通过
`platform: linux/arm64` 或 `device=mps` 获得 Apple GPU。生产通过构建系统选择目标架构和
CPU/CUDA 设备；NVIDIA GPU/CUDA 和生产镜像 pin 仍是外部门禁。

### Apple Silicon 原生 MPS 回放

Mac 开发机不得用 x86_64/Rosetta Python 承担 YOLO 推理。仓库通过
`scripts/bootstrap_native_mps.sh` 使用原生 arm64 `uv` 创建隔离的
`.venv-mps`，按 Platform 检测器约束安装 PyTorch，并强制验证
`platform.machine() == arm64`、`torch.backends.mps.is_built()` 和
`torch.backends.mps.is_available()`。环境检查未通过时，不允许静默降级到 CPU。

交互式开发使用 `scripts/mac_local_platform.sh up`。脚本先 fail closed 验证 Darwin、arm64、
`mps.is_built()` 与 `mps.is_available()`，然后以用户级 `launchd` 运行 `run_platform.py`，注入
原生 `.venv-mps`、`PIPELINE_DEVICE=mps`、默认 `PIPELINE_IMGSZ=960`、
`PYTORCH_ENABLE_MPS_FALLBACK=1`、持久证据目录 `.runtime/survey` 以及本机 road9/Kafka 地址。
外部 Doris 路网/路况只读连接由 Git 忽略且权限为 `600` 的 `platform/.env` 持久化，并在 uvicorn 从
`platform/` 工作目录加载 `Settings` 时读取；启动脚本不得注入空 `DORIS_*` 覆盖该文件。
本机证据目录不得回退到 `/tmp`；`uav_evidence_items.storage_key` 与内容寻址对象必须成对保留，
切换运行拓扑时先以非破坏方式导入既有证据卷，不能只复用 road9 元数据。Platform 创建的检测器是同一
macOS 环境中的进程组，因此 REST、Mission、MJPEG 与进程生命周期都保持本地回环，不需要
agent、token、路径翻译或 `host.docker.internal`。`status|logs|stop|restart` 由同一脚本管理。
Platform 全局 `PIPELINE_FRAME_STRIDE` 与检测器基础配置默认均为 `3`；每次交互式启动可由
Mission/Pipeline 请求的 `frame_stride=1..30` 覆盖。显式值随请求进入 Mission snapshot；未显式
指定时由 Platform 全局设置解析。`PipelineManager` 校验并注入子进程 `FRAME_STRIDE` 后，将实际值
写回 Mission snapshot 并随 Pipeline 资源回显，Console2 不维护
另一套运行默认值。30 FPS 源的 `stride=3` 表示约 10 个处理帧/秒，不表示 3 FPS。
`run_platform.py` 使用 `os.execvpe` 原位替换为 uvicorn，使 launchd/Docker 直接拥有服务进程；
不得恢复为 `subprocess.call` wrapper，否则 `launchctl remove` 只会终止外层进程并遗留多个连接
同一 `road9` 的 Mission 调度器，进而把另一实例的存活 Pipeline 误判为
`pipeline_runtime_missing`。本机脚本按 launchd owner PID 与精确 uvicorn 命令双重检查单实例；
发现重复实例时 `up/status` fail closed，不得继续提供误导性的 ready 状态。停止与重启必须等待
服务端口释放且同命令进程归零后再返回。

`scripts/run_native_mps_replays.py` 是本机批量验收入口：检测器在宿主机 MPS 上串行运行，
通过 `localhost:9092` 向开发 Kafka 发送 canonical 消息，并通过
`POST /api/v1/pipelines/register` 把外部进程登记到 Platform。运行器直接消费每次运行的
`uav_statistics_*`、`uav_track_complete_*`、`uav_conflicts_*`，按 `pipeline_id`
隔离并在 `output/native-mps/<run>/` 保存完整轨迹、TCC 事件、性能样本和汇总。
原生 Platform 继续独立消费同一 Topic 并写入 `road9`。
批处理显式关闭悬停车道标注快照，避免每秒把重复 JPEG 编入态势消息；真实 TCC 事件的
证据快照仍保留。交互式 Mission 默认继续开启悬停快照，车道标注流程不变。
批量入口也默认 `frame_stride=3`；可显式传 `--frame-stride` 调整，或改用互斥的 `--sample-fps`
按目标处理 FPS 推导。运行器拒绝会让相邻源时间超过 0.5 秒的采样配置，避免验收参数主动拆断图像关联；
不得把高 stride 结果作为模型精度证明。
批量入口与生产交互式检测均默认启用 AGL 三档 640/960/1280 自适应策略，130m 使用 960；
Platform 启动子进程时也显式传入 `detection_node.adaptive_imgsz.enabled=true`，避免父进程遗留环境
变量关闭生产策略。只有明确的诊断/基线复现才允许 `--no-adaptive-imgsz --imgsz=<size>`，且产物必须
标记为 fixed diagnostic，不能作为生产默认或与自适应结果直接宣称精度优劣。
每条 `uav_stats` 将 YOLO 单处理帧 `inference_ms` 与截至 Kafka 节点的
`pipeline_processing_ms` 分开，并携带 device、precision、model、有效 imgsz、AGL 档位和
frame_stride；同时携带 `recognition_diagnostics`，按源画面检测框统计 YOLO、当前输出轨迹、未关联
检测以及面积不超过 4096px² 的小目标覆盖。验收报告分别汇总检测 p50/p95/max、整帧 p50/p95/max、
处理 FPS 和 detector-to-track 工程覆盖；并汇总 `tracking_diagnostics.lifecycle`，任何
`same_id_mature_to_candidate_count>0` 都使回放失败。这些计数没有外部真值时不能解释为
precision/recall、IDF1/HOTA 或正式 ID switch。
`utils_local/detection_tracking_evaluation.py` 在回放后以纯函数读取这些 Stats 和 Track Complete
产物，按类别、小目标、源时间段和轨迹寿命生成 `uav.detection-tracking-evaluation/v1`；
`scripts/analyze_detection_tracking_coverage.py` 只做本地文件适配，不访问或改写 Kafka/road9。
工程覆盖仍不是逐检测关联 lineage 或正式精度，完整口径见
`docs/ADAPTIVE_DETECTION_TRACKING_ANALYSIS_20260730.md`。
高密度路口的 Stats 只提供实时渲染快照：active 与 candidate 合计最多 200 条，优先最新成熟轨迹，
并显式报告截断数；完整轨迹仍走 `uav_track_complete_*`，避免自适应高档增加检测数后触发 Kafka
默认 1MB `MessageSizeTooLargeError`。
运行器不得把 SourceProfile 目录中的历史 `road_data_version` 当作当前地图选择器；它按版本倒序
检查 `lane_verified` Runtime Bundle，并且只有包含当前 SourceProfile verified visual registration
的 bundle 才可登记 Pipeline，子进程 `ROAD_DATA_VERSION` 必须取自被选中的不可变 bundle。

默认目录包含 `inter_xqh` 1 源、`mp4new` 5 源和 `mp4new2` 3 源，共 9 个 SourceProfile；三组
`mp4new2` 复用既有海右路、礼士路、崇华路渠化地图，不创建假路口。TCC 验收只接受
`prediction_type=path_intersection` 且 `distance_m≈0` 的真实事件；0 事件是允许的业务结果，
不得通过放宽阈值制造正样本。

`finalize_demo_replay_batches.py` 与 `verify_gcj02_demo_replays.py` 支持重复传入 `--source`，用于
显式缩小技术演示回归范围；不传时仍按 9 源严格门禁。2026-07-22 用户将视频回归范围收敛为
2 条轨迹样本：已自然 EOF 的前 5 源保留并固化为 5 个 completed Mission（13,042 条轨迹），
第 6 源中止批次已按白名单清零，其余来源未运行。该抽样结果只证明演示链路，不替代生产全源回放。

批量验收的每个 SourceProfile 必须同时满足：检测进程返回码为 0、Stats 与完成轨迹均非空、
每条 Stats 都携带 TCC 漏斗诊断、且不存在不符合严格业务口径的 TCC 事件。若批量抽帧未产生
正样本，必须再通过正常 Mission 验证 `path_intersection + distance_m≈0` 及固定两图文件证据包，
不能把“0 事件”误报为链路未执行，也不能通过降低门槛制造事件。

Console2 Monitoring 只投放当前 Pipeline 的 active/completed/candidate 实时轨迹和当前尾迹。
离线时保持等待/空态，不读取 canonical 或 Replay V2 历史 journey，不加载 Mission，也不建立回放时钟；
历史复盘只能进入“智能研判 → 轨迹研判”页面。

### 检测器 MJPEG 地址登记与浏览器直连

Platform 通过 PipelineManager 启动检测器子进程时，每条管道分配独立 `VIDEO_PORT`，并按
`PIPELINE_VIDEO_BASE` 生成浏览器可访问的 `video_stream_url`。本机默认模板为
`http://127.0.0.1:{video_port}/video`；由 Platform 外部启动的检测进程必须在
`POST /api/v1/pipelines/register` 时显式登记同一地址。Pipeline 列表、详情和 Mission 聚合响应
都返回该字段。

Console2 的实时监控屏和无人机回放屏直接把登记地址用作 `<img src>`，视频字节不再经过
Vite 或 Platform：

```
Browser <img src="http://127.0.0.1:8101/video">
  → detector Flask MJPEG :8101/video
```

`/api` 和 `/ws` 仍由 Vite 转发到 Platform；Vite 不再配置 `/camera_*` 视频代理。
`/api/v1/video/camera/{camera_id}` 暂保留为兼容诊断端点，不属于 Console2 运行时数据路径。

Console2 监测页除处理明确的 `<img onError>` 外，还对 MJPEG 首帧设置 8 秒看门狗。
本地检测器只有在 `VideoServer` 完成端口绑定并输出 `MJPEG_READY` 后，Platform 才会把
Pipeline/Mission 标记为 `running`；默认等待上限为 45 秒，超时或子进程提前退出均按启动失败
收敛，避免把尚不可访问的视频地址提前暴露给浏览器。Mission 调度器对刚启动 Pipeline 的一次
临时查询缺失保留 15 秒确认窗口，窗口内继续观察，避免并发轮询把实际存活的检测器误判为
`pipeline_runtime_missing`；超过窗口仍不存在才进入失败终态。运行中的连接若仍未产生可解码首帧，
页面前 5 次按 3 秒间隔重建流连接，此后每 10 秒持续自动恢复，不再永久锁死错误态；已有
1280×720 等有效自然尺寸的画面不会被看门狗打断。飞行任务页和监测页
共享 `video_stream_url` 登记合同。UAT/生产必须把 `PIPELINE_VIDEO_BASE` 配置为浏览器可达的
HTTPS 地址模板，并在发布门禁中验证端口暴露、TLS 和网络访问策略；不得把本机回环默认值
直接用于远端浏览器。

监测页以运行中 Pipeline 的 SourceProfile 归属为展示真源：当 URL 指向同一路口已停止的
视频源、但该路口存在运行中的其他视频源时，Console2 会同步替换 URL 与查询范围后再展示
该 Pipeline 的 MJPEG，避免将一个视频源的画面与另一个视频源的统计、轨迹或事件混用。

### Console2 GCJ-02 地图投放

Console2 城市地图、实时监测和渠化地图编辑预览统一使用高德 JS API 2.0。底图和所有
`trajectory_gcj02`、`geometry_gcj02`、`position_gcj02` 坐标均为 GCJ-02，GeoJSON 顺序固定为
`[longitude, latitude]`。`trajectory_enu_m` 只参与速度、距离、TTC、PET 和拟合计算，不由浏览器
近似换算经纬度。缺失已验证地图或 GCJ-02 轨迹时显示真实空态，不回退其他底图或坐标契约。
Dashboard 选中运行中无人机后复用同一 AMap 实例进入车辆数字孪生模式，严格按当前
`pipeline_id + source_profile_id + intersection_id` 的 `uav_stats.active_trajectories` 增量维护车辆
Marker。正式 `lane_verified` 车道几何、可信 Link、车辆 GCJ-02 和纯像素轨迹分别形成车道级、
道路级、空间轨迹和像素覆盖仿真四级能力；停止线与渠化区域是独立增强层，缺失不抑制车道层。
只有像素坐标时，Console2 只在无人机位置、高度、近垂直云台航向和相机内参齐备时计算
显示专用的 3D 地面覆盖框，并明确标记 `telemetry_camera_footprint_approximate`；结果不得回写
Runtime/road9，不得形成 Lane/Link 或精度事实。开发态 `?twinPreview=1` 使用隔离的确定性 Mock
轨迹调整 3D 视角和密度，`dataMode=preview` 与真实 `live/controlled_replay` 分离。
像素覆盖模式使用高德卫星影像与 RoadNet 叠加；地图旋转角由云台偏航实时派生，使镜头前向
保持屏幕向上，车辆图标再扣除同一地图旋转角；但只要当前任务已有正式 Lane/Link 或车辆
GCJ-02，视角就固定为北向 3D，不允许相邻 Stats 的能力降级带动地图旋转。数字孪生首次取景
只使用当前车辆位置（纯像素模式使用相机覆盖框），不得把可能跨越上千米的完整路网几何或
历史尾迹纳入缩放范围；取景完成后以选中无人机为锚点，将其投放到地图屏幕宽度的 70% 位置，
为左侧详情面板保留可视中心；同一任务后续轮询只增量更新覆盖物，不再次移动相机。`zoom_factor` 遵循遥测/测绘统一语义
`effective_focal = focal_length / zoom_factor`，不得把小于 1 的缩放系数钳为 1 而放大地面覆盖。
数字孪生模式不渲染无人机地图标记的 hover 详情卡，详情统一由左侧上下文面板承载；选中无人机
Marker 固定在车辆覆盖物之上，退出数字孪生后恢复 hover 卡片，且该模式切换不得重建 AMap 实例。
左侧飞行窗口双击复用既有监控深链进入 `/monitoring`，必须携带当前任务的
`intersection_id + source_profile_id`；监控页在 Source、Drone、Pipeline 查询完成前不得用演示源
改写该深链，避免把当前无人机切换成默认监控对象。
镜头跟随、相机尺度和覆盖框仍只是无 GCP 时的显示近似；不得为消除卫星视觉偏移而把车辆
吸附到道路、楼体边缘或候选 Lane。
Console2 在配置了 `AMAP_SECURITY_JS_CODE` 时，于 Loader 执行前设置
`window._AMapSecurityConfig.securityJsCode`；未配置时仅使用 Web Key，仍尝试由浏览器直接连接
高德。Vite 与 Console Nginx 均不提供 `/_AMapService` 代理。安全密钥可选是 2026-07-22 用户明确
接受高德警告或拒绝风险后的部署取舍；配置安全密钥时它会暴露给浏览器，所有入口仍应使用高德
控制台域名白名单限制调用来源。
左侧实时态势主卡展示最近一条有效 `uav_stats.active_trajectories` 的数量；统计超过新鲜度
窗口时显示无实时数据，不再把拥堵指数作为该主卡的展示指标。
底部实时数据时间轴默认收缩为 12px 感应条，鼠标悬停或键盘聚焦时展开，移出或失焦后
自动收回；暂停与恢复实时数据的行为不受收缩状态影响。

需要地图匹配或车道级研判的 Pipeline，只接收启动时固定的
`RUNTIME_MAP_BUNDLE_JSON`。Bundle 必须引用不可变的 `lane_verified` 版本，包含 GCJ-02/ENU
几何、拓扑和本地稳定车道键；运行中禁止热切换。未绑定路网的 Pipeline 不设置该环境变量，
以 `road_context_status=missing`、`quality_status=degraded` 运行检测、图像跟踪和轨迹输出，
不得传入空对象伪装 Runtime Bundle。
宿主机外部检测进程可通过 `POST /api/v1/pipelines/register` 登记无图模式；地图缺失只关闭
道路分析，不关闭图像轨迹生命周期或完成事件。
`HomographyCalibrationNode` 只使用视频尺寸、相机参数与同步遥测生成当前帧矩阵；Runtime Map
Bundle不得提供、替换或修正世界投影矩阵。`MotionCompensationNode` 以SRT起始位置或显式设备锚点
为位移零点；车辆底部接地点在每一帧使用该帧矩阵与位移累积为
ENU/GCJ-02，不允许在轨迹结束时用末帧矩阵重投整段历史。像素轨迹是基础业务事实；它不能
凭空进入地图或产生车道级统计，但必须独立形成活动/完成轨迹。

### Nginx 视频流兼容入口

```
http://localhost:8009/camera_{n}
  → proxy_pass http://traffic_analyzer_camera_{n}:8100/video
```

该路由只为旧客户端兼容保留；Console2 不再引用 `/camera_{n}`。生产直连地址应通过
`PIPELINE_VIDEO_BASE` 登记为浏览器可达的受控入口。

### WebSocket 频道模型

前端通过 `useWebSocket` hook 订阅频道，平台 Kafka consumer 按 canonical 频道广播：

| channel | `msg_type` 示例 | 前端页面 |
|---|---|---|
| `uav_intersection:{intersection_id}` | `uav_stats`, `uav_track_complete`, `uav_conflict` | Monitoring, Dashboard |
| `uav_alerts` / `uav_alerts:{intersection_id}` | `uav_alert_new`, `uav_alert_updated` | Dashboard, Monitoring |
| `uav_system` | `uav_system_metrics` | Dashboard |
| `uav_telemetry:{drone_id}` | `uav_telemetry` | Drones |
| `uav_calibration` | `uav_lane_annotation_task` | Calibration |

订阅协议：
```json
// 订阅
{"action": "subscribe", "channel": "uav_intersection:INT_camera_1"}
// 推送
{"channel": "uav_intersection:INT_camera_1", "type": "uav_stats", "data": {...}, "ts": 1234567890}
```

### 遥测数据源

| 源 | 文件 | 格式 | 场景 |
|---|---|---|---|
| MQTT 实时 | `services/TelemetrySubscriber.py` | DJI Cloud API JSON | 生产（直播无人机） |
| JSON 文件 | `services/TelemetryFileReader.py` | DJI Cloud API JSON 导出 | 离线回放 |
| SRT 字幕 | `services/SrtTelemetryParser.py` | DJI 视频字幕 (`.srt`) | 离线回放（逐帧精确）；不是 Secure Reliable Transport 视频协议 |

三种源实现相同的 `get_nearest(timestamp) -> dict` 接口，VideoReader 通过 `telemetry.source` 配置切换。

DJI Cloud 文件是低频离散采样，`TelemetryFileReader` 在相邻记录间隔不超过
`max_interpolation_gap_sec` 且当前帧仍处于 `sync_tolerance_sec` 内时，按帧源时间连续化位置、
高度、线速度和姿态；航向使用跨 `±180°` 的最短角插值，`recorded_at` 同步插值并保留左右记录
时间、比例和间隔血缘。超过最大间隔、缺失任一端或超出同步容忍窗口时不外推、不沿用超窗旧值。

DJI Cloud 文件回放与 MQTT 订阅必须经同一字段归一化：`altitude_ellipsoid_m`、`altitude_takeoff_relative_m`、`laser_target_altitude_m`、`laser_range_m`、`laser_state`、`altitude_agl`、`altitude_agl_source`、`altitude_agl_residual_m`、`camera_stream` 与 `camera_lens_verified`。`elevation` 只表示相对起飞点高度，不能静默当作 AGL；高度数值本身不再接受 60–150m 固定 TCC 区间门禁。需要米制世界 TCC 的 SourceProfile 必须选择 `telemetry_agl_policy=laser_target`：仅激光状态正常、绝对高度与激光目标高度之差和激光垂直分量相符（残差不超过配置门槛）时产生 AGL；否则 AGL 为空并关闭地理/TCC 能力。镜头组全局默认 `standard_wide_1x`；特殊来源显式选择 `auto_from_telemetry` 后，才要求遥测唯一确认正在录制的 `vision` 1x 镜头，且不得借用其他镜头的 zoom 值。

标准巡航滚转仍为 `|roll| <= 5°`。仅 SourceProfile 显式启用时，`5° < |roll| <= 15°` 可进入“需要视觉一致性验证”的候选状态：完整含 roll 的相机位姿投影必须与背景视觉运动方向一致才保留地理/TCC 能力；它不是放宽滚转门禁，未通过或缺视觉证据的帧仍明确降级并计入覆盖率。

### 无人机对接与飞行计划调度（S9 当前工程实现）

S9 在平台单体中增加持久化无人机配置与后台调度服务，不新增 flight 微服务。实时与本地源都复用现有 PipelineManager 和生产入口 `main_optimized.py`：

```text
管理员 / /drones 四页签
  │
  ├── Drone + SourceProfile
  │     ├── live: RTSP video + MQTT telemetry
  │     └── local_replay: server MP4 + DJI .srt 或 DJI Cloud JSON telemetry
  │
  └── FlightPlan (once / weekly / timezone / exception dates)
          │
          ▼
PostgreSQL road9
  ├── uav_drones
  ├── uav_video_sources / uav_telemetry_sources
  ├── uav_flight_plans
  ├── uav_missions
  └── uav_pipelines
          │
          ▼
MissionOrchestrator（FastAPI 后台服务）
  ├── 每 ≤5s 扫描到期窗口
  ├── PostgreSQL advisory lock / 租约竞争单调度资格
  ├── (flight_plan_id, scheduled_start_at) 唯一约束防重
  ├── 窗口内重启恢复；错过完整窗口标记 skipped/window_missed
  └── 到点创建 Mission、调用 PipelineManager；到时停止 Pipeline
          │
          ▼
PipelineManager → main_optimized.py → Kafka uav_* → road9/TimescaleDB + WebSocket
```

架构边界：

- FlightPlan 是排期定义，Mission 是一次业务执行，Pipeline 是分析进程；三类 ID 和状态机不得混用。
- 同一无人机 enabled 计划不能重叠；不同无人机可以同时监测同一路口。
- 编辑/暂停计划只影响未来执行，不改写运行中 Mission 的设备、源、路网和计划快照。
- SourceProfile 是 API 聚合，物理数据由 `uav_video_sources` 与 `uav_telemetry_sources` 承载；配对关系只能有一套状态真源。
- 路口渠化工作流允许“视频先发现”和“路口先建档”两条入口，但都必须汇聚到 `IntersectionProject + SourceProfile + SourceIntersectionBinding`。`IntersectionProject` 是稳定工作壳，不替代 RoadContext；视频归属必须先经 WGS84 证据留存和 GCJ-02 候选匹配，不能直接套用无人机默认路口。
- DJI Cloud JSON 回放源在 `uav_telemetry_sources.config` 保存 `time_offset_sec/sync_tolerance_sec`，PipelineManager 将其作为 Hydra override 传给 `TelemetryFileReader`；合格相邻记录只在受限窗口内插值，超过 `max_interpolation_gap_sec` 的原始空洞返回无有效遥测，不做外推或超窗补值。
- 根 `docker-compose.yaml` 为 Platform 启用 Docker init 进程，用于回收 EOF、人工停止或异常退出后的多进程检测 worker，避免反复切换摄像头积累僵尸进程。
- Console2 `/drones` 从持久化 Drone/Source/Mission 聚合生成路口控制卡，通过手动 Mission 独立启停，并与 `/monitoring` 共用 Pipeline 启动时登记的 `video_stream_url` 直连检测器 MJPEG。
- 本地路径经 realpath 规范化并限制在批准的 allowlist 根目录；RTSP/MQTT 凭据只保存 secret reference，API、日志和审计不得回显明文。
- 平台启动时从数据库恢复当前窗口和 Pipeline 期望状态；进程句柄无法恢复，只能核对现存进程或幂等拉起。
- 计划触发的是 AI 检测 Pipeline，不调用无人机航点、起降、返航或其他飞控接口。
- `RoadContext` 通过 `Road9RoadContextAdapter` 读取外部权威源，并可在本地使用显式 `FixtureRoadContextAdapter`；fixture 的质量始终为 `unverified`，不能模拟权威批准。
- `EventDelivery` 统一事件/outbox/attempt/dead-letter/receipt/feedback 接缝；主平台 Adapter 在合同未冻结时使用禁用实现并返回 blocked，不产生伪成功。
- 新 Pipeline 只生产 `uav_statistics_*` 等 canonical Topic；Kafka consumer 拒绝旧 Topic/msg_type。

### 主任首屏只读聚合（S8 I5 第一阶段）

```text
Console2 /
  → GET /api/v1/dashboard/{overview,intersections,intersections/{id},drones,situation}
  → DashboardReadModel（无写操作、无独立真源）
     ├── RoadContextSnapshot / Mission / Pipeline / Drone
     ├── TimescaleDB traffic/conflict/telemetry facts
     └── AiEvent / SurveyTask / EventDelivery 状态
  → uav.dashboard/v1 + as_of/window/quality/reason

Console2 /（典型时段地图）
  → GET /api/v1/dashboard/situation?day_of_week=1..7&step_index=0..287
  → DashboardSituationReadModel（独立只读连接、transaction_read_only=on）
     ├── ycx.road9：启用道路版本、路口与 Link 几何
     └── ycx.xianchang：路口评价与 Link 状态典型 5 分钟矩阵
  → uav.dashboard-situation/v1（5 分钟缓存；同槽失败时 stale）
```

- DashboardReadModel 只在查询时聚合现有事实，不创建 Dashboard 业务表。后续缓存、物化视图或连续聚合必须以 `uav_` 命名、可重建且不得复制事件/任务状态机。
- S8 口径未批准时 KPI 值为 null，同时返回事实分子/分母和阻断原因；主任首屏不展示无值或未验证的 KPI 卡片，也不把缺失解释为 0。阻断详情只保留在 API 和口径治理材料中。
- 当前唯一活动底图是高德 JS API 2.0，Dashboard 路口、无人机、路网和轨迹坐标全部使用经服务端一次转换的 GCJ-02。正式车道层只接受 `lane_verified`；`link_verified` 最多作为明确标记的道路级降级骨架，不得显示为车道。可追溯的 GCJ-02 测试点位可进入本机验收地图；缺坐标或其他未验证记录进入隔离计数/配置待办。
- 正式首页顶部范围、窗口和 `as_of` 来自聚合响应，不再使用 AppState 中的试点原型常量。I5-B 内部查询已支持风险/监测/质量、GCJ-02 bbox、搜索和 offset/limit，并将 road9 超时统一为 503；Console2 保留上一成功快照和有限重试，高德加载失败时降级为列表/KPI。项目范围/权限、点位聚合/zoom、全局增量/断线 REST 缺口回补和容量仍属后续或外部门禁。
- `situation` 是首页专用的外部读模型例外，不参与 Pipeline、Mission、Kafka、无人机统计或本地 `road9` 写链路，也不复制服务器数据。服务端按启用 `road_version + stat_month + day_of_week + step_index` 缓存 5 分钟、最多 64 个时槽；首次依赖失败返回结构化 503，有同槽成功缓存时才允许返回 `stale=true`。地图用全量态势路口/路段范围与本地项目路口做并集，无当槽指标的对象保持灰色。

### I6 本机纯净目标栈与恢复边界

- 根 `docker-compose.yaml` 是唯一完整拓扑，包含 `road9`/TimescaleDB、Apache Kafka KRaft、Platform、Console2内置统一代理，以及可选 Kafka UI/GPU 检测器；隔离验证使用环境变量覆盖 project、端口和卷名。
- Platform 镜像复制 `alembic.ini` 与全部 forward migration，`/ready` 同时确认 database、Kafka、TimescaleDB 和 PipelineManager；`/health` 仅表示进程存活。
- 新 `road9` 最初由 `20260715_0010` 从空库创建并确认 5 张 hypertable，随后以前向迁移到
  `20260728_0020`；`0013` 增加 Kafka inbox 可恢复派发，`0014/0015` 增加轨迹研判维度与索引，
  `0016/0017` 建立 GCJ-02 渠化地图及按 SourceProfile 配准，`0018` 增加路口项目化接入，
  `0019` 增加飞行分段、跟踪 profile 与运行质量谱系，`0020` 增加独立 SourceGeoRegistration、
  轨迹/地理/路网质量字段与稳定图像轨迹生命周期。当前数据只来自清理后的本机重建，
  不得存在旧 `traffic_platform` database 或迁移隔离表。
- 正式本机切换执行 30 分钟 readiness/认证/Dashboard/System 连续探测；它只证明本机开发稳定性，不定义生产 SLO。
- 旧卷和绑定目录保留 7 天且不挂载，到期后仅允许 `scripts/purge_adr019_legacy_storage.py` 固定 allowlist 人工删除。
- `20260715_0009` 使用数据库触发器维护 `uav_conflict_reviews → uav_conflict_events` 的存在性和删除级联。原因是 PostgreSQL 普通表直接外键指向 Timescale Hypertable 会展开 chunk 约束，无法被 `pg_dump/pg_restore` 可靠重建。
- 恢复必须执行 `timescaledb_pre_restore()/post_restore()`，并核对 migration revision、扩展版本、Hypertable 数、`uav_*` 表计数和业务行计数。当前只证明本地工程可恢复，不代表生产 RPO/RTO、备份介质、加密、异地或 HA 已批准。
- `scripts/validate_i6_local_performance.py` 是受 guard 保护的 localhost 只读烟测，只记录已认证 GET 的成功率和 p50/p95/max，不内置合同阈值。当前 80 请求/并发 8 全部返回 200，但证据固定标记 `local_non_contract` 与 `threshold_status=unverified`；生产硬件、负载模型、持续时长、阈值和签署仍由 S7-TBD-004 冻结。
- `scripts/validate_i6_database_outage.py` 使用独立 Compose project、数据库端口和 Platform 端口执行断库恢复，不影响当前开发库。Dashboard 聚合边界将 `TimeoutError/OSError/SQLAlchemyError` 统一映射为 `503 dashboard_dependency_unavailable`；隔离演练已验证断库前 200、断库 503、恢复后 200，并自动清理临时资源。该行为只证明单实例依赖降级/恢复，不定义生产 RTO/RPO 或 HA。

### 事故测绘深模块（S3 当前实现）

S3 已在 Platform 单体和 Console2 中形成可运行闭环，开发与回归使用本地 PostgreSQL
`database=road9`，不经过 InfluxDB：

```text
Console2 /survey/**
  → JWT + 幂等 REST /api/v1/survey-*
  → SurveyService（任务状态机、服务端量算、复核、报告、投递门禁）
  → PostgreSQL road9 / uav_* 普通表
  → ContentAddressedStore（派生成果 SHA-256 不可变对象）
  → ServerAssetReference（allowlist 相对键 + SHA-256 + 大小，原文件零复制）
  → SurveyWorker（MP4+DJI SRT / DJI Cloud JSON 关键帧处理、outbox 重试/死信）
```

事件中心另提供一条收敛到同一深模块的快捷路径：

```text
Console2 /events/{event_id} “事件测绘”
  → POST /api/v1/events/{event_id}/survey（认证 + Idempotency-Key）
  → 校验 conflict_original_frame / 历史 conflict_keyframe 内容地址
  → 同 SourceProfile 遥测按证据帧时刻重建 pixel→ENU
  → source=event 的单帧 selected batch + BEV + SurveyFrame
  → /survey/{task_id}/measure
```

该路径复用原 JPEG 的 storage key、SHA-256 和大小，仅创建带 `derived_from_id` 的测绘引用与新
BEV；不会复制事件原图，也不会绕过无米制变换门禁。它记录
`precheck.mode=event_evidence_reuse` 以区别常规现场采集，质量继续为 `unverified`。

- 已登记 `source_profile_id` 的服务器 MP4、DJI `.srt` 和 DJI Cloud JSON `.json/.txt` 使用 `storage_backend=server_asset`：数据库只保存 allowlist 相对键、SHA-256、大小和本机快速指纹（size/mtime/ctime），绝不复制原文件；显式资产键和 multipart 上传仍保留给其他场景。指纹未变化时目录查询为 O(1)，指纹变化或旧记录缺少指纹时重新计算完整 SHA-256；原文件缺失或内容变化时读取及派生处理返回 `missing/hash_mismatch`，不能继续生成可信成果。
- 后台提取 6 个关键帧，保存原始帧、BEV 图、遥测、质量观测和像素到 ENU 的变换；未冻结的 RTK、覆盖和精度阈值始终标记 `unverified`。
- 关键帧、BEV、场景标注、车道标注底图和报告仍写入持久内容寻址卷。场景标注按关键帧保留 revision/audit；车道标注保留悬停触发，并可从已持久化真实关键帧恢复任务，确认后同步 `uav_lane_annotation_tasks` 与 `uav_visual_lane_bindings`。
- 检测器仅在真实冲突发生时把对应 JPEG 写入事件证据包；无事件素材只记录零检出，不生成测试事件。
- 事件详情的“事件测绘”把真实冲突原始关键帧、事件/任务/Pipeline/SourceProfile 谱系和同步遥测带入同一测绘表族；同一幂等键和事件复用已有任务，不能生成多个无来源空任务。
- 点、线、折线、面积和对象几何都由服务端基于帧变换计算并版本化，浏览器只提交图像坐标，不能自报米制结果。帧读接口额外返回 BEV→ENU `metric_transform`，仅用于画布鼠标跟随预览边长以及三个以上顶点时的中心面积预览；保存后的逐边长度和中心面积以服务端 `metric_geometry` 为准。量算文字使用轻量描边而非不透明矩形底，避免覆盖证据图像。
- 报告生成前重新校验证据对象的 SHA-256 与大小，按关联 BEV 固化带逐边长度的 `survey_report_annotated_image`，嵌入 PDF，并输出 canonical JSON 和 GeoJSON。Console2 报告/历史任务优先读取该内容寻址图，旧版本则从 BEV+量算版本链只读重绘；质量规则未批准或投递 URL 未配置时禁止外发。
- 对外投递使用 `uav_ai_events(event_type=survey_result)`、`uav_event_outbox`、attempt 和 dead-letter 形成可靠投递链；批准阈值和主平台合同仍属外部验收阻断项。

### 执法候选深模块（S4 当前实现）

I4 将正式 `/enforcement/**` 从 React 内存 Mock 切换为 API 驱动的本地候选闭环：

```text
Console2 /enforcement/**
  → JWT + revision REST /api/v1/enforcement/**
  → EnforcementService
     ├── candidate zone/rule + AuditLog
     ├── uav_ai_events(event_type=enforcement_clue)
     ├── uav_enforcement_clues + uav_evidence_*
     └── append-only uav_enforcement_review_audits
  → PostgreSQL road9
  → disabled authority/main-platform adapters (503, no fake success)
```

- `EnforcementService` 是本地事务、幂等、质量门禁和状态转换的深模块；API 与 Console2 不直接拼接事件、证据、规则版本或审计表。
- 本地围栏和规则只能是 `candidate/retired`，通过 `revision` 乐观并发更新；权威发布 Adapter 未冻结时返回 503，不能把本地保存解释为权威生效。
- 执法线索事件真源仍是统一 `uav_ai_events`；执法表只保存车辆、围栏/规则快照和视频/雷达/融合等专属事实，证据和投递不复制状态机。
- 技术复核只改变 review 摘要并追加审计，不改写原始线索事实，也不产生违法、案件、处罚或主平台成功状态。
- 雷达与融合字段实行来源门禁：无真实设备、有效检定或独立测量时保持空值；本地验证样本明确标记 `validation_fixture/unverified`。

## 配置系统

使用 **Hydra** 分层配置管理：

- 主配置：`configs/app_config.yaml`
- 日志配置：`configs/hydra/job_logging/custom.yaml`
- 环境变量覆盖：`${oc.env:VIDEO_SRC}`、`${oc.env:TOPIC_NAME}` 等
- CLI 覆盖：`python main_optimized.py pipeline.save_video=True`

**为什么选择 Hydra**：原始项目来自俄罗斯团队，Hydra 提供了灵活的配置组合能力，允许通过环境变量为不同摄像头容器复用同一配置文件。

## 关键设计决策

### 1. FrameElement 作为共享数据载体

**决策**：所有节点通过读写同一个 FrameElement 对象来协作，而不是返回值或事件驱动。
**原因**：视频处理管道是严格线性的，每个节点只需要在上一节点的输出上追加数据。共享对象避免了数据拷贝和复杂的消息路由。
**代价**：FrameElement 的字段随节点增多而膨胀，新节点需要理解所有上游字段。

### 2. VideoEndBreakElement 哨兵模式

**决策**：使用特殊的 VideoEndBreakElement 类（继承 FrameElement）作为流结束信号，每个节点通过 `isinstance()` 检查来传递它。
**原因**：在 multiprocessing.Queue 中，无法发送 Python 异常或关闭信号。哨兵对象可以被序列化通过队列，每个节点看到后执行清理并退出。
**代价**：每个节点的 process() 方法开头都需要 isinstance 检查。

三进程入口同样必须把 sentinel 判断放在任何普通帧字段和共享内存访问之前。2026-07-15 的真实 5GB EOF 验证发现检测进程先读取 `.frame` 会使 sentinel 以 `AttributeError` 退出；当前 `proc_frame_reader_and_detection` 已先把 `VideoEndBreakElement` 级联入队并退出，tracker/show 继续按既有节点契约完成清理。`test/test_main_optimized_eof.py` 是该顺序的最小回归，`docs/test_report_s9_inter_xqh_eof.json` 是重启恢复后自然 EOF 的原始链路证据。

### 3. ByteTrack 而非 DeepSORT

> 历史基线：以下是原始 `hover_only_legacy` 取舍。`hover_cruise_v1` 已由 ADR-023 改为背景视觉运动补偿后的纯图像 ByteTrack，并把世界投影放到 ID 之后；当前定义见本文“2026-07-23 巡航与悬停正拍融合架构”。

**决策**：使用 ByteTrack 作为多目标跟踪算法。
**原因**：ByteTrack 利用低置信度检测框进行第二轮关联，在车辆密集场景（环形路口）中跟踪精度更高。不需要外观特征提取网络，推理更快。
**代价**：跟踪完全基于 IOU，当车辆被遮挡超过 track_buffer 帧后会丢失 ID。

### 4. 硬编码 5 条道路

**决策**：CalcStatisticsNode 和 KafkaProducerNode 中硬编码了 5 条道路（road_1..5）。
**原因**：原始项目针对特定的环形交叉路口设计，恰好有 5 条道路。
**代价**：增加或减少道路数量需要修改多个文件和 Grafana 仪表盘。这是最大的技术债之一。

### 5. 无人机运动补偿（2026-05-30）

> 历史基线：当前 H 重投影历史像素和无人机速度矢量减法只保留给 `hover_only_legacy`。`hover_cruise_v1` 使用每个点所属源帧的绝对 ENU 事实，当前实现见 ADR-023。

**决策**：采用混合方案——GPS锚定世界坐标系 + 帧间遥测速度积分 + 悬停自动跳过。
**原因**：
- 无人机巡飞速度可达 12 m/s（43 km/h），不减去无人机速度会导致车速估计误差 ±43 km/h
- 云台偏航旋转会污染像素空间方向分类
- GPS提供绝对参考，帧间速度积分平滑GPS噪声

**实现**：
- `MotionCompensationNode`：注入 world_anchor（首10帧GPS均值）、drone_displacement（GPS增量）、drone_velocity（遥测速度矢量）
- `SpeedEstimationNode`：减去无人机速度矢量 → 真实地面车速
- `DirectionFlowNode`：世界坐标系航向（无人机>5m/s回退像素空间）
- 事件输出补充世界坐标（东北偏移米）

**已知限制**：
- 轨迹世界坐标在快速巡飞时误差=无人机速度×轨迹时长（12m/s×8s=96m）
- 方向分类在无人机>5m/s时降级为像素空间heading

**代价**：
- 依赖MQTT遥测数据（需DJI SDK或类似遥测源）
- 首10帧需等待GPS锚点初始化
- GPS丢失时保持上次位移（非绝对准确）

---

## 平台 Web 服务架构（platform/）

> 2026-05-29 从微服务重构为单体架构。
> 下图是当前 Platform 单体；旧查询实现和旧 Compose 服务已删除。

### 系统总览

```
┌─────────────────────────────────────────────────────────────────┐
│                           前端（console2）                       │
│                    React SPA + 内置代理 (:8009)                     │
└────────────────────────────┬────────────────────────────────────┘
                             │ /api/*  /ws/*
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    平台单体应用（platform/app）                    │
│                      FastAPI + Uvicorn (:8000)                   │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │                    JWT 认证中间件                             ││
│  │       （登录公开；REST Bearer JWT；WebSocket query JWT）      ││
│  └─────────────────────────────────────────────────────────────┘│
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐│
│  │ auth.py  │ │intersec- │ │ drones.py│ │ alerts.py│ │system. ││
│  │          │ │tions.py  │ │          │ │          │ │py      ││
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └───┬────┘│
│       │            │            │            │           │      │
│  ┌────┴────────────┴────────────┴────────────┴───────────┴────┐ │
│  │                    业务逻辑层（services/）                   │ │
│  │ auth_service │ alert_engine │ PipelineManager │ Scheduler   │ │
│  └────────┬───────────┴──────────────┬─────────────────────────┘ │
│           │                          │                           │
│  ┌────────┴────────┐    ┌────────────┴────────────┐             │
│  │ PostgreSQL      │    │   Kafka Consumer        │             │
│  │ database=road9  │    │  （aiokafka）           │             │
│  │ + TimescaleDB   │    └────────────┬────────────┘             │
│  └────────┬────────┘                 │                          │
│                                      │                          │
│                           ┌──────────┴──────────┐               │
│                           │  WebSocket Manager  │               │
│                           │   （ws_manager.py） │               │
│                           └─────────────────────┘               │
│                                                                 │
│                           ┌─────────────────────┐               │
│                           │ PostgreSQL/Timescale│               │
│                           │ Repository（目标）  │               │
│                           └─────────────────────┘               │
└─────────────────────────────────────────────────────────────────┘
```

### 数据流

```
1. 用户认证流程（目标）：
   POST /api/v1/auth/login
     → auth.py
     → auth_service.authenticate_user()
     → PostgreSQL database=road9（平台自建认证表名以 uav_ 开头）
     → auth_service.create_access_token() (PyJWT)
     → 返回 JWT token

2. 实时数据推送与持久化流程（目标）：
   视频分析管道 → Kafka topic (uav_statistics_*, uav_track_complete_*,
                              uav_conflicts_*, uav_telemetry_*)
     → KafkaConsumerService.consume_loop()
     → 校验 uav_* msg_type、幂等键和路网关联字段
     → PostgreSQL/TimescaleDB 持久化成功
     → ws_manager.broadcast(uav_* channel, data)
     → WebSocket 客户端

3. 时序数据查询流程（I3 当前实现）：
   GET /api/v1/trajectories?intersection_id=X&start=T1&end=T2
     → trajectories.py
     → PostgreSQL/Timescale repository
     → database `road9` 内的 `uav_track_events`，关联 `uav_track_points`
     → 返回轨迹列表

4. 飞行计划执行流程（S9 当前实现）：
   POST /api/v1/flight-plans/{id}/enable
     → 校验 Drone、成对 Source、inter_id + road_data_version、权限和重叠窗口
     → PostgreSQL database=road9 持久化 uav_flight_plans
     → Scheduler 竞争 advisory lock 并扫描 due occurrence
     → 事务创建唯一 uav_missions 记录，状态 pending → starting
     → PipelineManager.start_pipeline()，保存 uav_pipelines 与 actual_started_at
     → 状态 running；Scheduler 每个 tick 同步 Pipeline 运行时
     → 本地零退出 EOF 写 completed/source_eof；异常退出或运行时丢失写 failed/pipeline_error
     → 到达计划窗口写 completed/window_ended
     → 重启窗口内幂等恢复，已错过窗口写 skipped/window_missed
```

Platform 的历史 API 直接查询 PostgreSQL/TimescaleDB；仓库不保留旧查询客户端、依赖或运行时配置。

I3 的 `MetricStore` 是 Kafka 与存储之间的深模块边界：消费者只提交 canonical 信封，模块内部完成 schema/业务时间校验、payload hash、`uav_message_inbox` 判重、事实展开和同事务提交。旧信封直接拒绝并进入 dead letter。正常数据库成功后手动提交Kafka offset；2026-10-19起处理/提交异常记录位置并切最新，避免原位阻塞，成功重放仍由inbox返回既有事实引用且不重复广播。可变冲突复核单独进入 `uav_conflict_reviews`，不修改 `uav_conflict_events` 追加事实。

冲突视觉证据跨越两个进程边界：`KafkaProducerNode` 只冻结当前 storage profile 的 TCC 信封并随 `FrameElement` 传给显示进程，`ShowNode` 在真实原帧上产生实际 `frame_result`，随后 `TccEvidencePublisherNode → utils_local.event_evidence` 才写盘并发布 Kafka。两个发布节点必须共享同一 live/V2 Topic 选择器，Replay V2 冲突只能进入 `uav_replay_v2_conflicts_{source_key}`。证据模块不允许重绘框、标签、轨迹或冲突标记；它仅保存 `ShowNode` 就地绘制前的原帧副本和绘制后的原尺寸 `frame_result`。`VideoSaverNode` 依旧保留原有 `conflict_*.jpg` 输出，managed `conflict_detector_frame` 是同一输出的内容寻址副本。两项 JPEG 按 SHA-256 写入 `SURVEY_STORAGE_DIR`，事件只携带相对 `storage_key`、哈希、大小和尺寸，不携带 Base64 或本机绝对路径。`MetricStore` 只校验并登记一个 `EvidencePackage` 与两项 `EvidenceItem`，不复制文件；Console2 通过鉴权证据接口读取。

### 关键设计决策

#### 1. 单体架构（2026-05-29 迁移）

**决策**：将 4 个微服务（gateway、operations、vision、flight）合并为单一 FastAPI 应用。
**原因**：

- 微服务增加了网络延迟、服务发现、分布式追踪等复杂度
- 团队规模小，不需要独立部署和扩展
- API 端点之间共享大量状态（Kafka 消费者缓存、WebSocket 连接池）
  **代价**：单一故障点，但通过优雅降级模式缓解

#### 2. 优雅降级模式

**决策（当前态）**：应用启动时不要求所有依赖（PostgreSQL/TimescaleDB、Kafka）可用，
而是在 lifespan 中尝试连接并记录状态；readiness 只报告当前 canonical 依赖，不包含 InfluxDB。
**原因**：开发环境可能没有完整的基础设施栈，应用应该能够部分工作。
**实现**：`/ready` 端点返回各依赖的健康状态，客户端根据可用功能调整 UI。

#### 3. PyJWT 替代 python-jose

**决策**：使用 PyJWT 而非 python-jose 作为 JWT 库。
**原因**：python-jose 的 cryptography 依赖在 ARM64 架构上触发 SIGILL（exit code 132）。
**代价**：API 略有不同，但功能等价。

### 配置系统

使用 **Pydantic Settings** 管理环境变量：

- 主配置类：`platform/app/core/config.py:Settings`
- 环境变量前缀：无（直接使用变量名）
- 默认值：适合本地开发（localhost）
- Docker 覆盖：通过根 `docker-compose.yaml` 的 `environment` 字段

**关键环境变量**：

- `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` — PostgreSQL；目标态
  `DB_NAME=road9`，不得把 `road9` 当作 schema 名替代数据库名
- `KAFKA_BOOTSTRAP` — Kafka broker
- `JWT_SECRET_KEY`, `JWT_ALGORITHM` — JWT 签名

### 2026-07-16 MP4 + SRT 展示链路收敛

- 检测器不写 SQLite，也不直写 `road9`；唯一业务路径为检测器 -> Kafka -> Platform 事务 -> `road9`/TimescaleDB。
- `ReliableKafkaPublisher` 将完成轨迹与真实冲突在 Kafka 确认前保留为 fsync + atomic rename 文件；它是故障 spool，不是可查询业务库。
- canonical envelope 携带 Mission/Pipeline/Run/Source/Inter/Road/Quality lineage，`MetricStore` 以原始业务时间写入轨迹点。
- Console2 的事件中心、轨迹研判和事故测绘均只从 REST/WebSocket 读取 `road9` 事实；详细验收见 `docs/test_report_mp4_srt_product_deep_demo.md`。

### 2026-07-21 轨迹研判读模型

`/gis` 不再直接把一个历史窗口内最多 500 条完整轨迹一次性铺到地图。Platform 通过
`PostgresMetricStoreAdapter.query_trajectory_analysis()` 先在 `road9.uav_track_events` 和
`uav_conflict_events` 按路口、业务时间、Mission/SourceProfile 缩小候选；纯函数
`build_trajectory_analysis()` 先选出每个 lineage 的 canonical 完成事实，再应用业务车型、YOLO
原始类别、转向和质量筛选，生成同一份研判读模型：

```text
road9 完成轨迹/冲突
  → SQL 来源与时间窗口过滤
  → lineage canonical 去重
  → 业务车型 / YOLO / 转向 / 质量过滤
  → lineage-safe 冲突归因
  → 流向排名 + 时间桶 + 双分类摘要
  → 当前时间片可回放轨迹片段（服务端限量）
  → Console2 地图、排名、分类与代表轨迹联动
```

地图只消费至少两个 `trajectory_gcj02` 点且具有 `anchor_gcj02` 的完成轨迹；分析计算消费
对应的 `trajectory_enu_m`。
默认 30 分钟数据段和时间片均锚定最新一条可回放轨迹，而不是当前墙钟或最新但空间信息不完整的记录；因此不会出现总量有值、
首屏地图却因最新降级记录而全空。全窗口总量、可回放量、时间片省略量和空间覆盖率分列返回，
避免渲染上限被误读成业务总量。时间桶最多 720 个，单条轨迹最多返回 60 点，地图时间片最多
返回受 `track_limit` 控制的证据轨迹。轨迹按 SourceProfile、Mission、Pipeline 与 Track ID 的
可用组合去重，抽样优先保留端点、转折点和安全归因冲突附近点；这些边界只控制读模型和渲染，
不修改 canonical 事实。

## 2026-07-23 巡航与悬停正拍融合架构

`hover_cruise_v1` 将同一 Mission 的进场巡航、路口悬停和离场巡航放入同一条三进程管道；`hover_only_legacy` 是只恢复既有悬停能力的回滚 profile。既有 FlightPlan 在 migration `20260723_0019` 中回填为 `hover_only_legacy`，新 FlightPlan 默认使用 `hover_cruise_v1`。

```text
进程 1：VideoReader/MQTT/SRT/JSON → DetectionNode(YOLO only)
进程 2：ImageMotionEstimation → GroundTrajectoryTracker(ByteTrack image association)
       → HomographyCalibration → MotionCompensation → FlightGeoReference
       → PostTrackingWorldProjection
       → TrackerInfoUpdate → Speed/Direction/Map/Lane/TCC/Statistics/Kafka
进程 3：ShowNode → VideoSaver/MJPEG
```

ByteTrack 的明确节点位置是进程 2 的 `GroundTrajectoryTrackerNode`，位于所有 H/ENU/地图处理之前。`ImageMotionEstimationNode` 只从排除目标框的背景图像估计 `camera_motion_warp`；ByteTrack 保留高/低置信度两轮关联，以该视觉 warp 补偿旧框，并使用补偿后 IoU、类别软约束、置信度和真实源时间。其公共 `update` 接口不接受世界位置或 H。同业务组原始类别可即时修正，机动车/非机动车跨组变化默认需连续 3 帧确认。旧 `DetectionTrackingNodes` 只在 `hover_only_legacy` 回滚路径中保留，待巡航生产门禁通过和稳定观察后删除。

Kalman/Mahalanobis 95% 门控不得作为当前生产关联的硬资格。固定 `dt=1` 与默认
`frame_stride=5` 不相容，真实 xqh 小目标会被错误拒绝；当前只在相同代价矩阵副本上生成
`tracking_diagnostics.mahalanobis_gate`，记录本来会拒绝的候选，不改变 IoU 匹配结果。

迁移验证可设置 `TRACKING_SHADOW_ENABLED=true`，在离线源旁路运行不使用视觉 warp 的 legacy ByteTrack，并把逐帧双方轨迹数、bbox IoU 对应和未匹配 ID 写入 `uav.tracking-shadow/v2` JSONL。主/影子跟踪器使用隔离的 ID 分配器；shadow 结果不写入 `FrameElement` 业务字段、不进入 Kafka/road9/统计/TCC，并在 `offline_only` 下拒绝 RTSP/HTTP/摄像头源。

`DetectionNode` 与 legacy `DetectionTrackingNodes` 共用 `utils_local/detection_geometry.py`。Apple MPS 在推理前强制 Ultralytics 选择非原地 bbox 裁剪，避免旧 PyTorch MPS 的 sliced `clamp_` 静默破坏边界框；输出再按同一行同时校验 bbox、置信度和类别，非有限值、零/负宽高或数组错位均被丢弃并写入 `detection_diagnostics`。检测几何诊断不替代当前帧矩阵与遥测质量门禁。

`FlightGeoReferenceNode` 与 `PostTrackingWorldProjectionNode` 位于图像关联之后，但不再拥有轨迹生命周期。ByteTrack 对达到检测/关联阈值的新关联取消历史的一帧确认等待，后者在关联首次出现的同帧立即分配稳定 `track_id`，并保留原始 `association_id`；地图、地理投影或姿态质量变化只能改变逐帧能力与质量谱系，不能结束、丢弃或拆分图像轨迹。`TrackerInfoUpdateNode` 对所有生命周期尚未结束的图像轨迹维护 `active_tracks/buffer_tracks/mature_tracks` 目标视图；`candidate_trajectories` 仅为旧消息兼容且正常为空。只有关联消失、源时间断点、超时或自然 EOF 才生成一次带明确原因的完成事件，完成轨迹归档仍保留最短时长和点数质量门槛。

运行能力分为四层：`trajectory_output_eligible` 在图像关联首次出现时即为真；`geo_analytics_eligible` 控制 ENU/GCJ-02、速度与方向；`road_analytics_eligible` 只控制 Lane/Link ID 及其匹配质量；`tcc_analytics_eligible` 由可信世界坐标、时间、跟踪质量和 TCC 证据单独决定。通用车辆计数、方向/转向和 TCC 不读取 road gate。旧字段 `formal_analytics_eligible` 继续表示 Lane/Link 匹配能力，仅用于兼容，不再控制其他能力。

`CalcStatisticsNode` 独立维护道路入口事件窗口：成熟轨迹首次满足道路归属和 3 秒存在要求时登记一次，`buffer_analytics=0.5` 只让事件在 30 秒后退出辆/分钟窗口。该过期不写轨迹仓库，也不允许同一 ID 重新登记。`cars` 和 `queue_count` 只读取当前成熟轨迹；速度、方向、车道、拥堵和 TCC 也先应用成熟视图，再分别应用 geo/road/TCC 门禁。

活动轨迹的 `vehicle_class` 是最近配置窗口内逐帧原始类别映射后的业务投票，不是首帧冻结值；同时保留 `current_vehicle_class`、`vehicle_class_confidence`、当前 bbox、源帧尺寸和当前观测源时间。`ConflictDetectionNode` 在构造机非配对前检查当前帧与投票一致性、最小置信度、双方是否在当前采样帧被观测、bbox 完整可见性，以及跨类别 bbox 是否高度嵌套；普通 `general_crossing` 再要求双方稳健世界方向置信度达到门槛且夹角至少 60°。失败只增加对应漏斗诊断，不形成 TCC。这样既不使用 lost-buffer/已出画目标的历史世界速度制造事件，也不把车辆框内部的 pedestrian/motor 伪检或低夹角超车当作横向冲突。这里必须区分 VisDrone 原始 `motor`（摩托车，业务 `non_motor`）和业务 `motor`（机动车）。

`uav_stats` 每帧携带四个独立布尔值；Platform 将它们和分层原因持久化到 Pipeline
`runtime_quality.capabilities/capability_reasons`，Mission/Pipeline 详情原样返回。首个运行样本前状态
为 `null/runtime_sample_pending`，不得用启动时地图状态或单一 `quality_status` 推断其他能力。

`PostTrackingWorldProjectionNode` 是 `hover_cruise_v1` 唯一的像素→ENU→GCJ-02 事实所有者：镜头去畸变和目标接地点投影复用同一个逐帧视频/SRT计算结果。`TrackerInfoUpdateNode` 只能消费已经生成的当前点，禁止再次读取 H 投影；后续 H 或锚点变化不能改写该帧事实。`FlightGeoReferenceNode` 在要求视觉验证时把 pose/visual 残差超限作为当前帧世界能力阻断，但不结束或重置图像关联。`SpeedEstimationNode` 对至少3个逐帧 `position_history_enu_m` 点计算分段速度，剔除超过 `max_segment_speed_ms` 的异常段后取分量中位数；世界历史或合格分段不足时速度为空。所有 profile 均禁止用当前 H 重投历史像素或把 px/s 冒充 km/h。

轨迹坐标分为三层且不得混用：`trajectory_px` 是每个源帧中的车辆地面接触点；`trajectory_display_px` 是用相邻背景视觉 `camera_motion_warp` 逐帧递推到当前画面的显示缓存；`trajectory_enu_m/trajectory_gcj02` 是 ByteTrack 分配 ID 后，用每个点所属源帧的绝对矩阵生成的世界事实。源像素、世界坐标、`trajectory_timestamps_sec/trajectory_frame_nums/point_quality_lineage` 按同一索引保留；旧 bbox 中心显式保留为 `trajectory_bbox_center_px`。ShowNode 禁止用当前 H 反投影整段历史，世界坐标也禁止反馈关联或修正显示 ID。

进程 3 的 `ShowNode` 不再使用 `sv.TraceAnnotator` 的隐式跨帧 bbox-center 缓存。正式和候选尾迹都消费显式的当前帧图像坐标并使用同一个接地点锚点：显式 `mature_trajectory_association_ids` 决定实线，真正未成熟关联才绘制最多30点的琥珀虚线；道路资格不足只追加 `P`，不得回退为 `C`。亚像素 bbox 往返抖动只在绘制副本中简化，不改写图像或世界轨迹事实。候选每车使用紧凑 `#ID class C` 标签，右上角只绘制一次 `AMBER DASHED = CANDIDATE / NO STATS-TCC` 图例。候选框、标签、尾迹的字号、线宽和虚线节距按源画面到1280×720交付视口的比例缩放，同时截断不连续跳变和过长尾迹。`trajectory_display_px` 在 Kafka 发布前剔除，不创建或补写 `buffer_tracks`，也不改变任何正式质量门禁。

系统不接收独立SourceGeoRegistration输入，也不注入`RUNTIME_GEO_REGISTRATION_JSON`。当前帧世界矩阵只由视频尺寸、相机参数和同步遥测计算；Runtime Map Bundle保持可选，只携带Lane/Link几何、拓扑及地图锚点。`RoadMapMatchingNode`将已生成的GCJ-02车辆点转换到地图自身ENU后匹配，不能创建、覆盖或关闭世界坐标、速度、方向或TCC。

RTSP 由单后台解码线程持续排空到一个“最新帧”槽位，记录 `source_drop_count/source_drop_reason/source_capture_time`；MP4 仍采用完整帧反压。自然 EOF 到达进程 2 时，`GroundTrajectoryTracker.flush(natural_eof)` 先终止关联，`TrackerInfoUpdateNode.flush()` 再把剩余正式轨迹序列化并在 publisher 关闭前发送；随后继续透传唯一 EOF sentinel。三段队列和共享内存责任不变。

Mission取得Runtime Bundle时，`Road9RoadContextAdapter`与校准API只输出不可变Lane/Link地图事实。衍生V2地图缺少直接checksum时只沿显式`quality.source_map_version_id`追溯父地图的上游snapshot；不存在谱系就拒绝解析，不能选“最新”快照。

手动Mission解析视频、配对遥测与可选地图。显式`map_version_id`是严格约束，未指定时按`inter_id`选择最新不可变`lane_verified`地图。没有合格地图时检测、图像轨迹、世界坐标、速度、方向、通用统计、TCC和完成事件仍按各自独立证据运行；当前帧矩阵或遥测质量不可信时ENU/GCJ-02对应点写`null`、速度为空、TCC为0。地图缺失只关闭Lane ID、Link ID与匹配质量。

Console2 监控态分为历史 REST 与实时 WebSocket 两个状态层，展示标量时实时层覆盖历史层；只有 WebSocket 层可更新实时活动/兼容候选轨迹和新鲜度时钟。实时业务消息必须同时匹配当前 SourceProfile 与运行 `pipeline_id`，Pipeline id 变化会重置旧会话的统计、轨迹与冲突，避免 Kafka backlog 或同源旧任务覆盖当前 Runtime 质量。BEV 地图只消费服务端提供的 GCJ-02 点列，当前实时目标全部以实线投放；只有收到旧 Pipeline 的显式 candidate 字段时才以橙色虚线兼容显示。仅有像素轨迹时切换到独立的像素坐标实时轨迹画布，明确标记世界坐标不可用，不把像素点叠加到底图，也不在浏览器中重建地理坐标。左侧面板优先显示实时轨迹和业务指标，巡航/悬停融合质量卡固定在面板最底部。

ADR-023 已废止世界 Mahalanobis 关联：H 抖动不再能改变匹配结果，`pose_motion_warp` 只用于视觉/遥测一致性诊断。2026-07-24 同一真实 xqh 840s–EOF 原生 MPS 的 image-v2 复验结果记录在 `docs/generated/xqh-hover-departure-acceptance.json`；该证据只证明本机吞吐、双坐标对齐、显示和业务隔离，不替代 IDF1/HOTA/位置与速度真值验收。

本项目不包含人工轨迹标注、AI预标注、标注任务分派或复核工作包。自动化验收只验证运行链、图像关联代理、坐标对齐、质量隔离、性能和EOF；没有外部已批准真值时，IDF1/HOTA、正式ID switch、位置RMSE和速度MAE不评估、不宣称。该边界不影响悬停关键帧上的车道/地图人工复核流程。

## 参数化路口渠化编辑器（2026-08-03）

渠化工作台以已留存、可度量的正拍关键帧作为不可修改固定面，Lane/Link、草稿车道和渠化要素组成统一覆盖层。覆盖层姿态固定为 `source_image`，由旋转中心、像素位移、旋转角和统一缩放描述；浏览器不再允许直接编辑单应矩阵。服务端以任务原始 `pixel_to_map_enu` 为基矩阵，按 `H_final = H_task × inverse(T_pose)` 重算最终矩阵，并拒绝客户端矩阵与姿态不一致的请求。

版本化 `topology.editor_model` 以 `mode=parameterized|freeform` 区分参数骨架和旧式自由编辑。参数模式保存路口中心、进口方向、逐车道转向/特殊属性、进出口车道数、车道宽度、展宽长度、渠化模板和像素级重开状态；自由模式不伪造进口骨架，只保存曲线控制点、人工要素及完整像素几何。模板生成 Lane 面、Link 归属及 crosswalk/channelizing_island/waiting_zone/stop_line/lane_boundary/lane_marking 等正式 Feature；局部拖动或 Bézier 控制柄形成 `manual_override`，后续模板刷新不得覆盖。三次曲线只存在于编辑模型中，保存时确定性采样为既有 `polygon_px`，继续复用服务端自交、重叠、ENU 和 GCJ-02 校验。

几何重叠校验以 Link 为拓扑域：同一 Link 内车道面必须互斥，不同 Link 的转向流允许在路口冲突区空间交叉；运行时仍消费各自独立的 Lane/Link 事实。

Runtime Bundle 删除 `editor_model` 元数据，只携带已生成的 Lane/Link/Feature、地图锚点、质量和正式拓扑。编辑器姿态、曲线控制柄和模板参数不得进入检测、图像轨迹、世界投影、速度、方向或 TCC 门禁。

已发布版本的再次编辑只能调用服务端 `derive-draft`。新版本显式记录来源版本并重置人工复核，Console 不再自行拼装复制请求；因此 `lane_verified` 源行及其绑定不会因后续拟合被就地更新。

## 轨迹 Replay V2 单运行时架构（2026-08-04，2026-08-05 全量切换）

Replay V2 是同一 `road9` 和 Kafka 集群内的物理隔离新版数据面，不是 canonical 兼容层。检测器在
`TRAJECTORY_STORAGE_PROFILE=replay_v2` 时把终止的 Runtime Track 写入外部
`MissionTrajectoryArchive` durable spool；只有自然 EOF 才执行保守 ReID、全序列速度冻结、行为派生与事件保真抽样，随后发布最终 journey 和 sealed Mission。异常退出保留 incomplete spool，默认读模型不可见。

V2 Topic 固定为 `uav_replay_v2_{statistics|track_complete|conflicts|telemetry|mission}_{source_key}`，
`source_key` 稳定绑定 SourceProfile/Camera；V2 consumer group 为 `uav-platform-replay-v2`，只订阅锚定的 V2 正则。Platform `APP_RUNTIME_PROFILE=replay_v2` 是本机唯一完整运行模式：MissionOrchestrator、survey worker、告警同步、实时 WebSocket 和控制面写入均启用；它启动的检测子进程强制继承 `TRAJECTORY_STORAGE_PROFILE=replay_v2`，业务配置与 Mission 仍使用 canonical 控制面表，轨迹与统计事实只写 `uav_replay_v2_*` 数据面。运行模式切换不得分叉测绘/事件证据对象目录；本机所有 profile 统一使用 `.runtime/survey`，与 canonical `uav_evidence_items.storage_key` 一一对应。

V2 consumer 在 Mission sealed 且声明的 journey 已全部幂等入库后，才从同一 Mission 事实重建
intersection/link/lane/turn 四类真实 5 分钟聚合和独立典型矩阵；跨 Topic 乱序只延迟聚合，不生成半成品。
这些派生写入仍完全位于 `uav_replay_v2_*`，不触碰 canonical DWS。

产品读路径严格分叉：`/monitoring` 的 `MonitoringBevMap` 只读当前 Pipeline 的实时 WebSocket 轨迹；
`/gis` 只读 sealed Mission 的 ReplayRepository，使用 Mission T+ 时钟。两者不共享历史 journey、Mission 选择或播放状态。ReplayRepository 对质量 gap 断线、不插值，世界坐标不足时返回像素平面。
`/gis` 时间轴使用可独立拖动的窗口开始/结束双游标；未通过 URL 指定游标时初始化为 `T+0 ～ T+10s`（短 Mission 取实际总长），避免双游标重合在原点导致开始游标没有可移动区间。拖动只更新本地预览，释放或键盘提交后才更新查询游标并发起一次 REST 请求，禁止把连续 pointer move 转换为并发请求。自动播放保持当前窗口宽度向前移动。顶部“轨迹统计”只投影已提交窗口的 replay 响应（已加载轨迹、可回放轨迹、空间点覆盖、流向种类和窗口冲突），不触发第二套指标重算；右侧流向排名、时间轴全局事件标记和 Mission 行为总数继续保持封存 Mission 口径。PostgreSQL ReplayRepository 只读取完整 Mission 的轨迹摘要、行为、冲突及每条轨迹的首尾分析点，再按当前窗口下推 TrackPoint 范围、确定性锚点和分页上限；Python 组装期间不占用数据库连接，不得为每个游标全量加载 Mission 点集。
V2 `uav_stats` 继续携带有界的 active/candidate 轨迹尾部，仅用于当前 Pipeline 的 WebSocket/BEV；`ReplayV2MetricStoreAdapter` 不持久化这些尾部，历史点仍只允许通过 Mission spool → sealed journey 路径落库。
同一适配器实现 `/monitoring` 使用的 `query_traffic` 与 `query_conflicts` 读契约：查询只读取 `uav_replay_v2_*` 样本、冲突和 Mission 谱系，不回退 canonical 事实表。`uav_replay_mission` 是持久化控制事实，没有实时地图投影，consumer 落库后直接确认 dispatch。

## 2026-10-04 本机完整运行档与共享帧验收修订

- 原生 `scripts/mac_local_platform.sh` 和根 `run_platform.py` 的本机默认档统一为 `replay_v2`；显式运行档和生产 Compose 保持由部署配置选择。启动脚本检查 `/ready.runtime_profile`，已有实例运行档不一致时要求 restart，不能以仅端口健康冒充完整功能。
- `/ready` 单独报告 `trajectory_replay`。V2 档缺少 ReplayRepository 时整体状态为 degraded；显式 live 档报告 not_configured，不宣称回放已启用。
- 多进程共享帧由 reader 创建、tracker 只读、show 完成渲染后唯一 unlink。reader/tracker 只 close；同一 multiprocessing 进程树共享资源跟踪器，不能逐句柄 unregister 同一个共享内存名称。
- 根级重构回归脚本复用维护中的 pytest 契约；无 YOLO 脚本保留真实视频/JSON 遥测与合成检测，补齐 ImageMotion → GroundTrajectoryTracker → FlightGeoReference → PostTrackingWorldProjection，明确测试地理质量不足时速度不可用。

### EOF持久发布排空（2026-10-04）

每Pipeline独占其Kafka spool目录。发送器启动只扫描恢复一次，以有序内存队列追踪原子落盘文件，避免EOF集中journey逐条重扫/stat全部文件。自然EOF按 `kafka_producer_node.shutdown_drain_timeout_sec`（默认120秒）排空；仍有durable_pending时进程失败，文件保留可恢复。周期队列超时记 `shutdown_drain_timeout`，不能把残留周期样本当作已发送。短片真实复验与大spool恢复证据见功能验收报告。

## 2026-10-15 内网生产部署适配

生产采用根 Compose 加 `deploy/intranet/compose.yaml` 薄覆盖，使用外部瀚高
`xinchan.ycx_drone`（TimescaleDB、SM3）及外部认证 Kafka；本地继续原生 macOS/MPS
和 `road9.public`。应用常规启动只校验迁移，显式部署命令初始化两套 schema。
检测保留三进程，生产通过 DetectionNode 的 pyACL 后端运行 310P3/CANN 9.0.0 三档 OM；
权重、视频、遥测独立挂载，轨迹归档、spool 和证据分别持久化。
生产前端通过运行配置选择MineMap 2.1.0，内网SDK/样式/瓦片由现场地图服务提供，Key现场填写。
共享覆盖物边界承接点位、轨迹、路网、正射影像及视角；GCJ-02直接绘制，不改变地理投影或匹配门禁。
本地高德配置及原生启动方式保持。内网提供方加载失败显式报错，不回退公网地图。
完整应用镜像与三档OM已构建并单独交付；现有x86_64国密库已匹配生产架构。
实际地图服务、SM3及310P3实机仍需现场验收。详见 [部署手册](DEPLOYMENT_INTRANET.md)。

### 2026-10-16 内网部署简化

历史intranet.1采用Linux amd64/310P3/CANN9.0.0（生产架构后更正为aarch64，见后续补充）。根Compose移除独立Nginx服务，由Console已有代理提供8009入口；薄覆盖连接外部瀚高/Kafka。交付Compose由两者生成，包含一次性init-db及Platform/Console两个常驻服务。私有包根.env集中现场配置，首次./docker-compose up -d导入离线镜像、独立模型包并预检后启动；常驻Platform只校验数据库版本。应用xinchan.ycx_drone，外部YCX同库road11只读（典型态势仍xianchang）。本地road9/原生MPS与Console开发启动不变。

## 2026-10-16 生产CPU最终更正为aarch64

用户以生产机Architecture=aarch64更正此前amd64结论；内网构建、ELF检查、镜像/主机启动检查和回滚检查统一为ARM64。计划版本2026.10.16-intranet.3，旧amd64归档保留历史但不能直接部署。CANN9.0.0/310P ARM64官方digest已重新核实；参考项目19个国密动态库仍是x86_64，禁止混装，补齐aarch64国密libpq及依赖并完成实际加载前，不发布完整ARM64包。16个源/7台无人机及29个视频遥测保留，模型兼容单独核验；macOS原生MPS和本地.env不变。

ARM64驱动补充：用户提供`deploy/highgo-reference/libpq.so.5`，已核实ELF183/aarch64及SM3符号；OpenSSL1.1兼容依赖取自Ubuntu官方ARM64包并核对SHA，原始来源/逐库SHA记于`deploy/highgo-reference/ARM64_SOURCE.json`。正式ARM64版本改为2026.10.16-intranet.4；intranet.3保留源码准备快照，不作为完整包。

2026-10-16生产aarch64补充：ARM64 intranet.4沿用厂商国密libpq与纯Python psycopg3；DB_DRIVER=psycopg采用专用异步SQLAlchemy方言，以SHOW server_version_num识别PG内核，覆盖预检、常驻平台及两套Alembic迁移。既有镜像通过版本化只读文件挂载交付小补丁，现场.env/资产与数据库不覆盖；本地macOS asyncpg/MPS不变。

2026-10-17部署诊断：platform/app/core/deployment_diagnostics.py提供不泄漏异常原文的结构化分类与集中报告；生产预检分项检查模型、资源、数据库、YCX和Kafka。SQL只读检查使用savepoint隔离，独立服务失败不互相遮蔽；显式init-db通过raise_on_error保留迁移异常链，原本地bool返回契约不变。

2026-10-17生产例外（ADR-037）：瀚高xinchan.ycx_drone在Timescale缺失时允许普通PG时序表，显式初始化可在DBA启用后转换超表。
外部典型指标从Doris MySQL协议读取；与HG road11分离。本次关闭路网标注/导入API、自动标注任务、运行时地图包匹配与车道推断，
前端隐藏相应菜单；保持图像跟踪、独立遥测投影和普通统计/回放路径。本地开发默认不变。

2026-10-17 ADR-038：外部路网和典型路况统一 Doris 同库只读联结；运行时不再使用瀚高 road11/xianchang，
上述更早部署记录为历史拓扑。`doris_connection.py` 复用 PyMySQL 有界 SELECT、启用版本读取和 Shapely WKT解码；
`YcxRoadImporter` 保持既有 API/候选几何契约，`DashboardSituationReadModel` 按共同月份/道路版本聚合指标。
本机 road9/UAV事实、生产瀚高应用数据读写和原生MPS不变，生产关闭路网开关仍有效。


## 2026-11-04 增量轨迹与固定Topic改造（工作中）

用户已授权离场片段入库、短窗口重识别关联、手动停止保存中断轨迹、轨迹及必要任务事实的定向补偿，以及按业务类型固定Kafka Topic。该授权更新此前按相机/SourceProfile分Topic及所有消息异常跳过不补的约束；其他历史区间仍不自动补回。实现、验证、未完成项及本机隔离清理事故见[INCREMENTAL_TRAJECTORIES_20261104.md](INCREMENTAL_TRAJECTORIES_20261104.md)。当前未完成整套验收，未发布新包。


## 2026-11-04 增量轨迹后续工程验证

运行期短窗口关系、按受影响窗口的分页聚合、源片段摘要对账、生产路网关闭四进程的ACK后历史裁剪、GeoJSON落盘导出及固定Topic显式初始化/只读检查已实现。Replay迁移head更新为20261104_rv2_0007，所有运行态需验证共享回执/Replay迁移。普通启动不DDL、不创建Topic；旧数据与旧Topic保留。验证范围、历史隔离清理事故和未完成的现场/故障验收详见[增量轨迹进度](INCREMENTAL_TRAJECTORIES_20261104.md)；完整包按2026.11.04.2验收候选交付，不宣称已达到现场30%FPS目标。

### 2026-11-05 性能审计边界

`PIPELINE_PERF_AUDIT=1`为显式诊断模式，worker按30秒窗口记录阶段总耗时/计数及最近最多4096个样本的P50/P95/P99；详细SQL/JSON/journal刷盘和合流探针默认关闭。`EGRESS_STATUS.committed`为P4本地业务处理结束水位，tracker/show仍为输入水位，Kafka实际交付和PG事务回执独立。见[FPS_REGRESSION_AUDIT_20261105.md](FPS_REGRESSION_AUDIT_20261105.md)。

2026-11-05页面抖动补充：P4轨迹索引页缓存预算显式配置为`pipeline.egress_sqlite_cache_kib`，默认16384KiB、上限65536KiB，2048可恢复之前预算；仅新连接生效，持久ACK/journal/SQLite同步策略不变。预算不等于整个RSS硬上限。实测及未验收项见[FPS_PAGE_FLUCTUATION_20261105.md](FPS_PAGE_FLUCTUATION_20261105.md)。

## 2026-11-06 追加式点块索引与本机验收

DeltaTracks的新任务点数组改用单一trajectory-points.blocks：同轨增量七字段合一、前块指针、长度及SHA-256，先校验整包再顺序追加，写入失败截回边界且不更新头/计数/尾缓存。PacketJournal仍为fsync/ACK权威，私有SQLite身份及包哈希保持；128点尾缓存、完整历史、关闭物化和双EOF不变。close及无挂起帧引用的retired释放内存头，原始块和旧归档保留。

scripts/rebuild_egress_points.py只接受可信本机journal并向新目录重建，拒绝损坏/截断/序号/身份冲突，不发布业务消息、不覆盖失败现场。完整journal自动补偿链尚需验收，不能把重建工具等同于送达闭环。

## 2026-11-13 模型输出边界

utils_local/model_outputs.py集中处理二维有限坐标、有界执法快照及换道边界车道装饰。检测算法与显示分离：路网匹配之后只装饰已存在的换道候选，不反馈关联/身份；Platform校验执法可选输出并复用原JSON事实，Console的ModelOutputs组件负责两类模型结果呈现，无新Topic/DDL或外部平台伪联动。

## 2026-11-13 无路网轨迹车道带

utils_local/trajectory_lanes.py为共享推断边界：对换道前后稳定窗口拟合局部中心线，再按行进方向、横向距离及纵向邻近范围聚合；编号不因新车加入重新排列。默认最多128条车道带，每带最多64个轨迹身份支持，重复同一轨迹不增加票数。在线LaneChangeDetectionNode保留独立20秒/512点有界历史，避免速度节点短窗裁剪导致换道证据消失；坐标系切换/源时间倒退/观测缺口分开处理，退场与EOF释放历史。

归档按Mission缓存模型，以trajectory-lanes.json原子保存变化后的模型及参数/版本/修订；无新推断或重复观察不增加写盘。增量归档先保存模型后冻结消息，恢复复用既有消息字节/身份；普通数据库启动无新增DDL。编号由lane_model_id限定，在线运行模型与Mission归档模型各自拥有状态；历史封存文件不批量改写。


## 2026-12-02 离线检测结果与拍摄时钟

Platform 在离线子进程启动前验证素材字节身份和拍摄时钟，并先提交本轮的数据库写入资格。检测子进程使用冻结时钟，生产入口仍为 `main_optimized.py`。入库和后台聚合依照相同事务锁与退役状态保护清理。

详见 [运行与验收记录](OFFLINE_RECORDING_RESULTS_20261202.md)。
## 2026-12-02 本机与生产四进程对齐

用户确认生产现场版本 `2026.11.05.1`。本机新 Mission 使用 reader/检测、跟踪/在线分析、显示/证据、Kafka/轨迹归档四个 worker，开启事件保真采样。本机原生 MPS 与生产 Ascend 分别测量性能。四进程快照携带地图版本和车辆匹配事实，固定地图几何仅在跟踪侧消费。详情见 [四进程优化与验证](LOCAL_FOUR_WORKER_20261202.md)。
