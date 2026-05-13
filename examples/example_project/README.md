# Example Project

这是一个完整的示例，展示如何使用 configgen_ex 框架。

## 文件说明

- `board.yml` - 板级硬件配置
- `project.yml` - 项目特性配置

## 运行示例

```bash
cd /path/to/your/project/root

python3 configgen_ex/tools/gen_config.py \
    --in configgen_ex/examples/example_project/project.yml \
    --project example_project \
    --templates default
```

## 预期输出

生成以下文件：
- `Mid/Prj/example_project/mid_config_autogen.h`
- `Mid/Prj/example_project/mid_config_autogen.c`
- `Bsp/Prj/example_project/bsp_config_autogen.h`
- `Bsp/Prj/example_project/bsp_config_autogen.c`
