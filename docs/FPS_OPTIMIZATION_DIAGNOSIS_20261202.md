# FPS 只有 2～3 的全面诊断与优化方案

日期：2026-12-02。范围：只做诊断、代码级归因和方案，未修改运行代码、未部署生产、未宣称 FPS 目标达成。后续实施按本文件第 6 节波次和 [FPS_OPTIMIZATION_PLAN_20261201.md](FPS_OPTIMIZATION_PLAN_20261201.md) 的业务等价门禁执行。

## 0. 结论摘要

1. 页面/detector 显示的 FPS 是 **P2（proc_tracker_update_and_calc）输出帧率**：`services/PipelineEgress.py:984` 的 `SnapshotScheduler.apply` 用 2 秒滑窗写 `frame.pipeline_fps`，`nodes/KafkaProducerNode.py` 作为 `stats.fps` 发布，Console 直接显示（`console2/src/App.jsx`）。它不是 YOLO 推理帧率，也不是源视频 FPS。
2. 本机四进程完整业务实测 **914 帧 / 301.87 秒 = 3.028 FPS**（`output/four-worker-local-20261202.BZqCmI/final-validation/final/`）。P2 各阶段平均合计 **≈323.5 ms/帧**，与 3.03 FPS 自洽：**P2 串行链就是当前唯一硬上限**。P1 服务时间约 203 ms、P3 约 152 ms、P4 常态约 170 ms，在 3 FPS 节拍（330 ms）下均有余量。
3. 生产 `2026.11.05.1` 的 11-05 诊断值为 **2.41 FPS**（120.4 秒平均，分段 3.33/2.23/2.12/1.96）。其 P2 参考构成（图像运动 63、关联 91、冲突 93、状态 62、速度 40、交接 90 ms）合计约 440 ms；与本机 323 ms 的差异主要来自 Kunpeng 单核较 M4 慢约 1.4～1.5 倍，而不是生产缺了某项已发布优化。核实 `.1` 包已包含 `freeze_egress_views`、`frame_delta`、批量点追加与 128 点尾缓存等此前成果；当前工作树与 `.1` 的性能路径差异很小（`PipelineEgress.py` 94 行、`LaneChangeDetectionNode.py` 76、`RoadMapMatchingNode.py` 59、`TrackerInfoUpdateNode.py` 26、`SpeedEstimationNode.py` 22、`main_optimized.py` 20 行差异），新增的多为分析调度、地图匹配预筛和接收端修正。
4. 同一天本机页面任务只有 **1.19～1.79 FPS**，20:07 页面任务按 `EGRESS_STATUS.committed` 为 **1.45 FPS**（44→352 帧 / 212 秒）。与 19:48 隔离运行逐阶段对比，**所有 CPU 阶段都慢约 2 倍**（图像运动 2.33x、关联 2.06x、冲突 2.02x、状态 2.10x、渲染 1.99x），检测慢 3.87x、解码慢 3.73x。这是**运行环境/路径造成的成倍劣化**，不是算法回归；当前宿主磁盘 99% 满、Swap 用 7.6 GB、内存压力 warning、Spotlight `mds_stores` 常驻 200% CPU，是首要嫌疑。因此本机页面 FPS 不能直接当性能验收。
5. 仅做“等价微优化”预计只能给 P2 省 55～75 ms（323→250～270），本机约 3.7～4.0 FPS，生产换算约 2.6～3.0 FPS，**不足以让生产稳定过 3 FPS**。跨过 3 FPS 的关键是两项组合：
   - **把图像运动（67 ms）移出 P2 关键路径**（迁到 P1，或 P2 内与 MPS 推理/后续分析重叠）；
   - **P2 交接、冲突、关联、状态/速度的等价提速**（见第 5 节），并把 P1 服务时间压回帧节拍以内。
