> 2026-11-04 .3归档缓存只影响读取成本，完整点/源时间/质量及全序列速度摘要不变。类别惩罚、匹配顺序、业务频率和事件规则保持。组件差分通过，现场3 FPS及两小时长稳待验证，见FPS_RECEIVER_REGRESSION_20261104.md。

> 2026-11-04 本机优化不改变在线业务频率、模型/输入参数与身份/质量门禁；显示/归档视图分离，位置门控保持原投影和二维前向替代公式、阈值及指派。候选掩码与120帧真实跟踪序列已做开关差分，完整五分钟生产收益及完整业务回放尚未验收。

# BUSINESS_LOGIC.md — TrafficAnalyzer 核心业务逻辑

2026-12-02 起，新检测任务默认关闭路网匹配、执法规则检测和在线及归档换道检测，继续进行车辆检测、跟踪、世界投影、速度和冲突分析。任务快照记录 `road`、`enforcement`、`lane_change` 三个选择，关闭时启动过程跳过地图选择及执法规则查询。恢复任务采用已有快照和归档配置。

## 2026-12-01 轨迹空间导出改为按需

检测管道只负责事实分析、增量归档和消息交付，不再累计已结束轨迹的GeoJSON派生对象。用户从轨迹研判选择单个任务，按需导出PG中已提交的GCJ02轨迹片段；采样情况和缺口显式保留，不能把未入库/被采样掉的点补造出来。完整速度/P85摘要不因导出变化，旧归档和历史导出文件不删除。

## 2026-12-01 分模式与跳帧授权

生产新任务可关闭换道检测及归档换道推导，其他转向/轨迹/统计保持；本机默认开启，旧任务沿用冻结配置。分析间隔默认1，分别可调状态、速度、冲突，计数单位为处理帧；任何间隔都不跳过原始点及生命周期记录。在线旧速度带计算时间/新鲜度，不用于冒充新的测量；归档仍从全序列重建速度并冻结均值/P85。

悬停候选策略按遥测自动确认，可关闭视觉运动估计并以遥测/当前位姿核验，移动或异常恢复视觉路径；不得将视觉跳过标为视觉verified。当前真实身份差分未获放行，默认保持always_visual。冲突验收按同车对、相近时间的类似正式事件匹配，不再要求触发帧、场景小类及TTC/PET逐字段相同；默认比较窗口±5处理帧，额外事件、等级变化和完全漏检分别报告。当前三个间隔推荐仍为1，证据见FPS_MODES_VALIDATION_20261201.md。

## 2026-11-03 显示快照不参与业务计算

Mac三worker路径在分析、归档及Kafka处理后复制显示所需字段，避免完整轨迹历史逐帧跨进程序列化增长。30点为ShowNode已有绘图窗口，非事实/归档轨迹的采样或截断；速度、P85、方向、TCC、成熟与质量门禁继续读取原完整状态。冲突/执法信封仍由显示进程配真实源图和绘图输出后发送，EOF仍透传。原生生产四worker和事件保真v2策略不因本次调整而改变。


## 2026-11-03 事件保真v2的业务基准

在线检测/跟踪/速度/方向/TCC/执法频率与规则保持。新生产Replay V2在完整序列上冻结历史速度、停车/释放、转向与排队事实，再生成回放几何；不沿用上游等距抽稀后的序列作为速度/P85基准。v2不为无ENU的点生成有效速度，原始时间戳/帧号不视作质量变化。按源时间和API毫秒时基的线性插值同时验收ENU≤0.2m/像素≤2px；首尾、质量/坐标边界和可识别原始帧缺口保留，缺口不补点。停车/排队中段2s心跳，移动/未知速度0.5s；停车起步边界、转向、TCC/执法/换道窗口默认前后5s密集保留。误差是相对原始计算序列，不是外部真值精度承诺。

关闭新任务几何压缩时仍保留四进程与v2全量统计，输出完整几何，不退回稀疏点重算。Mac/MPS默认旧策略不变；旧封存数据保留原算法版本与原统计。业务/采样/传输版本及重试必须稳定，不复用旧Mission改变采样参数。


## 2026-11-03 轨迹传输性能等价修正

图像跟踪框与像素历史在FrameElement/TrackElement边界使用同值Python int/float；保留原计算顺序、全部轨迹点、逐帧时间与地理质量对齐。此变更仅降低pickle/GIL开销，不改变检测/关联、车道/地图、速度或冲突规则；20帧及EOF全部记录新旧逐字节等价。详情见NATIVE_IPC_PERFORMANCE_20261103.md。


## 2026-10-19 候选绘制成本优化

候选标签半透明背景仅在原标签矩形内混合，视觉样式、候选/正式资格、轨迹、速度及TCC判定不变；原尺寸frame_result继续供视频保存与证据使用，关闭本地窗口只跳过无用缩放。ARM随机背景/裁剪/重叠标签与.3逐像素一致；用户应用.3后报告0.9FPS，尚无同一新任务耗时日志，不能把单阶段渲染优化当作整体吞吐恢复。详见DEPLOYMENT_INTRANET_VALIDATION.md。

## 2026-10-19 二维影子诊断计算

仅位置的Mahalanobis影子诊断在Cholesky分解后直接计算两行前代，避开逐轨迹线程化小矩阵求解。保留协方差正定校验、距离与5.9915门限口径，仍仅提供would_reject/would_strand诊断，不作为生产候选资格；四维及正式Kalman更新保持。数值/门限/ID等价测试与本地单核耗时不能替代现场性能或精度验收。

## 2026-10-18 运行日志边界

生产运行信息使用标准logging，按时间/级别/PID/Pipeline/logger记录，原始VIDEO_SRC等环境值不写日志。阶段BEGIN/WAIT/END只提供初始化、NPU执行、CPU NMS、分析归档及队列反压的诊断证据，不改变处理顺序、抽帧、检测/关联/世界坐标/TCC判定或MPS默认。慢帧日志与模型精度/吞吐验收是不同证据；没有现场测量时不得宣称性能问题已解决。

> 2026-07-17 当前实现已完成 ADR-019 本机 canonical 切换；运行时仅使用
> `road9`/TimescaleDB、Kafka KRaft、`uav_*` 消息和 Console2。旧链路只作为明确标记的
> 历史背景保留，不得恢复兼容、双写或迁移。

## S4 执法候选业务边界（I4 本地工程实现）

- 当前实现支持本地 candidate 围栏/规则、AI 待复核线索事实、证据不可变引用/哈希、技术确认/驳回和追加审计；不执行未经批准的生产执法规则，不自动形成违法或处罚结论。
- 车辆分类契约仅为 `truck/non_truck/unknown`。unknown 或低质量事实不能被规则升级为高置信货车线索，也不能推导重/中/轻型、核载或法定车型。
- 视频、雷达和融合速度是三个独立来源字段。没有真实雷达设备 ID 和有效检定元数据时雷达值为空；没有独立视频/雷达测量和融合方法时融合值为空，禁止相互回填。
- 本地围栏与规则只保存版本化候选配置。权威 RoadContext、围栏发布和业务审批合同未冻结时，发布请求返回 503，页面必须明确 `unverified/blocked`。
- `platform/scripts/validate_i4_inter_xqh.py` 使用真实 MP4/SRT 的字节数和 SHA-256 验证证据/幂等/复核接缝，但固定 `validation_fixture=true`、`detected_enforcement_clue=false`；该样本不是检测算法产生的执法线索。
- `EnforcementDetectionNode` 只读取 Mission 启动时冻结的 ENU 或 GCJ-02 候选围栏和规则快照，并选择同坐标系轨迹点。货车限行、速度观测、禁停、滞留和占用均输出 `unverified` 技术事实；空快照、未知车型、无位置或证据失败不会产生完整执法结论。ShowNode 后保存原始帧与检测器输出帧，Platform 复算受管对象哈希后才标记证据完整。

## 原始轨迹线换道识别

`LaneChangeDetectionNode` 在轨迹更新后、RoadMapMatching 前运行，不读取车道几何、`lane_history` 或 AutoLane。它在同一参考系的 ENU 原始轨迹中识别“稳定前进→持续横移→恢复稳定前进”；没有 ENU 时只允许悬停像素轨迹降级判断。普通转弯、源时间倒退、短轨迹和未完成横移不会输出事件；车道编号、线型和压线规则仍是可选的后续解释，不能由轨迹形态推导。

## 核心业务流程

### 0. 视频读取与跳帧

**实现文件**：`nodes/VideoReader.py`

`VideoReader` 从 MP4、RTSP 或摄像头读取原始帧，并按视频时间戳注入遥测数据。为兼顾离线全帧分析和实时预览速度，提供两类抽帧参数：

- `video_reader.skip_secs`：按视频时间间隔抽帧，例如 `0.5` 表示相邻处理帧至少间隔 0.5 秒。
- `video_reader.frame_stride`：按原始帧号抽帧，例如 `3` 表示每 3 帧处理 1 帧；`FrameElement.frame_num` 保留原始帧号，`timestamp` 仍来自视频时间轴。交互式 Mission/Pipeline 默认 `3`，用户可在 Console2 启动前设置 `1–30`；30 FPS 源在 `stride=3` 时约处理 10 FPS。该值经 Mission snapshot 和 Pipeline response 回显后以 `FRAME_STRIDE` 注入检测子进程。批量验收可显式使用其他值，但高 stride 结果不得替代模型精度评估。

### 1. 车辆检测

**实现文件**：`nodes/DetectionNode.py`

**流程**：
1. 从 FrameElement 取出原始帧（BGR numpy 数组）
2. 从同步遥测读取 AGL，经共享三档策略选择 `imgsz=640/960/1280`，再调用 `YOLO.predict`
3. 提取 `detected_conf`、`detected_cls`、`detected_xyxy` 与模型 identity 后送入进程 2
4. 本节点不分配 Track ID；`hover_cruise_v1` 先做背景图像运动估计和 ByteTrack，再做逐帧地理参考

**关键细节**：
- VisDrone 全类别进入检测，原始 `class_id` 保留到下游跟踪与 motor/non_motor 分类。
- 航拍小目标非机动车置信度较低。生产默认启用高度自适应尺寸：最近 5 个有效 AGL 中位数
  `<112m` 使用 640、`112m–157m` 使用 960、`>=157m` 使用 1280；130m 实验归入 960。
  切档使用 5m 滞回并要求连续 5 个处理帧成立，首个有效 AGL 立即选档。遥测缺失保持上一档最多
  2 秒源时间，随后回退 `detection_node.imgsz`（默认 960）。只接受 `altitude_agl` 或兼容的正数
  `height`，不得把绝对海拔当 AGL。
- `DetectionNode` 与 `hover_only_legacy` 的 `DetectionTrackingNodes` 共用
  `AdaptiveImageSizePolicy`；尺寸只改变 YOLO 输入，不参与 ByteTrack、世界投影、道路或 TCC 资格。
- 自适应策略是仓库配置、Platform 启动和原生 MPS 回放的全局默认。固定 `imgsz` 只保留给显式
  `--no-adaptive-imgsz` 诊断，不允许通过 `ADAPTIVE_IMGSZ_ENABLED=false` 静默关闭生产默认。
- `uav_stats.data.recognition_diagnostics` 在源画面坐标中报告合法 YOLO 框、当前输出图像轨迹、
  未关联检测和面积 `<=4096px²` 的小目标分类计数/同帧转化率。该口径用于定位“YOLO 未检出”与
  “已检出但 ByteTrack 尚未输出”，不是人工真值，precision/recall 继续为 `not_evaluated`。
- NMS IOU 阈值 0.7 较高，允许更多重叠框通过
- MPS 推理在初始化时强制 Ultralytics 使用非原地 bbox 裁剪；检测输出通过共享几何边界按行裁剪/校验。NaN/Inf、零/负宽高和字段错位不会进入 ByteTrack，并记录 `detection_diagnostics`；任一非法框会令该帧正式业务降级为 `invalid_detector_geometry`。

**模型**：
- `weights/uav_best.pt` — 自定义无人机视角 YOLO11 模型，检测交通工具类别。
- `weights/yolo11l-visdrone.pt` — VisDrone 类别模型，类别为 `pedestrian/people/bicycle/car/van/truck/tricycle/awning-tricycle/bus/motor`。

