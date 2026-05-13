# ConfigGen - 嵌入式项目配置代码生成框架

## 概述

ConfigGen 是一套基于 **YAML 配置 + Jinja2 模板** 的嵌入式项目配置代码生成框架。通过声明式配置文件管理硬件资源和项目特性，自动生成 C 代码，实现配置与代码分离，减少人工维护成本和配置错误。

## 核心原理

### 1. 配置分层架构

采用 **Board/Project 分离** 的设计模式：

| 层级 | 文件 | 职责 | 变更频率 |
|------|------|------|----------|
| Board | `board.yml` | 硬件资源定义（GPIO/ADC/USART/PWM） | 低（硬件定型后基本不变） |
| Project | `project.yml` | 业务特性与参数配置 | 高（随项目需求变化） |

**优势**：
- 同一硬件平台可复用 Board 配置，多项目共享
- 硬件变更只需修改一处 Board 配置
- 业务逻辑与硬件解耦，便于移植

### 2. Schema 校验机制

在生成代码前，通过 `rules/config_schema.yml` 对配置进行结构校验：

```yaml
version: 1
rules:
  - path: project          # 必填字段
    type: string
    required: true
  - path: gpio.*.port      # GPIO 端口必须是枚举值
    type: string
    enum: [GPIOA, GPIOB, GPIOC, GPIOD]
    required: true
  - path: gpio.*.pin       # GPIO 引脚必须是整数 0-15
    type: integer
    min: 0
    max: 15
    required: true
```

**校验能力**：
- 类型检查（string/integer/boolean/list/dict）
- 必填字段校验
- 枚举值约束
- 数值范围约束

### 3. 依赖自动推导

通过 `rules/dependency_rules.yml` 定义模块与外设的依赖关系，启用模块时自动推导所需外设：

```yaml
module_implies:
  uart:
    peripherals: [usart]
    features: [USE_UART]
  adc_sample:
    peripherals: [adc]
    features: [USE_ADC]
```

**效果**：用户只需声明 `modules.uart: true`，系统自动启用 `usart` 外设和 `USE_UART` 宏。

### 4. 资源冲突检测

自动检测硬件资源配置冲突：
- **GPIO 引脚复用冲突**：同一 port+pin 被多次定义
- **ADC rank 冲突**：同一 ADC 通道 rank 值重复
- **USART 配置重复**：同一 USART 实例被多次定义

### 5. Overlay 叠加机制

支持小改版差异配置，避免复制整套配置：

```yaml
# project.yml
board: my_board_v1
board_overlays:
  - overlays/v1.1_changes.overlay.yml  # 相对路径
```

Overlay 文件只包含变更部分，生成时与基础配置深度合并。

## 目录结构

```
configgen_ex/
├── tools/
│   └── gen_config.py          # 生成入口脚本
├── rules/
│   ├── config_schema.yml      # 配置结构与字段约束定义
│   └── dependency_rules.yml   # 模块/特性依赖规则
├── configs/
│   ├── boards/                # 板级配置目录（用户配置存放处）
│   └── projects/              # 项目配置目录（用户配置存放处）
├── templates/
│   └── default/               # 默认模板（通用骨架）
│       ├── mid_config_autogen.h.j2
│       ├── mid_config_autogen.c.j2
│       ├── bsp_config_autogen.h.j2
│       └── bsp_config_autogen.c.j2
├── examples/
│   └── example_project/       # 完整示例
│       ├── board.yml
│       ├── project.yml
│       └── README.md
├── tests/
│   └── test_gen_config.py     # 单元测试
└── README.md
```

## 快速开始

### 1. 安装依赖

```bash
python3 -m pip install --user pyyaml jinja2
```

### 2. 运行示例

```bash
cd <项目根目录>
python3 configgen_ex/tools/gen_config.py \
    --in configgen_ex/examples/example_project/project.yml \
    --project example_project \
    --templates default
```

### 3. 查看生成结果

生成的文件位于：
- `Mid/Prj/<project>/mid_config_autogen.[ch]`
- `Bsp/Prj/<project>/bsp_config_autogen.[ch]`

## 新项目接入流程

### Step 1: 创建板级配置

在 `configs/boards/` 下创建 `<BOARD>.board.yml`：

```yaml
board: my_board
mcu: STM32F103C8

gpio:
  LED_RUN:
    port: GPIOA
    pin: 5
    mode: GPIO_MODE_OUTPUT_PP
    pull: GPIO_NOPULL
    speed: GPIO_SPEED_FREQ_LOW
    default: GPIO_PIN_RESET

usart:
  - name: USART1
    baud: 115200
    tx_port: GPIOA
    tx_pin: 9
    rx_port: GPIOA
    rx_pin: 10

adc_channels:
  vbat:
    channel: ADC_CHANNEL_1
    rank: 1
    sample: ADC_SAMPLETIME_28CYCLES_5
```

### Step 2: 创建项目配置

在 `configs/projects/` 下创建 `<PROJECT>.project.yml`：

