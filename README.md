# 《Ducumon PA Normal》GB 汉化总结（宝可梦红改版）

《Ducumon PA Normal v1d0d2》（Game Boy / Game Boy Color 宝可梦红系改版）的简体中文汉化记录：
文本提取、翻译、回填，自建中文文本渲染引擎，字体/菜单/名称表适配，以及 PyBoy 回归验证。

| 项目 | 内容 |
|---|---|
| 源 ROM | `Ducumon PA Normal v1d0d2.gbc`（本地副本 `source.gbc`，1,048,576 字节） |
| 源 ROM SHA-256 | `658060A75DA3C62DAB223920F926265BB1BA54783FDBA9FF68F63874876ADFC0` |
| 最终 ROM | `Ducumon PA Normal v1d0d2_CHS.gbc`（1,048,576 字节） |
| 最终 ROM SHA-256 | `A3FA99C6C436615E42B5FCFBC2652C496AA05154376308950EDF92B28A9ED380` |
| 平台 / 模式 | Game Boy Color（CGB 特性）；GB/GBC |
| 验证 | PyBoy（GBC 模式）回归；未连接实体掌机 |

> 本仓库**不含游戏本体、ROM 和完整翻译文本**，只记录方法、工具脚本和验证结果。
> 游戏及相关素材版权归各自权利人所有。

## 1. 汉化范围

| 数据类别 | 数量 | 用途 |
|---|---:|---|
| `nondex` | 328 | 剧情、系统提示、菜单说明等非主线文本块 |
| `blocks2` | 1,761 | 主流程文本块 Part 2 |
| `blocks3` | 766 | 主流程文本块 Part 3 |
| `blocks4` | 24 | 主流程文本块 Part 4 |
| `dex` | 209 | 图鉴描述文本记录 |
| `ui` | 81 | 菜单/选项等固定 UI 字符串 |
| 图鉴分类 | 151 条（96 个唯一分类） | 所有图鉴条目的分类文字 |
| 名称表 | 639 项 | 道具 93、宝可梦 170、招式 253、属性 20、训练家职业 49、地图 54 |

运行时字库与构建规模（最终构建）：

- 正常 16×16 字库：1,920 字；紧凑 8×8 字库：740 字
- 文本/数据 payload：3,967 段
- 字形容量：2,822；最大字形 ID：2,788
- 正常字库、紧凑字库、payload 全部无溢出；无 UI 编码失败

## 2. 技术路线

### 2.1 文本提取、翻译与回填

- 按原 ROM 的字符串/文本块切分文本，保留 `<NEXT>`、`<LINE>`、`<PARA>`、`<CONT>`、`<PLAYER>`、`<NICKNAME>` 等控制码和占位符。
- 使用 JSON 按块保存译文（`nondex`、`blocks*`、`dex`、`ui` 等），翻译时只改文字，不移动控制码后的参数字节。
- 固定长度的 UI 字符串用 `encode_compact_ui` 保持原有“每行槽位长度”；菜单仍按原偏移索引。
- 名称表按原始变长记录回填，空格填充、`@`/`0x50` 终止处理，并兼容动态片段（`text_ram` 等），避免出现幽灵条目或索引错位。
- 中文文本按 16×16 双字节字形重新排版；页面切换优先使用整页重排（`<PARA>`/`<CNPAGE>`），避免原版 8px 滚动撕裂汉字。

### 2.2 中文文本引擎

- 自建引擎位于 bank `0x3D`；在 ROM0 用跳板挂接原版文本打印路径（`PlaceNextChar`、默认字符写入、滚动/换页等）。
- 两套字形：
  - 正常文本：16×16、2bpp，运行时动态生成/缓存到 VRAM；
  - 紧凑 UI：8×8，用于菜单、名称、图鉴分类等固定宽度槽位。
- 动态字形使用 CGB VRAM bank 1 的属性/字符块；文本引擎维护字形标记（glyph markers），用于滚动时同步窗口属性。
- 关键控制码处理：
  - `CN_NEXT` 按 `hUILayoutFlags` 的行距前进 20/40 字节；
  - `CN_PAGE` 等待按键、清除 4 行×18 列的文本框、重置字形缓存并对齐到第 13 行；
  - `CN_ROW_SHIFT` 处理文本块起始位置和 `<LINE>` 换行；
  - `<PARA>`/`<CNPAGE>` 整页重排，`no_scroll` 将可能造成滚动的 `<CONT>`/`<_CONT>`/`<SCROLL>` 替换为 `<PARA>`；
  - 滚动 hook 从 ROM0 `$0070` 跳到 bank `0x3D:$4A00`，同步移动字形标记；
  - `CN_FINISH_DEXEND` 位于 ROM0 `$0068`，保留 DE 后恢复原版 `<DEXEND>` 处理，用于 StarterDex 退出。