6. 4～5 FPS 还需要 P3 渲染（152→≤100 ms）和 P4 提交（≈170→≤200 ms）跟上，并在 P2 逼近 200 ms 后评估“核心/分析拆进程”。7.5 FPS 以上必须做 P2 拆分和检测链提速，属于下一阶段工程，不在本轮承诺。
7. 口径提醒：源视频 29.97 fps、`frame_stride=3` 时，实时需要 **10 个处理帧/秒**；当前 3 FPS 只覆盖约 30% 源时间（约 0.3 倍实时）。若业务目标是“跟上实时”，把 stride 提到 5～6 可在 2～3 FPS 下接近实时，但这是业务取舍（时间分辨率减半），不是性能修复，不能与吞吐优化混为一谈。

## 1. 口径与可核对数字

| 项目 | 值 | 来源/说明 |
| --- | --- | --- |
| 页面 FPS 定义 | P2 输出帧率（2 秒滑窗） | `PipelineEgress.py:984-1015`、`KafkaProducerNode` stats.fps、`App.jsx` 显示 |
| 源视频 | 3840×2160，29.97 fps | `test_videos/inter_xqh/DJI_20260403142902_0001_V小清河北路与水屯路路口.mp4` |
| 处理抽帧 | stride=3（10 处理帧/秒=实时） | `configs/app_config.yaml:60` |
| 本机四进程完整业务 | 3.028 FPS / 323.5 ms | `final-validation/final`，914 帧 / 301.87 s |
| 本机同日页面任务 | 1.19～1.79 FPS；20:07 任务 1.45 FPS | `FPS_WORKTREE_COMPARISON_20261202.md`；`logs/pipelines/pipe-7650e064.log` 的 `EGRESS_STATUS` |
| 生产 2026.11.05.1 | 2.41 FPS（分段 3.33/2.23/2.12/1.96） | 11-05 诊断，见 `FPS_OPTIMIZATION_PLAN_20261201.md` §1.1 |
| 生产 NPU 推理 | 8.1 ms（OM）；检测整体 85.4 ms | 11-04 诊断：推理不是瓶颈，CPU 前后处理才是 |
| P2 阶段采样 | 约每 30 秒 1 帧，单次运行 12 个样本 | 不是逐帧分布；不能把中位数相加当整帧精确值，但本机自洽（323.5 ms ↔ 3.03 FPS） |

阶段计时中，P2 各阶段的 `cpu_ms/wall_ms≈0.8～1.0`，说明 P2 成本主要是真实 CPU；P1 的 `reader.detection` cpu 248 ms > wall 107 ms（本次采样中位；`results.json` 的均值为 163.8 ms，多线程/MPS），不能与 P2 直接比。`bytetrack.*`、`egress.freeze_*`、`egress.restore_tails/producer` 等是嵌套子阶段，**不可与父阶段相加**。

## 2. 当前瓶颈分解（本机四进程完整业务）

| worker | 每帧服务时间 | 主要构成（ms） | 3 FPS 节拍 330 ms 下余量 |
| --- | ---: | --- | --- |
| P1 reader+detection | ≈203 | decode 33.1、detection 163.8、shared_memory 6.7；`queue.detect.put` 130.8 是队列满等待 | 约 127（余量最大） |
| **P2 tracker+analytics+egress 发送** | **≈323.5** | 图像运动 67.1、关联 57.1、状态 31.8、速度 16.3、世界投影 10.1、换道 29.6、冲突 35.4、路网 8.4、执法 5.8、交接 59.5、其他约 2.5 | **≈0，硬上限** |
| P3 show | ≈152 | render 122.5（p50 126/p95 160）、MJPEG 14.6、证据 19.6（13%～16% 帧 110～145 的尖峰）、录像 0.1 | 约 176 |
| P4 egress/归档 | ≈170 | append_points 27.7、restore_tails 21.1、commit_frame 158.9（嵌套 restore+producer）、producer 135.4、publish_segment 57.6（约 0.92 次/帧） | 约 160，但 5 FPS（200 ms）时接近上限 |

