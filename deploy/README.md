# 知微 · 单机私有试运行

此模板面向自有 Linux x86_64 服务器、一个受信任的小范围用户组和 CPU 推理。它没有连接或修改目标服务器。建议先在专用测试机上跑通，实测资源后再决定是否开放访问。

## 需要准备

- 可用的 Docker Engine 和 Compose v2，独立域名和相应证书。已有 443 端口的机器请先保留现有反向代理，另行适配。
- 项目内的 scripts、web/dist、requirements*.txt、.dockerignore、deploy。推理仅需 models 下的中文 RoBERTa、两套 Qwen2.5、faster-whisper-base 以及 experiments/first-gpu/runs 中的训练产物。无需传输 data、资料、.venv、.work 或任何邮件。
- 先在本机用项目 Python 运行 scripts/check_backup.py，确认训练文件完整。服务器上只挂载已核验的可信权重，特别是 joblib 文件。保持目录只读，允许容器中的 UID 10001 读取。
- 将证书链、私钥和 Nginx 密码文件放入 deploy/private/fullchain.pem、privkey.pem、htpasswd。密码文件用服务器上的 htpasswd 工具交互创建，首次可用 `htpasswd -cB deploy/private/htpasswd reviewer`，后续添加用户请去掉 -c，避免覆盖。只让必要的进程读取这些文件。
- 在 deploy/.env 中设置 ZHIWEI_PUBLIC_HOST 为实际域名，只填主机名。ZHIWEI_BIND 默认是 127.0.0.1，ZHIWEI_RAM 默认是 12g 的容器内存上限。先保持本机绑定，核实网络和机器配置后再调整。

## 检查与启动

在项目根目录执行。先检查配置，再构建。安装依赖时需要访问软件仓库，运行阶段不需要外部模型 API。

```sh
docker compose -f deploy/compose.yaml config --quiet
docker compose -f deploy/compose.yaml build api
docker compose -f deploy/compose.yaml up -d
docker compose -f deploy/compose.yaml ps
docker compose -f deploy/compose.yaml exec proxy nginx -t
```

在目标机上将下面的示例域名替换为实际域名。无授权访问应返回 401，第二条会提示输入密码，成功后应看到 location 为 server 且 extension 为 false。

```sh
curl --resolve detect.example.org:443:127.0.0.1 -I https://detect.example.org/
curl --resolve detect.example.org:443:127.0.0.1 --user reviewer https://detect.example.org/api/v1/capabilities
```

检查三个内置示例和文本结果，测试上传上限、取消、任务访问隔离与并发，再决定是否开放。关闭使用 `docker compose -f deploy/compose.yaml down`。升级前保留上一版镜像、配置和前端产物，以便回滚。

## 使用边界

- 反向代理统一处理 HTTPS、基础认证与限流。应用容器无宿主机端口，使用内部网络。不要将 8765 端口直接暴露至公网。
- 配对和插件下载只在本地启用。服务器模式会在页面标明处理目标。任务凭证仅返回给提交方，持有凭证者可以读取该任务。服务端只有单进程内存队列，重启会丢失任务，不能直接改为多 worker。
- 这是私有试用模板。没有账号后台、持久化历史、分布式调度、独立媒体沙箱或多租户审计。向不受信任的用户开放前需完善这些控制并做上传安全评估。大模型对比会显著增加 CPU 与内存负担。
- 当前开发机仅完成 Compose 配置解析和服务端模式接口测试，未在 Docker 引擎上实际构建镜像或验证证书、权限和性能。