**motor/non_motor 分类**：
- 由 `vehicle_classification` 配置驱动，只维护非机动车类别集合。
- 优先按模型返回的类别名匹配 `non_motor_class_names`，类别名缺失时按 `non_motor_class_ids` 兜底。
- 未命中的已知类别默认归类为 `motor`；完全缺失类别名和类别 ID 时保持 `unknown`。
- 由于摩托车和电动车无法稳定区分，`motor/motorcycle/motorbike/e-bike/electric-bike/electric-bicycle/ebike/scooter/electric-scooter` 默认归类为 `non_motor`。
- 当前 VisDrone 默认非机动车 ID 为 `[0, 1, 2, 6, 7, 9]`，覆盖 `pedestrian/people/bicycle/tricycle/awning-tricycle/motor`。
- 活动轨迹不再沿用首帧类别直到结束。`TrackerInfoUpdateNode` 对最近 `rolling_window_frames`（默认 30）帧的业务类别滚动投票，同时保留当前帧类别；正式 TCC 要求当前帧业务类别与投票结果一致且投票置信度不低于 `min_vehicle_class_confidence`（默认 0.8）。原始标签 `motor` 表示 VisDrone 摩托车类别，不等同于业务分类 `motor`。

### 2. 多目标跟踪（ByteTrack）

**实现文件**：`utils_local/image_motion.py`、`nodes/ImageMotionEstimationNode.py`、`nodes/GroundTrajectoryTrackerNode.py`、`nodes/PostTrackingWorldProjectionNode.py`、`byte_tracker/byte_tracker_model.py`

ByteTrack 的当前正式节点位于进程 2：`ImageMotionEstimationNode → GroundTrajectoryTrackerNode`，
严格早于 Homography、ENU 和地图质量处理；世界投影由 `PostTrackingWorldProjectionNode` 在 ID 确定后完成。
旧 `DetectionTrackingNodes` 仅由 `hover_only_legacy` 回滚 profile 使用。跟踪节点输出兼容的
`tracked_xyxy/tracked_cls/tracked_conf/id_list`，因此下游统计节点不需要维护第二套接口。
类别 ID→名称目录在节点生命周期内持久化；ByteTrack 类别切换尚未确认时即使当前检测帧没有旧类别，
也必须输出原类别名，禁止退化为数字字符串并污染按类别诊断。

**算法流程**（每帧执行）：
```
输入：YOLO 检测结果 [bbox, score, class]

Step 1: 按分数分为高分组（> first_track_thresh=0.05）和低分组（> second_track_thresh=0.01）

Step 2: 第一轮关联（高分框）
  - 按真实源时间差预测像素框状态
  - 用排除检测框后的背景 LK/RANSAC camera_motion_warp 把旧框投影到当前相机帧
  - 组合补偿后 IoU、类别软约束和检测置信度
  - 固定 dt 的 Mahalanobis 门控只生成 shadow 诊断，不得过滤生产候选；默认 stride=5 的小目标位移已证明会越过该硬门
  - ByteTrack 接口不接受 H、世界位置、ENU 协方差或地图质量
  - 线性分配（lap.lapjv 算法）

Step 3: 第二轮关联（低分框）
  - 未匹配的高分轨迹 + 低分检测框
  - 复用位姿补偿后的关联代价 + 线性分配
  - 这一步恢复了被遮挡或模糊的目标

Step 4: 处理未确认轨迹
  - 仅存活 1 帧的轨迹与剩余高分框再次匹配
  - 未匹配的标记为 Removed

Step 5: 初始化新轨迹
  - 剩余未匹配的高分检测框初始化为新 STrack
  - 当前实现还要求 `score >= first_track_thresh + second_track_thresh`，因此小目标阈值需联合调低，否则低分电动车/三轮车会有检测框但无法进入最终 tracked 输出。

Step 6: 清理超时轨迹
  - lost 状态默认超过 2 秒的轨迹标记为 Removed，不依赖处理 FPS
  - 源时间间隔超过 0.5 秒或时间倒退时重置图像关联
  - 位姿、当前帧矩阵、地图或遥测质量变化不结束、不丢弃、不拆分仍连续的图像轨迹
  - adaptive `imgsz` 只影响本帧检测分辨率；YOLO 框统一还原到源画面坐标，因此 640/960/1280
    切换不改变 ByteTrack 坐标系。短时漏检在 2 秒窗口内恢复时沿用原 ID，超过窗口才明确完成。

Step 7: 稳定轨迹生命周期与可选能力富化
  - 成熟 ByteTrack 关联立即获得稳定 `track_id`，并保留原始 `association_id`
  - `PostTrackingWorldProjectionNode` 只用视频尺寸、相机参数与同步遥测生成的当前帧矩阵投影接地点；无可信投影时同索引世界点写 `null`
  - `RoadMapMatchingNode` 只填充 Lane ID、Link ID 与匹配质量，不能创建或覆盖 ENU/GCJ-02
  - 轨迹只因关联消失、源时间断点、超时或自然 EOF 结束，并只发布一次完成事件

输出：当前帧的活跃轨迹列表 [STrack]
```

**卡尔曼滤波器**（`byte_tracker/utils/kalman_filter.py`）：
- 8 维状态空间：`[cx, cy, aspect_ratio, height, vx, vy, va, vh]`
- 恒速运动模型：`x(t+1) = x(t) + vx`
- 不确定性权重相对于 bbox 高度动态缩放（DeepSORT 风格）
- `shared_kalman` 类变量实现所有轨迹共享同一滤波器实例
- Kalman 预测继续参与 bbox 状态估计；95% Mahalanobis gate 只在代价副本上统计
  `would_reject_eligible_pair_count/would_strand_track_count`。没有动态 dt 与外部身份真值时禁止作为硬过滤。
- ByteTrack 不维护 ENU 状态。世界位置和速度只由 ID 后的逐点世界事实计算；无有效地理参考时
  成熟像素轨迹仍进入 active/completed 事件和通用车辆计数，ENU/GCJ-02、速度及缺少世界证据的
  TCC 为空。缺路网只关闭 Lane ID、Link ID 与匹配质量。

### 3. 道路分配

**实现文件**：`nodes/TrackerInfoUpdateNode.py` + `utils_local/utils.py:intersects_central_point`

**流程**：
1. 遍历当前帧的所有跟踪 ID
2. 如果 ID 不在 `buffer_tracks` 中，创建新的 TrackElement
3. 如果 ID 已在缓冲区中，更新 `timestamp_last`
4. 如果 `start_road` 尚未确定：
   - 计算 bbox 中心点 `(cx, cy)`
   - 创建 `shapely.geometry.Point(cx, cy)`
   - 遍历所有道路多边形，检查 `Polygon.contains(Point)`
   - 如果匹配，记录 `start_road` 和 `timestamp_init_road`
5. 保留所有生命周期尚未结束的轨迹；只在明确关联终止、源时间断点、关联超时或自然 EOF 时完成

**道路多边形格式**：
```json
{
  "1": [x1, y1, x2, y2, x3, y3, x4, y4],  // 4 个顶点的四边形
  "2": [...],
  ...
}
```
由 `generate_lanes.py` 交互式标注生成，或手动编辑。

### 4. 统计计算

**实现文件**：`nodes/CalcStatisticsNode.py`

**cars_amount（车辆总数）**：
```python
self.cars_buffer.append(len(frame_element.mature_tracks))  # 当前成熟活动目标数
info["cars_amount"] = round(np.mean(self.cars_buffer))  # 滑动窗口平均
```
- 窗口大小：`count_cars_buffer_frames`（默认 25 帧）
- 使用 `deque(maxlen=25)` 自动丢弃旧值
- **为什么用滑动窗口**：单帧检测数量波动大（YOLO 漏检/误检），平均后更稳定

**roads_activity（道路活跃度）**：
```python
for track_id, track_element in mature_tracks.items():
    if track_id 未登记 and 道路存在时间 > min_time_life_track and start_road is not None:
        road_entry_events.append((当前源时间, start_road, track_id))

丢弃 30 秒窗口外的 road_entry_events；registered track_id 保留到 Pipeline 结束，禁止重新登记
for event in road_entry_events:
    roads_activity[event.start_road] += 1

# 转换为 辆/分钟
for key in roads_activity:
    roads_activity[key] /= buffer_analytics  # buffer_analytics = 0.5 分钟
```
- 只登记已成熟、道路存在超过 `min_time_life_track`（3 秒）且有明确起始道路的轨迹；每个 ID 一次
- 除以时间窗口得到"辆/分钟"单位
- `buffer_analytics=0.5` 只定义 30 秒道路入口事件窗口；事件到期会降低流量，但不会删除、完成或降级轨迹
- 约 33 秒预热由 30 秒完整窗口加 3 秒道路存在确认组成，只控制流量何时可输出

### 5. Kafka 消息发送（当前实现）

**实现文件**：`nodes/KafkaProducerNode.py`

**发送频率**：每 `how_often_sec`（默认 1 秒）发送一次

**消息格式**：
```json
{
  "camera_id": "id_1",
  "cars": 12,
  "road_1": 4.2,
  "road_2": 3.8,
  "road_3": null,
  "road_4": 2.1,
  "road_5": 1.5,
  "lane_source": "manual|auto|null",
  "lanes": [
    {
      "lane_id": "auto_1",
      "name": "东→西 直行",
      "direction": "straight",
      "flow_veh_per_min": 4.2,
      "avg_speed_kmh": 22.1,
      "queue_length_m": 45.2,
      "stopped_count": 3,
      "headway_sec": 14.3
    }
  ]
}
```
- `road_N` 为 `null` 当 `timestamp < buffer_analytics_sec`（缓冲区未充满时）
- `cars` 始终发送（不等待缓冲区）
- `lane_source`: `"manual"` (有人工标注) | `"model"` (YOLO分割模型检测) | `"auto"` (自动推断) | `null` (无车道数据)
- `lanes`: 统一格式数组，前端直接读取，无需区分来源

`send_to_kafka` 字段已在 FrameElement 中声明（TD-005 已修复），KafkaProducerNode 设置后由下游节点消费。

#### 5.1 目标消息命名

Kafka 继续承担检测管道到平台之间的异步传输与削峰，但所有无人机平台消息入口必须统一
使用 `uav_` 前缀：

| 业务消息 | 目标 Topic | 目标 `msg_type` 示例 |
|---|---|---|
| 周期态势指标 | `uav_statistics_{camera_id}` | `uav_stats` |
| 完成轨迹 | `uav_track_complete_{camera_id}` | `uav_track_complete` |
| 冲突事件 | `uav_conflicts_{camera_id}` | `uav_conflict` |
| 无人机遥测 | `uav_telemetry_{camera_id}` | `uav_telemetry` |
| 系统指标 | `uav_system_metrics` | `uav_system_metrics` |
| 统一 AI 事件（规划） | `uav_ai_events` | `uav_ai_event` |
| 主平台反馈（规划） | `uav_ai_event_feedback` | `uav_ai_event_feedback` |

当前运行代码只接受表中的 canonical 名称。`statistics_*`、`track_complete_*`、
`conflicts_*`、`telemetry_*` 和 `system_metrics` 仅是历史名称；不得双读、双发、fallback
或增加适配器。

所有带相机维度的 Topic 必须通过统一 builder 以消息类别和显式 `camera_id` 生成，例如
输入 `statistics + camera_id` 选择 `uav_statistics_{camera_id}` 模板。业务代码不得使用
`str.replace()` 或其他字符串替换，从统计 Topic 推导轨迹、冲突或遥测 Topic。

#### 5.2 目标持久化业务规则

平台 Consumer 接收消息后按以下顺序处理：

1. 校验 Topic 与 `msg_type` 均符合 `uav_` 命名规则，并校验消息版本、事件时间、来源标识
   和幂等键；不合格消息进入可观测的失败处理流程，不直接写业务表。
2. 以 PostgreSQL 连接数据库 `road9` 为唯一平台持久化入口；`road9` 是 database 名，
   不能在实现中默认当作 schema 名。
3. 每条消息以 `(source_system, message_id)` 登记长期 canonical 表
   `uav_message_inbox`，保存 payload hash、Topic、partition、offset、处理 status 和事实
   引用。inbox 登记、hash 校验、事实写入与 fact references/status 更新必须在同一事务内
   完成：相同键且 hash 相同按重复消息返回，hash 不同视为冲突并进入审计/死信处理。
   inbox 保留期必须覆盖最大重放窗口，不能在重放仍可能发生时提前清理。
4. 不同路口/路段/车道粒度的交通指标通过 `grain_type`、`grain_key` 统一写入
   `uav_traffic_metrics`：`grain_type` 取 `intersection`、`link`、`lane`，`grain_key`
   分别对应权威 `inter_id`、`link_id`、`lane_id`；不再为不同粒度另建同义指标表。
   系统指标与遥测分别写入 `uav_system_metrics`、`uav_telemetry_metrics`。三者均为
   TimescaleDB hypertable，以业务观测时间为时序主时间，接收时间单独保留用于计算链路延迟。
   监控页读取历史态势时必须同时限定 `inter_id` 与当前 `source_profile_id`，使用类型化指标列
   并按 `granularity` 降采样；转向图直接展示 `direction_flow` 中的直行、左转、右转计数，
   不得用不存在的车型字段补零。监控近期事件同样要求当前 SourceProfile lineage，无法证明
   来源的全局告警不能进入该视频源视图。