P2 内部还可再拆：`egress_delta` 采样 p50 只有 36.4 ms，而 `freeze_metadata+tracks+previews+frame_delta+points_batch+enqueue` 五项 p50 合计约 24.0 ms，**约 12 ms/帧未埋点**（`PipelineEgress.point_rows` 逐车建 dict/切片 + delta 组包）；`association` 57.1 ms 中 `bytetrack.*` 子项按每帧调用次数折算只占约 25 ms，**约 30 ms 未归因**（camera warp 逐轨迹循环、remove_duplicate、fuse_score、STrack 构造、属性重建）。

## 3. 为什么同一套代码会测出 3.0 或 1.5

本机 20:07 页面任务与 19:48 隔离任务使用同一视频、模型、imgsz=960、stride=3、四 worker，但逐阶段中位数对比（页面/隔离）：

| 阶段 | 孤立/隔离 | 页面任务 | 倍数 |
| --- | ---: | ---: | ---: |
| tracker.image_motion | 59.8 | 139.1 | 2.33 |
| tracker.association | 59.2 | 121.8 | 2.06 |
| tracker.info | 27.7 | 58.3 | 2.10 |
| tracker.conflict | 33.2 | 67.0 | 2.02 |
| tracker.speed | 13.2 | 26.2 | 1.98 |
| show.render | 130.0 | 258.1 | 1.99 |
| reader.detection | 99.6 | 385.6 | 3.87 |
| reader.decode | 32.3 | 120.7 | 3.73 |

这不是“页面路径多做了业务”：页面任务的路网匹配仅 1.1 ms（低于隔离的 8.2，可能因该任务未注入地图包），换道 25.9 ms（相近），阶段集合完全相同；真正多出来的成本是所有阶段整体变慢。可核查的环境事实：

- `/System/Volumes/Data`：926 GB 盘已用 865 GB，**可用仅约 15 GB（99%）**；
- `vm.swapusage`：9.2 GB 总量、**已用 7.6 GB**；`vm_stat` 压缩器 5.5 GB、free 仅 158 MB；`kern.memorystatus_vm_pressure_level=2`（warning）；
- Spotlight `mds_stores` 常驻 **≈200% CPU**（累计 23,438 分钟），`logd` ≈50% CPU；Codex/ChatGPT 渲染进程 RSS 5.4 GB（压缩 5.1 GB）；
- 19:48 那次 3.03 FPS 运行中，`resources.jsonl` 记录的 system CPU 平均 **90.8%**、可用内存 2.15～2.46 GB——即“3.03”本身也是在严重争用下取得的；
- 18:39～18:56 采样 `thermal_state=1`（fair，无 critical）；pmset 无性能告警记录。热不是主因，内存/磁盘/常驻后台更像是主因。

结论：本机绝对 FPS 目前不可复现，也不代表生产。生产是 96 核、无本机这种内存/磁盘/Spotlight 争用，但单核更慢。**优化效果必须在受控环境（固定素材、串行、记录 CPU/内存/磁盘/thermal）和生产 A/B 上分别验证。**

## 4. 代码级归因（按 P2 成本从大到小）

