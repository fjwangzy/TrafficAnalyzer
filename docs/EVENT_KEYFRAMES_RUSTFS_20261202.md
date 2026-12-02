# 事件关键帧 RustFS 归档

## 处理链路

冲突事件、执法线索分别保存同帧原图和检测图。持续拥堵使用检测器在触发帧实际生成的统计快照。三进程和四进程沿用各自的图像处理与 Kafka 发布流程。Platform 统一归档 canonical 与 Replay V2 的证据，执法线索继续由 canonical 消费者处理。

启用后，新证据与事件事实在同一事务登记。证据项先使用 `rustfs_pending`，图片仍可从现有本地内容寻址目录读取。后台通过 S3 path-style 写入私有桶内的 `event-keyframes/v1/objects/<SHA 前两位>/<SHA-256>`，然后回读并校验字节数和 SHA-256。校验通过后，证据项切换为 `rustfs`。相同字节复用同一个对象键。失败的证据项进入下一轮重试，Platform 重启后从数据库继续处理。归档后的本地原件保留，证据 API 以 RustFS 回读结果为准。

现有表的 `storage_backend` 字段承载状态，无新增迁移。已存在的证据按存储类型原样读取。测绘任务从事件原图创建时先校验证据，再为任务建立本地副本和派生 BEV。

鉴权地址 `/api/v1/survey-evidence/{id}/content` 返回 `X-Evidence-Archive-Status`（`local`、`pending` 或 `archived`）、`X-Evidence-Integrity-Status` 和 `X-Content-SHA256`。事件详情、回放冲突证据、执法详情中的归档证据包含 `archive_status` 和 `integrity_status`。已归档对象缺失或完整性校验失败返回 409。已归档对象暂时无法访问时返回 503。

## 本机

RustFS 1.0.7 运行在 `traffic-rustfs-local`，S3 API 为 `127.0.0.1:19090`，使用独立卷 `traffic_rustfs_event_keyframes_local` 和测试桶 `traffic-event-keyframes-local`。原生 Platform 启动脚本自动读取 `.runtime/rustfs.local.env`，MPS 检测器按本机默认配置启动。RustFS 容器与 Platform 分开启停，容器保留时可用 `docker start traffic-rustfs-local` 恢复服务。

可在独立的 `road9.public` 测试数据库（回环端口 15432）执行集成验收。先对测试库执行 canonical 和 Replay V2 初始化，再从仓库根目录运行。该测试会停止并重启本机开发 RustFS 容器，且使用端口 18083 启动单独的 Platform 进程。

```bash
DB_HOST=127.0.0.1 DB_PORT=15432 RUN_PG_INTEGRATION=1 RUN_RUSTFS_INTEGRATION=1 \
  RUSTFS_ENV_FILE="$PWD/.runtime/rustfs.local.env" PYTHONPATH=platform:. \
  .venv-mps/bin/python -m pytest platform/tests/test_event_keyframe_rustfs_integration.py -q
```

## 生产配置

本机私有文件 `.runtime/.env.rustfs` 已从用户附件提取 S3 端点、桶和访问密钥对，权限为 0600。原生 Platform 从部署根目录的 `.env.rustfs` 读取同名配置。Compose Platform 从部署根目录私有 `.env` 注入 `RUSTFS_ENABLED`、`RUSTFS_ENDPOINT`、`RUSTFS_BUCKET`、`RUSTFS_ACCESS_KEY` 和 `RUSTFS_SECRET_KEY`。

服务端使用 S3 签名 V4。生产桶需预先存在，Platform 账号需对该桶的 `event-keyframes/v1/` 前缀拥有 PutObject 和 GetObject 权限。保留部署中的端点、桶及对应卷的配置，保证归档后可读。新版本新增 botocore，现场发布需走完整原生运行环境的依赖交付流程。生产连通性和桶权限待现场验证。

原附件已从 Git 索引移除，工作区保留权限为 0600 的文件。镜像上下文排除 `configs/*.txt` 和私有环境文件，源码包与宿主包只复制 `configs/app_config.yaml` 及 `configs/hydra` 下的运行配置。Git 旧版本仍可能包含附件内容。

## 2026-12-02 本机验收记录

- 使用真实 RustFS 1.0.7、独立 PostgreSQL 和受鉴权的 Platform API。测试输入为工程样例 JPEG，覆盖 canonical 冲突双图、Replay V2 冲突双图、执法双图以及两种 profile 的拥堵快照。8 条证据记录全部按原字节和原 ID 完成读写验证。
- RustFS 容器停止时，事件和图片通过现有接口可读，归档状态为待传。一张图回读哈希失败时，其余七条证据记录完成归档。新 Platform 进程启动后自动补齐该记录。另验证了重复消息去重、对象删除和篡改返回 409、历史证据读取，以及删除试验用本地原件后从 RustFS 完成事件测绘。
- Platform 默认套件 479 项通过、13 项跳过、10 个子测试通过。三进程、四进程证据传输、EOF、发布节点及原生部署相关回归 64 项通过。启用原 PostgreSQL 扩展套件时，4 项旧用例因继续使用逐来源或旧 Replay V2 Topic 被现行固定 Topic 契约拒绝。
- 本机原生 Platform 已以 Replay V2 profile 重启，数据库、Kafka、TimescaleDB 和回放均就绪。RustFS 保持运行。生产连通性和权限仍待现场验证。
