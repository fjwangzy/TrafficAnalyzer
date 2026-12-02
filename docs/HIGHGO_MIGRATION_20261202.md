# 生产同机 PostgreSQL 迁往瀚高

适用于 Linux ARM64 生产节点。新离线包以 `hg-check` 开始，兼容现有 Docker Platform、`app-compose` 源码挂载、`host-platform` 或 `traffic` 原生 Platform 与 Docker Console。工具从实际运行的应用取得两套 Alembic revision，现场补丁和原有数据目录随当前应用保留。

## 1. 单独确认瀚高

将新 `.tar.gz` 和对应 `.sha256` 拷入生产机同一目录。校验并解压到新目录。准备权限为 600 的私有连接文件，可复用生产部署保留的 `.env.hg`。确认它包含 `DB_HOST`、`DB_PORT`、`DB_NAME`、`DB_SCHEMA`、`DB_USER`、`DB_PASSWORD`、`DB_SSLMODE`。DBA 在目标库预建专用应用 schema 并配置权限。此迁移使用普通表，目标库不启用 TimescaleDB。

```sh
sha256sum -c traffic-highgo-migration-20261202.tar.gz.sha256
tar -xzf traffic-highgo-migration-20261202.tar.gz
cd traffic-highgo-migration-20261202
sudo ./traffic-db hg-check --highgo-env /私有目录/.env.hg
```

`hg-check` 加载随包 Docker 镜像，以宿主网络和镜像内的厂商 ARM64 libpq 建立只读事务。它可以在 Platform 提供服务时运行，只需本机 Docker 和私有连接文件。输出 JSON 包含连接、实际库和角色、schema、search_path、写主库状态、现有版本和权限。先根据状态行动。

| 状态 | 处理 |
|---|---|
| `HG_READY` | 可以开始识别现场。已准备的库应在下一步再与实际应用的 revision 对照。 |
| `HG_RECONCILE` | 目标已有业务行。保留目标，接续步骤会先对账。 |
| `HG_NETWORK` / `HG_AUTH` / `HG_TLS` | 核对生产主机的路由和 ACL、账号/国密认证或 TLS 配置。使用自签 CA 时可在 `hg-check` 和 `inspect` 中加 `--ssl-root-cert /绝对路径/ca.pem`。Platform 本身也要按其现有证书配置使用该 CA。 |
| `HG_DATABASE` / `HG_SCHEMA` / `HG_IDENTITY` / `HG_PERMISSION` | 用报告里的库、schema、角色和权限定位 DBA 配置问题。 |
| `HG_COMPATIBILITY` / `HG_DRIVER` | 检查写节点、内核和扩展，或验证交付包和厂商库。 |

`hg-check` 的 JSON 可回传，避免回传连接文件。它检查的是该生产主机的连接，`inspect` 还会从 Platform 自身的网络和方言复验。

## 2. 在线识别现场并准备目标

```sh
CUTOVER=/受控磁盘/highgo-cutover-现场
sudo ./traffic-db inspect --workspace "$CUTOVER" --highgo-env /私有目录/.env.hg
sudo ./traffic-db prepare --workspace "$CUTOVER"
```

工具对照实际运行的 Platform、监听器、Console 代理和 Docker 配置。Docker 使用活动容器的 Compose 标签和源码挂载来恢复启动参数，两个原生入口核对实际进程及 `/app`。存在重复实例、互相矛盾的上游信息或缺失的 Compose 文件时，工具会报告证据并保留在线服务。

`prepare` 用活动平台自己的 Alembic 显式建表，不运行种子初始化。原生旧工具已有完整备份时，会优先读取其 `state/highgo-backup/manifest.json`。若旧备份另存了，给 `inspect` 加 `--backup-dir /旧备份绝对路径`。可用同一参数指定全新备份目录。父目录须存在，工作目录和备份目录保存在受控磁盘。为全量逻辑行和索引留出空间，压缩后的 Timescale 占用不能用来估算备份大小。

## 3. 维护窗口内迁移和切换

