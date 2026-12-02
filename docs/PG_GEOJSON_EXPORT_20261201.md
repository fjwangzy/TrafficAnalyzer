# GeoJSON 从在线收集改为 PG 按需导出

2026-12-01，按用户要求移除检测管道中的GeoJSON导出。修改源码和测试，不删除旧GeoJSON文件，不改数据库结构，不影响原始轨迹归档、Kafka持久待发文件及回执补偿。

## 在线资源变化

三进程main_optimized.py不再创建或调用GeoJsonExportNode；四进程P4也不再维护SpatialFeatureSpool或生成GeoJSON。configs中的geojson_export.enabled置false，保留旧配置字段以兼容既有启动参数；即使显式传true，正式入口也不会恢复旧导出。

因此本机三进程不再将已完成轨迹的GeoJSON Feature追加到常驻列表，P4也省去空间派生文件写入。活动轨迹生命周期、世界投影、完整轨迹点、事件、增量入库、持久ACK及重识别描述符保持原路径。内存中的对象释放不保证操作系统RSS马上下降，未测量或承诺新增FPS收益。

旧GeoJsonExportNode/SpatialFeatureSpool文件仅保留供历史独立工具测试，不再属于生产入口；旧导出文件和业务归档均保留。

## 新接口与页面

`GET /api/v1/trajectories/{intersection_id}/export.geojson?mission_id=...&dataset=replay_v2`

- 要求现有登录身份，遵循项目既有只读权限；任务必须属于指定路口。无身份401、服务不可用503、任务不匹配或未完成且无已提交轨迹404。
- dataset明确选择replay_v2或canonical，默认replay_v2；两套PG表不混读，不使用运行目录或旧文件fallback。
- 轨迹研判选择单个任务后显示“导出任务轨迹 GeoJSON”。导出该任务全部已入库轨迹片段，不受页面回放窗口或类别筛选限制；“全部任务”状态禁用按钮。
- 返回application/geo+json附件，文件名含GCJ02标识；沿用项目GCJ-02坐标契约，明确coordinate_system=GCJ02，不伪装成WGS84。
- 运行中/中断任务导出已经提交的部分，completeness=committed_partial；封存Replay V2任务标记complete。canonical仅声明已提交轨迹，不假定任务完整。

## 数据与资源边界

服务在PG REPEATABLE READ、READ ONLY事务内读取任务和轨迹点，按event/point_seq排序，每批1000行；顺序生成临时文件后分块下载。每条轨迹最多暂存一个待配对点，不在Platform内存中组装整个任务。数据库游标、会话及临时文件在成功、失败和下载结束时关闭。

每个已入库轨迹片段导出一个Feature，使用MultiLineString保留不连续部分。空坐标、非法坐标、point_seq缺口、显式gap边界和超过2.5秒的点间间隔会断线；不足两个连续有效坐标时保留geometry=null及明确状态，而不是跨缺口画假直线。

properties包含任务/轨迹标识、类别、转向、数据源及点数。Replay V2同时携带源点数和保留点数；导出几何来自PG已存点，不补造被采样掉的原始点，不再次简化、不合并重识别片段，也不从几何重算速度/P85。与旧在线文件的properties不完全同构，新的文件元数据明确数据来源和任务状态。

## 验证

- 新服务/API用例覆盖长轨迹流式输出、空集合、缺失/非有限坐标、显式缺口、同路口任务约束、未提交任务拒绝、canonical路径、认证、下载文件清理及游标失败清理。
- Platform回归476 passed、11 skipped、10 subtests passed；1项既有Starlette弃用警告。
- 管道EOF/四进程与历史独立导出工具回归28 passed；EOF期望更新为直接交接Kafka/归档，不再调用在线GeoJSON。
- 前端完整回归和生产构建通过；新增下载按钮回归确认正确传递任务、触发附件下载及禁用跨任务导出。
- 隔离根Compose PG/Kafka + 原生四worker集成passed：2条已入库轨迹从PG导出为2个Feature，坐标有效、任务和完整性正确，离场入库及手停保存仍通过。

证据在output/pg-geojson-20261201：platform-tests-final.log、pipeline-tests-final.log、console-tests-final.log、console-build.log、download-ui-tests.log、isolated/result.json和isolated/integration.json。未重启当前共享Platform或部署服务器，新接口需运行更新后的Platform版本才能使用。
