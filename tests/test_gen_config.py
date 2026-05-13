#!/usr/bin/env python3
"""Unit tests for configgen_ex"""

import sys
import tempfile
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

import gen_config as gc


class TestValidateType:
    """测试类型校验函数"""
    
    def test_string(self):
        assert gc._validate_type("hello", "string") == True
        assert gc._validate_type(123, "string") == False
    
    def test_int(self):
        assert gc._validate_type(42, "int") == True
        assert gc._validate_type(42.0, "int") == False
        assert gc._validate_type(True, "int") == False  # bool 不是 int
    
    def test_number(self):
        assert gc._validate_type(42, "number") == True
        assert gc._validate_type(3.14, "number") == True
        assert gc._validate_type(True, "number") == False
    
    def test_boolean(self):
        assert gc._validate_type(True, "boolean") == True
        assert gc._validate_type(False, "boolean") == True
        assert gc._validate_type(1, "boolean") == False
    
    def test_map(self):
        assert gc._validate_type({"a": 1}, "map") == True
        assert gc._validate_type([1, 2], "map") == False
    
    def test_array(self):
        assert gc._validate_type([1, 2, 3], "array") == True
        assert gc._validate_type({"a": 1}, "array") == False
    
    def test_int_or_string(self):
        assert gc._validate_type(42, "int_or_string") == True
        assert gc._validate_type("GPIO_PIN_5", "int_or_string") == True
        assert gc._validate_type(3.14, "int_or_string") == False


class TestPathExists:
    """测试路径存在检查"""
    
    def test_simple_path(self):
        data = {"project": "test", "mcu": "STM32F103"}
        assert gc._path_exists(data, "project") == True
        assert gc._path_exists(data, "mcu") == True
        assert gc._path_exists(data, "nonexistent") == False
    
    def test_nested_path(self):
        data = {"gpio": {"LED": {"port": "GPIOA"}}}
        assert gc._path_exists(data, "gpio.LED.port") == True
        assert gc._path_exists(data, "gpio.LED.pin") == False
    
    def test_wildcard(self):
        data = {"gpio": {"LED1": {"pin": 5}, "LED2": {"pin": 6}}}
        assert gc._path_exists(data, "gpio.*.pin") == True


class TestIterValuesByPath:
    """测试路径值迭代"""
    
    def test_simple(self):
        data = {"project": "test"}
        result = list(gc._iter_values_by_path(data, "project"))
        assert result == ["test"]
    
    def test_wildcard(self):
        data = {"gpio": {"LED1": {"pin": 5}, "LED2": {"pin": 6}}}
        result = list(gc._iter_values_by_path(data, "gpio.*.pin"))
        assert sorted(result) == [5, 6]
    
    def test_array(self):
        data = {"usart": [{"name": "USART1"}, {"name": "USART2"}]}
        result = list(gc._iter_values_by_path(data, "usart[].name"))
        assert result == ["USART1", "USART2"]


class TestValidateSchema:
    """测试 Schema 校验"""
    
    def test_valid_config(self):
        raw = {
            "project": "test_project",
            "mcu": "STM32F103",
            "gpio": {
                "LED": {"port": "GPIOA", "pin": 5, "mode": "OUTPUT", "pull": "NOPULL", "speed": "LOW", "default": "RESET"}
            }
        }
        schema = {"rules": [
            {"path": "project", "type": "string", "required": True},
            {"path": "mcu", "type": "string", "required": True},
            {"path": "gpio", "type": "map", "required": True},
        ]}
        errors = gc.validate_schema(raw, schema)
        assert errors == []
    
    def test_missing_required(self):
        raw = {"project": "test"}
        schema = {"rules": [
            {"path": "project", "type": "string", "required": True},
            {"path": "mcu", "type": "string", "required": True},
        ]}
        errors = gc.validate_schema(raw, schema)
        assert len(errors) == 1
        assert "mcu" in errors[0]
    
    def test_wrong_type(self):
        raw = {"project": 123}  # should be string
        schema = {"rules": [
            {"path": "project", "type": "string", "required": True},
        ]}
        errors = gc.validate_schema(raw, schema)
        assert len(errors) == 1
        assert "类型错误" in errors[0]


class TestCheckResourceConflicts:
    """测试资源冲突检测"""
    
    def test_no_conflict(self):
        raw = {
            "gpio": {
                "LED1": {"port": "GPIOA", "pin": 5},
                "LED2": {"port": "GPIOA", "pin": 6},
            }
        }
        errors = gc.check_resource_conflicts(raw)
        assert errors == []
    
    def test_gpio_conflict(self):
        raw = {
            "gpio": {
                "LED1": {"port": "GPIOA", "pin": 5},
                "LED2": {"port": "GPIOA", "pin": 5},  # 冲突！
            }
        }
        errors = gc.check_resource_conflicts(raw)
        assert len(errors) == 1
        assert "GPIO 引脚冲突" in errors[0]
    
    def test_adc_rank_conflict(self):
        raw = {
            "adc_channels": {
                "VBAT": {"channel": "ADC_CHANNEL_1", "rank": 1},
                "VOUT": {"channel": "ADC_CHANNEL_2", "rank": 1},  # 冲突！
            }
        }
        errors = gc.check_resource_conflicts(raw)
        assert len(errors) == 1
        assert "ADC rank 冲突" in errors[0]
    
    def test_usart_duplicate(self):
        raw = {
            "usart": [
                {"name": "USART1", "baud": 115200},
                {"name": "USART1", "baud": 9600},  # 重复！
            ]
        }
        errors = gc.check_resource_conflicts(raw)
        assert len(errors) == 1
        assert "USART 配置重复" in errors[0]


