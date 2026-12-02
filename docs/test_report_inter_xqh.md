## 2026-12-01 全3间隔回归

同一xqh检测trace，状态/速度/冲突从(1,1,1)改为(3,3,3)：360帧原始轨迹、身份、点数及info字段一致；在线速度和5帧派生类别存在采样差异。306条结束轨迹、11,665源点经完整归档重算全部结果一致。全3本机三worker有效331.04秒显示输出7.58 FPS，Kafka关闭；隔离构造四worker Kafka→PG另行通过。该短trace两侧冲突均0，不作正例验收；相近同车对正例及短暂漏检边界见ANALYTICS_INTERVAL3_REGRESSION_20261201.md。

## 2026-12-01 分模式分析回归

真实xqh 600帧工程回归56 PASS / 0 FAIL / 0 WARN。新旧间隔1固定检测输入360帧业务事实哈希一致；生产关闭换道的本机三进程有效330.97秒显示输出7.06 FPS，Kafka关闭、无地图包，不代表入库吞吐。auto_hover_off候选有61帧关联ID集合差异，不默认启用；冲突按同车对±5处理帧类似事件比较，持续正例降频可匹配、短暂正例仍可能完全漏检，间隔推荐1。两小时长稳按用户要求取消。详见FPS_MODES_VALIDATION_20261201.md。

## 2026-11-04 .3接收性能修复回归

Mac/MPS真实素材100帧复跑55 PASS / 0 FAIL / 1 WARN，direction_stats为空；未达到历史56/0/0。新缓存/关联成本差分、697项合并回归及ARM64组件测试见FPS_RECEIVER_REGRESSION_20261104.md，不构成UOS/NPU或3 FPS验收。

> 2026-11-04 本机优化复跑现有100帧素材检查：55 PASS / 0 FAIL / 1 WARN（direction_stats为空），原门控对照同55/0/1，未达到历史56/0/0，不能标记该门槛全绿。不是五分钟现场FPS或完整逐帧业务差分。见FPS_OPTIMIZATION_LOCAL_VALIDATION_20261104.md。

# 端到端测试报告：inter_xqh 视频 + SRT 遥测

## 2026-11-03 页面FPS下降排查边界

小清河北路真实MPS任务用于页面FPS诊断。确认并修正Mac三进程tracker→show每帧传输完整历史的增长路径，完整分析/归档不裁剪，绘图像素对照及相关组合测试通过。但最终短时实测仍有低FPS波动，未恢复持续12FPS，不宣布整体性能修复完成；最终任务保留运行，未跑全片EOF或封存对账，精度基线不变。详见[排查报告](LOCAL_FPS_REGRESSION_20261103.md)。


## 2026-11-03 本地页面短时真实回归

通过页面创建原生MPS任务pipe-85006b3a（抽帧3、Mac默认三worker），视频/遥测/统计/BEV真实更新，约103秒后页面主动停止，活动管道归零。瞬时采样2.8FPS、22.2km/h、193条地图轨迹不作性能/精度基准。停止日志SystemExit143被标WORKER_FAILED，离线遥测404和系统页缺key提示保留待修。未跑全片自然EOF、封存/入库逐条对账或本视频算法基线；历史回放正例使用既有任务。本轮不新增正式精度/四worker/生产验收结论，详见[页面回归报告](LOCAL_BROWSER_REGRESSION_20261103.md)。


## 2026-11-03 四进程/采样v2工程验证边界

本次增加增量归档进程与事件保真采样、全量统计摘要，已进行合成轨迹/源序列、ARM64队列/入口、Kafka/PG/Console工程验证；本报告视频没有因本次改动重新完整跑片，旧视频与精度结论保持。0.2m/2px是相对原始序列的插值误差，不是实测定位RMSE。真实UOS/NPU/FPS与IDF1/HOTA等指标仍未新增通过结论。见FOUR_PROCESS_SAMPLING_20261103.md。


## 2026-10-19 .4绘制优化验证边界

用户应用.3后报告0.9FPS；.4只优化候选标签局部混合和headless无用缩放。31项绘制/EOF回归与原ARM镜像随机背景/边缘/重叠逐像素对照通过；实际包200候选4K为旧1333.519ms/新23.401ms。未重跑本视频或真实NPU，新现场日志及整体吞吐待验，不新增精度或全片结论；见DEPLOYMENT_INTRANET_VALIDATION.md。

## 2026-10-19 累计.3验证边界

本轮修复任务启动等待、配置后就绪logger及二维影子求解；Python92项/1subtest、Console284项/构建、原ARM64镜像真实入口监听及173×177数值/ID对照通过。没有重跑XQH全片或真实NPU，不新增正式精度或现场吞吐结论；详见DEPLOYMENT_INTRANET_VALIDATION.md。

## 2026-10-19 启动就绪握手修复边界

本轮复现并修复Hydra禁用VideoServer logger导致的网页启动超时；原ARM64镜像完成真实监听/握手/初始化JPEG传输正反例，聚焦58项及1 subtest通过。没有重跑本视频、NPU推理或精度/吞吐验证，既有视频基线不变；详见DEPLOYMENT_INTRANET_VALIDATION.md。

## 2026-10-19 全量发布验证边界

本次构建ARM64离线镜像及宿主源码全量包，不含模型/视频；验证发布工具、Platform/Console回归、隔离ycx_prod.drone首次与重复初始化及两套新head。没有重跑XQH全片、正式精度或真实NPU推理，既有视频基线不变。打包与后续源码更新步骤见`RELEASE_PACKAGING_GUIDE.md`。

## 2026-10-18 本机系统回归

旧100帧MPS基线为55 PASS/0 FAIL/1 WARN（检测/遥测/H均100/100、运动补偿90/100）；未达到历史56/0/0。该脚本未接当前地理参考/后投影资格链，方向统计为空不能仅归因轨迹短，也不替代完整当前链方向验收。

另用既有前20秒派生MP4及原SRT，根Compose独立road9.public/Kafka、原生Platform/MPS、main_optimized.py自然EOF：191完成轨迹、6761/6761点、统计50/遥测60、running/sealed两消息归并一条Mission；303/303排空、落库差异0、实际回放无截断。未写canonical业务Topic/事实表，冲突0不构成正例验收，世界点可空不构成精度验收。根/前端首轮超时、现有服务失应及恢复、Kafka健康探针和ADR证据门禁均保留，不能据隔离闭环宣布系统整体通过。并发环境下约236.944秒验收耗时不作受控吞吐基准。未复跑全992秒及mp4728；完整报告见`docs/test_report_regression_20261018.md`，证据见`output/regression/20261018/isolated/`。

## 2026-10-18 日志与宿主源码发布验证边界

本轮规范logging、阶段等待诊断及宿主源码挂载，执行器/EOF/几何/Ascend/日志/部署等聚焦组合94项及1 subtest通过；另有最终日志/升级路径定向验证、真实旧ARM64镜像只读资源与源码导入检查。未重新运行本视频全片或真实NPU推理，不新增MPS/NPU吞吐或精度结论。正式源码包、日志位置和升级边界见DEPLOYMENT_INTRANET.md及其验证报告。

## 2026-10-18 生产问题复现边界

本轮XQH原生MPS用于视频代理与关闭路网的通用统计短时验证，采到FPS7.1/均速20.9；主动停止，未跑全片EOF或生成精度真值。mp4728未重跑。生产NPU/内网及指标断点仍待现场证据，详见DEPLOYMENT_INTRANET_VALIDATION.md。

## 2026-10-17 intranet.3临时数据库验证边界

本轮新增同机ARM64 PG17.10/PostGIS3.6.4/TimescaleDB2.28.2，实测迁移、时序/空间写读、重启和同版本备份恢复；未重跑本视频或修改检测/跟踪实现。
平台400项、发布/管道89项及镜像真数据库5场景通过不替代视频/生产NPU验收。最近XQH仍55 PASS/0 FAIL/1 WARN（前100帧方向为空），旧mp4728证据保持。
详情见DEPLOYMENT_INTRANET_VALIDATION.md；正式精度与HG恢复兼容性均未新增结论。

> **当前范围说明（2026-07-30）**：当前工作树的 xqh 前 100 帧算法/管道防回退证据为 `55 PASS / 0 FAIL / 1 WARN`；最新完整 992 秒 adaptive 原生 MPS 回放在 road9 排空后功能验收通过。ADR-019 strict 的 9 项代码/拓扑检查通过，但 `local_runtime_evidence` 仍为外部门禁。项目不建设人工轨迹标注工作包，因此当前口径是 `local_engineering_acceptance_passed / production_accuracy_not_claimed`。

按类别、尺寸、飞行阶段和轨迹寿命的可复现拆解见
`docs/ADAPTIVE_DETECTION_TRACKING_ANALYSIS_20260730.md`。它确认稳定悬停小目标工程覆盖为 45.32%，
离场高运动阶段为 4.77%；这不是 Precision/Recall。生命周期回退已经为 0，但不能据此宣称所有
检测都保持身份。派生机器报告为同目录 `detection-tracking-analysis.json`。

**最近复跑日期**: 2026-07-30
**测试资产**: `test_videos/inter_xqh/`  
- 视频: `DJI_20260403142902_0001_V小清河北路与水屯路路口.mp4` (5.4GB, 4K, 16.5min)  
- 遥测: `telemetry.srt` (29,741 条记录, 逐帧@30fps)

## 2026-07-30 adaptive 全局默认、小目标覆盖与轨迹连续性全流程

仓库默认配置不再读取旧 `ADAPTIVE_IMGSZ_ENABLED=false` 环境变量；Platform 子进程启动与
`scripts/run_native_mps_replays.py` 均显式默认开启 `detection_node.adaptive_imgsz.enabled=true`。
只有 `--no-adaptive-imgsz` 可作为隔离的固定尺寸诊断。`uav_stats` 新增向后兼容
`recognition_diagnostics`，按源画面统计合法 YOLO 框、当前 ByteTrack 输出、未关联检测，以及面积
`<=4096px²` 的小目标检测/轨迹分类计数和同帧转化率；无批准真值时不把这些工程覆盖率称为
precision/recall。

完整隔离运行使用 `run_id=native-mps-20260730T135507Z-SRC-INTER-XQH-0403-PM`、
`pipeline_id=pipe-467f219e`、camera/Topic 后缀 `6301`、`frame_stride=10`、原生 MPS、adaptive 与
生产 ShowNode。真实 AGL 130m 使 1696/1696 个 Stats 样本均为 960 档；2975/2975 个抽样帧写入
3840×2160 成片并自然 EOF。Kafka 捕获 `1696 stats / 1766 track_complete / 6 conflict / 2769 telemetry`，
TCC schema 校验失败 0；publisher 覆盖 `6231/6231`、TCC evidence `6/6`，drop 均为 0。

识别工程结果：1696/1696 统计采样帧有检测，合法 YOLO 检测 243,887、当前输出图像轨迹 143,612，
同帧 detector-to-track 比例 0.5888；小目标 YOLO 检测 151,874、当前输出轨迹 66,688，同帧比例
0.4391，非法检测几何 0。YOLO 的 `motor` 检测为 81,602，其中绝大部分属于小目标口径；该结果证明
adaptive 960 下小目标检测链确实运行并可被跟踪器消费，但未关联数包含 ByteTrack 首帧确认、短时
低分/遮挡和潜在假阳性，不能解释为漏检率或召回率。

Kafka 生命周期只读后审计覆盖 1696 个 Stats：`same_id_mature_to_candidate_count=0`，active/mature
峰值为 174/136；1766 个完成消息对应 1766 个唯一 `(pipeline_id, track_id)`，重复完成、重复消息 ID、
缺终止原因均为 0，原因是 `association_ended=1762 / natural_eof=4`。单元回归另覆盖
640→960→1280 切档并夹一次短时漏检，恢复后保持同一 ID 且无终止；超过 2 秒的真实关联丢失仍按
契约结束，系统不承诺在没有检测证据时永久维持旧 ID。

首轮 runner 在自然 EOF 后 30 秒观察点为 Kafka 1696 / road9 1485 stats，因落库积压保留
`result.json: passed=false`；随后只读等待后 road9 追平为 `1696/1766/6/2769`，mismatch 为空，
独立 `post-drain-result.json` 功能验收为 passed。原始时点证据未覆盖。机器产物位于
`output/native-mps/xqh-adaptive-small-target-20260730/`，生产浏览器截图为
`output/playwright/xqh-adaptive-small-target-console-live-6301.png`。

性能仍不是生产通过项：YOLO 960 的 p50/p95/max 为 195.4/1128.8/2997.9ms，整帧 p50/p95/max 为
9022.3/15656.9/22083.0ms，运行期间并发执行全量测试，不能据此宣称实时性能。自动化门禁为根
`220 passed`、Platform `236 passed / 5 skipped / 10 subtests`、Console2 `149 passed` 与 build、
xqh `55 PASS / 0 FAIL / 1 WARN`；ADR-019 strict 仍只有 `local_runtime_evidence` 外部门禁。
IDF1/HOTA、正式 ID switch、位置 RMSE、速度 MAE、precision 和 recall 继续为 `not_evaluated`。

---

## 2026-07-30 排队车辆生命周期修复与历史只读审计