5. 完成轨迹的摘要写入普通业务表 `uav_track_events`，轨迹采样点写入 hypertable
   `uav_track_points`；冲突时序事件写入 hypertable `uav_conflict_events`。
6. 统一 AI 事件写入 `uav_ai_events`；可靠投递、每次尝试、主平台反馈和死信分别写入
   `uav_event_outbox`、`uav_event_delivery_attempts`、`uav_event_feedback`、
   `uav_dead_letters`；证据包和证据条目分别写入 `uav_evidence_packages`、
   `uav_evidence_items`。反馈消息仍使用 `uav_ai_event_feedback` Topic/`msg_type`，消息名
   与物理表名不要求相同，但映射必须在契约中固定。
7. 全部事实写入完成后更新 inbox status/fact references，并提交同一 PostgreSQL 事务。
8. Consumer 必须配置 `enable_auto_commit=false`；仅在第 7 步事务提交成功后手动提交 Kafka
   offset。数据库失败时回滚且不提交 offset，等待重放；数据库已提交但 offset 提交前崩溃
   时，重放消息由 `uav_message_inbox` 幂等识别。
9. 事务提交后，再按业务范围向 `uav_intersection:{intersection_id}`、`uav_alerts`、
   `uav_alerts:{intersection_id}`、`uav_system`、`uav_telemetry:{drone_id}` 或
   `uav_calibration` 广播实时消息；告警新增/更新分别使用 `uav_alert_new`、
   `uav_alert_updated`，车道标注任务保留 `uav_lane_annotation_task`。写库失败时不得把
   未持久化数据伪装成已成功处理。
10. 平台自建物理表名统一以 `uav_` 开头。`road9` 内既有共享路网主数据、PostgreSQL
   系统对象及 TimescaleDB 扩展内部对象不归无人机平台所有，不要求重命名；业务记录通过
   `inter_id`、`link_id`、`lane_id` 和路网版本关联它们。

TimescaleDB hypertable 的唯一约束必须包含时间分区列，因此只能作为第二层防重；跨时间、
迟到和重放消息的第一层幂等必须由 `uav_message_inbox` 完成，不能只依赖事实表唯一键。

目标态不再写入 InfluxDB，也不再通过 Telegraf 转换指标；历史查询、聚合和运营页面均从
PostgreSQL/TimescaleDB 读取。分区粒度、压缩、保留期、连续聚合和数据降采样参数需要在
上线容量评估后冻结，不能沿用 InfluxDB 配置直接推定。

#### 5.3 生产发送可靠性与数据覆盖率

- 完成轨迹、冲突、AI 事件和证据引用必须先进入持久化 spool/outbox，再尝试放入内存发送
  队列。内存队列只是吞吐优化，不是可靠性边界；队列满或 Kafka send 失败时记录必须仍在
  持久层，并按稳定 `message_id` 重试，禁止只记日志后丢弃。
- 证据文件可仍由对象/文件存储承载，但其引用、哈希和关联事件进入可靠 outbox；不能出现
  事件已交付而证据引用因队列溢出永久缺失的状态。
- 周期指标若经容量评审明确允许有损，必须在 `uav_system_metrics` 中同时报告期望样本数、
  实际生成/发送/接收数、drop 数和 coverage，使查询方能够识别统计缺口；禁止把缺失窗口
  当作零流量。
- spool/outbox 持久化失败属于链路故障，必须触发健康降级和告警，不能继续返回“发送成功”。

#### 5.4 历史数据时间语义与双写去重规则（历史分析，当前不执行）

新消息分别携带业务时间和接收时间：指标/遥测使用 `observed_at`，事件使用
`occurred_at`，平台另存 `ingested_at`。以下规则仅保存已取消的旧数据迁移风险分析；当前
本机不读取、不校验、不迁移旧 InfluxDB 数据：

1. 按 measurement 和历史写入代码分支转换，不允许一套通用映射覆盖
   `statistics`、`conflict`、`track_complete` 等不同来源。
2. 原始时间和值域判断结果必须随记录保存为 `source_time_raw`、
   `source_time_semantics`、`time_quality`；转换和重建过程必须可追溯。
3. `statistics` 与 `conflict` 的 Influx `time` 可能是写入时刻。只有 payload 中存在可验证
   的帧/事件时间并能与任务窗口对应时，才填充 `observed_at`/`occurred_at`；否则该时间只
   作为 `ingested_at`，业务时间保持未知并退出业务时序聚合。
4. `track_complete` 可能把流相对秒当成 Unix 秒，表现为时间落在 epoch 附近或明显超出
   无人机任务窗口。命中异常规则的轨迹必须隔离，禁止按错误时间写入生产 hypertable。
5. 只有同时具备任务开始时间、流相对秒及可核验视频/帧证据时，才可按
   `task_started_at + stream_relative_seconds` 重建轨迹时间，并标记
   `source_time_semantics=stream_relative`、`time_quality=inferred`；否则保留原始值并维持
   `invalid`/`unknown`，等待人工处置。
6. 数据查询和连续聚合默认只使用 `verified` 或经批准的 `inferred` 业务时间。只有
   `ingested_at` 的记录用于迁移审计和数量对账，不参与趋势、轨迹排序、告警时效或 SLA。
7. 历史统计可能由 Telegraf 与 Platform Consumer 同时写入；两路记录不得简单相加。优先
   使用 source writer、Topic/partition/offset、message ID 去重，缺失这些键时使用经过评审
   的业务指纹并选择一个权威来源；无法可靠判定的样本只进入对账/隔离结果并降低质量标记。

### 6. 模型车道检测（YOLO 分割）

**实现文件**：`nodes/LaneDetectionNode.py`

**目标**：当无人工标注车道数据时，使用 YOLO 分割模型从图像中检测车道标线和路面区域，生成稳定的车道多边形。与基于轨迹聚类的自动推断相比，模型检测的车道基于图像视觉特征，位置固定不随车流变化，统计更稳定可靠。

**优先级链**：`人工标注 (manual) > 模型检测 (model) > 轨迹推断 (auto)`
- 有人工标注（`lane_polygons` 已加载）→ 标记 `lane_source="manual"`，跳过模型
- 无人工标注 → 运行 YOLO 分割模型 → 标记 `lane_source="model"`
- 模型未检测到任何车道 → 回退到 `AutoLaneInferenceNode`（`lane_source="auto"`）

**模型**：`weights/lane_detect.pt` — YOLO 分割模型，类别 `{0: 'lane', 1: 'pavement'}`

**两种检测策略**：
1. **pavement 类（路面区域）**：直接使用分割 mask 作为车道多边形
2. **lane 类（车道标线）**：对 mask 做形态学膨胀（`buffer_pixels=50px`），将细线扩展为车道区域，再提取多边形

**工作模式**：
- `first_frame_only=True`（默认）：仅在首帧运行模型，后续帧复用结果。适合固定摄像头。
- `first_frame_only=False`：每 `detect_interval` 帧运行一次。适合无人机/移动摄像头。

**输出字段**：
- `FrameElement.lane_polygons` — `{lane_id: shapely.Polygon}` 字典，供下游 `LaneAnalysisNode` 使用
- `FrameElement.detected_lane_polygons` — 同上（独立字段，用于可视化区分）
- `FrameElement.lane_source` — `"manual"` | `"model"` | `"auto"` | `None`

**管道位置**：`DirectionFlowNode` → **`LaneDetectionNode`** → `LaneAnalysisNode`

### 7. 自动车道推断

**实现文件**：`nodes/AutoLaneInferenceNode.py` + `utils_local/auto_lane_inference.py`

**目标**：完全移除对人工标注线的依赖，从车辆轨迹数据中自动推断车道中心线和交通指标。

**向下兼容**：如果存在车道标注数据（`lane_polygons`）或模型已检测到车道（`lane_source` 为 `"manual"` 或 `"model"`），`AutoLaneInferenceNode` 自动跳过。仅在无任何车道数据时才启用自动推断。

**算法步骤**：

1. **收集已完成轨迹**：从 `completed_tracks` 中收集轨迹点序列、方向类别、车速等，存入滚动缓冲区（默认 3 分钟窗口）

2. **方向分桶**：按 `turn_behavior` 将轨迹分为 直行/左转/右转/掉头 四个桶

3. **空间聚类**：在每个桶内，使用层次聚类（scipy `fcluster`），以入口点和出口点的最大距离为距离度量，将空间邻近的轨迹归为同一车道

4. **中心线拟合**：对每个聚类内的所有轨迹重采样到等距点，取均值生成平滑中心线

5. **自动标签**：根据入口朝向角度自动转换为中文方位词（东/南/西/北），生成如 "东→西 直行" 的标签

6. **活跃轨迹匹配**：将当前帧的活跃跟踪匹配到最近的推断车道（基于 bbox 中心到中心线的最小距离）

7. **实时指标计算**：
   - **count**：当前车道内的活跃车辆数
   - **avg_speed_kmh**：平均车速
   - **stopped_count / queue_length_m**：排队车辆数和排队长度
   - **flow_per_min**：滑动窗口内的完成轨迹数（辆/分钟）
   - **avg_headway_sec**：连续完成轨迹之间的时间间隔（车头时距）

**聚类参数**（可通过 `configs/app_config.yaml` 的 `auto_lane` 部分调整）：
- `window_sec=180`：轨迹缓冲窗口
- `min_tracks_per_lane=3`：最少轨迹数（低于则不成簇）
- `entry_exit_threshold_px=120`：聚类距离阈值（像素）
- `recluster_interval_sec=5`：重新聚类间隔（避免每帧都聚类）

**输出**：`FrameElement.inferred_lanes` — `{lane_id: InferredLane}` 字典

### 8. 可视化渲染

**实现文件**：`nodes/ShowNode.py`（使用 supervision 库优化展示效果）

**渲染内容**：
1. 检测框或跟踪框（取决于 `show_only_yolo_detections` 配置）— 使用 `sv.BoxAnnotator` / `sv.RoundBoxAnnotator`
2. 跟踪 ID 标签 + 车速（km/h）— 使用 `sv.LabelAnnotator`（带圆角彩色背景）；显式能力契约下仅 `geo_analytics_eligible=true` 显示速度
3. 轨迹尾迹 — 成熟像素轨迹与未成熟候选都使用显式的当前帧图像坐标；成熟轨迹为类别色实线，无道路业务资格时标 `P`，未成熟候选为琥珀色细虚线并标 `C`。`trajectory_px` 与 ENU 世界事实保留，`trajectory_display_px` 只供渲染（均受 `show_trace_trails` 控制）
4. 道路多边形轮廓 + 可选透明遮罩（`sv.MaskAnnotator`）
5. 道路编号（在区域中心）
6. FPS 计数器
7. 方向流量统计叠加（S:/L:/R:/U: + Q:）
8. 车道多边形叠加（带标签背景）
9. 自动推断车道中心线 + 统计面板（入口/出口标记 + 方向箭头 + 各车道指标）

**MJPEG 输出清晰度**：
- `FlaskServerVideoNode` 默认输出 `[1280, 720]`，避免 4K 航拍画面被压缩到 800px 宽后目标和标签不可读。
- JPEG 编码质量默认 `92`，标签框线和文字按 720p 输出加粗。
- Pipeline 启动或外部进程登记时必须返回浏览器可达的 `video_stream_url`；实时监控屏和无人机回放屏共用该地址直连检测器，不经 Vite/Platform 转发视频字节。