| 阶段 | ms | 主要成本与代码位置 | 等价优化候选（估计，需实测） |
| --- | ---: | --- | --- |
| 图像运动 | 67.1 | 4K cvtColor+缩到 960（`utils_local/image_motion.py:72-83`）、gFTT 500 角点（`:182-188`）、双向 LK（`:199-220`）、逐框 numpy 筛点（`:110-129`）、RANSAC（`:240-268`）；隔离单机全流程约 25～28 ms，运行中另有 20%～30% 调度争用 | 等价侧只能省 5～10 ms（先 resize 后灰度、向量化/单次 fillPoly 建 mask）；**主杠杆是整体移出 P2**（见第 6 节 W2）。降角点/降分辨率/跳光流属于业务取舍，不默认 |
| 交接冻结 | 59.5 | `PipelineEgress.freeze_egress_views`（`:304-396`）：metadata 3.1、tracks 14.9（逐车逐字段 `plain()`）、previews 25.3（p50 11.3、p95 111 的双峰）；冻结后才做 `facts_delta_payload`（`:138-174`）拆增量；archive 视图里的 association 行 P4 并不消费；另有约 12 ms 在 `point_rows`/组包未埋点 | previews 只冻结 P3/P4 实际字段、archive 丢弃无消费的 association 行（8～15）；先判增量再冻结（5～8）；`point_rows` 无新点短路（5～10）；restore_tails 只回填实际读取字段（8～10）。合计 **20～25** |
| 图像关联 | 57.1 | `GroundTrajectoryTrackerNode.process`（`:414-503`）、`byte_tracker_model.update`：逐轨迹 `apply_camera_warp`（8.5 ms 单机）、3 次距离/`fuse_score`、全量 shadow Mahalanobis 诊断门控 7.3、joint/remove_duplicate、`_build_image_trajectories` 每轨迹 4 个 history 键 `[-tail:]+list()` | camera warp 批量向量化（8～12，已验证 248 条随机轨迹 mean[:4] 位级 0 差异）；`fuse_score` 广播替代 `np.repeat`、批量 `tlbr/xyah` 复用（2～4）；history 改 deque/ring（1～1.5）。shadow 门控只影响诊断字段，默认关闭需业务签字（7.3） |
| 换道 | 29.6 | `LaneChangeDetectionNode` 每帧对所有观测轨迹重扫 20 s/512 点历史（`:44-75`）再调检测器（`:105-111`）；事件时才 `lane_model.infer` | 增量追加观测 + np 视图免排序/早退（10～12）；生产新任务关闭换道已获授权（生产直接省 29.6，本机默认保留） |
| 冲突 | 35.4 | 已有空间网格（`ConflictDetectionNode.py:88-97`、`:296-336`），但阈值 `CONFLICT_GRID_MIN_PAIRS=20000`；本素材最大配对数约 4.7k，**网格从未启用，全程 O(N²)**；每条轨迹每帧重算 `_motion_profile`（约 60%～75%） | 运动窗口增量/共享（W2 思路）(15～18)；按成本模型下调网格阈值并向量化门禁 (3～5)。合计 **35→16～20** |
| 状态 | 31.8 | `TrackerInfoUpdateNode` 逐轨迹大循环：2×`Counter(30)` 类别投票、每次重建 15 类集合、每轨迹 2 次 shapely `intersects_central_point`（路网为空时仍造 Point）、每轨迹 `is_valid_homography` | 帧级缓存不变量 + 预计算集合 + `bool(roads_info)` 短路 + 精确增删投票（6～10，低风险） |
| 速度 | 16.3 | `SpeedEstimationNode` 每帧对每 mature 轨迹整窗重算 `asarray/diff/norm/median`（`:42-65`、`:88-94`），末尾再全量算新鲜度 | 窗口 ring/缓存 + 精确中位数替代（5～9，需位级差分） |
| 世界投影 | 10.1 | GCJ-02 已增量（`PostTrackingWorldProjectionNode.py:180-248`）；ENU 每轨迹每帧 1 点，但仍有 4×`[-tail:]` 复制、逐轨迹 `is_valid_homography`/`asarray` | 帧级不变量缓存 + 批量投影（3～5） |
| 路网/执法 | 14.2 | 每轨迹 ENU 两次 + 32 车道 bbox 扫描 + shapely；执法每轨迹 2 规则 Point+covers | `shapely.prepare` + zone bbox 预筛 + 复用 ENU（6） |
| 其他 | ≈2.5 | 方向/轨迹/换道模型/统计，以及 `stage()` 每帧约 350 次的锁+计时+字符串开销 | audit 关闭时走 nullcontext（0.5～1.5） |

**等价优化合计估计：本机 55～75 ms**（其中 P2 交接 20～25、冲突 15～20、关联 10～15、状态 6～10、速度 5～9、路网/执法 6、世界投影 3～5；换道增量另计 10～12，生产关换道直接 29.6）。注意这些是“运行中”估计，实际要同素材 A/B 修订；在 CPU 争用下，单机微基准收益通常要到 1.2～1.5 倍才体现在运行中。

## 5. 其他 worker 的上限与可选手段（为 4～5 FPS 准备）

