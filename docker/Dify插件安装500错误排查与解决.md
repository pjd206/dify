# Dify 插件安装 500 错误排查与解决

## 环境信息

| 组件 | 版本 |
|------|------|
| Dify API | 1.13.3 |
| Plugin Daemon | 0.5.3-local |
| 部署方式 | Docker Compose |
| 操作系统 | Windows 10 Pro |
| 问题插件 | langgenius/tongyi:0.1.36 |

## 问题描述

在 Dify UI 中安装通义千问（tongyi）插件时，返回 500 Internal Server Error：

```
POST http://127.0.0.1/console/api/workspaces/current/plugin/install/pkg 500 (INTERNAL SERVER ERROR)
```

## 排查过程

### 1. 查看 API 日志定位错误链路

```bash
docker compose logs api --tail=150
```

发现完整错误链：

- API 调用 plugin daemon 的 `decode/from_identifier` 接口返回 400
- API 控制器未正确处理该 400 错误，抛出未捕获异常，导致 500

关键日志：

```
HTTPStatusError: Client error '400 Bad Request' for url 'http://plugin_daemon:5002/plugin/.../management/decode/from_identifier?plugin_unique_identifier=langgenius%2Ftongyi%3A0.1.36...'
```

### 2. 查看 Plugin Daemon 日志发现根因

```bash
docker compose logs plugin_daemon --tail=150
```

发现真正的根因是依赖安装超时：

```
local runtime start failed plugin=langgenius/tongyi:0.1.36
error="failed to install dependencies: signal: killed...
init process exited due to no activity for 120 seconds
failed to init environment"
```

tongyi 插件需要下载 numpy（15.8MB）、cryptography（4.3MB）、aiohttp（1.7MB）等包，从 PyPI 默认源下载超时被 kill。

## 根本原因

1. **国内网络访问 PyPI 默认源（files.pythonhosted.org）过慢**，大包下载在 120 秒超时内无法完成
2. **PIP_MIRROR_URL 镜像源未配置**，`.env` 中该值为空
3. **依赖安装超时时间过短**，默认仅 120 秒

## 解决方案

修改 `docker/.env` 文件中的两个配置：

### 1. 配置清华 PyPI 镜像源

```env
# 修改前
# PIP_MIRROR_URL=https://pypi.tuna.tsinghua.edu.cn/simple
PIP_MIRROR_URL=

# 修改后
PIP_MIRROR_URL=https://pypi.tuna.tsinghua.edu.cn/simple
```

### 2. 增大依赖安装超时时间

```env
# 修改前
PLUGIN_PYTHON_ENV_INIT_TIMEOUT=120

# 修改后
PLUGIN_PYTHON_ENV_INIT_TIMEOUT=600
```

### 3. 强制重建容器使配置生效

```bash
docker compose up -d --force-recreate
```

> **注意：** 仅 `docker compose restart` 不会重新加载 `.env`，必须使用 `--force-recreate` 重建容器。

## 排查命令参考

| 用途 | 命令 |
|------|------|
| 检查容器状态 | `docker compose ps` |
| 查看 API 日志 | `docker compose logs api --tail=100` |
| 查看 Daemon 日志 | `docker compose logs plugin_daemon --tail=100` |
| 验证容器内环境变量 | `docker compose exec plugin_daemon env \| grep PIP_MIRROR` |
| 测试镜像源连通性 | `docker compose exec plugin_daemon curl -I https://pypi.tuna.tsinghua.edu.cn/simple/numpy/` |
| 查看镜像版本 | `docker compose images` |