**轨迹可视化过滤**：
- `ShowNode` 在绘制前会裁剪 bbox 到画面范围，并过滤 NaN/Inf、完全越界、面积过小的框，避免异常 Kalman 预测框被画到左上角。
- `trajectory_px` 保存每个源帧中的车辆底边接触点，`trajectory_enu_m/trajectory_gcj02` 保存 ByteTrack 后由同一源帧 H 得到的世界事实；`trajectory_bbox_center_px` 单独保留 bbox 中心。检测画面的 `trajectory_display_px` 使用 bbox 中心并由背景视觉 `camera_motion_warp` 将旧显示点递推到当前帧，避免固定底边在横向/斜向车辆上表现为车身侧边；ShowNode 的 legacy 回退同样使用 `TrackElement.trajectory_points` 中心点。显示锚点与业务投影接地点必须保持分离，ShowNode 不使用当前 H 反投影历史。
- 正式和候选尾迹最多绘制最近30点；空值、NaN/Inf、越界点和不足两点的历史不产生连线。小于 `max(4px, 画面对角线×0.1%)` 的往返抖动只在绘制副本中简化；单段跳变超过 `max(60px, 画面对角线×4%)` 或当前尾迹累计超过 `max(80px, 画面对角线×8%)` 时截断。原始图像/世界坐标不被平滑或改写。
- 候选框和尾迹固定为琥珀虚线；每目标使用深色半透明底、琥珀描边的紧凑 `#ID class C` 标签，画面右上角统一解释 `AMBER DASHED = CANDIDATE / NO STATS-TCC`。标签字号、边框、尾迹线宽和虚线节距按4K源到1280×720交付视口比例缩放。候选可在 `buffer_tracks` 中保留图像生命周期，但必须保持 `trajectory_output_eligible=false`，不得参与速度、车道、流量、TCC 和事件投递；成熟像素轨迹即使 `road_analytics_eligible=false` 也必须继续显示，其 `P` 只表示当前无道路业务资格。
- 正式 TCC 帧进入独立的聚焦渲染路径：先按当前事件/余辉中的 association ID 筛出冲突双方，再绘制双方检测框、标签和各自历史轨迹；所有非 TCC 目标的框、标签、候选/正式轨迹，以及道路、车道、FPS、方向和统计叠加均不绘制。双方当前轨迹端点分别以虚线连接到事件预测 ENU 冲突点反投影后的像素位置，虚线必须继承各自检测框和历史轨迹的配色，既表达“预测轨迹”而非已发生轨迹，也保持对象身份连续；冲突点绘制红黄爆点图形（等价于 💥）。TTC 徽章在爆点周围动态选位，优先避开冲突双方检测框、标签、历史轨迹与预测轨迹，不得固定覆盖关键证据。warning 使用高对比纯红，critical 使用深红/亮红组合，不再以橙色表达正式告警。
- 上述规则默认只影响后续 `ShowNode` 检测器帧。确需重建既有事件时，必须先以相同 SourceProfile、offset、轨迹对和 TCC 数值重放，并证明新旧 `conflict_original_frame` SHA-256 完全一致；只允许换版该事件的派生 `conflict_detector_frame`，原始帧、事件 ID 和业务事实不变，EvidencePackage revision/manifest 必须同步更新。不得用相近帧或其他事件图片替换。
- 显式四级能力契约下，跟踪模式显示所有成熟像素轨迹，不用道路 ROI 过滤图像身份；道路 ROI 只控制 Lane/Link 与路网研判。旧帧没有 `trajectory_association_ids` 时才保留历史道路 ROI 显示过滤，避免改变 legacy 兼容路径。
- 当未配置道路标注文件时，`roads_info={}`，可视化保留有效跟踪框，但道路分配、道路流量统计和人工道路 ROI 过滤不可用；自动推断车道仍可绘制中心线/箭头，但不绘制左上角车道统计黑底面板，避免无道路模式下的 overlay 堆积。
10. 统计面板（独立黑色窗口，拼接在主帧右侧）

**颜色逻辑**（通过 `ColorPalette` + `ColorLookup` 管理）：
- 默认 `show_class_different_colors=True`：按目标类别固定着色，`pedestrian/people`、`bicycle`、`car`、`van`、`truck`、`tricycle`、`awning-tricycle`、`bus`、`motor/motorcycle` 使用不同颜色；框、标签背景、轨迹尾迹保持同色。
- 如果关闭类别色且 `show_track_id_different_colors=True`：使用 `sv.ColorPalette.DEFAULT`（21色循环）+ `ColorLookup.TRACK`，按 tracker_id 自动着色
- 如果关闭类别色和 track id 色：构建自定义 `ColorPalette`（从 `colors_roads` BGR→RGB 转换）+ `np.ndarray` color_idx 数组，按 `start_road` 道路颜色着色
- 如果车辆尚未分配到道路：使用默认道路颜色索引显示，不再额外绘制黑色框

**代码结构**：
- `_draw_detections()` — 纯检测模式
- `_draw_tracked()` — 跟踪模式（圆角边框 + 标签 + 轨迹）
- `_draw_roads()` — 道路多边形（边框 + 遮罩 + 编号）
- `_draw_fps()` — FPS 信息
- `_draw_direction_overlay()` — 方向流量统计
- `_draw_lane_polygons()` — 车道多边形
- `_draw_inferred_lanes()` — 自动推断车道中心线 + 统计
- `_draw_stats_panel()` — 统计信息面板
- `_build_detections()` — 从列表构建 `sv.Detections` 对象
- `_configure_tracking_colors()` — 配置颜色方案
- `_class_color_indices()` — 将类别名归一化为稳定调色板索引

### 9. 机非冲突 near-miss 预测

**实现文件**：`nodes/ConflictDetectionNode.py`

冲突检测默认启用，但要求存在有效单应性矩阵；无米级世界坐标时自动跳过，避免像素距离误报。节点只比较 `motor` 与 `non_motor` 轨迹，两个机动车或两个非机动车不会生成机非冲突。

冲突不再等同于“未来轨迹几何交汇”。节点先使用双方世界坐标运动趋势，在 `0-5s` 预测窗口内生成候选交汇，再通过专项场景和 near-miss 证据过滤误报。有足够历史轨迹时先剔除超过 `max_segment_speed_ms` 的异常世界段；连续两次以上同向转弯才采用末段方向，近直行或仅末段偏折则采用分段速度中位方向，速度大小沿用 `SpeedEstimationNode` 的米/秒估计。历史不足时才回退到 `track.velocity_ms`。这既保留真实转弯召回，也阻止单帧投影跳变把同向车制造成垂直交叉。

```
motor_future(t) = motor_pos + motor_velocity * t
non_motor_future(t) = non_motor_pos + non_motor_velocity * t
d(t) = |motor_future(t) - non_motor_future(t)|
```

候选交汇：

在进入机非配对前，双方还必须通过活动轨迹类别与视觉可复核性门禁：当前检测帧映射出的业务类别与滚动投票结果一致，且双方投票置信度均达到配置门槛；双方必须在当前采样帧被观测且检测框完整处于画面内；跨类别框的交集占较小框比例达到 `max_cross_class_bbox_containment`（默认 0.8）时，按同一物体上的重复/嵌套检测拒绝。普通 `general_crossing` 还要求双方稳健世界方向置信度不低于 0.6、冲突夹角不小于 60°；低夹角汇入/超车不再借速度差和短时减速升级为横向 TCC。失败分别计入 `class_unstable`、`participant_not_currently_observed`、`participant_not_fully_visible`、`nested_cross_class_detection`、`heading_unreliable` 或 `general_crossing_angle_too_shallow`。

1. 路径交叉点：两条恒速预测轨迹在未来窗口内存在空间交点，双方到达该交点的时间差不超过 `arrival_time_tolerance_sec`（默认 `1.0s`），且在双方到达交点这段时间内连续同刻中心距必须进入 `same_time_collision_radius_m`（默认 `0.8m`）共同冲突区。这是默认业务口径，要求既有明确冲突点，也有同一时空占用概率；只有数学射线交点但同刻距离仍偏大的轨迹会被过滤。
2. 同刻 CPA 扩展：`enable_same_time_cpa` 默认关闭，避免只因中心点擦肩距离为 0.9m~1.7m 就判成相撞。显式开启后，对双方相对运动求最近接近点（CPA），只有最近距离进入 `same_time_collision_radius_m`（默认 `0.8m`）才作为 TTC 候选；`collision_radius_m` 不再直接用于同刻触发。CPA 候选中的 `pet_sec=0` 只表示同一预测时刻测距，不作为 PET 侵占证据。
3. 冲突角过滤：只保留 `30°~150°` 的横向/斜向交叉冲突，过滤同向并行、追尾类和近似正面对向场景。

XQH 实拍复验补充一条严格高夹角分支：标准冲突角仍为 `30°~150°`；仅当
`enable_high_angle_path_intersection=true` 时，`150°~170°` 候选才继续判定，而且必须同时满足
路径交点、`TTC <= critical_horizon_sec`、`PET <= hard_pet_sec`、急减速/急转/停车让行之一，以及
`suspected_unprotected_left_turn` 的可观测左转弧线。近对向直行即使数学射线相交也以
`high_angle_scene_ambiguous` 拒绝，避免把视觉上不明确的对向通行升格为正式 TCC；CPA 不参与该分支。

前端业务回放只展示 canonical `prediction_type=path_intersection` 且 `distance_m` 近似
`0.0` 的事件；缺少 canonical 类型或使用旧 Kafka/WebSocket shape 的消息直接拒绝，不恢复
历史兼容。这样避免旧 0.9m/1.3m/1.7m CPA 擦肩事件或畸形 path 事件进入冲突列表。

专项场景：

- `suspected_right_turn_mv_nmv`：机动车历史轨迹呈右转，非机动车近似直行。
- `suspected_unprotected_left_turn`：机动车历史轨迹呈左转，非机动车近似直行。

机动车转弯不仅要求首尾 heading 差超过 `turn_angle_threshold_deg`（默认 `45°`），还要求转弯前后两段投影位移都不小于 `min_turn_leg_m`（默认 `2.0m`），避免短窗口抖动、小折线或近直行轨迹被误分为右转/左转。自动模型只产生候选；正式研判必须固定 `lane_verified` 地图并由 `RoadMapMatchingNode` 给出车道、Link、流向和置信度。

near-miss 证据：

- `hard_ttc_sec`（默认 `1.5s`）以内视为极危险 TTC，可直接触发 `hard_ttc_or_pet`。
- `hard_pet_sec`（默认 `1.0s`）以内只表示极近 PET 抢行强度，需叠加至少一种避险行为证据才触发事件，避免仅凭数学路径交点把“近距离错位经过”报成 near-miss。
- 普通 TTC/PET 风险同样必须叠加至少一种避险行为证据：`hard_deceleration`（默认最大减速度 `<= -3.0m/s²`）、`hard_steering`（非机动车短窗口 heading 突变；机动车正常右/左转不计作避险急转向）、`stop_or_yield`（从移动降到低速停止/让行）。

`ttc_sec` 表示预测冲突时间；`pet_sec` 表示双方到达冲突点的时间差近似值；路径交叉点场景下同时输出 `motor_arrival_ttc_sec` / `non_motor_arrival_ttc_sec`、`arrival_time_delta_sec` 与 `min_same_time_distance_m`。事件还固化双方 ENU 速度、方向置信度、投影质量、运动段和算法版本。急减速、急转向和停车让行是同一短窗口内的相关行为证据，风险分只计其中最强一项。`motor_id` / `non_motor_id` 轨迹对同级别事件不重复上报，但允许从 `warning` 升级为 `critical` 再次上报；直到任一轨迹从 `buffer_tracks` 清理后释放状态。

冲突事件不在 `KafkaProducerNode` 阶段生成图片。该节点只冻结待发布信封；显示进程保留 `ShowNode` 就地绘制前的原始帧，再以 `ShowNode.frame_result` 作为唯一检测器 TCC 画面，交给 `TccEvidencePublisherNode` 写盘后发布。后者必须复用 `KafkaProducerNode._topics_for_profile()`，live 发布 canonical conflict，Replay V2 只发布 `uav_replay_v2_conflicts_{source_key}`；不得按 camera id 另行推导 Topic。`utils_local/event_evidence.py` 严禁重绘目标框、类别、轨迹 ID 或冲突标记，也不缩放新证据；`conflict_detector_frame` 必须与检测器原有 `conflict_*.jpg` 使用同一个真实 `frame_result`。两图以 SHA-256 内容地址原子写入检测任务继承的 `SURVEY_STORAGE_DIR`，事件只发布相对存储键、哈希、大小和尺寸。Platform 完整校验两项后登记证据包并由检测图回指原图；写入或校验失败时冲突事实仍入库，但必须标记 `evidence_status=incomplete` 且不伪造引用。

Console2 对新事件展示 `conflict_original_frame`“原始画面”和 `conflict_detector_frame`“检测器输出的 TCC 画面帧”，两项均通过鉴权内容接口读取并支持全屏。历史事件已有的 `conflict_trajectory_reconstruction` 或单项 `conflict_keyframe` 保持可读，不迁移、不删除，也不会为新事件继续生成。

管理员可从事件详情执行“事件测绘”。Platform 优先复用当前事件的
`conflict_original_frame`，历史事件兼容 `conflict_keyframe`；原 JPEG 只新增指向同一内容地址的
测绘证据引用，并通过 `derived_from_id` 保留事件来源。服务端按事件的 `source_profile_id`、证据
帧时间和已登记遥测同步参数重建像素→ENU 变换与单帧 BEV；仅在哈希、遥测和米制变换均可用
时创建 `source=event` 的 `measuring` 任务并跳转量算。该路径是既有事件证据的事后复核，不发起
新飞行或伪造常规采集前置核验，任务 `precheck.mode=event_evidence_reuse` 且质量保持
`unverified`。同一事件和幂等键重复操作复用原任务。

