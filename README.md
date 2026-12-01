# XCPC Algorithm Templates (个人板子库)

> 维护者: mirai_39 / mirai0914  
> 定位: 仅收录高价值、推导繁琐、难默写的算法模板

---

## 赛前现场打印手册 (Team Notebook)

统一输出打印店通用标准 PDF（含封面目录精确页码、页眉页脚、矢量公式排版与语法高亮）：

- 🌟 **[notebook.pdf](notebook.pdf)**（**打印店首选，双击直接打印**）
  - 全球文印店通用标准格式，字号、公式、代码高亮与分页均已锁定。
- 🔄 **一键更新脚本**：
  ```bash
  python scripts/build_notebook.py
  ```
  执行后会自动将 `src/` 下所有算法板子重新编译排版为最新 `notebook.pdf`。
