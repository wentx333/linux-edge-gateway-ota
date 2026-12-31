# Linux 边缘网关远程 OTA

这是一个可复现的嵌入式 Linux OTA 集成项目，使用 RAUC 对 A/B 系统分区进行原子更新，使用 Eclipse hawkBit 管理设备、发布更新和查询执行状态。项目针对远程交付设计，先在 QEMU x86_64 目标上完成端到端验证，再将 BSP、分区表和启动配置适配到客户网关。

## 项目交付目标

第一阶段交付一套可运行的远程更新 PoC，包含 Yocto 镜像和签名更新包构建、hawkBit 设备注册和更新分发、设备侧 RAUC 更新、A/B 分区切换、失败保护及操作文档。

当前提供的目标是 RAUC 社区维护的 `qemux86-64` GRUB 示例。它用于开发、联调和验收 OTA 控制流程。接入客户产品时，需要客户提供具体设备的 BSP、存储分区布局、启动链和可远程调试的样机，再据此完成硬件适配。

## 工作流程

```text
开发机上的 Yocto 构建
    ├── core-image-minimal，内置 RAUC、hawkBit updater 和版本验证程序
    └── qemu-demo-bundle.raucb，携带签名的 A/B 系统更新

hawkBit + MySQL
    ├── 管理设备、目标令牌和版本分发
    └── 记录设备下载、安装与执行状态

QEMU 网关
    ├── rauc-hawkbit-updater 通过 DDI 获取更新
    ├── RAUC 校验签名并写入非活动系统分区
    ├── GRUB 切换启动分区
    ├── /data 独立于 A/B 根分区，保存设备配置和 token
    └── boot-complete.target 到达后由 RAUC 确认新槽位
```

## 项目结构

- `kas-rauc-qemu.yml` 固定 Yocto Scarthgap、RAUC 与 RAUC 社区 QEMU layer 的源码提交；构建脚本使用 KAS 5.5。
- `meta-remote-ota` 是本项目新增的 Yocto layer，负责安装 updater、安全配置入口和演示版本验证程序，并为 systemd 自带的 `boot-complete.target` 增加网络就绪依赖。`kas-rauc-qemu.yml` 禁止 WIC 重复改写 `fstab`，让初始 `.wic` 与 RAUC 更新包中的 rootfs tar 共用相同的 `/data`、`/rescue` 挂载配置。
- `scripts/yocto-build.sh` 在 Linux 或 Colima Linux VM 中运行 KAS。
- `scripts/hawkbit.py` 使用 Python 标准库调用 hawkBit 管理 API，完成目标注册、更新包上传、分发和状态查询。
- `compose.yaml` 启动 hawkBit 1.2.2 和 MySQL 8.0。
- `scripts/provision-qemu-demo.sh` 把本地目标令牌安全文件传给正在运行的 QEMU 演示设备，并启用 updater。
- `scripts/package-delivery.sh` 只打包源码、只读演示镜像、指定版本的更新包和校验值，不包含 `.env`、目标令牌或 QEMU 运行副本。
- `docs/商业化交付方案.md` 说明远程评估、单型号 PoC、量产维护的客户条件、验收范围与利润核算方法。
- `docs/首单PoC范围模板.md` 可用于填写具体客户型号、远程测试条件、验收项目和报价里程碑。
- `docs/远程OTA服务介绍.md` 是可直接用于客户沟通的服务范围说明。
- `docs/开源项目改造记录.md` 列出锁定的上游项目和本项目的适配、扩展内容。
- `docs/开源许可证与源码交付.md` 说明顶层许可范围、镜像许可证核对和二进制再分发前的源码义务。
- `docs/客户设备落地清单.md` 给出真实设备移植所需资料、步骤和单型号 PoC 验收表。
- `docs/构建排错与工程记录.md` 记录 macOS/Colima 首次构建遇到的问题、修复方法和远程交付边界。

交付压缩包保留锁定清单和本项目 Yocto layer。首次构建时由 KAS 检出清单指定的上游层。轻量测试所需的 QEMU 分区布局、`fstab` 与 RAUC 配置参考文件及其 MIT 许可放在 `tests/fixtures/`，因此解压后无需先下载 Yocto 上游代码即可运行单元测试。