class TestDeepMerge:
    """测试深度合并"""
    
    def test_simple_override(self):
        base = {"a": 1, "b": 2}
        overlay = {"b": 3, "c": 4}
        result = gc._deep_merge(base, overlay)
        assert result == {"a": 1, "b": 3, "c": 4}
    
    def test_nested_merge(self):
        base = {"gpio": {"LED1": {"pin": 5}, "LED2": {"pin": 6}}}
        overlay = {"gpio": {"LED1": {"pin": 7}}}  # 只覆盖 LED1
        result = gc._deep_merge(base, overlay)
        assert result["gpio"]["LED1"]["pin"] == 7
        assert result["gpio"]["LED2"]["pin"] == 6  # 保留


class TestApplyDependencyRules:
    """测试依赖规则应用"""
    
    def test_feature_implies_module(self):
        raw = {"features": {"use_uart": True}}
        rules = {
            "module_defaults": {"uart": False, "led": False},
            "peripheral_defaults": {"usart": False},
            "feature_implies": {
                "use_uart": {"modules": ["uart"], "peripherals": ["usart"]}
            }
        }
        modules, peripherals, features = gc.apply_dependency_rules(raw, rules)
        assert modules["uart"] == True
        assert peripherals["usart"] == True
    
    def test_module_implies_peripheral(self):
        raw = {"modules": {"uart": True}}
        rules = {
            "module_defaults": {"uart": False},
            "peripheral_defaults": {"usart": False, "dma": False},
            "module_implies": {
                "uart": {"peripherals": ["usart"]}
            }
        }
        modules, peripherals, features = gc.apply_dependency_rules(raw, rules)
        assert peripherals["usart"] == True
        assert peripherals["dma"] == False  # 未被推导
    
    def test_transitive_dependency(self):
        """测试传递依赖：uart -> usart -> dma"""
        raw = {"modules": {"uart": True}}
        rules = {
            "module_defaults": {"uart": False, "dma_driver": False},
            "peripheral_defaults": {"usart": False, "dma": False},
            "module_implies": {
                "uart": {"peripherals": ["usart"]},
                "dma_driver": {"peripherals": ["dma"]}
            }
        }
        modules, peripherals, features = gc.apply_dependency_rules(raw, rules)
        assert peripherals["usart"] == True


class TestNormalizePin:
    """测试引脚名称标准化"""
    
    def test_int_pin(self):
        assert gc._normalize_pin(5) == "5"
    
    def test_string_pin(self):
        assert gc._normalize_pin("GPIO_PIN_5") == "5"
        assert gc._normalize_pin("5") == "5"


class TestDeriveContext:
    """测试上下文构建"""
    
    def test_basic_context(self):
        raw = {
            "project": "test_project",
            "modules": {"led": True},
            "peripherals": {"usart": True},
            "gpio": {"LED": {"port": "GPIOA", "pin": 5}},
        }
        rules = {
            "module_defaults": {"led": False, "key": False},
            "peripheral_defaults": {"usart": False, "adc": False},
        }
        ctx = gc.derive_context(raw, rules)
        assert ctx["project"] == "test_project"
        assert ctx["modules"]["led"] == True
        assert ctx["modules"]["key"] == False
        assert ctx["gpio"]["LED"]["port"] == "GPIOA"


def run_tests():
    """运行所有测试"""
    import traceback
    
    test_classes = [
        TestValidateType,
        TestPathExists,
        TestIterValuesByPath,
        TestValidateSchema,
        TestCheckResourceConflicts,
        TestDeepMerge,
        TestApplyDependencyRules,
        TestNormalizePin,
        TestDeriveContext,
    ]
    
    passed = 0
    failed = 0
    
    for test_class in test_classes:
        instance = test_class()
        for method_name in dir(instance):
            if method_name.startswith("test_"):
                try:
                    getattr(instance, method_name)()
                    passed += 1
                    print(f"✓ {test_class.__name__}.{method_name}")
                except AssertionError as e:
                    failed += 1
                    print(f"✗ {test_class.__name__}.{method_name}")
                    print(f"  AssertionError: {e}")
                except Exception as e:
                    failed += 1
                    print(f"✗ {test_class.__name__}.{method_name}")
                    print(f"  {type(e).__name__}: {e}")
                    traceback.print_exc()
    
    print(f"\n{'='*50}")
    print(f"Results: {passed} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
