#!/usr/bin/env python3
"""
Generate *_autogen.c/h from YAML config.
Usage:
  python configgen_ex/tools/gen_config.py --in configgen_ex/configs/projects/example.project.yml --project example --templates example
"""

import argparse
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml
from jinja2 import Environment, FileSystemLoader

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIGGEN_ROOT = PROJECT_ROOT / "configgen_ex"
TEMPLATE_DIR = CONFIGGEN_ROOT / "templates"
DEFAULT_TEMPLATE_DIR = TEMPLATE_DIR / "default"
RULES_DIR = CONFIGGEN_ROOT / "rules"
DEFAULT_SCHEMA_PATH = RULES_DIR / "config_schema.yml"
DEFAULT_DEP_RULES_PATH = RULES_DIR / "dependency_rules.yml"


def load_config(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_template_dir(arg: Optional[str]) -> Path:
    if not arg:
        return DEFAULT_TEMPLATE_DIR
    raw = arg.lstrip("/\\")
    candidate = Path(arg)
    if candidate.is_absolute() and candidate.exists():
        return candidate.resolve()
    under_default = (TEMPLATE_DIR / raw).resolve()
    if under_default.exists():
        return under_default
    rel_to_root = (PROJECT_ROOT / raw).resolve()
    if rel_to_root.exists():
        return rel_to_root
    raise FileNotFoundError(f"模板目录不存在: {arg}")


def load_schema(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"配置校验规则不存在: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_dependency_rules(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"依赖规则不存在: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _iter_values_by_path(data: Any, path: str):
    parts = [p for p in path.split(".") if p]
    def walk(current: Any, idx: int):
        if idx >= len(parts):
            yield current
            return
        token = parts[idx]
        if token == "*":
            if isinstance(current, dict):
                for v in current.values():
                    yield from walk(v, idx + 1)
            return
        if token.endswith("[]"):
            key = token[:-2]
            if key:
                if not isinstance(current, dict) or key not in current:
                    return
                seq = current[key]
            else:
                seq = current
            if isinstance(seq, list):
                for item in seq:
                    yield from walk(item, idx + 1)
            return
        if isinstance(current, dict) and token in current:
            yield from walk(current[token], idx + 1)
    yield from walk(data, 0)


def _path_exists(data: Any, path: str) -> bool:
    try:
        next(_iter_values_by_path(data, path))
        return True
    except StopIteration:
        return False


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_type(value: Any, expected: str) -> bool:
    if expected == "string": return isinstance(value, str)
    if expected == "int": return _is_int(value)
    if expected == "number": return _is_number(value)
    if expected == "boolean": return isinstance(value, bool)
    if expected == "map": return isinstance(value, dict)
    if expected == "array": return isinstance(value, list)
    if expected == "int_or_string": return _is_int(value) or isinstance(value, str)
    return True


def validate_schema(raw: Dict[str, Any], schema: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    rules = schema.get("rules", [])
    for rule in rules:
        path = rule.get("path")
        if not path: continue
        required = bool(rule.get("required", False))
        expected = rule.get("type")
        enum_vals = rule.get("enum")
        if required and not _path_exists(raw, path):
            errors.append(f"缺少必填字段: {path}")
            continue
        for val in _iter_values_by_path(raw, path):
            if val is None:
                if required: errors.append(f"必填字段为空: {path}")
                continue
            if expected and not _validate_type(val, expected):
                errors.append(f"字段类型错误: {path} 期望 {expected}，实际 {type(val).__name__}")
                continue
            if enum_vals and val not in enum_vals:
                errors.append(f"字段取值非法: {path}={val}，允许值: {enum_vals}")
    return errors


def _normalize_pin(pin: Any) -> str:
    if isinstance(pin, str):
        if pin.startswith("GPIO_PIN_"): return pin.replace("GPIO_PIN_", "")
        return pin
    return str(pin)


def check_resource_conflicts(raw: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    gpio = raw.get("gpio", {})
    gpio_used: Dict[str, str] = {}
    if isinstance(gpio, dict):
        for name, g in gpio.items():
            if not isinstance(g, dict): continue
            port = g.get("port")
            pin = g.get("pin")
            if port is None or pin is None: continue
            key = f"{port}:{_normalize_pin(pin)}"
            if key in gpio_used:
                errors.append(f"GPIO 引脚冲突: {name} 与 {gpio_used[key]} 复用 {key}")
            else:
                gpio_used[key] = name
    adc_channels = raw.get("adc_channels", {})
    adc_rank_used: Dict[int, str] = {}
    if isinstance(adc_channels, dict):
        for name, ch in adc_channels.items():
            if not isinstance(ch, dict): continue
            rank = ch.get("rank")
            if not _is_int(rank): continue
            if rank in adc_rank_used:
                errors.append(f"ADC rank 冲突: {name} 与 {adc_rank_used[rank]} 均为 {rank}")
            else:
                adc_rank_used[rank] = name
    usart_list = raw.get("usart", [])
    usart_used: Dict[str, int] = {}
    if isinstance(usart_list, list):
        for idx, item in enumerate(usart_list):
            if not isinstance(item, dict): continue
            name = item.get("name")
            if not name: continue
            if name in usart_used:
                errors.append(f"USART 配置重复: {name} 出现在索引 {usart_used[name]} 与 {idx}")
            else:
                usart_used[name] = idx
    return errors


def _deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, val in overlay.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(val, dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


def _resolve_config_path(path_str: str, base_dir: Path) -> Path:
    candidate = Path(path_str)
    if candidate.is_absolute() and candidate.exists(): return candidate
    rel_to_base = (base_dir / path_str).resolve()
    if rel_to_base.exists(): return rel_to_base
    rel_to_configs = (CONFIGGEN_ROOT / "configs" / path_str).resolve()
    if rel_to_configs.exists(): return rel_to_configs
    raise FileNotFoundError(f"配置文件不存在: {path_str}")


def merge_config_layers(raw: Dict[str, Any], cfg_path: Path) -> Dict[str, Any]:
    if "board" in raw or "board_file" in raw:
        if "board_file" in raw:
            board_path = _resolve_config_path(raw["board_file"], cfg_path.parent)
        else:
            board_name = raw.get("board")
            if not board_name: raise ValueError("project 配置缺少 board 字段")
            board_path = CONFIGGEN_ROOT / "configs" / "boards" / f"{board_name}.board.yml"
        board_raw = load_config(board_path)
        board_overlays = raw.get("board_overlays", [])
        if isinstance(board_overlays, list):
            for overlay in board_overlays:
                overlay_path = _resolve_config_path(overlay, cfg_path.parent)
                overlay_raw = load_config(overlay_path)
                board_raw = _deep_merge(board_raw, overlay_raw)
        return _deep_merge(board_raw, raw)
    raise ValueError("请使用 project.yml 并通过 board/board_file 指定板级配置")


def apply_dependency_rules(raw: Dict[str, Any], rules: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    module_defaults = rules.get("module_defaults", {})
    peripheral_defaults = rules.get("peripheral_defaults", {})
    default_enable = rules.get("default_enable_when_missing", {})
    modules_raw = raw.get("modules")
    if modules_raw is None:
        if default_enable.get("modules", False):
            modules = {k: True for k in module_defaults}
        else:
            modules = dict(module_defaults)
    else:
        modules = {**module_defaults, **modules_raw}
    peripherals_raw = raw.get("peripherals")
    if peripherals_raw is None:
        if default_enable.get("peripherals", False):
            peripherals = {k: True for k in peripheral_defaults}
        else:
            peripherals = dict(peripheral_defaults)
    else:
        peripherals = {**peripheral_defaults, **peripherals_raw}
    features = raw.get("features", {})
    feature_implies = rules.get("feature_implies", {})
    for feat, implies in feature_implies.items():
        if features.get(feat):
            for m in implies.get("modules", []): modules[m] = True
            for p in implies.get("peripherals", []): peripherals[p] = True
    module_implies = rules.get("module_implies", {})
    changed = True
    while changed:
        changed = False
        for mod, implies in module_implies.items():
            if modules.get(mod):
                for m in implies.get("modules", []):
                    if not modules.get(m): modules[m] = True; changed = True
                for p in implies.get("peripherals", []):
                    if not peripherals.get(p): peripherals[p] = True; changed = True
    return modules, peripherals, features


def derive_context(raw: Dict[str, Any], dependency_rules: Dict[str, Any]) -> Dict[str, Any]:
    modules, peripherals, features = apply_dependency_rules(raw, dependency_rules)
    return {
        "project": raw.get("project"),
        "features": features,
        "modules": modules,
        "peripherals": peripherals,
        "gpio": raw.get("gpio", {}),
        "adc_channels": raw.get("adc_channels", {}),
        "usart": raw.get("usart", []),
        "pwm": raw.get("pwm", {}),
        "afio": raw.get("afio", {}),
    }


def render(template_name: str, context: Dict[str, Any], template_dir: Path) -> str:
    env = Environment(loader=FileSystemLoader(str(template_dir)), trim_blocks=False, lstrip_blocks=False, keep_trailing_newline=True)
    template = env.get_template(template_name)
    content = template.render(**context)
    if content and not content.endswith('\n'): content += '\n'
    return content


def write_if_changed(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    old = None
    if path.exists(): old = path.read_text(encoding="utf-8")
    if old != content: path.write_text(content, encoding="utf-8")


def generate_mid(context: Dict[str, Any], template_dir: Path) -> None:
    project = context["project"]
    out_dir = PROJECT_ROOT / "Mid" / "Prj" / project
    write_if_changed(out_dir / "mid_config_autogen.h", render("mid_config_autogen.h.j2", context, template_dir))
    write_if_changed(out_dir / "mid_config_autogen.c", render("mid_config_autogen.c.j2", context, template_dir))


def generate_bsp(context: Dict[str, Any], template_dir: Path) -> None:
    project = context["project"]
    out_dir = PROJECT_ROOT / "Bsp" / "Prj" / project
    write_if_changed(out_dir / "bsp_config_autogen.h", render("bsp_config_autogen.h.j2", context, template_dir))
    write_if_changed(out_dir / "bsp_config_autogen.c", render("bsp_config_autogen.c.j2", context, template_dir))


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate project config files")
    parser.add_argument("--in", dest="config", required=True, help="Path to YAML config")
    parser.add_argument("--project", dest="project", help="Override project name")
    parser.add_argument("--templates", dest="templates", help="模板目录名或路径")
    args = parser.parse_args()
    cfg_path = (Path(args.config)).resolve()
    template_dir = resolve_template_dir(args.templates)
    raw = load_config(cfg_path)
    merged_raw = merge_config_layers(raw, cfg_path)
    if args.project: merged_raw["project"] = args.project
    schema = load_schema(DEFAULT_SCHEMA_PATH)
    schema_errors = validate_schema(merged_raw, schema)
    conflict_errors = check_resource_conflicts(merged_raw)
    all_errors = schema_errors + conflict_errors
    if all_errors:
        formatted = "\n".join([f"- {err}" for err in all_errors])
        raise ValueError(f"配置校验失败:\n{formatted}")
    dep_rules = load_dependency_rules(DEFAULT_DEP_RULES_PATH)
    context = derive_context(merged_raw, dep_rules)
    generate_mid(context, template_dir)
    generate_bsp(context, template_dir)
    print(f"Generated config for {context['project']} using templates in {template_dir}")


if __name__ == "__main__":
    try:
        main()
    except ImportError as e:
        print(f"Error: Missing required module. {e}")
        print("Please install: pip install pyyaml jinja2")
        exit(1)
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        exit(1)