- **P3 显示**：`show.render` 122 ms 中约 101 ms 是尾迹绘制，其中 `_prepare_trace_points`（`nodes/ShowNode.py:399-441`）约 76 ms 是逐点 Python/NumPy 校验与简化；标签约 69 ms（putText 57）；`frame.copy+addWeighted` 约 10 ms。可做**等价**改造：尾迹点校验向量化（35～55）、标签位图 LRU + ROI 混合（40～55）、MJPEG 单槽后台编码（10～13，输出字节不变）、证据双帧并行（事件帧 50～70）。P3 可望 152→70～90 ms。必须逐像素/证据 sha256 对比。
- **P4 归档**：常态 append 26 + restore 20 + producer 122 ≈170 ms；5 FPS 需 ≤200 ms。先给 `publish_segment`/`producer`/`join_wait` 加细分或拆批，再决定是否做 group commit；任何 ACK/fsync 语义变化必须走 2 小时长稳与故障注入，不能为提速取消持久化。
- **P1 检测**：隔离复测 MPS 端到端 32～42 ms（letterbox 2.6、预处理 2.5、MPS forward 19.9、后处理含 NMS 7.7），真实运行 163.8 ms 主要是争用放大（p50 95～105、p95 300～500）。等价侧可做后处理向量化（3～5）和线程/亲和调优（需 A/B）。生产 Ascend 推理 8 ms、CPU NMS 85.6 ms，P1 约 120 ms；若把图像运动迁入 P1，P1 约 183～190 ms，仍在 5 FPS 节拍内。
- **队列**：`detect`/`track` 队列 maxsize=8 不影响稳态吞吐，只影响帧龄；3 FPS 下 `frame_age≈3.6 s`（≈8×330 ms 排队+各段）。队列 8→4 可把帧龄压到约 1.3～2.0 s，需 A/B 看尾延迟与吞吐；不建议用加深队列掩盖积压。egress 队列 32 包在 3 FPS 无满队列，P4 不是稳态瓶颈；`durable_ack_latency≈288 ms` 是“下一帧才 drain”的测量伪影。

## 6. 优化方案（按波次，先等价后结构）

### W0 受控基线与测量环境（1～2 天，先做）

1. 本机：清理磁盘到 >10% 可用（把旧 `dist/`、`output/`、`.runtime/` 证据迁移到外置盘并保留 SHA/manifest，禁止直接删除证据）；关闭 Spotlight 对仓库目录的索引（`mdutil`/隐私排除）；跑 FPS 时关闭 ChatGPT/Codex/微信/大内存浏览器页，重启清 swap；记录 `thermal_state`、system CPU、可用内存、磁盘、`resources.jsonl`。
2. 同素材、同配置、串行执行三种路径，各 ≥300 秒：直接启动四 worker、经本机 Platform 启动、页面（无/有 4K 预览）。每次记录每 worker 服务时间、队列等待、帧龄、`EGRESS_STATUS` 与逐阶段样本。目标是回答“页面路径慢是环境还是启动路径”，并得到可复现基线。
3. 生产：确认 `2026.11.05.1` 实际指纹；导出一份新的 5 分钟诊断（Linux 下 `queue_depth` 可用），同时记录 tracks/detections 规模。没有这一步，后续任何“提速”都无法与 2.41 对比。
4. 补两个探针：`freeze_previews` 的 candidates/associations 计数、`show.render` 的 traces/labels/roads 分项；否则第 4 节尖峰无法归因。

### W1 P2 等价优化（本机 -55～75 ms；约 3～5 天）

按风险从低到高实施，每项独立开关 + 固定 trace 差分，默认关闭、验证后启用：

1. 帧级不变量缓存：`is_valid_homography`、类别集合、`bool(roads_info)` 短路、点集合置位短路（状态/世界投影）——6～10 ms；
2. 交接 W1：previews 只冻结实际消费者字段、archive 去掉无消费 association 行、先判增量再冻结、`point_rows` 无新点短路——20～25 ms；
3. 冲突：先按成本模型下调 `CONFLICT_GRID_MIN_PAIRS` 让网格真正启用，再把 `_motion_profile` 改增量/共享运动窗口——15～20 ms；
4. 速度窗口批量化/缓存——5～9 ms；世界投影帧级缓存/批量——3～5 ms；路网/执法 prepared 几何——6 ms；
5. 关联：camera warp 批量向量化（已验证位级一致）+ `fuse_score` 广播 + `tlbr/xyah` 复用 + history deque——10～15 ms；
6. 换道：增量观测 + 检测器免排序/早退——10～12 ms（本机保留换道；生产已授权关闭，直接 -29.6）。