节点每帧同时写入 `FrameElement.tcc_diagnostics`，记录检测开关、单应性有效性、motor/non_motor 输入数、双方合格轨迹数、候选配对、预测候选、证据通过、去重、正式路径交点事件和实验事件数量。高夹角分支另计 `high_angle_candidates/emitted/rejected`，并在 `rejection_reasons` 中保留角度、路径、TTC/PET、避险行为和场景拒绝原因。诊断状态区分 `disabled`、`missing_calibration`、`no_eligible_candidates`、`no_prediction_candidates`、`no_evidence`、`deduplicated` 与 `events_emitted`。该漏斗随 `uav_stats.data.tcc_diagnostics` 发布，用于解释合法零检出；它只描述检测过程，不替代事件事实或召回率真值。

## 事故测绘业务闭环（S3）

1. 任务先完成任务上下文、作业授权、现场指挥、设备和存储五项前置核验；缺项进入 `precheck_failed`，不能开始采集。
2. 已登记 SourceProfile 的 MP4 与 DJI `.srt` / DJI Cloud JSON `.json/.txt` 不写入证据卷，而以 `server_asset` allowlist 相对键、SHA-256、字节数和 size/mtime/ctime 快速指纹形成不可变引用；派生关键帧/BEV/报告使用 `managed` 内容寻址对象。指纹未变化时快速确认，指纹变化时必须重新计算完整 SHA-256；绝对路径、路径穿越、allowlist 外文件、缺失或哈希变化均阻止可信处理。
3. `SurveyWorker` 从 `uav_capture_ingestion_jobs` 取出任务，按来源记录的遥测类型、时间偏移和容忍窗口提取 6 个关键帧，生成原始帧/BEV、遥测覆盖和清晰度/曝光观测；失败按可配置次数重试并保留错误。已知遥测缺口必须保留 `degraded`，不能用插值伪装连续。已持久化事件的“事件测绘”属于独立的证据复用入口：不重跑整段视频，也不创建采集 job，而是以事件原始关键帧和同源同步遥测生成一个 selected 单帧 batch。
4. 用户选择可用批次后进入量算。浏览器只提交图像像素几何，服务端使用该帧变换计算 ENU 米制点、长度、折线长度、面积和周长，并把每次修订保存为版本链。服务端同时只读下发 BEV→ENU 变换，画布在鼠标移动时把当前预览边换算为米并贴在线段中点；面积形成三个以上顶点后同步计算预览面积并显示在多边形视觉中心。已保存折线、面积和对象的每条边使用持久化 `metric_geometry` 标长，已保存面积的中心值同样以该服务端米制几何为准。边长和面积采用无色块底框的描边文字，避免遮挡现场影像；浏览器计算值不替代服务端成果。
5. 提交复核至少需要一项带 metric geometry 的当前量算；复核可通过或带原因退回“补拍/修订量算”。技术复核通过不等于法定事故认定。
6. 报告生成前重新计算全部引用材料的 SHA-256 和大小；按量算关联帧生成带几何与逐边长度的标注 JPEG，将其作为派生证据嵌入 PDF，并随 canonical JSON、GeoJSON 与 manifest hash 输出。历史任务优先展示固化标注图；旧报告可由不可变 BEV 和版本化量算记录只读重绘，不回写旧版本。重复请求用 `Idempotency-Key` 返回同一业务结果。
7. 报告只有在 `survey_quality` 规则已批准且配置主平台 URL 后才创建 `survey_result` 事件和 outbox；worker 记录每次 HTTP 尝试，超过上限进入 dead letter。当前未冻结阈值保持 `unverified`，不得伪造“质量通过”或成功回执。
8. 场景标注只能关联已持久化关键帧，车辆、痕迹、散落物和其他对象的创建/修改/删除保留 revision 与统一审计；渠化车道标注从真实关键帧显式创建任务，发布后形成不可变 `lane_verified` 地图。手动Mission固定视频与配对遥测，并可选冻结Runtime Road Map Bundle。未绑定路网仍必须按当前帧矩阵和遥测质量输出世界坐标、速度、方向和TCC；只有Lane ID、Link ID与匹配质量不可用。
9. 冲突节点实际产出事件时才保存研判关键帧并附到统一证据包；当前素材没有真实事件时应保存“未检出事件”事实，禁止为了验收制造冲突。

## 统计数据的完整生命周期

### 当前实现

```
帧 N 进入 VideoReader
  → 原始帧 + 道路坐标
帧 N 进入 DetectionNode
  → YOLO 检测到 15 辆车，只写 detected_* 字段
帧 N 进入 ImageMotionEstimationNode → GroundTrajectoryTrackerNode
  → 背景视觉运动补偿 → ByteTrack 分配图像 association ID [1,2,3,...,15]
帧 N 进入 Homography/MotionCompensation → FlightGeoReference → PostTrackingWorldProjection
  → ID 后逐点世界投影与质量门禁 → 分配正式业务 track ID
帧 N 进入 TrackerInfoUpdateNode
  → buffer_tracks 新增 ID 16,17
  → ID 3 首次进入道路 2 的多边形 → start_road=2
  → 新关联首次出现即进入 active/mature 目标；candidate 仅保留旧消息兼容；统计窗口不清理轨迹
帧 N 进入 LaneDetectionNode
  → 无人工标注 → YOLO 分割模型检测车道标线 → 膨胀为车道多边形
  → lane_source="model", lane_polygons={lane_1: Polygon, ...}
帧 N 进入 LaneAnalysisNode
  → lane_polygons 存在 → 车辆分配到车道 → 计算车道级流量/排队/车头时距
帧 N 进入 CalcStatisticsNode
  → cars_amount = mature_tracks 的平滑活动数量
  → 每个成熟 ID 在道路存在 3 秒后只登记一次入口事件
  → roads_activity = 最近 30 秒入口事件数 / 0.5min
帧 N 进入 AutoLaneInferenceNode
  → lane_source="model" → 跳过（模型检测优先于轨迹推断）
帧 N 进入 KafkaProducerNode
  → 统计/轨迹直接发布；TCC 只冻结待发布 canonical 信封
帧 N 进入 ShowNode
  → 绘制所有框 + 多边形 + 统计面板
  → frame_result 写入 FrameElement
帧 N 进入 VideoSaverNode / TccEvidencePublisherNode / FlaskServerVideoNode
  → 保留原有 conflict_*.jpg，原图 + 实际 frame_result 内容寻址后发布 TCC，再推流
```

当前生命周期直接进入 canonical Kafka 与 `road9`；Telegraf、InfluxDB、Grafana 已从运行态
退役，仅在历史文档中保留背景。

### 目标持久化生命周期

```text
帧/轨迹/冲突在检测管道形成业务结果
  → KafkaProducerNode 发布 uav_* Topic 和 uav_* msg_type
  → Platform Consumer 校验 schema_version / occurred_at / source_event_id / idempotency_key
  → 关联 road9 中的路口、路段、车道权威 ID 与 road_data_version
  → 在同一事务登记 uav_message_inbox 并写入 database=road9 内的 uav_* 事实表
      ├── 时序：uav_traffic_metrics / uav_system_metrics / uav_telemetry_metrics /
      │         uav_track_points / uav_conflict_events
      └── 业务：uav_track_events / uav_ai_events / uav_event_outbox / ...
  → PostgreSQL 事务提交成功后手动提交 Kafka offset
  → 广播 uav_* WebSocket channel
  → Console2 展示实时状态，并通过 REST 查询 TimescaleDB 历史与聚合数据
```

Console2 实时监测的 BEV 采用“最近 5 分钟或至少 150 条”的混合展示窗口，不改变 Kafka 或
`road9` 的完整轨迹事实。当前活动轨迹和质量门禁下的候选轨迹始终保留；本次 Pipeline 会话中
最近 5 分钟到达浏览器的完成轨迹全部保留，即使总数超过 150 条。如果以上轨迹不足 150 条，
再由更早的最新完成轨迹补足。该窗口用于同时观察高流量实时目标和近期尾迹，不得解释为视频
同帧同步，也不得用于替代持久化历史查询。

业务失败语义：

- 重复消息以业务幂等键去重，不重复累计流量、不重复生成告警或交付记录。
- `uav_stats` 的排队长度、拥堵指数、车道匹配率和平均速度允许为 `null`，表示当前帧无正式
  测量；告警规则必须跳过该指标，不得把空值强制解释为零或触发比较异常。
- 实时统计完成持久化并广播后，告警评估属于旁路副作用。单条规则异常必须记录 warning 并
  继续完成 inbox dispatch 与 Kafka offset 提交，禁止反复 seek 同一记录而阻断后续实时轨迹。
- 已绑定 `complete` Runtime Road Map Bundle 的 Pipeline 已具备发布态 `lane_verified` 地图，
  `uav_stats` 不得在每个悬停采样中重复携带 base64 车道标注图。该约束避免实时统计随轨迹增长
  超过 Kafka 请求大小；活动/候选目标仍全部投递，完成轨迹继续通过独立 Topic 保存完整事实。
- Platform 管理的动态检测器使用“本次 Platform 启动 epoch 秒 + 进程内递增量”作为运行时
  `camera_id`，从而为恢复后的 Mission 分配新 canonical Topic。视频端口仍独立从 8101 递增；
  SourceProfile、Mission、Pipeline 和路口 ID 才是业务谱系，运行时相机号不得被解释为物理档案 ID。
- 候选实时投放使用显式预览契约：全部候选目标均保留，像素、ENU、GCJ-02、时间和帧号只携带
  对齐的最近 30 点；逐点质量谱系等内部历史不进入周期 `uav_stats`。完整正式事实仍由完成轨迹
  Topic 保存，候选预览字段不得升级为正式统计或 TCC 输入。
- 数据库暂时不可用时，由 Consumer 重试或进入失败处理队列；恢复后按原事件时间补写，
  不得以接收恢复时间替代业务观测时间。
- 路网映射缺失时保留原始本地标识并标记 `unmapped`，不得伪造 `inter_id`、`link_id`、
  `lane_id`；后续补映射不得无审计地改写历史版本。
- PostgreSQL/TimescaleDB 是当前唯一统计与事件查询源；运行时禁止重新挂载、影子写入或
  对账旧 InfluxDB/Grafana/Telegraf 链路。
### S9 视频目录识别

- 无人机页的「识别数据源」递归扫描 `UAV_LOCAL_ASSET_ROOTS` 下的 MP4。配对同目录或其 `srt`、`telemetry` 子目录中的同名 DJI SRT 或 JSON/TXT；目录仅有一个视频时，也支持同目录 `telemetry.srt`。同名 SRT 优先，无法唯一配对时登记为待处理。
- 使用现有路口项目、RoadContext 的路口名称和中心点，以及无人机档案的已登记路口 ID。位置匹配沿用悬停识别和 WGS84→GCJ-02 转换；文件名或目录名可识别唯一已知路口，和高置信度悬停结果冲突时保持待确认。
- 可用来源加入关联路口的回放无人机，必要时创建回放档案。无法读取视频、遥测缺失或无效、路口未确定时保留禁用的来源记录，补齐后可再次扫描。自动配对按零遥测时间偏移登记，适用于已同步的素材。路口归属用于回放选择，不代表渠化标定或车道配准已完成。

### S9 Mission 与 Pipeline 终态同步

- Mission 与 Pipeline 是两个状态机：PipelineManager 负责识别子进程 `running/stopped/error`，MissionOrchestrator 在 5 秒调度 tick 中持久化业务终态。
- 本地视频自然 EOF 必须先由三进程管道完整级联 `VideoEndBreakElement` 并以零退出码结束，随后 Mission 写 `completed/source_eof`；不得仅因时间窗口结束而伪造 EOF。
- 非零退出写 `failed/pipeline_error` 并保存脱敏错误尾部；运行窗口内找不到运行时写 `failed/pipeline_runtime_missing`。Pipeline 期望状态同步为 `stopped`，观察状态保留真实 `stopped/error`。
- 平台重启处于有效窗口时优先按持久化 Mission 恢复新 Pipeline；恢复流程不把旧进程句柄当业务真源。

### 真实事件与展示口径（2026-07-16）