最小复现固定为三辆稳定排队车：同一组 ID 在 2 秒成熟后，旧实现会在 33.0 秒被
`buffer_analytics × 60 + min_time_life_track` 年龄清理，33.1 秒批量回到候选 `C`，约 35 秒再次
成熟。修复后 `buffer_tracks/active_tracks` 只表示关联生命周期尚未结束的轨迹，另行输出
`mature_tracks/candidate_trajectories/completed_tracks`；70 秒连续回归覆盖 33 秒和 66 秒两个统计
窗口，成熟 ID 始终正式、完成事件为 0、`same_id_mature_to_candidate_count=0`。

30 秒 `buffer_analytics` 已下沉为独立道路入口事件窗口。每个成熟 ID 首次满足道路归属和 3 秒
存在要求时只登记一次；窗口到期只让 `roads[].activity` 下降，不影响活动车辆数、排队数、框型或
尾迹。候选仅供预览，速度、方向、车道、流量、拥堵和 TCC 统一先应用成熟轨迹视图。

`scripts/audit_track_lifecycle.py` 在 PostgreSQL read-only 事务中审计现有 road9，未执行删除、合并
或回写。结果为 6,403 个异常 `(pipeline_id, track_id)` 对，其中 2,227 对重复完成、6,403 对至少
一条完成记录缺少 `termination_reason`，涉及以下 9 个历史 Pipeline，全部不可用于正式统计：
`pipe-23be5fff`、`pipe-362cddef`、`pipe-375d09f2`、`pipe-49dbecd8`、`pipe-5087e489`、
`pipe-bbb756aa`、`pipe-bd38fc5b`、`pipe-ef4d85b1`、`pipe-f4473a81`。

新增边界回归覆盖短时漏检、超过 2 秒关联丢失、源时间跳变、地图/地理降级恢复、自然 EOF 重复
flush、legacy 超时和候选业务隔离。最后一项红测发现 legacy 超时虽完成轨迹，但帧级
`tracking_diagnostics.lifecycle.termination_reason` 可能缺失；现已统一写入 `association_timeout`，
且同一成熟轨迹重复处理仍只完成一次。

代码门禁为根 `217 passed`、Platform `233 passed / 5 skipped / 1 warning / 10 subtests`、生命周期与
业务隔离专项 `85 passed`、Console2 `149/149` 与 production build。`test/test_pipeline_inter_xqh.py` 在
`.venv-mps` 为 `55 PASS / 0 FAIL / 1 WARN`，唯一警告是前 100 帧 `direction_stats` 为空，未冒充
`56/0/0`。ADR-019 strict 的 9 项代码/拓扑检查通过，但现有 `local_runtime_evidence` 仍为 blocker。

最终隔离回放使用 `run_id=native-mps-20260730T082259Z-SRC-INTER-XQH-0403-PM`、
`pipeline_id=pipe-fb1fa469`、camera/Topic 后缀 `6101`、`frame_stride=14`（29.97fps 下源时间间隔
0.467 秒）、固定 MPS 640，完整 992 秒素材自然 EOF，Runner `passed=true`。Kafka 与 road9 精确
一致为 `881 stats / 1210 track_complete / 0 conflict / 1964 telemetry`；1210 个完成事实对应 1210
个唯一 track ID 和 1210 个唯一确定性 message ID，缺终止原因、重复完成、错误确定性 ID 均为 0，
终止原因为 `association_ended=1207 / natural_eof=3`。881 个统计样本中生命周期计数错位、
active/candidate 载荷重叠、`same_id_mature_to_candidate_count` 非零样本均为 0。

源时间 33.166 秒为 `active=109 / mature=102 / candidate=7`，35.035 秒为
`105 / 102 / 3`，65.866 秒为 `77 / 76 / 1`；33/35/66 秒有 61 个相同成熟 ID 持续存在，完成
事件仅来自明确 `association_ended`，没有统计窗口终止原因。生产 ShowNode 成片为
`output/native-mps/xqh-lifecycle-6101-20260730/SRC-INTER-XQH-0403-PM/DJI_20260403142902_0001_V小清河北路与水屯路路口.mp4`；
首轮浏览器整页证据为 `output/playwright/xqh-lifecycle-pipe-fb1fa469-source-33.png`，同一成片抽取的
首次成熟、33、35、66 秒帧分别为 `output/playwright/xqh-show-node-source-2.png`、
`xqh-show-node-source-33.png`、`xqh-show-node-source-35.png`、`xqh-show-node-source-66.png`。
无外部批准真值，IDF1/HOTA、正式 ID switch、位置 RMSE 与速度 MAE继续为 `not_evaluated`。

---

## 2026-07-27 TCC 告警与检测画面轨迹锚点回归验收

对比 7 月 13 日前后截图与 Git 历史后确认是两个独立变化。TCC 红/橙分级自提交
`04b5ff14`（2026-07-06）已存在：旧图的 `TTC 1.1s/0.8s` 为 critical 红色，新图的
`TTC 3.1s` 为 warning 琥珀色；提交 `2e9ca71b`（2026-07-13）只改变了标签透明度、
冲突目标之外的标签显示以及 TTC 徽章偏移方式。当前 `ShowNode` 已将正式 warning TCC 的连线、
端点与徽章统一改为红色，candidate 的琥珀虚线语义不变。

轨迹从车辆中部移到侧边的直接根因是提交 `40b73e8d`（2026-07-25）：旧
`supervision.TraceAnnotator` 默认使用 bbox `CENTER`，新图像历史把
`trajectory_px` 与 `trajectory_display_px` 都写成 `(bbox_center_x, bbox_bottom_y)`；该固定底边点在
横向或斜向目标上视觉上位于车身侧边。修复后 `trajectory_px/trajectory_enu_m/trajectory_gcj02`
继续使用底边接地点，只有渲染专用 `trajectory_display_px` 使用 bbox 中心并接受
`camera_motion_warp` 递推；无 association display history 的 legacy ShowNode 回退也使用
`TrackElement.trajectory_points` 中心。该修复不把显示坐标写入 Kafka 正式轨迹，不改变速度、车道、
TCC 或质量门禁。

TDD 最小复现先证明 bbox `[20,10,40,50]` 的业务点和显示点均错误为 `[30,50]`，修复后业务点
保持 `[30,50]`、显示点恢复 `[30,30]`。生产节点链
`GroundTrajectoryTrackerNode → PostTrackingWorldProjectionNode → TrackerInfoUpdateNode → ShowNode`
视觉验收进一步得到横向车辆业务接地点 `y=390`、显示中心 `y=360`，并在同帧看到红色
`TTC 3.1s` warning 告警；证据为 `output/visual-qa/tcc-track-center-restored.png`。

最终门禁：轨迹/ShowNode 聚焦 `29 passed`，根 `153 passed`，Platform
`215 passed, 5 skipped, 1 warning, 10 subtests passed`，真实 XQH 前 100 帧
`56 PASS / 0 FAIL / 0 WARN`，Console2 单 worker 全量 `147 passed` 且 production build 成功。
Console2 默认并行全量曾两次在未修改的 `LiveModules.test.jsx` 同一 5 秒用例超时；该用例聚焦复跑
1.14 秒通过，单 worker 全量 26.03 秒通过，因此记录为测试并发时序波动，不修改前端测试超时。
历史内容寻址关键帧保持字节不变，运行中的检测 Pipeline 需重启后才加载新渲染代码。

---

## 2026-07-25 xqh TCC 两图全链路实跑

本轮只使用 canonical SourceProfile `SRC-INTER-XQH-0403-PM`、真实 4K MP4、逐帧 SRT、发布地图
`CMV-b83a25740598430bb996f75d` 和原生 macOS arm64/MPS；未注入历史 Kafka 消息、未复用旧事件、
未降低 TCC 阈值。运行器原先按目录中的旧 `road_data_version` 精确找图，因 V1 已 retired 而被
Stage-1 正确拒绝；现改为从最新 `lane_verified` 地图开始，验证其是否包含当前 SourceProfile 的
verified visual registration，Pipeline 环境中的 road version 也以实际 Runtime Bundle 为准。
聚焦回归 `platform/tests/test_native_mps_replay_runner.py` 为 `15 passed`。

当前正式 `hover_cruise_v1` 运行 `native-mps-20260725T124558Z-SRC-INTER-XQH-0403-PM` 自然 EOF，
返回码 0，使用 `frame_stride=10 / imgsz=640`，产生 730 条 stats、2,645 条完成轨迹和 0 条 TCC；
730 份漏斗诊断为 `no_eligible_candidates=619 / quality_gate_blocked=111`，候选 pair、预测候选和
业务事件均为 0。该结果是正式巡航质量门禁下的合法零检出，不允许用 legacy 事件替代或称作正式 TCC。
机器输出位于 `output/native-mps/xqh-tcc-exact-show-20260725/summary.json`。

为验证用户指定的旧检测器关键帧兼容链，另以显式 `hover_only_legacy` 运行同一真实素材和 V2 地图。
Pipeline `pipe-6bf46bdb` 在 Kafka 故障前自然产生 2 条严格 `path_intersection` 事件；验收直采为
`tcc_event_count=2 / invalid_tcc_events=[]`。随后 Docker 内部磁盘满导致 Kafka 重启、验收 Consumer
报 `Invalid file descriptor`，因此该批次在约 494 个 stats 后提前终止，不能标为自然 EOF 通过。
删除 9.379GB 可重建 Docker build cache 后 Kafka 恢复 healthy；未删除任何卷、road9、Kafka 日志
或事件证据。Platform 恢复消费后，road9 对账出该 Pipeline 的 2/2 新事件。

最新事件 `69971837e302c2074d6cce34ae803d49e27ad1db` 为 TTC 3.11s、PET 0.08s、
`evidence_status=complete`，证据严格只有 `conflict_original_frame` 与 `conflict_detector_frame`。
两条事件共 4 个 managed JPEG，逐对象复算大小和 SHA-256 全部匹配，声明与解码尺寸均为
`3840×2160`。真实 Chromium 页面显示 `SRC-INTER-XQH-0403-PM / pipe-6bf46bdb / V2`，两图均
`complete=true / naturalWidth×naturalHeight=3840×2160`；检测图全屏可见实际检测框、轨迹、冲突
连线和 `TTC 3.1s`，Console 为 `0 error / 0 warning`。页面证据位于
`output/playwright/xqh-tcc-event-69971837-detector-fullscreen.png`。该 legacy 事件质量在页面明确为
`degraded`，仅证明“检测器实际 Show 输出 → 本地 managed 对象 → Kafka → road9 → Console2”证据链，
不升级为正式巡航业务结论。

本轮最终自动化门禁为：根 `150 passed`；Platform `215 passed, 5 skipped, 1 warning,
10 subtests passed`；Console2 `18 files / 147 tests` 且 production build 成功；系统 ruff 与
`git diff --check` 通过。`.venv-mps` 未安装 ruff，因此 lint 使用当前仓库环境可用的系统 ruff；
Kafka 与 road9 最终均恢复 `healthy`。

---

## 2026-07-25 TCC 检测器两图本地证据全流程复验

用户对比检测器原输出 `test_videos/videos_out/conflict_20260722_161459_critical_ttc0.2s_m82_nm3289.jpg` 后发现，上一轮页面的“检测器帧”实际是 `KafkaProducerNode` 在 `ShowNode` 之前另行重绘的图片，与检测器 `conflict_*.jpg` 不一致。因此原有 `960×540` 页面加载检查只证明结构可读，其“检测器真实输出”语义验收结论作废。

修复后 `KafkaProducerNode` 只冻结待发布 TCC 信封；显示进程复制绘制前原帧，再让 `ShowNode` 产生实际 `frame_result`，`TccEvidencePublisherNode` 按原尺寸/JPEG 95 固化两图后才可靠发布。`utils_local/event_evidence.py` 已删除所有目标框、标签、轨迹和冲突重绘逻辑；`VideoSaverNode` 保留原有 `conflict_*.jpg` 输出。精确像素回归证明 managed 检测图等于实际 `ShowNode.frame_result` 经同参数 JPEG 编码的结果，不存在证据侧重绘。

真实链路使用原生 macOS arm64/MPS、`hover_only_legacy`、`frame_stride=10`、`imgsz=640` 将 `SRC-MP4NEW-CH-0625-AM` 回放至自然 EOF。运行 `native-mps-20260725T115908Z-SRC-MP4NEW-CH-0625-AM` 返回码 0，耗时 1058.428 秒，产生 798 条 stats、4,005 条完成轨迹和 10 条 TCC；`invalid_tcc_events=[]`。10/10 事件共 20 个 managed JPEG，逐文件重算 SHA-256 与描述符全部一致，声明尺寸与解码尺寸全部一致，且全部为 `3840×2160`。机器输出位于 `output/native-mps/tcc-exact-show-20260725T115852Z/summary.json`。

本机 road9 已持久化该 Pipeline 的 10 条新事件。最新事件 `742e05c850094b00627e9b333e60c476bd4f7143` 为 `complete / 2 evidence_refs`；真实 Chromium 页面仅渲染“原始画面”和“检测器输出的 TCC 画面帧”，两图都是 `complete=true / naturalWidth×naturalHeight=3840×2160`。检测图全屏可见 FPS、真实目标框、轨迹、冲突 ID 和 TTC，与检测器原有 `conflict_*.jpg` 样式一致；浏览器 Console 为 `0 error / 0 warning`。页面证据位于 `output/playwright/tcc-exact-show-event-742e05c8-fullscreen.png`。

本轮自动化门禁为：根 `150 passed`；Platform `214 passed, 5 skipped, 1 warning, 10 subtests passed`；Console2 `18 files / 147 tests` 且 production build成功；Python ruff 与 `git diff --check` 通过。该验收证明本机开发闭环，不替代生产 MinIO、对象存储凭证、保留策略、HA、容量和灾备验收。