出口：固定输入逐帧差分（ID、lost/生命周期、点、速度、冲突事件与诊断、换道事件）全部一致；同素材 A/B 的 P2 服务时间下降与预测同量级；P4 归档字节/回执不回归。

### W2 图像运动移出 P2 关键路径（-67 ms；约 2～4 天）

首选：把 `ImageMotionEstimationNode` 迁到 P1（在 detection 之后、建 SHM 之前执行；warp/quality/motion_policy 仍通过 FrameElement 传递，P2 只读）。P1 现有 127 ms 余量可吸收这 67 ms（本机争用下 P1 会到约 270 ms，需同时清理环境；生产 P1 约 120→187 ms，仍可支撑 5 FPS）。
备选：P2 内把“下一帧灰度 + gFTT/LK”放进独立工作线程，与当前帧的分析重叠；语义等价但控制流更复杂，需要确定性/顺序测试。
验收：warp 与质量门禁逐帧一致、track ID/生命周期不变、P1 服务时间 ≤ 帧节拍、整链 A/B 提升与 P2 降幅一致。

### W3 为 4～5 FPS 腾出 P3/P4（约 3～5 天）

P3：尾迹/标签/MJPEG/证据按第 5 节改造，目标常态 ≤100 ms；P4：先补细分，再决定 restore/append/commit 优化，目标 ≤200 ms。此波不改变显示分辨率、JPEG 质量、证据源帧契约。

### W4 结构并行（5 FPS 以上，5～8 天，需单独评审）

当 P2 核心等价与 W2 后仍 >200 ms、而 P1/P3/P4 已 ≤200 ms 时，再评估 P2 拆分。**不加第 5 进程的当前理由**：P3 收到的 `RenderSnapshot` 只有 id/start_road/avg_speed/eligible+30 个像素点，分析所需 ENU/历史/类别置信度/bbox 不在其中，拆出去要另建分析快照（+10～15 ms IPC），冲突事件同时被 TCC 取证（`EgressEvidenceNode`）和显示 overlay（`ShowNode`）同帧消费，会产生顺序/证据一致性成本；四节点总和上限 79 ms，净收益约 60 ms，暂不如 W1+W2 划算。若后续做，优先级是“核心跟踪”和“分析/证据”两段流水，而不是简单新增 worker。

### 需业务签字、不作为默认的选项

| 选项 | 收益 | 影响 |
| --- | --- | --- |
| 生产新任务关闭换道 | 生产约 30～45 ms（-29.6 本机） | 已授权；换道事实消失，其余轨迹/统计不变 |
| 状态/速度/冲突间隔 2～3 | 冲突 35→12～18、状态/速度部分节省 | 已有验证：短暂冲突正例漏检；默认仍为 1 |
| `shadow` Mahalanobis 门控关闭/降频 | 7.3 ms | 只改诊断字段，但该字段进入归档/Kafka，需确认消费者 |
| 预览降频/降分辨率 | 交接 10～20 ms | 改证据像素与显示契约，不默认 |
| 降 imgsz/角点/分辨率、跳光流、跳帧 | 大 | 改变检测/运动估计输入，不属无损优化；`adaptive_imgsz` 在本素材 AGL≈130 m 用 960，未降档 |
| stride 5～6 | 不改单帧成本，但 2～3 FPS 即可接近实时 | 业务时间分辨率减半，必须用户决定 |

## 7. 预期阶梯（估计，现场 A/B 后修订）

换算假设：生产单核约为 M4 的 1.4～1.5 倍耗时（由 2.41 vs 本机同代码 3.0～3.5 反推，误差较大）；生产路网/换道已按授权关闭。

