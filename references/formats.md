# 直接生成 SU / Rhino，以及可选 Blender 编辑

## 默认：归一化 GIS 直接生成

输入为准备好的 Polygon/MultiPolygon GeoJSON，`properties.category` 对应建筑、水面、绿化参考或铺装等类别。先处理来源优先级、裙房/塔楼、重复几何和明确的高度方法，再输出；这些导出器不替代 GIS 数据校核。道路中心线须先转换为有说明宽度的面。

建筑使用 `height_m`（相对局部高程基准的屋顶高度）和可选 `min_height_m`；缺少高度时默认报错，不悄悄赋值。确需占位时使用 `--default-building-height` 并保留占位标记。非建筑可用 `surface_z_m` 指定示意标高。

脚本自动识别明确声明的 EPSG:3857 或 LOCAL_METRES。EPSG:3857 在小范围内减去局部原点并校正米制比例；超出适用范围需先投影。其他已知米制投影用 `--coordinates metres` 明确声明。经纬度必须先投影，不能用此开关把角度解释成米。原点可用 `--origin X Y` 指定，两种格式使用同一参数即可对齐。

### GIS → SKP

```text
python scripts/gis_to_meshes.py --input prepared.geojson --output site.mesh.json
python scripts/to_skp.py --input site.mesh.json --output site.skp --sdk-dir "D:\su"
```

第一步由独立 Python + Shapely 2.1 及以上完成，不调用 Blender 或 `bpy`。外环、庭院和湖中岛洞口经过约束三角化保留，建筑挤出后检查边的闭合性；第二步通过目标 SketchUp API 生成原生文件并回读验证。

### GIS → Rhino 3DM

```text
python scripts/gis_to_3dm.py --input prepared.geojson --output site.3dm --version 7
```

使用 Shapely 2.1 及以上和官方 `rhino3dm`，无需运行 Rhino 或 Blender。建筑写为封闭 `Extrusion`，保留内院内轮廓、独立对象、图层、颜色及来源用户文本；水体和其他平面写为保留洞口的网格。默认请求 Rhino 7 归档，按需要指定 6/7/8 并核实库实际支持。不要把平面网格称作 NURBS 曲面。

脚本回读检查对象数、单位、封闭挤出体、内轮廓数量、包围盒与源 ID。仅文件回读不等同于 GUI/渲染检查。复杂地形、自由曲面或高级 CAD 操作可使用 RhinoCommon/已连接的 Rhino，无需绕经 Blender。

官方库：https://github.com/mcneel/rhino3dm 。脚本不会下载数据，也不会修改已打开的 Rhino 文档。

## 可选：已有 Blender 模型的网格导出

```text
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/export_blender_meshes.py -- --blend scene.blend --output scene.mesh.json
```

脚本导出应用世界变换后的米制坐标、可见网格、材质、分组和相机，过滤退化面及默认隐藏的参考/待核对集合。默认不导出隐藏对象；需要隐藏对象时显式使用 `--include-hidden` 并核对参考底图是否也被包含。多材质对象按材质拆分导出记录，保留原对象名用于追溯。程序相机单位与网格单位一致。

脚本不会将曲线、文字、Geometry Nodes 实例自动实体化。先检查排除报告；确有交付需要时在临时副本中把这些内容转为网格，不改原模型。

## 原生 SKP

```text
python scripts/to_skp.py --input scene.mesh.json --output scene.skp --sdk-dir "D:\su"
```

要求 Windows 64 位 Python 与已安装软件/SDK的 `SketchUpAPI.dll` 及配套依赖；使用 `os.add_dll_directory` 定位依赖，不下载来历不明 DLL。先核实版本。原生写入基于独立文件 API，不改变用户已打开的 SketchUp 文档。

脚本把米转换为 SketchUp 内部英寸，保留嵌套分组与材质，设置显示单位为米，并用同一 API重新打开文件检查分组、面数、单位与包围盒。输出旁的 `.conversion.json` 是格式/尺度验证，不能当作地理精度证明。脚本设置的是组材质；纹理图像和 UV 不在此轻量转换器支持范围内，需要时改用支持纹理的导出路线并验证。

`.skp` 的实际兼容性由所用 API 版本决定；同一版本成功读取才能声明该读取验证。需要更低版本时核查 `SUModelSaveToFileWithVersion` 的支持情况，不能仅改文件名。

官方 API 入口：https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/index.html 。未来升级后查当前文档确认 API 语义，不把这次成功视为以后所有版本都兼容。

## DAE 交换格式

```text
python scripts/to_dae.py --input scene.mesh.json --output scene.dae
```

输出 COLLADA 1.4.1、米制、Z_UP、嵌套材质网格。适合 SketchUp 的 COLLADA 导入。用实际版本验证导入后才能声称“已在 SU 打开验证”；仅生成并检查 XML 时说明是结构检查。

源模型中的来源/高度属性应另附清单或 mesh JSON；这些轻量转换器不保证把所有 Blender 自定义属性嵌入 SKP/DAE。交付时一并保留来源及误差说明。