- 持续拥堵只在拥堵指数连续 30 个发布样本超过 4.0 时生成事件，证据快照与触发样本同时定格。
- 完整性以 `expected_samples / actual_samples / dropped_samples / coverage_ratio / drop_reason` 表达；低覆盖数据保留事实但必须降质，不得伪装为完整时段。
- 事件中心不把告警、冲突、拥堵、质量下降和测绘成果压成同一指标；每类事件保留各自的规则、质量和证据。
- 冲突检测输出在人工复核前只是“待复核冲突候选”，不得用“真实事件”标题提前宣告真实性。`review_status=confirmed` 才展示“已确认机非冲突”，`rejected` 展示“已驳回冲突候选”；只读 Replay V2 事实展示为“只读冲突候选”，历史检测器复现展示为“历史检测口径复现 · 冲突候选”。质量状态与人工复核状态相互独立，`unverified` 不因标题或页面展示升级。
- “冲突事件频发”属于一分钟聚合告警。历史告警未直接保存子事件 ID 时，只允许用告警业务时间前 60 秒内的 `uav_replay_v2_message_inbox.received_at + fact_refs` 恢复同路口子冲突，并按 inbox 顺序投影其受管证据；禁止按 JPEG 文件名、近似 TTC 或其他时刻事件猜测关联。早期 Replay V2 事实若没有源帧、轨迹对、可靠源时间且原消息已过保留期，必须显式标记 `historical_managed_evidence_unavailable`，不得拿其他事件图片冒充。
- 旧检测器图片只有在反查到同一源视频帧，并用对应 Git commit、模型、stride、遥测和历史冲突配置实际重跑复现后，才可恢复为 `historical_detector_output`。恢复事实必须保留源帧、旧/复现图 SHA-256、像素匹配指标、历史算法版本和 `reconstructed` 时间质量；跟踪 ID 只属于单次运行，跨运行变化不能伪装成同一身份。当前口径在同帧未触发时必须明确披露，历史事实不得进入当前口径效果统计。
- 事件中心按 media kind 展示证据：冲突帧和 `survey_report_annotated_image` 才进入图片预览；PDF、JSON、GeoJSON 作为可鉴权附件打开，不能送入 `<img>` 解码。
- 事件中心页面和 REST 查询只返回业务时间倒序的最近 150 条，且始终是只读路径；质量下降事件的物化是显式维护作业，不得在 `GET /events` 内扫描遥测或写入事件。告警/测绘同步与技术复核可写入各自的明确工作流。清理前必须先按 `uav_ai_events + uav_conflict_events` 合并计数；总量不超过 150 时不得删除。
- 事件中心的路口、SourceProfile 与 Mission 条件必须在数据库分页前应用，避免较早回放事件被全局新事件截断；实时冲突的 `source_message_id` 可作为查询入口，但复核始终写入解析后的持久 `ConflictEvent.id`。监测页图片证据必须可打开原图，不把缩略图当作完整复核视图。
- 当真实检测没有产生冲突时，轨迹研判显示 0 和真实空态，禁止为展示向正式 `road9` 注入伪冲突。

### 历史轨迹流向研判（2026-07-21）

完成轨迹首先保留 YOLO 原始 `class_id/name/model_id/class_mapping_version`，再独立形成
`motor/non_motor/unknown` 业务车型；原始类别用于模型核查和来源追溯，业务车型用于交通业务
研判，二者不得互相覆盖。

流向主键按证据强度降级：

1. 同时存在入口和出口道路：`entry:{start_road_id}|exit:{exit_road_id}`；
2. 缺少已验证车道匹配时只允许在测试质量辅助视图显示 ENU 方位候选，不产生正式统计；
3. 只有入口道路和转向：`entry:{start_road_id}|turn:{turn_behavior}`；
4. 只有转向：`turn:{turn_behavior}`；没有足够证据时进入 `unmapped`。

Replay V2 的 sealed journey 同样必须保留上述物理方向语义。若封存事件没有正式
`movement_key`，但 journey 存在 ENU 点列，则以首个有效点相对路口中心的象限作为进口、以末个
有效点象限作为出口；首尾仍在同一象限时，可结合已冻结的 `straight/left_turn/right_turn/u_turn`
推断出口，生成 `approach:{cardinal}|exit:{cardinal}` 和“东进口 → 西出口”类中文标签，来源固定标记
为 `trajectory_quadrant_inferred`。只有 ENU 与进口均不可判定时才退化为“直行（进口未知）”等
`turn:*` 分组。该结果用于测试质量的 Mission 复盘和筛选，不冒充 `lane_verified` 正式路网流向。

“流向排名”优先展示完整且可解释的流向，不简单按全表车辆数让 `unknown` 组占据榜首；同一
证据等级内再按车辆数、冲突数排序。车辆数按 lineage 去重后的 canonical 完成轨迹计数，业务车型、
YOLO、转向和质量筛选在去重后应用；速度只聚合非空有效值。冲突只在
SourceProfile、Mission、Pipeline 的可用 lineage 与 Track ID 同时匹配时归因；同一 lineage 的
重复完成记录只保留结束时间最新的一条。无法安全归因的事件只进入
`unattributed_conflicts`，不均摊到任一流向。

地图展示当前时间片与轨迹生命期相交的 GCJ-02 片段，计算仍使用对应 ENU 轨迹。时间片恰好只有一个采样点时补相邻点，
没有采样点但生命期相交时取离时间片中点最近的相邻段，以保持方向可读；缺锚点或少于两个 GCJ-02
坐标点的轨迹不画线，但仍计入总量和质量摘要。历史记录只有 YOLO ID 时，页面显示“名称未知”，
禁止加载当前模型字典进行猜填。

### GCJ-02 两阶段重建运行规则（2026-07-21）

第一阶段从 YCX 只读按需取得 Link 和 Lane 候选，按每个 SourceProfile 的正拍画面建立独立
pixel→ENU 配准；Lane 候选只有在影像残差、拓扑、方向、停止线、自交和重叠门禁全部通过后
才能进入不可变 `lane_verified` 地图。本地稳定车道键是运行时主键，YCX geomhash 仅作为可空
来源引用，不根据 Lane 数量强行绑定。

操作员在渠化车道标注工作台输入路口后，可从绑定该路口无人机、已启用且校验为 `valid` 的本地
SourceProfile 启动抽帧。五项测绘预检必须由操作员逐项确认；服务端在一个事务中创建
`source=lane_calibration` 任务、写入审计并复用 `SurveyWorker` 的原素材引用、遥测同步、质量观测和
六帧提取链路。浏览器只轮询 `queued/processing`，不得自行截图或伪造关键帧。

进入标注时只能从该路口已持久化的测绘任务选择采集批次和真实关键帧。关键帧必须同时具备已登记 SourceProfile 与 pixel→ENU 变换；创建标注任务时这两项
上下文与自然影像尺寸一起持久化，刷新页面后仍可恢复。编辑器按影像 `contain` 视口把屏幕点击
反算为自然像素坐标，黑边点击无效；车道面、边界、停止线、导流区和待转区可逐项完成、撤销或
移除。当前地图的 `geometry_enu_m` 车道面通过同一关键帧单应矩阵求逆后叠加为绿色虚线参考，
仅用于选择和拟合，不成为新的真值；操作员可点击参考车道复制为影像草稿，再拖动单个顶点或
整体平移，所有点都限制在自然影像边界内。`lane_verified` 等已发布版本必须先完整复制为新的
`draft` 才能拟合，禁止就地修改。最终几何仍只由服务端转换并执行自交、同一 Link 内车道面重叠和质量门禁；不同 Link 的转向流在路口内部允许空间交叉，不能被一般重叠校验误判为非法。
关键帧任务必须把 DJI WGS-84 位置先归一化为 GCJ-02，再相对地图 `anchor_gcj02` 求位移并与
源影像 pixel→帧局部 ENU 单应矩阵相乘，形成 pixel→地图 ENU。源影像任务禁止再乘
`BEV view_transform⁻¹`；后者只属于 BEV 画布，混用会同时改变比例和中心点。

第二阶段逐源顺序执行。`RoadMapMatchingNode` 使用车辆框底边中心、车道面距离、航向、拓扑和
历史连续性给出车道候选；没有匹配的轨迹仍保留为路口事实，但不得进入正式车道级统计。每源
自然 EOF 后，以 `pipeline_id` 对账直接 Kafka 捕获数与数据库数，再创建 completed Mission 并
固化视频、遥测、模型哈希及地图/转换版本。失败只回滚该来源批次，不影响其他已验收来源。

技术演示可由用户显式指定 SourceProfile 和最小样本数；未指定时工具仍执行全目录/100 条默认
门禁。2026-07-22 的视频回归按用户要求抽查 2 条小清河北路轨迹，自动空间一致性为 100%，
GCJ-02/ENU 最大往返误差为 0.0068m。该口径不得写成 100 条人工车道准确率验收。

运行时的地图投影、车道匹配、速度、方向和完成轨迹必须共用同一个 SourceProfile verified
配准。轨迹 ENU 点按车辆底部接地点逐帧累积，速度和方向直接对带时间戳的 ENU 历史回归；禁止
用结束帧 H 统一重算历史像素，也禁止对已经是地图绝对 ENU 的速度再次扣除无人机速度。
## 2026-07-23 巡航/悬停轨迹正式口径

飞行阶段由共享 `FlightMotionClassifier.observe()` 判定，离线视频发现和实时检测不能各自实现悬停逻辑。状态为 `hover_candidate`、`hover_verified`、`cruise_nadir`、`transition`、`unsupported_pose`、`telemetry_unavailable`。默认进入悬停要求连续 15 秒、GPS 覆盖率不低于 90%、派生速度 P95 不高于 1m/s、位置半径 P95 不高于 5m、云台俯角不高于 -80°；退出使用速度 1.5m/s、半径 8m、俯角 -78°和 2 秒迟滞。

巡航正式姿态包线为地速 1–12m/s、云台俯角不高于 -80°、滚转绝对值不高于 5°、垂直速度不高于 2m/s、偏航角速度不高于 15°/s、变焦漂移不高于 2%。高度数值不再参与飞行姿态或 TCC 的固定区间门禁，因为来源字段可能表示椭球海拔、相对起飞高度或经验证 AGL；世界投影仍必须独立满足高度来源和矩阵质量要求。SRT/JSON 缺失速度时使用约 1 秒 GCJ-02 位置窗口派生；报告速度与派生速度持续相差超过 3m/s 时标记不一致。DJI Cloud 文件在相邻记录间隔不超过 `max_interpolation_gap_sec` 时按帧源时间连续化位置、姿态、速度和 `recorded_at`，并保留左右记录血缘；跨 `±180°` 的航向取最短角。所有文件与 MQTT 遥测超过同步容忍窗口都返回空，Cloud 文件超过最大插值间隔也返回空，不外推或复用超窗最近值。

DJI Cloud 语义下的 `height` 是椭球绝对高度，`elevation` 是相对起飞点高度；二者都不得在严格巡航 TCC 中直接冒充 AGL。`telemetry_agl_policy=laser_target` 只接受激光状态正常且 `height - target_altitude` 与 `laser_range × |sin(gimbal_pitch)|` 残差达标的样本，并把来源和残差随帧保留。镜头全局默认按标准广角 1x 组处理并记录 `source_profile_standard_wide_1x` 血缘；特殊来源必须显式配置 `camera_lens_policy=auto_from_telemetry`，此时只有唯一确认的 `vision` 1x 镜头可通过。激光异常、高度来源不可用或特殊镜头无法确认时，世界坐标和 TCC 资格下降为不可用，不使用 `elevation` 兜底。

遥测、当前帧矩阵或地图质量短缺不得终止图像业务轨迹。ByteTrack 确认关联后分配稳定
`track_id`，该 ID 只因关联消失、源时间断点、超时或自然 EOF 结束；地理质量恢复时沿用原 ID。
缺失世界投影的点在 `trajectory_enu_m/trajectory_gcj02` 同索引写 `null`，速度保持空值。

本地外部回放没有 `lane_verified` 地图时保持
`road_context_status=missing / quality_status=degraded`，但成熟像素轨迹必须进入活动列表与完成事件。
Lane ID、Link ID 与匹配质量为不可用，不能用零值伪装；方向、Movement、通用车辆计数和统计继续按自身证据输出。TCC 由可信世界坐标、时间和
跟踪证据独立门禁。

`geo_tcc_validation` 是专用于独立视频验真的验收模式：它要求可信世界轨迹、时间/AGL/镜头/视觉位姿质量和 TCC 漏斗覆盖率，但不要求也不生成 Lane、Link、地图转向或渠化事实。任何地图字段在该模式下出现都属于道路上下文泄漏；缺图不会降低已独立证明的世界 TCC，世界证据不足则正式 TCC 必须为零。

正式业务门禁按以下边界执行：