---

## 测试结果：56 PASS / 0 FAIL / 0 WARN ✅

2026-07-25 当前工作树复跑 `python test/test_pipeline_inter_xqh.py` 通过：`56 PASS / 0 FAIL / 0 WARN`。前100帧真实 YOLO+SRT 管道耗时20.1s（CPU），检测目标帧率100/100、累计8005个目标、遥测注入100/100、H矩阵100/100、运动补偿90/100、机非冲突事件数0。历史各轮检测数量受模型运行确定性影响，不能解释为ID精度变化。

## 路口项目、视频发现与渠化发布验收（2026-07-22）

- 路口项目 `IPR-1853f6704b79c593c892f8ea` 以路口优先路径接入 `SRC-INTER-XQH-0403-PM`；901 秒悬停段的 WGS84 中心为 `[117.022326, 36.702909]`，固定版本转换后的 GCJ-02 中心为 `[117.028267426, 36.703260199]`，距 RoadContext `011wwe0z19700001` 中心 4.532m，绑定质量为 `auto_high_confidence`。
- 同一素材再由视频优先任务 `VIJ-b4c364c26c894bea8cc7b164` 发现并绑定已有项目，返回同一绑定 `SIB-bedd6eedfa9e4ed5a34b28e4`；绑定总数保持 1，项目继续为 `published/revision 5`，证明两条入口汇聚且重复解析不会复制绑定或回退项目阶段。
- 把 XQH 素材按路口优先方式提交给解放东路与海右路项目时，任务 `VIJ-375a5278dda24d1eac418415` 返回 `409 video_intersection_mismatch` 并携带真实 XQH 候选；纯 MP4 任务 `VIJ-d6df8724330d4fd5aa5f34f0` 返回 `awaiting_confirmation/manual_unverified/telemetry_unavailable`，两类异常均未静默绑定或套用路网。
- 真实关键帧任务 `lane-011wwe0z19700001-FRM-4221C85DCB81` 使用 3840×2160 原图和 map ENU 单应矩阵；车道先裁剪到影像范围，再由服务端统一执行 pixel→ENU→GCJ-02，生成 V2 `CMV-b83a25740598430bb996f75d` 的 32 条 `imagery_fitted` 车道和 4 条停止线。
- 配准 `VRG-3351d2719cf74f1798ef0fc0` 已验证；4 个控制点重投影 P95 为 `7.105427357601002e-15m`，拓扑问题 0，方向、停止线、自交和重叠检查均通过。
- Console2 项目工作台由 `admin` 真实执行“提交检查 → 六项检查通过 → 发布 lane_verified”；审计记录 `CRV-3ea5a0e3073d4c97bed3a9ea` 保存六项全真清单、意见和 actor 1。空清单调用返回 `422 calibration_review_incomplete`。
- 发布后 V2 为唯一 `lane_verified`，V1 `CMV-1d3dedffa32145dca68c148d` 自动变为 `retired`；Runtime Bundle 返回 V2、GCJ02、转换版本 `wgs84-gcj02-local-enu/v1` 和 32 条车道。浏览器运行应用页命中新 V2，console error/warning 均为 0。
- 当时自动化门禁为 Platform `201 passed / 5 skipped / 10 subtests passed`、Console2 `17 files / 125 tests` 和 XQH `56 PASS / 0 FAIL / 0 WARN`；本段保留2026-07-22路口发布历史。当前总基线已提升为根 `139 passed`、Platform `207 passed / 5 skipped / 10 subtests`、Console2 `139 passed`，ADR-019 strict 本机审计 `10/10`。

### Phase 1: SRT 遥测解析 (7/7)
| 检查项 | 结果 | 详情 |
|--------|------|------|
| 文件存在 | ✅ | telemetry.srt |
| 记录数 > 0 | ✅ | 29,741 records |
| 时长 > 0 | ✅ | 992s (16.5min) |
| 字段完整 | ✅ | timestamp, lat, lon, height, gimbal_pitch/yaw, focal_len |
| GPS有效 | ✅ | lat=36.702909, lon=117.02233 |
| 高度 > 0 | ✅ | 130.0m (相对高度) |
| SRT特有字段 | ✅ | focal_len=24.0mm |

### Phase 2: 视频读取 (6/6)
| 检查项 | 结果 | 详情 |
|--------|------|------|
| 可打开 | ✅ | OpenCV VideoCapture |
| 分辨率 | ✅ | 3840×2160 (4K) |
| FPS | ✅ | 30.0 fps |
| 时长 | ✅ | 992s |
| 遥测/视频匹配 | ✅ | ratio=1.00 (完美1:1) |
| 首帧可读 | ✅ | shape=(2160, 3840, 3) |

### Phase 3: 节点实例化 (8/8)
全部8个节点成功实例化：
HomographyCalibrationNode, MotionCompensationNode, SpeedEstimationNode,
DirectionFlowNode, LaneAnalysisNode, TrajectoryNode, ConflictDetectionNode, CalcStatisticsNode

### Phase 4: 遥测→单应性→运动补偿 链路 (14/14)
- **GPS锚点**: (36.702909, 117.022330), gimbal_yaw=0.7°
- **H矩阵**: 3/3 时间点有效 (mode=telemetry)
- **运动补偿**: 3/3 时间点有效 (hover=True)
- **像素→世界变换**: 图像中心→(0.00, 0.00)m ✅

### Phase 5: VideoReader集成 (6/6)
- 20帧全部注入SRT遥测数据
- 帧级同步精度: 0.033s

### Phase 6: 完整管道 (9/9)
| 指标 | 值 |
|------|------|
| 处理帧数 | 100 |
| 处理速度 | 0.2 fps (CPU, 4K输入，100帧约541.4s) |
| 检测率 | 100/100 帧 (100%) |
| 累计检测 | 8,051 目标 |
| 遥测注入 | 100/100 (100%) |
| H矩阵 | 100/100 (100%) |
| 运动补偿 | 90/100 (前10帧为锚点采集期) |
| 方向统计 | ✅ straight/left_turn/right_turn/u_turn/unknown |
| 车辆数 | 82 |
| 活跃轨迹 | 86 |
| 机非冲突事件数 | 0 |

---

## 修复的问题

### Bug #1: `_handle_conflict` 格式化崩溃
**文件**: `platform/app/kafka/consumer.py`  
**问题**: `data.get('ttc_sec', '?')` 返回字符串 `'?'` 后接 `:.1f` 格式化导致 TypeError  
**修复**: 先转为 float 再格式化，加 try/except 防护

### Bug #2: `/ready` 端点混合类型
**文件**: `platform/app/main.py`  
**问题**: `pipelines_active` (int) 混入 services dict，导致 `all_ready` 始终为 False  
**修复**: 将 `pipelines_active` 提取为独立字段，不混入 services 状态判断

### Bug #3: `run_local.py` 旧版 topic pattern
**文件**: `platform/scripts/run_local.py`  
**问题**: 仍使用旧 topic pattern，漏掉 track_complete/conflicts/telemetry/system_metrics
**修复**: 更新为 `((statistics|track_complete|conflicts|telemetry)_.*|system_metrics)`

### 改进: Phase 4 测试预热
**文件**: `test/test_pipeline_inter_xqh.py`
**问题**: 仅喂3帧但锚点需10帧，导致运动补偿始终为 None  
**修复**: 增加12帧预热阶段建立GPS锚点

### 改进: SRT 遥测支持
**文件**: `test/test_pipeline_inter_xqh.py`
**变更**: 从 JSON file 切换到 SRT 源 (source: "srt", time_offset: 0)

### 改进: xqh 机非冲突误报压制
**文件**: `nodes/ConflictDetectionNode.py`
**变更**: 默认 `enable_same_time_cpa=false`，业务口径只接受未来路径交点/PET 候选，避免 0.9m~1.7m 中心点擦肩经过被判成相撞；CPA 保留为显式开启扩展，且 `pet_sec=0` 不作为 PET hard 证据。右转/左转场景新增 `min_turn_leg_m=2.0m`，且机动车正常转弯 heading 变化不计作避险急转向。前 100 帧真实检测链路中 `conflicts=0`。

### 改进: PET-only 与回放红圈误导修正
**文件**: `nodes/ConflictDetectionNode.py`, `traffic-fly-console/src/features/monitoring/`
**变更**: `PET<=1s` 不再单独触发 near-miss；当 `TTC>1.5s` 时必须叠加急刹、非机动车急转向或停车/让行证据，压制 TTC 2.x 秒、轨迹错位但低 PET 的误报。BEV 冲突回放风险圈和距离辅助线锚定事件预测冲突位置，而不是两车当前播放点中点。

### 改进: 路径交点同一时空占用门槛
**文件**: `nodes/ConflictDetectionNode.py`
**变更**: 路径交点 PET 候选不再只看“预测射线相交 + 到达时间差”。双方到达交点这段时间内的连续同刻最小中心距必须进入 `same_time_collision_radius_m=0.8m` 共同冲突区，否则不上报；这会过滤回放中虚线/红圈看起来相交、但轨迹并无同一时空碰撞概率的样本。新增回归测试覆盖“到达时间差达标但同刻中心距离超过实际碰撞半径”场景；`test/test_refactor_unit.py` 为 `52 PASS / 0 FAIL`。

### 改进: 预测方向优先使用最近轨迹段
**文件**: `nodes/ConflictDetectionNode.py`
**变更**: TCC 预测不再直接使用 `SpeedEstimationNode` 的线性回归速度方向外推；有历史轨迹时，未来方向取最近一个有效轨迹段，速度大小仍沿用测速节点的米/秒估计。新增回归测试覆盖“历史轨迹直行但回归速度指向虚假交点”的截图类误报；inter_xqh 前 100 帧真实 YOLO+SRT 验证仍为 `56 PASS / 0 FAIL / 0 WARN`、冲突事件数 `0`。

### 改进: TCC 业务口径字段与 CPA-only 回放过滤
**文件**: `nodes/ConflictDetectionNode.py`, `traffic-fly-console/src/features/monitoring/`
**变更**: conflict 事件新增 `prediction_type`，默认业务冲突输出为 `path_intersection`，路径交点场景 `distance_m=0.0`。Monitoring WebSocket 入口过滤 `prediction_type=same_time_cpa` 的中心点擦肩事件；旧格式事件仅在 `distance_m≈0.0` 时按路径交点兼容，带 `prediction_type=path_intersection` 但 `distance_m` 非零的畸形消息也会被过滤，避免截图中 0.9m/1.3m/1.7m 这类无共同冲突点的旧/扩展事件进入机非冲突回放列表。

### 改进: 冲突历史复盘证据持久化
**文件**: `platform/app/utils/influx_query.py`, `platform/tests/test_influx_query.py`, `docs/DATABASE_SCHEMA.md`
**变更**: `write_conflict_event()` 不再只写入最小 ID/TTC/distance 字段，现完整持久化 `prediction_type`、`conflict_scene`、`pet_sec`、`arrival_time_delta_sec`、双方到达时间、`conflict_angle_deg`、`evidence`、`risk_score`、预测位置和 GPS 锚点；`query_conflict_events()` 会把 JSON 字段还原为数组。验证：`python -m pytest platform/tests/test_influx_query.py -q` 为 `6 passed`。

### 改进: GIS 历史冲突证据复盘
**文件**: `traffic-fly-console/src/features/gis/index.tsx`, `traffic-fly-console/src/lib/api.ts`, `traffic-fly-console/src/features/gis/index.test.tsx`
**变更**: GIS 页在展示历史轨迹的同时调用历史冲突 API，显示冲突 pair、TTC/PET、业务场景、near-miss 证据和风险分，让操作员不离开平台即可从实时冲突进入事后证据链复盘。验证：`npm test -- gis/index.test.tsx` 为 `1 passed`。

---

## 平台集成验证

### 模块导入 ✅
所有12个Python文件语法检查通过，2个YAML文件验证通过。

### API 端点 ✅
核心 API smoke test 确认管道、路口、无人机、轨迹、告警、系统状态接口可在最小 FastAPI app state 下访问，含:
- `GET/POST /api/v1/pipelines` — 管道管理
- `GET /api/v1/pipelines/summary` — 管道概览
- `GET/DELETE /api/v1/pipelines/{id}` — 管道操作
- `GET /api/v1/pipelines/{id}/status` — 管道健康
- `GET /api/v1/intersections` / `/summary` — 路口与态势概览
- `GET /api/v1/drones` — 无人机状态
- `GET /api/v1/trajectories/{intersection_id}` — 轨迹复盘查询
- `GET /api/v1/trajectories/{intersection_id}/conflicts` — 历史冲突证据查询
- `GET /api/v1/alerts` — 告警列表
- `GET /api/v1/system/health` — 系统健康
- `platform/tests/test_core_api_routes.py` 覆盖以上核心 API 可访问性。
- 2026-07-02 live `/ready` 返回 `database/kafka/influxdb/pipeline_manager=healthy`，`pipelines_active=0`
- 默认账号 `admin/admin123` 登录成功；受保护 API 已验证 `/api/v1/pipelines`、`/api/v1/intersections/summary`、`/api/v1/drones`、`/api/v1/alerts`
- 2026-07-02 OpenAPI verification：`path_count=55`、`operation_count=58`，核心路由 `/api/v1/pipelines`、`/api/v1/intersections`、`/api/v1/drones`、`/api/v1/trajectories/{intersection_id}`、`/api/v1/trajectories/{intersection_id}/conflicts`、`/api/v1/alerts`、`/api/v1/system/health` 均存在。