| 波次 | P2 本机估计 | 本机整链瓶颈 | 生产估计（按 1.4～1.6 倍单核换算） | 结论 |
| --- | ---: | ---: | ---: | --- |
| 现状 | 323.5 | P2 323.5 → 3.0 | 约 440 → 2.4 | 页面路径再叠加环境劣化可到 1.2～1.8 |
| W1 等价 | 250～270 | P2 → 3.7～4.0 | 约 330～380 → 2.6～3.0 | 单独不够稳定 3；生产阶段基数更大，收益也更大，范围宽 |
| W1+W2 | 183～203 | 本机 P1 约 270（先治环境/优化检测）；生产 P1 约 187 | 约 270～320 → 3.1～3.7 | **生产可稳定过 3**；本机 FPS 受 P1 限制，需用服务时间而非页面 FPS 验证 |
| +W3 及深水区 | 160～190 | 生产 P3 100、P4 190 | 250～285 → 3.5～4.0 | 4 FPS 需 P2 再降 20～40（关联/交接深水区），并确保 P3/P4 ≤250 |
| +W4 拆分 | 约 130～160 | — | P2 拆分后 ≤200 | 5 FPS 的入口；7.5+ 需检测链和 P3/P4 同步到 ≤133 |

验收门禁沿用 `FPS_OPTIMIZATION_PLAN_20261201.md` §7：固定输入业务等价、四 worker 真实链路 ≥300 秒有效窗口、三段生产 A/B（交替）、后半段 ≥ 前半段 90%、满队列样本 <10%、排队/ACK/端到端延迟 P95/P99 不恶化超过 5%、2 小时长稳。注意本机 `multiprocessing.Queue.qsize()` 在 macOS 返回 -1，`scripts/accept_pipeline_fps.py` 会因 `queue_depth<0` 判 not_evaluated；本机验收需用其它证据（P2 服务时间和帧龄），Linux 生产不受影响。

## 8. 立即下一步

1. 用户确认“2～3 FPS”的观测环境（本机页面 / 本机隔离 / 生产）和目标（稳定 3 / 4 / 5 / 接近实时），因为三者优先级不同。
2. 先做 W0：本机环境清理 + 三路径各 300 秒受控基线 + 生产新版诊断导出。预计 1～2 天，产出可复现基线和“页面路径慢”的定性结论。
3. 并行启动 W1 的低风险项（帧级不变量、previews/point_rows 收缩、冲突网格阈值），每项独立开关和差分；同时用固定 trace 做 `scripts/profile_pipeline_fps.py --replay-detections` 的 P2 成本 A/B。
4. W2 图像运动迁 P1 做原型 A/B；若生产 P1 富余（96 核、NPU 8 ms）则作为第一优先结构性改动。
5. W3/W4 在 W1+W2 的实测 P2 ≤250 ms 后再排期，避免在 P2 未降下来前先优化 P3/P4。

## 9. 证据与边界

- 本机四进程完整业务：`output/four-worker-local-20261202.BZqCmI/final-validation/final/`（`pipeline.log`、`resources.jsonl`、`results.json`）。
- 页面任务与隔离运行阶段对比：`logs/pipelines/pipe-7650e064.log`、`output/fps-ui-fix-20261202/`、`docs/FPS_WORKTREE_COMPARISON_20261202.md`。
- 生产 11-05 诊断：`docs/FPS_OPTIMIZATION_PLAN_20261201.md` §1.1 及 `output/fps-diagnosis-20261104/metrics.json`。
- 方案基线：`docs/FPS_OPTIMIZATION_PLAN_20261201.md`（W0～W6、预算、验收）、`docs/FPS_MODES_VALIDATION_20261201.md`（间隔/换道/悬停候选）。
- 未做：未修改运行代码、未在本机重新架设受控三路径基线、未在 UOS/310P3 实机复测、未发布新包、未宣称 3/4/5 FPS 达成。第 4、7 节的毫秒收益是代码级估计，必须按第 6 节门禁实测修订。