- `GroundTrajectoryTrackerNode` 对达到检测/关联阈值的目标立即维护图像 `association_id`，不再等待下一帧确认；`PostTrackingWorldProjectionNode` 同帧分配稳定 `track_id`，`TrackerInfoUpdateNode` 同帧放入成熟活动目标。实时链路不设候选冷静期，`candidate_trajectories` 仅作旧消息兼容且正常为空。
- `PostTrackingWorldProjectionNode` 是新版唯一世界事实所有者：先对当前接地点去畸变，再使用该源帧 `pixel_to_world_enu` 生成 ENU/GCJ-02。`TrackerInfoUpdateNode` 只累积该结果，后续H或GCJ-02锚点变化不得触发二次计算。
- 原始类别变化只增加关联代价；同业务组类别可更新，机动车/非机动车跨组变化默认连续 3 帧确认后才改写轨迹业务类别。
- `TrackerInfoUpdateNode` 接收全部图像关联并逐点保存同帧接地点像素、可空 ENU/GCJ-02、源时间、源帧号和质量谱系；首次发现即进入 `active_trajectories`，结束时仍只对满足历史归档时长/点数门槛的轨迹发一次完成事件。
- `SpeedEstimationNode` 与 `DirectionFlowNode` 只消费连续可信ENU；证据不足时速度/方向为空。`RoadMapMatchingNode`只读取上游已有GCJ-02并转换到地图自身ENU，以填充Lane/Link ID与匹配质量；禁止从地图Homography创建或覆盖世界坐标，也不得覆盖轨迹自身的方向/转向。通用车辆计数消费成熟图像轨迹；`ConflictDetectionNode`只消费独立的`tcc_analytics_eligible`。
- active/completed trajectory 的 canonical `trajectory_px` 使用与世界坐标相同的接地点锚点，旧 bbox 中心放在 `trajectory_bbox_center_px`；active world 轨迹直接读取逐帧保存的 `trajectory_enu_m`，禁止用当前帧 H 重投影历史像素。
- 地理参考、地图覆盖或路网版本变化不得拆分 `track_id`；只有关联消失、源时间倒退/超时或自然 EOF 结束轨迹。世界点可在同一轨迹内从有效降级为 `null` 后再恢复。
- `degraded/unverified` 像素轨迹允许进入轨迹事件和通用车辆计数；缺路网时只不得产生 Lane ID、Link ID 与匹配质量。不满足独立世界证据时 TCC 数量必须为 0。
- 离线 shadow 比较只生成 `tracking_diagnostics.shadow_comparison` 与 `uav.tracking-shadow/v2` JSONL 证据；legacy 轨迹 ID 和关联结果不得替换或修正正式输出。
- 自然 EOF 必须以 `termination_reason=natural_eof` 完成仍在缓冲区的成熟轨迹，并在关闭 Kafka publisher 前发布；像素、可空 ENU/GCJ-02、时间和帧号点数必须一一对齐。

悬停关键帧仍是车道标注、视觉配准和发布 `lane_verified` 地图的唯一来源。巡航只消费固定 SourceProfile 与不可变 Runtime Road Map Bundle。

`inter_xqh` 真实尾段的既有验收事实为：840.006–854.954s 是 `hover_candidate`，855.088–900.867s 同时满足悬停、视觉与地图门禁并允许道路研判，901.0–992.291s 关闭道路研判。901.134s 先进入 `unsupported_pose` 而未出现普通 `transition`，这是地理/道路能力断点，不是把越界姿态平滑成合格巡航。ADR-025 后离场仍保持同一图像 `track_id` 并输出像素轨迹；车道、道路统计和缺少独立世界证据的 TCC 数量必须为 0。

该素材的离场速度在 12m/s 边界附近导致 `cruise_nadir/unsupported_pose` 交替，且逐渐离开已发布车道覆盖；它可验证高速相机运动下的检测、候选关联和质量隔离，不能作为稳定正射 12m/s 正样本。几何修复后报告中的984个观测ID、shadow IoU对应和轨迹生命期仅是诊断代理，没有人工标注时不得解释为IDF1、HOTA或ID switch门禁。完整回放的109899个MPS检测均通过几何校验，候选显示/世界残差P95为0.006px、最大0.007px，降级业务泄漏为0；这证明坐标链与安全隔离，不证明生产跟踪准确率。

轨迹人工真值不属于本项目工作流：不创建预标注、不分派人工ID复核任务，也不把缺少真值登记为待开发功能。工程验收通过条件是自动化门禁全绿；IDF1/HOTA、正式ID switch、位置RMSE和速度MAE在无外部批准真值时统一输出或记录为`not_evaluated`。观测ID数、轨迹寿命、bbox IoU和尾迹观感只用于回归诊断，不得升级为精度结论。悬停关键帧的地图/车道人工复核仍是既有业务步骤，与轨迹真值标注包无关。

# 路口项目与视频归属

路口渠化支持视频优先和路口优先，两条路径执行同一套悬停定位与候选匹配。路口优先并不构成跳过校验的授权：检测到其他正式路口或最近候选距离超过 80m 时必须阻止 `bind_expected_project`，由管理员转绑、建新项目或取消。多悬停段分别保存视频起止偏移；中心相距超过 250m 的片段不得合并。无有效遥测可保存为 `manual_unverified`，但发布仍需已验证 RoadContext、视觉配准、检查通过及既有几何质量门禁。

### 渠化编辑与发布边界（2026-08-03）

- 全局配准只移动路网覆盖层，原始关键帧及其证据哈希不变；整体变换必须同时作用于所有 Lane/Link/Feature 并保持相对拓扑。
- 已存在的 Lane/Link/顶点/曲线控制柄允许移出影像像素边界；画布只裁剪显示，不得把点夹在边界或改变多边形相对形状。新增自由绘制点仍限定在证据图内。
- 参数变化实时重建模板几何。人工局部调整、曲线控制柄和特殊车道属性记录为 `manual_override`；模板刷新只能更新未覆盖对象。
- 人行横道、渠化岛、待转区、停止线、车道边界和分段标线是正式 Feature。公交、潮汐等属性可逐车道记录，但在专用 Runtime 规则实现前必须明确显示“规则未实现”，不能伪装为运行支持。
- 旧 `polygon_px` 草稿继续可保存；保存后以 `freeform` 编辑模型保留曲线与像素几何。已发布 `lane_verified` 不可修改，只能由服务端派生新草稿并记录来源版本。发布仍要求视觉配准、方向/停止线/拓扑检查和人工复核。
- 配准残差和人工复核是精度证据；浏览器截图只证明工程与交互复现，不构成生产地图精度结论。

## 本机固定演示快照（2026-08-04）

Console2 普通模式使用服务器典型时段读模型与固定演示样例共同串联“全局态势—无人机调度—机非冲突/事故测绘—事件与流量留档—治理前后复盘”。首页路口/路段态势和前三个 KPI 不再由固定数据补齐；机非冲突、事故测绘和治理复盘样例仍随代码发布，不按场次生成、不写数据库，也不要求切换专用演示模式。

- 首页按星期与 5 分钟时槽只读展示 Doris `ycx_xc` 共同最新月份的典型矩阵，明确标记“服务器典型时段态势”，不得称为实时观测。普通模式固定以周五 07:55 作为首次进入时段，保证演示时稳定呈现绿、黄、红、灰分级；用户仍可手动切换全部星期和 5 分钟时槽。
- 路口按各方向月均延误指数最大值着色，路段按月均延误指数着色：`<1.5` 绿色、`1.5–2.0` 黄色、`>2.0` 红色、无当槽指标灰色。本地项目路口只增加外圈强调，不覆盖指标颜色。
- 首页采用与实时监测一致的沉浸式地图工作区：左侧默认展示重点路口、重点事件和治理复盘；选择无人机后同一上下文区域整体切换为飞行详情，返回、选择普通路口/路段或点击地图空白处恢复治理摘要。具有真实坐标的无人机标均可通过鼠标或键盘打开详情，不再因未运行 Pipeline 而禁止查看，也不再从地图直接跳转实时监测。
- 首页不使用前端循环历史坐标伪装巡航。只有运行中的 Pipeline 才按实时 `uav_telemetry` 与 `/drones/{drone_id}/trajectory` 新增点推进标记和航迹；选中运行中的本地回放巡航后，地图将当前真实标记与真实航迹共同纳入安全边距并放大到可观察尺度。未运行任务仍停留在最后真实位置。
- 首页遥测、轨迹及 Pipeline 的轮询/推送只更新无人机覆盖物；当路口与数据源坐标未变化时不得销毁重建高德地图实例，避免把数据刷新表现为整张底图闪烁。
- 选择运行中无人机后，首页只消费严格匹配当前 Pipeline、SourceProfile 和路口的成熟 `active_trajectories`，按 `track_id` 原位更新小车、短尾迹与方向，不消费 `candidate_trajectories`，不随机生成车辆。刷新使用高德 `MoveAnimation` 平滑衔接约 1 秒的 Stats 样本；减少动态效果时直接更新位置，离开数字孪生模式后恢复高德实时路况层。开发态可用 `?twinPreview=1` 显式进入 120 车前端 Mock 视觉预览；它标记为 `preview`、不启动 Pipeline、不写业务存储，也不得作为真实检测证据。
- 数字孪生能力逐层降级且图层互不绑架：`lane_verified` 且有车道中心线或车道面时为车道级；无 Lane 但有 `lane_verified/link_verified` Link 时为道路级；仅有连续合法 `trajectory_gcj02` 时为空间轨迹；仅有 `trajectory_px` 时，只有无人机 GCJ-02、高度、近垂直云台航向及相机视场同时有效，才按相机地面覆盖框进入高德 3D 的“近似覆盖仿真”；缺参时不投放。该近似坐标只供当前帧显示，不写回轨迹、不产生 Lane/Link/速度/TCC，也不冒充经过 GCP 验证的世界坐标。停止线、渠化区域和 Link 均为独立增强层，缺失不使有效 Lane 降级；候选地图始终不能冒充正式车道。
- 像素覆盖模式以高德卫星影像加 RoadNet 呈现；仅在没有正式 Lane/Link 和车辆 GCJ-02 时按实时云台偏航旋转地图，使检测画面前向与地图屏幕前向一致，已有正式世界图层时始终保持北向 3D，能力短暂降级不得带动相机往返旋转。车辆朝向取最近 8 个轨迹点的地理切线，减去/合成地图旋转后以最短角度连续变化。首次进入任务时，车道/道路/空间级只按活跃车辆当前位置取景，纯像素级按相机覆盖框取景；完整 Lane/Link 范围和历史尾迹只绘制、不参与缩放。随后以选中无人机为锚点把目标放在地图宽度 70% 处，使其位于左侧详情面板之外的可视区域中心；同一任务的后续 Stats/遥测只更新 Marker 和覆盖物。覆盖尺寸复用测绘链路的逆缩放契约：`effective_focal = focal_length / zoom_factor`，随高度、焦距和缩放变化。没有 GCP 或正式 Lane/Link 时允许仍有卫星视觉残差，必须标记“近似投影”，不得通过道路吸附伪造车道归属。
- 进入数字孪生后，无人机标记不再渲染地图 hover 详情卡，避免遮挡车流或拦截车辆交互；飞行详情只在左侧上下文面板展示。选中无人机层级固定高于小车和其他无人机，退出数字孪生后立即恢复 hover 卡片，模式切换继续复用同一 AMap 实例。
- 无人机详情的飞行窗口只读取当前 Pipeline 登记的 `video_stream_url`，并区分未启动任务、未登记地址、连接失败和实时画面；具备运行 Pipeline、SourceProfile 和路口时，双击画面与底部按钮复用同一 `intersection_id + source_profile_id` 深链进入实时监控大屏。监控页加载注册源期间必须保留请求深链，不得先用固定演示源覆盖。飞行数据只展示当前或最后真实遥测。核心指标优先使用严格匹配 `pipeline_id + source_profile_id + intersection_id` 的实时 `uav_stats`，同 SourceProfile 范围的 REST 最近样本只作为明确标注的降级；切换无人机或 Pipeline 必须先清空上一任务指标。
- “进入完整实时监测”只在路口、SourceProfile 与运行 Pipeline 同时具备时启用，并携带 `intersection_id + source_profile_id` 进入既有监测页。普通路口点击仍只更新地图路口与关联路段的选中态，重点指标继续由右侧路口榜单承载。服务器首次不可用时明确空态且不回退态势 mock；只有同槽成功缓存可作为 stale 降级。
- 实时监测页有运行中 Pipeline 时优先展示真实视频与指标；没有运行中 Pipeline 时展示固定路口悬停指标、车道饱和度、交通流趋势和事件列表，并明确标记为固定演示指标。
- “路口悬停”“路段航拍”“治理复盘”切换当前演示任务叙事；“保存事件与流量快照”会把当前车辆、排队、速度、饱和度、车道、事件、近六个 5 分钟流量桶和治理前后对比写入浏览器本地台账 `uav.console.demo-analysis-snapshots.v1`。同一路口与任务阶段使用稳定主键覆盖保存；保存后通过 `snapshot_id` 深链打开事后分析，AI 事件中心顶部不再展示本机快照台账。
- 本地演示快照不混入 road9 真实事件列表，不写入 `uav_*` 业务表，也不构成服务端、跨浏览器或生产持久化承诺；需要生产留档时应另行接入正式事件/指标持久化 API。
- 固定事件与复盘值只用于功能演示，不作为生产现状、模型精度或治理效果证据；服务器典型矩阵只证明数据读取和展示口径，也不构成实时运行或生产效果声明。