### WebSocket 通道 ✅
- `intersection:{id}` → stats, track_complete, conflict 消息
- `alerts` → 新告警推送
- `telemetry:{drone_id}` → 实时遥测
- `system` → GPU/系统指标
- WebSocket 端点：`/ws/realtime`
- Kafka topic pattern：`((statistics|track_complete|conflicts|telemetry)_.*|system_metrics)`
- 2026-07-02 live WebSocket 握手：订阅 `system` 返回 `{"action":"subscribed","channel":"system"}`

### PipelineManager 容器启动依赖 ✅
- `platform/Dockerfile` 安装 `platform/pipeline-requirements.txt`，覆盖 `main_optimized.py` 所需的 `hydra-core`、YOLO/OpenCV、Kafka、Flask 等检测依赖，并用 `platform/pipeline-constraints.txt` 固定 `numpy<2`、`torch==2.2.2`、`torchvision==0.17.2`。
- `platform/tests/test_pipeline_manager.py` 覆盖启动命令、空 `ROADS_JSON` 无道路标注参数、SRT 遥测参数、Kafka bootstrap、独立 `VIDEO_PORT` 和依赖文件同步。
- 2026-07-02 live lifecycle：`POST /api/v1/pipelines` 启动 `test_videos/longer_example.mp4` 返回 `camera_id=11` / `video_port=8102` / `status=running`；运行 3s 后 `/api/v1/pipelines/{id}/status` 为 `process_alive=true`；`GET /api/v1/video/camera/{camera_id}` 返回 `200 multipart/x-mixed-replace` 且首包为 JPEG 帧；`DELETE /api/v1/pipelines/{id}` 后状态为 `stopped`，`/summary` 为 `running=0,error=0`。
- 2026-07-02 live MJPEG proxy：`POST /api/v1/pipelines` 启动 inter_xqh + SRT + `ROADS_JSON=""` 返回 `pipe-41be7924` / `camera_id=10` / `video_port=8101` / `status=running`；无认证访问 `/api/v1/video/camera/10` 返回 `200 multipart/x-mixed-replace`，3 秒抓取约 14-19MB MJPEG 字节；浏览器 `/monitoring` 中 `img[alt="Live detection feed"]` 的 `currentSrc=/camera_10`，`naturalWidth=1280`、`naturalHeight=720`，页面显示 `● ONLINE`、`停止流`、实时轨迹 180+ 条、冲突 `0 events`；从页面点击 `停止流` 后 `/proxy-map` 为 `{}`，`/summary` 为 `running=0,error=0`，`/api/v1/video/camera/10` 返回 `camera_not_running`。
- 2026-07-02 Platform image rebuild：`docker compose -f docker-compose.yaml -f docker-compose.test.yaml -p trafficanalyzer up -d --build platform` 成功，镜像 `trafficanalyzer-platform@sha256:a8929e32061dc33a4792f841029f068cf2b082662946ae2d7c5e8fbb5b2c1294`；重建后 `/ready` 仍为 `database/kafka/influxdb/pipeline_manager=healthy`，无运行管道时 `/api/v1/video/camera/10` 与 Vite `/camera_10` 均返回 `404 camera_not_running` 而不是 `401`。

### Mission-Pipeline 绑定 ✅
- `POST /api/v1/missions` 创建任务时会绑定无人机与路口，并立即调用 PipelineManager 启动检测管道；响应包含 `pipeline_id` 和 pipeline 状态，便于任务页和调度侧追踪实际检测进程。
- `platform/tests/test_missions_api.py` 覆盖创建任务自动启动 pipeline、写入 `MISSIONS`、更新 `DRONES[current_intersection_id]`、透传 SRT/道路参数，以及启动异常时 mission 标记 `error` 并返回 `502`。

### 历史统计复盘 ✅
- 2026-07-02 live Influx 查询：`GET /api/v1/intersections/INT_goal_verify/stats?period=10m&granularity=1s` 返回 601 个时间桶，其中 12 个为有效统计点；最近有效点示例 `cars=47.0`、`active_tracks=43.0`、`congestion_index=6.2`、`avg_speed_kmh=236.3`。
- 2026-07-02 Grafana provisioning verification：`services/grafana/provisioning/datasources/datasource.yaml` 自动配置 InfluxDB datasource UID `cdycrblq6bf9ce` 和 PostgreSQL datasource UID `f848db3d-2635-4913-be1c-ae2d0db7c90a`，与 `camera-1.json` / `camera-2.json` 面板引用一致；`docker compose config` 确认 provisioning 目录挂载到 `/etc/grafana/provisioning`，Grafana 容器默认注入 `admin/admin123` 登录账号和 InfluxDB 凭据环境变量。`python -m pytest test_grafana_provisioning.py -q` 通过 3 个回归测试。本机 Grafana UI smoke 因缺少 `grafana/grafana` 镜像且 Docker pull 无进展未完成。

### 道路归属基础单元测试 ✅
- `test/test_utils_local.py` 覆盖 `intersects_central_point()`：bbox 中心点落入不同道路多边形时返回正确 road id，落在所有道路外或多边形边界上时返回 `None`。
- 2026-07-02 utility verification：`python -m pytest test/test_utils_local.py -q` 通过 3 个测试。

### ByteTrack 核心单元测试 ✅
- `test/test_byte_tracker_core.py` 覆盖高置信检测创建轨迹、保留检测类别 ID，以及第二帧低置信但 IoU 匹配的检测延续同一 track id，保护航拍小目标连续跟踪能力。
- 2026-07-02 ByteTrack verification：`python -m pytest test/test_byte_tracker_core.py -q` 通过 2 个测试。

### 告警处置复盘 ✅
- AlertEngine 创建和确认告警会写入 PostgreSQL `alerts` 表；Platform 启动时加载历史告警到内存查询缓存，数据库不可用时降级为内存告警但不影响实时 WebSocket 推送。
- `platform/tests/test_alert_engine_persistence.py` 覆盖创建告警后持久化、模拟重启后加载、确认状态写回；`platform/tests/test_alerts_api.py` 覆盖 `/api/v1/alerts/{id}/acknowledge` 等待异步确认结果。
- 2026-07-02 platform verification：`python -m pytest platform/tests -q` 通过 31 个测试 / 11 个 subtests。

### 前端连接
- Dashboard: 使用 `kpi.drones_online` 和 `kpi.pipelines_active` (修复硬编码)
- Monitoring: 增加 conflict/track_complete 事件处理
- Dashboard: `pipelines_active` 接入真实管道状态，优先使用 `system_metrics.pipelines_active` 实时推送，列表未加载时回退 `/intersections/summary.pipelines_active`，列表加载后使用 `/pipelines` running 数。
- Drones: API已接入 `/api/v1/drones`，并按无人机 ID 动态订阅 `telemetry:{drone_id}`；WebSocket 遥测会立即覆盖轮询兜底值。
- GIS: 选中路口后调用 `/api/v1/trajectories/{intersection_id}?period=1h&limit=200` 和 `/api/v1/trajectories/{intersection_id}/conflicts?period=1h&limit=200`，展示历史轨迹数量、Track ID、转向、车辆类型、均速、时长、轨迹点数，以及历史冲突 pair、TTC/PET、场景、证据和风险分。
- 2026-07-02 frontend verification：`npm test` 通过 27 个测试文件 / 160 个测试；`npm run build` 通过 TypeScript 与 Vite 打包。

---

## 数据流验证

```
SRT文件 → SrtTelemetryParser → VideoReader(telemetry注入)
  → DetectionTrackingNodes(YOLO) → HomographyCalibrationNode
  → MotionCompensationNode → TrackerInfoUpdateNode
  → SpeedEstimationNode → DirectionFlowNode
  → LaneAnalysisNode → TrajectoryNode
  → ConflictDetectionNode → CalcStatisticsNode
  → KafkaProducerNode → Kafka topics
  → KafkaConsumerService → WebSocket广播 → 前端
```

全链路验证通过 ✅

### Kafka 输出契约单元验证 ✅
- `test/test_kafka_active_trajectories.py` 覆盖 KafkaProducerNode 在单帧处理中向 `statistics_*`、`track_complete_*`、`conflicts_*`、`telemetry_*` 四类 topic 入队，并校验统计、完成轨迹、冲突事件、无人机遥测的核心字段。
- 2026-07-02 Kafka producer verification：`python -m pytest test/test_kafka_active_trajectories.py -q` 通过 3 个测试。

---

## 2026-07-20 视频源对齐全链路复验 ✅

### 真实 Mission → 检测器 → Kafka → Console2

- 通过 `POST /api/v1/missions` 启动 Mission `MSN-3854893D6874`，绑定 SourceProfile `SRC-INTER-XQH-0403-PM`、无人机 `UAV-INTER-XQH`、路口 `INT_camera_1`、Pipeline `pipe-c79f5aef`、camera `14` 和 video port `8105`。
- Platform 统一镜像内出现一个 `main_optimized.py` 主进程和三个 worker；进程环境中的 `VIDEO_SRC`、`SOURCE_PROFILE_ID`、`INTERSECTION_ID`、`MISSION_ID`、`PIPELINE_ID`、`CAMERA_ID`、`VIDEO_PORT` 与任务绑定一致。
- Kafka 实际消费到 `uav_statistics_14` 的 `uav_stats/v1` 与 `uav_telemetry_14` 的 `uav_telemetry` 消息；二者均携带正确的 source、mission、pipeline、drone 和 intersection 标识，统计消息包含真实 YOLO11 / ByteTrack 检测结果。
- Console2 `/monitoring?intersection_id=INT_camera_1&source_profile_id=SRC-INTER-XQH-0403-PM` 精确选中该源，显示“实时分析中”，检测器图片地址为 `/camera_14`；工作台按 10 路已登记 SourceProfile 展示，并将运行源标为绿色。
- 调用 Mission stop 后返回 `cancelled/manual_stop`，Pipeline 返回 `stopped`；容器中无 `main_optimized.py` 或 worker 残留，`/ready` 为 ready 且 `pipelines_active=0`。刷新监测页后保持同一源选中并显示“监测离线”，工作台点位回落为青色可用离线。

### 自动化门禁

- `cd console2 && npm test -- --run`：15 个测试文件、83 个测试通过；`npm run build` 成功。
- `python -m pytest platform/tests -q`：142 passed、5 skipped、10 subtests passed。
- `python -m pytest test/test_kafka_active_trajectories.py test/test_utils_local.py test/test_byte_tracker_core.py test/test_main_optimized_batch.py test/test_main_optimized_eof.py -q`：12 passed。
- `python test/test_pipeline_inter_xqh.py`：56 PASS / 0 FAIL / 0 WARN；真实 4K 视频前 100 帧检测、遥测、H 矩阵均为 100/100，运动补偿为 90/100。
- `python scripts/audit_adr019_retirement.py --scope local --strict`、`docker compose config --quiet`、`git diff --check`：全部通过。

## 2026-07-25 xqh 尾部离场巡航全链路复验

按当前 ByteTrack 前置纯图像关联、ID 后单一世界投影代码，重新执行 xqh 840s–自然 EOF。该运行不复用旧报告，使用真实 4K MP4、逐帧 SRT、`yolo11s-visdrone.pt`、原生 arm64 MPS 和生产 ShowNode，并保留不影响业务结果的 legacy shadow。

| 证据 | 结果 |
|---|---:|
| 工程门禁 | `24/24` |
| 处理帧 / 检测覆盖 | `1142 / 100%` |
| 合法检测 / 非法框 | `107603 / 0` |
| 图像关联 / 唯一观测 ID | `60940 / 757` |
| 观测寿命中位 / P95 | `5.472s / 61.501s` |
| 正式 / 候选观测 / 完成正式轨迹 | `17545 / 43395 / 201` |
| active/completed/candidate 对齐失败 | `0 / 0 / 0` |
| 降级业务泄漏 | `0` |
| 正式帧视觉有效率 | `100%` |
| 候选末点/bbox接地点残差 P95 / 最大值 | `1.146 / 1.4px` |
| 源采样频率 | `7.4925Hz` |
| YOLO 稳态 P50 / P95 | `72.4 / 175.51ms` |
| 完整单进程帧 P50 / P95 | `176.205 / 270.401ms` |
| 自然 EOF / 代表截图完整 | 通过 |

飞行阶段观测为 `hover_candidate=124`、`hover_verified=345`、`unsupported_pose=241`、`cruise_nadir=432`。正式研判仅出现在悬停可靠窗口；离场画面继续检测并显示候选轨迹，但姿态、视觉变换和/或地图覆盖不满足门禁时不会进入速度、车道、统计或 TCC。质量断点结束正式轨迹 1 次，离开地图覆盖结束 264 次；三类轨迹均未发生点列错位。

四组生产 ShowNode 截图已人工核查：正式悬停轨迹和琥珀候选尾迹均可见，候选图例明确标注 `NO STATS-TCC`。坐标数据核验不是仅凭观感判断，而是同时要求候选末点与当前 bbox 接地点残差 P95 不超过 5px；本次为 1.146px。