### 2.3 构建

```powershell
python -X utf8 scripts/build_full.py
```

构建流程：

1. 用 RGBDS 汇编 `cn_engine.asm`，取得符号与引擎二进制；
2. `zh_engine_lib.apply_engine` 写入 ROM0 跳板、bank 3D 引擎、标题/警告画面补丁；
3. 按数据表回填文本、名称表、图鉴分类、标题字形等 payload；
4. 将字库/属性表写入引擎预留的字库段和空闲区域；
5. 检查：payload 溢出、UI 行槽超长、字形容量、实际内容范围重叠。

最终构建输出：

```text
prompt-block overflows 0
blocks4 overflows 0
normal glyph chars 1920 compact chars 740 payloads 3967
new-block payload overflows 0
glyph capacity 2822 max glyph id 2788
wrote ...\Ducumon PA Normal v1d0d2_CHS.gbc 1048576
```

## 3. 关键问题与修复记录

1. **StarterDex 退出异常**
   - 现象：图鉴预览页退出时跳回错误位置。
   - 修复：在 ROM0 `$0068` 增加 `CN_FINISH_DEXEND`，保留 DE 与原始 bank 后跳回原版 `<DEXEND>` 处理入口。

2. **招式菜单卡死 / 文本定位错误**
   - 现象：选择招式后文本行位置异常或卡住。
   - 根因：中文 16px 字形每行占两行 tile，`CN_NEXT` 的行距必须跟随 `hUILayoutFlags`。
   - 修复：按 layout flag 使用 20/40 字节行距；保留 `text_ram`、数值等动态片段控制码。

3. **名称表幽灵条目 / 空格结束符**
   - 现象：道具/招式/宝可梦名称表出现错位、重复或空白条目。
   - 修复：变长名称表逐项补足空格并以 `@` 结束；UI 行槽用原长度填充；重新检查所有名称表的索引与边界。

4. **滚动换行撕裂汉字**
   - 现象：长文本滚动后 16px 汉字被截成两半。
   - 修复：翻译阶段把 `<CONT>`/`<_CONT>`/`<SCROLL>` 改为 `<PARA>` 整页重排；保留原版滚动 hook，同步移动 glyph markers 和 bank 1 属性。

5. **整页清屏残留旧字**
   - 现象：翻页后第二行末尾出现上一页的残字/乱码。
   - 根因：`CN_PAGE` 原先连续清 72 字节，没有按 20 字节的行宽对齐，漏掉第 4 行末尾。
   - 修复：改为 4 行 × 18 列、按行跨步清除，再清除对应窗口属性。

6. **图鉴身高/体重数字乱码**
   - 现象：图鉴页数字被中文动态字库覆盖。
   - 根因：CGB 窗口属性 bit3 在选择 VRAM bank 0/1；数字单元格与动态字形 bank 冲突。
   - 修复：`CN_FIX_DEX_ATTRS` 将数字单元格改为 bank 0、标签/单位单元格改为 bank 1；在描述首字和 DEXEND 处兜底调用。

7. **图鉴分类/单位**
   - 151 个条目共 96 个唯一英文分类全部译为中文，并在原槽位长度内编码（不移动后续身高/体重/描述指针）。
   - 原版 `HeightWeightText` 模板替换为紧凑中文模板：`身高`、`体重`，单位改为 `磅`。

8. **标题画面中文标语**
   - 标题标语不是普通文本，而是 bank `0x1A:$402F` 的 1bpp 8×8 字模（tile `$60–$69`）加 bank `0x1:$440D` 的 tile 序列。
   - 复用 5 个 8×8 字形槽写入 Fusion Pixel 中文点阵，重写 tile 序列并将起始列从第 7 列移到第 8 列，显示“一起来干吧”。

9. **保存 / 选项 / 新游戏回归**
   - 验证了特殊开场三屏、男女选择、Oak 讲话整页分页、名字提示/菜单、选项页和保存提示/保存消息。
   - 保存确认界面右侧残留的“选项”文字与原版英文 ROM 一致，是原版保存界面的行为，不是汉化回归。

10. **构建清理与完整性检查**
    - 移除临时调试环境变量和逐字输出；
    - 增加 payload 实际内容范围重叠检查；
    - 清理前后 ROM 的 SHA-256 一致，确认调试代码移除本身不改变产物。