## 构建环境

macOS 可使用 Colima。脚本会为 Colima Linux VM 安装 Yocto 构建依赖和 KAS，并将 BitBake 临时目录放在 Linux ext4 数据盘上。这样可以避免 Yocto 临时工具在 macOS 共享目录上的执行权限问题。Ubuntu 24.04 会在每次 KAS 命令期间临时允许 BitBake 使用非特权用户命名空间，命令结束时恢复该 VM 的原设置。Apple 芯片会使用本机 ARM64 Java 运行 hawkBit。Dockerfile 从 hawkBit 官方 1.2.2 镜像复制应用文件，因此不需要用 x86_64 仿真启动 Java。

Colima 默认分配 4 个 CPU、8 GB 内存和 100 GB 磁盘。资源充足时可以在首次启动或停止 Colima 后调整，例如 `REMOTE_OTA_COLIMA_CPUS=6 REMOTE_OTA_COLIMA_MEMORY=8 ./scripts/build-image.sh`。已运行的虚拟机不会因环境变量改变而自动调整资源。

首次完整构建需要稳定网络和较多磁盘空间，建议预留至少 80 GB。Colima 的数据盘会扩容到 100 GB，BitBake 临时文件和共享状态缓存放在 `/mnt/lima-colima/remote-ota-build/`，下载缓存放在项目的 `build/downloads/`。这些构建目录不属于交付源代码，打包时应排除。

## 快速开始

在项目目录执行以下命令。生成的 `.env` 保存本地管理密码，不要发给客户或放入版本库。

```sh
python3 -m unittest discover -s tests -v
./scripts/init-server-env.sh
./scripts/start-hawkbit.sh
./scripts/build-image.sh
```

首次构建会固定并检出清单中的上游提交，然后构建 `core-image-minimal` 和初始 `qemu-demo-bundle`。需要上传的 `.raucb` 和供本机检查的 `.wic` 会复制到 `build/artifacts/qemux86-64/`，同时复制 Yocto 许可证清单和可用的 SPDX 镜像报告。完整临时构建树保留在 Colima 数据盘。