仓库回归同时通过：根 `139 passed`；Platform `207 passed, 5 skipped, 1 warning, 10 subtests passed`；Console2 `139 passed` 且 production build 成功；xqh 固定基线 `56 PASS / 0 FAIL / 0 WARN`；改动 Python ruff 和 `git diff --check` 通过，后者只有既存 FrameElement CRLF 提示。Platform 首次从 `platform/` 子目录误执行导致根模块不在路径的9个收集错误，已按规范从仓库根目录重跑并全部通过，不计作代码失败。

机器报告和长期截图已刷新为 `docs/generated/xqh-hover-departure-acceptance.json` 与 `docs/test-screenshots/xqh-hover-departure-*-show-node.jpg`。严格精度证据审计仍为 `production_evidence_blocked`：只有1路口/1 Mission，缺完整三阶段、配置与 Runtime Bundle 哈希、场景覆盖以及身份/位置/速度独立真值，共9项缺口；它只用于约束“不宣称精度”，不再产生人工标注项目待办。ADR-019 strict 本机审计已补齐实时证据并达到10/10。

结论：xqh 尾部离场已经证明当前链路的检测、图像身份、后置世界投影、质量隔离、显示和 EOF 没有回退，状态为 `local_engineering_acceptance_passed`。它仍是姿态/地图越界的负向样本，不能产生 IDF1/HOTA/世界位置 RMSE/速度 MAE，也不能据此把生产签字从 `blocked` 改为通过。

## 2026-07-24 ByteTrack 前置纯图像关联最终回归

### 根因与架构修正

确定性两帧红测保持图像、检测框、类别、置信度和背景视觉 warp 完全相同，只把第二帧
pixel→ENU H 平移6m；旧 `pose_aware_world_v1` 会改变匹配结果。由此确认世界坐标误差已经越过
质量边界污染图像身份。ADR-023 将主链改为：

```text
ImageMotionEstimation → GroundTrajectoryTracker(ByteTrack image association)
  → Homography/MotionCompensation/FlightGeoReference
  → PostTrackingWorldProjection → TrackerInfoUpdate/traffic analytics
```

ByteTrack 现已删除 `world_positions`、ENU Kalman 与 Mahalanobis 代价，且公共接口不接受 H/ENU。
`association_id` 只表示图像身份；正式 `track_id` 是 ID 后通过地理参考和地图覆盖门禁的业务分段。
质量中断保留图像 ID、结束正式 ID，恢复后创建新正式 ID。ShowNode 只读取视觉 warp 递推的
`trajectory_display_px`，不再用当前 H 反投影历史。

### 测试与真实视频证据

首轮真实 MPS 重跑暴露“短时漏检后图像历史被清除、世界历史仍保留”的候选对齐失败
（6319次）。新增漏检一帧后同 ID 恢复红测，将图像历史生命周期改为跟随 ByteTrack
`tracked + lost` 状态；第二次全尾段重跑候选对齐失败归零。

| 证据 | 结果 |
|---|---:|
| 根 `test/` | `139 passed` |
| H 抖动/节点边界/双 ID/漏检恢复专项 | `18 passed` |
| 单一世界投影所有者/去畸变覆盖/ENU全精度/速度坐标契约 | `12 passed` |
| xqh 840s–自然EOF原生MPS | `24/24` 工程门禁 |
| 处理帧 / 原始检测 / 非法框 | `1142 / 107603 / 0` |
| 图像 association / 唯一观测ID | `60940 / 757` |
| 观测轨迹寿命中位 / P95 | `5.472s / 61.501s` |
| 正式 / 候选观测 / 完成正式轨迹 | `17545 / 43395 / 201` |
| active/completed/candidate 对齐失败 | `0 / 0 / 0` |
| 降级业务泄漏 | `0` |
| 稳态YOLO P95 / 单进程帧P95 | `164.21 / 264.439ms` |
| 自然EOF / 四张生产ShowNode证据 | 通过 |
| Platform | `207 passed, 5 skipped, 1 warning, 10 subtests passed` |
| Console2 / production build | `139 passed / 通过` |
| xqh 基线 | `56 PASS / 0 FAIL / 0 WARN` |
| ruff / `git diff --check` | 通过（FrameElement 仅有既存 CRLF 提示） |
| ADR-019 strict | 本机实时证据10/10通过；schema `uav.adr019-local-retirement/v2` |

在用户复核“世界坐标应位于 ByteTrack 之后”后又执行了一轮所有权审计：发现主顺序虽已正确，
`TrackerInfoUpdateNode` 仍会二次投影当前接地点，`SpeedEstimationNode` 仍保留当前 H 重算历史像素的
新版可达路径。新增公共节点红测证明后续 H 平移100m会把同一已投影点从 `(30,40)` 改写为
`(130,40)`，随后将去畸变、ENU/GCJ-02、地图覆盖统一收进 `PostTrackingWorldProjectionNode`；
TrackerInfo 只消费结果，内部 ENU 在速度回归前不做厘米量化，`hover_cruise_v1` 世界点不足3个时不输出正式速度。聚焦组合为
`47 passed`，当前根测试为 `139 passed`，xqh 前100帧仍为 `56 PASS / 0 FAIL / 0 WARN`；legacy
速度回退有独立测试保留。随后用当前代码重跑840s–EOF原生MPS：24/24工程门禁、三类点对齐失败0、
降级业务泄漏0、自然EOF通过；上表和仓库机器报告已经替换为该次结果。

生产证据审计另以完整 MP4 SHA-256 `342dea78…fcbc` 和 SRT SHA-256 `12ea683b…0ac`
固化 `xqh-current-cruise-evidence-package.json`。资产校验没有失败，但审计仍列出9个 blocker：
仅1路口/1 Mission、缺完整三阶段、Runtime Bundle/配置哈希、全部场景覆盖及身份/位置/速度独立真值。
这把“文件确实存在”和“可用于生产准确率签字”分开；机器报告为
`docs/generated/xqh-current-cruise-evidence-audit.json`。

历史同输入 world-aware-v1/image-v2 对比记录仍为唯一观测 ID `984→747`（-24.1%）、总关联
`73406→61908`；它用于说明废止世界关联时的方向性变化。当前单一投影所有者重跑为757个唯一ID、
60940次关联、中位寿命5.472秒，因MPS检测输出总数不同，不能把两轮差值解释为新的算法优劣。
这些都只是 churn 代理，不是 IDF1/HOTA 或 ID switch 真值。
机器对比见 `docs/generated/xqh-world-aware-v1-vs-image-v2.json`，同帧可视对比见
`docs/test-screenshots/xqh-hover-world-aware-v1-vs-image-v2-880.jpg`。

工程结论：`local_engineering_acceptance_passed / production_accuracy_not_claimed`。xqh 离场仍是
姿态/地图质量负样本，没有正式巡航帧。项目不建设人工标注工作包，因此 IDF1/HOTA、位置RMSE、
速度MAE和12m/s生产精度均记为不评估、不宣称，而不是后续项目待办。

## 2026-07-23 巡航/悬停融合实现回归（ADR-021 历史基线）

本轮将 ByteTrack 从进程 1 的组合检测节点移到进程 2 的 `FlightGeoReferenceNode → GroundTrajectoryTrackerNode` 边界；现有 `inter_xqh` 继续使用 `hover_only_legacy` 行为基线验证悬停回归，新模块使用独立行为测试验证。结果如下：

| 门禁 | 结果 |
|---|---:|
| 新增飞行状态、动态地理参考、位姿感知跟踪、离线 shadow、类别跨组确认、遥测时间/GPS/偏航边界、RTSP最新帧、Kafka候选隔离、评测器及 EOF 完成测试 | `45 passed` |
| 根 `test/` pytest | `79 passed` |
| Platform 全套 | `207 passed, 5 skipped, 10 subtests passed` |
| Console2 全套 | `139 passed` |
| Console2 production build | 通过 |
| `test/test_refactor_unit.py` | `52 PASS / 0 FAIL` |
| `test/test_pipeline_inter_xqh.py` | `56 PASS / 0 FAIL / 0 WARN` |
| Alembic head | `20260723_0019` |
| Alembic `20260722_0018 → 20260723_0019` 离线 SQL | 通过 |
| xqh registration lineage 重复 dry-run | `changed=false, would_change=false` |

`inter_xqh` 前 100 帧仍为 CPU 回放：100/100 帧有检测、100/100 遥测、100/100 H 有效、90/100 运动补偿有效；该素材移动尾段是姿态越界负样本，不能替代稳定近正射巡航生产正样本。新增自然 EOF 测试确认最后活跃正式轨迹以 `natural_eof` 完成，且像素、ENU、时间和质量谱系点数对齐。

ADR-019 strict local 审计已以当前 native macOS Platform + Docker road9/Kafka 运行证据达到10/10。巡航当前只作自动化工程验收；项目不创建人工标注工作包，缺少独立真值意味着精度指标保持 `not_evaluated`，不影响已通过的质量隔离、坐标对齐、吞吐和EOF结论，也不能据此宣称12m/s生产精度。

## 2026-07-24 MPS 检测几何与双坐标轨迹最终复验

用户反馈的异常线条包含两层问题：候选尾迹第一阶段确有漏画，但恢复显示后仍存在真实轨迹数据异常。880.046秒同帧诊断中，大部分候选显示/ENU反投影残差低于2px，但最大达到322.825px；57条候选中20条为静止/慢速目标的往返抖动线。继续下钻到YOLO输出，MPS FP16和FP32均出现9个 `[x1=2160,x2=2160]` 零宽框，CPU为0；把Ultralytics裁剪切换为非原地赋值后MPS也为0。根因是旧PyTorch MPS sliced `clamp_` 的静默错误，不是FP16精度或ShowNode颜色样式。

该历史阶段修复同时覆盖数据和展示：DetectionNode与legacy节点共用安全MPS裁剪/非法框过滤；非法框以 `invalid_detector_geometry` 阻断正式帧。正式/候选轨迹的canonical `trajectory_px`统一为源帧车辆接地点，与ENU、GCJ-02、时间、帧号和质量谱系一一对齐；bbox中心另存 `trajectory_bbox_center_px`。当时 ShowNode 曾使用世界轨迹反投影生成当前帧坐标；该显示方案后来已被 ADR-023 的背景视觉 `trajectory_display_px` 完全取代，当前代码禁止 ShowNode 读取 H。小幅往返抖动只在绘制副本中简化，事实数据不变。长轨迹降采样也按同一索引处理全部坐标与lineage。

最终验证：

| 证据 | 结果 |
|---|---:|
| 根 `test/` | `99 passed` |
| xqh 基线 | `56 PASS / 0 FAIL / 0 WARN` |
| 840s–自然EOF原生MPS | `24/24` 工程门禁 |
| 处理帧 / 检测覆盖 | `1142 / 100%` |
| 原始/合法检测 / 非法框 | `109899 / 109899 / 0` |
| active/completed/candidate 对齐失败 | `0 / 0 / 0` |
| display/world残差 P95 / max | `0.006 / 0.007px` |
| 末点/bbox接地点残差 P95 / max | `1.163 / 1.513px` |
| 降级业务泄漏 / 自然EOF | `0 / 通过` |
| YOLO稳态P95 / 单进程帧P95 | `284.61 / 750.59ms` |

机器报告见 `docs/generated/xqh-hover-departure-acceptance.json`；同一xqh约880秒修复前后图见 `docs/test-screenshots/xqh-hover-trajectory-before-after-880.jpg`。修复前面板来自用户指出异常的旧生产ShowNode输出，修复后面板来自最终完整验收；图上标注的322.825px与0.006/0.007px均来自坐标诊断/机器报告。工程结论为 `local_engineering_acceptance_passed / production_accuracy_not_claimed`，仍不声明无人工真值的IDF1/HOTA或12m/s生产支持。

## 2026-07-24 候选轨迹尾迹显示第一阶段复验（历史）

问题被压缩为经过真实 `ShowNode.process` 和 supervision 渲染器的确定性用例：同一候选 ID 已具有 3 个像素历史点，改动前候选框正常但历史点之间没有任何琥珀尾迹像素；正式轨迹在同条件下有尾迹。根因是候选分支在构建正式 `sv.Detections` 前 `continue`，之后只调用候选框绘制。

本节记录第一阶段“恢复候选尾迹可见性”的历史结论；其 `camera_motion_warp` 递推和正式 `sv.TraceAnnotator` 方案已被上一节双坐标最终实现替代。候选琥珀样式、紧凑 `#ID class C` 和统一图例保留，显示缓存仍不会进入Kafka、`buffer_tracks` 或任何正式质量门禁。

| 验证 | 结果 |
|---|---:|
| `test/test_show_node_class_colors.py` | `8 passed` |
| Show + GroundTracker + Kafka + EOF + xqh验收渲染组合 | `30 passed` |
| 当时根 `test/` | `87 passed` |
| `test/test_pipeline_inter_xqh.py` | `56 PASS / 0 FAIL / 0 WARN` |

新增公开接口可读性测试在真实 `ShowNode.process` 上渲染3840×2160画面，再缩放到1280×720交付视口；门禁要求候选标签可见高度至少12px、单段虚线至少7px、强琥珀尾迹像素不少于80且统一图例强琥珀像素不少于1000。该测试依次捕获了“标签仅4px”“尾迹强像素为0”和“无统一图例”三个红态，再在最终实现中转绿。

