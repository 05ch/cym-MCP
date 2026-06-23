"""
Flutter Sandbox Container Manager

持久化 Docker 容器生命周期管理。
Server 启动时拉起一个休眠容器 (tail -f /dev/null)，
后续所有操作通过 docker exec 在该容器内执行，实现毫秒级响应。
"""

from __future__ import annotations

import logging
import os
import shutil
import time

import docker
from docker.errors import ImageNotFound, NotFound, APIError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

FLUTTER_IMAGE = "ghcr.io/cirruslabs/flutter:latest"
CONTAINER_NAME = "flutter-sandbox"
WORKSPACE_HOST = os.path.join(os.path.dirname(os.path.dirname(__file__)), "workspace")
WORKSPACE_CONTAINER = "/workspace"

# 容器启动超时（秒）
CONTAINER_START_TIMEOUT = 60
# 命令执行超时（秒）
EXEC_TIMEOUT_DEFAULT = 120


class FlutterSandbox:
    """管理一个持久化的 Flutter Docker 容器，提供极速的编译检查与测试能力。"""

    def __init__(self) -> None:
        self._client: docker.DockerClient | None = None
        self._container: docker.models.containers.Container | None = None
        self._initialized: bool = False

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------

    @property
    def client(self) -> docker.DockerClient:
        """懒初始化 Docker SDK 客户端。"""
        if self._client is None:
            self._client = docker.from_env()
            logger.info("Docker client connected: %s", self._client.version().get("Version"))
        return self._client

    @property
    def container(self) -> docker.models.containers.Container:
        """获取当前活跃的容器实例。"""
        if self._container is None:
            raise RuntimeError("容器尚未启动，请先调用 start()")
        return self._container

    @property
    def is_running(self) -> bool:
        """检查容器是否处于运行中。"""
        if self._container is None:
            return False
        try:
            self._container.reload()
            return self._container.status == "running"
        except NotFound:
            return False
        except APIError:
            return False

    @property
    def is_initialized(self) -> bool:
        """Flutter 工程是否已在容器内完成初始化。"""
        return self._initialized

    def start(self) -> bool:
        """
        启动或恢复 Flutter 沙盒容器。

        流程：
        1. 确保目标镜像存在（本地有则跳过，没有则拉取）
        2. 检查同名容器是否已存在：
           - 已存在且运行中 → 直接复用
           - 已存在但已停止 → 重新启动
           - 不存在 → 创建新容器
        3. 确保 workspace 目录存在
        4. 首次启动时执行 flutter create --empty . 初始化工程

        Returns:
            True 表示容器就绪可用
        """
        self._ensure_image()
        self._ensure_workspace_dir()

        existing = self._find_existing_container()
        if existing:
            logger.info("发现同名容器 '%s' (status=%s)，尝试复用...", CONTAINER_NAME, existing.status)
            if existing.status != "running":
                logger.info("启动已停止的容器...")
                existing.start()
                self._wait_for_running(existing)
            self._container = existing
        else:
            logger.info("创建新容器 '%s'...", CONTAINER_NAME)
            self._container = self._create_container()
            self._wait_for_running(self._container)

        # 首次初始化 Flutter 工程
        if not self._initialized and not self._is_project_initialized():
            logger.info("初始化 Flutter 工程结构...")
            self._init_flutter_project()
        self._initialized = True

        logger.info("✅ Flutter 沙盒就绪 (container=%s)", self._container.short_id)
        return True

    def stop(self, remove: bool = False) -> None:
        """
        停止沙盒容器。

        Args:
            remove: True 同时删除容器（清理所有痕迹）
        """
        if self._container is None:
            return
        try:
            self._container.reload()
            if self._container.status == "running":
                logger.info("停止容器 %s...", self._container.short_id)
                self._container.stop(timeout=5)
            if remove:
                logger.info("删除容器 %s...", self._container.short_id)
                self._container.remove(force=True)
                self._container = None
                self._initialized = False
        except NotFound:
            logger.info("容器已不存在")
            self._container = None
            self._initialized = False
        except APIError as exc:
            logger.warning("停止容器时出错: %s", exc)

    def run_command(
        self,
        cmd: str | list[str],
        timeout: int = EXEC_TIMEOUT_DEFAULT,
        workdir: str = WORKSPACE_CONTAINER,
    ) -> tuple[int, str, str]:
        """
        在容器内执行命令。

        Args:
            cmd: 要执行的命令（字符串将通过 sh -c 执行，列表直接执行）
            timeout: 超时秒数
            workdir: 容器内工作目录

        Returns:
            (exit_code, stdout, stderr) 三元组
        """
        if not self.is_running:
            raise RuntimeError("容器未运行，请先调用 start()")

        if isinstance(cmd, list):
            full_cmd = " ".join(cmd)
        else:
            full_cmd = cmd

        logger.debug("docker exec: %s", full_cmd[:120])

        try:
            result = self.container.exec_run(
                cmd,
                workdir=workdir,
                stdout=True,
                stderr=True,
                stdin=False,
                tty=False,
                demux=True,
            )
            exit_code = result.exit_code
            if isinstance(result.output, tuple) and len(result.output) == 2:
                stdout = (result.output[0] or b"").decode("utf-8", errors="replace")
                stderr = (result.output[1] or b"").decode("utf-8", errors="replace")
            elif isinstance(result.output, bytes):
                stdout = result.output.decode("utf-8", errors="replace")
                stderr = ""
            else:
                stdout = str(result.output) if result.output else ""
                stderr = ""
        except APIError as exc:
            logger.error("docker exec 失败: %s", exc)
            return -1, "", str(exc)

        if exit_code != 0:
            logger.debug("exit_code=%d stderr=%s", exit_code, stderr[:200])

        return exit_code, stdout, stderr

    def cleanup(self) -> None:
        """彻底清理：停止并删除容器。"""
        self.stop(remove=True)
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None
        logger.info("沙盒已完全清理")

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _ensure_image(self) -> None:
        """确保 cirrusci/flutter:stable 镜像在本地存在。"""
        try:
            self.client.images.get(FLUTTER_IMAGE)
            logger.info("镜像 '%s' 已存在，跳过拉取", FLUTTER_IMAGE)
        except ImageNotFound:
            logger.info("镜像 '%s' 不存在，开始拉取（可能需要几分钟，取决于网络）...", FLUTTER_IMAGE)
            try:
                self.client.images.pull(FLUTTER_IMAGE)
                logger.info("镜像拉取完成")
            except APIError as exc:
                logger.error("镜像拉取失败: %s", exc)
                raise RuntimeError(
                    f"无法拉取 Flutter 镜像 '{FLUTTER_IMAGE}'。"
                    f"请手动执行: docker pull {FLUTTER_IMAGE}"
                ) from exc

    @staticmethod
    def _ensure_workspace_dir() -> None:
        """确保宿主机 workspace 目录存在。"""
        os.makedirs(WORKSPACE_HOST, exist_ok=True)
        # 在 workspace 下创建空的 lib 和 test 子目录，避免首次挂载时权限问题
        os.makedirs(os.path.join(WORKSPACE_HOST, "lib"), exist_ok=True)
        os.makedirs(os.path.join(WORKSPACE_HOST, "test"), exist_ok=True)

    def _find_existing_container(self) -> docker.models.containers.Container | None:
        """查找名为 CONTAINER_NAME 的现有容器。"""
        try:
            containers = self.client.containers.list(
                all=True,
                filters={"name": CONTAINER_NAME},
            )
            for c in containers:
                if c.name == CONTAINER_NAME:
                    return c
        except APIError as exc:
            logger.warning("查询现有容器失败: %s", exc)
        return None

    def _create_container(self) -> docker.models.containers.Container:
        """创建新的持久化容器。"""
        # 先删除可能残留的同名已停止容器
        try:
            old = self.client.containers.get(CONTAINER_NAME)
            if old.status != "running":
                old.remove(force=True)
                logger.info("移除残留同名容器")
        except NotFound:
            pass

        container = self.client.containers.run(
            image=FLUTTER_IMAGE,
            name=CONTAINER_NAME,
            command="tail -f /dev/null",  # 保持容器常驻
            detach=True,
            auto_remove=False,
            volumes={
                WORKSPACE_HOST: {
                    "bind": WORKSPACE_CONTAINER,
                    "mode": "rw",
                }
            },
            working_dir=WORKSPACE_CONTAINER,
        )
        logger.info("容器已创建: %s", container.short_id)
        return container

    @staticmethod
    def _wait_for_running(container: docker.models.containers.Container) -> None:
        """轮询等待容器进入 running 状态。"""
        deadline = time.time() + CONTAINER_START_TIMEOUT
        while time.time() < deadline:
            container.reload()
            if container.status == "running":
                # 再等一小段时间让内部进程就绪
                time.sleep(0.5)
                return
            if container.status in ("exited", "dead", "removing"):
                logs = container.logs(stdout=True, stderr=True, tail=50).decode("utf-8", errors="replace")
                raise RuntimeError(f"容器异常退出 (status={container.status}):\n{logs}")
            time.sleep(1)
        raise TimeoutError(f"容器在 {CONTAINER_START_TIMEOUT}s 内未能进入 running 状态")

    def _is_project_initialized(self) -> bool:
        """检查容器内 /workspace 是否已有 Flutter 工程结构。"""
        code, stdout, _ = self.run_command(
            "test -f pubspec.yaml && test -d lib && echo READY",
            timeout=10,
        )
        return code == 0 and "READY" in stdout

    def _init_flutter_project(self) -> None:
        """在容器内执行 flutter create --empty . 初始化工程。

        使用 --empty 避免生成计数器模板代码，保持工程干净。
        """
        logger.info("执行 flutter create --empty .  (容器内 /workspace)...")

        # 先清空 workspace 中的旧文件（保留 .gitignore 等无妨，flutter create 会覆盖）
        code, stdout, stderr = self.run_command(
            "flutter create --empty .",
            timeout=180,  # flutter create 可能较慢
        )
        if code != 0:
            error_msg = stderr or stdout
            # 尝试不带 --empty（某些旧版 Flutter 不支持）
            logger.warning("flutter create --empty 失败，尝试不带 --empty 标志...")
            code2, stdout2, stderr2 = self.run_command(
                "flutter create .",
                timeout=180,
            )
            if code2 != 0:
                raise RuntimeError(
                    f"Flutter 工程初始化失败:\n"
                    f"  stderr: {stderr2 or stderr}\n"
                    f"  stdout: {stdout2[-500:] or stdout[-500:]}"
                )
            logger.info("Flutter 工程初始化完成（fallback 模式）")
        else:
            logger.info("Flutter 工程初始化完成")

        # 验证关键文件已生成
        code, _, _ = self.run_command("test -f pubspec.yaml")
        if code != 0:
            raise RuntimeError("Flutter 工程初始化后未找到 pubspec.yaml")

        # 预编译依赖（flutter pub get + 预热编译缓存）
        logger.info("预编译 Flutter 依赖 (flutter pub get)...")
        code, stdout, stderr = self.run_command(
            "flutter pub get",
            timeout=120,
        )
        if code != 0:
            logger.warning("flutter pub get 失败: %s", (stderr or stdout)[:300])
            # 不抛异常——pub get 失败不影响后续 format/analyze
        else:
            logger.info("依赖预编译完成")