```yaml
project: my_project
board: my_board  # 引用板级配置

modules:
  led: true
  uart: true

peripherals:
  usart: true
  adc: true
```

### Step 3: 运行生成命令

```bash
python3 configgen_ex/tools/gen_config.py \
    --in configgen_ex/configs/projects/my_project.project.yml \
    --project my_project \
    --templates default
```

### Step 4: 集成到工程

在 IDE/Keil 工程中：
1. 添加生成的 `*_autogen.c` 到编译列表
2. 业务代码通过 `#include "mid_config.h"` / `#include "bsp_config.h"` 引入
3. 手写逻辑放在 `mid_config.c/h`、`bsp_config.c/h`（非 autogen 文件）

## 配置文件详解

### Board 配置 (board.yml)

| 字段 | 类型 | 说明 |
|------|------|------|
| `board` | string | 板级名称标识 |
| `mcu` | string | MCU 型号 |
| `gpio` | dict | GPIO 引脚定义 |
| `usart` | list | USART 配置列表 |
| `adc_channels` | dict | ADC 通道配置 |
| `pwm` | dict | PWM 配置 |
| `afio` | dict | 复用功能配置 |

### Project 配置 (project.yml)

| 字段 | 类型 | 说明 |
|------|------|------|
| `project` | string | 项目名称 |
| `board` | string | 板级配置名称（通过名称引用） |
| `board_file` | string | 板级配置路径（相对路径引用） |
| `board_overlays` | list | Overlay 文件列表 |
| `modules` | dict | 模块使能开关 |
| `peripherals` | dict | 外设使能开关 |
| `features` | dict | 功能特性开关 |

### 引用方式

**方式一：通过名称引用**
```yaml
project: my_project
board: my_board  # 查找 configs/boards/my_board.board.yml
```

**方式二：通过路径引用**
```yaml
project: my_project
board_file: ../my_board/board.yml  # 相对于当前配置文件
```

## 模板开发

### 可用变量

| 变量 | 类型 | 说明 |
|------|------|------|
| `project` | string | 项目名称 |
| `board` | string | 板级名称 |
| `mcu` | string | MCU 型号 |
| `modules` | dict | 模块使能字典 |
| `peripherals` | dict | 外设使能字典 |
| `features` | dict | 功能特性字典（含推导结果） |
| `gpio` | dict | GPIO 配置字典 |
| `usart` | list | USART 配置列表 |
| `adc_channels` | dict | ADC 通道配置 |

### 模板示例

```jinja2
/* mid_config_autogen.h.j2 */
#ifndef MID_CONFIG_AUTOGEN_H
#define MID_CONFIG_AUTOGEN_H

/* ======================== 功能特性宏 ======================== */
{% for name, enabled in features.items() %}
{% if enabled %}
#define {{ name|upper }}
{% endif %}
{% endfor %}

/* ======================== GPIO 定义 ======================== */
{% for name, cfg in gpio.items() %}
#define {{ name }}_PORT  {{ cfg.port }}
#define {{ name }}_PIN   {{ cfg.pin }}
{% endfor %}

#endif /* MID_CONFIG_AUTOGEN_H */
```

## 命令行参数

```bash
python3 configgen_ex/tools/gen_config.py \
    --in <配置文件路径>      # 必填：project.yml 路径
    --project <项目名称>     # 可选：覆盖项目名称
    --templates <模板名>     # 可选：模板目录名或绝对路径
```

| 参数 | 必填 | 说明 |
|------|------|------|
| `--in` | 是 | project.yml 配置文件路径 |
| `--project` | 否 | 覆盖配置文件中的项目名称 |
| `--templates` | 否 | 模板目录名（相对于 templates/）或绝对路径，默认 `default` |

## 编辑范围说明

| 文件类型 | 可编辑 | 说明 |
|----------|--------|------|
| `configs/*.yml` | ✅ | 用户配置文件 |
| `configs/boards/*.yml` | ✅ | 板级配置 |
| `configs/projects/*.yml` | ✅ | 项目配置 |
| `*_autogen.c/h` | ❌ | 自动生成，勿手改 |
| `templates/*.j2` | ⚠️ | 仅需调整生成格式时修改 |

## 测试

```bash
cd configgen_ex
python3 tests/test_gen_config.py
```

测试覆盖：
- YAML 加载与合并
- Schema 校验
- 依赖推导
- 资源冲突检测
- 模板渲染

## 扩展指南

### 添加新的配置字段

1. 在 `rules/config_schema.yml` 添加字段约束
2. 在模板中引用新字段
3. 在配置文件中使用新字段

### 添加新的依赖规则

在 `rules/dependency_rules.yml` 中添加：

```yaml
module_implies:
  my_module:
    peripherals: [spi, gpio]
    features: [USE_MY_MODULE]
```

### 创建自定义模板

1. 在 `templates/` 下创建新目录（如 `stm32f4/`）
2. 复制并修改 `.j2` 模板文件
3. 使用 `--templates stm32f4` 指定模板

## 许可证

MIT License