另以真实 xqh 901–905 秒、stride=4、原生 MPS 执行30帧短窗复验：检测覆盖100%，总检测3395，候选关联2022，正式关联0，降级业务泄漏0，active/completed点对齐失败0。验收器通过生产 `ShowNode.process` 分别开启/关闭尾迹，在901.134秒代表帧测得8188个候选尾迹差异像素；相机补偿和跳变/总长度截断后，截图不再出现跨画面蜘蛛网。短窗报告与截图为 `/private/tmp/ta-candidate-replay-final/acceptance.json` 和 `/private/tmp/ta-candidate-replay-final/screenshots/*-show-node.jpg`；该窗口只验证离场候选链和隔离，因不包含完整悬停窗口而按设计不能通过完整工程门禁。

同一30帧、同一检测输入的 shadow 诊断用于把“尾迹没画”与“ID真的重置”分开：pose-aware / legacy 的观测ID数为108/156，首帧后新增ID为7/55，中位活跃帧为19/1，中位多帧跨度为3.871/2.269秒，中位活跃轨迹为66/39.5，匹配框中位IoU为0.724。它没有显示新版关联更差的代理信号，但没有人工真值，因此这些数字不是IDF1、HOTA或正式ID switch结论。

另对840–901秒的457个稳定悬停采样帧使用同一批检测输入比较 pose-aware 与 legacy shadow：总检测71589、pose-aware关联52794；双方观测ID数401/439，中位活跃帧34/18，首帧后新增ID221/306，中位活跃轨迹101.5/96，匹配框中位IoU为0.998075。880.046秒代表帧为102/93条活跃轨迹，其中80对框的中位IoU为0.9976。该无真值代理表明悬停正拍的新版关联没有出现相对于旧ByteTrack的大面积退化，用户看到的“标签和轨迹线消失”主要来自候选渲染分支；它仍不能替代人工标注的IDF1/HOTA。

## 2026-07-23 xqh 后半程悬停 + 离场 MPS 工程验收

执行 `scripts/accept_xqh_hover_departure.py`，输入真实 4K MP4、逐帧 SRT、SourceProfile `SRC-INTER-XQH-0403-PM`、map `CMV-b83a25740598430bb996f75d`，窗口 840s–自然 EOF，stride=4（源采样 7.4925Hz）。运行使用原生 arm64 `.venv-mps`、生产 `yolo11s-visdrone.pt@9679a16c7c2b`、imgsz 960、FP16，并旁路运行 legacy ByteTrack shadow。

| 证据 | 结果 |
|---|---:|
| 处理帧 / 检测覆盖 | 1142 / 100% |
| 总检测 / 平均每帧 | 109899 / 96.234 |
| 稳态 YOLO p50 / p95 / max | 113.4 / 284.61 / 618.6ms |
| 完整单进程帧 p50 / p95 | 330.197 / 750.59ms |
| 遥测覆盖 | 100% |
| 正式帧 / 正式帧视觉有效率 | 344 / 100% |
| 正式 / 候选轨迹观测 | 13169 / 60237 |
| 降级轨迹进入正式统计或 TCC | 0 |
| active/completed/candidate 点对齐失败 | 0 / 0 / 0 |
| 非法检测框 | 0 |
| display/world残差 P95 / max | 0.006 / 0.007px |
| 完成轨迹 / 自然 EOF | 134 / 通过 |
| 质量断点终止 | `mode_transition_quality_break=2` |
| 生产ShowNode轨迹尾迹 | 悬停/质量断点/离场/降级四帧均非零（62439/14187/30029/14767像素） |

正式研判窗口为 855.088–900.867s；901.0s 起到源视频自然结束 992.358s 全部关闭。离场仍检出并关联候选目标，但因速度、视觉变换和/或地图覆盖不满足门禁，不产生正式业务结果。`transition` 标签未出现：901.134s 先进入 `unsupported_pose`，验收按安全质量断点与正式轨迹终止判断通过，不将越界姿态平滑成巡航。

工程门禁 24/24 通过，其中检测几何、三类轨迹点对齐、两项坐标残差和 `candidate_output_trail_rendered` 均直接经过生产链。报告见 `docs/generated/xqh-hover-departure-acceptance.json`，生产渲染证据见 `docs/test-screenshots/xqh-hover-departure-*-show-node.jpg`。结论统一为 `local_engineering_acceptance_passed / production_accuracy_not_claimed`（机器报告字段为 `production_release_gate=engineering_only_accuracy_not_claimed`）；没有人工真值，未声明 IDF1、HOTA、世界位置 RMSE、速度 MAE 或正式 12m/s 巡航支持。

---

## 2026-07-28 xqh 轨迹显示回归前向修复

相对 7 月 15 日的观感退化未定位到 YOLO 配置：提交 `23252d662b49a9c2c08de24bb98f71d091e41f6c` 与当前仍使用 `yolo11s-visdrone.pt / confidence=0.05 / imgsz=960 / frame_stride=5`。根因是四级能力契约已经把图像轨迹、地理、道路和 TCC 分开，但 `ShowNode` 仍用道路资格 `formal_track_ids` 决定成熟像素尾迹是否可见，导致无道路资格的成熟轨迹被折叠为候选，且在候选显示载荷缺失时不画尾迹。

本次只做前向修复：成熟像素轨迹改由 `trajectory_association_ids + track_id_by_association + TrackElement.trajectory_output_eligible` 驱动；道路资格不再过滤像素框/尾迹；无道路资格的成熟轨迹显示类别色实线和 `P`，真正未成熟预览仍为琥珀 `C`。低地理质量帧不显示历史速度。验收器同步改为检查图像身份跨质量断点保持、road/TCC 各自零越界，不再要求画质中断时终止 ID，也不把通用计数或像素 buffer 误报成泄漏。

最终真实 4K MP4+SRT、840 秒到自然 EOF、stride 4、原生 MPS 验收为 `25/25`：1142 帧检测覆盖 100%，107603 个检测、非法框 0，跨离场保留 41 个稳定 track ID，active/completed/candidate 对齐失败均为 0，candidate 落地点残差 P95/max 为 0/0px，road/TCC 泄漏为 0/0，质量断点生产尾迹差异像素 59572，自然 EOF 通过。聚焦回归 `60 passed`、根 `test/` `171 passed`、xqh 基线 `56 PASS / 0 FAIL / 0 WARN`。

完整根因、同帧前后图、修复边界和精度声明见 `docs/test_report_xqh_trajectory_display_regression_20260728.md`；机器报告见 `docs/generated/xqh-trajectory-display-acceptance-20260728.json`，对比图见 `docs/test-screenshots/xqh-trajectory-display-accepted-20260728/comparison-before-after.jpg`。未回退 7 月 15 日后的图像运动补偿、图像优先 ByteTrack、世界投影、地图匹配或 TCC 能力。没有人工真值，IDF1/HOTA、正式 ID switch、位置 RMSE、速度 MAE 与 12m/s 精度仍为 `not_evaluated`。

---

## 2026-07-29 ByteTrack 固定时间步硬门控回归修复

在 7 月 28 日显示解耦完成后，继续针对用户指出的“路口中心真实轨迹仍明显减少”执行同检测输入
差分。新增的 Kalman/Mahalanobis 95% 硬门控使用固定 `dt=1`，与生产默认 stride=5 不相容；
10–15px 高的小目标在一个处理间隔内正常移动 3.36–5.04px 即会越门。最小回归直接复现第二帧
输出为空，解释了单帧仍有检测框但成熟尾迹大量变短的现象。

修复保持图像运动补偿、类别软约束、大目标初始化、2 秒真实时间和道路解耦，只让生产匹配继续
使用补偿后 IoU/置信度/类别代价。Mahalanobis 在代价副本上作为 shadow 诊断，逐帧记录本来会
拒绝的有效候选和会被断掉的轨迹，不影响 ID。

`scripts/compare_xqh_bytetrack.py` 在 400–430s、stride=5、原生 MPS 上让每帧 YOLO 只执行一次，
再将 19696 个相同检测同时交给基线提交 `23252d6` 与当前 tracker。3/3 门禁通过：当前中心密度
为基线 95.23%，中心碎片 ID 44，中位观测寿命 52；硬门控 shadow 会拒绝 1080 个有效候选，
并使 671 条轨迹失去全部候选。

完整 840s–自然 EOF、stride=4 生产链再跑 25/25 通过：1142 帧、109899 个合法检测、61831 个
关联、448 条完成轨迹、1138 帧视觉 warp、road/TCC 泄漏 0、自然 EOF 与四张生产 ShowNode
证据完整。报告为 `/private/tmp/TrafficAnalyzer-xqh-hover-departure-bytetrack-fix-20260729.json`；
这仍是工程回归，无外部真值时 IDF1/HOTA、正式 ID switch、位置 RMSE 和速度 MAE 均为
`not_evaluated`。

---

## 2026-07-29 AGL 三档推理与能力感知运行档复验

实现新增共享 `AdaptiveImageSizePolicy`，同时接入 `DetectionNode` 与 legacy
`DetectionTrackingNodes`。策略只消费同步后的正数 `altitude_agl/height`：AGL `<112m` 使用 640、
`112–157m` 使用 960、`>=157m` 使用 1280；最近 5 点取中位数，5m 滞回、连续 5 个处理帧切档，
缺失保持 2 秒后回退 960。此处原“按 verified SourceGeoRegistration 自动选择 cruise/legacy”的
历史实现已于 2026-07-30 废弃；Mission/FlightPlan 未显式选档时固定使用 `hover_cruise_v1`，
`hover_only_legacy` 只允许显式回滚。

xqh 840s–自然 EOF 使用原生 arm64/MPS、stride=4、自适应开启。机器报告
`/private/tmp/TrafficAnalyzer-xqh-adaptive-imgsz-20260729-v2.json` 的既有工程门禁和新增尺寸门禁
合计 27/27：1142/1142 帧均为 medium/960，`max_switch_count=0`，遥测覆盖 100%，非法检测框、
road/TCC 能力泄漏和三类点列对齐失败均为 0，自然 EOF 和四张生产 ShowNode 证据通过。

性能计划门禁没有通过，不能沿用页面即时值宣称 `<100ms`：排除前三个冷启动帧后，YOLO 单处理帧
p50/p95/max 为 165.8/469.24/1756.2ms，单进程整帧 p50/p95 为 435.983/823.003ms。验收器现已
把 `steady_detector_p50_lte_100ms` 纳入后续工程总门禁；本次报告生成时该项仍作为独立性能门禁
复核，因此本轮整体状态保持 `engineering_functional_passed / performance_gate_failed / production_accuracy_not_claimed`。

自动化回归：Platform `234 passed / 5 skipped / 10 subtests passed`；跟踪、Kafka、TCC、自适应尺寸
聚焦回归 `55 passed`；Console2 `149 passed` 且 production build 成功；xqh 基线脚本退出 0。
ADR-019 strict 的代码审计项均通过，但本机运行证据门仍为外部 blocker。无批准真值，IDF1、HOTA、
正式 ID switch、位置 RMSE 和速度 MAE 继续为 `not_evaluated`。

崇华路 `SRC-MP4NEW-CH-0625-AM` 首次 legacy + adaptive 隔离回放中，TCC evidence publisher 日志
已出现 15 次 enqueue，说明漏斗没有全部停在 cruise 质量门；但密集帧 Stats 在约 427 个活跃目标时
增至 1.20–1.24MB，触发 Kafka `MessageSizeTooLargeError`。因此该批次被主动中止，不把部分事件计为
验收结果。修复后 Stats 的 active+candidate 实时快照合计限制为 200 条、优先最新成熟轨迹，并新增
截断计数；400 轨迹序列化回归低于 Kafka 默认 1MB，完整轨迹 Topic 不截断。

2026-07-30 经用户授权，仅以无 `CASCADE` 的固定白名单清空历史 `uav_track_points`、
`uav_track_events`、`uav_conflict_events`、`uav_conflict_reviews`；`uav_traffic_metrics`、
`uav_message_inbox`、Kafka topic/offset、证据、审计、测绘和 SourceProfile 均保留。road9 从约 58GB
降至 33GB，Docker 数据盘恢复约 27.8GB 可用。随后 v3 run
`native-mps-20260730T010956Z-SRC-MP4NEW-CH-0625-AM / pipe-362cddef` 以原生 MPS、
legacy + adaptive、stride=10 自然 EOF（return code 0）：捕获 1299 stats、6302 完成轨迹、
56 条严格 `path_intersection` TCC 和 2407 telemetry；完成轨迹全部 eligible、地理点完整且点列对齐
失败为 0，`invalid_tcc_events=[]`。TCC 漏斗 1299 帧中 1129 帧有候选对、34 帧有预测，业务事件
29 帧；88 个唯一受管 JPEG 均为 3840×2160，文件存在且大小/SHA-256 与事件描述一致。

原运行器仅等待 30 秒，初次 road9 对账在 Kafka 已收齐 `1299/6302/56/2407` 时仍为
`120/5700/56/2407`；这是真实的 Platform 落库积压，不能把初次 `passed=false` 改写为即时通过。
日志确认单条密集 Stats 的 Timescale 展开超过默认 5 分钟 `max_poll_interval_ms`，引发 consumer
rebalance。Platform consumer 已改为 `max_poll_records=1`、`max_poll_interval_ms=1800000`，保持手动
offset 与 inbox 幂等契约，同时允许一次慢持久化完成；重启后积压持续单调下降，最终结果以独立
`post-drain-result.json` 记录，不覆盖原始 `result.json`。积压归零后 Kafka/road9 均为
`1299/6302/56/2407`，mismatch 为空，功能验收为 passed；原始 30 秒时点的失败证据仍保留。

