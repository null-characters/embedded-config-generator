# ConfigGen

[![MIT License](https://img.shields.io/badge/License-MIT-green.svg)](https://choosealicense.com/licenses/mit/)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/Tests-28_passing-success.svg)]()

**嵌入式项目配置代码生成框架** — YAML 配置 + Jinja2 模板 → 自动生成 C 代码

---

## 演示效果

### 输入：YAML 配置

```yaml
# board.yml - 硬件资源定义
gpio:
  LED_RUN:
    port: GPIOA
    pin: 5
    mode: GPIO_MODE_OUTPUT_PP
```

```yaml
# project.yml - 项目特性配置
modules:
  led: true
  uart: true
```

### 输出：自动生成的 C 代码

```c
/* mid_config_autogen.h */
#define USE_LED
#define USE_UART

#define LED_RUN_PORT  GPIOA
#define LED_RUN_PIN   5
```

**一句话总结**：声明式配置 → 结构化代码，告别手写宏定义和 GPIO 初始化代码。

---

## 工作流程

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  board.yml      │     │  rules/         │     │  templates/     │
│  (硬件资源)      │────▶│  (校验+推导)     │────▶│  (Jinja2)       │
├─────────────────┤     ├─────────────────┤     ├─────────────────┤
│  project.yml    │     │  • Schema 校验   │     │  • .h.j2        │
│  (业务特性)      │     │  • 依赖推导      │     │  • .c.j2        │
│                 │     │  • 冲突检测      │     │                 │
└─────────────────┘     └─────────────────┘     └─────────────────┘
                                                        │
                                                        ▼
                                               ┌─────────────────┐
                                               │  *_autogen.c/h  │
                                               │  (生成的代码)    │
                                               └─────────────────┘
```

---

## 核心特性

| 特性 | 说明 |
|------|------|
| 🔀 **Board/Project 分层** | 硬件配置复用，业务配置独立 |
| ✅ **Schema 校验** | 类型/枚举/范围约束，配置错误提前发现 |
| 🔗 **依赖自动推导** | 启用模块自动推导所需外设和宏 |
| ⚠️ **资源冲突检测** | GPIO/ADC/USART 冲突自动报警 |
| 📦 **Overlay 叠加** | 小改版差异配置，避免复制整套文件 |

> 📖 **方案对比分析**：详见 [docs/COMPARISON.md](docs/COMPARISON.md)，对比手写配置、ConfigGen、Zephyr DeviceTree、STM32CubeMX 等方案的优劣。

---

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/null-characters/embedded-config-generator.git
cd embedded-config-generator
```

### 2. 安装依赖

```bash
pip install pyyaml jinja2
```

### 3. 运行示例

```bash
python3 tools/gen_config.py \
    --in examples/example_project/project.yml \
    --project demo
```

### 4. 查看生成结果

```bash
cat Mid/Prj/demo/mid_config_autogen.h
```

输出示例：
```c
#ifndef MID_CONFIG_AUTOGEN_H
#define MID_CONFIG_AUTOGEN_H

/* ======================== MCU 信息 ======================== */
#define MCU_NAME  "STM32F103C8"

/* ======================== 功能特性宏 ======================== */
#define USE_UART
#define USE_ADC

/* ======================== GPIO 定义 ======================== */
#define LED_RUN_PORT  GPIOA
#define LED_RUN_PIN   5
#define LED_RUN_MODE  GPIO_MODE_OUTPUT_PP

#endif /* MID_CONFIG_AUTOGEN_H */
```

---

## 目录结构

```
embedded-config-generator/
├── tools/
│   └── gen_config.py          # 生成脚本
├── rules/
│   ├── config_schema.yml      # Schema 校验规则
│   └── dependency_rules.yml   # 依赖推导规则
├── templates/
│   └── default/               # 默认模板
│       ├── mid_config_autogen.h.j2
│       ├── mid_config_autogen.c.j2
│       ├── bsp_config_autogen.h.j2
│       └── bsp_config_autogen.c.j2
├── examples/
│   └── example_project/       # 完整示例
│       ├── board.yml
│       └── project.yml
├── tests/
│   └── test_gen_config.py     # 单元测试 (28 cases)
└── README.md
```

---

## 配置详解

### Board 配置 (`board.yml`)

定义硬件资源，与具体硬件绑定：

```yaml
board: my_board
mcu: STM32F103C8

gpio:
  LED_RUN:                      # GPIO 名称（用户自定义）
    port: GPIOA                 # 端口
    pin: 5                      # 引脚号
    mode: GPIO_MODE_OUTPUT_PP   # 模式
    pull: GPIO_NOPULL           # 上下拉
    speed: GPIO_SPEED_FREQ_LOW  # 速度
    default: GPIO_PIN_RESET     # 默认状态

  KEY_USER:
    port: GPIOB
    pin: 3
    mode: GPIO_MODE_INPUT
    pull: GPIO_PULLUP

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

### Project 配置 (`project.yml`)

定义项目特性，引用板级配置：

```yaml
project: my_project
board_file: board.yml           # 相对路径引用

modules:                        # 模块使能
  led: true
  key: true
  uart: true

peripherals:                    # 外设使能
  usart: true
  adc: true

features:                       # 自定义功能宏
  DEBUG_MODE: true
```

---

## 核心原理

### 1. 配置分层架构

| 层级 | 文件 | 职责 | 变更频率 |
|------|------|------|----------|
| Board | `board.yml` | 硬件资源（GPIO/ADC/USART） | 低 |
| Project | `project.yml` | 业务特性与参数 | 高 |

**优势**：同一硬件平台可复用 Board 配置，多项目共享。

### 2. Schema 校验

```yaml
# rules/config_schema.yml
rules:
  - path: gpio.*.port
    type: string
    enum: [GPIOA, GPIOB, GPIOC, GPIOD]
    required: true
  - path: gpio.*.pin
    type: integer
    min: 0
    max: 15
    required: true
```

配置错误会在生成前被检测并报告。

### 3. 依赖推导

```yaml
# rules/dependency_rules.yml
module_implies:
  uart:
    peripherals: [usart]
    features: [USE_UART]
```

用户只需声明 `modules.uart: true`，系统自动启用 `usart` 外设和 `USE_UART` 宏。

### 4. 资源冲突检测

自动检测：
- GPIO 引脚复用冲突（同一 port+pin 重复定义）
- ADC rank 冲突（同一 rank 值重复）
- USART 配置重复（同一 USART 实例多次定义）

### 5. Overlay 叠加

```yaml
# project.yml
board_file: board.yml
board_overlays:
  - v1.1_changes.overlay.yml    # 小改版差异配置
```

Overlay 只包含变更部分，与基础配置深度合并。

---

## 模板开发

### 可用变量

| 变量 | 类型 | 说明 |
|------|------|------|
| `project` | string | 项目名称 |
| `board` | string | 板级名称 |
| `mcu` | string | MCU 型号 |
| `modules` | dict | 模块使能字典 |
| `peripherals` | dict | 外设使能字典 |
| `features` | dict | 功能特性字典 |
| `gpio` | dict | GPIO 配置 |
| `usart` | list | USART 配置 |
| `adc_channels` | dict | ADC 通道配置 |

### 模板示例

```jinja2
/* mid_config_autogen.h.j2 */
#ifndef MID_CONFIG_AUTOGEN_H
#define MID_CONFIG_AUTOGEN_H

/* 功能特性宏 */
{% for name, enabled in features.items() %}
{% if enabled %}
#define {{ name|upper }}
{% endif %}
{% endfor %}

/* GPIO 定义 */
{% for name, cfg in gpio.items() %}
#define {{ name }}_PORT  {{ cfg.port }}
#define {{ name }}_PIN   {{ cfg.pin }}
{% endfor %}

#endif
```

---

## 命令行参数

```bash
python3 tools/gen_config.py \
    --in <project.yml路径>      # 必填
    --project <项目名称>        # 可选：覆盖配置中的项目名
    --templates <模板名>        # 可选：模板目录名或绝对路径
```

---

## 测试

```bash
python3 tests/test_gen_config.py
```

测试覆盖：YAML 加载、Schema 校验、依赖推导、冲突检测、模板渲染。

---

## 许可证

MIT License