11. **战斗指令菜单四个选项分列**
    - 现象：第一行“战斗精灵”连在一起，右列光标仍按原版 `col15` 放置，看起来不像四个独立选项。
    - 根因：中文用 8px 紧凑字形后，每个双字选项只占 2 个 tile 宽度，“战斗”和“精灵”之间没有留白；右列光标坐标仍是英文版的文字起始坐标。
    - 修复：
      - `CN_CGLYPH` 在 `wTextBoxID = $0B`（战斗菜单）且目标单元格为第 14 行第 12 列时，先调用 `CN_CLEAR_BOX_ATTRS` 清掉该格的 bank1 属性，再跳过一格，让第一行显示为 `战斗 精灵`；第二行本来就有空格，仍为 `背包 逃跑`。
      - 将战斗菜单右列光标的清除坐标从 `col15` 改为 `col12`（两处清除地址），并把设置右列光标的 X 坐标从 `0x0F` 改为 `0x0C`；框选右列时箭头正好落在列间空位。
    - 验证：初始战斗菜单和二次打开（包括带旧字形属性的状态）都显示四个独立选项；上下左右光标位置正确；`战斗`、`背包`、`精灵`、`逃跑` 四个命令可分别进入招式菜单、背包、宝可梦菜单和逃跑提示。

## 4. 验证

验证环境：PyBoy（GBC 模式，`window='null'`、`sound_emulated=False`、`sgb_border=False`）。

已回归的流程：

- 标题、主菜单、继续游戏；
- 新游戏特殊开场三屏、男女选择、Oak 讲话多页分页、名字提示与姓名菜单；
- 开始菜单、队伍菜单、选项页；
- 战斗菜单（四个选项分列、四方向光标，以及战斗/背包/精灵/逃跑选择）；
- 图鉴（数值、分类、身高/体重、两页切换与退出）；
- 背包（道具名、数量、查看说明）；
- 状态页；
- 保存提示、保存消息与保存后回到地图。

验证结果：

- 无 UI ENCODE FAIL、无 STILL OVER、无实际 payload 重叠、无溢出；
- 标题/图鉴/背包/状态/对话页面均能显示中文，未观察到卡死或字形撕裂。

截图：

![标题画面](docs/title.png)

![中文图鉴页](docs/dex_zh.png)

![背包查看说明](docs/bag_desc.png)

![Oak 讲话分页](docs/oak_speech.png)

![战斗菜单：四个选项（左列）](docs/battle_menu.png)

![战斗菜单：右列光标](docs/battle_menu_right.png)

## 5. 已知限制

- `No.`、`HP`、`Lv`、`ID`、`′/″` 等保留为通用符号/缩写；标题 Logo、版本号和 Game Boy 产品名为品牌原文。
- 验证使用 PyBoy 模拟器，未在实体掌机上验证。
- 仓库内脚本是方法参考版本；缺少源 ROM、完整翻译数据、字体和本地工具时不能直接重建最终 ROM。

## 6. 仓库内容

```text
README.md
attr_lut.bin                 引擎使用的属性地址查找表
scripts/
  cn_engine.asm              中文文本引擎（RGBDS 汇编）
  build_full.py              主构建/回填脚本
  zh_engine_lib.py           引擎应用、字形表与 ROM 补丁
  text_encode.py             文本 token 编码
  layout_text.py             中文行/页排版
  fusion8.py                 Fusion Pixel 8×8 字形提取
docs/
  title.png
  dex_zh.png
  bag_desc.png
  oak_speech.png
  battle_menu.png
  battle_menu_right.png
```

## 7. 复现所需材料（未随仓库提供）

- `Ducumon PA Normal v1d0d2.gbc`（源 ROM）；
- 提取后的文本块和翻译数据：`nondex.json`、`blocks2_src.json`、`blocks3_src.json`、`blocks4_src.json`、`dex.json`、`ui_specs.json`、`name_tables.json`、`dex_categories_en.json` 以及对应的 `tr/*.json`；
- 标题 tile 快照 `source_title_tiles_A0_DF.bin`；
- RGBDS（`rgbasm.exe` / `rgblink.exe`）；
- GNU Unifont 字库 `unifont.hex`；
- `pokered` 的 `font.png`（用于原版 ASCII 字模）；
- Fusion Pixel 8px 字体 `fusion-pixel-8px-monospaced-zh_hans.otb`；
- Python 依赖：`Pillow`、`fonttools`；验证另需 PyBoy。

脚本中的路径已改为“脚本目录/仓库根目录”的相对布局；放置上述材料后按 `build_full.py` 的数据读取路径调整即可。

## 8. 工具与致谢

- 汇编/链接：RGBDS
- 运行验证：PyBoy
- 正常字形参考：GNU Unifont
- ASCII/原版字模参考：pret/pokered
- 紧凑 8×8 字形：Fusion Pixel 8px 字体

本仓库只包含汉化方法、引擎代码、脚本和少量验证截图；游戏 ROM 本身及完整翻译文本不在此发布。