在 Console 正常结束检测和测绘写入，核对 Kafka 消费、轨迹归档以及待确认数据已排空，并确认本次窗口中没有独立进程会并行写入源库或瀚高。若源 Timescale 保留策略在窗口内可能删分块，由 DBA 协调执行窗口。

```sh
sudo ./traffic-db migrate --workspace "$CUTOVER" --drained
sudo ./traffic-db verify --workspace "$CUTOVER"
sudo ./traffic-db switch --workspace "$CUTOVER"
```

- 工具通过记录的入口停止当前 Platform，保留源 PG、Kafka 与 Console。迁移锁定源应用表和目标表，导出逻辑行，包括 Timescale 压缩分块中的行。业务数据、序列续号和目标对账使用同一事务，外键和触发器继续执行。
- 已有清单时，续跑会核对文件 SHA-256、源数据和目标数据。目标已完整提交时直接通过对账，目标为空时可以重新导入。目标已存在但没有旧清单时，会用停写后的源快照对比，差异会阻止切换。校验覆盖表清单、行数、完整行内容、序列和两套 Alembic revision。
- 切换前再次对账，并使用发布包原有的 `preflight` 入口。原生切换保存原 `site.json` 并原子更新连接。Compose 通过原项目、镜像、源码挂载和私有数据库覆盖文件启动 Platform。切到瀚高后，继续使用同一工作目录的 `traffic-db switch` 恢复 Compose Platform，原部署启动命令仍引用旧的数据库配置。工具成功启动后还会通过 Console 的 `/ready` 确认代理链路及实际 Platform 配置。
- `HG_PLATFORM_READY` 后用 Console 读取一条老任务并运行一个有轨迹点的短任务。完成后执行验收写入验证。

```sh
sudo ./traffic-db accept --workspace "$CUTOVER" \
  --mission-id 新任务ID --historical-mission-id 旧任务ID
```

`HG_CUTOVER_ACCEPTED` 表示 Console 就绪，瀚高可读到新任务及其已入库轨迹点。提供旧任务 ID 时也检查它仍在瀚高。工作目录含凭据、配置快照、完整业务数据和私有诊断日志，保持权限 700 并按现场备份要求存放。

## 中断恢复

- 停写或导入期间中断后用原工作目录重跑 `migrate`。若备份只生成了部分文件且清单未落盘，原目录保留，重跑时加 `--backup-dir /新目录`。如果要在启动瀚高 Platform 前恢复源库业务，可运行 `restore-source --workspace "$CUTOVER"`，恢复写入后的下一次迁移使用新工作目录重新对账。
- 切换工作目录已标记 `launching-highgo` 后，Platform 可能已经写瀚高或推进了 Kafka 消费位点。修复问题后用同一工作目录重跑 `switch`。需要回原 PG 时，先停写，由 DBA 对账、安排反向数据迁移并核对 Kafka 水位。
- 原迁移包调用发布入口不接受的 `highgo-preflight`，因此现场可能在数据事务已提交之后才报切换失败。使用本工具前保留旧清单和目标库。现场 `import platform` 的具体异常仍需 traceback，独立检查和主机迁移工具使用随包 Python。

现场瀚高认证、生产数据规模、Ascend 运行及实际新任务入库以本次现场结果为准。

## 隔离验证

- 离线 ARM64 镜像在宿主网络模式使用厂商 libpq 连接隔离的普通 PostgreSQL 17。验证 `HG_READY` 和错误口令对应的 `HG_AUTH`。独立主机入口在工作目录含错误 `platform.py`、外部 `PYTHONPATH` 和 `PYTHONHOME` 时通过启动检查。
- 源 TimescaleDB 到普通 PostgreSQL 的数据演练覆盖 70 张应用表、4 个序列、压缩分块、约束拒绝后的事务回滚、等行数不同内容，以及迁移已提交后的重复续跑。真实 Platform 方言连接并核对了目标库、schema 和账号。
- 10 月 `host-platform` 与 11 月 `traffic` 发布包的真实日志包装器接受 `preflight`。混合部署候选判定、Compose 环境保留和切换前后恢复门禁有独立回归。隔离测试对启动命令和状态进行验证，现场 UOS 与 Console 全链路切换仍待执行。