高度覆盖也纠正了一项验收假设：遥测文件全部记录确为 104.08–222.35m，但按视频
`time_offset_sec=247.096` 对齐后的 2422 个有效采样仅为 156.35–178.15m。首帧 178m 初始化 high/1280，
而 1280→960 必须低于 152m，因此 1299 个处理帧全为 1280、零切档是策略预期，并不能证明三档实景
切换；640/960/1280 与边界、滞回、稳定帧和缺失回退由合成回归覆盖。1280 档 YOLO 单处理帧
p50/p95/max 为 371.4/1554.0/3990.6ms，整帧 p50/p95/max 为 965.2/2756.6/9081.8ms；与 xqh
960 档 p50=165.8ms 一致表明 `<100ms` 门仍失败。功能/TCC 工程链路完成，不宣称生产性能或身份、
位置、速度精度；IDF1、HOTA、正式 ID switch、位置 RMSE 和速度 MAE保持 `not_evaluated`。

最终自动化门禁：根 `test/` 201 passed；Platform 全量 235 passed、5 skipped、10 subtests passed；
Kafka consumer + 运行档 + 自适应尺寸聚焦回归 33 passed；Console2 18 文件 149 passed且 production
build 成功；xqh 基线 `56 PASS / 0 FAIL / 0 WARN`。`git diff --check` 无错误，仅提示既有
`FrameElement.py` CRLF 将来会归一化；ADR-019 strict 的代码项全部通过，`local_runtime_evidence`
仍是生产外部门禁，不影响本机功能结论。

---

## 2026-07-20 TCC 检测链路可解释性复验 ✅

### 修复与结果

- `test/test_refactor_unit.py` 的 TCC 正样本夹具补齐 `max_speed_kmh`，恢复 `52 PASS / 0 FAIL`；既有 CPA、擦肩、车型同类配对和去重负样本门禁保持通过。
- 默认业务配置恢复为 `path_intersection + 同时空共同冲突区`；`enable_same_time_cpa=false`，实验 CPA 不进入正式 `conflict_count` 或 Monitoring 默认展示。
- `ConflictDetectionNode` 每帧输出标定、输入/合格机非轨迹、候选配对、预测、证据、去重、正式/实验事件计数；`uav_stats`、road9 历史统计和 Monitoring 均保留该漏斗。
- 历史冲突 API 支持 `source_profile_id`、`pipeline_id`、`prediction_type`；Monitoring 按当前 SourceProfile 回填最近 24 小时严格路径交点事件，以 canonical `message_id` 与实时消息去重，并明确显示 WebSocket 历史/REST 降级状态。浏览器实机核对 `SRC-MP4NEW-CH-0625-AM` 在 road9 有 5 条严格路径交点事实；短于任务结束时间的 30 分钟窗口会误显示 0，因此采用 24 小时回填。
- 浏览器验收已确认 Monitoring 会按选中源发起 `period=24h&source_profile_id=SRC-MP4NEW-CH-0625-AM&prediction_type=path_intersection` 请求，并展示明确的 WebSocket/TCC 状态。为避免中断当时正在运行的检测任务，仅以 `--no-deps` 更新 Console2，未重启 Platform；崇华路运行态在检测器高负载下出现 REST 10 秒超时，因此新漏斗在当前旧 Platform 进程中暂不可见，待安全维护窗口重建 Platform 后生效。
- 小清河 `inter_xqh` 前 100 帧仍为 0 条冲突，这是通过标定、检测和跟踪后的合法零检出，不以放宽阈值或实验 CPA 制造事件。

### 自动化门禁

- `python test/test_refactor_unit.py`：`52 PASS / 0 FAIL`。
- `python -m pytest test/test_tcc_diagnostics.py test/test_kafka_active_trajectories.py test/test_utils_local.py test/test_byte_tracker_core.py test/test_main_optimized_eof.py -q`：`14 passed`。
- `python -m pytest platform/tests -q`：`143 passed / 5 skipped / 10 subtests passed`。
- `cd console2 && npm test -- --run`：`15` 个测试文件、`89` 个测试通过；`npm run build` 成功。
- `python test/test_pipeline_inter_xqh.py`：`56 PASS / 0 FAIL / 0 WARN`；100/100 帧有检测和有效 H，90/100 帧有运动补偿，冲突为 0。
- `python scripts/audit_adr019_retirement.py --scope local --strict`、`docker compose config --quiet`、`git diff --check`：全部通过。

---

## 2026-08-03 路网标注对标升级验收

- Console2 新增固定正拍影像、整套路网平移/旋转/等比缩放/透明度、撤销重做、Link/单车道/顶点精调、三次 Bézier 边界控制柄、参数化四进口模板，以及影像叠加/干净渠化图双模式。
- Platform 使用任务原始单应矩阵按 `H_task × inverse(T_pose)` 重算最终 pixel→ENU；拒绝客户端姿态与矩阵漂移。旧 matrix-only 与 polygon 请求保持兼容；`editor_model` 以 `parameterized|freeform` 存入 topology，Runtime Bundle 不输出编辑元数据。服务端 `derive-draft` 负责已发布版本的不可变派生与来源记录。
- crosswalk、channelizing_island、waiting_zone、stop_line、lane_boundary、lane_marking 进入正式 Feature 契约。同一 Link 内车道面保持互斥，不同 Link 的合法转向流允许在路口内部空间交叉。
- 崇华路项目 `IPR-2316df5aa119c35953467a12` 的 v2 candidate 保存 23 条车道并在同一关键帧逐字符重载恢复 23 条；v2 `editor_model.mode=freeform` 且保留 23 条像素几何。v1 `lane_verified` 未修改，Runtime Bundle 对账 23 条且不含 `editor_model`。页面发布按钮因视觉配准与人工复核未完成保持禁用。
- 关键帧没有批准控制点真值，控制点 JSON 为空；残差输入只证明门禁接口和交互存在，不构成精度测量。地图精度、IDF1/HOTA、位置 RMSE 和速度 MAE继续为 `not_evaluated`。
- 自动化门禁：Console2 19 个文件 166 passed、production build 成功；Platform 259 passed、5 skipped、10 subtests passed；相关根测试 42 passed。XQH 基线在本机需 `PYTORCH_ENABLE_MPS_FALLBACK=1` 才能执行 torchvision NMS，结果为 55 PASS / 0 FAIL / 1 WARN（前 100 帧方向统计为空）；未设置 fallback 时是当前 PyTorch/MPS 不支持 NMS 的环境失败。ADR-019 strict 代码项通过，`local_runtime_evidence` 仍是既有外部门禁。
- 视觉证据与逐轮问题记录见仓库根 `design-qa.md`；最终浏览器截图为 `/private/tmp/trafficanalyzer-road-annotation-chonghua-after-reload.png`。

---

## 2026-08-09 TCC 输出链路修复验收

- 修复 association ID 与内部 track ID 分离后 `ShowNode` 无法定位冲突端点的问题；检测器实际输出帧已恢复红色连线、冲突点、双方标签和 TTC 徽章。
- Replay V2 canonical envelope 现在强制输出源时间相对 `offset_ms`，Store 对缺失/非法/负值拒绝写入，不再把全部冲突静默落在 `T+0`。
- Replay V2 冲突事实新增并返回双方轨迹 ID、`distance_m` 和 `conflict_scene`；Alembic head 升至 `20260809_rv2_0004`，补齐从零/向前迁移所需的 `env.py`。
- Monitoring 对本地 SourceProfile 使用 `period=all`，实时来源仍使用 `24h`；正式业务过滤继续限定 `path_intersection && distance_m≈0`。
- XQH 最终实跑 Mission `MSN-AE785FD3C417`、Pipeline `pipe-d6e82e41` 在 `T+15.816s` 输出轨迹 `88/725` 的 `warning`：`TTC=2.25s`、`PET=0.18s`、`distance_m=0.0`、证据 `hard_pet + hard_deceleration`。检测器证据为 `test_videos/videos_out/conflict_20260809_220023_warning_ttc2.2s_m88_nm725.jpg`，真实 Monitoring 页面已显示该事件。
- 自动化门禁：受影响根测试 49 passed；Replay V2 schema/contract 6 passed；road9 迁移/集成 7 passed；XQH 静态基线 `55 PASS / 0 FAIL / 1 WARN`（前 100 帧方向统计为空）；Console TCC 聚焦用例和 production build 通过。
- Console2 `LiveModules.test.jsx` 全文件仍有两个与本次 TCC 修复无关且可独立复现的既有失败，因此不宣称 UI 全量测试全绿。人工停止实跑使 Mission 标记为 `incomplete/cancelled`；没有外部轨迹真值，IDF1/HOTA、正式 ID switch、位置 RMSE 和速度 MAE 仍为 `not_evaluated`。
- 本机只保留最新 Replay V2 运行态：Platform `8000`、Console2 `5173`；不再要求或保留 `8200` 隔离实例。完整根因、方案、测试矩阵和运行方法见 `docs/2026-08-09-xqh-tcc-repair-validation.md`。

---

## 2026-08-10 AI 事件中心 TCC 可见性复验

- 修复 Event Center 只查询普通事件表、遗漏 `uav_replay_v2_conflict_events` 的读模型缺口；Replay V2
  冲突事实现在可按路口、SourceProfile、Mission、事件类型与事件 ID 精确查询，且保持只读，不复制事实。
- Monitoring 的“全部事件”链接会保留 XQH 的路口、SourceProfile、Mission 和真实事件 ID；事件中心
  深链能够直接打开目标详情，不再依赖未过滤的前 150 条客户端列表。
- 精确查询在修复前连续两次 `count=0`，修复后连续两次 `count=1`。最终事件
  `d1bfae25da343b0d5e32c61ffe85a09f5892180d` 对应 Mission `MSN-AE785FD3C417`、Pipeline
  `pipe-d6e82e41`、轨迹 `88/725`、`TTC=2.25s`、`PET=0.18s`、`distance_m=0.0`。
- Platform 全量 `303 passed / 6 skipped / 10 subtests passed`；事件中心聚焦测试 `3 passed`；Console
  Router 全文件 `63 passed`、Monitoring 深链聚焦测试和 production build 通过。真实浏览器验证目标
  列表、详情和只读标记均正确且无 error/warning 日志。

---

## 2026-08-10 XQH TCC 事件图片复验

- 根因确认：Replay V2 Store 遗漏 TCC envelope 中已经由 ShowNode 后置保存的 `evidence_files`，只保留
  `hard_pet/hard_deceleration` 风险规则标签，导致 Event Center 的 `evidence_refs` 为空。
- 新冲突会在 Replay V2 入库事务中校验受控对象的 SHA-256、大小、类型和 storage key，并登记
  EvidencePackage/EvidenceItem；事件中心只返回鉴权内容 URL，不暴露本地绝对路径。
- 历史事件 `d1bfae25...` 已补登记检测器输出证据 `043185b5...`：3840×2160、2,748,877 bytes、
  SHA-256 `a1a58957492a461039abb18935e726d9d0f628c965bc1f24837500391a36aecc`。TCC 数值、轨迹、Mission
  和原始文件均未修改。
- 原红灯连续两次为 `evidence_refs=[]`；修复后连续两次返回一个 `conflict_detector_frame`，内容接口
  返回 `image/jpeg`，下载大小与 SHA-256 均一致。
- 自动化门禁：Platform 全量 `304 passed / 6 skipped / 10 subtests passed`；相关后端聚焦
  `23 passed`、检测器证据链 `41 passed`、Console Router `63 passed`，production build 通过。

### 选中事件关联图片补充验证

- 频发告警 `EVT-8da17a...` 已通过 Replay V2 inbox 的一分钟窗口精确恢复 4 个子冲突，详情返回
  4 个有序 `related_event_ids` 和 4 张 3840×2160 受管检测器帧；逐图 SHA-256 与原文件一致。
- 测绘成果 `EVT-CA8624DA3384` 展示 1 张量算标注图，PDF/JSON/GeoJSON 改为附件按钮，不再产生
  3 个无法解码的图片位置。
- 3 条 2026-08-04 早期 Replay V2 冲突缺少可核验源帧关系，页面显示“历史关联图不可恢复”；未以
  其他时刻图片补位。
- 新增 Event Center 聚合证据回归 `1 passed`；Platform 全量 `306 passed / 6 skipped / 10 subtests
  passed`；Console Router `66 passed`。Console 全量仍有 2 个既有 LiveModules 失败（演示源路口绑定
  与 Mission 失败提示），与本次事件证据改动无关。

### 典型 TTC 1.6s 历史事件恢复

- 对 `conflict_20260715_164100_critical_ttc1.6s_m6342_nm5713.jpg` 做全片逐秒、候选窗口逐帧像素反查，
  定位 XQH 源时间 `33.37303s` / 源帧约 `1000`。
- 当前 `hover_cruise_v1` 与当前 `hover_only_legacy` 均越过 42s：前者只产出已知 `TTC=2.25s`，后者
  没有 TCC；两次 Mission 均已停止，无遗留检测器进程。
- 提交 `41fb6e6` 的离线历史链路在同一窗口重现 `critical / TTC=1.6s`。复现图与旧图均为
  3840×2160，平均绝对像素差 `1.3843`，`99.437%` 像素差 ≤5；跟踪 ID 跨运行变化按事实保留。
- 恢复事件 `19ecefeb...` 使用 sealed historical Mission、受管证据 `0969a479...` 与原图 SHA-256
  `082d0de8...7d54e`，接口明确返回 `historical_reconstructed / reconstructed`，页面显示历史口径提示。