### 实时监测方向流量与场景策略（2026-08-24）

- `/monitoring` 保持既有双层左侧结构：最左侧是全局业务导航，第二层是可收缩、可固定的实时态势面板；中央视频和右侧可收缩分析面板不改为新的页面骨架。实时指标统一放入左侧态势面板；超出可视高度时只滚动指标内容，面板标题、收缩与固定控制保持可用。右侧只承载 BEV、场景策略和近期事件。
- 按方向实时流量以物理 Movement 为展示单位，字段包括进口、出口、5 分钟流量、平均速度、排队长度和饱和度，并作为左侧态势指标展示。真实源的事实优先级固定为：服务端显式 `movement_flows/direction_movements/movements`；包含物理起终方向的正式 Lane 或 AutoLane 观测；活动 `trajectory_gcj02` 首尾方位推断；最后才是明确空态。只有显式固定演示源允许使用 `Mock` 样例，已登记实时/回放源不得用 Mock 补空。AutoLane 以 `flow_veh_per_min` 为 5 分钟滑窗流率，按进口/出口求和；正速度按流率加权，0 或负值视为不可用。活动轨迹总数使用消息中的权威 `active_tracks`，不得用为传输限长的 `active_trajectories` 数组长度替代。
- 正式 Lane 排队与饱和度仍要求 `road_analytics_eligible=true`。当 xqh 等来源缺少 `lane_verified`、但 AutoLane 具有有效 H 换算的 `queue_length_m` 时，Console 允许按物理进口→出口聚合为“方向估算”：同方向多条自动车道取最大排队长度，顶部最长排队取各方向最大值，并明确标记“降级观测 / 方向估算”。饱和度仍显示“未标定”。检测管道不得把像素距离写入 `queue_length_m`；无有效 H 时只输出 `queue_length_px`、`queue_length_unit=px`、`queue_length_method=pixel_fallback`，Console 不以米展示。方向流量、正速度、世界轨迹和 TCC 继续按各自独立门禁工作。
- 重点场景固定覆盖行人感应、动态控右、动态控左、动态黄闪、动态可变车道和溢流拥堵。每个场景必须完整说明适用点位、业务目标、三类联合触发判据、顺序处置链、控制边界、退出规则和复盘指标；点位阈值由路口几何、有效蓄车长度、信控方案和属地规则标定，不能把统一的“绿灯加 N 秒”作为真实控制策略。
- 六类策略的业务边界分别为：行人感应以安全过街与清空时间为先；动态控右以分离右转和慢行冲突路权为先；动态控左必须同时校核对向直行与出口承接；动态黄闪只适用于交管批准的夜间低流量点位，且不能仅凭无人机未发现车辆触发；动态可变车道必须执行“预告—清空—切换—确认”；溢流拥堵遵循“以出量进”，下游无接收空间时禁止简单增加上游绿灯。
- 策略面板把当前事实与业务判据分开：已登记真实/回放源缺证据时显示“证据未齐 · 不触发”，只把可信实时指标标为观测；显式固定演示源才可显示“演示样例 · 非实时”，不得出现含混的“基于 Mock 数据”。当前尚未接入正式信控下发接口，页面固定为“仅生成建议 / 交警或信控平台确认”，任何信号、车道或警示控制都不得从前端选择状态推断为现场执行结果。
- Vite 开发态默认显示 BEV 下方的“场景策略 / 近期事件”页签，生产仅在部署 `.env` 显式设置 `MONITORING_STRATEGY_ENABLED=true` 时显示页签。关闭时直接展示近期事件。开启时默认展示策略，首批可见事件到达时自动切到事件页一次，手动选择后保留当前页签。开发回放展示可用证据与待补数据，并明确标注“不形成在线建议”；固定演示样例只用于显式演示源。
- `/monitoring` 不再提供底部实时数据时间轴和暂停/冻结控制；页面始终消费当前 Pipeline 的实时事实。需要事后停帧、历史定位或倍速回放时进入 `/gis` sealed Mission 回放，不在实时页维护第二套时间控制语义。

## Replay V2 Mission 复盘规则（2026-08-04）

- 在线 ByteTrack ID 和实时 BEV 行为不因 V2 改变。Runtime segment 只在 Mission 自然 EOF 后参与离线归并；同时满足时间/空间门限、外观唯一性和 mutual-best margin 才合并，缺失或歧义证据保持分段。
- 速度在完整点序列上以最多 15 点线性回归并做 EMA5，封存后不得由回放稀疏点重算。保留首尾、状态/质量/坐标边界，运动最长 500ms、位移 0.5m 或转向 10°保点，停止态最长 2 秒心跳。
- `stopped` 使用 2 秒/1.5m/2km/h 进入与 5km/h 释放迟滞；`standing_queue/queue_release` 只有在 `road_analytics_eligible=true` 且 Lane/Link 可信时成立，字符串 ID 本身不构成道路证据；`geometric_u_turn` 要求无显式质量 gap、世界坐标覆盖至少 80%、累计与净转向均至少 135°、前后腿各至少 3m、反向保持至少 1 秒且总路径至少 6m。
- 回放不插值。窗口开始可 sample-and-hold 最近实采点，明确 tracking/trajectory quality gap 的进入和离开都断线；road/geo 降级本身不能切断仍可信的像素轨迹。
- `/monitoring` 是实时轨迹投放，不能请求 V2 Mission API；`/gis` 是估计复盘业务视图，只分析当前 sealed Mission。“全部 Mission”只汇总，不播放。
- 没有批准真值时，IDF1、HOTA、正式 ID switch、位置 RMSE、速度 MAE 与 ReID 准确率统一为 `not_evaluated`。

## 2026-10-04 禁停候选连续观测门禁

- `no_parking` 的停留时间只从连续低于规则速度门槛的观测开始计算。快速穿越区域的时间不累计到停车时长；速度未知、非有限值、失去当帧观测或当前位置时重置计时。
- 源时间反转或间隔超过跟踪配置的 max_frame_gap_sec 时重置连续停留，不能把遥测/视频空洞当作连续停车。离开区域、轨迹不再活跃及 EOF 清理对应状态，保持一次连续过程只发一次候选。
- GCJ-02 区域只使用当前尾点；当前尾点为空时不得回用历史有效点。匹配事实明确携带实际 ENU/GCJ02 坐标系。空值、unknown和数字车型标签都保留 unknown，不冒充已确认 non_truck。
- 这些结果保持 unverified 技术候选，规则阈值与正式执法结论仍受业务审批约束。

## 2026-10-15 Ascend 发布后端

生产 DetectionNode 可显式选择 `ascend`，加载 CANN 9.0.0 / Ascend310P3 的
640/960/1280 三档静态 OM；保持当前高度自适应、类别过滤、NMS 和统一非法框校验边界。
EOF/异常退出释放检测后端资源。缺失设备、OM 或权重哈希不符时任务失败，不静默回退 CPU。
Mission EOF 后的外观编码仍用单独挂载的原始 YOLO11 权重在 CPU 运行；不增加新的
跟踪关联、路网门禁或精度结论。单元测试不替代 ATC 转换对照与昇腾实机准确性验收。

2026-10-17生产ROAD_FEATURES_ENABLED=false：不加载路网包，不执行车道模型、LaneAnalysis或AutoLaneInference，
不生成正式Lane/Link匹配；RoadMapMatchingNode清空道路字段并标记不可用于道路研判。
reader/detection→图像跟踪→遥测世界投影→速度/方向→轨迹→TCC→通用统计/Kafka及EOF透传保持。
已有数据库路网/标注数据保留，图像轨迹不得因此终止或拆分；没有真值精度声明。

2026-10-17 ADR-038指标口径：路口采用 `dws_tfc_inter_index_m_5mi`，按已启用道路版本和共同最新月份筛选，
将各方向 `avg_jam_delay_index_avg` 最大值作为路口延误指数；速度为方向均值。
路段采用 `dws_tfc_link_index_m_5mi.delay_index_avg`，由当前 Link.t_inter_id关联路口。
两者均按 <1.5畅通、1.5..2.0缓行、>2.0拥堵分级；没有观测保持missing。
饱和度、服务水平和排队长度无来源时为null，不从延误指数伪造；页面明确显示月份/典型时段及延误指数排序。


## 2026-11-04 增量轨迹与固定Topic改造（工作中）

用户已授权离场片段入库、短窗口重识别关联、手动停止保存中断轨迹、轨迹及必要任务事实的定向补偿，以及按业务类型固定Kafka Topic。该授权更新此前按相机/SourceProfile分Topic及所有消息异常跳过不补的约束；其他历史区间仍不自动补回。实现、验证、未完成项及本机隔离清理事故见[INCREMENTAL_TRAJECTORIES_20261104.md](INCREMENTAL_TRAJECTORIES_20261104.md)。当前未完成整套验收，未发布新包。


## 2026-11-04 增量轨迹后续工程验证

运行期短窗口关系、按受影响窗口的分页聚合、源片段摘要对账、生产路网关闭四进程的ACK后历史裁剪、GeoJSON落盘导出及固定Topic显式初始化/只读检查已实现。Replay迁移head更新为20261104_rv2_0007，所有运行态需验证共享回执/Replay迁移。普通启动不DDL、不创建Topic；旧数据与旧Topic保留。验证范围、历史隔离清理事故和未完成的现场/故障验收详见[增量轨迹进度](INCREMENTAL_TRAJECTORIES_20261104.md)；完整包按2026.11.04.2验收候选交付，不宣称已达到现场30%FPS目标。

2026-11-05：新增egress SQLite页缓存预算仅调整私有轨迹索引的运行时资源预算，不修改点序、摘要、采样、事件或持久ACK口径；当前任务不热切换，下一次任务连接生效。页面FPS波动排查见[FPS_PAGE_FLUCTUATION_20261105.md](FPS_PAGE_FLUCTUATION_20261105.md)。

## 2026-11-06 本机客户验收补齐

换道形态检测按源时间排序，四向/左右一致；完整片段派生lane_change，与掉头共存并在抽稀前冻结。测绘画布显示并修订SceneAnnotation，新报告保存标注和操作者/复核修订快照。执法区域/规则、候选及复核均仍属技术事实，低置信分类为unknown，规则门槛必须为有限正数。客户场景补齐使用真实视频/SRT/画面，确定性几何与候选事实在来源CSV单独标记，不据此计算真实检出率或精度。

## 2026-11-13 验收输出字段

换道模型同时输出左右方向与换道前后可信车道；RoadMapMatching在当前帧完成匹配后装饰在线候选，并把匹配ID/质量/地图版本写入现有逐点quality，供归档冻结。匹配失败清空当前点的车道事实；路网关闭不影响原图像跟踪和换道形态检测，页面显示未匹配原因。

执法节点输出位置及带源时间的128点有界坐标快照，优先GCJ-02，其次ENU，再次像素，并显式声明坐标系。告警分级是配置驱动的技术候选分级。执法页面可展开坐标明细、查看轨迹示意及真实平台联动状态；原有权限、证据哈希、复核和未认定边界不变。

## 2026-11-13 基于轨迹的车道推断

用户授权以稳定轨迹带作为换道前后车道输出依据。模型不读取路网车道面：以同一ENU或已验证悬停像素参考系中的稳定前进片段拟合局部中心线，把同向、横向邻近且纵向覆盖邻近的观察归为同一车道带；换道前后分配稳定局部编号。反向交通、不同坐标系和不同悬停参考段分开，普通转弯、低位移/抖动或不足的稳定窗口不强行编号。

输出为trajectory_inference/inferred，保留拟合和独立车辆支持形成的工程置信评分，与正式lane_verified及道路统计分离。先完整计算/推断，再执行事件保真采样和完整序列速度摘要冻结；新机制不使用稀疏回放点重算速度/P85。地图关闭不会擦除已生成的轨迹车道输出。


## 2026-12-02 离线检测结果与拍摄时钟

离线帧以 SRT 或已验证拍摄时钟对齐原视频媒体时间。轨迹的起止采用首末点时刻，冲突和执法候选采用触发帧时刻，采样与五分钟统计共用拍摄起点。

详见 [运行与验收记录](OFFLINE_RECORDING_RESULTS_20261202.md)。