访问 [hawkBit 管理界面](http://localhost:8080) 时，用户名为 `admin`，密码保存在本地 `.env`。Swagger API 页面通常位于 [hawkBit API 文档](http://localhost:8080/swagger-ui/index.html)。Compose 默认只把服务端口绑定到本机回环地址。需要远程管理时，应先配置 HTTPS 反向代理和访问控制，不要直接把这个 HTTP 端口暴露到公网或办公网。

## 运行 QEMU 设备

启动演示设备需要一个独立终端。运行期间保持终端开启。默认 SSH 转发端口为 2222，请确保这个端口没有被其他 QEMU 实例占用。

启动脚本会把初始 `.wic` 复制到 `build/runtime/`，QEMU 运行时只修改这个临时副本。设备 token 和升级后的系统状态会留在该目录中，发布交付包时不要包含它。

ARM64 宿主（包括 Apple Silicon 上的 Colima）会让启动脚本追加 `-cpu max -smp 1`，保留镜像所需的 x86_64 指令集并避免多 vCPU 软件模拟的启动延迟。此时 `qemux86-64` 完全通过 TCG 软件模拟运行，速度与真实 x86 网关不同。

```sh
./scripts/run-qemu.sh
```

创建一个 hawkBit 目标。命令会生成随机令牌并以仅当前用户可读的权限保存在 `build/<目标ID>-token.txt`。也可以通过 `--token-file` 指定路径。

```sh
./scripts/hawkbit.sh create-target --id qemu-gateway-001 --demo-polling
```

`--demo-polling` 会修改当前 hawkBit 服务的全局轮询间隔，只对独立演示服务使用。生产服务应在管理平台按设备规模和网络条件设置轮询策略。

在另一个终端把设备令牌写入 QEMU 并启用 updater。

```sh
./scripts/provision-qemu-demo.sh qemu-gateway-001
```

配置程序会确认 `/data` 已挂载，再把设备专属配置写入 `/data/rauc-hawkbit-updater/config.conf`，权限为 `0640`，属主为 `root:rauc-hawkbit`。Updater 在两个 A/B 根文件系统中均处于启用状态，但只有在 `/data` 挂载且凭据文件存在时才会启动。`/etc/rauc-hawkbit-updater/config.conf` 是指向持久配置的符号链接，所以切换系统槽位后设备仍能连接 hawkBit。令牌留在 QEMU 运行镜像的独立数据分区，不会写入交付用的初始 `.wic`。

默认令牌文件为 `build/qemu-gateway-001-token.txt`。该演示在隔离的本机虚拟网络内使用 HTTP，所以脚本显式传入 `--insecure-demo`。该选项会关闭 TLS 和证书验证，仅供本地 QEMU 实验。交付设备必须使用 HTTPS、有效证书校验和设备专属令牌。

## 发布和验证更新

先构建一个版本号不同的更新包。示例会把版本 `1.0.5` 同时写入 RAUC bundle 版本和设备上的 `remote-ota-demo-version` 程序，便于验收确认更新确实改变了系统内容。

```sh
./scripts/build-bundle.sh 1.0.5
```

发布签名包并分发到设备目标。

```sh
./scripts/hawkbit.sh publish \
  --target qemu-gateway-001 \
  --version 1.0.5 \
  --bundle build/artifacts/qemux86-64/qemu-demo-bundle-qemux86-64-1.0.5.raucb
```

上传命令会打印 hawkBit action ID。设备在轮询周期内下载更新，RAUC 校验签名后写入非活动系统槽位，并按演示配置重启。查询 hawkBit action 状态。

```sh
./scripts/hawkbit.sh status --target qemu-gateway-001 --action ACTION_ID
```

也可以通过 QEMU SSH 转发检查槽位和演示版本。

```sh
LIMA_HOME="$HOME/.colima/_lima" colima ssh -- \
  ssh -p 2222 -o StrictHostKeyChecking=no root@127.0.0.1 \
  'rauc status; remote-ota-demo-version; test -L /etc/rauc-hawkbit-updater/config.conf; test -f /data/rauc-hawkbit-updater/config.conf; stat -c "%a %U:%G" /data/rauc-hawkbit-updater/config.conf; systemctl is-active rauc-hawkbit-updater.service; journalctl -u rauc-hawkbit-updater --no-pager -n 60'
```

验收重点是设备显示 `Remote OTA demo version 1.0.5`，`rauc status` 表明新系统槽位已启动，hawkBit action 进入成功状态。也应查看 updater 日志，确认设备端实际从 hawkBit 下载了更新。

演示镜像复用 systemd 自带的 `boot-complete.target`，并通过 Yocto drop-in 让该 target 等待 `network-online.target`。RAUC 的 mark-good 服务据此延后确认启动槽位。QEMU 中的这条依赖只验证系统启动与联网顺序。真实产品还应把槽位确认接到自身应用健康检查之后，避免仅凭系统服务启动就确认新系统。

通过验收后，可以生成源码和演示产物交付压缩包。命令会检查压缩包中没有私密配置文件，并为镜像及更新包生成 SHA-256：

```sh
./scripts/package-delivery.sh 1.0.5
```

压缩包输出到 `dist/Linux边缘网关远程OTA-1.0.5.zip`，并在旁边生成 `.zip.sha256` 校验文件。它保留与 README 相同的 `build/artifacts/qemux86-64/` 路径，方便直接运行 demo。

## 失败测试建议

在客户硬件适配阶段，至少执行以下测试并保留串口日志和 hawkBit action 结果。

1. 安装正常签名包，确认设备切换到备用槽位并重新上线。
2. 篡改包内容后安装，确认 RAUC 拒绝无效签名且当前槽位仍可启动。
3. 在下载期间断开网络，确认 updater 重试并最终能继续获取更新。
4. 在客户可控的测试设备上模拟升级重启失败，确认启动程序回退到上一有效槽位。
5. 设备升级成功后，再发布一个版本，验证连续 A/B 切换和状态上报。
6. A/B 切换后确认 updater 服务重新运行，`/data/rauc-hawkbit-updater/config.conf` 仍存在，设备继续向 hawkBit 上报。不要把该文件内容复制到日志或验收记录。

本次 QEMU 篡改数据测试中，RAUC 拒绝了损坏包并将非活动 A 槽标记为 `bad`。RAUC 服务内仍有 tar 解包子进程，导致下一次更新提示目标分区已经挂载。确认当前槽位仍为 `booted` 且 `good`、失败 action 已结束后，在实验设备上运行 `systemctl restart rauc.service` 清理失败安装状态，再发布递增版本重试。不要卸载活动根分区，也不要在仍有安装任务时重启 RAUC。客户设备适配时，必须针对客户使用的 RAUC 版本单独验证失败清理与重试流程。

不要在生产设备上通过拔电测试。客户样机需要串口或其他救援路径，先在实验台完成电源故障和存储故障测试。

## 远程交付边界

项目适合已有 Linux 网关、能提供 SSH 或串口远程访问，并且启动链支持 A/B 或可通过软件改造为 A/B 的设备团队。开始收费 PoC 前，需要客户确认以下材料和配合条件。

- SoC、主板型号、Yocto 或发行版版本、BSP 仓库和当前系统镜像。
- eMMC、SSD 或 NAND 的分区表与容量，启动固件和启动参数。
- 能够远程进入的测试设备，或客户现场人员按远程指导连接串口、执行断电及恢复步骤。
- 测试网络可访问的 HTTPS 服务地址、证书信任链、更新窗口和回滚验收标准。
- 客户生成并保管的产品签名私钥。生产私钥不得放入此仓库、开发机镜像或 hawkBit 服务。

真实设备适配时，设备侧命令可为每种型号设置 hawkBit 设备属性，例如：

```sh
remote-ota-provision \
  --server ota.example.com:443 \
  --target gateway-serial-001 \
  --token-file /run/secrets/gateway-token \
  --product "Factory Edge Gateway" \
  --model GW-410 \
  --hw-revision pcb-r2 \
  --channel stable
```

省略 `--insecure-demo` 时默认启用 HTTPS 和证书校验。客户 BSP 仍需适配启动器、分区和密钥信任链。

建议从单一型号、少量设备和一条稳定发布链路开始，交付设备适配 layer、分区及启动配置、签名和发布流程、异常测试记录、部署与运维手册。客户硬件和启动链尚未明确前，不把 QEMU 验证描述成目标板验证。

## 安全与生产配置

- RAUC 社区仓库自带的示例密钥只用于本地演示，不能用于客户产品。生产环境应由客户创建和保管独立 CA 与签名密钥，最好使用离线签名机或 HSM。
- `scripts/provision-qemu-demo.sh` 为方便本地测试开启不安全 HTTP。正式设备必须使用 HTTPS，打开证书验证，并按设备轮换令牌。
- `.env`、目标令牌、`.pem`、`.key` 和 `.raucb` 已加入忽略列表。提交或分享前仍应检查压缩包和日志没有包含凭据或私钥。
- 本地 Compose 配置只用于开发和验收。客户环境部署 hawkBit 前，还要完成 TLS 入口、备份恢复、数据库维护、访问控制、监控与升级策略配置。

## 上游来源与许可证

- [RAUC](https://github.com/rauc/rauc) 提供嵌入式 Linux 更新框架，核心按 LGPL-2.1-or-later 授权。
- [meta-rauc](https://github.com/rauc/meta-rauc) 提供 RAUC Yocto 集成层，按 MIT 授权。
- [meta-rauc-community](https://github.com/rauc/meta-rauc-community) 提供 QEMU x86_64 GRUB A/B 示例，按 MIT 授权。
- [rauc-hawkbit-updater](https://github.com/rauc/rauc-hawkbit-updater) 连接 RAUC 与 hawkBit DDI，按 LGPL-2.1-only 授权。
- [Eclipse hawkBit](https://github.com/eclipse-hawkbit/hawkbit) 提供设备更新管理服务，按 EPL-2.0 授权。
- 本项目新增配置、脚本和演示程序使用 MIT License。完整镜像仍须按 Yocto 每个软件包的许可证清单进行分发检查。