### 2026-08-10 当前检测器高夹角 TCC 正式恢复

- 目标几何的当前冲突角为 `160.8°`；标准 150° 门禁保持不变，新增严格 `150°~170°` 左转交叉分支，要求路径交点、`TTC<=3s`、`PET<=1s`、避险行为和明确左转弧线同时成立。
- 视觉不明确的 `T+51.552s` 近对向通行被 `high_angle_scene_ambiguous` 排除；同刻 CPA 仍关闭。
- 最终实时 Mission `MSN-DD60921B64E2` 在 `running` 状态即落库目标事件 `ddb7ca9e...`：`T+33.333s / critical / TTC=2.16s / PET=0.03s / 1802×1770`，两项 3840×2160 JPEG 证据完整。
- 真实事件中心页面可见原始画面、检测器 TCC 帧，以及“近同时占用 · 急减速避险 · 高夹角严格交汇”判定依据；命中后停止任务，单一 8000 Platform 健康且无活动检测进程。
- 自动化门禁：受影响根测试 `52 passed`；Platform `307 passed / 6 skipped / 10 subtests`；Console Router `66 passed` 且 production build 成功；XQH 静态基线 `55 PASS / 0 FAIL / 1 WARN`（前 100 帧方向统计为空）；`git diff --check` 通过。ADR-019 local strict 仅保留既有 `local_runtime_evidence` 外部门禁。

### 2026-08-10 事件 ddb7ca9e TCC 聚焦证据重建

- 生产 `ShowNode` 冲突帧聚焦视图只绘制冲突双方的框、标签、实线历史轨迹、两条到预测冲突点的虚线预测轨迹、红黄爆点和 TTC 徽章；两条预测线分别继承对应对象检测框和历史轨迹的颜色，TTC 徽章动态避开双方框、标签及历史/预测轨迹，非冲突目标与常规道路/统计叠加均为 0。
- 真实重放再次命中 `T+33.333s / 1802×1770 / TTC=2.16s / PET=0.03s`，新旧原始帧 SHA-256 同为 `dae77839...3e9`，确认重建使用完全相同的源帧。
- 原事件 ID、Mission、TCC 事实、原始 EvidenceItem 均保持不变；detector EvidenceItem `d8cf0df8...` 换版后 SHA-256 为 `a64b7a20...d107`，EvidencePackage version 为 4，内容接口下载复算一致。
- 自动化门禁为 `31 passed`；临时重放的 2 条重复冲突数据库引用已清理、受管对象未物理删除，单一 Platform `8000` ready、`pipelines_active=0`。

### 2026-08-24 Console2 实时方向指标真实性复验

- 后续监控指标验证固定使用 xqh `INT_camera_1 / SRC-E2BA6A8F6D0F`。本次真实运行 Mission
  `MSN-E8FCEF371A8A`、Pipeline `pipe-8aa7ee61`，Platform `/health` 与 `/ready` 均为 200，
  database、Kafka、TimescaleDB 和 pipeline manager 全部 healthy。
- 冻结原视频时刻 14:24:23 后，页面显示当前目标 177、活动轨迹 169、平均车速 13.2km/h；Kafka
  `uav_replay_v2_statistics_SRC-E2BA6A8F6D0F` 的 message
  `b9f5a823-0783-42e5-8ec2-43687873b228` 同帧分别为 177、169、13.2，差值均为 0。消息携带的
  `active_trajectories` 长度也为 169；此前 MP4820 验证已证明该数组可能截断为 200，因此页面总数统一读取
  权威 `active_tracks`。
- 页面四个物理流向为西→东 38.3、东→西 17.8、北→南 10.6、北→东 3.4 辆/分钟；逐项回算
  11 条 AutoLane 的 `flow_veh_per_min` 后完全一致。页面正速度按流率加权：西→东 8.4、东→西
  5.8、北→南 18.4、北→东 7.2km/h，与消息计算一致；0 速度不冒充有效观测。
- 同帧 `road_analytics_eligible=false` 且质量原因为 `lane_verified_map_required`。按后续业务确认，AutoLane
  的米制 `queue_length_m` 在缺正式路网时按物理进口→出口聚合为“方向估算”，同方向多车道取最大值；
  页面实测顶部最长排队 85m、东进口→西出口 85m，并标记“降级观测”。饱和度仍显示“未标定”。
  检测管道同时收紧单位契约：有效 H 才输出 `queue_length_m/homography_world`，无 H 只输出
  `queue_length_px/pixel_fallback`，后者不在 Console 以米展示。
- 已登记真实源缺少 Movement/AutoLane 时使用活动 GCJ-02 轨迹方位推断并标记“轨迹推断”；连轨迹也
  不可用时显示等待数据，绝不回退固定 Mock。固定演示统计、事件和趋势也只允许显式演示源使用。
- 六类场景策略均扩展为适用点位、业务目标、三项联合触发判据、三步处置链、控制边界、退出规则和
  四项复盘指标。黄闪明确要求交警值守席审批，可变车道必须先清空再切换，溢流控制禁止在下游无接收
  空间时简单增加上游绿灯。已登记 MP4820 源离线时显示“证据未齐 · 不触发”，不把示例值冒充实时事实。
- 1357×912 应用内浏览器逐项切换六个场景，详情区均可独立滚动、无横向溢出、底部“仅生成建议 / 交警
  或信控平台确认”始终可见，Console 无新增 error/warning。策略目录聚焦测试 `10 passed`、页签交互测试
  `1 passed`、production build 通过。Console2 全量为 `243 passed / 2 failed`；剩余两项均为本轮未修改的
  “启动演示检测”用例（未绑定无人机/路口时按钮被禁用，因而无法进入 Mission 失败提示），已单独复现，
  不将其误报为本轮通过。

### 2026-10-04 按用户需求版执行当前项目回归

- 范围按 V1.2-commit 第四章五个模块、50项功能对齐；完整结果见
  `docs/test_report_regression_20261004.md`，逐项证据索引见
  `docs/regression_requirement_matrix_20261004.csv`。
- 原生 `.venv-mps` arm64 / PyTorch 2.2.2 / MPS，以显式
  `PYTORCH_ENABLE_MPS_FALLBACK=1` 执行前100帧基线，结果为
  `55 PASS / 0 FAIL / 1 WARN`。100/100帧有检测，累计8044个目标；遥测和H矩阵均100/100，
  运动补偿90/100，完成轨迹/换道/冲突均0，最终车辆数87。方向统计为空产生既有警告。
  处理耗时13.7秒（7.3fps），仅是单进程有限帧观测，不代表完整EOF或生产吞吐。
- 初轮未设置算子fallback时因 `torchvision::nms` 不支持MPS而失败（49 PASS/1 FAIL）；
  复测仍在MPS检测，只允许不支持的算子显式回退，未将检测设备改为CPU。
- Platform `327 passed / 6 skipped / 10 subtests passed`；根级 `283 passed / 1 failed`；
  Console2 `252 passed` 与production build通过。根级失败为绕过构造函数的遥测夹具未初始化
  `camera_lens_policy`；两个独立脚本因对可空 `speed_kmh` 运算而中断。
- 真实页面/API发现 `/gis` 的Replay V2 Mission列表503 `ReplayRepository unavailable`，
  历史回放按钮不可用，且 `/ready` 仍200；ADR-019九项通过，但既有
  `local_runtime_evidence` 仍阻断。因此本轮整体回归未通过，未宣称50项需求正式验收完成。
  六项真库集成和完整三进程EOF对账未执行，精度指标仍 `not_evaluated`。

### 2026-10-04 修复后功能工程验收

- 详情见 `docs/test_report_functional_acceptance_20261004.md`。最终根级298、Platform339（七项真库启用、0 skipped、10 subtests）和Console2 252/build全部通过；合计889/0/0。旧独立入口改为维护契约套件118 passed，无YOLO真实200帧链路37/0/0。
- 原始全992秒stride10自然EOF；首轮因EOF十秒关闭窗口留下3415条spool，原始失败报告不覆盖。新发送器缓存有序待发队列、配置120秒排空并把残留持久消息作为EOF失败。恢复3415/3415条耗时4.421秒、剩余0；最终4644 journey、10冲突候选、1111统计、2479遥测与road9精确一致，Mission sealed，128888点对齐失败0，canonical Topic变化0。
- 当前代码使用前20秒派生片段另跑完整三进程/Kafka/真库：自然EOF、191 journey、生命周期running→sealed、发送231/231/剩余0，DWS实际/典型聚合与对账通过，无resource_tracker KeyError；该短片验证不代替全片再次推理。
- 同片段通过REST测绘实际处理600帧、6/6关键帧可量算，完成退回与revision2修订、面积/周长及PDF下载；质量保持unverified，交付422门禁保留。真实页面历史回放已恢复并推进T+10至27秒。
- 首100帧基线仍55 PASS/0 FAIL/1 WARN，方向统计为空；ADR-019既有证据与生产门禁、正式精度not_evaluated继续保留，不将工程回归数量当作50项用户需求全部正式签署。

## 2026-10-15 内网部署适配回归补充

本次新增生产连接、离线交付和 Ascend 后端，未改动图像关联/世界投影业务判定。
本机 `scripts/mac_local_platform.sh status` 仍为 Replay V2 ready；未清理现有开发数据；Docker按用户授权扩容后，数据库/Kafka已恢复健康。
XQH 短段基线本次实测为 **55 PASS / 0 FAIL / 1 WARN**，警告为前100帧 direction_stats 为空，
不将历史 `56/0/0` 标为本次结果；mp4728 全长未重跑，不追加新的精度或全源验收结论。
Platform/Console/独立 PostgreSQL 与 SASL 验证及生产阻断详见部署验证报告。

### 2026-10-17 部署开关回归记录

仅生产路网关闭开关新增：图像跟踪与世界投影继续，Lane/Link匹配、车道模型/分析/推断暂停；默认本地不变。
EOF单元回归覆盖开关两态；本机inter_xqh真实素材按原生MPS启动的PYTORCH_ENABLE_MPS_FALLBACK=1运行，
55 PASS/0 FAIL/1 WARN（前100帧direction_stats为空），不宣称56/0/0；未重新执行mp4728完整视频。
详见docs/DEPLOYMENT_INTRANET_VALIDATION.md与dist/VALIDATION-DEGRADED-2026.10.17.json；没有真值精度或生产性能声明。

### 2026-10-17 Doris外部读库接入验证

本次只切换外部路网/路况读取，未修改检测、跟踪、TCC或MPS设备逻辑，未重跑真实视频。
Doris公网与API实测、后端399通过/3跳过/10子测试、部署47通过、前端266及构建见
`DORIS_INTEGRATION_VALIDATION_20261017.md`。不将旧视频基线或精度结论当作本次新实跑结果。


## 2026-11-04 增量轨迹后续工程验证

运行期短窗口关系、按受影响窗口的分页聚合、源片段摘要对账、生产路网关闭四进程的ACK后历史裁剪、GeoJSON落盘导出及固定Topic显式初始化/只读检查已实现。Replay迁移head更新为20261104_rv2_0007，所有运行态需验证共享回执/Replay迁移。普通启动不DDL、不创建Topic；旧数据与旧Topic保留。验证范围、历史隔离清理事故和未完成的现场/故障验收详见[增量轨迹进度](INCREMENTAL_TRAJECTORIES_20261104.md)；完整包按2026.11.04.2验收候选交付，不宣称已达到现场30%FPS目标。

## 2026-11-05 FPS审计补充

新增真实入口本机四进程资源采集与固定检测输入重放工具。单进程假ACK结果不作端到端FPS；旧tracker/show输入水位不作PG入库证据。SQLite接收端四版本三轮复测及现场未验收项见[FPS_REGRESSION_AUDIT_20261105.md](FPS_REGRESSION_AUDIT_20261105.md)。本次补充不改变原真实素材业务回归历史结论。

## 2026-11-06 当前节点链600帧工程回归

本轮把Phase 6旧组合检测跟踪路径替换为Detection→ImageMotion→GroundTracker→Homography/Motion→FlightGeoReference→PostProjection→TrackerInfo，显式原生MPS；窗口延长到600帧覆盖15秒飞行资格与方向历史，实测56 PASS/0 FAIL/0 WARN。600/600检测/遥测/H、590/600运动补偿，有方向统计输出。旧100帧55/0/1保留，不能把不同窗口冒充原样本回归。证据output/customer-acceptance-20261106/inter-xqh-600.log；非真实精度、现场吞吐或两小时长稳结论。

## 2026-11-13 轨迹车道推断工程回归

在新增独立有界换道历史及轨迹车道带模型后，真实小清河600帧仍56 PASS/0 FAIL/0 WARN；本窗口换道事件0，未把它当作车道推断正例。无路网的字段正例使用3条确定性构造轨迹，经真实Kafka/PG/Replay及页面验证，来源另附CSV。证据output/trajectory-lanes-20261113/inter-xqh-600.log与replay-api.json；正式准确率和现场性能未新增结论。


## 2026-12-02 离线检测结果与拍摄时钟

同一 20 秒 MP4＋SRT 片段以原生 MPS 四进程运行两轮，每轮封存 307 条轨迹和 17,353 个采样点。拍摄起点一致，确认后清空第一轮的采样点，旧 Kafka 消息再次消费未产生事实。两轮均无冲突触发，事件时间另有定向用例。

详见 [运行与验收记录](OFFLINE_RECORDING_RESULTS_20261202.md)。
